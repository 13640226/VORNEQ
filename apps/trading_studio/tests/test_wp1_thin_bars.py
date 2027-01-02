"""Scenarios of test_core with a thin bar, for the corrected volume model (WP1, item 2).

Every assertion is the one test_core has. Only the small volume sits one bar earlier,
because a bar's own volume is unknown at its open.
"""
from dataclasses import replace
from decimal import Decimal as D
import unittest

from apps.trading_studio import backtest
from apps.trading_studio.market import DEMO_COIN, Series
from apps.trading_studio.paper import (
    BUY, CANCELLED, EXPIRED, FILLED, LIMIT, OPEN, PARTIALLY_FILLED, SELL, STOP, Costs, PaperAccount,
)

from . import test_core
from .test_core import CASH, FREE, HOUR, T0, WIDE, bar


class ThinOrderTests(test_core.PaperFixture):
    THIN = replace(FREE, max_volume_share=D("0.1"))

    def account(self, costs=FREE, limits=WIDE, cash=CASH, first=100, **kw):
        self.a = PaperAccount(cash, costs=costs, limits=limits)
        self.n = 0
        self.bar(first, **kw)
        return self.a

    def test_order_larger_than_traded_volume_fills_in_parts(self):
        self.account(self.THIN, volume=0)
        t = self.submit()
        self.bar(100, volume=60)
        self.assertEqual((self.ticket(t).status, self.ticket(t).fill_price), (OPEN, None))
        self.bar(100, volume=1000)
        self.assertEqual((self.ticket(t).status, self.ticket(t).filled, self.ticket(t).remaining), (PARTIALLY_FILLED, 6, 4))
        self.bar(110)
        done = self.ticket(t)
        self.assertEqual((done.status, done.fill_price, done.value, self.a.cash), (FILLED, 104, 1040, D("8960.00")))
        self.assertEqual(done.filled_at, T0 + 3 * HOUR)

    def test_all_orders_of_the_account_share_one_volume_limit(self):
        self.account(self.THIN, volume=100)
        tickets = [self.submit(quantity="8") for _ in range(3)]
        self.bar(100)
        self.assertEqual([self.ticket(t).filled for t in tickets], [8, 2, 0])
        self.assertEqual(self.a.positions[DEMO_COIN].quantity, 10)

    def test_minimum_fee_is_charged_once_per_order(self):
        self.account(Costs(D(100), D("5.00"), D(0), D("0.1")), volume=40)
        t = self.submit()
        for volume in (40, 1000000):
            self.bar(100, volume=volume)
        self.assertEqual([f.fee for f in self.ticket(t).fills], [D("5.00"), D("3.00")])
        self.bar(100)
        self.assertEqual(self.ticket(t).fee, D("10.00"))  # 1 % of 1000, as in one piece

    def test_touched_stop_is_not_forgotten_on_a_thin_bar(self):
        for volume, status in ((0, OPEN), (50, PARTIALLY_FILLED)):
            with self.subTest(volume=volume):
                self.account(self.THIN)
                self.submit()
                self.bar(100, volume=volume)
                t = self.submit(SELL, "10", STOP, 95)
                self.bar(100, l=90)
                self.assertEqual(self.ticket(t).status, status)
                self.bar(120)
                self.assertEqual((self.ticket(t).status, self.ticket(t).fills[-1].price), (FILLED, 120))

    def test_partial_target_leaves_a_matching_stop(self):
        self.account(self.THIN)
        self.submit()
        self.bar(100, volume=40)
        gain = self.submit(SELL, "10", LIMIT, 110, group="g")
        stop = self.submit(SELL, "10", STOP, 90, group="g")
        self.bar(100, h=115)
        self.assertEqual((self.ticket(gain).filled, self.ticket(stop).remaining, self.ticket(stop).status), (4, 6, OPEN))
        self.bar(100, l=85)
        self.assertEqual((self.ticket(stop).status, self.ticket(stop).filled), (FILLED, 6))
        self.assertEqual((self.ticket(gain).status, self.a.positions), (CANCELLED, {}))

    def test_smaller_alternative_ends_when_nothing_is_left_of_it(self):
        self.account(self.THIN)
        self.submit()
        self.bar(100, volume=40)
        gain = self.submit(SELL, "10", LIMIT, 110, group="g")
        stop = self.submit(SELL, "3", STOP, 90, group="g")
        self.bar(100, h=115)
        self.assertEqual((self.ticket(gain).status, self.ticket(stop).status), (PARTIALLY_FILLED, CANCELLED))

    def test_expiry_also_ends_a_started_order_and_other_instruments(self):
        self.account(self.THIN, volume=30)
        two = replace(DEMO_COIN, symbol="DEMO-TWO")
        self.a.on_bar(two, bar(0, 50))
        started = self.submit(expires_at=T0 + 2 * HOUR)
        other = self.submit(BUY, "1", LIMIT, 40, instrument=two, expires_at=T0 + 2 * HOUR)
        self.bar(100)
        self.assertEqual(self.ticket(other).status, OPEN)
        self.bar(100)
        self.assertEqual((self.ticket(started).status, self.ticket(started).filled), (EXPIRED, 3))
        self.assertEqual(self.ticket(other).status, EXPIRED)

    def test_fill_is_refused_midway_without_losing_the_first_part(self):
        self.account(self.THIN, limits=replace(WIDE, max_position=D("0.1")), volume=50)
        t = self.submit()
        self.bar(100)
        self.bar(150)
        done = self.ticket(t)
        self.assertEqual((done.status, done.reason, done.filled), (CANCELLED, "POSITION_LIMIT", 5))

    def test_reserve_follows_a_started_order(self):
        self.account(Costs(D(100), D("50.00"), D(0), D("0.1")), volume=40)
        t = self.submit()
        self.assertEqual(self.a.reserved, D("1050.00"))
        self.bar(100, volume=0)
        self.assertEqual(self.a.reserved, D("600.00"))  # the minimum fee is already paid
        self.assertEqual(self.a.cancel(t.order.client_id).filled, 4)
        self.assertEqual(self.a.reserved, 0)
        self.submit(BUY, "10", STOP, 105)
        self.bar(100, h=120, c=120)
        self.assertEqual(self.a.reserved, D("1250.00"))  # touched: now worth the last price


class ThinBacktestTests(unittest.TestCase):
    PLAN = backtest.Plan("sma_cross", (2, 4), D("0.5"))

    def thin(self, *later, volume, **plan):
        """Entry signal after bar 4; at most a tenth of the volume of the bar before can trade."""
        bars = [bar(n, p) for n, p in enumerate([100, 100, 100, 100])] + [bar(4, 102, volume=volume)] + [
            bar(n + 5, *args[:1], **args[1]) for n, args in enumerate(later)]
        return backtest.run(Series(DEMO_COIN, "1h", "synthetic://t", tuple(bars)), replace(self.PLAN, **plan), CASH,
                            costs=replace(FREE, max_volume_share=D("0.1")), limits=WIDE)

    def test_partly_filled_entry_is_protected_as_a_whole(self):
        # 20 + 10 of 49 bought at 104. The gap to 80 sells all 30 and voids the
        # rest of the entry, although later bars would have volume for it.
        report = self.thin((104, dict(volume=100)), (104, dict(volume=300)), (80, {}),
                           (80, {}), (200, {}), volume=200, stop_loss=D("0.1"))
        self.assertEqual(report.equity[8:], (CASH - 30 * D(24),) * 3)
        self.assertEqual((report.trades, report.win_rate), (1, 0))

    def test_stop_on_a_thin_bar_leaves_at_the_next_open(self):
        # Bar 7 touches the stop, but the running entry uses up its volume.
        report = self.thin((104, dict(volume=100)), (104, dict(volume=50)), (104, dict(l=80)),
                           (103, {}), (300, {}), volume=200, stop_loss=D("0.1"))
        self.assertEqual(report.equity[9:], (CASH - 35,) * 2)
        self.assertEqual(report.trades, 1)

    def test_waiting_entry_is_neither_repeated_nor_kept_after_the_exit_signal(self):
        waiting = self.thin((104, {}), (104, {}), (105, {}), volume=0, size=D("0.2"))
        self.assertAlmostEqual(waiting.turnover * sum(waiting.equity) / len(waiting.equity), D("2039.22"), places=2)
        void = self.thin((104, dict(volume=0)), (90, dict(volume=0)), (80, {}), (70, {}), (60, {}), volume=0)
        self.assertEqual((void.turnover, void.equity[-1]), (0, CASH))
