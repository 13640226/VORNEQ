"""Synthetic checkpoint witness. Separate file, not separate administrative trust."""
from contextlib import closing
import hashlib
import json
import sqlite3
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from scripts.deployment_reconciliation_offline import Denied
from scripts.deployment_canonical_offline import canonical_bytes

ACK_DOMAIN = b"VORNEQ-SYNTHETIC-MARKER-ACK-V1\x00"
CHECKPOINT_DOMAIN = b"VORNEQ-SYNTHETIC-CHECKPOINT-V1\x00"

def digest(seq, prev, snapshot):
    # W-04: canonical profile with a domain prefix and an explicit schema version.
    return hashlib.sha256(CHECKPOINT_DOMAIN + canonical_bytes({"v": 1, "seq": seq, "prev": prev, "snapshot": snapshot})).hexdigest()

def ack_payload(attempt, request_digest, checkpoint_digest):
    return ACK_DOMAIN + canonical_bytes({"v": 1, "attempt": attempt, "request": request_digest, "checkpoint": checkpoint_digest})

class Witness:
    def __init__(self,path,key,hooks=None):
        self.path,self.key=path,key
        # Fault-injection points for subprocess crash tests; empty in production use.
        self.hooks=hooks or {}
        with closing(sqlite3.connect(path)) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS checkpoints(seq INTEGER PRIMARY KEY, prev TEXT, snapshot TEXT, digest TEXT, signature BLOB)")
    def latest(self):
        with closing(sqlite3.connect(self.path)) as c, c:
            rows=c.execute("SELECT seq,prev,snapshot,digest,signature FROM checkpoints ORDER BY seq").fetchall()
        prev="0"*64
        for i,(seq,p,s,d,sig) in enumerate(rows,1):
            if seq!=i or p!=prev or d!=digest(seq,p,s):
                raise Denied("witness chain")
            try:
                self.key.public_key().verify(sig,bytes.fromhex(d))
            except (InvalidSignature, TypeError, ValueError) as e:
                raise Denied("witness signature") from e
            prev=d
        return rows[-1] if rows else None
    def row_at(self,seq):
        with closing(sqlite3.connect(self.path)) as c, c:
            return c.execute("SELECT seq,prev,snapshot,digest,signature FROM checkpoints WHERE seq=?",(seq,)).fetchone()
    def append(self,snapshot,expected):
        c=sqlite3.connect(self.path,isolation_level=None)
        try:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            last=c.execute("SELECT seq,digest FROM checkpoints ORDER BY seq DESC LIMIT 1").fetchone()
            seq,prev=last or (0,"0"*64)
            if prev!=expected:
                raise Denied("witness CAS")
            d=digest(seq+1,prev,snapshot)
            c.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?)",(seq+1,prev,snapshot,d,self.key.sign(bytes.fromhex(d))))
            if "checkpoint:pre_commit" in self.hooks:
                self.hooks["checkpoint:pre_commit"]()
            c.commit()
            if "checkpoint:post_commit" in self.hooks:
                self.hooks["checkpoint:post_commit"]()
            return d
        finally:
            c.close()
    # W-01: acknowledgement binds one attempt, one request and one exact checkpoint.
    def acknowledge(self, attempt, request_digest, checkpoint_digest):
        return self.key.sign(ack_payload(attempt, request_digest, checkpoint_digest))
    def verify_ack(self, attempt, request_digest, checkpoint_digest, signature):
        try:
            self.key.public_key().verify(signature, ack_payload(attempt, request_digest, checkpoint_digest))
            return True
        except (InvalidSignature, TypeError, ValueError):
            return False

class WitnessClient:
    """Executor-facing view (W-02). Holds no signing key and cannot mint acknowledgements.

    Checkpoints and acknowledgements are produced inside the Witness; the client only
    relays the narrow checkpoint_marker operation and verifies with the public key.
    Python cannot enforce process isolation; that remains NOT_QUALIFIED.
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
        seq, digest = a
        if row is None or row[0] < seq:
            raise Denied("rollback detected by anchor")
        witnessed = self.__witness.row_at(seq)
        if witnessed is None or witnessed[3] != digest:
            raise Denied("fork detected by anchor")
    def __publish(self):
        row = self.__witness.latest()
        self.__anchor.publish(row[0], row[3])
    def append(self, snapshot, expected):
        d = self.__witness.append(snapshot, expected)
        self.__publish()
        return d
    def checkpoint_marker(self, attempt, request_digest, snapshot, expected):
        d = self.__witness.append(snapshot, expected)
        self.__publish()
        return d, self.__witness.acknowledge(attempt, request_digest, d)
    def verify_ack(self, attempt, request_digest, checkpoint_digest, signature):
        try:
            self.__public.verify(signature, ack_payload(attempt, request_digest, checkpoint_digest))
            return True
        except (InvalidSignature, TypeError, ValueError):
            return False

def snapshot(path):
    with closing(sqlite3.connect(path)) as c, c:
        c.execute("BEGIN")
        data=[c.execute("SELECT * FROM attempts ORDER BY id").fetchall(),c.execute("SELECT * FROM revoked ORDER BY id").fetchall()]
    return hashlib.sha256(canonical_bytes(data)).hexdigest()

def verify_snapshot(path,witness):
    last=witness.latest()
    if not last or last[2]!=snapshot(path):
        raise Denied("missing or divergent checkpoint")
