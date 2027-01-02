"""WP1, item 1: what a resume means, and a loss limit that no resume can lift."""
from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction as F
import itertools
import unittest

from apps.trading_studio import backtest
from apps.trading_studio.market import DEMO_COIN, Series
from apps.trading_studio.paper import BUY, MARKET, SELL, Limits, Order, PaperAccount

from .test_core import CASH, FREE, HOUR, T0, WIDE, bar


class ResumeTests(unittest.TestCase):
    def account(self, **limits):
        self.a, self.n, self.count = PaperAccount(CASH, costs=FREE, limits=replace(WIDE, **{"max_drawdown": D(1), **limits})), 0, 0
        self.bar(100)

    def bar(self, price):
        self.a.on_bar(DEMO_COIN, bar(self.n, price))
        self.n += 1

    def submit(self, side=BUY, quantity="100"):
        self.count += 1
        return self.a.submit(Order(f"o{self.count}", DEMO_COIN, side, MARKET, D(quantity)), T0 + self.n * HOUR)

    def test_resumes_are_counted_with_their_reason(self):
        self.account()
        self.assertEqual(self.a.resumes, ())
        for reason in ("USER", "CHECKED"):
            self.a.halt("TEST")
            self.a.resume(reason)
        self.a.halt("TEST")
        self.a.resume()
        self.assertEqual([(r.reason, r.halted, r.at) for r in self.a.resumes],
                         [("USER", "TEST", self.a.now), ("CHECKED", "TEST", self.a.now), ("UNSPECIFIED", "TEST", self.a.now)])
        for bad in ("", "x" * 65, None, 5):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "^RESUME_REASON$"):
                self.a.resume(bad)
        self.assertEqual(len(self.a.resumes), 3)

    def test_breach_shows_limit_observed_loss_and_overshoot(self):
        self.account(max_daily_loss=D("0.05"))
        self.submit()
        self.bar(100)
        self.bar(88)  # 100 units: equity 8800 after 10000
        breach = self.a.breaches[0]
        self.assertEqual((breach.reason, breach.reference, breach.equity, breach.at), ("DAILY_LOSS", CASH, D("8800.00"), self.a.now))
        self.assertEqual((breach.limit, F(breach.observed), F(breach.overshoot)), (D("0.05"), F(12, 100), F(7, 100)))
        self.assertEqual(len(self.a.breaches), 1)
        self.bar(87)
        self.assertEqual(len(self.a.breaches), 1)  # one event for one stop

    def test_a_stop_by_hand_is_no_breach(self):
        self.account()
        self.a.halt("USER")
        self.assertEqual(self.a.breaches, ())

    def test_total_loss_limit_is_off_by_default(self):
        self.assertIsNone(Limits().max_total_loss)
        self.account(max_drawdown=D("0.1"))
        self.submit()
        self.bar(100)
        for price in (80, 60, 40, 20):
            self.bar(price)
            self.assertEqual(self.a.halted, "DRAWDOWN")
            self.a.resume()
        self.assertEqual(self.a.halted, "")

    def test_no_sequence_of_resumes_lifts_the_total_loss_limit(self):
        self.account(max_drawdown=D("0.1"), max_total_loss=D("0.3"))
        self.submit()
        self.bar(100)
        for price in (88, 78):  # each time more than 10 % below the last peak
            self.bar(price)
            self.assertEqual(self.a.halted, "DRAWDOWN")
            self.a.resume("CHECKED")
        self.bar(69)  # 31 % below the start
        for _ in range(3):
            with self.assertRaisesRegex(ValueError, "^TOTAL_LOSS$"):
                self.a.resume("CHECKED")
            self.assertEqual(self.submit(quantity="1").reason, "HALTED")
        self.bar(500)  # a later recovery does not lift it either
        with self.assertRaisesRegex(ValueError, "^TOTAL_LOSS$"):
            self.a.resume()
        self.assertEqual(len(self.a.resumes), 2)
        total, = (b for b in self.a.breaches if b.reason == "TOTAL_LOSS")
        self.assertEqual((total.reference, F(total.observed), F(total.overshoot)), (CASH, F(31, 100), F(1, 100)))

    def test_the_limit_itself_is_still_allowed(self):
        self.account(max_total_loss=D("0.3"))
        self.submit()
        self.bar(100)
        self.bar(70)
        self.assertEqual((self.a.halted, self.a.breaches), ("", ()))
        self.bar("69.99")
        self.assertEqual(self.a.halted, "TOTAL_LOSS")

    def test_total_loss_is_noticed_while_another_stop_is_active(self):
        for first in ("DAILY_LOSS", "USER"):
            with self.subTest(first):
                self.account(max_total_loss=D("0.3"), **({"max_daily_loss": D("0.05")} if first == "DAILY_LOSS" else {}))
                self.submit()
                self.bar(100)
                if first == "USER":
                    self.a.halt("USER")
                self.bar(90)
                self.assertEqual(self.a.halted, first)
                self.bar(60)
                self.assertEqual(self.a.breaches[-1].reason, "TOTAL_LOSS")
                with self.assertRaisesRegex(ValueError, "^TOTAL_LOSS$"):
                    self.a.resume()

    def test_selling_stays_possible_and_nothing_is_sold_by_force(self):
        self.account(max_total_loss=D("0.3"))
        self.submit()
        self.bar(100)
        self.bar(60)
        self.assertEqual(self.a.positions[DEMO_COIN].quantity, 100)
        sale = self.submit(SELL)
        self.bar(60)
        self.assertEqual((self.a.tickets[sale.order.client_id].status, self.a.positions), ("FILLED", {}))

    def test_any_order_of_losses_and_resumes_keeps_the_limit(self):
        for path in itertools.product((95, 85, 75, 65, 105), repeat=4):
            self.account(max_daily_loss=D("0.05"), max_drawdown=D("0.1"), max_total_loss=D("0.3"))
            self.submit()
            self.bar(100)
            reached = False
            for price in path:
                self.bar(price)
                reached = reached or price < 70
                if self.a.halted:
                    if reached:
                        self.assertRaises(ValueError, self.a.resume)
                    else:
                        self.a.resume()
                self.assertEqual(bool(self.a.halted), reached, path)

    def test_range_of_the_new_limit(self):
        for bad in (D(0), D("1.01"), D(-1), 0.3, D("NaN")):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "^LIMIT_RANGE$"):
                Limits(max_total_loss=bad)
        self.assertEqual(Limits(max_total_loss=D(1)).max_total_loss, 1)

    def test_a_new_account_knows_nothing_of_an_old_one(self):
        """An account lives in memory only. Ending the program is no resume."""
        self.account(max_total_loss=D("0.3"))
        self.submit()
        self.bar(100)
        self.bar(60)
        fresh = PaperAccount(CASH, costs=FREE, limits=self.a.limits)
        self.assertEqual((fresh.halted, fresh.breaches, fresh.resumes, fresh.tickets), ("", (), (), {}))

    def test_backtest_reports_the_breach(self):
        prices = [100, 100, 100, 100, 102, 104, 50, 50, 60, 70, 80, 90]
        series = Series(DEMO_COIN, "1h", "synthetic://t", tuple(bar(n, p) for n, p in enumerate(prices)))
        report = backtest.run(series, backtest.Plan("sma_cross", (2, 4), D("0.5")), CASH, costs=FREE,
                              limits=replace(WIDE, max_drawdown=D("0.1")))
        self.assertEqual([(b.reason, b.at) for b in report.breaches], [("DRAWDOWN", T0 + 7 * HOUR)])
