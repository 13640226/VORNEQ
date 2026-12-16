"""Offline dedicated worker qualification, using disposable DB and fake provider."""
import hashlib
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.audit.models import AuditEvent
from apps.ai_core.image_generation import policy, qualification_scope as q, service
from apps.ai_core.image_generation.worker_preflight import SERVICE
from apps.ai_core.models import AIImageJob
from apps.ai_core.tests import test_image_paid_worker_identity_v1 as fixture


@override_settings(**{
    **fixture.FLAGS, "STORAGES": fixture.STORAGES,
    "VORNEQ_AI_IMAGE_WORKER_SERVICE_ID": SERVICE,
    "VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED": True,
    "VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS": True,
    "VORNEQ_AI_IMAGE_DAILY_MAX_REQUESTS": 3,
    "VORNEQ_AI_IMAGE_DAILY_CAP_MICROUSD": 100_000,
    "VORNEQ_AI_IMAGE_MAX_REQUEST_MICROUSD": 100_000,
    "VORNEQ_AI_IMAGE_OUTPUT_TOKENS_BOUND": 2_000,
    "VORNEQ_AI_IMAGE_SAFETY_ID_KEY": "synthetic-offline-test-key-not-a-secret-0001",
})
class ImageWorkerSingleRequestTests(TestCase):
    def setUp(self):
        fixture.PaidWorkerQueueTests.setUp(self)
        self.enterContext(patch.dict(os.environ, {
            "RENDER_SERVICE_ID": SERVICE, "RENDER_GIT_COMMIT": fixture.SHA,
            "VORNEQ_IMAGE_WORKER_RELEASE_SHA": fixture.SHA,
            q.COMMENT_KEY: "12345", q.TOKEN_KEY: "synthetic",
        }))
        self.policy_gate = self.enterContext(patch.object(policy, "paid_worker_enabled", return_value=True))
        self.older = self.new_job()
        self.target = self.new_job()
        now = datetime.now(timezone.utc).replace(microsecond=0)
        def iso(t):
            return t.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.manifest = {
            "decision": q.DECISION, "sha": fixture.SHA, "service_id": SERVICE,
            "job_id": str(self.target.pk), "actor_id": self.owner.pk,
            "prompt_sha256": self.target.prompt_digest, "model_id": fixture.MODEL,
            "size": "1024x1024", "max_cost_microusd": 100_000, "max_jobs": 1,
            "expires_at": iso(now + timedelta(minutes=5)), "provider_project_budget_usd": 2,
        }
        base = f"https://api.github.com/repos/{q.github.REPOSITORY}"
        self.comment = {
            "id": 12345, "url": f"{base}/issues/comments/12345",
            "issue_url": f"{base}/issues/{q.ISSUE}",
            "html_url": f"https://github.com/{q.github.REPOSITORY}/issues/{q.ISSUE}#issuecomment-12345",
            "user": {"login": q.github.OWNER_LOGIN, "id": q.github.OWNER_USER_ID, "type": "User"},
            "author_association": "OWNER", "created_at": iso(now - timedelta(seconds=2)),
            "updated_at": iso(now - timedelta(seconds=2)),
        }
        self.fetch = self.enterContext(patch.object(q.github, "fetch_github_comment",
            side_effect=lambda *a: self.owner_comment()))
        self.recovery = self.enterContext(patch.object(service, "recover_expired"))

    def owner_comment(self):
        return {**self.comment, "body": q.HEADER + "\n" + json.dumps(self.manifest)}

    def new_job(self, **overrides):
        prompt = "Synthetic qualification illustration"
        fields = dict(id=uuid.uuid4(), owner=self.owner, prompt=prompt,
                      prompt_digest=hashlib.sha256(prompt.encode()).hexdigest(),
                      model_id=fixture.MODEL, image_size="1024x1024", provider="openai",
                      status=AIImageJob.STATUS_QUEUED)
        fields.update(overrides)
        return AIImageJob.objects.create(**fields)

    def assert_refused(self):
        self.assertIsNone(service.process_next_image_job())
        self.reserve.assert_not_called()
        self.provider.return_value.generate.assert_not_called()
        self.recovery.assert_not_called()
        self.assertFalse(AuditEvent.objects.filter(event_name="staging.image_worker_single_request_consumed").exists())
        self.older.refresh_from_db()
        self.target.refresh_from_db()
        self.assertEqual(self.older.status, AIImageJob.STATUS_QUEUED)
        self.assertEqual(self.target.status, AIImageJob.STATUS_QUEUED)

    def test_exact_target_single_receipt_and_no_replay_after_job_removal(self):
        result = self.provider.return_value.generate.return_value
        def generate(**kwargs):
            kwargs["before_dispatch"]()
            return result
        self.provider.return_value.generate.side_effect = generate
        self.assertEqual(service.process_next_image_job(), self.target.pk)
        self.target.refresh_from_db()
        self.older.refresh_from_db()
        self.assertEqual(self.target.status, AIImageJob.STATUS_COMPLETED)
        self.assertEqual(self.older.status, AIImageJob.STATUS_QUEUED)
        self.assertEqual(AuditEvent.objects.filter(event_name="staging.image_worker_single_request_consumed").count(), 1)
        self.assertIsNone(service.process_next_image_job())
        job_id = self.target.pk
        self.target.delete()
        self.new_job(id=job_id)
        self.assertIsNone(service.process_next_image_job())
        self.provider.return_value.generate.assert_called_once()
        self.reserve.assert_called_once()
        self.settle.assert_called_once()
        self.recovery.assert_not_called()

    def test_missing_comment_refuses(self):
        with patch.dict(os.environ, {q.COMMENT_KEY: ""}):
            self.assert_refused()
        self.fetch.assert_not_called()

    def test_wrong_owner_refuses(self):
        self.comment["user"]["id"] = 1
        self.assert_refused()

    def test_edited_owner_comment_refuses(self):
        self.comment["updated_at"] = self.manifest["expires_at"]
        self.assert_refused()

    def test_expired_comment_refuses(self):
        self.manifest["expires_at"] = self.comment["created_at"]
        self.assert_refused()

    def test_sha_mismatch_refuses(self):
        self.manifest["sha"] = "b" * 40
        self.assert_refused()

    def test_wrong_actor_refuses(self):
        self.manifest["actor_id"] = self.owner.pk + 100
        self.assert_refused()

    def test_prompt_tampering_refuses(self):
        AIImageJob.objects.filter(pk=self.target.pk).update(prompt="Changed prompt")
        self.assert_refused()

    def test_cost_cap_mismatch_refuses(self):
        self.manifest["max_cost_microusd"] = 10
        self.assert_refused()

    def test_more_than_one_job_refuses(self):
        self.manifest["max_jobs"] = 2
        self.assert_refused()

    def test_official_deploy_gate_closed_refuses(self):
        self.policy_gate.return_value = False
        self.assert_refused()
        self.fetch.assert_not_called()

    @override_settings(VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS=False)
    def test_static_sha_cannot_replace_owner_deployment_proof(self):
        self.assert_refused()
        self.fetch.assert_not_called()

    @override_settings(VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED=False)
    def test_release_hold_refuses_before_claim(self):
        self.assert_refused()
        self.fetch.assert_not_called()

    def test_revoked_scope_after_claim_never_reserves(self):
        self.fetch.side_effect = [self.owner_comment(), q.github.OwnerReleaseDenied("unavailable")]
        self.assertEqual(service.process_next_image_job(), self.target.pk)
        self.reserve.assert_not_called()
        self.provider.return_value.generate.assert_not_called()
        self.assertTrue(AuditEvent.objects.filter(event_name="staging.image_worker_single_request_consumed").exists())
        self.assertEqual(AIImageJob.objects.get(pk=self.target.pk).status, AIImageJob.STATUS_FAILED)
