"""LAB integration of real app identity, candidate wrapper and product ledger.
Synthetic provider only. Not a Chat HTTP route, signed receipt, or ACL proof.
"""
import os, uuid
from unittest import skipUnless
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connections
from django.test import TransactionTestCase, override_settings
from apps.ai_core.models import AIConversation, AIMessage, AIChatRequestGuard
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger import service
from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ProviderBoundReservation
from apps.ai_core.providers.exceptions import ProviderUnavailable
from . import r3e_candidate_identity as identity
from . import r3e_candidate_wrapper as wrapper
from .r3e_disposable_guard import require_disposable

IS_PG = all(settings.DATABASES[alias]["ENGINE"].endswith("postgresql")
            for alias in ("default", "ai_ledger"))

class FixtureProvider:
    model=h.MODEL
    max_output_tokens=16
    instructions="fixture"
    compact_sources=False
    last_usage=None
    def __init__(self,test):self.test=test;self.calls=0;self.fail=False
    def knowledge_instructions(self,*args):return "fixture"
    def check_context_budget(self,*args):pass
    def generate(self,**kwargs):
        self.calls+=1
        self.test.msg.refresh_from_db()
        self.test.assertEqual(self.test.msg.ledger_reservation_id,self.test.msg.id)
        row=self.test.row()
        self.test.assertEqual((row.actor_id,row.status),(self.test.u.pk,"reserved"))
        if self.fail:raise ProviderUnavailable("synthetic failure")
        self.last_usage=(2,3)
        return "fixture-result"
    generate_knowledge=generate
@skipUnless(IS_PG, "R3E requires native PostgreSQL")
class CombinedLifecycleTests(TransactionTestCase):
    databases = {"default", "ai_ledger"}

    def setUp(self):
        require_disposable()
        self.assertEqual(BudgetReservation.objects.using("ai_ledger").count(), 0)
        h.provision(10)
        self.u=get_user_model().objects.create(username="fixture-"+uuid.uuid4().hex)
        self.c=AIConversation.objects.create(owner=self.u,title="fixture",selected_model=h.MODEL)
        self.g=AIChatRequestGuard.objects.create(request_id=uuid.uuid4(),actor_id=self.u.pk,session_digest="a"*64,fingerprint="b"*64)
        self.msg=AIMessage.objects.create(conversation=self.c,sequence=1,role="assistant",status="pending",request_id=self.g.request_id,model=h.MODEL)
        self.p=FixtureProvider(self);self.b=wrapper.BudgetedProvider(self.p,actor_id=self.u.pk)
    def tearDown(self):
        account = BudgetAccount.objects.using("ai_ledger").get(ledger_id=h.LEDGER_ID)
        rows = list(BudgetReservation.objects.using("ai_ledger").filter(account=account))
        self.assertEqual(account.reserved_micro, sum(r.reserved_micro for r in rows if r.status == "reserved"))
        self.assertEqual(account.finalized_micro, sum(r.observed_micro for r in rows if r.status == "finalized"))
        self.assertEqual(account.uncertain_micro, sum(r.reserved_micro for r in rows if r.status == "uncertain"))
        self.assertEqual(ProviderBoundReservation.objects.using("ai_ledger").count(), 0)

    def bind(self):
        return identity.record_identity(actor_id=self.u.pk,message_id=self.msg.id,request_id=self.g.request_id,model=h.MODEL)
    def row(self):return BudgetReservation.objects.using("ai_ledger").get(pk=self.msg.id)
    def call(self,rid,mode="grounded"):
        with override_settings(**h.ledger_settings(),VORNEQ_ENV="production",VORNEQ_AI_EMERGENCY_STOP=False),patch.dict(os.environ,h.runtime("production")):
            if mode=="knowledge":return self.b.generate_knowledge(question="fixture",language="en",reservation_id=rid)
            return self.b.generate(question="fixture",language="en",sources=[],mode=mode,reservation_id=rid)
    def test_bound_finalized(self):
        rid=self.bind();connections.close_all()
        self.assertEqual(self.call(rid),"fixture-result")
        connections.close_all()
        self.assertEqual(self.row().status,"finalized")
        self.assertEqual(self.row().observed_micro,14)
        self.assertEqual(self.p.calls,1)
    def test_bound_knowledge(self):
        self.assertEqual(self.call(self.bind(),"knowledge"),"fixture-result")
        self.assertEqual(self.row().status,"finalized")
    def test_bound_sectioned(self):
        self.assertEqual(self.call(self.bind(),"sectioned"),"fixture-result")
        self.assertEqual(self.row().status,"finalized")
    def test_bound_uncertain_retained(self):
        rid=self.bind();self.p.fail=True
        with self.assertRaises(ProviderUnavailable):self.call(rid)
        self.assertEqual(self.row().status,"uncertain")
        with self.assertRaises(identity.BindingHold):self.bind()
        self.assertEqual(self.p.calls,1)
    def test_bound_no_automatic_replay(self):
        self.bind();connections.close_all()
        with self.assertRaises(identity.BindingHold):self.bind()
        self.assertEqual(self.p.calls,0)
        self.assertEqual(BudgetReservation.objects.using("ai_ledger").count(),0)
    def test_bound_reserve_denied(self):
        rid=self.bind()
        BudgetAccount.objects.using("ai_ledger").filter(ledger_id=h.LEDGER_ID).update(emergency_stop=True)
        with self.assertRaises(service.EmergencyStop):self.call(rid)
        self.assertEqual(self.p.calls,0)
        self.msg.refresh_from_db()
        self.assertEqual(self.msg.ledger_reservation_id,rid)
        self.assertEqual(BudgetReservation.objects.using("ai_ledger").count(),0)
