"""Disposable PostgreSQL integration, never a live provider call."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from threading import Barrier
import uuid
from unittest import skipUnless
from unittest.mock import patch

from django.conf import settings
from django.db import DatabaseError, connections, transaction
from django.test import TransactionTestCase, override_settings

from apps.ai_core.providers import claude_offline as codec
from apps.ai_core.providers.exceptions import ProviderInvalidResponse
from apps.ai_ledger import bound_ledger as ledger
from apps.ai_ledger.models import (
    BudgetAccount, BudgetReservation, ProviderBudgetAccount, ProviderBoundReservation,
    ProviderTariff,
)
from apps.ai_ledger.service import LEDGER_ALIAS

IS_PG = settings.DATABASES[LEDGER_ALIAS]["ENGINE"].endswith("postgresql")


@skipUnless(IS_PG, "real PostgreSQL transactional and trigger tests required")
@override_settings(VORNEQ_ENV="development", VORNEQ_AI_LEDGER_ENABLED=False,
                   VORNEQ_AI_EMERGENCY_STOP=False)
class ProviderBoundLedgerTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        self.env = patch.dict(os.environ, {"VORNEQ_QUARANTINE_CI_DB_TEST_MODE":
                                           "DISPOSABLE_DJANGO_TEST_ONLY"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.plan = codec.prepare(model_id=codec.MODEL_ID, question="سلام", language="fa")
        self.raw = json.dumps({
            "type": "message", "role": "assistant", "model": codec.MODEL_ID,
            "stop_reason": "end_turn", "content": [{"type": "text", "text": "سلام"}],
            "usage": {"input_tokens": 15, "output_tokens": 4},
        }).encode()
        self.tariff = self.new_tariff("v1")
        self.amount = ledger._ceil_cost(codec.MAX_USAGE_INPUT, self.plan.max_output_tokens,
                                       1_000_000, 4_000_000)
        self.account = ProviderBudgetAccount.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID,
            active_tariff=self.tariff, total_allowance_micro=2 * self.amount + 500,
            safety_reserve_micro=500, emergency_stop=False)
        self.request_id = uuid.uuid4()

    def new_tariff(self, version, **kw):
        fields = dict(id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID,
                      version=version, input_price_micro_per_mtok=1_000_000,
                      output_price_micro_per_mtok=4_000_000,
                      max_input_tokens=codec.MAX_USAGE_INPUT,
                      max_output_tokens=codec.OUTPUT_TOKENS, evidence_ref="fixture:synthetic")
        fields.update(kw)
        return ProviderTariff.objects.using(LEDGER_ALIAS).create(**fields)

    def args(self, **kw):
        args = dict(account_id=self.account.id, request_id=self.request_id, actor_id=7)
        args.update(kw)
        return args

    def reserve(self, **kw):
        return ledger.reserve(self.plan, **self.args(**kw))

    def dispatch(self, **kw):
        return ledger.dispatch_fixture(self.plan, raw=self.raw, **self.args(**kw))

    def row(self):
        return ProviderBoundReservation.objects.using(LEDGER_ALIAS).get(pk=self.request_id)

    def invariant(self):
        self.account.refresh_from_db(using=LEDGER_ALIAS)
        rows = list(self.account.reservations.using(LEDGER_ALIAS).all())
        self.assertEqual(self.account.reserved_micro,
                         sum(r.reserved_micro for r in rows if r.state in ("reserved", "dispatched")))
        self.assertEqual(self.account.finalized_micro,
                         sum(r.observed_micro for r in rows if r.state == "finalized"))
        self.assertEqual(self.account.uncertain_micro,
                         sum(r.reserved_micro for r in rows if r.state == "uncertain"))
        self.assertGreaterEqual(self.account.remaining_micro(), 0)
        return self.account

    def race(self, n, fn):
        barrier = Barrier(n)
        def run(i):
            connections.close_all()
            try:
                barrier.wait(timeout=15)
                try:
                    fn(i)
                    return "ok"
                except ledger.BindingRefused:
                    return "refused"
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=n) as pool:
            return list(pool.map(run, range(n)))

    def test_exact_snapshot_and_settlement(self):
        receipt = self.reserve()
        self.assertFalse(receipt.paid_authorized)
        row = self.row()
        self.assertEqual(row.body_sha256, hashlib.sha256(self.plan.body).hexdigest())
        self.assertEqual(row.binding_sha256, receipt.binding_sha256)
        self.assertEqual(row.reserved_micro, self.amount)
        self.assertEqual(self.dispatch().usage, (15, 4))
        self.assertEqual(self.row().state, "finalized")
        self.assertEqual(self.invariant().finalized_micro, 31)
        self.assertEqual(BudgetAccount.objects.using(LEDGER_ALIAS).count(), 0)
        self.assertEqual(BudgetReservation.objects.using(LEDGER_ALIAS).count(), 0)

    def test_duplicate_uuid_rolls_back(self):
        self.reserve()
        with self.assertRaises(ledger.BindingRefused):
            self.reserve()
        self.assertEqual(self.invariant().reserved_micro, self.amount)

    def test_actor_body_account_mismatch(self):
        self.reserve()
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch(actor_id=8)
        altered = codec.prepare(model_id=codec.MODEL_ID, question="different", language="en")
        with self.assertRaises(ledger.BindingRefused):
            ledger.dispatch_fixture(altered, raw=self.raw, **self.args())
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch(account_id=uuid.uuid4())
        self.assertEqual(self.row().state, "reserved")
        self.dispatch()

    def test_malformed_and_replay(self):
        self.reserve()
        with self.assertRaises(ProviderInvalidResponse):
            ledger.dispatch_fixture(self.plan, raw=b"not-json", **self.args())
        self.assertEqual(self.row().state, "uncertain")
        self.assertEqual(self.invariant().uncertain_micro, self.amount)
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch()

    def test_crash_window_and_replay(self):
        self.reserve()
        ledger._consume(self.plan, **self.args())
        connections.close_all()
        self.assertEqual(self.row().state, "dispatched")
        self.assertEqual(self.invariant().reserved_micro, self.amount)
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch()
        self.assertEqual(ledger._settle(self.plan, usage=None, **self.args()), "uncertain")
        self.assertEqual(self.invariant().uncertain_micro, self.amount)

    def test_tariff_rotation_and_snapshot(self):
        self.reserve()
        rotated = self.new_tariff("v2", input_price_micro_per_mtok=2_000_000)
        ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
            active_tariff=rotated)
        with self.assertRaises(ledger.BindingRefused):
            self.dispatch()
        self.assertEqual(self.row().state, "reserved")
        # A distinct request consumed under v2 is settled at its original v2 rate,
        # even if the account rotates back to v1.
        other = uuid.uuid4()
        ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
            total_allowance_micro=4 * self.amount + 500)
        self.reserve(request_id=other)
        ledger._consume(self.plan, **self.args(request_id=other))
        ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
            active_tariff=self.tariff)
        self.assertEqual(ledger._settle(self.plan, usage=(15, 4),
                                        **self.args(request_id=other)), "finalized")
        self.assertEqual(self.invariant().finalized_micro, 46)

    def test_concurrent_budget(self):
        outcomes = self.race(5, lambda i: self.reserve(request_id=uuid.uuid4()))
        self.assertEqual(outcomes.count("ok"), 2, outcomes)
        self.assertEqual(outcomes.count("refused"), 3)
        self.assertEqual(self.invariant().remaining_micro(), 0)

    def test_concurrent_consume_and_settle(self):
        self.reserve()
        outcomes = self.race(4, lambda i: self.dispatch())
        self.assertEqual(outcomes.count("ok"), 1, outcomes)
        self.assertEqual(outcomes.count("refused"), 3)
        self.assertEqual(self.invariant().finalized_micro, 31)

    def test_stop_before_dispatch_settlement_still_allowed(self):
        self.reserve()
        with override_settings(VORNEQ_AI_EMERGENCY_STOP=True):
            with self.assertRaises(ledger.BindingRefused):
                self.dispatch()
        ledger._consume(self.plan, **self.args())
        with override_settings(VORNEQ_AI_EMERGENCY_STOP=True):
            self.assertEqual(ledger._settle(self.plan, usage=(1, 1), **self.args()), "finalized")
        self.assertEqual(self.invariant().finalized_micro, 5)

    def test_guard_rejects_hosted_and_live_url(self):
        for env in ("staging", "production"):
            with override_settings(VORNEQ_ENV=env), self.assertRaises(ledger.BindingRefused):
                self.reserve()
        with patch.dict(os.environ, {"VORNEQ_AI_LEDGER_DATABASE_URL": "not-a-live-url"}):
            with self.assertRaises(ledger.BindingRefused):
                self.reserve()
        with patch("apps.ai_ledger.bound_ledger._verify_identity", side_effect=DatabaseError):
            with self.assertRaises(ledger.BindingRefused):
                self.reserve()
        self.assertEqual(self.invariant().reserved_micro, 0)

    def test_verified_tariff_not_authorized(self):
        verified = self.new_tariff("verified", verification="verified")
        ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
            active_tariff=verified)
        with self.assertRaises(ledger.BindingRefused):
            self.reserve()

    def test_tariff_and_receipt_metadata_immutable(self):
        self.reserve()
        for change in (
            lambda: ProviderTariff.objects.using(LEDGER_ALIAS).filter(pk=self.tariff.id).update(
                input_price_micro_per_mtok=1),
            lambda: ProviderBoundReservation.objects.using(LEDGER_ALIAS).filter(pk=self.request_id).update(
                actor_id=8),
        ):
            with self.assertRaises(DatabaseError), transaction.atomic(using=LEDGER_ALIAS):
                change()
        self.assertEqual(self.row().actor_id, 7)
        self.dispatch()
        with self.assertRaises(DatabaseError), transaction.atomic(using=LEDGER_ALIAS):
            ProviderBoundReservation.objects.using(LEDGER_ALIAS).filter(pk=self.request_id).update(
                state="reserved", dispatched_at=None, settled_at=None, observed_micro=None,
                input_tokens=None, output_tokens=None)
        self.assertEqual(self.row().state, "finalized")

    def test_settlement_bounds_and_integer_rounding(self):
        self.assertEqual(ledger._ceil_cost(1, 1, 1, 1), 1)
        self.reserve()
        ledger._consume(self.plan, **self.args())
        self.assertEqual(ledger._settle(self.plan, usage=(codec.MAX_USAGE_INPUT + 1, 1),
                                       **self.args()), "uncertain")
        self.assertEqual(self.invariant().uncertain_micro, self.amount)
        with self.assertRaises(ledger.BindingRefused):
            ledger._settle(self.plan, usage=(1, 1), **self.args())

    def test_account_stop_and_identity_constraints(self):
        ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
            emergency_stop=True)
        with self.assertRaises(ledger.BindingRefused):
            self.reserve()
        other_tariff = self.new_tariff("other", provider_id="different-provider")
        with self.assertRaises(DatabaseError), transaction.atomic(using=LEDGER_ALIAS):
            ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
                active_tariff=other_tariff)
        with self.assertRaises(DatabaseError), transaction.atomic(using=LEDGER_ALIAS):
            ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
                provider_id="different-provider")
        self.assertEqual(self.invariant().reserved_micro, 0)

    def test_duplicate_uuid_across_accounts_rolls_back(self):
        self.reserve()
        other = ProviderBudgetAccount.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID,
            active_tariff=self.tariff, total_allowance_micro=self.amount, emergency_stop=False)
        with self.assertRaises(ledger.BindingRefused):
            self.reserve(account_id=other.id)
        other.refresh_from_db(using=LEDGER_ALIAS)
        self.assertEqual(other.reserved_micro, 0)
        self.assertEqual(self.invariant().reserved_micro, self.amount)

    def test_receipt_delete_and_forged_settlement_rejected(self):
        from django.utils import timezone
        self.reserve()
        with self.assertRaises(DatabaseError), transaction.atomic(using=LEDGER_ALIAS):
            ProviderBoundReservation.objects.using(LEDGER_ALIAS).filter(pk=self.request_id).delete()
        ledger._consume(self.plan, **self.args())
        with self.assertRaises(DatabaseError), transaction.atomic(using=LEDGER_ALIAS):
            ProviderBoundReservation.objects.using(LEDGER_ALIAS).filter(pk=self.request_id).update(
                state="finalized", settled_at=timezone.now(), input_tokens=1,
                output_tokens=1, observed_micro=0)
        self.assertEqual(self.row().state, "dispatched")
        self.assertEqual(self.invariant().reserved_micro, self.amount)

    def test_balance_constraint_refuses_overspend(self):
        with self.assertRaises(DatabaseError), transaction.atomic(using=LEDGER_ALIAS):
            ProviderBudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.account.id).update(
                reserved_micro=self.account.total_allowance_micro)
        self.assertEqual(self.invariant().reserved_micro, 0)

    def test_populated_migration_rollback_refused(self):
        from django.db.migrations.executor import MigrationExecutor
        from django.db.migrations.recorder import MigrationRecorder
        self.reserve()
        connection = connections[LEDGER_ALIAS]
        executor = MigrationExecutor(connection)
        with self.assertRaisesRegex(RuntimeError, "populated provider ledger"):
            executor.migrate([("ai_ledger", "0002_productionimageusage")])
        self.assertIn(("ai_ledger", "0003_provider_bound_ledger"),
                      MigrationRecorder(connection).applied_migrations())
        self.assertEqual(self.row().state, "reserved")
        self.assertEqual(self.invariant().reserved_micro, self.amount)

    def test_nested_transaction_cannot_authorize(self):
        with transaction.atomic(using=LEDGER_ALIAS):
            with self.assertRaises(RuntimeError):
                self.reserve()
        self.assertEqual(self.invariant().reserved_micro, 0)
