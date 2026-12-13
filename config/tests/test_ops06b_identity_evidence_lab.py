"""Offline evidence checks; no authentication requests or real secrets."""
import copy
import unittest

from scripts import ops06b_identity_evidence_lab as lab
from scripts.worker_release_governance import Hold


def pins(role="writer"):
    return lab.Pins(role, 11 if role == "writer" else 12,
                    21 if role == "writer" else 22, 31, 41,
                    "lab-anchor-" + role, "lab-owner/lab-anchor")


def evidence(role="writer"):
    p = pins(role)
    perms = lab.ROLE_PERMISSIONS[role].copy()
    app = dict(id=p.app_id, slug=p.slug, owner={"id": p.owner_id},
               permissions=perms.copy(), events=[], public=False)
    inst = dict(id=p.installation_id, app_id=p.app_id, account={"id": p.owner_id},
                permissions=perms.copy(), repository_selection="selected", suspended_at=None)
    repo = dict(id=p.repository_id, full_name=p.repository, private=True, archived=False)
    return p, app, [inst], copy.deepcopy(inst), repo


def policies():
    details = []
    effective = []
    for rid, kinds in ((51, lab.IMMUTABLE_RULES), (52, lab.HOLD_RULES)):
        details.append(dict(id=rid, target="branch", enforcement="active", bypass_actors=[],
                            conditions={"ref_name": {"include": ["refs/heads/anchor"], "exclude": []}},
                            rules=[{"type": k} for k in sorted(kinds)]))
        effective.extend(dict(ruleset_id=rid, type=k, ruleset_source_type="Repository",
                              ruleset_source="lab-owner/lab-anchor") for k in sorted(kinds))
    return details, effective


def acl():
    return dict(owner_matches=True, inheritance_disabled=True, extra_aces=0,
                allowed_principals=["fixture-owner", "SYSTEM"], reparse=False, parent_protected=True)


class EvidenceTests(unittest.TestCase):
    def test_writer_and_observer_valid_only_as_fixtures(self):
        for role in ("writer", "observer"):
            result = lab.validate_identity(*evidence(role))
            self.assertEqual(result["authorization"], "HOLD")
            self.assertEqual(result["token_scope"], "UNVERIFIED")
            self.assertEqual(result["installation_repository_count"], "UNVERIFIED")
        lab.verify_pair(pins(), pins("observer"))

    def test_missing_visibility_remains_unknown(self):
        e = evidence()
        del e[1]["public"]
        self.assertEqual(lab.validate_identity(*e)["app_visibility"], "UNKNOWN")
        e[1]["public"] = None
        self.assertEqual(lab.validate_identity(*e)["app_visibility"], "UNKNOWN")

    def test_public_and_malformed_visibility_denied(self):
        for value in (True, "false", 0):
            e = evidence()
            e[1]["public"] = value
            with self.assertRaises(Hold):
                lab.validate_identity(*e)

    def test_app_pins_and_permissions(self):
        for field, value in (("id", 12), ("id", True), ("slug", "other"),
                             ("owner", {"id": 32}), ("events", ["push"]),
                             ("permissions", {"contents": "write", "administration": "write"})):
            e = evidence()
            e[1][field] = value
            with self.subTest(field=field), self.assertRaises(Hold):
                lab.validate_identity(*e)

    def test_observer_write_denied(self):
        e = evidence("observer")
        e[1]["permissions"]["contents"] = "write"
        with self.assertRaises(Hold):
            lab.validate_identity(*e)

    def test_installation_count(self):
        for count in (0, 2):
            e = list(evidence())
            e[2] = e[2] * count
            with self.assertRaises(Hold):
                lab.validate_identity(*e)

    def test_both_installation_observations(self):
        for field, value in (("id", 22), ("app_id", 12), ("account", {"id": 32}),
                             ("repository_selection", "all"), ("permissions", {}),
                             ("suspended_at", "fixture-suspended")):
            for index in (2, 3):
                e = evidence()
                (e[index][0] if index == 2 else e[index])[field] = value
                with self.subTest(field=field, index=index), self.assertRaises(Hold):
                    lab.validate_identity(*e)

    def test_missing_suspension_field(self):
        e = evidence()
        del e[2][0]["suspended_at"]
        with self.assertRaises(Hold):
            lab.validate_identity(*e)

    def test_repository_identity(self):
        for field, value in (("id", 42), ("full_name", "other/repo"),
                             ("private", False), ("archived", True)):
            e = evidence()
            e[4][field] = value
            with self.assertRaises(Hold):
                lab.validate_identity(*e)

    def test_pair_separation(self):
        for app_id, inst_id, owner_id, repo_id in ((11, 22, 31, 41), (12, 21, 31, 41),
                                                 (12, 22, 32, 41), (12, 22, 31, 42)):
            other = lab.Pins("observer", app_id, inst_id, owner_id, repo_id,
                             "lab-anchor-observer", "lab-owner/lab-anchor")
            with self.assertRaises(Hold):
                lab.verify_pair(pins(), other)

    def test_nonfixture_pin_denied(self):
        with self.assertRaises(Hold):
            lab.Pins("writer", 11, 21, 31, 41, "real-slug", "real/repo")

    def test_json_rejects_bad_inputs(self):
        for raw in (b"", b'{"a":1,"a":2}', b'{"n":NaN}', b'{"n":Infinity}',
                    b"bad", b"\xff", b"x" * (lab.MAX_BODY + 1)):
            with self.assertRaises(Hold):
                lab.parse_observation(raw)
        self.assertEqual(lab.parse_observation(b'{"a":1}'), {"a": 1})

    def test_acl_fixture_and_bad_acl(self):
        self.assertEqual(lab.validate_acl_observation(acl()), "FIXTURE_ACL_MATCH")
        for field, value in (("owner_matches", False), ("inheritance_disabled", False),
                             ("extra_aces", 1), ("extra_aces", False),
                             ("allowed_principals", ["SYSTEM", "fixture-owner", "other"]),
                             ("reparse", True), ("parent_protected", False)):
            e = acl()
            e[field] = value
            with self.assertRaises(Hold):
                lab.validate_acl_observation(e)

    def test_rules_fixture(self):
        self.assertEqual(lab.validate_provisioning_rules(*policies(), 51, 52),
                         "FIXTURE_PROVISIONING_HOLD_MATCH")

    def test_rule_policy_drift(self):
        for field, value in (("enforcement", "disabled"), ("target", "tag"),
                             ("bypass_actors", [{"actor_id": 1}]), ("conditions", {}),
                             ("id", 53), ("rules", [{"type": "deletion"}])):
            d, e = policies()
            d[0][field] = value
            with self.assertRaises(Hold):
                lab.validate_provisioning_rules(d, e, 51, 52)

    def test_effective_rules_drift(self):
        for field, value in (("ruleset_id", 53), ("type", "other"),
                             ("ruleset_source", "other/repo"),
                             ("ruleset_source_type", "Organization")):
            d, e = policies()
            e[0][field] = value
            with self.assertRaises(Hold):
                lab.validate_provisioning_rules(d, e, 51, 52)

    def test_effective_rule_duplicate_or_missing(self):
        d, e = policies()
        for bad in (e[:-1], e[:-1] + [e[0]]):
            with self.assertRaises(Hold):
                lab.validate_provisioning_rules(d, bad, 51, 52)
