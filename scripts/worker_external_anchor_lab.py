"""Disposable external-anchor protocol; no GitHub, Render, or live-release adapter.

Offline witness commits first. Anchor CAS follows. A crash or disagreement
burns the slot; there is deliberately no repair, retry or reset path.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
from contextlib import contextmanager, closing

from scripts.worker_hosted_policy import validate_witness_binding
from scripts.worker_release_governance import Hold, SERVICE

DOMAIN = "VORNEQ-C3-EXTERNAL-ANCHOR-LAB-V1"
MODE = "C3_EXTERNAL_ANCHOR_DISPOSABLE_ONLY"
ZERO = "0" * 64
MAX_RECORD = 4096


def guard():
    if os.getenv("VORNEQ_C3_ANCHOR_LAB") != MODE or any(
        k in os.environ for k in ("RENDER", "RENDER_SERVICE_ID", "RENDER_GIT_COMMIT",
                                  "DATABASE_URL", "VORNEQ_AI_LEDGER_DATABASE_URL", "GH_TOKEN", "GITHUB_TOKEN")
    ):
        raise Hold("EXTERNAL_ANCHOR_LAB_ONLY")


def canonical(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def digest(body, sig):
    return hashlib.sha256(body + sig).hexdigest()


def openssl(*args):
    try:
        proc = subprocess.run(["openssl", *map(str, args)], capture_output=True,
                              timeout=5, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Hold("CHECKPOINT_CRYPTO_FAILURE") from exc
    return proc.stdout


def sign(key, body):
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder) / "body"
        src.write_bytes(body)
        sig = openssl("pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", src)
    if len(sig) != 64:
        raise Hold("SIGNATURE_LENGTH_INVALID")
    return sig


def verify(key, body, sig):
    if type(body) is not bytes or type(sig) is not bytes or not 1 <= len(body) <= MAX_RECORD or len(sig) != 64:
        raise Hold("CHECKPOINT_SIZE_INVALID")
    with tempfile.TemporaryDirectory() as folder:
        src, signature = Path(folder) / "body", Path(folder) / "signature"
        src.write_bytes(body)
        signature.write_bytes(sig)
        openssl("pkeyutl", "-verify", "-rawin", "-pubin", "-inkey", key,
                "-in", src, "-sigfile", signature)


def event(seq, prev, binding):
    phase = ("genesis", "reserved", "completed")[seq]
    return {"domain": DOMAIN, "service": SERVICE, "sequence": seq, "previous": prev,
            "phase": phase, "binding": list(binding) if binding is not None else None}


def make(key, seq, previous, binding):
    body = canonical(event(seq, previous, binding))
    return body, sign(key, body)


def validate(rows, pub):
    if not 1 <= len(rows) <= 3:
        raise Hold("CHECKPOINT_COUNT_INVALID")
    previous, binding = ZERO, None
    for i, (seq, body, sig) in enumerate(rows):
        if type(seq) is not int or seq != i:
            raise Hold("CHECKPOINT_SEQUENCE_INVALID")
        verify(pub, body, sig)
        try:
            record = json.loads(body)
            if canonical(record) != body:
                raise Hold("CHECKPOINT_NONCANONICAL")
            if i == 1:
                b = record["binding"]
                if not isinstance(b, list) or len(b) != 4:
                    raise Hold("CHECKPOINT_BINDING_INVALID")
                binding = validate_witness_binding(*b)
            if body != canonical(event(i, previous, binding)):
                raise Hold("CHECKPOINT_CHAIN_INVALID")
        except (ValueError, KeyError, TypeError) as exc:
            raise Hold("CHECKPOINT_FORMAT_INVALID") from exc
        previous = digest(body, sig)
    return len(rows) - 1, previous, binding


@contextmanager
def tx(path, write=False):
    guard()
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw",
                                    uri=True, timeout=5, isolation_level=None)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA busy_timeout=5000")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
    except (sqlite3.Error, OSError) as exc:
        raise Hold("CHECKPOINT_STORE_UNAVAILABLE") from exc


def rows(db):
    return db.execute("SELECT seq,body,sig FROM checkpoint ORDER BY seq LIMIT 4").fetchall()


def read(path, pub):
    with tx(path) as db:
        data = rows(db)
        head = validate(data, pub)
    return data, head


def create_store(path, genesis):
    # Explicit fixture bootstrap only, never on a missing operational store.
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with tx(path, True) as db:
        db.execute("CREATE TABLE checkpoint(seq INTEGER PRIMARY KEY,body BLOB NOT NULL,sig BLOB NOT NULL)")
        db.execute("CREATE TRIGGER no_update BEFORE UPDATE ON checkpoint BEGIN SELECT RAISE(ABORT,'append only'); END")
        db.execute("CREATE TRIGGER no_delete BEFORE DELETE ON checkpoint BEGIN SELECT RAISE(ABORT,'append only'); END")
        db.execute("INSERT INTO checkpoint VALUES(0,?,?)", genesis)


class LabAnchor:
    def __init__(self, anchor, offline, pub, key):
        guard()
        self.anchor, self.offline, self.pub, self.key = map(Path, (anchor, offline, pub, key))
        if self.anchor.resolve() == self.offline.resolve():
            raise Hold("OFFLINE_WITNESS_NOT_SEPARATE")

    @classmethod
    def bootstrap(cls, root):
        guard()
        root = Path(root)
        a, o = root / "anchor", root / "offline"
        a.mkdir()
        o.mkdir(mode=0o700)
        key, pub = o / "signer.pem", a / "trusted.pem"
        openssl("genpkey", "-algorithm", "ED25519", "-out", key)
        key.chmod(0o600)
        openssl("pkey", "-in", key, "-pubout", "-out", pub)
        genesis = make(key, 0, ZERO, None)
        create_store(a / "journal.db", genesis)
        create_store(o / "witness.db", genesis)
        return cls.open(root)

    @classmethod
    def open(cls, root):
        root = Path(root)
        return cls(root / "anchor/journal.db", root / "offline/witness.db",
                   root / "anchor/trusted.pem", root / "offline/signer.pem")

    def current(self):
        a, ah = read(self.anchor, self.pub)
        o, oh = read(self.offline, self.pub)
        if a != o or ah != oh:
            raise Hold("ANCHOR_OFFLINE_DIVERGENCE")
        return ah

    def advance(self, seq, binding, after_witness=None):
        binding = validate_witness_binding(*binding)
        if seq not in (1, 2):
            raise Hold("CHECKPOINT_TRANSITION_INVALID")
        with tx(self.offline, True) as db:
            old = rows(db)
            head = validate(old, self.pub)
            a, ah = read(self.anchor, self.pub)
            if a != old or ah != head:
                raise Hold("ANCHOR_OFFLINE_DIVERGENCE")
            if head[0] != seq - 1 or (seq == 2 and head[2] != binding):
                raise Hold("AUTHORIZATION_ALREADY_BURNED_OR_INVALID")
            signed = make(self.key, seq, head[1], binding)
            validate(old + [(seq, *signed)], self.pub)
            db.execute("INSERT INTO checkpoint VALUES(?,?,?)", (seq, *signed))
        # A committed witness reservation cannot be automatically undone.
        if after_witness is not None:
            after_witness()
        with tx(self.anchor, True) as db:
            current = rows(db)
            if current != old or validate(current, self.pub) != head:
                raise Hold("ANCHOR_COMPARE_AND_APPEND_REFUSED")
            db.execute("INSERT INTO checkpoint VALUES(?,?,?)", (seq, *signed))
        if self.current()[0] != seq:
            raise Hold("CHECKPOINT_COMMIT_UNVERIFIED")

    def reserve(self, binding, after_witness=None):
        self.advance(1, binding, after_witness)

    def complete(self, binding):
        self.advance(2, binding)


def candidate(anchor, binding, consume, snapshot):
    """Pure lab orchestration; anchor reservation precedes both PG writes."""
    guard()
    anchor.reserve(binding)
    for host in ("witness", "receipts"):
        if consume(host, binding) is not True:
            raise Hold("LAB_PG_WRITE_HOLD")
        if snapshot(host) != ("consumed", *binding):
            raise Hold("LAB_PG_RECEIPT_MISMATCH")
    anchor.complete(binding)
    return "LAB_EXTERNAL_ANCHOR_COMPLETE_LIVE_HOLD"
