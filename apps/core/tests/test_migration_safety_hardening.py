"""Permanent regression checks for protected migration reversals.

Run only via Django's disposable development test runner. Real DDL / receipt
transactions are additionally covered in test_ops06a_receipt_architecture.
"""
import importlib
from unittest.mock import patch

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import DatabaseError, connection, transaction
from django.test import TestCase
from django.utils import timezone

from apps.ai_core.models import AIConversation, AIConversationAttachment, AIImageJob
from apps.memory.models import MemoryConsent, MemoryRecord
from apps.core.migration_rollback_policy import legacy_rollback_blockers

lease_guard = importlib.import_module(
    "apps.ai_core.migrations.0007_image_job_lease_recovery"
).refuse_lease_evidence_rollback
memory_guard = importlib.import_module(
    "apps.memory.migrations.0001_initial"
).refuse_populated_memory_rollback


class MigrationRollbackGuardTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="migration-fixture")

    def guard(self, callback):
        # The real reverse operation executes within the migration transaction.
        with transaction.atomic():
            callback(apps, connection.schema_editor())

    def job(self, **fields):
        return AIImageJob.objects.create(
            owner=self.user, prompt="fixture", prompt_digest="0"*64,
            model_id="fixture", provider="mock", status="completed", **fields)

    def test_empty_new_features_can_reverse(self):
        self.job()
        self.guard(lease_guard)
        self.guard(memory_guard)
        self.assertEqual(legacy_rollback_blockers(), ())

    def test_memory_consent_protected(self):
        row = MemoryConsent.objects.create(user=self.user, state="revoked", policy_version=1)
        with self.assertRaisesRegex(RuntimeError, "populated memory"):
            self.guard(memory_guard)
        self.assertTrue(MemoryConsent.objects.filter(pk=row.pk).exists())
        self.assertIn("MEMORY_CONSENT_PRESENT", legacy_rollback_blockers())

    def test_memory_record_protected_even_soft_deleted(self):
        row = MemoryRecord.objects.create(
            owner=self.user, scope="user", content="fixture", content_hash="1"*64,
            search_text="fixture", stored_bytes=7, deleted_at=timezone.now())
        with self.assertRaisesRegex(RuntimeError, "populated memory"):
            self.guard(memory_guard)
        self.assertTrue(MemoryRecord.objects.filter(pk=row.pk).exists())
        self.assertIn("MEMORY_RECORDS_PRESENT", legacy_rollback_blockers())

    def test_every_lease_field_independently_protected(self):
        cases = {"fencing_token":1, "worker_id":"fixture", "ledger_state":"finalized",
                 "claimed_at":timezone.now(), "dispatch_intent_at":timezone.now(),
                 "heartbeat_at":timezone.now(), "lease_until":timezone.now()}
        for field, value in cases.items():
            with self.subTest(field=field):
                row = self.job(**{field:value})
                with self.assertRaisesRegex(RuntimeError, "image lease evidence"):
                    self.guard(lease_guard)
                row.refresh_from_db()
                self.assertEqual(getattr(row, field), value)
                self.assertIn("IMAGE_LEASE_EVIDENCE_PRESENT", legacy_rollback_blockers())
                row.delete()
                self.guard(lease_guard)

    def test_pin_and_attachment_block_old_release(self):
        c = AIConversation.objects.create(owner=self.user, title="fixture", selected_model="fixture")
        self.assertIn("MODEL_PINS_PRESENT", legacy_rollback_blockers())
        AIConversation.objects.filter(pk=c.pk).update(selected_model="")
        a = AIConversationAttachment.objects.create(
            conversation=c, filename="fixture.txt", mime_type="text/plain",
            byte_size=1, sha256="0"*64, extraction_kind="text", sections=[])
        self.assertIn("ATTACHMENTS_PRESENT", legacy_rollback_blockers())
        self.assertTrue(AIConversationAttachment.objects.filter(pk=a.pk).exists())

    def test_queued_running_uncertain_jobs_block(self):
        row = self.job()
        for state in ("queued","running","uncertain"):
            with self.subTest(state=state):
                AIImageJob.objects.filter(pk=row.pk).update(status=state)
                self.assertIn("IMAGE_WORK_NOT_QUIESCENT", legacy_rollback_blockers())

    def test_invalid_alias_fails_closed(self):
        self.assertEqual(legacy_rollback_blockers(alias="ai_ledger"), ("APPLICATION_ALIAS_REQUIRED",))

    def test_missing_table_fails_closed(self):
        with patch.object(connection.introspection, "table_names", return_value=[]):
            self.assertEqual(legacy_rollback_blockers(), ("SCHEMA_NOT_VERIFIED",))

    def test_database_error_fails_closed(self):
        with patch.object(connection.introspection, "table_names", side_effect=DatabaseError):
            self.assertEqual(legacy_rollback_blockers(), ("SCHEMA_OR_DATABASE_NOT_VERIFIED",))
