"""WP1, items 7 and 2: accounting that does not depend on the caller, and what is known at the open."""
from dataclasses import replace
from datetime import timedelta
from decimal import ROUND_UP, Decimal as D, localcontext
from fractions import Fraction as F
import math
import unittest

from apps.trading_studio import backtest, indicators, paper
from apps.trading_studio.market import DEMO_COIN, DEMO_STOCK, Series, SyntheticSource
from apps.trading_studio.paper import BUY, LIMIT, MARKET, SELL, STOP, Costs, Order, PaperAccount

from .test_core import CASH, FREE, HOUR, T0, WIDE, bar

THIN = replace(FREE, max_volume_share=D("0.1"))


def account(costs=FREE, limits=WIDE, **first):
    """One known bar: number 0 at 100."""
    result = PaperAccount(CASH, costs=costs, limits=limits)
    result.on_bar(DEMO_COIN, bar(0, 100, **first))
    return result


def order(name, side=BUY, quantity="10", kind=MARKET, price=None, **kw):
    return Order(name, DEMO_COIN, side, kind, D(quantity), None if price is None else D(price), **kw)


def cents(value, up=False):
    """Exact fraction to cents, without the accounting under test."""
    scaled = F(value) * 100
    whole = math.ceil(scaled) if up else round(scaled)
    return D(whole) / 100


class AccountingTests(unittest.TestCase):
    def foreign(self):
        """A caller with unusual decimal settings."""
        context = localcontext()
        settings = context.__enter__()
        settings.prec, settings.rounding = 6, ROUND_UP
        self.addCleanup(context.__exit__, None, None, None)

    def trade(self):
        a = PaperAccount(D("99999.99"), costs=Costs(D("12.5"), D("0.50"), D(7), D(1)), limits=WIDE)
        a.on_bar(DEMO_COIN, bar(0, "1234.56"))
        a.submit(order("b", quantity="7.12345678"), T0 + HOUR)
        a.on_bar(DEMO_COIN, bar(1, "1234.57", c="1240.11"))
        a.submit(order("s", SELL, "3.00000001"), T0 + 2 * HOUR)
        a.on_bar(DEMO_COIN, bar(2, "1239.99"))
        return [a.cash, a.equity, a.realized, a.unrealized, a.exposure, a.buying_power,
                *(f.fee for t in a.tickets.values() for f in t.fills)]

    def test_account_does_not_depend_on_the_decimal_settings_of_the_caller(self):
        expected = self.trade()
        self.foreign()
        self.assertEqual(self.trade(), expected)

    def test_account_matches_an_exact_calculation(self):
        def slip(price, sign):
            moved = F(price) * (1 + F(sign * 7, 10000)) * 100
            return F(math.ceil(moved) if sign > 0 else math.floor(moved), 100)

        def fee(value):
            return max(cents(F(value) * F(125, 100000), up=True), D("0.50"))
        bought, sold = F("7.12345678"), F("3.00000001")
        paid = cents(bought * slip("1234.57", 1))
        got = cents(sold * slip("1239.99", -1))
        cash = D("99999.99") - paid - fee(paid) + got - fee(got)
        cost = cents(F(paid + fee(paid)) * sold / bought)
        held = cents((bought - sold) * F("1239.99"))
        self.assertEqual(self.trade()[:3], [cash, cash + held, got - fee(got) - cost])

    def test_backtest_does_not_depend_on_the_decimal_settings_of_the_caller(self):
        series = SyntheticSource(5).history(DEMO_COIN, "1h", 80)
        plan = backtest.Plan("sma_cross", (3, 9), D("0.333"), D("0.02"), D("0.031"))
        expected = backtest.run(series, plan, CASH)
        self.foreign()
        self.assertEqual(backtest.run(series, plan, CASH), expected)

    def test_helpers_do_not_depend_on_the_decimal_settings_of_the_caller(self):
        def values():
            return (paper.volatility_size(DEMO_COIN, D("99999.99"), D("0.01"), D("1.2345"), D("2.5")),
                    paper.risk_reward(D("100.01"), D("95.03"), D("117.77")))
        expected = values()
        self.foreign()
        self.assertEqual(values(), expected)

    def test_currency_of_an_account_is_checked(self):
        for bad in ("usd", "US", "USDT", "", None, 5, "ÜSD"):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "^CURRENCY$"):
                PaperAccount(CASH, currency=bad)
        self.assertEqual(PaperAccount(CASH, currency="EUR").currency, "EUR")

    def test_width_of_bollinger_bands_is_checked(self):
        values = [D(n) for n in range(1, 30)]
        for bad in (D("Infinity"), D("NaN"), D("sNaN"), D(0), D(-1), 2):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "^WIDTH$"):
                indicators.bollinger(values, 5, bad)


class OpeningTests(unittest.TestCase):
    """What only the end of a bar shows must not decide what happened at its open."""

    def opening_fill(self, **running):
        a = account(THIN, volume=70)
        a.submit(order("b"), T0 + HOUR)
        a.on_bar(DEMO_COIN, bar(1, 100, **running))
        ticket = a.tickets["b"]
        return ticket.status, ticket.filled, ticket.fill_price, a.cash

    def test_later_information_of_the_running_bar_changes_no_opening_fill(self):
        expected = self.opening_fill(volume=70)
        for running in (dict(volume=0), dict(volume=30), dict(volume=10**6), dict(h=150, volume=70),
                        dict(l=50, volume=70), dict(c=90, volume=70)):
            with self.subTest(running):
                self.assertEqual(self.opening_fill(**running), expected)

    def test_size_follows_the_last_completed_bar(self):
        for volume, filled in ((0, 0), (30, 3), (55, D("5.5")), (100, 10), (5000, 10)):
            with self.subTest(volume=volume):
                a = account(THIN, volume=volume)
                a.submit(order("b"), T0 + HOUR)
                a.on_bar(DEMO_COIN, bar(1, 100, volume=999))
                self.assertEqual(a.tickets["b"].filled, filled)

    def test_backtest_opening_fills_ignore_the_volume_of_the_running_bar(self):
        prices = [100, 100, 100, 100, 102, 104, 106, 108, 110, 112]
        plan = backtest.Plan("sma_cross", (2, 4), D("0.5"))

        def equity(volume):
            bars = tuple(bar(n, p, c=p + 1, volume=volume if n == 5 else 200) for n, p in enumerate(prices))
            series = Series(DEMO_COIN, "1h", "synthetic://t", bars)
            return backtest.run(series, plan, CASH, costs=THIN, limits=WIDE).equity
        # Entry at the open of bar 5. Value after bar 5 depends on that fill only.
        self.assertEqual(equity(0)[:7], equity(200)[:7])
        self.assertEqual(equity(10**6)[:7], equity(200)[:7])


class FillTests(unittest.TestCase):
    def stopped(self, **move):
        a = account(Costs(D(0), D("0.00"), D(100), D(1)))
        a.submit(order("b"), T0 + HOUR)
        a.on_bar(DEMO_COIN, bar(1, 100))
        a.submit(order("s", SELL, "10", STOP, "95"), T0 + 2 * HOUR)
        a.on_bar(DEMO_COIN, bar(2, **move))
        return a.tickets["b"].fills[0], a.tickets["s"].fills[0]

    def test_a_fill_inside_a_bar_is_not_stamped_with_its_open(self):
        _, inside = self.stopped(o=100, l=90)
        self.assertNotEqual(inside.at, T0 + 2 * HOUR)

    def test_a_fill_inside_a_bar_has_an_interval_and_no_time(self):
        opening, inside = self.stopped(o=100, l=90)
        self.assertEqual((opening.timing, opening.at), (paper.AT_OPEN, T0 + HOUR))
        self.assertEqual((inside.timing, inside.at), (paper.INSIDE_BAR, None))
        self.assertEqual((inside.opened_at, inside.closed_at), (T0 + 2 * HOUR, T0 + 3 * HOUR))

    def test_a_gap_through_the_stop_is_an_opening_fill(self):
        _, gap = self.stopped(o=90)
        self.assertEqual((gap.timing, gap.at, gap.reference, gap.price), (paper.AT_OPEN, T0 + 2 * HOUR, 90, D("89.10")))

    def test_price_before_slippage_and_amount(self):
        # 1 % against the account: 100 -> 101 for ten units; stop 95 -> 94.05 for ten units.
        opening, inside = self.stopped(o=100, l=90)
        self.assertEqual((opening.reference, opening.price, opening.slippage), (100, 101, D("10.00")))
        self.assertEqual((inside.reference, inside.price, inside.slippage), (95, D("94.05"), D("9.50")))

    def test_a_limit_has_no_slippage(self):
        a = account(Costs(D(0), D("0.00"), D(100), D(1)))
        a.submit(order("b", BUY, "10", LIMIT, "95"), T0 + HOUR)
        a.on_bar(DEMO_COIN, bar(1, 100, l=90))
        fill = a.tickets["b"].fills[0]
        self.assertEqual((fill.reference, fill.price, fill.slippage, fill.timing), (95, 95, 0, paper.INSIDE_BAR))

    def test_slippage_in_cents_matches_an_exact_calculation(self):
        a = PaperAccount(CASH, costs=Costs(D(0), D("0.00"), D(7), D(1)), limits=WIDE)
        a.on_bar(DEMO_COIN, bar(0, "33.33"))
        a.submit(order("b", quantity="1.23456789"), T0 + HOUR)
        a.on_bar(DEMO_COIN, bar(1, "33.37"))
        price = F(math.ceil(F("33.37") * F(10007, 10000) * 100), 100)
        quantity = F("1.23456789")
        self.assertEqual(a.tickets["b"].slippage, cents(quantity * price) - cents(quantity * F("33.37")))

    def test_stocks_record_their_real_closing_time(self):
        bars = SyntheticSource(1).history(DEMO_STOCK, "1d", 3).bars
        a = PaperAccount(CASH, costs=FREE, limits=WIDE)
        a.on_bar(DEMO_STOCK, bars[0])
        a.submit(Order("b", DEMO_STOCK, BUY, MARKET, D(1)), bars[0].closed_at)
        a.on_bar(DEMO_STOCK, bars[1])
        fill = a.tickets["b"].fills[0]
        self.assertEqual((fill.opened_at, fill.closed_at), (bars[1].opened_at, bars[1].closed_at))
        self.assertEqual(fill.closed_at - fill.opened_at, timedelta(hours=6, minutes=30))
