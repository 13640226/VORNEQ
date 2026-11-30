"""PostgreSQL receipt integration for the bounded stream fixture."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import uuid
from unittest import skipUnless
from unittest.mock import patch
import os

from django.conf import settings
from django.db import connections
from django.test import TransactionTestCase, override_settings

from apps.ai_core.providers import claude_offline as codec, claude_streaming as stream
from apps.ai_core.providers.exceptions import ProviderInvalidResponse, ProviderTimeout
from apps.ai_core.tests.test_ai_10_03d_claude_streaming import transcript, events
from apps.ai_ledger import bound_ledger as ledger, bound_streaming
from apps.ai_ledger.models import ProviderBudgetAccount, ProviderBoundReservation, ProviderTariff
from apps.ai_ledger.service import LEDGER_ALIAS

IS_PG = settings.DATABASES[LEDGER_ALIAS]["ENGINE"].endswith("postgresql")


@skipUnless(IS_PG, "real PostgreSQL receipt locking required")
@override_settings(VORNEQ_ENV="development", VORNEQ_AI_LEDGER_ENABLED=False,
                   VORNEQ_AI_EMERGENCY_STOP=False)
class BoundStreamingTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        env = patch.dict(os.environ, {"VORNEQ_QUARANTINE_CI_DB_TEST_MODE":
                                       "DISPOSABLE_DJANGO_TEST_ONLY"})
        env.start()
        self.addCleanup(env.stop)
        self.plan = stream.prepare(model_id=codec.MODEL_ID, question="سلام", language="fa")
        self.regular = codec.prepare(model_id=codec.MODEL_ID, question="سلام", language="fa")
        tariff = ProviderTariff.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID,
            version="v1", input_price_micro_per_mtok=1_000_000,
            output_price_micro_per_mtok=4_000_000, max_input_tokens=codec.MAX_USAGE_INPUT,
            max_output_tokens=codec.OUTPUT_TOKENS, evidence_ref="fixture:synthetic")
        self.amount = ledger._ceil_cost(codec.MAX_USAGE_INPUT, self.plan.max_output_tokens,
                                       1_000_000, 4_000_000)
        self.account = ProviderBudgetAccount.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID,
            active_tariff=tariff, total_allowance_micro=self.amount*10, emergency_stop=False)
        self.kw = dict(account_id=self.account.id, request_id=uuid.uuid4(), actor_id=7)

    def reserve(self, plan=None):
        return ledger.reserve(self.plan if plan is None else plan, **self.kw)

    def dispatch(self, fixture=None):
        return bound_streaming.dispatch_fixture(
            self.plan, transcript=transcript() if fixture is None else fixture, **self.kw)

    def row(self):
        return ProviderBoundReservation.objects.using(LEDGER_ALIAS).get(pk=self.kw["request_id"])

    def invariant(self):
        self.account.refresh_from_db(using=LEDGER_ALIAS)
        rows = list(self.account.reservations.using(LEDGER_ALIAS).all())
        self.assertEqual(self.account.reserved_micro,
                         sum(r.reserved_micro for r in rows if r.state in ("reserved","dispatched")))
        self.assertEqual(self.account.finalized_micro,
                         sum(r.observed_micro for r in rows if r.state=="finalized"))
        self.assertEqual(self.account.uncertain_micro,
                         sum(r.reserved_micro for r in rows if r.state=="uncertain"))
        return self.account

    def test_terminal_usage_settles_once(self):
        receipt = self.reserve()
        self.assertFalse(receipt.paid_authorized)
        result = self.dispatch()
        self.assertEqual(result.usage, (15, 4))
        self.assertEqual(self.row().state, "finalized")
        self.assertEqual(self.invariant().finalized_micro, 31)
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch()

    def test_stream_cannot_consume_nonstream_receipt(self):
        self.reserve(self.regular)
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch()
        self.assertEqual(self.row().state, "reserved")
        self.assertEqual(self.invariant().reserved_micro, self.amount)

    def test_nonstream_cannot_consume_stream_receipt(self):
        self.reserve()
        with self.assertRaises(ledger.BindingRefused):
            ledger.dispatch_fixture(self.plan, raw=b"{}", **self.kw)
        with self.assertRaises(ledger.BindingRefused):
            ledger.dispatch_fixture(self.regular, raw=b"{}", **self.kw)
        self.assertEqual(self.row().state, "reserved")
        self.dispatch()

    def test_timeout_cancel_disconnect_full_reserve(self):
        for outcome, err in (("timeout", ProviderTimeout), ("cancelled", stream.StreamCancelled),
                             ("disconnect", stream.StreamDisconnected)):
            self.kw["request_id"] = uuid.uuid4()
            self.reserve()
            with self.assertRaises(err):
                self.dispatch(transcript(outcome=outcome))
            self.assertEqual(self.row().state, "uncertain")
            with self.assertRaises(ledger.BindingRefused):
                self.dispatch()
        self.assertEqual(self.invariant().uncertain_micro, 3*self.amount)

    def test_invalid_terminal_and_fallback_held(self):
        items = events()
        items[-2]["usage"]["iterations"] = []
        self.reserve()
        with self.assertRaises(ProviderInvalidResponse):
            self.dispatch(transcript(items))
        self.assertEqual(self.row().state, "uncertain")
        self.assertEqual(self.invariant().uncertain_micro, self.amount)

    def test_concurrent_consume(self):
        self.reserve()
        barrier = Barrier(3)
        def run(_):
            connections.close_all()
            try:
                barrier.wait(timeout=15)
                try:
                    self.dispatch()
                    return "ok"
                except ledger.BindingRefused:
                    return "refused"
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=3) as pool:
            outcomes = list(pool.map(run, range(3)))
        self.assertCountEqual(outcomes, ["ok","refused","refused"])
        self.assertEqual(self.invariant().finalized_micro, 31)

    def test_stop_and_settlement_failure(self):
        self.reserve()
        with override_settings(VORNEQ_AI_EMERGENCY_STOP=True):
            with self.assertRaises(ledger.BindingRefused):
                self.dispatch()
        self.assertEqual(self.row().state,"reserved")
        with patch("apps.ai_ledger.bound_ledger._settle", side_effect=ledger.BindingRefused("settlement refused")):
            with self.assertRaises(ledger.BindingRefused):
                self.dispatch()
        self.assertEqual(self.row().state,"dispatched")
        self.assertEqual(self.invariant().reserved_micro,self.amount)
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch()

    def test_hosted_refusal_before_decode(self):
        self.reserve()
        with override_settings(VORNEQ_ENV="production"), patch(
                "apps.ai_core.providers.claude_streaming.decode_fixture") as decode:
            with self.assertRaises(ledger.BindingRefused):
                self.dispatch()
            decode.assert_not_called()
        self.assertEqual(self.row().state, "reserved")
