"""Synthetic checkpoint witness. Separate file, not separate administrative trust.

A02: a checkpoint is an attestation of what the Witness itself read from the journal it is
enrolled for, not a signature over text supplied by the caller. The caller sends a typed
request; the Witness reads the journal, compares, validates the state transition against its
own last record and only then signs. The provider object it consults is still handed over by the
executor, and both run in one process, so W-02 remains NOT_QUALIFIED.

A4: the dispatch acknowledgement is produced inside the Witness and binds the exact grant,
attempt, invocation, executor generation, scope, policy epoch, request digest, checkpoint
sequence, predecessor and checkpoint digest. The Witness, not the executor, chooses the
sequence and predecessor. Reservation checkpoints carry no dispatch acknowledgement, and the
dispatch acknowledgement domain cannot be reused for any other record.
"""
from contextlib import closing
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from scripts.deployment_anchor_offline import alignment
from scripts.deployment_reconciliation_offline import Denied, FakeProvider
from scripts.deployment_canonical_offline import canonical_bytes, require_canonical

DISPATCH_ACK_DOMAIN = b"VORNEQ-SYNTHETIC-DISPATCH-ACK-V1\x00"
CHECKPOINT_DOMAIN = b"VORNEQ-SYNTHETIC-CHECKPOINT-V2\x00"
REQUEST_DOMAIN = "VORNEQ-SYNTHETIC-CHECKPOINT-REQUEST-V1"
GENESIS = "0" * 64
_DIGEST_RE = re.compile(r"[0-9a-f]{64}")

# State transitions the Witness accepts between two consecutive checkpoints.
TRANSITIONS = {
    "RESERVED": {"RESERVED", "DISPATCHING"},
    "DISPATCHING": {"DISPATCHING", "SUPPRESSED_BEFORE_SEND", "PROVIDER_ACCEPTED", "UNKNOWN", "VERIFIED"},
    "PROVIDER_ACCEPTED": {"PROVIDER_ACCEPTED", "VERIFIED"},
    "UNKNOWN": {"UNKNOWN", "VERIFIED"},
    "SUPPRESSED_BEFORE_SEND": {"SUPPRESSED_BEFORE_SEND"},
    "VERIFIED": {"VERIFIED"},
}
NEEDS_EVIDENCE = {"PROVIDER_ACCEPTED", "VERIFIED"}

@dataclass(frozen=True)
class CheckpointRequest:
    kind: str                 # JOURNAL_STATE or DISPATCH_MARKER
    journal_id: str
    snapshot: str
    sequence: int
    predecessor: str
    attempt: str = None       # DISPATCH_MARKER only
    request: str = None       # DISPATCH_MARKER only
    schema_version: int = 1
    domain: str = REQUEST_DOMAIN

def digest(seq, prev, snapshot, record):
    # W-04: canonical profile with a domain prefix and an explicit schema version.
    return hashlib.sha256(CHECKPOINT_DOMAIN + canonical_bytes(
        {"v": 2, "seq": seq, "prev": prev, "snapshot": snapshot, "record": record})).hexdigest()

def verify_row(row, public_key):
    """Check one checkpoint row against an explicitly given key, e.g. the enrolled one."""
    try:
        seq, prev, snap, d, sig, record = row
        if d != digest(seq, prev, snap, record):
            raise Denied("witness chain")
        public_key.verify(sig, bytes.fromhex(d))
        return require_canonical(record.encode("utf-8"))
    except (InvalidSignature, TypeError, ValueError, AttributeError) as e:
        raise Denied("witness signature") from e

def dispatch_ack_payload(meta, request_digest, seq, predecessor, checkpoint_digest):
    # A4: every field the acknowledgement must bind. "kind" separates it from any other record.
    return DISPATCH_ACK_DOMAIN + canonical_bytes({
        "v": 1, "kind": "DISPATCH_MARKER",
        "grant_id": meta["grant_id"], "attempt": meta["attempt"], "invocation": meta["invocation"],
        "generation": meta["generation"], "scope": meta["scope"], "policy_epoch": meta["policy_epoch"],
        "request": request_digest, "seq": seq, "predecessor": predecessor, "checkpoint": checkpoint_digest,
    })

def verify_ack(public_key, meta, request_digest, seq, predecessor, checkpoint_digest, signature):
    try:
        public_key.verify(signature, dispatch_ack_payload(meta, request_digest, seq, predecessor, checkpoint_digest))
        return True
    except (InvalidSignature, TypeError, ValueError, KeyError):
        return False

def _read_journal(path):
    """One consistent, read-only view: (journal id, attempt rows, revocation rows)."""
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as c:
            c.execute("BEGIN")
            identity = c.execute("SELECT value FROM meta WHERE name='journal_id'").fetchone()
            return (identity[0] if identity else None,
                    c.execute("SELECT * FROM attempts ORDER BY id").fetchall(),
                    c.execute("SELECT * FROM revoked ORDER BY id").fetchall())
    except sqlite3.Error as e:
        raise Denied("journal not observable") from e

def _snapshot(attempts, revoked):
    return hashlib.sha256(canonical_bytes([attempts, revoked])).hexdigest()

def snapshot(path):
    _, attempts, revoked = _read_journal(path)
    return _snapshot(attempts, revoked)

def _observation(attempts, revoked):
    return {"attempts": {
                a[0]: {"fixed": hashlib.sha256(canonical_bytes(list(a[1:5]))).hexdigest(), "state": a[5],
                       "request": None if a[6] is None else hashlib.sha256(a[6].encode("utf-8")).hexdigest()}
                for a in attempts},
            "revoked": [r[0] for r in revoked]}

class Witness:
    def __init__(self, path, key, hooks=None, *, journal=None, journal_id="synthetic-journal"):
        self.path, self.key = path, key
        # A02: the journal this Witness observes itself. Without it nothing can be attested.
        self.journal, self.journal_id = journal, journal_id
        # Fault-injection points for subprocess crash tests; empty in production use.
        self.hooks = hooks or {}
        with closing(sqlite3.connect(path)) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS checkpoints(seq INTEGER PRIMARY KEY, prev TEXT, snapshot TEXT, digest TEXT, signature BLOB, record TEXT)")

    def latest(self):
        with closing(sqlite3.connect(self.path)) as c, c:
            rows = c.execute("SELECT seq,prev,snapshot,digest,signature,record FROM checkpoints ORDER BY seq").fetchall()
        prev = GENESIS
        for i, row in enumerate(rows, 1):
            if row[0] != i or row[1] != prev:
                raise Denied("witness chain")
            verify_row(row, self.key.public_key())
            prev = row[3]
        return rows[-1] if rows else None

    def row_at(self, seq):
        with closing(sqlite3.connect(self.path)) as c, c:
            return c.execute("SELECT seq,prev,snapshot,digest,signature,record FROM checkpoints WHERE seq=?", (seq,)).fetchone()

    def _validate_request(self, r):
        if type(r) is not CheckpointRequest or r.domain != REQUEST_DOMAIN:
            raise Denied("checkpoint request domain")
        if type(r.schema_version) is not int or r.schema_version != 1:
            raise Denied("checkpoint request version")
        if r.kind not in ("JOURNAL_STATE", "DISPATCH_MARKER"):
            raise Denied("checkpoint request kind")
        if type(r.sequence) is not int or r.sequence < 1:
            raise Denied("checkpoint request sequence")
        for value in (r.snapshot, r.predecessor):
            if type(value) is not str or not _DIGEST_RE.fullmatch(value):
                raise Denied("checkpoint request digest")
        if r.kind == "DISPATCH_MARKER":
            if type(r.attempt) is not str or type(r.request) is not str or not _DIGEST_RE.fullmatch(r.request):
                raise Denied("checkpoint request attempt")
        elif r.attempt is not None or r.request is not None:
            raise Denied("checkpoint request attempt")
        if type(r.journal_id) is not str or r.journal_id != self.journal_id:
            raise Denied("checkpoint request journal")

    def _evidence(self, row, provider):
        if type(provider) is not FakeProvider:
            raise Denied("provider evidence missing")
        seen = provider.observe(row[0])
        if seen is None:
            raise Denied("provider evidence missing")
        if (json.dumps(asdict(seen[0]), sort_keys=True), seen[1]) != (row[3], row[6]):
            raise Denied("provider evidence contradicts journal")

    def _validate_transition(self, r, before, now, rows, provider):
        if before is not None:
            if set(before["attempts"]) - set(now["attempts"]) or set(before["revoked"]) - set(now["revoked"]):
                raise Denied("journal history removed")
        for row in rows:
            new, old = now["attempts"][row[0]], (before or {"attempts": {}})["attempts"].get(row[0])
            if new["state"] not in TRANSITIONS or (new["state"] == "RESERVED") != (new["request"] is None):
                raise Denied("unsupported attempt state")
            if old is None:
                # A first checkpoint may adopt an open marker; later attempts start as RESERVED.
                if new["state"] not in (("RESERVED", "DISPATCHING") if before is None else ("RESERVED",)):
                    raise Denied("unsupported state transition")
            else:
                if new["fixed"] != old["fixed"] or (old["request"] is not None and new["request"] != old["request"]):
                    raise Denied("journal history rewritten")
                if new["state"] not in TRANSITIONS[old["state"]]:
                    raise Denied("unsupported state transition")
            changed = old is None or old["state"] != new["state"]
            if changed and new["state"] == "DISPATCHING" and r.attempt != row[0]:
                raise Denied("dispatch marker requires its own request")
            if changed and new["state"] in NEEDS_EVIDENCE:
                self._evidence(row, provider)
        if r.kind == "DISPATCH_MARKER":
            target = now["attempts"].get(r.attempt)
            if target is None or target["state"] != "DISPATCHING":
                raise Denied("no dispatch marker for this attempt")
            if target["request"] != r.request:
                raise Denied("request digest contradicts journal")

    def checkpoint(self, r, provider=None):
        """Attest the journal state named by r. Returns (digest, sequence, predecessor)."""
        self._validate_request(r)
        if self.journal is None:
            raise Denied("journal not observable")
        c = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        try:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            last = c.execute("SELECT seq,prev,snapshot,digest,signature,record FROM checkpoints ORDER BY seq DESC LIMIT 1").fetchone()
            before = verify_row(last, self.key.public_key())["observation"] if last else None
            seq, prev = (last[0], last[3]) if last else (0, GENESIS)
            if prev != r.predecessor or seq + 1 != r.sequence:
                raise Denied("witness CAS")
            identity, attempts, revoked = _read_journal(self.journal)
            if identity != self.journal_id:
                raise Denied("journal identity")
            if _snapshot(attempts, revoked) != r.snapshot:
                raise Denied("snapshot contradicts observed journal")
            now = _observation(attempts, revoked)
            self._validate_transition(r, before, now, attempts, provider)
            record = canonical_bytes({"v": 1, "kind": r.kind, "journal_id": self.journal_id,
                                      "attempt": r.attempt, "observation": now}).decode("utf-8")
            d = digest(seq + 1, prev, r.snapshot, record)
            c.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?,?)",
                      (seq + 1, prev, r.snapshot, d, self.key.sign(bytes.fromhex(d)), record))
            if "checkpoint:pre_commit" in self.hooks:
                self.hooks["checkpoint:pre_commit"]()
            c.commit()
            if "checkpoint:post_commit" in self.hooks:
                self.hooks["checkpoint:post_commit"]()
            return d, seq + 1, prev
        finally:
            c.close()

    def append(self, snapshot, expected, provider=None):
        """Plain journal-state checkpoint after the given predecessor."""
        last = self.latest()
        return self.checkpoint(CheckpointRequest("JOURNAL_STATE", self.journal_id, snapshot,
                                                 last[0] + 1 if last else 1, expected), provider)[0]

    # A4: only the Witness signs dispatch acknowledgements, over its own sequence and predecessor.
    def marker(self, meta, request_digest, snapshot, expected):
        """Checkpoint a dispatch marker and acknowledge exactly what was observed."""
        try:
            scope, attempt = meta["scope"], meta["attempt"]
            if meta["grant_id"] != attempt or any(type(meta[n]) is not int for n in ("generation", "policy_epoch")):
                raise Denied("marker metadata")
        except (KeyError, TypeError) as e:
            raise Denied("marker metadata") from e
        if self.journal is None:
            raise Denied("journal not observable")
        row = next((a for a in _read_journal(self.journal)[1] if a[0] == attempt), None)
        if row is None or json.dumps(scope, sort_keys=True) != row[3]:
            raise Denied("marker contradicts journal")
        last = self.latest()
        d, seq, prev = self.checkpoint(CheckpointRequest(
            "DISPATCH_MARKER", self.journal_id, snapshot, last[0] + 1 if last else 1, expected,
            attempt=attempt, request=request_digest))
        return d, seq, prev, self.key.sign(dispatch_ack_payload(meta, request_digest, seq, prev, d))

    def verify_dispatch_ack(self, *binding):
        return verify_ack(self.key.public_key(), *binding)

class WitnessClient:
    """Executor-facing view (W-02). Holds no signing key and cannot mint acknowledgements.

    The client relays the narrow checkpoint operations; the Witness observes, commits and signs
    itself. Python cannot enforce process isolation; that remains NOT_QUALIFIED.
    """
    def __init__(self, witness, anchor):
        self.__witness = witness
        self.__anchor = anchor
        self.__public = witness.key.public_key()

    def public_key_bytes(self):
        return self.__public.public_bytes(Encoding.Raw, PublicFormat.Raw)

    # W-03/A03: every read uses the same alignment rule as recovery and publication.
    def latest(self):
        row = self.__witness.latest()
        alignment(self.__anchor.read(), row, self.__witness.row_at)
        return row

    def require_current(self):
        """Like latest(), but refuses even the one-checkpoint lag that catch_up() may repair."""
        row = self.__witness.latest()
        if alignment(self.__anchor.read(), row, self.__witness.row_at) == "LAG_ONE":
            raise Denied("anchor recovery required")
        return row

    def append(self, snapshot, expected, provider=None):
        self.require_current()
        d = self.__witness.append(snapshot, expected, provider)
        self.__publish(d)
        return d

    # A4: returns (checkpoint digest, sequence, predecessor, dispatch acknowledgement).
    def checkpoint_marker(self, meta, request_digest, snapshot, expected):
        self.require_current()
        result = self.__witness.marker(meta, request_digest, snapshot, expected)
        self.__publish(result[0])
        return result

    def __publish(self, digest_value):
        row = self.__witness.latest()
        if row is None or row[3] != digest_value:
            raise Denied("witness advanced before publication")
        self.__anchor.publish(row[0], row[3])

    def verify_dispatch_ack(self, *binding):
        return verify_ack(self.__public, *binding)

def verify_snapshot(path, witness):
    last = witness.latest()
    if not last or last[2] != snapshot(path):
        raise Denied("missing or divergent checkpoint")
