"""FIX-B: durable lease, fencing and crash boundary tests (no real provider)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
import time
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connections, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from apps.ai_core.image_generation import leases, service
from apps.ai_core.image_generation.leases import ImageLease, StaleImageLease, recover_expired
from apps.ai_core.models import AIImageJob as J
from apps.ai_core.tests import test_image_settlement_v1 as fixtures
from apps.ai_ledger.service import LedgerUnavailable, Reservation


class Crash(BaseException):
    """Simulated process death; must not be caught as a provider error."""


def claim(job):
    with transaction.atomic():
        return ImageLease.claim(J.objects.select_for_update().get(pk=job.pk))


def expire(job):
    J.objects.filter(pk=job.pk).update(lease_until=timezone.now() - timedelta(seconds=1))


def make_job(owner, provider="mock", **extra):
    return J.objects.create(owner=owner, prompt="synthetic lab prompt", prompt_digest="0" * 64,
                            model_id="mock" if provider == "mock" else fixtures.MODEL,
                            provider=provider, **extra)


class ImageLeaseTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="ops02-lease-owner")

    def test_claim_and_heartbeat_use_db_fencing(self):
        job = make_job(self.owner)
        lease = claim(job)
        job.refresh_from_db()
        self.assertEqual((job.status, job.attempts, job.fencing_token, job.worker_id),
                         (J.STATUS_RUNNING, 1, 1, lease.worker_id))
        self.assertIsNotNone(job.claimed_at)
        self.assertIsNotNone(job.heartbeat_at)
        self.assertIsNotNone(job.lease_until)
        J.objects.filter(pk=job.pk).update(lease_until=timezone.now() + timedelta(seconds=30))
        lease.heartbeat()
        job.refresh_from_db()
        self.assertGreater(job.lease_until, timezone.now() + timedelta(seconds=120))
        lease.finish(J.STATUS_FAILED, error_code="synthetic")
        job.refresh_from_db()
        self.assertEqual((job.status, job.prompt, job.lease_until), (J.STATUS_FAILED, "", None))
        with self.assertRaises(StaleImageLease):
            lease.heartbeat()

    def test_heartbeat_cannot_extend_past_absolute_deadline(self):
        job = make_job(self.owner)
        lease = claim(job)
        claimed = timezone.now() - timedelta(seconds=leases.MAX_JOB_SECONDS - 30)
        J.objects.filter(pk=job.pk).update(claimed_at=claimed)
        lease.heartbeat()
        job.refresh_from_db()
        self.assertLessEqual(job.lease_until, claimed + timedelta(seconds=leases.MAX_JOB_SECONDS, milliseconds=1))

    def test_legacy_insert_has_database_defaults(self):
        from django.db.migrations.loader import MigrationLoader
        old_apps = MigrationLoader(connections["default"]).project_state(
            [("ai_core", "0006_message_feedback")]).apps
        old = old_apps.get_model("ai_core", "AIImageJob")
        row = old.objects.create(owner_id=self.owner.pk, prompt="legacy lab",
                                 prompt_digest="0" * 64, model_id="mock", provider="mock")
        job = J.objects.get(pk=row.pk)
        self.assertEqual((job.worker_id, job.fencing_token, job.ledger_state, job.lease_until),
                         ("", 0, J.LEDGER_NONE, None))

    def test_wrong_owner_token_and_expired_worker_cannot_write(self):
        job = make_job(self.owner)
        lease = claim(job)
        for invalid in (ImageLease(job.pk, "wrong-worker", lease.token),
                        ImageLease(job.pk, lease.worker_id, lease.token + 1)):
            with self.assertRaises(StaleImageLease):
                invalid.finish(J.STATUS_COMPLETED)
        expire(job)
        with self.assertRaises(StaleImageLease):
            lease.heartbeat()
        self.assertEqual(recover_expired(), 1)
        with self.assertRaises(StaleImageLease):
            lease.write(storage_key="forbidden")
        job.refresh_from_db()
        self.assertEqual((job.status, job.fencing_token, job.storage_key), (J.STATUS_FAILED, 2, ""))

    def test_recovery_is_conservative_idempotent_and_never_touches_ledger(self):
        mock = make_job(self.owner)
        clean_paid = make_job(self.owner, "openai")
        paid = make_job(self.owner, "openai")
        active = make_job(self.owner)
        legacy = make_job(self.owner, "openai", status=J.STATUS_RUNNING)
        for job in (mock, clean_paid, paid, active):
            lease = claim(job)
            if job == paid:
                rid = uuid.uuid4()
                lease.write(reservation_id=rid, ledger_state=J.LEDGER_RESERVING)
            if job != active:
                expire(job)
        with (patch("apps.ai_ledger.service.settle") as settle,
              patch("apps.ai_ledger.service.release") as release,
              patch("apps.ai_ledger.service.reserve_with_config") as reserve):
            self.assertEqual(recover_expired(provider="mock"), 1)
            self.assertEqual(recover_expired(provider="openai"), 2)
            self.assertEqual(recover_expired(), 0)
            for call in (settle, release, reserve):
                call.assert_not_called()
        for job in (mock, clean_paid, paid, active, legacy):
            job.refresh_from_db()
        self.assertEqual((mock.status, clean_paid.status), (J.STATUS_FAILED, J.STATUS_FAILED))
        self.assertEqual((paid.status, paid.ledger_state, paid.reservation_id),
                         (J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED, rid))
        self.assertEqual((active.status, legacy.status, legacy.fencing_token),
                         (J.STATUS_RUNNING, J.STATUS_RUNNING, 0))
        self.assertEqual(paid.prompt, "")
        self.assertNotIn("image_url", service.serialize_job(paid))

    def test_previously_attempted_queued_job_is_not_replayed(self):
        job = make_job(self.owner, "openai", attempts=1)
        with (patch.object(service, "enabled", return_value=True),
              patch.object(service, "actor_allowed", return_value=True),
              patch("apps.ai_ledger.service.reserve_with_config") as reserve,
              patch.object(service, "OpenAIImageProvider") as provider):
            self.assertIsNone(service.process_next_image_job())
            reserve.assert_not_called()
            provider.assert_not_called()
        with self.assertRaises(StaleImageLease):
            claim(job)

    def test_fenced_running_requires_a_lease(self):
        from django.db import IntegrityError
        job = make_job(self.owner)
        with self.assertRaises(IntegrityError), transaction.atomic():
            J.objects.filter(pk=job.pk).update(status=J.STATUS_RUNNING, fencing_token=1)


class PaidCrashBoundaryTests(fixtures.ImageSettlementWorkerTests):
    def assert_reaped(self, job, expected, ledger_state=None):
        expire(job)
        self.assertEqual(recover_expired(), 1)
        job.refresh_from_db()
        self.assertEqual(job.status, expected)
        self.assertEqual(job.attempts, 1)
        self.assertEqual(job.prompt, "")
        if ledger_state is not None:
            self.assertEqual(job.ledger_state, ledger_state)
        self.assertNotIn("image_url", service.serialize_job(job))
        self.assertEqual(recover_expired(), 0)

    def test_crash_after_claim_before_intent(self):
        job = self.make_job()
        with self.isolated_worker() as (reserve, settle, provider):
            with patch.object(service, "image_storage", side_effect=Crash):
                with self.assertRaises(Crash):
                    service.process_next_image_job()
            self.assert_reaped(job, J.STATUS_FAILED, J.LEDGER_NONE)
            self.assertIsNone(service.process_next_image_job())
            reserve.assert_not_called()
            settle.assert_not_called()
            provider.return_value.generate.assert_not_called()

    def test_commit_ack_lost_preserves_preallocated_reservation(self):
        job = self.make_job()

        def lost(*args, **kwargs):
            job.refresh_from_db()
            self.assertEqual(job.reservation_id, kwargs["reservation_id"])
            self.assertEqual(job.ledger_state, J.LEDGER_RESERVING)
            raise LedgerUnavailable("synthetic commit ACK loss")

        with self.isolated_worker() as (reserve, settle, provider):
            reserve.side_effect = lost
            self.assertEqual(service.process_next_image_job(), job.pk)
            job.refresh_from_db()
            self.assertEqual((job.status, job.ledger_state),
                             (J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED))
            self.assertEqual(job.reservation_id, reserve.call_args.kwargs["reservation_id"])
            self.assertIsNone(service.process_next_image_job())
            reserve.assert_called_once()
            settle.assert_not_called()
            provider.return_value.generate.assert_not_called()

    def test_crash_inside_reservation_boundary(self):
        job = self.make_job()

        def crash(*args, **kwargs):
            job.refresh_from_db()
            self.assertEqual(job.reservation_id, kwargs["reservation_id"])
            raise Crash()

        with self.isolated_worker() as (reserve, settle, provider):
            reserve.side_effect = crash
            with self.assertRaises(Crash):
                service.process_next_image_job()
            self.assert_reaped(job, J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED)
            self.assertEqual(job.reservation_id, reserve.call_args.kwargs["reservation_id"])
            self.assertIsNone(service.process_next_image_job())
            reserve.assert_called_once()
            settle.assert_not_called()
            provider.return_value.generate.assert_not_called()

    def test_mismatched_reservation_cannot_authorize_provider(self):
        job = self.make_job()
        with self.isolated_worker() as (reserve, settle, provider):
            reserve.side_effect = lambda *a, **k: Reservation(uuid.uuid4(), 1000, 5, 30)
            self.assertEqual(service.process_next_image_job(), job.pk)
            job.refresh_from_db()
            self.assertEqual((job.status, job.ledger_state),
                             (J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED))
            self.assertEqual(job.reservation_id, reserve.call_args.kwargs["reservation_id"])
            provider.return_value.generate.assert_not_called()
            settle.assert_not_called()

    def test_crash_after_provider_before_storage(self):
        job = self.make_job()
        with self.isolated_worker() as (reserve, settle, provider):
            with patch.object(service, "store_image", side_effect=Crash):
                with self.assertRaises(Crash):
                    service.process_next_image_job()
            self.assert_reaped(job, J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED)
            self.assertIsNotNone(job.dispatch_intent_at)
            self.assertIsNone(service.process_next_image_job())
            provider.return_value.generate.assert_called_once()
            reserve.assert_called_once()
            settle.assert_not_called()

    def test_crash_after_storage_before_settlement_ack(self):
        job = self.make_job()

        def crash(*args, **kwargs):
            job.refresh_from_db()
            self.assertTrue(job.storage_key)
            raise Crash()

        with self.isolated_worker() as (reserve, settle, provider):
            settle.side_effect = crash
            with self.assertRaises(Crash):
                service.process_next_image_job()
            self.assert_reaped(job, J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED)
            self.assertTrue(job.storage_key)
            self.assertIsNone(service.process_next_image_job())
            settle.assert_called_once()
            provider.return_value.generate.assert_called_once()

    def test_lease_lost_during_external_call_blocks_late_completion(self):
        job = self.make_job()
        with self.isolated_worker() as (reserve, settle, provider):
            output = provider.return_value.generate.return_value

            def late(*args, **kwargs):
                expire(job)
                self.assertEqual(recover_expired(), 1)
                return output

            provider.return_value.generate.side_effect = late
            with patch.object(service, "store_image") as store:
                self.assertIsNone(service.process_next_image_job())
                store.assert_not_called()
            job.refresh_from_db()
            self.assertEqual((job.status, job.ledger_state),
                             (J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED))
            self.assertIsNone(service.process_next_image_job())
            settle.assert_not_called()
            provider.return_value.generate.assert_called_once()

    def test_fence_is_rechecked_after_moderation_before_image_dispatch(self):
        job = self.make_job()
        with self.isolated_worker() as (_, settle, provider):
            def after_moderation(*args, **kwargs):
                expire(job)
                self.assertEqual(recover_expired(), 1)
                kwargs["before_dispatch"]()
                self.fail("expired worker reached paid dispatch")
            provider.return_value.generate.side_effect = after_moderation
            self.assertIsNone(service.process_next_image_job())
            job.refresh_from_db()
            self.assertEqual(job.status, J.STATUS_UNCERTAIN)
            settle.assert_not_called()


# Reuse fixtures without counting the base suite a second time.
for _name in vars(fixtures.ImageSettlementWorkerTests):
    if _name.startswith("test_"):
        setattr(PaidCrashBoundaryTests, _name, None)


@skipUnlessDBFeature("has_select_for_update_skip_locked")
class ImageLeasePostgresTests(TransactionTestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="ops02-pg-owner")

    def test_concurrent_claim_is_single_winner(self):
        job = make_job(self.owner)
        barrier = Barrier(2)

        def compete():
            try:
                barrier.wait(timeout=10)
                with transaction.atomic():
                    row = J.objects.filter(pk=job.pk, status=J.STATUS_QUEUED).select_for_update(
                        skip_locked=True).first()
                    return ImageLease.claim(row).token if row else None
            finally:
                connections["default"].close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = [pool.submit(compete) for _ in range(2)]
            self.assertCountEqual([future.result(timeout=20) for future in outcomes], [1, None])
        job.refresh_from_db()
        self.assertEqual((job.attempts, job.fencing_token), (1, 1))

    def test_heartbeat_uses_independent_connection_while_main_thread_is_busy(self):
        job = make_job(self.owner)
        lease = claim(job)
        job.refresh_from_db()
        first = job.heartbeat_at
        with patch.object(leases, "HEARTBEAT_SECONDS", 0.05):
            with lease.keepalive():
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    job.refresh_from_db()
                    if job.heartbeat_at > first:
                        break
                    time.sleep(0.05)
                self.assertGreater(job.heartbeat_at, first)
        lease.finish(J.STATUS_FAILED, error_code="test")
        job.refresh_from_db()
        self.assertEqual(job.status, J.STATUS_FAILED)


class ImageLeaseMigrationTests(TransactionTestCase):
    """Real migration boundary, not a fresh-schema-only model test."""

    def test_exact_0007_preserves_legacy_rows(self):
        from django.conf import settings
        from django.db.migrations.executor import MigrationExecutor

        conn = connections["default"]
        prior = ("ai_core", "0006_message_feedback")
        target = ("ai_core", "0007_image_job_lease_recovery")
        executor = MigrationExecutor(conn)
        try:
            executor.migrate([prior])
            old = executor.loader.project_state([prior]).apps
            User = old.get_model(settings.AUTH_USER_MODEL)
            owner = User.objects.create(username="ops02-migration-owner")
            Job = old.get_model("ai_core", "AIImageJob")
            reservation = uuid.uuid4()
            common = {"owner_id": owner.pk, "model_id": "mock", "prompt_digest": "0"*64}
            Job.objects.create(**common, prompt="queued", provider="mock", status="queued")
            running = Job.objects.create(**common, prompt="running", provider="openai",
                                         status="running", attempts=1, reservation_id=reservation)
            Job.objects.create(**common, prompt="", provider="mock", status="completed",
                               attempts=1, storage_key="ai-generated/lab/private.png")
            before = list(Job.objects.order_by("pk").values())
            executor = MigrationExecutor(conn)
            self.assertEqual([(m.app_label, m.name, reverse)
                              for m, reverse in executor.migration_plan([target])],
                             [("ai_core", target[1], False)])
            executor.migrate([target])
            self.assertEqual(list(J.objects.order_by("pk").values(*before[0].keys())), before)
            self.assertEqual(J.objects.count(), 3)
            self.assertFalse(J.objects.exclude(fencing_token=0, lease_until=None,
                                               ledger_state=J.LEDGER_NONE).exists())
            self.assertEqual(recover_expired(), 0)
            preserved = J.objects.get(pk=running.pk)
            self.assertEqual((preserved.status, preserved.reservation_id),
                             (J.STATUS_RUNNING, reservation))
            self.assertFalse(MigrationExecutor(conn).migration_plan([target]))
        finally:
            executor = MigrationExecutor(conn)
            executor.migrate(executor.loader.graph.leaf_nodes("ai_core"))
