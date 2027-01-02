"""R5.1 grant wire contract (section 5) validation tests. Workstream A3, synthetic offline.

Each test targets one rule of the proposed contract. Failures are expected to be GrantError or
ValueError (the canonical layer refuses duplicates, floats and non-canonical bytes).
"""
import base64
import json
import unittest
from datetime import datetime, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from scripts.deployment_canonical_offline import canonical_bytes
from scripts.deployment_grant_schema_offline import (
    GRANT_DOMAIN, GrantError, validate_payload, validate_envelope, envelope_for,
)

NOW = int(datetime(2026, 12, 31, 10, 5, tzinfo=timezone.utc).timestamp())

def base(**overrides):
    p = {
        "schema_version": "1.1",
        "protocol_domain": "VORNEQ-DEPLOY-GRANT-V1",
        "signature_profile": "Ed25519/JCS-V1",
        "key_epoch": 1,
        "policy_epoch": 7,
        "authorization_id": "3f2b9c1e-6a4d-4e8f-9b2a-1c3d5e7f9a0b",
        "nonce": "7a1c2e3f-4b5d-4c6e-8f9a-0b1c2d3e4f50",
        "owner_key_id": "owner-key-1",
        "owner_account_id": "199411505",
        "repository_id": "1353191076",
        "repository_full_name": "13640226/VORNEQ",
        "environment": "staging",
        "provider": "render",
        "workspace_id": "tea-da71asm1egvs73f1fec0",
        "service_id": "srv-dbm7dvc9v7es7393g70g",
        "commit_sha": "a" * 40,
        "tree_sha": "b" * 40,
        "artifact_digest": "sha256:" + "c" * 64,
        "config_manifest_digest": "sha256:" + "d" * 64,
        "evidence_manifest_digest": "sha256:" + "e" * 64,
        "evaluator_digest": "sha256:" + "f" * 64,
        "operation": "DEPLOY",
        "reason_code": "SECURITY_FIX",
        "incident_ref": None,
        "grant_intent": "DIRECT_ACTIVE",
        "issued_at": "2026-12-31T10:00:00Z",
        "not_before": "2026-12-31T10:00:00Z",
        "expires_at": "2026-12-31T10:20:00Z",
    }
    p.update(overrides)
    return p

class GrantContractTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.pub = self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.registry = {"owner-key-1": (1, self.pub)}

    def accept(self, payload, **kw):
        return validate_envelope(envelope_for(payload, self.key), self.registry, now=NOW, **kw)

    def test_valid_direct_active_is_admissible(self):
        out = self.accept(base(), direct_active_authorized=True)
        self.assertTrue(out["admissible"])

    def test_conditional_is_never_admissible(self):
        out = self.accept(base(grant_intent="CONDITIONAL"))
        self.assertFalse(out["admissible"])

    def test_direct_active_requires_adopted_authorization(self):
        with self.assertRaises(GrantError):
            validate_payload(base(), direct_active_authorized=False)

    def test_missing_field_rejected(self):
        p = base()
        del p["nonce"]
        with self.assertRaises(GrantError):
            validate_payload(p, direct_active_authorized=True)

    def test_unknown_field_rejected(self):
        with self.assertRaises(GrantError):
            validate_payload(base(extra="x"), direct_active_authorized=True)

    def test_schema_version_must_be_exact(self):
        with self.assertRaises(GrantError):
            validate_payload(base(schema_version="1.0"), direct_active_authorized=True)

    def test_signature_profile_must_be_exact(self):
        with self.assertRaises(GrantError):
            validate_payload(base(signature_profile="Ed25519/JCS-V2"), direct_active_authorized=True)

    def test_float_epoch_rejected_by_canonical_layer(self):
        with self.assertRaises(ValueError):
            envelope_for(base(policy_epoch=7.0), self.key)

    def test_epoch_out_of_safe_range_rejected(self):
        with self.assertRaises(GrantError):
            validate_payload(base(policy_epoch=2**53), direct_active_authorized=True)

    def test_uuid_must_be_lowercase_v4(self):
        with self.assertRaises(GrantError):
            validate_payload(base(authorization_id="3F2B9C1E-6A4D-4E8F-9B2A-1C3D5E7F9A0B"), direct_active_authorized=True)

    def test_commit_sha_must_be_full_40_hex(self):
        with self.assertRaises(GrantError):
            validate_payload(base(commit_sha="abc123"), direct_active_authorized=True)

    def test_artifact_digest_requires_typed_prefix(self):
        with self.assertRaises(GrantError):
            validate_payload(base(artifact_digest="c" * 64), direct_active_authorized=True)

    def test_owner_account_id_no_leading_zero(self):
        with self.assertRaises(GrantError):
            validate_payload(base(owner_account_id="0199411505"), direct_active_authorized=True)

    def test_deploy_requires_reason_code(self):
        with self.assertRaises(GrantError):
            validate_payload(base(reason_code=None), direct_active_authorized=True)

    def test_deploy_rejects_incident_ref(self):
        with self.assertRaises(GrantError):
            validate_payload(base(incident_ref="INC-1"), direct_active_authorized=True)

    def test_redeploy_denied_without_exception_policy(self):
        p = base(operation="REDEPLOY", reason_code="RECOVER", incident_ref="INC-42")
        with self.assertRaises(GrantError):
            validate_payload(p, direct_active_authorized=True, adopted_exception_policy=False)

    def test_rollback_accepted_only_with_exception_policy_and_exact_incident(self):
        p = base(operation="ROLLBACK", reason_code="ROLLBACK_SECURITY", incident_ref="INC-42")
        self.assertEqual(validate_payload(p, direct_active_authorized=True, adopted_exception_policy=True), "DIRECT_ACTIVE")
        with self.assertRaises(GrantError):
            validate_payload(base(operation="ROLLBACK", reason_code="R", incident_ref=None),
                             direct_active_authorized=True, adopted_exception_policy=True)

    def test_timestamp_with_offset_rejected(self):
        with self.assertRaises(GrantError):
            validate_payload(base(issued_at="2026-12-31T10:00:00+00:00"), direct_active_authorized=True)

    def test_timestamp_with_non_ascii_digits_rejected(self):
        for field in ("issued_at", "not_before", "expires_at"):
            for year in ("\u0662\u0660\u0662\u0666", "\uff12\uff10\uff12\uff16", "202\u06f6"):
                with self.subTest(field=field, year=year):
                    value = year + base()[field][4:]
                    with self.assertRaisesRegex(GrantError, "timestamp format: " + field):
                        self.accept(base(**{field: value}), direct_active_authorized=True)

    def test_timestamp_with_fraction_rejected(self):
        with self.assertRaises(GrantError):
            validate_payload(base(issued_at="2026-12-31T10:00:00.000Z"), direct_active_authorized=True)

    def test_inverted_validity_interval_rejected(self):
        with self.assertRaises(GrantError):
            validate_payload(base(expires_at="2026-12-31T09:59:00Z"), direct_active_authorized=True)

    def test_ttl_above_proposed_bound_rejected(self):
        with self.assertRaises(GrantError):
            validate_payload(base(expires_at="2026-12-31T11:00:00Z"), direct_active_authorized=True)

    def test_not_yet_valid_rejected(self):
        with self.assertRaises(GrantError):
            validate_envelope(envelope_for(base(), self.key), self.registry, now=NOW - 3600,
                              direct_active_authorized=True)

    def test_expired_rejected(self):
        with self.assertRaises(GrantError):
            validate_envelope(envelope_for(base(), self.key), self.registry, now=NOW + 3600,
                              direct_active_authorized=True)

    def test_wrong_signing_key_rejected(self):
        other = Ed25519PrivateKey.generate()
        env = envelope_for(base(), other)
        with self.assertRaises(GrantError):
            validate_envelope(env, self.registry, now=NOW, direct_active_authorized=True)

    def test_unenrolled_key_id_rejected(self):
        with self.assertRaises(GrantError):
            validate_envelope(envelope_for(base(owner_key_id="other-key"), self.key),
                              self.registry, now=NOW, direct_active_authorized=True)

    def test_key_epoch_must_match_enrolled_epoch(self):
        with self.assertRaises(GrantError):
            validate_envelope(envelope_for(base(key_epoch=2), self.key), self.registry,
                              now=NOW, direct_active_authorized=True)

    def test_signature_without_domain_prefix_rejected(self):
        p = base()
        sig = self.key.sign(canonical_bytes(p))                  # missing GRANT_DOMAIN
        env = canonical_bytes({"payload": p, "signature": base64.urlsafe_b64encode(sig).rstrip(b"=").decode()})
        with self.assertRaises(GrantError):
            validate_envelope(env, self.registry, now=NOW, direct_active_authorized=True)

    def test_padded_signature_rejected(self):
        p = base()
        sig = self.key.sign(GRANT_DOMAIN + canonical_bytes(p))
        padded = base64.urlsafe_b64encode(sig).decode()          # keeps '=' padding
        env = canonical_bytes({"payload": p, "signature": padded})
        with self.assertRaises(GrantError):
            validate_envelope(env, self.registry, now=NOW, direct_active_authorized=True)

    def test_signature_wrong_length_rejected(self):
        p = base()
        short = base64.urlsafe_b64encode(self.key.sign(GRANT_DOMAIN + canonical_bytes(p))[:63]).rstrip(b"=").decode()
        env = canonical_bytes({"payload": p, "signature": short})
        with self.assertRaises(GrantError):
            validate_envelope(env, self.registry, now=NOW, direct_active_authorized=True)

    def test_envelope_extra_member_rejected(self):
        env = envelope_for(base(), self.key)
        doc = json.loads(env.decode("utf-8"))
        doc["extra"] = 1
        with self.assertRaises(GrantError):
            validate_envelope(canonical_bytes(doc), self.registry, now=NOW, direct_active_authorized=True)

    def test_duplicate_key_in_envelope_rejected(self):
        p = base()
        raw = b'{"payload":' + canonical_bytes(p) + b',"signature":"AAAA","signature":"AAAA"}'
        with self.assertRaises(ValueError):
            validate_envelope(raw, self.registry, now=NOW, direct_active_authorized=True)

    def test_non_canonical_envelope_bytes_rejected(self):
        env = envelope_for(base(), self.key)
        spaced = json.dumps(json.loads(env.decode("utf-8"))).encode("utf-8")
        with self.assertRaises(ValueError):
            validate_envelope(spaced, self.registry, now=NOW, direct_active_authorized=True)

    def test_enrolled_public_key_must_be_32_bytes(self):
        reg = {"owner-key-1": (1, self.pub[:31])}
        with self.assertRaises(GrantError):
            validate_envelope(envelope_for(base(), self.key), reg, now=NOW, direct_active_authorized=True)

if __name__ == "__main__":
    unittest.main()
