"""LED-01: PRODUCTION money ceilings per UTC day, for everybody and per user.

Money tests need REAL PostgreSQL (row locks); no provider, no network, synthetic data.
"""
from datetime import timedelta
from unittest import skipUnless
from unittest.mock import patch

from django.db import OperationalError, connections
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from apps.ai_core.error_contracts import DAILY_LIMIT_REACHED, REASONS, budget_reason
from apps.ai_ledger import service
from apps.ai_ledger.models import BudgetReservation
from apps.ai_ledger.service import (LEDGER_ALIAS, LedgerUnavailable, ProductionDailyCapReached,
                                    ProductionDailyLimit, StagingDailyCapReached, settle)
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, account, do_reserve, do_reserve_explicit, race
from config.settings import _production_cap


def caps(total, user):
    return override_settings(VORNEQ_AI_PRODUCTION_DAILY_CAP_MICROUSD=total,
                             VORNEQ_AI_PRODUCTION_USER_DAILY_CAP_MICROUSD=user)


def rows():
    return BudgetReservation.objects.using(LEDGER_ALIAS).filter(environment="production")


class ConfigurationTests(SimpleTestCase):
    def test_a_missing_variable_uses_the_approved_default(self):
        for raw, expected in (("", 500_000), ("250000", 250_000), ("0", 0), ("0.5", 0), ("-1", 0), ("abc", 0)):
            with self.subTest(raw=raw):
                self.assertEqual(_production_cap(raw, 500_000), expected)

    def test_an_invalid_ceiling_fails_closed_instead_of_lifting_the_limit(self):
        for total, user in ((0, 1), (1, 0), (-1, 5), ("3", 5), (True, 5), (3, 2.5), (50_000_001, 5)):
            with self.subTest(total=total, user=user), caps(total, user), self.assertRaises(LedgerUnavailable):
                service.production_daily_limit()
        with caps(1_000_000, 500_000):
            self.assertEqual(service.production_daily_limit(), ProductionDailyLimit(1_000_000, 500_000))

    def test_both_daily_ceilings_have_their_own_reason(self):
        self.assertIn(DAILY_LIMIT_REACHED, REASONS)
        for exc in (ProductionDailyCapReached("x"), StagingDailyCapReached("x")):
            self.assertEqual(budget_reason(exc), DAILY_LIMIT_REACHED)


@skipUnless(IS_PG, "real PostgreSQL row locking required")
class ProductionDailyCapPostgresTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        override = override_settings(**h.ledger_settings())
        override.enable()
        self.addCleanup(override.disable)

    def test_one_user_stops_at_the_user_ceiling_and_others_go_on(self):
        h.provision(20)
        with caps(10 * h.COST, 2 * h.COST):
            do_reserve(actor=7), do_reserve(actor=7)
            with self.assertLogs("apps.ai_ledger.service", "WARNING") as logs, \
                    self.assertRaises(ProductionDailyCapReached):
                do_reserve(actor=7)
            do_reserve(actor=8)
        self.assertIn("kind=user", "\n".join(logs.output))
        self.assertEqual(rows().count(), 3)
        self.assertEqual(account().reserved_micro, 3 * h.COST)   # the refused call reserved nothing

    def test_all_users_together_stop_at_the_total_ceiling(self):
        h.provision(20)
        with caps(3 * h.COST, 2 * h.COST):
            for actor in (1, 2, 3):
                do_reserve(actor=actor)
            with self.assertLogs("apps.ai_ledger.service", "WARNING") as logs, \
                    self.assertRaises(ProductionDailyCapReached):
                do_reserve(actor=4)
        self.assertIn("kind=total", "\n".join(logs.output))

    def test_finished_questions_count_at_cost_and_unclear_ones_in_full(self):
        h.provision(20)
        with caps(10 * h.COST, 2 * h.COST):
            settle(do_reserve(), usage=(10, 10), outcome="completed")       # far below the reservation
            settle(do_reserve(), usage=None, outcome="ProviderTimeout")     # uncertain: full amount
            with self.assertRaises(ProductionDailyCapReached):
                do_reserve()

    def test_a_new_utc_day_starts_at_zero(self):
        h.provision(20)
        with caps(h.COST, h.COST):
            do_reserve()
            with self.assertRaises(ProductionDailyCapReached):
                do_reserve()
            rows().update(created_at=service._utc_day_start() - timedelta(seconds=1))
            do_reserve()

    def test_callers_with_their_own_configuration_cannot_skip_the_ceiling(self):
        h.provision(5)
        with caps(h.COST, h.COST):
            do_reserve_explicit()
            with self.assertRaises(ProductionDailyCapReached):
                do_reserve_explicit()

    def test_staging_and_production_do_not_use_up_each_other(self):
        h.provision(20)
        staging = override_settings(VORNEQ_AI_STAGING_MAX_DAILY_REQUESTS=1,
                                    VORNEQ_AI_STAGING_DAILY_CAP_MICROUSD=10 ** 9)
        with caps(h.COST, h.COST), staging:
            do_reserve("staging")
            do_reserve("production")
            with self.assertRaises(StagingDailyCapReached):
                do_reserve("staging")
            with self.assertRaises(ProductionDailyCapReached):
                do_reserve("production")

    def test_invalid_configuration_and_database_errors_reserve_nothing(self):
        h.provision(5)
        with caps(0, 0), self.assertRaises(LedgerUnavailable):
            do_reserve()
        with patch("apps.ai_ledger.service._usage_today", side_effect=OperationalError("down")), \
                self.assertRaises(LedgerUnavailable):
            do_reserve()
        self.assertEqual((account().reserved_micro, rows().count()), (0, 0))

    def test_simultaneous_requests_cannot_exceed_either_ceiling(self):
        h.provision(40)
        connections.close_all()

        def ask(actor):
            try:
                do_reserve_explicit(actor=actor)
                return "accepted"
            except ProductionDailyCapReached:
                return "cap"

        with caps(5 * h.COST, 2 * h.COST):
            one_user = race(12, lambda i: ask(7))
            many_users = race(12, lambda i: ask(100 + i))
        self.assertEqual((one_user.count("accepted"), one_user.count("cap")), (2, 10), one_user)
        self.assertEqual((many_users.count("accepted"), many_users.count("cap")), (3, 9), many_users)
        self.assertEqual(account().reserved_micro, 5 * h.COST)
