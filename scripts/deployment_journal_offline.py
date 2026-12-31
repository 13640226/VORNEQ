"""Offline SQLite reference only; not R5.1 wire protocol or operational authority."""
import json
import sqlite3
from dataclasses import asdict
from contextlib import contextmanager
from cryptography.exceptions import InvalidSignature
from scripts.deployment_reconciliation_offline import Denied, FakeProvider
from scripts.deployment_witness_offline import snapshot, verify_snapshot
import re

def payload(g):
    return b"VORNEQ-SYNTHETIC-GRANT-V1\x00" + json.dumps(asdict(g), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")

class DurableJournal:
    def __init__(self, path, public_key):
        self.path, self.key = path, public_key
        with self.tx() as c:
            c.execute("CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, nonce TEXT UNIQUE NOT NULL, service TEXT UNIQUE NOT NULL, scope TEXT NOT NULL, expires INTEGER NOT NULL, state TEXT NOT NULL, receipt TEXT)")
            c.execute("CREATE TABLE IF NOT EXISTS revoked (id TEXT PRIMARY KEY)")

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        try:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def reserve(self, g, signature, expected, now, *, gates=False):
        try:
            self.key.verify(signature, payload(g))
        except (InvalidSignature, TypeError, ValueError) as e:
            raise Denied("signature") from e
        if (gates is not True or g.scope != expected or g.owner != "synthetic-owner"
            or expected.repository != "synthetic-repo" or expected.environment not in ("staging", "production")
            or expected.service != "fake-" + expected.environment or not re.fullmatch("[0-9a-f]{40}", expected.sha)
            or not g.id or not g.nonce or type(now) is not int or type(g.expires) is not int or now >= g.expires):
            raise Denied("scope or time")
        try:
            with self.tx() as c:
                if c.execute("SELECT 1 FROM revoked WHERE id=?", (g.id,)).fetchone():
                    raise Denied("revoked")
                c.execute("INSERT INTO attempts VALUES (?,?,?,?,?,'RESERVED',NULL)", (g.id,g.nonce,expected.service,json.dumps(asdict(expected),sort_keys=True),g.expires))
        except sqlite3.IntegrityError as e:
            raise Denied("replay or occupied service") from e

    def revoke(self, id):
        with self.tx() as c:
            c.execute("INSERT OR IGNORE INTO revoked VALUES (?)", (id,))

    def _authority_row(self, c, id, now, expected_state):
        row = c.execute("SELECT scope,expires,state FROM attempts WHERE id=?", (id,)).fetchone()
        revoked = c.execute("SELECT 1 FROM revoked WHERE id=?", (id,)).fetchone()
        if not row or row[2] != expected_state or now >= row[1] or revoked:
            return None
        return row

    def dispatch(self, id, provider, receipt, now, *, witness=None, gates=False, crash_after_marker=False):
        # W-01: witness is mandatory; without it nothing is dispatched.
        if (witness is None or type(provider) is not FakeProvider or gates is not True
            or not isinstance(receipt, str) or not receipt or type(now) is not int):
            raise Denied("preflight")
        # W-01: the reservation must already be checkpointed exactly as it is now.
        verify_snapshot(self.path, witness)
        with self.tx() as c:
            if self._authority_row(c, id, now, "RESERVED") is None:
                raise Denied("dispatch")
            c.execute("UPDATE attempts SET state='DISPATCHING',receipt=? WHERE id=?", (receipt, id))
        if crash_after_marker:
            raise SystemExit(73)
        # W-01: the marker must be independently checkpointed before any egress.
        last = witness.latest()
        witness.append(snapshot(self.path), last[3] if last else "0" * 64)
        verify_snapshot(self.path, witness)
        # W-05: revalidate authority immediately before egress.
        with self.tx() as c:
            ok = self._authority_row(c, id, now, "DISPATCHING")
            c.execute("UPDATE attempts SET state=? WHERE id=?",
                      ("DISPATCHING" if ok else "SUPPRESSED_BEFORE_SEND", id))
        if ok is None:
            raise Denied("suppressed before send")
        from scripts.deployment_reconciliation_offline import Scope
        try:
            provider.submit(id, Scope(**json.loads(ok[0])), receipt)
            state = "PROVIDER_ACCEPTED"
        except Exception:
            state = "UNKNOWN"
        with self.tx() as c:
            c.execute("UPDATE attempts SET state=? WHERE id=? AND state='DISPATCHING'", (state, id))
        # W-01: the terminal dispatch outcome is checkpointed too; an unwitnessed
        # state leaves the journal unable to dispatch again (fail closed).
        last = witness.latest()
        witness.append(snapshot(self.path), last[3])
        return state

    def reconcile(self, id, provider):
        if type(provider) is not FakeProvider:
            raise Denied("provider")
        with self.tx() as c:
            row = c.execute("SELECT scope,state,receipt FROM attempts WHERE id=?", (id,)).fetchone()
            if not row or row[1] not in ("DISPATCHING", "UNKNOWN", "PROVIDER_ACCEPTED"):
                raise Denied("state")
            observed = provider.observe(id)
            if observed is None:
                return "UNKNOWN"
            if (json.dumps(asdict(observed[0]), sort_keys=True), observed[1]) != (row[0], row[2]):
                return "MISMATCH"
            c.execute("UPDATE attempts SET state='VERIFIED' WHERE id=?", (id,))
            return "VERIFIED"
