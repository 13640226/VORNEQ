"""Owner-bound immutable model selection, no paid provider or external network."""
import json
import os
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connections
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from apps.ai_core import chat_jobs, model_selection, views_global
from apps.ai_core.conversations import service
from apps.ai_core.models import AIConversation, AIMessage
from apps.ai_core.providers.exceptions import ProviderUnavailable
from apps.ai_core.tests.test_conversations_v1 import CONV
from apps.ai_core.tests.test_global_ai_api import NoNetworkMixin

MODEL = "gpt-5-mini"
ON = dict(CONV, VORNEQ_AI_MODEL_SELECTION_ENABLED=True)


@override_settings(**ON)
class ModelSelectionTests(NoNetworkMixin, TestCase):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, {"VORNEQ_AI_PHASE_B_MODEL": MODEL})
        env.start()
        self.addCleanup(env.stop)
        self.owner = get_user_model().objects.create_user(username="selector-owner")
        self.other = get_user_model().objects.create_user(username="selector-other")
        self.client.force_login(self.owner)
        self.catalog = reverse("ai_core:model-catalog")
        self.conversations = reverse("ai_core:conversations")

    def create(self, **body):
        return self.client.post(self.conversations, data=json.dumps(body), content_type="application/json")

    def test_catalog_localized_and_read_only(self):
        with patch("apps.ai_core.views_global.paid_text_provider") as provider:
            for lang, label in (("en", "Lab only"), ("de", "Nur Labor"), ("fa", "فقط آزمایشگاه")):
                reply = self.client.get(self.catalog, {"lang":lang})
                self.assertEqual(reply.status_code, 200)
                self.assertIn("no-store", reply["Cache-Control"])
                data = reply.json()
                self.assertFalse(data["paid_authorized"])
                self.assertGreater(data["effective_input_limits"]["question_chars"],0)
                rows = data["models"]
                self.assertEqual([x["model_id"] for x in rows if x["selectable"]], ["", MODEL])
                self.assertEqual(rows[1]["status"], "development_only")
                for row in rows[2:]:
                    self.assertFalse(row["selectable"])
                    self.assertIn(label, row["label"])
            provider.assert_not_called()
        self.assertEqual(AIConversation.objects.count(), 0)

    def test_catalog_closed_anonymous_and_actor_policy(self):
        self.assertEqual(Client().get(self.catalog).status_code,401)
        with override_settings(VORNEQ_AI_CONVERSATIONS_ACTOR_POLICY="allowlist",
                               VORNEQ_AI_CONVERSATIONS_ALLOWED_USER_IDS=""):
            self.assertEqual(self.client.get(self.catalog).status_code,403)
        with override_settings(VORNEQ_AI_CONVERSATIONS_ENABLED=False):
            self.assertEqual(self.client.get(self.catalog).status_code,404)
        with override_settings(VORNEQ_AI_MODEL_SELECTION_ENABLED=False):
            self.assertEqual(self.client.get(self.catalog).status_code,404)

    def test_pin_persists_detail_list_and_export(self):
        reply = self.create(selected_model=MODEL, language="fa")
        self.assertEqual(reply.status_code,201,reply.content)
        cid = reply.json()["conversation"]["id"]
        self.assertEqual(AIConversation.objects.get(pk=cid).selected_model,MODEL)
        self.assertEqual(self.client.get(reverse("ai_core:conversation-detail",args=[cid])).json()["conversation"]["selected_model"],MODEL)
        self.assertEqual(self.client.get(self.conversations).json()["conversations"][0]["selected_model"],MODEL)
        self.assertEqual(self.client.get(reverse("ai_core:conversation-export",args=[cid])).json()["selected_model"],MODEL)
        self.assertEqual(self.create().json()["conversation"]["selected_model"],"")
        self.assertEqual(self.create(selected_model="").status_code,201)

    def test_model_choice_is_immutable_and_owner_bound(self):
        cid = self.create(selected_model=MODEL).json()["conversation"]["id"]
        detail = reverse("ai_core:conversation-detail",args=[cid])
        self.assertEqual(self.client.patch(detail,data='{"selected_model":""}',content_type="application/json").status_code,400)
        self.assertEqual(self.client.patch(detail,data='{"title":"renamed"}',content_type="application/json").status_code,200)
        self.assertEqual(AIConversation.objects.get(pk=cid).selected_model,MODEL)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(detail).status_code,404)
        self.assertEqual(self.client.get(reverse("ai_core:conversation-export",args=[cid])).status_code,404)
        self.assertEqual(self.client.get(self.conversations).json()["conversations"],[])

    def test_reject_lab_unknown_malformed_and_duplicate(self):
        for model in ("claude-sonnet-5-5","compact","detailed","other-model",True,None,[],
                      "x"*101,"gpt-5-mini\n"," gpt-5-mini"):
            with self.subTest(model=model):
                self.assertEqual(self.create(selected_model=model).status_code,409)
        self.assertEqual(self.client.post(self.conversations,data='{"selected_model":"","selected_model":"gpt-5-mini"}',
                                          content_type="application/json").status_code,400)
        self.assertEqual(AIConversation.objects.count(),0)

    def test_selection_flag_off_and_emergency_stop(self):
        with override_settings(VORNEQ_AI_MODEL_SELECTION_ENABLED=False):
            self.assertEqual(self.create(selected_model=MODEL).status_code,409)
            self.assertEqual(self.create().status_code,201)
        with override_settings(VORNEQ_AI_EMERGENCY_STOP=True):
            self.assertEqual(self.create(selected_model=MODEL).status_code,409)
            rows = self.client.get(self.catalog).json()["models"]
            self.assertFalse(rows[1]["selectable"])

    def test_csrf_required_for_pin(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.owner)
        self.assertEqual(strict.post(self.conversations,data='{"selected_model":"gpt-5-mini"}',
                                     content_type="application/json").status_code,403)

    def test_model_drift_refused_before_recovery_and_pipeline(self):
        conv = service.create(self.owner,selected_model=MODEL)
        with patch.dict(os.environ,{"VORNEQ_AI_PHASE_B_MODEL":"different"}), \
             patch("apps.ai_core.views_conversations.request_recovery.claim") as claim, \
             patch("apps.ai_core.views_conversations.run_global_pipeline") as pipeline, \
             override_settings(VORNEQ_AI_MODEL_SELECTION_ENABLED=False):
            for route in ("conversation-messages","conversation-messages-stream"):
                with patch("apps.ai_core.streaming.enabled",return_value=True):
                    reply = self.client.post(reverse("ai_core:"+route,args=[conv.id]),
                                             data='{"question":"What is quantum computing?","language":"en"}',
                                             content_type="application/json")
                self.assertEqual(reply.status_code,409,reply.content)
                self.assertEqual(reply.json()["error"],"model_selection_unavailable")
            claim.assert_not_called()
            pipeline.assert_not_called()
        self.assertFalse(AIMessage.objects.filter(conversation=conv).exists())

    def test_exact_pin_revalidated_at_provider_construction(self):
        with patch("apps.ai_core.views_global.require_paid_text_ledger",return_value=False) as ledger, \
             patch("apps.ai_core.views_global.reserve_global_request") as quota, \
             patch("apps.ai_core.views_global.paid_text_provider") as provider:
            views_global.prepare_paid_text_for_actor(self.owner,expected_model=MODEL)
            self.assertEqual(provider.call_args.kwargs["model"],MODEL)
            provider.reset_mock()
            quota.reset_mock()
            ledger.reset_mock()
            with patch.dict(os.environ,{"VORNEQ_AI_PHASE_B_MODEL":"different"}):
                with self.assertRaises(ProviderUnavailable):
                    views_global.prepare_paid_text_for_actor(self.owner,expected_model=MODEL)
            provider.assert_not_called()
            quota.assert_not_called()
            ledger.assert_not_called()

    def test_worker_refuses_drift_before_quota(self):
        conv = service.create(self.owner,selected_model=MODEL)
        job = SimpleNamespace(owner=self.owner,conversation=conv)
        with patch.dict(os.environ,{"VORNEQ_AI_PHASE_B_MODEL":"different"}), \
             patch("apps.ai_core.views_global.reserve_global_request") as quota:
            with self.assertRaises(ProviderUnavailable):
                chat_jobs._default_provider(job,())
            quota.assert_not_called()

    def test_api_cannot_inject_model_in_message(self):
        conv = service.create(self.owner,selected_model=MODEL)
        reply = self.client.post(reverse("ai_core:conversation-messages",args=[conv.id]),
                                 data='{"question":"Hello","language":"en","selected_model":"other"}',
                                 content_type="application/json")
        self.assertEqual(reply.status_code,400)
        self.assertFalse(AIMessage.objects.filter(conversation=conv).exists())

    def test_ui_localization_disabled_lab_options(self):
        for lang in ("fa","de","en"):
            page = self.client.get(reverse("ai_core:chat"),{"lang":lang})
            self.assertEqual(page.status_code,200)
            self.assertContains(page,'data-vq-model-select')
            self.assertContains(page,model_selection.LABELS[lang]["hint"])
            self.assertContains(page,'value="claude-sonnet-5-5" data-capabilities=')
            self.assertContains(page,model_selection.LABELS[lang]["lab_only"])
        with override_settings(VORNEQ_AI_MODEL_SELECTION_ENABLED=False):
            self.assertNotContains(self.client.get(reverse("ai_core:chat")),"data-vq-model-select")


class ModelPinMigrationTests(TransactionTestCase):
    def test_schema_first_preserves_existing_and_legacy_inserts(self):
        conn = connections["default"]
        prior = ("ai_core","0007_image_job_lease_recovery")
        target = ("ai_core","0008_conversation_selected_model")
        executor = MigrationExecutor(conn)
        try:
            executor.migrate([prior])
            old = executor.loader.project_state([prior]).apps
            User = old.get_model(settings.AUTH_USER_MODEL)
            owner = User.objects.create(username="pin-migration-owner")
            Conv = old.get_model("ai_core","AIConversation")
            before = Conv.objects.create(owner_id=owner.pk,title="legacy",language="de")
            executor = MigrationExecutor(conn)
            self.assertEqual([(m.app_label,m.name,back) for m,back in executor.migration_plan([target])],
                             [("ai_core",target[1],False)])
            executor.migrate([target])
            after = AIConversation.objects.get(pk=before.pk)
            self.assertEqual((after.title,after.language,after.selected_model),("legacy","de",""))
            legacy = Conv.objects.create(owner_id=owner.pk,title="old binary")
            self.assertEqual(AIConversation.objects.get(pk=legacy.pk).selected_model,"")
            AIConversation.objects.filter(pk=before.pk).update(selected_model=MODEL)
            with self.assertRaisesRegex(RuntimeError, "pins must not be discarded"):
                MigrationExecutor(conn).migrate([prior])
            self.assertEqual(AIConversation.objects.get(pk=before.pk).selected_model, MODEL)
        finally:
            executor = MigrationExecutor(conn)
            executor.migrate(executor.loader.graph.leaf_nodes("ai_core"))
