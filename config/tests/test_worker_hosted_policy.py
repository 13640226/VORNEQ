"""Pure candidate policy checks, not a hosted attestation."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest import TestCase

from scripts import worker_hosted_policy as p
from scripts.worker_release_governance import Hold, SERVICE, WEB_SERVICE

NOW = datetime(2026, 11, 29, 4, 0, tzinfo=timezone.utc)


def observation():
    return p.RuntimeObservation(
        workspace=p.WORKSPACE, worker_service=SERVICE, web_service=WEB_SERVICE,
        old_deployment="dep-old-001", old_sha="b"*40, target_sha="a"*40, web_sha="a"*40,
        barrier_id="barrier-001", epoch=1, observed_at=NOW.isoformat().replace("+00:00", "Z"),
        auto_deploy_off=True, platform_restart_barrier=True, inventory_complete=True,
        old_processes=0, legacy_consumers=0, active_jobs=0, unresolved_reservations=0,
        gates_closed=True, backup_verified=True, schema_verified=True,
        receipt_resource=p.RECEIPT_SERVICE, receipt_database=p.RECEIPT_DB,
        receipt_acl_verified=True, independent_witness_verified=True)


class HostedPolicyTests(TestCase):
    def test_candidate_never_live(self):
        self.assertEqual(p.validate_runtime_candidate(observation(), NOW),
                         "SYNTHETIC_POLICY_PASS_LIVE_HOLD")

    def test_all_missing_proofs_refused(self):
        for field in ("auto_deploy_off", "platform_restart_barrier", "inventory_complete",
                      "gates_closed", "backup_verified", "schema_verified", "receipt_acl_verified",
                      "independent_witness_verified"):
            with self.subTest(field=field), self.assertRaises(Hold):
                p.validate_runtime_candidate(replace(observation(), **{field: False}), NOW)
        for field in ("old_processes", "legacy_consumers", "active_jobs", "unresolved_reservations"):
            for value in (1, False, None):
                with self.subTest(field=field, value=value), self.assertRaises(Hold):
                    p.validate_runtime_candidate(replace(observation(), **{field: value}), NOW)

    def test_drift_and_time(self):
        for field, value in (("workspace", "other"), ("worker_service", WEB_SERVICE),
                             ("receipt_database", p.OLD_DB), ("receipt_resource", "other"),
                             ("web_sha", "c"*40), ("old_sha", "a"*40), ("epoch", True),
                             ("epoch", 0), ("barrier_id", ""), ("old_deployment", "")):
            with self.subTest(field=field), self.assertRaises(Hold):
                p.validate_runtime_candidate(replace(observation(), **{field: value}), NOW)
        for when in (NOW + timedelta(seconds=61), NOW - timedelta(seconds=1)):
            with self.assertRaises(Hold):
                p.validate_runtime_candidate(observation(), when)

    def test_render_metadata_never_proves_runtime(self):
        service = dict(id=SERVICE, ownerId=p.WORKSPACE, autoDeploy="no",
                       autoDeployTrigger="off", suspended="not_suspended",
                       serviceDetails={"envSpecificDetails": {
                           "startCommand": "python manage.py run_image_jobs || sleep infinity",
                           "buildCommand": "bash scripts/build_ai_staging.sh"}})
        db = {"id": p.RECEIPT_SERVICE}
        found = p.audit_render_metadata(service, {"status": "live"}, db)
        self.assertIn("WORKER_STARTUP_HEALTH_UNPROVEN", found)
        self.assertIn("WORKER_BUILD_PARITY_UNPROVEN", found)
        self.assertIn("WORKER_NOT_VERIFIED_SUSPENDED", found)
        service["suspended"] = "suspended"
        service["serviceDetails"]["envSpecificDetails"] = {
            "startCommand": "python manage.py run_image_jobs",
            "buildCommand": "bash scripts/build_ai_worker.sh"}
        found = p.audit_render_metadata(service, {"status": "live"}, db)
        self.assertIn("PROCESS_INVENTORY_UNPROVEN", found)
        self.assertIn("RESTART_BARRIER_UNPROVEN", found)
        self.assertIn("RECEIPT_SQL_ACL_UNPROVEN", found)
        with self.assertRaises(Hold):
            p.audit_render_metadata(service, {}, {"id": "wrong"})

    def test_witness_binding(self):
        self.assertEqual(p.validate_witness_binding("auth-001", "a"*40, 1, "b"*64)[2], 1)
        for args in (("", "a"*40, 1, "b"*64), ("auth-001", "a"*7, 1, "b"*64),
                     ("auth-001", "a"*40, True, "b"*64), ("auth-001", "a"*40, 2, "b"*64),
                     ("auth-001", "a"*40, 1, "b"*63)):
            with self.assertRaises(Hold):
                p.validate_witness_binding(*args)
