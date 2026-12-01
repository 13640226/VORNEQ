"""Synthetic bounded pilot checks; no external provider or live data."""
import json
import os
import uuid
from datetime import datetime, timedelta, timezone
from unittest import skipUnless
from unittest.mock import Mock, patch

from django.db import OperationalError, connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from apps.ai_core.budgeted_provider import BudgetedProvider
from apps.ai_core.providers.exceptions import ProviderTimeout
from apps.ai_core.providers.openai_responses import build_knowledge_payload
from apps.ai_ledger import production_pilot as pilot, service
from apps.ai_ledger.models import BudgetReservation
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import account, race

OWNER = "OWNER-AUTH-AI-PRODUCTION-SYNTHETIC-PILOT"
PAYLOAD = "a" * 64
IS_PG = connections[service.LEDGER_ALIAS].vendor == "postgresql"


def grant(**overrides):
    data = dict(grant_id="SYNTHETIC-ONE-USE-PILOT", owner_auth=OWNER, sha=h.SHA,
                actor_id=7, model=h.MODEL, max_reserve_micro=h.COST,
                max_output_tokens=h.MAX_OUT, payload_sha256=PAYLOAD,
                expires_utc=(datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
    data.update(overrides)
    return json.dumps(data)


class PilotParsingTests(SimpleTestCase):
    def test_strict_configuration_and_stable_receipt(self):
        for raw in ("", "{}", "[]", "null", '{"grant_id":"A","grant_id":"B"}',
                    grant(actor_id=True), grant(max_reserve_micro=0), grant(max_output_tokens="1"),
                    grant(sha="A"*40), grant(expires_utc="invalid"), grant(unexpected=True)):
            with self.subTest(raw=raw), patch.dict(os.environ, {pilot.ENV: raw}):
                with self.assertRaises(ValueError):
                    pilot.read_pilot()
        with patch.dict(os.environ, {pilot.ENV: grant()}):
            first = pilot.read_pilot().receipt_id
        with patch.dict(os.environ, {pilot.ENV: grant(max_reserve_micro=h.COST + 1, sha="b"*40)}):
            self.assertEqual(pilot.read_pilot().receipt_id, first)

    def test_payload_framing_distinguishes_boundaries_and_history(self):
        self.assertNotEqual(pilot.payload_digest("ab", "c"), pilot.payload_digest("a", "bc"))
        self.assertNotEqual(pilot.payload_digest("i", "q"), pilot.payload_digest("i", "history q"))

    @override_settings(VORNEQ_ENV="production")
    def test_mock_provider_never_called_on_denial(self):
        inner = Mock(model=h.MODEL, max_output_tokens=h.MAX_OUT)
        inner.knowledge_instructions.return_value = "synthetic instructions"
        provider = BudgetedProvider(inner, actor_id=7)
        with patch.dict(os.environ, {pilot.ENV: grant()}), patch(
                "apps.ai_ledger.service.reserve", side_effect=service.LedgerUnavailable("denied")) as reserve:
            with self.assertRaises(service.LedgerUnavailable):
                provider.generate_knowledge(question="synthetic", language="en")
            self.assertEqual(reserve.call_args.kwargs["pilot_payload_sha256"],
                             pilot.payload_digest("synthetic instructions",
                                                  build_knowledge_payload("synthetic", "en", prior_turns=())))
            with self.assertRaises(service.LedgerUnavailable):
                provider.generate_knowledge(question="synthetic", language="en", prior_turns=("old",))
            self.assertEqual(reserve.call_count, 1)
        inner.generate_knowledge.assert_not_called()


@skipUnless(IS_PG, "real PostgreSQL account lock required")
@override_settings(VORNEQ_ENV="production", VORNEQ_AI_PRODUCTION_OWNER_AUTH=OWNER,
                   VORNEQ_AI_PRODUCTION_ACTOR_POLICY="allowlist",
                   VORNEQ_AI_PRODUCTION_ALLOWED_USER_IDS="7")
class PilotPostgresTests(TransactionTestCase):
    databases = {"default", service.LEDGER_ALIAS}

    def setUp(self):
        h.provision(30)
        settings = override_settings(**h.ledger_settings())
        settings.enable()
        self.addCleanup(settings.disable)
        env = patch.dict(os.environ, {**h.runtime(), pilot.ENV: grant()})
        env.start()
        self.addCleanup(env.stop)

    def reserve(self, **overrides):
        args = dict(environment="production", service_id=h.runtime()["RENDER_SERVICE_ID"],
                    git_sha=h.SHA, actor_id=7, model=h.MODEL, input_bytes=h.INPUT_BYTES,
                    max_output_tokens=h.MAX_OUT, pilot_payload_sha256=PAYLOAD)
        args.update(overrides)
        cfg = service.LedgerConfig(h.LEDGER_ID, connections[service.LEDGER_ALIAS].settings_dict["NAME"])
        return service.reserve_with_config(cfg, **args)

    def rows(self):
        return BudgetReservation.objects.using(service.LEDGER_ALIAS)

    def test_cap_scope_and_expiry_fail_before_reservation(self):
        variants = [dict(max_reserve_micro=h.COST-1), dict(max_output_tokens=h.MAX_OUT-1),
                    dict(actor_id=8), dict(sha="b"*40), dict(owner_auth=OWNER+"-OTHER"),
                    dict(model="other-model"), dict(payload_sha256="b"*64),
                    dict(expires_utc="2000-01-01T00:00:00Z")]
        for fields in variants:
            with self.subTest(fields=fields), patch.dict(os.environ, {pilot.ENV: grant(**fields)}):
                with self.assertRaises(service.LedgerUnavailable):
                    self.reserve()
        for fields in (dict(pilot_payload_sha256=None), dict(reservation_id=uuid.uuid4())):
            with self.assertRaises(service.LedgerUnavailable):
                self.reserve(**fields)
        self.assertEqual((self.rows().count(), account().reserved_micro), (0, 0))

    def test_exact_cap_then_finalized_replay_is_denied(self):
        res = self.reserve()
        self.assertEqual((res.id, res.amount_micro), (pilot.read_pilot().receipt_id, h.COST))
        self.assertEqual(service.settle(res, usage=(10, 10), outcome="completed"), "finalized")
        with self.assertRaises(service.LedgerUnavailable):
            self.reserve()
        self.assertEqual((self.rows().count(), account().reserved_micro), (1, 0))

    def test_uncertain_and_reconfigured_same_grant_never_replay(self):
        res = self.reserve()
        service.settle(res, usage=None, outcome="ProviderTimeout")
        with patch.dict(os.environ, {pilot.ENV: grant(max_reserve_micro=h.COST+1)}):
            with self.assertRaises(service.LedgerUnavailable):
                self.reserve()
        self.assertEqual((self.rows().count(), account().uncertain_micro), (1, h.COST))

    def test_parallel_requests_accept_exactly_one_reservation(self):
        results = race(12, lambda i: self.reserve())
        self.assertEqual(results.count("unavailable"), 11, results)
        self.assertEqual((self.rows().count(), account().reserved_micro), (1, h.COST))

    def test_account_busy_and_staging_policy_unchanged(self):
        staging = self.reserve(environment="staging", service_id=h.runtime("staging")["RENDER_SERVICE_ID"],
                               pilot_payload_sha256=None)
        with self.assertRaises(service.LedgerUnavailable):
            self.reserve()
        service.settle(staging, usage=(10, 10), outcome="completed")
        self.reserve()
        self.assertEqual(self.rows().count(), 2)

    def test_atomic_rollback_leaves_no_consumption(self):
        with patch.object(BudgetReservation.objects, "using", side_effect=OperationalError("synthetic failure")):
            with self.assertRaises(service.LedgerUnavailable):
                self.reserve()
        self.assertEqual((self.rows().count(), account().reserved_micro), (0, 0))
        self.reserve()

    def test_mock_provider_one_call_and_no_replay_after_failure(self):
        question = "synthetic test"
        instructions = "synthetic instructions"
        body = build_knowledge_payload(question, "en", prior_turns=())
        cap = service.worst_case_cost_micro(input_bytes=len(body.encode())+len(instructions.encode()),
                                           max_output_tokens=h.MAX_OUT,
                                           input_price=h.IN_PRICE, output_price=h.OUT_PRICE)
        inner = Mock(model=h.MODEL, max_output_tokens=h.MAX_OUT)
        inner.knowledge_instructions.return_value = instructions
        inner.generate_knowledge.side_effect = ProviderTimeout("synthetic")
        provider = BudgetedProvider(inner, actor_id=7)
        with patch.dict(os.environ, {pilot.ENV: grant(max_reserve_micro=cap,
                              payload_sha256=pilot.payload_digest(instructions, body))}):
            with self.assertRaises(ProviderTimeout):
                provider.generate_knowledge(question=question, language="en")
            with self.assertRaises(service.LedgerUnavailable):
                provider.generate_knowledge(question=question, language="en")
        inner.generate_knowledge.assert_called_once()
        self.assertEqual(self.rows().get().status, "uncertain")
        self.assertEqual(account().uncertain_micro, cap)
