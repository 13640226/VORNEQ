"""Offline SQLite reference only; not R5.1 wire protocol or operational authority."""
import hashlib
import json
import re
import sqlite3
import uuid
from dataclasses import asdict
from contextlib import contextmanager
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from scripts.deployment_reconciliation_offline import Denied, FakeProvider, Scope
from scripts.deployment_enrollment_offline import resolve
from scripts.deployment_witness_offline import WitnessClient, snapshot, verify_ack, verify_row
from scripts.deployment_canonical_offline import canonical_bytes
from scripts.deployment_gate_offline import verify_gate

def payload(g):
    # W-04: canonical profile with a domain prefix and an explicit schema version.
    return b"VORNEQ-SYNTHETIC-GRANT-V1\x00" + canonical_bytes({"v": 1, **asdict(g)})

class DurableJournal:
    def __init__(self, path, public_key, hooks=None, gate_public_key=None, policy_epoch=1, generation=1,
                 *, enrollment=None, enrollment_key=None, journal_id="synthetic-journal"):
        self.path, self.key = path, public_key
        self.gate_key = gate_public_key
        self.policy_epoch, self.generation = policy_epoch, generation
        # A01: registry source and pinned enrollment authority. Without both, nothing is dispatched.
        self.enrollment, self.enrollment_key, self.journal_id = enrollment, enrollment_key, journal_id
        if type(policy_epoch) is not int or type(generation) is not int:
            raise Denied("journal configuration")
        # Fault-injection points for subprocess crash tests; empty in production use.
        self.hooks = hooks or {}
        with self.tx() as c:
            c.execute("CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, nonce TEXT UNIQUE NOT NULL, service TEXT UNIQUE NOT NULL, scope TEXT NOT NULL, expires INTEGER NOT NULL, state TEXT NOT NULL, receipt TEXT)")
            c.execute("CREATE TABLE IF NOT EXISTS revoked (id TEXT PRIMARY KEY)")
            c.execute("CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value)")
            row = c.execute("SELECT value FROM meta WHERE name='journal_id'").fetchone()
            if row is None:
                if c.execute("SELECT 1 FROM attempts UNION SELECT 1 FROM revoked").fetchone():
                    raise Denied("journal without identity")
                c.execute("INSERT INTO meta VALUES ('journal_id',?)", (journal_id,))
            elif row[0] != journal_id:
                raise Denied("journal identity")

    def _hook(self, name):
        f = self.hooks.get(name)
        if f is not None:
            f()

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

    def revocation_count(self):
        with self.tx() as c:
            return c.execute("SELECT COUNT(*) FROM revoked").fetchone()[0]

    # W-05: the gate is checked inside the same transaction as the state change it authorizes,
    # against the revocation count read in that transaction.
    def _gate(self, c, gate, scope, now):
        count = c.execute("SELECT COUNT(*) FROM revoked").fetchone()[0]
        verify_gate(gate, self.gate_key, policy_epoch=self.policy_epoch, generation=self.generation,
                    now=now, revocation_version=count, scope=scope)

    @staticmethod
    def _raise_meta(c, name, value):
        c.execute("INSERT INTO meta VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=max(value,excluded.value)", (name, value))

    # A01: the key that must have signed every checkpoint comes from the pinned registry.
    def _enrolled_key(self, witness, now=None):
        with self.tx() as c:
            meta = dict(c.execute("SELECT name,value FROM meta").fetchall())
            # Reconciliation has no clock argument: it uses the latest time this journal accepted.
            e, version = resolve(self.enrollment, self.enrollment_key, journal_id=self.journal_id,
                                 policy_epoch=self.policy_epoch, now=meta.get("last_time") if now is None else now,
                                 minimum_version=meta.get("registry_version", 1))
            self._raise_meta(c, "registry_version", version)
        raw = bytes.fromhex(e.public_key)
        if witness.public_key_bytes() != raw:
            raise Denied("witness not enrolled")
        return Ed25519PublicKey.from_public_bytes(raw)

    # A01-A03: newest checkpoint signed by the enrolled key, for this journal, anchored, and current.
    def _require_checkpoint(self, witness, key):
        row = witness.require_current()
        if row is None:
            raise Denied("missing or divergent checkpoint")
        record = verify_row(row, key)
        if record["journal_id"] != self.journal_id or row[2] != snapshot(self.path):
            raise Denied("missing or divergent checkpoint")
        return row

    def reserve(self, g, signature, expected, now, *, gate=None):
        try:
            self.key.verify(signature, payload(g))
        except (InvalidSignature, TypeError, ValueError) as e:
            raise Denied("signature") from e
        if (g.scope != expected or g.owner != "synthetic-owner"
            or expected.repository != "synthetic-repo" or expected.environment not in ("staging", "production")
            or expected.service != "fake-" + expected.environment or not re.fullmatch("[0-9a-f]{40}", expected.sha)
            or not g.id or not g.nonce or type(now) is not int or type(g.expires) is not int or now >= g.expires):
            raise Denied("scope or time")
        try:
            with self.tx() as c:
                if c.execute("SELECT 1 FROM revoked WHERE id=?", (g.id,)).fetchone():
                    raise Denied("revoked")
                self._gate(c, gate, expected, now)
                c.execute("INSERT INTO attempts VALUES (?,?,?,?,?,'RESERVED',NULL)", (g.id,g.nonce,expected.service,json.dumps(asdict(expected),sort_keys=True),g.expires))
                self._raise_meta(c, "last_time", now)
                self._hook("reserve:pre_commit")
        except sqlite3.IntegrityError as e:
            raise Denied("replay or occupied service") from e
        self._hook("reserve:post_commit")

    def revoke(self, id):
        with self.tx() as c:
            c.execute("INSERT OR IGNORE INTO revoked VALUES (?)", (id,))

    def _authority_row(self, c, id, now, expected_state):
        row = c.execute("SELECT scope,expires,state FROM attempts WHERE id=?", (id,)).fetchone()
        revoked = c.execute("SELECT 1 FROM revoked WHERE id=?", (id,)).fetchone()
        if not row or row[2] != expected_state or now >= row[1] or revoked:
            return None
        return row

    def dispatch(self, id, provider, receipt, now, *, witness=None, gate=None, crash_after_marker=False, invocation=None):
        # W-01: witness is mandatory; without it nothing is dispatched.
        if (type(witness) is not WitnessClient or type(provider) is not FakeProvider
            or not isinstance(receipt, str) or not receipt or type(now) is not int):
            raise Denied("preflight")
        # W-02: grant, witness and gate roles use distinct keys.
        grant_b = self.key.public_bytes(Encoding.Raw, PublicFormat.Raw)
        witness_b = witness.public_key_bytes()
        if witness_b == grant_b:
            raise Denied("key role separation")
        if self.gate_key is not None:
            gate_b = self.gate_key.public_bytes(Encoding.Raw, PublicFormat.Raw)
            if gate_b in (grant_b, witness_b):
                raise Denied("key role separation")
        # W-01/A01: the reservation must already be checkpointed, by the enrolled Witness, as it is now.
        key = self._enrolled_key(witness, now)
        self._require_checkpoint(witness, key)
        with self.tx() as c:
            row = self._authority_row(c, id, now, "RESERVED")
            if row is None:
                raise Denied("dispatch")
            self._gate(c, gate, Scope(**json.loads(row[0])), now)
            c.execute("UPDATE attempts SET state='DISPATCHING',receipt=? WHERE id=?", (receipt, id))
            self._raise_meta(c, "last_time", now)
            self._hook("dispatch:pre_marker_commit")
        self._hook("dispatch:post_marker_commit")
        if crash_after_marker:
            raise SystemExit(73)
        # W-01: the marker must be independently checkpointed before any egress.
        self._hook("dispatch:pre_marker_checkpoint")
        last = witness.latest()
        # A4: the Witness commits the marker and signs an acknowledgement bound to this exact
        # grant, attempt, invocation, generation, scope, policy epoch, request and checkpoint.
        request = hashlib.sha256(receipt.encode("utf-8")).hexdigest()
        meta = {"grant_id": id, "attempt": id,
                "invocation": invocation or uuid.uuid4().hex,
                "generation": self.generation,
                "scope": json.loads(row[0]),
                "policy_epoch": self.policy_epoch}
        marker_digest, seq, predecessor, ack = witness.checkpoint_marker(
            meta, request, snapshot(self.path), last[3] if last else "0" * 64)
        self._hook("dispatch:post_marker_checkpoint")
        # A01: resolve again, so a Witness revoked meanwhile no longer counts, and verify with the
        # enrolled key instead of asking the client whether its own acknowledgement is valid.
        key = self._enrolled_key(witness, now)
        head = self._require_checkpoint(witness, key)
        if ((seq, predecessor, marker_digest) != (head[0], head[1], head[3])
            or not verify_ack(key, meta, request, seq, predecessor, marker_digest, ack)):
            raise Denied("marker acknowledgement")
        # W-05: revalidate authority and the signed gate immediately before egress.
        with self.tx() as c:
            ok = self._authority_row(c, id, now, "DISPATCHING")
            if ok is not None:
                try:
                    self._gate(c, gate, Scope(**json.loads(ok[0])), now)
                except Denied:
                    ok = None
            c.execute("UPDATE attempts SET state=? WHERE id=?",
                      ("DISPATCHING" if ok else "SUPPRESSED_BEFORE_SEND", id))
        if ok is None:
            raise Denied("suppressed before send")
        self._hook("dispatch:pre_egress")
        try:
            provider.submit(id, Scope(**json.loads(ok[0])), receipt)
            state = "PROVIDER_ACCEPTED"
        except Exception:
            state = "UNKNOWN"
        self._hook("dispatch:post_accept")
        with self.tx() as c:
            c.execute("UPDATE attempts SET state=? WHERE id=? AND state='DISPATCHING'", (state, id))
        self._hook("dispatch:post_final_write")
        # W-01: the terminal dispatch outcome is checkpointed too; an unwitnessed
        # state leaves the journal unable to dispatch again (fail closed).
        last = witness.latest()
        witness.append(snapshot(self.path), last[3], provider)
        self._hook("dispatch:post_final_checkpoint")
        return state

    def reconcile(self, id, provider, *, witness=None):
        if type(provider) is not FakeProvider or type(witness) is not WitnessClient:
            raise Denied("provider or witness")
        # W-01: only a state the witness has recorded may become VERIFIED.
        try:
            self._require_checkpoint(witness, self._enrolled_key(witness))
            witnessed = True
        except Denied:
            witnessed = False
        with self.tx() as c:
            row = c.execute("SELECT scope,state,receipt FROM attempts WHERE id=?", (id,)).fetchone()
            if not row or row[1] not in ("DISPATCHING", "UNKNOWN", "PROVIDER_ACCEPTED"):
                raise Denied("state")
            observed = provider.observe(id)
            if observed is None:
                # R4 DGR-T16: a missing receipt blocks and preserves uncertainty; state is left
                # unchanged, so a late receipt can still be reconciled. Nothing is resubmitted.
                return "BLOCKED"
            if (json.dumps(asdict(observed[0]), sort_keys=True), observed[1]) != (row[0], row[2]):
                # R4 DGR-T15: a conflicting deploy identity is BLOCKED; state is left unchanged.
                return "BLOCKED"
            if not witnessed:
                return "UNKNOWN"
            self._hook("reconcile:pre_write")
            c.execute("UPDATE attempts SET state='VERIFIED' WHERE id=?", (id,))
        self._hook("reconcile:post_write")
        last = witness.latest()
        witness.append(snapshot(self.path), last[3], provider)
        return "VERIFIED"
