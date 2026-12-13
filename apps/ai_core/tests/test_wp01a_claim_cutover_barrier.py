"""WP-01A: the cutover barrier is binding inside the claim transaction."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.ai_core.image_generation import service
from apps.ai_core.models import AIImageJob as J
from apps.ai_core.tests.test_ops02_image_job_recovery import make_job


@patch.object(service, "worker_enabled", return_value=True)
@patch.object(service, "paid_worker_enabled", return_value=False)
@patch.object(service, "recover_expired")
class ClaimCutoverBarrierTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="wp01a-barrier-owner")

    def test_legacy_running_job_blocks_claim(self, *_):
        make_job(self.owner, status=J.STATUS_RUNNING, fencing_token=0)
        queued = make_job(self.owner)
        with patch.object(service.ImageLease, "claim") as claim:
            self.assertIsNone(service.process_next_image_job())
        claim.assert_not_called()
        queued.refresh_from_db()
        self.assertEqual((queued.status, queued.attempts, queued.fencing_token),
                         (J.STATUS_QUEUED, 0, 0))

    def test_leased_running_job_does_not_block_claim(self, *_):
        service.ImageLease.claim(make_job(self.owner))  # RUNNING under the lease protocol
        make_job(self.owner)
        with patch.object(service, "_job_actor_allowed", return_value=True), \
                patch.object(service.ImageLease, "claim", side_effect=RuntimeError("claimed")):
            with self.assertRaisesMessage(RuntimeError, "claimed"):
                service.process_next_image_job()
