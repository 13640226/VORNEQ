"""Disposable migration-anchor protocol delta. NO GitHub/Render transport."""
from contextlib import contextmanager, closing
from pathlib import Path
import hashlib
import json
import os
import re
import sqlite3

from scripts.worker_external_anchor_lab import canonical, digest, sign, verify
from scripts.worker_release_governance import Hold

MODE = "OPS06B_DISPOSABLE_ONLY"
DOMAIN = "VORNEQ-OPS06B-MIGRATION-ANCHOR-LAB-V1"
ZERO = "0" * 64
FIELDS = {"release", "comment", "target", "source", "plan", "backup", "owner_body"}


def require(ok, code):
    if not ok:
        raise Hold(code)


def guard():
    require(os.getenv("VORNEQ_OPS06B_LAB") == MODE and not any(
        k in os.environ for k in ("RENDER", "RENDER_SERVICE_ID", "RENDER_GIT_COMMIT",
                                  "DATABASE_URL", "GH_TOKEN", "GITHUB_TOKEN",
                                  "VORNEQ_AI_LEDGER_DATABASE_URL")), "OPS06B_LAB_ONLY")


def manifest(m):
    require(type(m) is dict and set(m) == FIELDS, "MANIFEST_SHAPE")
    for k in ("release", "comment", "target"):
        require(type(m[k]) is str and re.fullmatch(r"lab-[a-z0-9-]{1,60}", m[k]),
                "SYNTHETIC_ID_REQUIRED")
    for k in ("source", "plan", "backup", "owner_body"):
        require(type(m[k]) is str and re.fullmatch("[0-9a-f]{40}" if k == "source"
                                                else "[0-9a-f]{64}", m[k]), "MANIFEST_DIGEST")
    return m.copy()


def fingerprint(pub):
    return hashlib.sha256(Path(pub).read_bytes()).hexdigest()


def event(seq, prev, phase, binding):
    return {"domain": DOMAIN, "seq": seq, "previous": prev,
            "phase": phase, "manifest": binding}


def signed(key, seq, prev, phase, binding):
    body = canonical(event(seq, prev, phase, binding))
    return seq, body, sign(key, body)


def validate(rows, pub, pin, genesis):
    require(fingerprint(pub) == pin, "SIGNER_PIN_MISMATCH")
    require(1 <= len(rows) <= 1024, "JOURNAL_LENGTH")
    previous, pending = ZERO, None
    releases, comments = set(), set()
    for i, (seq, body, sig) in enumerate(rows):
        require(type(seq) is int and seq == i and type(body) is bytes
                and 1 <= len(body) <= 4096 and type(sig) is bytes and len(sig) == 64,
                "JOURNAL_RECORD")
        try:
            verify(pub, body, sig)
            obj = json.loads(body)
            phase, binding = obj["phase"], obj["manifest"]
            require(body == canonical(event(i, previous, phase, binding)), "CHAIN")
            if i == 0:
                require(phase == "genesis" and binding is None and
                        digest(body, sig) == genesis, "GENESIS_PIN")
            elif phase == "consumed":
                m = manifest(binding)
                require(pending is None, "UNRESOLVED_OUTCOME_HOLD")
                require(m["release"] not in releases and m["comment"] not in comments,
                        "GLOBAL_REPLAY")
                releases.add(m["release"])
                comments.add(m["comment"])
                pending = m
            else:
                require(phase in ("synthetic_success", "synthetic_failed") and
                        pending is not None and binding == pending, "OUTCOME_BINDING")
                pending = None
            previous = digest(body, sig)
        except (ValueError, KeyError, TypeError) as exc:
            raise Hold("INVALID_SIGNED_HISTORY") from exc
    return previous, pending


@contextmanager
def tx(path, write=False):
    guard()
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw",
                                    uri=True, timeout=5, isolation_level=None)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
    except (sqlite3.Error, OSError) as exc:
        raise Hold("JOURNAL_UNAVAILABLE") from exc


def rows(db):
    return db.execute("SELECT seq,body,sig FROM checkpoint ORDER BY seq LIMIT 1025").fetchall()


def bootstrap(path, first):
    """Explicit synthetic fixture only; never recreate a missing store."""
    guard()
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    with tx(path, True) as db:
        db.execute("CREATE TABLE checkpoint(seq INTEGER PRIMARY KEY,body BLOB NOT NULL,sig BLOB NOT NULL)")
        db.execute("CREATE TRIGGER no_update BEFORE UPDATE ON checkpoint BEGIN SELECT RAISE(ABORT,'append only'); END")
        db.execute("CREATE TRIGGER no_delete BEFORE DELETE ON checkpoint BEGIN SELECT RAISE(ABORT,'append only'); END")
        db.execute("CREATE TABLE confirmed(seq INTEGER NOT NULL)")
        db.execute("INSERT INTO confirmed VALUES(0)")
        db.execute("INSERT INTO checkpoint VALUES(?,?,?)", first)


class FixtureCoordinator:
    """No operational credentials, no network, no DDL execution or recovery API."""
    def __init__(self, witness, anchor, key, pub, pin, genesis):
        guard()
        self.witness, self.anchor = Path(witness), Path(anchor)
        require(not self.witness.samefile(self.anchor), "TRUST_DOMAINS_NOT_SEPARATE")
        self.key, self.pub, self.pin, self.genesis = key, pub, pin, genesis

    def checked(self, db):
        data = rows(db)
        head, pending = validate(data, self.pub, self.pin, self.genesis)
        return data, head, pending

    def observe(self, path):
        with tx(path) as db:
            return self.checked(db)

    def advance(self, expected, phase, binding, fault=None):
        guard()
        require(fault in (None, "after_burn", "after_cas", "readback"), "FAULT_INVALID")
        public, head, _ = self.observe(self.anchor)
        require(head == expected, "EXPECTED_HEAD_CAS_CONFLICT")
        # Serialize globally at the witness; never use plan/target as lock key.
        with tx(self.witness, True) as db:
            old, current, _ = self.checked(db)
            require(old == public and current == expected, "WITNESS_DIVERGENCE")
            require(db.execute("SELECT seq FROM confirmed").fetchall() == [(len(old)-1,)],
                    "UNCONFIRMED_WITNESS_HOLD")
            record = signed(self.key, len(old), current, phase, manifest(binding))
            validate(old + [record], self.pub, self.pin, self.genesis)
            db.execute("INSERT INTO checkpoint VALUES(?,?,?)", record)
        # Durable unconfirmed checkpoint exists BEFORE any public CAS.
        if fault == "after_burn":
            raise Hold("SYNTHETIC_TIMEOUT_NO_RETRY")
        with tx(self.anchor, True) as db:
            observed, observed_head, _ = self.checked(db)
            require(observed == old and observed_head == expected, "EXPECTED_HEAD_CAS_CONFLICT")
            validate(observed + [record], self.pub, self.pin, self.genesis)
            db.execute("INSERT INTO checkpoint VALUES(?,?,?)", record)
        if fault in ("after_cas", "readback"):
            raise Hold("SYNTHETIC_UNKNOWN_OUTCOME_NO_RETRY")
        # A fresh exact readback is mandatory; confirmation only after both match.
        confirmed, new_head, _ = self.observe(self.anchor)
        with tx(self.witness, True) as db:
            observed, observed_head, _ = self.checked(db)
            require(observed == confirmed == old + [record] and observed_head == new_head,
                    "READBACK_MISMATCH")
            require(db.execute("SELECT seq FROM confirmed").fetchall() == [(len(old)-1,)],
                    "CONFIRMATION_DRIFT")
            db.execute("UPDATE confirmed SET seq=?", [len(old)])
        return new_head

    def reserve(self, expected, binding, fault=None):
        return self.advance(expected, "consumed", binding, fault)

    def synthetic_outcome(self, expected, binding, outcome, fault=None):
        require(outcome in ("synthetic_success", "synthetic_failed"), "OUTCOME_NOT_PROVEN")
        return self.advance(expected, outcome, binding, fault)
