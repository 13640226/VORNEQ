"""Synthetic checkpoint witness. Separate file, not separate administrative trust.

A4: the dispatch acknowledgement is produced inside the Witness and binds the exact grant,
attempt, invocation, executor generation, scope, policy epoch, request digest, checkpoint
sequence, predecessor and checkpoint digest. The Witness, not the executor, chooses the
sequence and predecessor. Reservation checkpoints carry no dispatch acknowledgement, and the
dispatch acknowledgement domain cannot be reused for any other record.
"""
from contextlib import closing
import hashlib
import json
import sqlite3
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from scripts.deployment_reconciliation_offline import Denied
from scripts.deployment_canonical_offline import canonical_bytes

DISPATCH_ACK_DOMAIN = b"VORNEQ-SYNTHETIC-DISPATCH-ACK-V1\x00"
CHECKPOINT_DOMAIN = b"VORNEQ-SYNTHETIC-CHECKPOINT-V1\x00"
GENESIS = "0" * 64

def digest(seq, prev, snapshot):
    # W-04: canonical profile with a domain prefix and an explicit schema version.
    return hashlib.sha256(CHECKPOINT_DOMAIN + canonical_bytes({"v": 1, "seq": seq, "prev": prev, "snapshot": snapshot})).hexdigest()

def dispatch_ack_payload(meta, request_digest, seq, predecessor, checkpoint_digest):
    # A4: every field the acknowledgement must bind. "kind" separates it from any other record.
    return DISPATCH_ACK_DOMAIN + canonical_bytes({
        "v": 1, "kind": "DISPATCH_MARKER",
        "grant_id": meta["grant_id"], "attempt": meta["attempt"], "invocation": meta["invocation"],
        "generation": meta["generation"], "scope": meta["scope"], "policy_epoch": meta["policy_epoch"],
        "request": request_digest, "seq": seq, "predecessor": predecessor, "checkpoint": checkpoint_digest,
    })

class Witness:
    def __init__(self, path, key, hooks=None):
        self.path, self.key = path, key
        # Fault-injection points for subprocess crash tests; empty in production use.
        self.hooks = hooks or {}
        with closing(sqlite3.connect(path)) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS checkpoints(seq INTEGER PRIMARY KEY, prev TEXT, snapshot TEXT, digest TEXT, signature BLOB)")

    def latest(self):
        with closing(sqlite3.connect(self.path)) as c, c:
            rows = c.execute("SELECT seq,prev,snapshot,digest,signature FROM checkpoints ORDER BY seq").fetchall()
        prev = GENESIS
        for i, (seq, p, s, d, sig) in enumerate(rows, 1):
            if seq != i or p != prev or d != digest(seq, p, s):
                raise Denied("witness chain")
            try:
                self.key.public_key().verify(sig, bytes.fromhex(d))
            except (InvalidSignature, TypeError, ValueError) as e:
                raise Denied("witness signature") from e
            prev = d
        return rows[-1] if rows else None

    def row_at(self, seq):
        with closing(sqlite3.connect(self.path)) as c, c:
            return c.execute("SELECT seq,prev,snapshot,digest,signature FROM checkpoints WHERE seq=?", (seq,)).fetchone()

    def append(self, snapshot, expected):
        c = sqlite3.connect(self.path, isolation_level=None)
        try:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            last = c.execute("SELECT seq,digest FROM checkpoints ORDER BY seq DESC LIMIT 1").fetchone()
            seq, prev = last or (0, GENESIS)
            if prev != expected:
                raise Denied("witness CAS")
            d = digest(seq + 1, prev, snapshot)
            c.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?)", (seq + 1, prev, snapshot, d, self.key.sign(bytes.fromhex(d))))
            if "checkpoint:pre_commit" in self.hooks:
                self.hooks["checkpoint:pre_commit"]()
            c.commit()
            if "checkpoint:post_commit" in self.hooks:
                self.hooks["checkpoint:post_commit"]()
            return d
        finally:
            c.close()

    # A4: only the Witness signs dispatch acknowledgements, over its own sequence and predecessor.
    def acknowledge_dispatch(self, meta, request_digest, seq, predecessor, checkpoint_digest):
        return self.key.sign(dispatch_ack_payload(meta, request_digest, seq, predecessor, checkpoint_digest))

    def verify_dispatch_ack(self, meta, request_digest, seq, predecessor, checkpoint_digest, signature):
        try:
            self.key.public_key().verify(signature, dispatch_ack_payload(meta, request_digest, seq, predecessor, checkpoint_digest))
            return True
        except (InvalidSignature, TypeError, ValueError, KeyError):
            return False

class WitnessClient:
    """Executor-facing view (W-02). Holds no signing key and cannot mint acknowledgements.

    The client relays the narrow checkpoint_marker operation; the Witness commits the checkpoint
    and signs the acknowledgement itself. Python cannot enforce process isolation; that remains
    NOT_QUALIFIED.
    """
    def __init__(self, witness, anchor):
        self.__witness = witness
        self.__anchor = anchor
        self.__public = witness.key.public_key()

    def public_key_bytes(self):
        return self.__public.public_bytes(Encoding.Raw, PublicFormat.Raw)

    # W-03: every read is checked against the independent anchor.
    def latest(self):
        row = self.__witness.latest()
        self.__check_anchor(row)
        return row

    def __check_anchor(self, row):
        a = self.__anchor.read()
        if a is None:
            if row is not None:
                raise Denied("anchor missing")
            return
        seq, digest_value = a
        if row is None or row[0] < seq:
            raise Denied("rollback detected by anchor")
        witnessed = self.__witness.row_at(seq)
        if witnessed is None or witnessed[3] != digest_value:
            raise Denied("fork detected by anchor")

    def __publish(self):
        row = self.__witness.latest()
        self.__anchor.publish(row[0], row[3])

    def append(self, snapshot, expected):
        d = self.__witness.append(snapshot, expected)
        self.__publish()
        return d

    # A4: returns (checkpoint digest, sequence, predecessor, dispatch acknowledgement).
    def checkpoint_marker(self, meta, request_digest, snapshot, expected):
        prev_row = self.__witness.latest()
        d = self.__witness.append(snapshot, expected)
        self.__publish()
        seq = prev_row[0] + 1 if prev_row else 1
        predecessor = prev_row[3] if prev_row else GENESIS
        return d, seq, predecessor, self.__witness.acknowledge_dispatch(meta, request_digest, seq, predecessor, d)

    def verify_dispatch_ack(self, meta, request_digest, seq, predecessor, checkpoint_digest, signature):
        try:
            self.__public.verify(signature, dispatch_ack_payload(meta, request_digest, seq, predecessor, checkpoint_digest))
            return True
        except (InvalidSignature, TypeError, ValueError, KeyError):
            return False

def snapshot(path):
    with closing(sqlite3.connect(path)) as c, c:
        c.execute("BEGIN")
        data = [c.execute("SELECT * FROM attempts ORDER BY id").fetchall(), c.execute("SELECT * FROM revoked ORDER BY id").fetchall()]
    return hashlib.sha256(canonical_bytes(data)).hexdigest()

def verify_snapshot(path, witness):
    last = witness.latest()
    if not last or last[2] != snapshot(path):
        raise Denied("missing or divergent checkpoint")
