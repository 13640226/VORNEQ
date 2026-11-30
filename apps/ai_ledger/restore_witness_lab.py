"""Independent signed append-only fixture journals; no operational anchor.

Two separately managed local files model an external witness and anchor.
Restoring PostgreSQL alone cannot reset a consumed slot. Neither journal is
a production trust root; restoring both journals together defeats this lab.
"""
from contextlib import contextmanager, closing
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from . import bound_ledger as ledger
from .models import ProviderBudgetAccount, ProviderBoundReservation

DOMAIN = "VORNEQ_PROVIDER_RESTORE_WITNESS_FIXTURE_V1"
MODE = "PROVIDER_RESTORE_WITNESS_DISPOSABLE_ONLY"
ZERO = "0"*64
MAX_SLOTS = 64
MAX_CAP = 1_000_000
HEX = re.compile(r"[0-9a-f]{64}")


def _guard():
    ledger._fixture_guard()
    if os.environ.get("VORNEQ_PROVIDER_RESTORE_WITNESS_LAB") != MODE:
        raise ledger.BindingRefused("restore witness lab only")


def _canonical(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _digest(body, sig):
    return hashlib.sha256(body+sig).hexdigest()


def _uuid(value):
    return type(value) is uuid.UUID and value.version == 4


@dataclass(frozen=True)
class Identity:
    journal_id: uuid.UUID
    account_id: uuid.UUID
    cap_micro: int
    public_key: bytes

    def genesis(self):
        if (not _uuid(self.journal_id) or not _uuid(self.account_id)
                or type(self.cap_micro) is not int or not 1 <= self.cap_micro <= MAX_CAP
                or type(self.public_key) is not bytes or len(self.public_key) != 32):
            raise ledger.BindingRefused("invalid witness identity")
        return [DOMAIN, str(self.journal_id), str(self.account_id),
                self.cap_micro, self.public_key.hex()]

    @property
    def paid_authorized(self):
        return False


@contextmanager
def _tx(path, write=False):
    _guard()
    try:
        # mode=rw is mandatory. A missing journal is never recreated.
        with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=rw",
                                    uri=True, isolation_level=None, timeout=5)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
    except (OSError, sqlite3.Error):
        raise ledger.BindingRefused("restore witness unavailable") from None


def _rows(db):
    return db.execute("SELECT seq,body,sig FROM checkpoint ORDER BY seq LIMIT ?",
                      (MAX_SLOTS*2+2,)).fetchall()


def _signed(key, record):
    body = _canonical(record)
    return body, key.sign(body)


def _validate(rows, identity):
    genesis = identity.genesis()
    if not 1 <= len(rows) <= MAX_SLOTS*2+1:
        raise ledger.BindingRefused("witness history length")
    previous, pending, spent, finished = ZERO, None, 0, {}
    public = Ed25519PublicKey.from_public_bytes(identity.public_key)
    try:
        for i, (seq, body, sig) in enumerate(rows):
            if (type(seq) is not int or seq != i or type(body) is not bytes
                    or not 1 <= len(body) <= 1024 or type(sig) is not bytes or len(sig) != 64):
                raise ValueError
            public.verify(sig, body)
            record = json.loads(body)
            if type(record) is not list or len(record) != 5 or _canonical(record) != body:
                raise ValueError
            domain, sequence, prev, phase, data = record
            if domain != genesis or type(sequence) is not int or sequence != i or prev != previous:
                raise ValueError
            if i == 0:
                if phase != "genesis" or data is not None:
                    raise ValueError
            elif phase == "burn" and pending is None:
                if type(data) is not list or len(data) != 3:
                    raise ValueError
                rid, binding, amount = data
                request = uuid.UUID(rid)
                if (str(request) != rid or not _uuid(request) or rid in finished
                        or type(binding) is not str or not HEX.fullmatch(binding)
                        or type(amount) is not int or amount <= 0):
                    raise ValueError
                spent += amount
                if spent > identity.cap_micro or len(finished) >= MAX_SLOTS:
                    raise ValueError
                pending = data
            elif phase == "terminal" and pending is not None:
                if type(data) is not list or len(data) != 5 or data[:3] != pending:
                    raise ValueError
                rid, binding, amount, state, observed = data
                if (type(amount) is not int or state not in ("finalized","uncertain")
                        or (state == "finalized" and (type(observed) is not int
                                                    or not 0 <= observed <= amount))
                        or (state == "uncertain" and observed is not None)):
                    raise ValueError
                finished[rid] = data
                pending = None
            else:
                raise ValueError
            previous = _digest(body, sig)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, InvalidSignature):
        raise ledger.BindingRefused("invalid witness history") from None
    return previous, pending, spent, finished


def _create(path, genesis):
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    except OSError:
        raise ledger.BindingRefused("witness bootstrap refused") from None
    with _tx(path, True) as db:
        db.execute("CREATE TABLE checkpoint(seq INTEGER PRIMARY KEY,body BLOB NOT NULL,sig BLOB NOT NULL)")
        db.execute("CREATE TRIGGER no_update BEFORE UPDATE ON checkpoint BEGIN SELECT RAISE(ABORT,'append only'); END")
        db.execute("CREATE TRIGGER no_delete BEFORE DELETE ON checkpoint BEGIN SELECT RAISE(ABORT,'append only'); END")
        db.execute("INSERT INTO checkpoint VALUES(0,?,?)",genesis)


class RestoreWitness:
    def __init__(self, witness, anchor, identity, key):
        _guard()
        if type(identity) is not Identity or not isinstance(key, Ed25519PrivateKey):
            raise ledger.BindingRefused("invalid fixture signer")
        identity.genesis()
        if key.public_key().public_bytes_raw() != identity.public_key:
            raise ledger.BindingRefused("witness signer pin mismatch")
        self.witness = Path(witness)
        self.anchor = Path(anchor)
        self.identity = identity
        self.key = key
        if (self.witness.name != "provider-witness.sqlite3"
                or self.anchor.name != "provider-anchor.sqlite3"
                or self.witness.parent.resolve() == self.anchor.parent.resolve()):
            raise ledger.BindingRefused("witness must be separate")

    @classmethod
    def bootstrap(cls, witness, anchor, identity, key):
        obj = cls(witness, anchor, identity, key)
        genesis = _signed(key,[identity.genesis(),0,ZERO,"genesis",None])
        _create(obj.witness,genesis)
        _create(obj.anchor,genesis)
        obj.inspect()
        return obj

    def _read_pair(self, db):
        try:
            if self.witness.samefile(self.anchor):
                raise ledger.BindingRefused("witness and anchor alias")
        except OSError:
            raise ledger.BindingRefused("witness missing") from None
        old = _rows(db)
        with _tx(self.anchor) as other:
            observed = _rows(other)
        if old != observed:
            raise ledger.BindingRefused("witness and anchor diverged")
        return old, _validate(old,self.identity)

    def inspect(self):
        with _tx(self.witness) as db:
            _, state = self._read_pair(db)
        return state

    def _append(self, phase, data, check):
        # Serialize authors at the independently managed witness. Commit first.
        # A crash in either gap is a permanent hold; no repair/reset path.
        with _tx(self.witness, True) as db:
            old,state = self._read_pair(db)
            previous,pending,spent,finished = state
            check(pending,spent,finished)
            seq = len(old)
            body,sig = _signed(self.key,[self.identity.genesis(),seq,previous,phase,data])
            _validate(old+[(seq,body,sig)],self.identity)
            db.execute("INSERT INTO checkpoint VALUES(?,?,?)",(seq,body,sig))
        with _tx(self.anchor, True) as db:
            if _rows(db) != old:
                raise ledger.BindingRefused("anchor compare-and-append refused")
            db.execute("INSERT INTO checkpoint VALUES(?,?,?)",(seq,body,sig))
        head = self.inspect()[0]
        if head != _digest(body,sig):
            raise ledger.BindingRefused("witness append not acknowledged")

    def _ledger_rows(self):
        try:
            account = ProviderBudgetAccount.objects.using(ledger.LEDGER_ALIAS).get(
                pk=self.identity.account_id)
            rows = list(ProviderBoundReservation.objects.using(ledger.LEDGER_ALIAS).filter(
                account_id=account.id).order_by("id")[:MAX_SLOTS*2+1])
        except (ledger.DatabaseError, ProviderBudgetAccount.DoesNotExist):
            raise ledger.BindingRefused("witness ledger unavailable") from None
        if len(rows)>MAX_SLOTS*2:
            raise ledger.BindingRefused("witness account too large")
        if (account.reserved_micro != sum(r.reserved_micro for r in rows if r.state in ("reserved","dispatched"))
                or account.finalized_micro != sum(r.observed_micro for r in rows if r.state=="finalized")
                or account.uncertain_micro != sum(r.reserved_micro for r in rows if r.state=="uncertain")):
            raise ledger.BindingRefused("witness ledger totals mismatch")
        return {str(r.id):r for r in rows}

    def _compare(self, finished, rows, current=None):
        for rid, evidence in finished.items():
            row = rows.get(rid)
            if row is None or evidence != [rid,row.binding_sha256,row.reserved_micro,row.state,row.observed_micro]:
                raise ledger.BindingRefused("restore or receipt divergence")
        if any(r.state!="reserved" and rid not in finished and rid!=current
               for rid,r in rows.items()):
            raise ledger.BindingRefused("unwitnessed dispatch")

    def burn(self, grant):
        if grant.account_id != self.identity.account_id:
            raise ledger.BindingRefused("witness account mismatch")
        rid = str(grant.request_id)
        # Exact signed grant and its persisted amount are checked by caller and
        # again by the existing ledger transport. No request text is persisted.
        rows = self._ledger_rows()
        row = rows.get(rid)
        if row is None:
            raise ledger.BindingRefused("witness reservation missing")
        data = [rid,row.binding_sha256,row.reserved_micro]
        def check(pending,spent,finished):
            if pending is not None or rid in finished or spent+data[2]>self.identity.cap_micro:
                raise ledger.BindingRefused("witness slot unavailable")
            current = self._ledger_rows()
            self._compare(finished,current)
            r = current.get(rid)
            if (r is None or r.state!="reserved" or r.binding_sha256!=grant.binding_sha256
                    or [rid,r.binding_sha256,r.reserved_micro]!=data
                    or r.reserved_micro>grant.max_reserved_micro):
                raise ledger.BindingRefused("witness reservation mismatch")
        self._append("burn",data,check)

    def terminal(self, grant):
        rid = str(grant.request_id)
        rows = self._ledger_rows()
        r = rows.get(rid)
        if r is None or r.state not in ("finalized","uncertain"):
            raise ledger.BindingRefused("terminal receipt unavailable")
        data = [rid,r.binding_sha256,r.reserved_micro,r.state,r.observed_micro]
        def check(pending,spent,finished):
            if pending!=data[:3] or grant.binding_sha256!=data[1]:
                raise ledger.BindingRefused("witness terminal mismatch")
            current = self._ledger_rows()
            self._compare(finished,current,current=rid)
            row = current.get(rid)
            if row is None or [rid,row.binding_sha256,row.reserved_micro,row.state,row.observed_micro]!=data:
                raise ledger.BindingRefused("terminal receipt changed")
        self._append("terminal",data,check)
