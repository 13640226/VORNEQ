"""Synthetic hosted navigation lifecycle; no actual GitHub or provider calls."""
import os,time
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase, RequestFactory, override_settings
from django.urls import reverse
from apps.ai_core import deploy_authorization as proof
from apps.ai_core import staging_policy
from apps.ai_core.chat_page import chat_page
from apps.platform_shell.presentation.snapshot import build_snapshot
from apps.platform_shell.presentation.contract import Admission
SHA='a'*40
@override_settings(VORNEQ_ENV='staging', DEBUG=False, VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=True,
 VORNEQ_AI_STAGING_TRIAL_ENABLED=True, VORNEQ_AI_CORE_ENABLED=True, VORNEQ_AI_PHASE_B_ENABLED=True,
 VORNEQ_AI_CONVERSATIONS_ENABLED=False,VORNEQ_GLOBAL_AI_ENABLED=False,
 VORNEQ_AI_STAGING_UNMETERED=False,VORNEQ_AI_STAGING_MAX_DAILY_REQUESTS=1,
 VORNEQ_AI_STAGING_RESERVE_MICROUSD=1000,VORNEQ_AI_STAGING_DAILY_CAP_MICROUSD=1000,
 VORNEQ_AI_STAGING_APPROVED_MODEL='synthetic-model',
 VORNEQ_AI_STAGING_OWNER_AUTH='OWNER-AUTH-AI-STAGING-SYNTHETIC',
 VORNEQ_AI_EMERGENCY_STOP=False)
class ColdCacheProbe(TestCase):
 def setUp(self):
  self.user=get_user_model().objects.create_user(username='synthetic-owner',is_staff=True,is_superuser=True)
  self.other=get_user_model().objects.create_user(username='synthetic-other')
  self.factory=RequestFactory()
  self.ctx=override_settings(VORNEQ_AI_STAGING_ALLOWED_USER_IDS=str(self.user.pk)); self.ctx.enable(); self.addCleanup(self.ctx.disable)
  self.env=patch.dict(os.environ,{'RENDER_SERVICE_ID':proof.SERVICES['staging'],'RENDER_GIT_COMMIT':SHA,'VORNEQ_AI_DEPLOY_READ_TOKEN':'synthetic-read','OPENAI_API_KEY':'synthetic-no-call','VORNEQ_AI_PHASE_B_MODEL':'synthetic-model'})
  self.env.start(); self.addCleanup(self.env.stop)
  proof._cache.clear(); proof._tested_cache.clear()
  self.addCleanup(proof._cache.clear); self.addCleanup(proof._tested_cache.clear)
 def req(self,user,path='/en/'):
  r=self.factory.get(path);r.user=user;return r
 def entry(self,user):
  return build_snapshot(self.req(user)).get('ui.ai.chat')
 def test_cold_cache_offline_and_explicit_recovery(self):
  with patch.object(proof,'_tested_main_reason',return_value='VERIFIED') as evidence,patch.object(proof,'_get',side_effect=AssertionError('network prohibited')):
   self.assertIs(self.entry(self.user).admission,Admission.UNKNOWN)
   self.assertIsNone(self.entry(self.user).destination)
   evidence.assert_not_called()
   self.assertEqual(proof._tested_cache,{})
   self.assertTrue(staging_policy.trial_enabled())
   evidence.assert_called_once()
   self.assertIs(self.entry(self.user).admission,Admission.ENTRY_OFFERED)
   self.assertIs(self.entry(self.other).admission,Admission.DENIED)
   self.assertEqual(chat_page(self.req(self.user,reverse('ai_core:chat'))).status_code,200)
   evidence.assert_called_once()
 def test_expiry_never_offers_stale_evidence(self):
  with patch.object(proof,'_tested_main_reason',return_value='VERIFIED') as evidence:
   self.assertTrue(staging_policy.trial_enabled())
   key=next(iter(proof._tested_cache))
   proof._tested_cache[key]=(time.monotonic()-1,'VERIFIED')
   self.assertIs(self.entry(self.user).admission,Admission.UNKNOWN)
   self.assertIsNone(self.entry(self.user).destination)
   evidence.assert_called_once()
 def test_backend_rejects_bad_evidence(self):
  with patch.object(proof,'_tested_main_reason',return_value='TESTED_MAIN_EVIDENCE_UNAVAILABLE'):
   self.assertFalse(staging_policy.trial_enabled())
   self.assertIs(self.entry(self.user).admission,Admission.DENIED)
 def test_emergency_stop_overrides_warm_cache(self):
  with patch.object(proof,'_tested_main_reason',return_value='VERIFIED'):
   self.assertTrue(staging_policy.trial_enabled())
   with override_settings(VORNEQ_AI_EMERGENCY_STOP=True):
    self.assertFalse(staging_policy.trial_enabled())
    self.assertIs(self.entry(self.user).admission,Admission.DENIED)
