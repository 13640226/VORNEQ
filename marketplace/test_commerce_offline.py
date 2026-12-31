import ast
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from django.test import SimpleTestCase

from marketplace.commerce import economics, policy
from marketplace.commerce.engine import Commerce, Line
from marketplace.commerce.journal import Journal
from marketplace.commerce.money import CommerceError, Split, show, split
from marketplace.models import Product

DAY, LATER = date(2027, 1, 1), date(2027, 1, 15)
ROOT = Path(__file__).resolve().parent.parent


def shop(environment="test"):
    return Commerce(environment, policy.HYPOTHESIS_V6, 14)


def sell(c, order="O1", gross=999, seller="S1", category="music", fee=40, currency="EUR", buyer="B1"):
    return c.capture(f"pay-{order}", order, buyer, currency, [Line("1", seller, category, gross, 1900)], fee, DAY)


class SplitTests(SimpleTestCase):
    def test_known_amounts(self):
        self.assertEqual(split(1190, 1900, 1500), Split(1190, 190, 150, 850))
        self.assertEqual(split(999, 1900, 1500), Split(999, 160, 126, 713))
        self.assertEqual(split(1000, 0, 1000), Split(1000, 0, 100, 900))
        self.assertEqual(split(1, 1900, 1500), Split(1, 0, 0, 1))
        self.assertEqual(split(10, 0, 500), Split(10, 0, 1, 9))  # exactly half a cent goes up

    def test_parts_always_add_up(self):
        for gross in range(0, 3000):
            for vat in (0, 700, 1900):
                part = split(gross, vat, 1500)
                self.assertEqual(part.vat + part.commission + part.seller, gross)
                self.assertTrue(min(part.vat, part.commission, part.seller) >= 0)

    def test_only_whole_non_negative_amounts(self):
        for bad in (1.0, "1", True, None, -1):
            with self.subTest(bad), self.assertRaises(CommerceError):
                split(bad, 1900, 1500)
        with self.assertRaises(CommerceError):
            split(100, 1900, 10_001)

    def test_display_follows_the_currency(self):
        self.assertEqual([show(5, "EUR"), show(-1234, "EUR"), show(500, "JPY")], ["0.05 EUR", "-12.34 EUR", "500 JPY"])


class PolicyTests(SimpleTestCase):
    def test_rates_are_the_unapproved_v6_hypotheses(self):
        p = policy.HYPOTHESIS_V6
        self.assertFalse(p.approved)
        self.assertEqual((p.rate("game"), p.rate("service"), p.rate("membership"), p.rate("support")),
                         (1500, 1000, 1000, 500))
        with self.assertRaises(CommerceError):
            p.rate("unknown")
        with self.assertRaises(TypeError):
            p.rates["game"] = 0

    def test_every_existing_category_is_mapped_except_other(self):
        self.assertEqual(set(policy.PRODUCT_CATEGORY), {c for c, _ in Product.CATEGORY_CHOICES} - {"other"})
        for category in policy.PRODUCT_CATEGORY.values():
            policy.HYPOTHESIS_V6.rate(category)


class IsolationTests(SimpleTestCase):
    def test_real_environments_are_refused(self):
        for name in ("staging", "production", "", None):
            with self.subTest(name), self.assertRaises(CommerceError):
                shop(name)

    def test_package_uses_only_the_standard_library(self):
        allowed = {"collections", "dataclasses", "datetime", "threading", "types"}
        for path in (ROOT / "marketplace/commerce").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    self.fail(f"{path.name} imports {node.names[0].name}")
                if isinstance(node, ast.ImportFrom) and node.level == 0:
                    self.assertIn(node.module, allowed, path.name)

    def test_running_application_does_not_use_it(self):
        for folder in ("apps", "config", "library", "marketplace"):
            for path in (ROOT / folder).rglob("*.py"):
                if path.parent.name != "commerce" and path.name != Path(__file__).name:
                    text = path.read_text(encoding="utf-8")
                    self.assertNotIn("marketplace.commerce", text, path)
                    self.assertNotIn("from .commerce", text, path)


class JournalTests(SimpleTestCase):
    def test_unbalanced_or_inexact_entries_are_refused(self):
        journal = Journal("test")
        for postings in ([("a", 1)], [("a", 1.0), ("b", -1.0)], [("a", 2), ("b", -1)]):
            with self.subTest(postings), self.assertRaises(CommerceError):
                journal.post("e", (), "EUR", postings)
        with self.assertRaises(CommerceError):
            journal.post("e", (), "XXX", [("a", 1), ("b", -1)])
        self.assertEqual(journal.entries, ())

    def test_event_id_is_required(self):
        for bad in ("", "  ", None, 5):
            with self.subTest(bad), self.assertRaises(CommerceError):
                Journal("test").post(bad, (), "EUR", [])


class CommerceTests(SimpleTestCase):
    def assertNumbers(self, c, currency="EUR", **expected):
        board = c.dashboard(currency)
        self.assertEqual({k: board[k] for k in expected}, expected)

    def test_sale_separates_tax_seller_and_platform_money(self):
        c = shop()
        sell(c, gross=1190, fee=43)
        self.assertEqual(c.journal.balances("EUR"), {
            "provider_clearing": 1147, "processing_cost": 43, "vat_payable": -190,
            "commission_revenue": -150, "seller_pending:S1": -850})
        self.assertNumbers(c, gmv=1190, commission=150, provider_costs=43, contribution=107, vat_payable=190,
                           seller_liabilities=850, provider_balance=1147, platform_funds=107)

    def test_one_order_with_two_sellers(self):
        c = shop()
        c.capture("e", "O", "B", "EUR", [Line("1", "S1", "music", 1190, 1900), Line("2", "S2", "service", 1190, 1900)],
                  61, DAY)
        self.assertEqual(c.seller_statement("S1", "EUR")["pending"], 850)
        self.assertEqual(c.seller_statement("S2", "EUR")["pending"], 900)
        c.refund("r", "O", "1", 1190)
        self.assertEqual(c.seller_statement("S2", "EUR")["pending"], 900)

    def test_duplicate_payment_is_booked_once(self):
        c = shop()
        first = sell(c)
        self.assertIs(sell(c), first)
        with self.assertRaises(CommerceError):
            c.capture("other-event", "O1", "B1", "EUR", [Line("1", "S1", "music", 999, 1900)], 40, DAY)
        with self.assertRaises(CommerceError):
            c.capture("pay-O1", "O1", "B1", "EUR", [Line("1", "S1", "music", 998, 1900)], 40, DAY)
        self.assertEqual(len(c.journal.entries), 1)

    def test_invalid_sales_book_nothing(self):
        c, line = shop(), Line("1", "S1", "music", 999, 1900)
        for lines, currency, fee, on in (
                ([], "EUR", 0, DAY), ([line, line], "EUR", 0, DAY), ([line], "XXX", 0, DAY), ([line], "EUR", -1, DAY),
                ([line], "EUR", 0, "2027-01-01"), ([Line("1", "B1", "music", 999, 1900)], "EUR", 0, DAY),
                ([Line("1", "", "music", 999, 1900)], "EUR", 0, DAY), ([Line("1", "S1", "other", 999, 1900)], "EUR", 0, DAY),
                ([Line("1", "S1", "music", 0, 1900)], "EUR", 0, DAY)):
            with self.subTest(lines=lines, currency=currency), self.assertRaises(CommerceError):
                c.capture("e", "O", "B1", currency, lines, fee, on)
        self.assertEqual(c.journal.entries, ())
        self.assertNumbers(c, gmv=0)

    def test_many_small_refunds_equal_one_full_refund(self):
        c = shop()
        sell(c)
        for n in range(999):
            c.refund(f"r{n}", "O1", "1", 1)
        self.assertEqual({a: v for a, v in c.journal.balances("EUR").items() if v},
                         {"provider_clearing": -40, "processing_cost": 40})
        with self.assertRaises(CommerceError):
            c.refund("again", "O1", "1", 1)

    def test_partial_refund_leaves_the_split_of_the_rest(self):
        c = shop()
        sell(c)
        c.refund("r", "O1", "1", 500)
        rest = split(499, 1900, 1500)
        self.assertNumbers(c, commission=rest.commission, vat_payable=rest.vat, seller_liabilities=rest.seller,
                           refunded_or_withdrawn=500)
        for amount in (500, 0, -1, 1.0):
            with self.subTest(amount), self.assertRaises(CommerceError):
                c.refund("x", "O1", "1", amount)

    def test_duplicate_refund_is_booked_once(self):
        c = shop()
        sell(c)
        self.assertIs(c.refund("r", "O1", "1", 100), c.refund("r", "O1", "1", 100))
        self.assertNumbers(c, refunded_or_withdrawn=100)

    def test_holding_period_and_single_settlement(self):
        c = shop()
        sell(c)
        for on in (DAY, date(2027, 1, 14), "2027-01-15"):
            with self.subTest(on), self.assertRaises(CommerceError):
                c.settle("s", "O1", on)
        c.settle("s", "O1", LATER)
        self.assertEqual(c.seller_statement("S1", "EUR"), {"pending": 0, "available": 713, "in_transit": 0})
        with self.assertRaises(CommerceError):
            c.settle("s2", "O1", LATER)

    def test_payout_cannot_exceed_earnings_or_run_twice(self):
        c = shop()
        sell(c)
        with self.assertRaises(CommerceError):
            c.request_payout("p", "P1", "S1", "EUR", 1)
        c.settle("s", "O1", LATER)
        for amount, currency, seller in ((714, "EUR", "S1"), (1, "USD", "S1"), (1, "EUR", "S2"), (0, "EUR", "S1")):
            with self.subTest(amount), self.assertRaises(CommerceError):
                c.request_payout("p", "P1", seller, currency, amount)
        first = c.request_payout("p", "P1", "S1", "EUR", 700)
        self.assertIs(c.request_payout("p", "P1", "S1", "EUR", 700), first)
        with self.assertRaises(CommerceError):
            c.request_payout("p2", "P1", "S1", "EUR", 1)
        self.assertEqual(c.seller_statement("S1", "EUR"), {"pending": 0, "available": 13, "in_transit": 700})
        c.finish_payout("f", "P1", True)
        with self.assertRaises(CommerceError):
            c.finish_payout("f2", "P1", False)
        self.assertNumbers(c, provider_balance=999 - 40 - 700, seller_liabilities=13)

    def test_failed_payout_returns_to_the_seller(self):
        c = shop()
        sell(c)
        c.settle("s", "O1", LATER)
        c.request_payout("p", "P1", "S1", "EUR", 713)
        c.finish_payout("f", "P1", False)
        self.assertEqual(c.seller_statement("S1", "EUR"), {"pending": 0, "available": 713, "in_transit": 0})
        self.assertNumbers(c, provider_balance=959)

    def test_refund_after_payout_creates_a_debt_that_blocks_payouts(self):
        c = shop()
        sell(c)
        c.settle("s", "O1", LATER)
        c.request_payout("p", "P1", "S1", "EUR", 713)
        c.finish_payout("f", "P1", True)
        c.refund("r", "O1", "1", 999)
        self.assertEqual(c.seller_statement("S1", "EUR")["available"], -713)
        self.assertNumbers(c, seller_debts=713, seller_liabilities=0, contribution=-40, platform_funds=-753)
        sell(c, "O2", gross=2000, seller="S2", fee=0)
        self.assertEqual(c.seller_statement("S2", "EUR")["pending"], split(2000, 1900, 1500).seller)
        sell(c, "O3", gross=999, fee=0)
        c.settle("s3", "O3", LATER)
        with self.assertRaises(CommerceError):
            c.request_payout("p3", "P3", "S1", "EUR", 1)

    def test_dispute_blocks_refund_and_settlement_until_won(self):
        c = shop()
        sell(c)
        c.refund("r", "O1", "1", 99)
        before = c.journal.balances("EUR")
        c.open_dispute("d", "O1", 20)
        self.assertNumbers(c, commission=0, vat_payable=0, seller_liabilities=0, provider_costs=60, provider_balance=-60)
        with self.assertRaises(CommerceError):
            c.refund("r2", "O1", "1", 1)
        with self.assertRaises(CommerceError):
            c.settle("s", "O1", LATER)
        with self.assertRaises(CommerceError):
            c.open_dispute("d2", "O1", 20)
        c.close_dispute("w", "O1", True)
        after = c.journal.balances("EUR")
        self.assertEqual(after.pop("dispute_cost"), 20)
        self.assertEqual(after, before | {"provider_clearing": before["provider_clearing"] - 20})
        c.settle("s", "O1", LATER)
        with self.assertRaises(CommerceError):
            c.close_dispute("w2", "O1", False)
        with self.assertRaises(CommerceError):
            c.open_dispute("d3", "O1", 20)

    def test_lost_dispute_after_settlement_is_a_seller_debt(self):
        c = shop()
        sell(c)
        c.settle("s", "O1", LATER)
        c.request_payout("p", "P1", "S1", "EUR", 713)
        c.open_dispute("d", "O1", 20)
        c.close_dispute("l", "O1", False)
        self.assertEqual(c.seller_statement("S1", "EUR")["available"], -713)
        with self.assertRaises(CommerceError):
            c.refund("r", "O1", "1", 1)

    def test_currencies_never_mix(self):
        c = shop()
        sell(c, "O1", currency="EUR")
        sell(c, "O2", currency="JPY", gross=500)
        self.assertNumbers(c, "EUR", gmv=999)
        self.assertNumbers(c, "JPY", gmv=500)
        self.assertNumbers(c, "USD", gmv=0, provider_balance=0)

    def test_policy_of_the_purchase_stays_in_force(self):
        c = shop()
        sell(c)
        c.policy = policy.CommissionPolicy("later", {"music": 5000})
        c.refund("r", "O1", "1", 1)
        statement = c.line_statement("O1", "1")
        self.assertEqual((statement["policy"], statement["commission_bp"]), ("V6-HYPOTHESIS", 1500))
        self.assertEqual(statement["commission"], split(998, 1900, 1500).commission)

    def test_creator_sees_the_whole_calculation_but_no_buyer(self):
        c = shop()
        sell(c, buyer="secret-buyer")
        statement = c.line_statement("O1", "1")
        self.assertEqual(statement["buyer_paid"], statement["vat"] + statement["commission"] + statement["seller_earnings"])
        self.assertEqual(statement["payable_from"], LATER)
        self.assertNotIn("secret-buyer", repr(statement) + repr(c.seller_statement("S1", "EUR")))

    def test_reconciliation_reports_the_difference(self):
        c = shop()
        sell(c)
        self.assertEqual((c.reconcile("EUR", 959), c.reconcile("EUR", 950)), (0, -9))
        with self.assertRaises(CommerceError):
            c.reconcile("EUR", 959.0)

    def test_unknown_order_line_or_payout(self):
        c = shop()
        sell(c)
        for call in (lambda: c.refund("e", "X", "1", 1), lambda: c.refund("e", "O1", "9", 1),
                     lambda: c.settle("e", "X", LATER), lambda: c.finish_payout("e", "X", True),
                     lambda: c.close_dispute("e", "O1", True)):
            with self.assertRaises(CommerceError):
                call()
        self.assertEqual(len(c.journal.entries), 1)

    def test_parallel_payouts_never_overdraw(self):
        c = shop()
        sell(c)
        c.settle("s", "O1", LATER)

        def attempt(n):
            try:
                c.request_payout(f"p{n}", f"P{n}", "S1", "EUR", 100)
                return 1
            except CommerceError:
                return 0
        with ThreadPoolExecutor(16) as pool:
            self.assertEqual(sum(pool.map(attempt, range(200))), 7)
            self.assertEqual(len(set(map(id, pool.map(lambda _: sell(c, "O9", fee=0), range(50))))), 1)
        self.assertEqual(c.seller_statement("S1", "EUR"), {"pending": 713, "available": 13, "in_transit": 700})

    def test_random_histories_keep_every_balance_explained(self):
        for seed in range(60):
            rng, c = random.Random(seed), shop()
            for step in range(120):
                order, e = f"O{rng.randrange(12)}", f"e{step}"
                call = rng.choice([
                    lambda: sell(c, order, rng.randrange(1, 9000), f"S{rng.randrange(3)}", rng.choice(["game", "service", "support"]),
                                 rng.randrange(90)),
                    lambda: c.refund(e, order, "1", rng.randrange(1, 4000)),
                    lambda: c.open_dispute(e, order, 20), lambda: c.close_dispute(e, order, rng.random() < .5),
                    lambda: c.settle(e, order, LATER),
                    lambda: c.request_payout(e, f"P{step}", f"S{rng.randrange(3)}", "EUR", rng.randrange(1, 3000)),
                    lambda: c.finish_payout(e, f"P{rng.randrange(120)}", rng.random() < .7)])
                before = len(c.journal.entries)
                try:
                    call()
                except CommerceError:
                    self.assertEqual(len(c.journal.entries), before)
                board = c.dashboard("EUR")
                self.assertEqual(sum(c.journal.balances("EUR").values()), 0)
                self.assertEqual(board["platform_funds"], board["contribution"] - board["seller_debts"])
                parts = [c.line_statement(o, "1") for o in c._orders]
                self.assertEqual(board["commission"], sum(p["commission"] for p in parts))
                self.assertEqual(board["vat_payable"], sum(p["vat"] for p in parts))
                self.assertEqual(board["gmv"] - board["refunded_or_withdrawn"],
                                 sum(p["vat"] + p["commission"] + p["seller_earnings"] for p in parts))


class EconomicsTests(SimpleTestCase):
    FEES = (150, 25)  # 1.5 % + 0.25 EUR, published for standard EEA cards, read 2026-12-30

    def test_documented_examples(self):
        for price, left in ((99, -15), (199, -3), (299, 8), (499, 30), (999, 86), (1999, 197), (4999, 530)):
            self.assertEqual(economics.sale_contribution(price, 1900, 1500, *self.FEES), left)
        self.assertEqual([economics.break_even_price(1900, bp, *self.FEES) for bp in (1500, 1000, 500)], [226, 363, 940])
        months = [economics.creator_month(n, p, 1900, 1500, *self.FEES, 200, 25, 10)
                  for n, p in ((1, 20000), (4, 5000), (10, 2000), (20, 1000), (40, 500), (100, 200))]
        self.assertEqual(months, [1950, 1874, 1724, 1474, 954, -546])

    def test_fee_is_rounded_up_and_hopeless_rates_are_reported(self):
        self.assertEqual(economics.provider_fee(1, 150, 25), 26)
        with self.assertRaises(CommerceError):
            economics.break_even_price(1900, 100, *self.FEES)
        self.assertEqual(economics.creator_month(0, 1000, 1900, 1500, *self.FEES, 200, 25, 10), -200)
