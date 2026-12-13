"""WP-02 step 2/3 (ADR-022): local mode, DB guards, copy and idempotent rollback.

Simulation on real PostgreSQL: ``ai_ledger`` = shared source, ``default`` =
local destination (ledger tables created there for the test).
"""
import json
import os
import uuid
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, InternalError, ProgrammingError, connections, transaction
from django.db.models import F
from django.test import TransactionTestCase, override_settings

from apps.ai_ledger import router, service
from apps.ai_ledger.management.commands.ledger_reconciliation_report import build_report, env_digest
from apps.ai_ledger.models import (BudgetAccount, BudgetReservation as R, ExternalUsageRecord,
                                   ProductionImageUsage, ProviderBoundReservation, ProviderBudgetAccount,
                                   ProviderTariff)
from apps.ai_ledger.service import release, settle
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS, do_reserve_explicit

LOCAL_MODELS = (BudgetAccount, R, ExternalUsageRecord, ProductionImageUsage)
DB_ERRORS = (IntegrityError, InternalError, ProgrammingError)


def run(name, *args):
    out = StringIO()
    call_command(name, *args, stdout=out)
    return out.getvalue()


class LocalTablesMixin:
    """Create the ledger tables in ``default`` (the would-be local ledger)."""

    def create_local_tables(self):
        with connections["default"].schema_editor() as editor:
            for model in LOCAL_MODELS:
                editor.create_model(model)
        self.addCleanup(self.drop_local_tables)

    def drop_local_tables(self):
        with connections["default"].cursor() as cur:
            for model in reversed(LOCAL_MODELS):
                cur.execute(f"DROP TABLE IF EXISTS {model._meta.db_table} CASCADE")


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class ReportHardeningTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        override = override_settings(**h.ledger_settings())
        override.enable()
        self.addCleanup(override.disable)
        self.account = h.provision(5)

    def test_missing_tables_reported_before_any_query(self):
        report = build_report("default")          # shared mode: no ledger tables in default
        self.assertEqual(report["blockers"], ["LEDGER_TABLES_MISSING"])
        self.assertIn("ai_ledger_budgetreservation", report["tables_missing"])

    def test_external_usage_is_in_global_digest(self):
        rec = ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(account=self.account, amount_micro=5,
                                                                    note="manual")
        before = build_report(LEDGER_ALIAS)["global_digest"]
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(pk=rec.pk).update(amount_micro=6)
        self.assertNotEqual(before, build_report(LEDGER_ALIAS)["global_digest"])
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(pk=rec.pk).update(amount_micro=5, note="other")
        self.assertNotEqual(before, build_report(LEDGER_ALIAS)["global_digest"])

    @override_settings(VORNEQ_ENV="development", VORNEQ_AI_EMERGENCY_STOP=False, VORNEQ_AI_LEDGER_ENABLED=False)
    def test_provider_bound_unknown_environment_holds(self):
        # A real provider-bound reservation in "development" (allowed by its CHECK,
        # but neither staging nor production): the split cannot be conserved.
        from apps.ai_ledger import bound_ledger
        from apps.ai_core.providers import claude_offline as codec
        tariff = ProviderTariff.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID, version="v1",
            input_price_micro_per_mtok=1_000_000, output_price_micro_per_mtok=4_000_000,
            max_input_tokens=codec.MAX_USAGE_INPUT, max_output_tokens=codec.OUTPUT_TOKENS,
            evidence_ref="fixture:synthetic")
        acc = ProviderBudgetAccount.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID, active_tariff=tariff,
            total_allowance_micro=10**9, safety_reserve_micro=0, emergency_stop=False)
        plan = codec.prepare(model_id=codec.MODEL_ID, question="hi", language="en")
        with patch.dict(os.environ, {"VORNEQ_QUARANTINE_CI_DB_TEST_MODE": "DISPOSABLE_DJANGO_TEST_ONLY"}):
            bound_ledger.reserve(plan, account_id=acc.id, request_id=uuid.uuid4(), actor_id=7)
        self.assertEqual(ProviderBoundReservation.objects.using(LEDGER_ALIAS).get().environment, "development")
        report = build_report(LEDGER_ALIAS)
        self.assertIn("ENVIRONMENT_SPLIT_NOT_CONSERVED", report["blockers"])
        self.assertEqual(report["rows_with_unknown_environment"], 1)


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class LocalModeTests(LocalTablesMixin, TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        self.create_local_tables()
        for module in (router, service):
            p = patch.object(module, "LEDGER_ALIAS", "default")
            p.start()
            self.addCleanup(p.stop)
        override = override_settings(**dict(h.ledger_settings(), VORNEQ_AI_LEDGER_DB_NAME=
                                            connections["default"].settings_dict["NAME"]))
        override.enable()
        self.addCleanup(override.disable)
        BudgetAccount.objects.using("default").create(
            ledger_id=h.LEDGER_ID, total_allowance_micro=h.SAFETY + 5 * h.COST, safety_reserve_micro=h.SAFETY,
            model_id=h.MODEL, input_price_micro_per_mtok=h.IN_PRICE, output_price_micro_per_mtok=h.OUT_PRICE)

    def reserve(self, **kw):
        cfg = service.LedgerConfig(h.LEDGER_ID, connections["default"].settings_dict["NAME"])
        return service.reserve_with_config(
            cfg, environment="production", service_id=h.runtime()["RENDER_SERVICE_ID"], git_sha=h.SHA,
            actor_id=7, model=h.MODEL, input_bytes=h.INPUT_BYTES, max_output_tokens=h.MAX_OUT, **kw)

    def test_router_routes_ledger_to_default(self):
        self.assertEqual(router.AILedgerRouter().db_for_write(R), "default")
        self.assertFalse(router.AILedgerRouter().allow_migrate("ai_ledger", "ai_ledger"))
        self.assertTrue(router.AILedgerRouter().allow_migrate("default", "ai_ledger"))

    def test_binding_failure_rolls_back_reservation(self):
        def failing_bind(reservation_id):
            raise RuntimeError("stale lease")
        with self.assertRaises(service.LedgerUnavailable):
            self.reserve(on_reserved=failing_bind)
        self.assertEqual(R.objects.using("default").count(), 0)
        self.assertEqual(BudgetAccount.objects.using("default").get().reserved_micro, 0)

    def test_binding_runs_in_same_transaction(self):
        seen = []

        def bind(reservation_id):
            seen.append((reservation_id, connections["default"].in_atomic_block,
                         R.objects.using("default").filter(pk=reservation_id).exists()))
        res = self.reserve(on_reserved=bind)
        self.assertEqual(seen, [(res.id, True, True)])

    def test_hook_refused_in_shared_mode(self):
        with patch.object(service, "LEDGER_ALIAS", "ai_ledger"):
            with self.assertRaises(service.LedgerUnavailable):
                self._shared_hook()

    def _shared_hook(self):
        with override_settings(**h.ledger_settings()):
            h.provision(5)
            cfg = service.LedgerConfig(h.LEDGER_ID, connections[LEDGER_ALIAS].settings_dict["NAME"])
            return service.reserve_with_config(
                cfg, environment="production", service_id=h.runtime()["RENDER_SERVICE_ID"], git_sha=h.SHA,
                actor_id=7, model=h.MODEL, input_bytes=h.INPUT_BYTES, max_output_tokens=h.MAX_OUT,
                on_reserved=lambda rid: None)


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class GuardTriggerTests(LocalModeTests):
    def setUp(self):
        super().setUp()
        run("ledger_install_guards", "--database", "default", "--triggers-only")

    def test_valid_transitions_still_work(self):
        settle(self.reserve(), usage=(100, 50), outcome="ok")
        release(self.reserve(), reason="never_sent")
        settle(self.reserve(), usage=None, outcome="timeout")
        self.assertEqual(sorted(R.objects.using("default").values_list("status", flat=True)),
                         ["finalized", "finalized", "uncertain"])

    def test_invalid_transitions_and_identity_changes_refused(self):
        settle(self.reserve(), usage=(100, 50), outcome="ok")
        for change in ({"status": "reserved"}, {"reserved_micro": F("reserved_micro") + 1},
                       {"actor_id": 8}, {"observed_micro": 1}):
            with self.subTest(change=list(change)), self.assertRaises(DB_ERRORS), \
                    transaction.atomic(using="default"):
                R.objects.using("default").update(**change)

    def test_uncertain_to_finalized_only_with_reconciled_outcome(self):
        settle(self.reserve(), usage=None, outcome="timeout")
        with self.assertRaises(DB_ERRORS), transaction.atomic(using="default"):
            R.objects.using("default").update(status="finalized", observed_micro=10, outcome="fixed")
        R.objects.using("default").update(status="finalized", observed_micro=10, outcome="reconciled:invoice-1")

    def test_delete_refused_and_override_needs_owner_membership(self):
        settle(self.reserve(), usage=(100, 50), outcome="ok")
        with self.assertRaises(DB_ERRORS), transaction.atomic(using="default"):
            R.objects.using("default").all().delete()
        with connections["default"].cursor() as cur:
            cur.execute("SELECT pg_has_role(session_user, 'vorneq_ledger_owner', 'MEMBER')"
                        " FROM pg_roles WHERE rolname='vorneq_ledger_owner'")
            row = cur.fetchone()
        # The role does not exist in the test cluster: the override can never be enabled here.
        self.assertIsNone(row)
        with self.assertRaises(DB_ERRORS), transaction.atomic(using="default"):
            with connections["default"].cursor() as cur:
                cur.execute("SET LOCAL vorneq.ledger_maintenance = 'on'")
            R.objects.using("default").all().delete()

    def test_external_usage_insert_only(self):
        rec = ExternalUsageRecord.objects.using("default").create(
            account=BudgetAccount.objects.using("default").get(), amount_micro=5, note="x")
        with self.assertRaises(DB_ERRORS), transaction.atomic(using="default"):
            ExternalUsageRecord.objects.using("default").filter(pk=rec.pk).update(amount_micro=1)

    def test_dry_run_grants_exclude_delete_truncate(self):
        sql = run("ledger_install_guards", "--database", "default", "--app-role", "vorneq_app", "--dry-run")
        self.assertIn("GRANT SELECT, INSERT, UPDATE ON ai_ledger_budgetreservation TO vorneq_app", sql)
        self.assertIn("ALTER TABLE ai_ledger_budgetreservation OWNER TO vorneq_ledger_owner", sql)
        self.assertNotIn("GRANT DELETE", sql.upper())
        self.assertIn("must not be a member", sql)
        with self.assertRaises(CommandError):
            run("ledger_install_guards", "--database", "default", "--app-role", "vorneq_ledger_owner")


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class CopyAndRollbackTests(LocalTablesMixin, TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}
    DEST_ID = uuid.UUID("00000000-0000-4000-8000-0000000000d1")

    def setUp(self):
        override = override_settings(**h.ledger_settings())
        override.enable()
        self.addCleanup(override.disable)
        self.src = h.provision(10)
        settle(do_reserve_explicit("staging"), usage=(100, 50), outcome="ok")
        settle(do_reserve_explicit("production"), usage=(300, 50), outcome="ok")
        settle(do_reserve_explicit("production"), usage=(200, 10), outcome="ok")
        self.create_local_tables()
        p = patch.object(router, "LEDGER_ALIAS", "default")
        p.start()
        self.addCleanup(p.stop)

    def freeze(self, env):
        # Read current persisted state: freezing a second environment must not
        # re-enable one already frozen. An empty allowlist denies all writes.
        self.src.refresh_from_db(using=LEDGER_ALIAS)
        envs = [e for e in self.src.allowed_environments.split(",") if e and e != env]
        BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.src.pk).update(
            allowed_environments=",".join(envs))
        self.src.refresh_from_db(using=LEDGER_ALIAS)

    def default_allowance(self):
        src = BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.src.pk)
        return (src.total_allowance_micro - src.safety_reserve_micro - src.consumed_before_micro) // 2

    def copy(self, env="production", allowance=None, confirm=True):
        allowance = self.default_allowance() if allowance is None else allowance
        args = ["--environment", env, "--source-ledger-id", str(h.LEDGER_ID), "--ledger-id",
                str(self.DEST_ID), "--allowance-micro", str(allowance)]
        return run("ledger_copy_to_local", *args + (["--confirm"] if confirm else []))

    def test_refuses_without_write_freeze(self):
        with self.assertRaisesMessage(CommandError, "HOLD_SOURCE_WRITES_NOT_FROZEN"):
            self.copy()
        self.assertFalse(BudgetAccount.objects.using("default").exists())

    def test_refuses_open_rows_at_source(self):
        self.freeze("production")
        do_reserve_explicit("staging")
        with self.assertRaisesMessage(CommandError, "HOLD_SOURCE_NOT_MOVE_READY"):
            self.copy()

    def test_copy_matches_digest_and_counts_history_once(self):
        self.freeze("production")
        self.copy()
        dst = BudgetAccount.objects.using("default").get(ledger_id=self.DEST_ID)
        src_rows = R.objects.using(LEDGER_ALIAS).filter(environment="production")
        history = sum(r.observed_micro for r in src_rows)
        self.assertEqual((dst.finalized_micro, dst.consumed_before_micro), (history, 0))
        self.assertEqual(dst.remaining_micro(), self.default_allowance() - history)  # counted exactly once
        self.assertTrue(dst.emergency_stop)
        self.assertEqual(dst.allowed_environments, "production")
        self.assertNotEqual(dst.total_allowance_micro, self.src.total_allowance_micro)
        self.assertEqual(env_digest("default", "production", [dst.pk]),
                         env_digest(LEDGER_ALIAS, "production", [self.src.pk]))
        self.assertFalse(R.objects.using("default").filter(environment="staging").exists())
        with self.assertRaisesMessage(CommandError, "HOLD_DESTINATION_EXISTS"):
            self.copy()

    def test_allowance_below_history_refused(self):
        self.freeze("production")
        with self.assertRaisesMessage(CommandError, "HOLD_ALLOWANCE_BELOW_HISTORY"):
            self.copy(allowance=1)

    def test_source_change_during_copy_rolls_back(self):
        self.freeze("production")
        from apps.ai_ledger.management.commands import ledger_copy_to_local as cmd
        real = cmd.env_digest
        calls = []

        def flaky(alias, env, pks=None, **kw):
            calls.append(alias)
            value = real(alias, env, pks, **kw)
            return value + "x" if len(calls) == 3 else value  # third call = source re-read
        with patch.object(cmd, "env_digest", side_effect=flaky):
            with self.assertRaisesMessage(CommandError, "HOLD_SOURCE_CHANGED_DURING_COPY_ROLLED_BACK"):
                self.copy()
        self.assertFalse(BudgetAccount.objects.using("default").exists())

    def rollback(self, cutover="c1", confirm=True):
        args = ["--environment", "production", "--source-ledger-id", str(h.LEDGER_ID),
                "--local-ledger-id", str(self.DEST_ID), "--cutover-id", cutover]
        return run("ledger_rollback_to_shared", *args + (["--confirm"] if confirm else []))

    def local_posting(self, observed):
        dst = BudgetAccount.objects.using("default").get(ledger_id=self.DEST_ID)
        R.objects.using("default").create(id=uuid.uuid4(), account=dst, environment="production",
                                          service_id="srv", git_sha=h.SHA, actor_id=7, reserved_micro=observed,
                                          observed_micro=observed, status=R.FINALIZED, outcome="ok")
        BudgetAccount.objects.using("default").filter(pk=dst.pk).update(
            finalized_micro=F("finalized_micro") + observed, emergency_stop=True)

    def test_rollback_books_only_new_postings_once(self):
        self.freeze("production")
        self.copy()
        self.local_posting(1234)
        self.local_posting(66)
        before = BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.src.pk).consumed_before_micro
        out = self.rollback()
        self.assertIn("LEDGER_ROLLBACK_BOOKED", out)
        self.assertIn("'amount_micro': 1300", out)
        self.assertIn("LEDGER_ROLLBACK_ALREADY_BOOKED", self.rollback())     # idempotent re-run
        src = BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.src.pk)
        self.assertEqual(src.consumed_before_micro, before + 1300)
        self.assertEqual(ExternalUsageRecord.objects.using(LEDGER_ALIAS)
                         .filter(note=f"rollback:production:{self.DEST_ID}").count(), 1)

    def test_rollback_different_label_cannot_double_book(self):
        self.freeze("production")
        self.copy()
        self.local_posting(100)
        self.rollback("first")
        before = BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.src.pk).consumed_before_micro
        self.assertIn("LEDGER_ROLLBACK_ALREADY_BOOKED", self.rollback("different"))
        self.assertEqual(BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.src.pk).consumed_before_micro,
                         before)

    def test_rollback_legacy_marker_holds(self):
        self.freeze("production")
        self.copy()
        self.local_posting(100)
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(
            account=self.src, amount_micro=100, note="rollback:production:legacy")
        with self.assertRaisesMessage(CommandError, "HOLD_LEGACY_OR_CONFLICTING_ROLLBACK"):
            self.rollback()

    def test_rollback_requires_local_emergency_stop(self):
        self.freeze("production")
        self.copy()
        BudgetAccount.objects.using("default").update(emergency_stop=False)
        with self.assertRaisesMessage(CommandError, "HOLD_LOCAL_EMERGENCY_STOP_NOT_SET"):
            self.rollback()


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class TransferHardeningTests(CopyAndRollbackTests):
    """Owner review 2026-12-07: provider-bound, external usage, atomic guards,
    full-cost rollback and the total allowance cap across staged copies."""
    STAGING_ID = uuid.UUID("00000000-0000-4000-8000-0000000000d2")

    def cap(self):
        src = BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.src.pk)
        return src.total_allowance_micro - src.safety_reserve_micro - src.consumed_before_micro

    def test_provider_bound_rows_hold_the_copy(self):
        self.freeze("production")
        tariff = ProviderTariff.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id="p", model_id="m", version="v1", input_price_micro_per_mtok=1,
            output_price_micro_per_mtok=1, max_input_tokens=10, max_output_tokens=10, evidence_ref="fixture:x")
        ProviderBudgetAccount.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id="p", model_id="m", active_tariff=tariff, total_allowance_micro=10,
            safety_reserve_micro=0, emergency_stop=False)
        with self.assertRaisesMessage(CommandError, "HOLD_SOURCE_NOT_MOVE_READY PROVIDER_BOUND_INVENTORY_NOT_EMPTY"):
            self.copy()
        self.assertFalse(BudgetAccount.objects.using("default").exists())

    def test_total_allocation_cap_across_staged_copies(self):
        cap = self.cap()
        staging_history = sum(R.objects.using(LEDGER_ALIAS).filter(environment="staging")
                              .values_list("observed_micro", flat=True))
        self.freeze("production")
        self.copy(allowance=cap - staging_history)
        self.freeze("staging")
        self.assertEqual(self.src.allowed_environments, "")
        self.assertTrue(build_report(LEDGER_ALIAS)["move_ready"])
        args = ["--environment", "staging", "--source-ledger-id", str(h.LEDGER_ID), "--ledger-id",
                str(self.STAGING_ID), "--allowance-micro", str(staging_history + 1), "--confirm"]
        with self.assertRaisesMessage(CommandError, "HOLD_ALLOWANCE_TOTAL_EXCEEDS_SOURCE"):
            run("ledger_copy_to_local", *args)
        args[-2] = str(staging_history)
        run("ledger_copy_to_local", *args)
        allocations = ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(note__startswith="allocation:")
        self.assertEqual(sum(allocations.values_list("amount_micro", flat=True)), cap)   # never above
        src = BudgetAccount.objects.using(LEDGER_ALIAS).get(pk=self.src.pk)
        self.assertEqual(src.consumed_before_micro, self.src.consumed_before_micro)     # allocation != usage

    def test_allocation_rechecks_cap_under_lock(self):
        from apps.ai_ledger.management.commands.ledger_copy_to_local import _record_allocation
        self.freeze("production")
        allowance = self.default_allowance()
        BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.src.pk).update(
            total_allowance_micro=self.src.safety_reserve_micro + self.src.consumed_before_micro + allowance - 1)
        with self.assertRaisesMessage(CommandError, "HOLD_ALLOWANCE_TOTAL_EXCEEDS_SOURCE"):
            _record_allocation(self.src.pk, "production", f"allocation:production:{self.DEST_ID}", allowance)
        self.assertFalse(ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(
            note__startswith="allocation:").exists())

    def test_concurrent_same_environment_allocations_only_one_wins(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from apps.ai_ledger.management.commands.ledger_copy_to_local import _record_allocation
        self.freeze("production")
        allowance = self.default_allowance()
        barrier = Barrier(2)

        def allocate(dst):
            try:
                barrier.wait(timeout=10)
                _record_allocation(self.src.pk, "production", f"allocation:production:{dst}", allowance)
                return "accepted"
            except CommandError as exc:
                return str(exc)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(allocate, [self.DEST_ID, self.STAGING_ID]))
        self.assertCountEqual(outcomes, ["accepted", "HOLD_ENVIRONMENT_ALREADY_ALLOCATED_DIFFERENTLY"])
        self.assertEqual(ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(
            note__startswith="allocation:production:").count(), 1)

    def test_shared_reservation_holds_after_allocation(self):
        self.freeze("production")
        self.copy()
        with self.assertRaises(service.LedgerUnavailable) as err:
            do_reserve_explicit("staging")
        self.assertIn("shared ledger allowance allocated", str(err.exception))

    def test_unmoved_history_counts_against_source_cap(self):
        self.freeze("production")
        with self.assertRaisesMessage(CommandError, "HOLD_ALLOWANCE_TOTAL_EXCEEDS_SOURCE"):
            self.copy(allowance=self.cap())
        self.assertFalse(ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(
            note__startswith="allocation:").exists())

    def test_allocation_retry_with_different_amount_under_lock_holds(self):
        from apps.ai_ledger.management.commands.ledger_copy_to_local import _record_allocation
        self.freeze("production")
        note = f"allocation:production:{self.DEST_ID}"
        allowance = self.default_allowance()
        _record_allocation(self.src.pk, "production", note, allowance)
        with self.assertRaisesMessage(CommandError, "HOLD_ENVIRONMENT_ALREADY_ALLOCATED_DIFFERENTLY"):
            _record_allocation(self.src.pk, "production", note, allowance + 1)
        self.assertEqual(ExternalUsageRecord.objects.using(LEDGER_ALIAS).get(note=note).amount_micro,
                         allowance)

    def test_allocation_is_idempotent_after_destination_failure(self):
        self.freeze("production")
        from apps.ai_ledger.management.commands import ledger_copy_to_local as cmd
        with patch.object(cmd, "_insert", side_effect=RuntimeError("disk full")):
            with self.assertRaises(RuntimeError):
                self.copy()
        self.assertFalse(BudgetAccount.objects.using("default").exists())       # destination rolled back
        self.copy()                                                               # retry reuses allocation
        self.assertEqual(ExternalUsageRecord.objects.using(LEDGER_ALIAS)
                         .filter(note__startswith="allocation:production:").count(), 1)
        with self.assertRaisesMessage(CommandError, "HOLD_DESTINATION_EXISTS"):
            self.copy()

    def test_different_allocation_for_same_environment_holds(self):
        self.freeze("production")
        self.copy()
        BudgetAccount.objects.using("default").all().update(emergency_stop=True)
        with self.assertRaisesMessage(CommandError, "HOLD_ENVIRONMENT_ALREADY_ALLOCATED_DIFFERENTLY"):
            self.copy(allowance=self.default_allowance() - 1)

    def test_allocation_is_not_counted_as_usage_in_report(self):
        self.freeze("production")
        self.copy()
        acc = build_report(LEDGER_ALIAS)["accounts"][0]
        self.assertEqual(acc["external_usage_micro"], 0)
        self.assertEqual(list(acc["allocations"].values()), [self.default_allowance()])

    def test_rollback_folds_back_text_image_and_external_usage(self):
        self.freeze("production")
        self.copy()
        self.local_posting(100)
        dst = BudgetAccount.objects.using("default").get(ledger_id=self.DEST_ID)
        ProductionImageUsage.objects.using("default").create(
            id=uuid.uuid4(), account=dst, actor_id=7, service_id="srv", git_sha=h.SHA, model_id="img",
            estimated_micro=500, observed_micro=None, status=ProductionImageUsage.FINALIZED)
        ProductionImageUsage.objects.using("default").create(
            id=uuid.uuid4(), account=dst, actor_id=7, service_id="srv", git_sha=h.SHA, model_id="img",
            estimated_micro=900, observed_micro=300, status=ProductionImageUsage.FINALIZED)
        ExternalUsageRecord.objects.using("default").create(account=dst, amount_micro=40, note="manual")
        out = self.rollback()
        # text 100 + image (500 estimated, no observation) + image 300 observed + external 40
        self.assertIn("'amount_micro': 940", out)
        self.assertIn("'image_micro': 800", out)

    def test_rollback_holds_on_open_local_image_usage(self):
        self.freeze("production")
        self.copy()
        dst = BudgetAccount.objects.using("default").get(ledger_id=self.DEST_ID)
        BudgetAccount.objects.using("default").filter(pk=dst.pk).update(emergency_stop=True)
        ProductionImageUsage.objects.using("default").create(
            id=uuid.uuid4(), account=dst, actor_id=7, service_id="srv", git_sha=h.SHA, model_id="img",
            estimated_micro=500, status=ProductionImageUsage.RESERVED)
        with self.assertRaisesMessage(CommandError, "HOLD_LOCAL_OPEN_ROWS_RECONCILE_FIRST"):
            self.rollback()


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class AtomicGuardInstallTests(LocalTablesMixin, TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        self.create_local_tables()

    def triggers(self):
        with connections["default"].cursor() as cur:
            cur.execute("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'vorneq_%%' AND NOT tgisinternal")
            return cur.fetchone()[0]

    def test_failure_midway_installs_nothing(self):
        from apps.ai_ledger.management.commands import ledger_install_guards as cmd
        real = cmd.delete_guard_sql
        with patch.object(cmd, "delete_guard_sql", side_effect=lambda t: real(t) + ["SELECT * FROM no_such_table"]):
            with self.assertRaises(DB_ERRORS):
                run("ledger_install_guards", "--database", "default", "--triggers-only")
        self.assertEqual(self.triggers(), 0)

    def test_failed_verification_rolls_back(self):
        from apps.ai_ledger.management.commands import ledger_install_guards as cmd
        with patch.object(cmd, "verify", return_value=["TRIGGERS_MISSING"]):
            with self.assertRaisesMessage(CommandError, "LEDGER_GUARDS_VERIFICATION_FAILED"):
                run("ledger_install_guards", "--database", "default", "--triggers-only")
        self.assertEqual(self.triggers(), 0)

    def test_success_installs_and_verifies(self):
        self.assertIn("LEDGER_GUARDS_INSTALLED", run("ledger_install_guards", "--database", "default",
                                                     "--triggers-only"))
        self.assertGreater(self.triggers(), 0)
        self.assertIn("LEDGER_GUARDS_INSTALLED", run("ledger_install_guards", "--database", "default",
                                                     "--triggers-only"))   # idempotent
