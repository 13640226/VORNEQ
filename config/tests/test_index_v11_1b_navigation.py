"""Synthetic isolated navigation qualification, using real admission policies."""
import os
import uuid
from contextlib import ExitStack
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse, resolve
from django.utils.translation import override
from apps.ai_core.models import AIImageJob
from apps.ai_core.image_generation.page import image_studio_page, production_studio_preview_allowed
from apps.ai_core.tests.test_image_studio_ui import BASE_SHA, STAGING_ID
from config.tests.test_homepage_v3 import NoProviderMixin, home_fragment
from config.tests.test_index_v11_1b import assert_navigation_only


class NavigationQualification(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.owner = User.objects.create_user(username="index-nav-owner",password="synthetic-only")
        cls.other = User.objects.create_user(username="index-nav-other",password="synthetic-only")

    def setUp(self):
        super().setUp()
        self.studio = reverse("ai_core:image-studio")
        self.jobs = reverse("ai_core:image-jobs")
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.denials = []
        for name in (
            "apps.ai_core.image_generation.providers.MockImageProvider.generate",
            "apps.ai_core.image_generation.providers.OpenAIImageProvider.generate",
            "apps.ai_core.image_generation.views.submit_image_job",
            "apps.ai_core.image_generation.service.submit_image_job",
        ):
            m = self.stack.enter_context(patch(name,side_effect=AssertionError(name)))
            self.denials.append(m)
        self.before = list(AIImageJob.objects.order_by("pk").values())

    def assert_no_jobs_or_calls(self):
        for m in self.denials:
            m.assert_not_called()
        self.assertEqual(list(AIImageJob.objects.order_by("pk").values()),self.before)

    def home(self):
        with override("en"):
            response=self.client.get(reverse("home"))
        self.assertEqual(response.status_code,200)
        html=response.content.decode()
        assert_navigation_only(self,home_fragment(html))
        return html

    def staging(self, **kw):
        flags=dict(VORNEQ_ENV="staging",DEBUG=False,ALLOWED_HOSTS=["testserver"],
                   VORNEQ_AI_IMAGE_ENABLED=True,VORNEQ_AI_IMAGE_UI_ENABLED=True,
                   VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED=False,VORNEQ_AI_IMAGE_PROVIDER="mock",
                   VORNEQ_AI_IMAGE_AUTHORIZED_SHA=BASE_SHA,
                   VORNEQ_AI_IMAGE_OWNER_AUTH="OWNER-AUTH-AI-IMAGE-STAGING-TEST-20261121",
                   VORNEQ_AI_IMAGE_ALLOWED_USER_IDS=str(self.owner.pk),VORNEQ_AI_EMERGENCY_STOP=False)
        flags.update(kw)
        return override_settings(**flags)

    def test_exact_resolution_and_negative_markup(self):
        self.assertIs(resolve(self.studio).func,image_studio_page)
        assert_navigation_only(self,f'<a href="{self.studio}?lang=en">Studio</a>')
        for markup in (
            f'<a href="{self.jobs}">Submit</a>',
            f'<form method="post" action="{self.studio}"></form>',
            f'<form method="get" action="{self.jobs}"></form>',
            f'<img src="{self.studio}">',
            f'<div data-api="{self.studio}"></div>',
            f'<a href="{self.studio}" ping="{self.jobs}">Studio</a>',
            f'<a href="https://example.invalid{self.studio}">Studio</a>',
            f'<a href="{self.studio}?execute=1">Studio</a>',
            f'<a href="{self.jobs.replace("/api/","/%61pi/")}">Submit</a>',
            f'<script>fetch("{self.jobs}")</script>',
        ):
            with self.subTest(markup=markup),self.assertRaises(AssertionError):
                assert_navigation_only(self,markup)
        self.assert_no_jobs_or_calls()

    def test_real_staging_gate_and_get_only(self):
        with self.staging(),patch.dict(os.environ,{"RENDER_SERVICE_ID":STAGING_ID,"RENDER_GIT_COMMIT":BASE_SHA}):
            self.assertNotIn(self.studio,self.home())
            self.assertEqual(self.client.get(self.studio).status_code,401)
            self.client.force_login(self.other)
            self.assertNotIn(self.studio,self.home())
            self.assertEqual(self.client.get(self.studio).status_code,404)
            self.client.force_login(self.owner)
            self.assertIn(self.studio,self.home())
            response=self.client.get(self.studio+"?lang=en")
            self.assertEqual(response.status_code,200)
            self.assertIn("no-store",response["Cache-Control"])
            for method in ("post","put","patch","delete"):
                denied=getattr(self.client,method)(self.studio,data="{}",content_type="application/json")
                self.assertEqual(denied.status_code,405)
                self.assertEqual(denied["Allow"],"GET")
            self.assert_no_jobs_or_calls()

    def test_staging_revocation_and_paid_gate(self):
        self.client.force_login(self.owner)
        with patch.dict(os.environ,{"RENDER_SERVICE_ID":STAGING_ID,"RENDER_GIT_COMMIT":BASE_SHA}):
            for flags in ({"VORNEQ_AI_IMAGE_UI_ENABLED":False},
                          {"VORNEQ_AI_EMERGENCY_STOP":True},
                          {"VORNEQ_AI_IMAGE_PROVIDER":"openai","VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED":False}):
                with self.staging(**flags):
                    self.assertNotIn(self.studio,self.home())
                    self.assertEqual(self.client.get(self.studio).status_code,404)
        self.assert_no_jobs_or_calls()

    def test_production_denied_job_post_and_navigation(self):
        self.client.force_login(self.owner)
        with override_settings(VORNEQ_ENV="production",DEBUG=False,
             VORNEQ_AI_IMAGE_PRODUCTION_UI_ENABLED=False,
             VORNEQ_AI_IMAGE_PRODUCTION_ENABLED=False,VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED=False):
            self.assertNotIn(self.studio,self.home())
            self.assertEqual(self.client.get(self.studio).status_code,404)
            response=self.client.post(self.jobs,{"request_id":str(uuid.uuid4()),"prompt":"synthetic-only","size":"1024x1024"},content_type="application/json")
            self.assertEqual(response.status_code,404)
        self.assert_no_jobs_or_calls()

    def test_real_production_preview_read_only(self):
        User=get_user_model()
        available=[pk for pk in (1,3) if not User.objects.filter(pk=pk).exists()]
        if available:
            admin=User.objects.create_user(pk=available[0],username="index-preview-admin",is_staff=True,is_superuser=True)
        else:
            admin=User.objects.get(pk=1)
            admin.is_staff=admin.is_superuser=admin.is_active=True
            admin.save(update_fields=["is_staff","is_superuser","is_active"])
        self.client.force_login(admin)
        from apps.ai_core.image_generation.policy import PRODUCTION_SERVICE_ID
        with override_settings(VORNEQ_ENV="production",DEBUG=False,
             VORNEQ_AI_IMAGE_PRODUCTION_UI_ENABLED=True,
             VORNEQ_AI_IMAGE_PRODUCTION_ENABLED=False,VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED=False),patch.dict(os.environ,{"RENDER_SERVICE_ID":PRODUCTION_SERVICE_ID}):
            self.assertTrue(production_studio_preview_allowed(admin))
            self.assertIn(self.studio,self.home())
            response=self.client.get(self.studio+"?lang=en")
            self.assertEqual(response.status_code,200)
            self.assertTemplateUsed(response,"ai_core/image_studio_production_preview.html")
            self.assertNotContains(response,self.jobs)
            self.assertNotContains(response,"data-vq-image-studio")
            self.assertIn("no-store",response["Cache-Control"])
            self.assertEqual(self.client.post(self.studio,{},content_type="application/json").status_code,405)
            self.assertEqual(self.client.post(self.jobs,{"request_id":str(uuid.uuid4()),"prompt":"synthetic-only","size":"1024x1024"},content_type="application/json").status_code,404)
        self.assert_no_jobs_or_calls()
