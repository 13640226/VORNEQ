"""Findings A01-A05 of the independent source audit of PR #963 (synthetic, offline).

A01, A02, A03 and A05 are regression tests. A04 is NOT resolved: its test states the desired
invariant and is marked as an expected failure, so it stays visible and turns the suite red
should the behaviour ever change unnoticed. Passing here qualifies no operational control.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
from threading import Thread
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from config.deployment_offline_fixtures import enroll, load, record
from scripts.deployment_anchor_offline import Anchor, catch_up
from scripts.deployment_gate_offline import MAX_TIME, issue_gate, verify_gate
from scripts.deployment_journal_offline import DurableJournal, payload
from scripts.deployment_reconciliation_offline import Denied, FakeProvider, Grant, Scope
from scripts.deployment_witness_offline import (
    GENESIS, CheckpointRequest, Witness, WitnessClient, snapshot,
)

SCOPE = Scope("synthetic-repo", "staging", "fake-staging", "a" * 40)

class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "journal.sqlite"
        self.key, self.gkey, self.wkey, self.authority = (Ed25519PrivateKey.generate() for _ in range(4))
        self.registry(record(self.wkey))
        self.j = self.journal()
        self.w = Witness(self.root / "witness.sqlite", self.wkey, journal=self.path)
        self.anchor = Anchor(self.root / "anchor.json")
        self.c = WitnessClient(self.w, self.anchor)
        self.g = Grant("g", "n", SCOPE, 100, "synthetic-owner")
        self.p = FakeProvider()

    def registry(self, *records, version=1, authority=None):
        return enroll(self.root, *records, authority=authority or self.authority, version=version)

    def journal(self, hooks=None, **changes):
        args = {**self.registry_args(), "gate_public_key": self.gkey.public_key(), **changes}
        return DurableJournal(self.path, self.key.public_key(), hooks=hooks, **args)

    def registry_args(self):
        return load(self.root)

    def gate(self, now=2, **changes):
        fields = dict(policy_epoch=1, gate_version=1, revocation_version=self.j.revocation_count(), clock=now,
                      generation=1, scope=SCOPE, grant_expires=100, evidence_until=1000)
        return issue_gate(self.gkey, **{**fields, **changes})

    def reserve(self):
        self.j.reserve(self.g, self.key.sign(payload(self.g)), SCOPE, 1, gate=self.gate(1))

    def checkpoint(self, client=None):
        client = client or self.c
        last = client.latest()
        return client.append(snapshot(self.path), last[3] if last else GENESIS)

    def ready(self):
        self.reserve()
        self.checkpoint()

    def dispatch(self, journal=None, witness=None, now=2):
        return (journal or self.j).dispatch("g", self.p, "r", now, witness=witness or self.c, gate=self.gate(now))

    def sql(self, statement, *args):
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute(statement, args)

class A01Enrollment(Base):
    def refused(self, reason, **kw):
        with self.assertRaisesRegex(Denied, reason):
            self.dispatch(**kw)
        self.assertEqual(self.p.calls, 0)

    def test_enrolled_witness_accepted(self):
        self.ready()
        self.assertEqual(self.dispatch(), "PROVIDER_ACCEPTED")
        self.assertEqual(self.j.reconcile("g", self.p, witness=self.c), "VERIFIED")
        self.assertEqual(self.p.calls, 1)

    def test_unenrolled_replacement_witness_denied(self):
        self.ready()
        other = WitnessClient(Witness(self.root / "w2.sqlite", Ed25519PrivateKey.generate(), journal=self.path),
                              Anchor(self.root / "a2.json"))
        self.checkpoint(other)
        self.refused("witness not enrolled", witness=other)
        # Provider evidence plus a foreign witness must not verify an attempt either.
        self.dispatch()
        self.assertEqual(self.j.reconcile("g", self.p, witness=other), "UNKNOWN")

    def test_client_claiming_the_enrolled_key_denied(self):
        self.ready()
        fake = Witness(self.root / "w2.sqlite", Ed25519PrivateKey.generate(), journal=self.path)
        other = WitnessClient(fake, Anchor(self.root / "a2.json"))
        self.checkpoint(other)
        other._WitnessClient__public = self.wkey.public_key()   # lies about its identity
        self.refused("witness signature", witness=other)

    def test_witness_client_subclass_denied(self):
        class Lenient(WitnessClient):
            pass
        self.ready()
        self.refused("preflight", witness=Lenient(self.w, self.anchor))

    def test_acknowledgement_is_checked_with_the_enrolled_key(self):
        self.ready()
        genuine = self.c.checkpoint_marker
        self.c.checkpoint_marker = lambda *a: (*genuine(*a)[:3], Ed25519PrivateKey.generate().sign(b"x"))
        self.c.verify_dispatch_ack = lambda *a: True
        self.refused("marker acknowledgement")

    def test_enrolling_the_grant_key_as_witness_denied(self):
        self.registry(record(self.key))
        self.ready()
        same = WitnessClient(Witness(self.root / "w2.sqlite", self.key, journal=self.path), Anchor(self.root / "a2.json"))
        self.checkpoint(same)
        self.refused("key role separation", witness=same)

    def test_grant_expiry_holds_even_with_a_longer_gate(self):
        self.ready()
        with self.assertRaisesRegex(Denied, "^dispatch$"):
            self.j.dispatch("g", self.p, "r", 100, witness=self.c, gate=self.gate(100, grant_expires=200))
        self.assertEqual(self.p.calls, 0)

    def test_registry_states_denied(self):
        now = Ed25519PrivateKey.generate()
        cases = {
            "wrong public key": ("witness not enrolled", [record(now)]),
            "superseded key epoch": ("key epoch superseded", [record(self.wkey), record(now, key_epoch=2, status="ROTATED")]),
            "wrong policy epoch": ("enrollment policy epoch", [record(self.wkey, policy_epoch=2)]),
            "revoked": ("no single active", [record(self.wkey, status="REVOKED")]),
            "rotated": ("witness not enrolled", [record(self.wkey, status="ROTATED"), record(now, key_epoch=2)]),
            "key revoked elsewhere": ("no longer trusted", [record(self.wkey, journal_id="other", status="REVOKED"), record(self.wkey)]),
            "other journal": ("no single active", [record(self.wkey, journal_id="other")]),
            "expired": ("not valid now", [record(self.wkey, expires=2)]),
            "not yet valid": ("not valid now", [record(self.wkey, not_before=3)]),
            "two active": ("no single active", [record(self.wkey), record(now, key_epoch=2)]),
            "duplicate epoch": ("ambiguous", [record(self.wkey), record(now, status="ROTATED")]),
            "empty": ("no single active", []),
            "boolean epoch": ("record malformed", [record(self.wkey, key_epoch=True)]),
            "bad status": ("record malformed", [record(self.wkey, status="active")]),
        }
        self.ready()
        for name, (reason, records) in cases.items():
            with self.subTest(name):
                self.registry(*records)
                self.refused(reason)

    def test_registry_unavailable_or_forged_denied(self):
        self.ready()
        path = self.root / "registry.json"
        good = path.read_bytes()
        pinned = self.registry_args()["enrollment_key"]
        self.registry(record(self.wkey), authority=Ed25519PrivateKey.generate())
        forged = path.read_bytes()
        for name, data in {"forged": forged, "tampered": good.replace(b'"expires":1000000', b'"expires":2000000'),
                           "truncated": good[:-5], "empty": b"", "not canonical": good + b" "}.items():
            with self.subTest(name):
                self.assertNotEqual(data, good)
                path.write_bytes(data)
                self.refused("registry invalid", journal=self.journal(enrollment_key=pinned))
        path.unlink()
        self.refused("registry unavailable")
        self.refused("registry unavailable", journal=self.journal(enrollment=None))

    def test_registry_rollback_denied(self):
        self.ready()
        old = (self.root / "registry.json").read_bytes()
        self.registry(record(self.wkey, status="REVOKED"), record(Ed25519PrivateKey.generate(), key_epoch=2), version=2)
        self.refused("witness not enrolled")
        # The accepted version is remembered only after a successful resolve, which happened above.
        (self.root / "registry.json").write_bytes(old)
        self.refused("registry rollback")

    def test_enrollment_revoked_before_egress_denied(self):
        self.ready()
        revoke = lambda: self.registry(record(self.wkey, status="REVOKED"), version=2)
        self.refused("no single active", journal=self.journal(hooks={"dispatch:post_marker_checkpoint": revoke}))

    def test_revoked_witness_cannot_verify(self):
        self.ready()
        self.dispatch()
        self.registry(record(self.wkey, status="REVOKED"), version=2)
        self.assertEqual(self.j.reconcile("g", self.p, witness=self.c), "UNKNOWN")

class A02Attestation(Base):
    def request(self, **changes):
        fields = dict(kind="JOURNAL_STATE", journal_id="synthetic-journal", snapshot=snapshot(self.path),
                      sequence=1, predecessor=GENESIS)
        return CheckpointRequest(**{**fields, **changes})

    def refused(self, reason, request, provider=None):
        head = self.w.latest()
        with self.assertRaisesRegex(Denied, reason):
            self.w.checkpoint(request, provider)
        self.assertEqual(self.w.latest(), head)      # nothing was signed or stored

    def test_malformed_requests_refused(self):
        cases = {
            "arbitrary text": ("digest", dict(snapshot="unverified-caller-snapshot")),
            "uppercase digest": ("digest", dict(snapshot="A" * 64)),
            "short digest": ("digest", dict(snapshot="a" * 63)),
            "bytes digest": ("digest", dict(snapshot=b"a" * 64)),
            "domain": ("domain", dict(domain="VORNEQ-SYNTHETIC-DISPATCH-ACK-V1")),
            "version": ("version", dict(schema_version=2)),
            "boolean version": ("version", dict(schema_version=True)),
            "kind": ("kind", dict(kind="RELEASE")),
            "journal": ("journal", dict(journal_id="other")),
            "predecessor format": ("digest", dict(predecessor="0")),
            "predecessor": ("CAS", dict(predecessor="1" * 64)),
            "sequence": ("CAS", dict(sequence=2)),
            "attempt on plain checkpoint": ("attempt", dict(attempt="g")),
        }
        for name, (reason, changes) in cases.items():
            with self.subTest(name):
                self.refused(reason, self.request(**changes))
        self.refused("domain", {"kind": "JOURNAL_STATE"})
        with self.assertRaises(Denied):
            self.c.append("unverified-caller-snapshot", GENESIS)

    def test_well_formed_but_wrong_snapshot_refused(self):
        self.refused("contradicts observed journal", self.request(snapshot="a" * 64))

    def test_witness_without_or_with_foreign_journal_refused(self):
        self.w = Witness(self.root / "w2.sqlite", self.wkey)
        self.refused("not observable", self.request())
        self.w = Witness(self.root / "w3.sqlite", self.wkey, journal=self.root / "missing.sqlite")
        self.refused("not observable", self.request())
        self.assertFalse((self.root / "missing.sqlite").exists())
        self.w = Witness(self.root / "w4.sqlite", self.wkey, journal=self.path, journal_id="other")
        self.refused("identity", self.request(journal_id="other"))

    def test_valid_observation_accepted(self):
        self.reserve()
        d, seq, prev = self.w.checkpoint(self.request())
        self.assertEqual((seq, prev), (1, GENESIS))
        self.assertEqual(self.w.latest()[3], d)

    def marked(self):
        self.ready()
        self.sql("UPDATE attempts SET state='DISPATCHING',receipt='r'")
        return self.w.latest()[3]

    def meta(self, **changes):
        scope = {"repository": SCOPE.repository, "environment": SCOPE.environment, "service": SCOPE.service, "sha": SCOPE.sha}
        return {"grant_id": "g", "attempt": "g", "invocation": "i", "generation": 1, "scope": scope, "policy_epoch": 1, **changes}

    def test_marker_must_match_the_observed_attempt(self):
        head, good = self.marked(), hashlib.sha256(b"r").hexdigest()
        cases = {
            "wrong attempt": ("contradicts journal", self.meta(grant_id="x", attempt="x"), good),
            "grant differs": ("metadata", self.meta(grant_id="x"), good),
            "wrong scope": ("contradicts journal", self.meta(scope={**self.meta()["scope"], "sha": "b" * 40}), good),
            "wrong request": ("request digest contradicts", self.meta(), "a" * 64),
            "boolean generation": ("metadata", self.meta(generation=True), good),
        }
        for name, (reason, meta, request) in cases.items():
            with self.subTest(name), self.assertRaisesRegex(Denied, reason):
                self.w.marker(meta, request, snapshot(self.path), head)
        self.assertEqual(self.w.latest()[3], head)
        self.assertEqual(self.w.marker(self.meta(), good, snapshot(self.path), head)[1], 2)

    def test_marker_cannot_pass_as_plain_checkpoint(self):
        head = self.marked()
        self.refused("requires its own request", self.request(sequence=2, predecessor=head))

    def test_unsupported_transitions_refused(self):
        self.ready()
        head = self.w.latest()[3]
        for state in ("UNKNOWN", "PROVIDER_ACCEPTED", "VERIFIED", "SUPPRESSED_BEFORE_SEND", "RELEASED"):
            with self.subTest(state):
                self.sql("UPDATE attempts SET state=?,receipt='r'", state)
                self.refused("unsupported", self.request(sequence=2, predecessor=head), self.p)

    def test_terminal_state_never_changes(self):
        self.ready()
        self.dispatch()
        self.j.reconcile("g", self.p, witness=self.c)
        seq, head = self.w.latest()[0], self.w.latest()[3]
        for state in ("DISPATCHING", "UNKNOWN", "PROVIDER_ACCEPTED"):
            with self.subTest(state):
                self.sql("UPDATE attempts SET state=?", state)
                self.refused("unsupported state transition", self.request(sequence=seq + 1, predecessor=head), self.p)

    def test_rewritten_history_refused(self):
        self.ready()
        self.j.revoke("x")
        self.checkpoint()
        head = self.w.latest()[3]
        for name, statement in {"deadline": "UPDATE attempts SET expires=999", "nonce": "UPDATE attempts SET nonce='m'",
                                "attempt removed": "DELETE FROM attempts", "revocation removed": "DELETE FROM revoked"}.items():
            with self.subTest(name):
                backup = self.path.read_bytes()
                self.sql(statement)
                self.refused("journal history", self.request(sequence=3, predecessor=head))
                self.path.write_bytes(backup)

    def test_terminal_claim_needs_matching_evidence(self):
        self.p = FakeProvider(timeout=True)
        self.ready()
        self.assertEqual(self.dispatch(), "UNKNOWN")
        head, seq = self.w.latest()[3], self.w.latest()[0]
        self.sql("UPDATE attempts SET state='VERIFIED'")
        claim = self.request(sequence=seq + 1, predecessor=head)
        self.refused("evidence missing", claim)
        self.refused("evidence missing", claim, FakeProvider())
        wrong = FakeProvider()
        wrong.records["g"] = (SCOPE, "other-receipt")
        self.refused("evidence contradicts", claim, wrong)
        wrong.records["g"] = (replace(SCOPE, sha="b" * 40), "r")
        self.refused("evidence contradicts", claim, wrong)
        self.assertEqual(self.w.checkpoint(claim, self.p)[1], seq + 1)

    def test_journal_identity_is_fixed(self):
        with self.assertRaisesRegex(Denied, "journal identity"):
            self.journal(journal_id="other")

class A03Recovery(Base):
    def lag(self, steps):
        """Anchor stays at 1 while the Witness commits more checkpoints without publishing."""
        self.ready()
        for i in range(steps):
            self.j.revoke(f"x{i}")
            self.w.append(snapshot(self.path), self.w.latest()[3])

    def test_excessive_gap_refused_on_every_path(self):
        self.lag(2)
        head = self.w.latest()
        self.assertEqual((head[0], self.anchor.read()[0]), (3, 1))
        paths = {
            "read": self.c.latest,
            "append": lambda: self.c.append(snapshot(self.path), head[3]),
            "dispatch": self.dispatch,
            "recovery": lambda: catch_up(self.anchor, self.w),
            "recovery with operator": lambda: catch_up(self.anchor, self.w, operator_ack=True),
        }
        for name, call in paths.items():
            with self.subTest(name), self.assertRaisesRegex(Denied, "gap larger than one"):
                call()
        with self.assertRaisesRegex(Denied, "anchor gap refused"):
            self.anchor.publish(head[0], head[3])
        self.assertEqual((self.anchor.read()[0], self.w.latest()[0], self.p.calls), (1, 3, 0))

    def test_one_step_lag_is_readable_but_authorizes_nothing(self):
        self.lag(1)
        head = self.c.latest()
        self.assertEqual(head[0], 2)
        for call in (self.dispatch, lambda: self.c.append(snapshot(self.path), head[3])):
            with self.assertRaisesRegex(Denied, "anchor recovery required"):
                call()
        self.assertEqual(self.p.calls, 0)
        self.assertEqual(catch_up(self.anchor, self.w), "CAUGHT_UP")
        self.assertEqual(self.dispatch(), "PROVIDER_ACCEPTED")

    def test_reconcile_with_lag_leaves_state_unchanged(self):
        self.ready()
        self.dispatch()
        self.j.revoke("x")
        self.w.append(snapshot(self.path), self.w.latest()[3])
        before = snapshot(self.path)
        self.assertEqual(self.j.reconcile("g", self.p, witness=self.c), "UNKNOWN")
        self.assertEqual(snapshot(self.path), before)
        catch_up(self.anchor, self.w)
        self.assertEqual(self.j.reconcile("g", self.p, witness=self.c), "VERIFIED")

    def test_damaged_anchor_blocks_dispatch(self):
        self.ready()
        path, good = self.root / "anchor.json", (self.root / "anchor.json").read_text()
        digest = json.loads(good)["digest"]
        for name, text in {"missing": None, "malformed": "{", "bad digest": json.dumps({"seq": 1, "digest": "x"}),
                           "boolean sequence": json.dumps({"seq": True, "digest": digest}),
                           "zero sequence": json.dumps({"seq": 0, "digest": digest}),
                           "fork": json.dumps({"seq": 1, "digest": "f" * 64}),
                           "ahead": json.dumps({"seq": 2, "digest": digest})}.items():
            with self.subTest(name):
                path.unlink() if text is None else path.write_text(text)
                with self.assertRaises(Denied):
                    self.dispatch()
                path.write_text(good)
        self.assertEqual(self.p.calls, 0)
        self.assertEqual(self.dispatch(), "PROVIDER_ACCEPTED")

    def test_rollbacks_block_dispatch(self):
        files = {"journal": self.path, "witness": self.root / "witness.sqlite"}
        self.ready()
        for f in files.values():
            shutil.copyfile(f, str(f) + ".old")
        self.j.revoke("x")
        self.checkpoint()
        for f in files.values():
            shutil.copyfile(f, str(f) + ".new")
        for which in (("journal",), ("witness",), ("journal", "witness")):
            with self.subTest(which):
                for name, f in files.items():
                    shutil.copyfile(str(f) + (".old" if name in which else ".new"), f)
                with self.assertRaises(Denied):
                    self.dispatch()
        self.assertEqual(self.p.calls, 0)

    def test_concurrent_checkpoints_keep_anchor_and_witness_aligned(self):
        self.ready()
        def one(_):
            client = WitnessClient(Witness(self.root / "witness.sqlite", self.wkey, journal=self.path),
                                   Anchor(self.root / "anchor.json"))
            try:
                return client.append(snapshot(self.path), client.latest()[3]) and 1
            except Denied:
                return 0
        with ThreadPoolExecutor(max_workers=8) as pool:
            won = sum(pool.map(one, range(40)))
        self.assertGreaterEqual(won, 1)
        self.assertEqual(self.w.latest()[0], 1 + won)
        self.assertEqual(self.anchor.read(), (self.w.latest()[0], self.w.latest()[3]))

    def test_concurrent_publication_never_moves_the_anchor_back(self):
        self.anchor.publish(1, "1" * 64)
        def one(seq):
            try:
                Anchor(self.root / "anchor.json").publish(seq, f"{seq:064x}")
            except Denied:
                pass
        for _ in range(5):
            top = self.anchor.read()[0]
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(one, [top + 1, top, top + 2, top + 1, top + 3, top + 1]))
            self.assertGreater(self.anchor.read()[0], top)

    def test_slow_publisher_cannot_overwrite_a_newer_anchor(self):
        path = self.root / "anchor.json"
        self.anchor.publish(1, "1" * 64)
        slow, read, others = Anchor(path), Anchor(path).read, []
        def newer():
            Anchor(path).publish(2, "2" * 64)
            Anchor(path).publish(3, "3" * 64)
        def read_then_stall():
            value = read()
            others.append(Thread(target=newer))
            others[0].start()
            others[0].join(0.3)      # without the lock the newer publications finish here
            return value
        slow.read = read_then_stall
        slow.publish(2, "2" * 64)
        others[0].join(10)
        self.assertEqual(self.anchor.read(), (3, "3" * 64))

class A04EgressBoundary(Base):
    # OPEN. A local check cannot be atomic with an external call; see
    # docs/governance/DEPLOYMENT_A04_EGRESS_BOUNDARY_OFFLINE_V1.md.
    @unittest.expectedFailure
    def test_open_revocation_after_final_check_should_block_send(self):
        self.ready()
        j = self.journal(hooks={"dispatch:pre_egress": lambda: self.j.revoke("g")})
        try:
            self.dispatch(journal=j)
        except Denied:
            pass
        self.assertEqual(self.p.calls, 0)

    def test_revocation_in_the_window_is_not_reported_as_clean(self):
        # What does hold today: the send happened once, is recorded, and is never repeated.
        self.ready()
        j = self.journal(hooks={"dispatch:pre_egress": lambda: self.j.revoke("g")})
        self.assertEqual(self.dispatch(journal=j), "PROVIDER_ACCEPTED")
        with self.assertRaises(Denied):
            self.dispatch()
        self.assertEqual(self.p.calls, 1)

class A05GateTypes(Base):
    INTS = ("policy_epoch", "gate_version", "revocation_version", "generation", "clock", "grant_expires", "evidence_until")

    def verify(self, gate, now=1, revocations=1):
        verify_gate(gate, self.gkey.public_key(), policy_epoch=1, generation=1, now=now,
                    revocation_version=revocations, scope=SCOPE)

    def signed(self, **changes):
        # Every integer is 1 where True == 1 would otherwise satisfy the comparison.
        fields = dict(revocation_version=1, clock=1, grant_expires=100, evidence_until=100)
        return self.gate(1, **{**fields, **changes})

    def test_correct_gate_accepted(self):
        self.verify(self.signed())

    def test_signed_wrong_types_refused(self):
        for name in self.INTS:
            for value in (True, "1", -1, None):
                with self.subTest(field=name, value=value), self.assertRaisesRegex(Denied, "type or range: " + name):
                    self.verify(self.signed(**{name: value}))
            # Floats cannot be signed canonically; an unsigned one must not get past the type check either.
            with self.subTest(field=name, value=1.0), self.assertRaisesRegex(Denied, "type or range: " + name):
                self.verify(replace(self.signed(), **{name: 1.0}))

    def test_boolean_gate_cannot_reserve(self):
        self.j.revoke("x")
        gate = self.gate(1, policy_epoch=True, gate_version=True, revocation_version=True, clock=True, generation=True)
        with self.assertRaisesRegex(Denied, "type or range"):
            self.j.reserve(self.g, self.key.sign(payload(self.g)), SCOPE, 1, gate=gate)
        with closing(sqlite3.connect(self.path)) as c:
            self.assertEqual(c.execute("SELECT count(*) FROM attempts").fetchone()[0], 0)

    def test_out_of_range_times_refused(self):
        for name in ("clock", "grant_expires", "evidence_until"):
            with self.subTest(name), self.assertRaisesRegex(Denied, "type or range: " + name):
                self.verify(self.signed(**{name: MAX_TIME + 1}))

    def test_unsupported_version_and_scope_refused(self):
        with self.assertRaisesRegex(Denied, "does not authorize"):
            self.verify(self.signed(gate_version=2))
        for scope in (replace(SCOPE, sha=1), replace(SCOPE, service="")):
            with self.subTest(scope), self.assertRaisesRegex(Denied, "type or range: scope"):
                self.verify(self.signed(scope=scope))
        with self.assertRaisesRegex(Denied, "type or range: scope"):
            self.verify(replace(self.signed(), scope={"sha": "a" * 40}))

    def test_boolean_context_refused(self):
        with self.assertRaisesRegex(Denied, "context type"):
            self.verify(self.signed(), now=True)
        with self.assertRaisesRegex(Denied, "journal configuration"):
            self.journal(policy_epoch=True)

if __name__ == "__main__":
    unittest.main()
