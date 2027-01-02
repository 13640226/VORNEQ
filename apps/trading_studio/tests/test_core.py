"""Trading Studio core: deterministic, offline, invented prices only."""
import ast
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path
import random
from threading import Thread
import time
import unittest

from apps.trading_studio import backtest, indicators as ind, market, paper
from apps.trading_studio.market import DEMO_COIN, DEMO_STOCK, Bar, Instrument, Series, SyntheticSource
from apps.trading_studio.paper import (
    BUY, CANCELLED, EXPIRED, FILLED, LIMIT, MARKET, OPEN, PARTIALLY_FILLED, REJECTED, SELL, STOP, Costs, Limits,
    Order, PaperAccount,
)

T0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
FREE = Costs(D(0), D("0.00"), D(0), D(1))
WIDE = Limits(D(1), D(1), D(1), D(1))
CASH = D("10000.00")


def bar(n, o, h=None, l=None, c=None, volume=1000000):
    o, c = D(o), D(c if c is not None else o)
    high, low = D(h) if h else max(o, c), D(l) if l else min(o, c)
    return Bar(T0 + n * HOUR, T0 + (n + 1) * HOUR, o, high, low, c, D(volume))


class IndicatorTests(unittest.TestCase):
    """Compared with a second implementation in exact fractions."""
    def setUp(self):
        self.bars = SyntheticSource(3).history(DEMO_COIN, "1h", 90).bars
        self.closes = [b.close for b in self.bars]
        self.f = [F(c) for c in self.closes]

    def same(self, actual, expected):
        self.assertEqual([a is None for a in actual], [e is None for e in expected])
        for a, e in zip(actual, expected):
            if e is not None:
                self.assertLess(abs(F(a) - e), F(1, 10**25))

    def wilder(self, values, n, start):
        out = [None] * len(values)
        for i in range(start + n - 1, len(values)):
            out[i] = sum(values[start:start + n]) / n if i == start + n - 1 else out[i - 1] + (values[i] - out[i - 1]) / n
        return out

    def test_sma_and_ema(self):
        f, n = self.f, 7
        self.same(ind.sma(self.closes, n), [sum(f[i - 6:i + 1]) / n if i >= 6 else None for i in range(90)])
        expected = [None] * 6 + [sum(f[:n]) / n]
        for value in f[n:]:
            expected.append(F(2, 8) * value + F(6, 8) * expected[-1])
        self.same(ind.ema(self.closes, n), expected)

    def test_rsi(self):
        changes = [F(0)] + [b - a for a, b in zip(self.f, self.f[1:])]
        up = self.wilder([max(c, 0) for c in changes], 14, 1)
        down = self.wilder([max(-c, 0) for c in changes], 14, 1)
        self.same(ind.rsi(self.closes), [None if a is None else 100 - 100 / (1 + a / b) for a, b in zip(up, down)])

    def test_rsi_published_example(self):
        # Widely reproduced 14-period worked example (first values 70.53, 66.32, 66.55).
        prices = ("44.3389 44.0902 44.1497 43.6124 44.3278 44.8264 45.0955 45.4245 45.8433 46.0826 45.8931 46.0328 "
                  "45.6140 46.2820 46.2820 46.0028 46.0328").split()
        values = [round(v, 2) for v in ind.rsi([D(p) for p in prices])[14:]]
        self.assertEqual(values, [D("70.53"), D("66.32"), D("66.55")])

    def test_macd(self):
        fast, slow = ind.ema(self.closes, 12), ind.ema(self.closes, 26)
        line, signal, histogram = ind.macd(self.closes)
        self.assertEqual((line.index(next(v for v in line if v is not None)), signal.count(None)), (25, 33))
        self.same(line, [None if b is None else F(a) - F(b) for a, b in zip(fast, slow)])
        self.same(signal[25:], [None if v is None else F(v) for v in ind.ema(line[25:], 9)])
        self.same(histogram, [None if b is None else F(a) - F(b) for a, b in zip(line, signal)])

    def test_bollinger(self):
        lower, middle, upper = ind.bollinger([D(v) for v in (2, 4, 4, 4, 5, 5, 7, 9)], 8)
        self.assertEqual((lower[-1], middle[-1], upper[-1]), (1, 5, 9))  # textbook deviation 2
        self.assertEqual(lower[:7], [None] * 7)

    def test_atr_vwap_stochastic_obv(self):
        bars = self.bars
        h, l, c, v = ([F(getattr(b, k)) for b in bars] for k in ("high", "low", "close", "volume"))
        true = [h[0] - l[0]] + [max(h[i], c[i - 1]) - min(l[i], c[i - 1]) for i in range(1, 90)]
        self.same(ind.atr(bars), self.wilder(true, 14, 0))
        self.same(ind.vwap(bars, 5), [None if i < 4 else sum((h[j] + l[j] + c[j]) / 3 * v[j] for j in range(i - 4, i + 1))
                                      / sum(v[i - 4:i + 1]) for i in range(90)])
        k = [None if i < 13 else 100 * (c[i] - min(l[i - 13:i + 1])) / (max(h[i - 13:i + 1]) - min(l[i - 13:i + 1]))
             for i in range(90)]
        actual_k, actual_d = ind.stochastic(bars)
        self.same(actual_k, k)
        self.same(actual_d, [None if i < 15 else sum(k[i - 2:i + 1]) / 3 for i in range(90)])
        volume = [F(0)]
        for i in range(1, 90):
            volume.append(volume[-1] + v[i] * ((c[i] > c[i - 1]) - (c[i] < c[i - 1])))
        self.same(ind.on_balance_volume(bars), volume)

    def test_adx(self):
        bars, n = self.bars, 5
        h, l, c = ([F(getattr(b, k)) for b in bars] for k in ("high", "low", "close"))
        plus, minus, true = [F(0)], [F(0)], [F(0)]
        for i in range(1, 90):
            a, b = h[i] - h[i - 1], l[i - 1] - l[i]
            plus.append(a if a > max(b, 0) else F(0))
            minus.append(b if b > max(a, 0) else F(0))
            true.append(max(h[i], c[i - 1]) - min(l[i], c[i - 1]))
        p, m, t = (self.wilder(x, n, 1) for x in (plus, minus, true))
        dx = [F(0) if t[i] is None else 100 * abs(p[i] - m[i]) / (p[i] + m[i]) for i in range(90)]
        adx, up, down = ind.adx(bars, n)
        self.same(adx, self.wilder(dx, n, n))
        self.same(up, [None if x is None else 100 * a / x for a, x in zip(p, t)])
        self.same(down, [None if x is None else 100 * b / x for b, x in zip(m, t)])

    def test_roc_cci_mfi(self):
        h, l, c, v = ([F(getattr(b, k)) for b in self.bars] for k in ("high", "low", "close", "volume"))
        self.same(ind.rate_of_change(self.closes, 7), [None if i < 7 else 100 * (c[i] - c[i - 7]) / c[i - 7] for i in range(90)])
        t, cci, mfi = [(a + b + d) / 3 for a, b, d in zip(h, l, c)], [None] * 90, [None] * 90
        for i in range(8, 90):
            window = t[i - 8:i + 1]
            mean = sum(window) / 9
            cci[i] = (t[i] - mean) * 1000 / 15 / (sum(abs(x - mean) for x in window) / 9)
        for i in range(9, 90):
            days = range(i - 8, i + 1)
            up = sum(t[j] * v[j] for j in days if t[j] > t[j - 1])
            down = sum(t[j] * v[j] for j in days if t[j] < t[j - 1])
            mfi[i] = 100 - 100 / (1 + up / down) if down else F(100)
        self.same(ind.commodity_channel_index(self.bars, 9), cci)
        self.same(ind.money_flow_index(self.bars, 9), mfi)

    def test_channels(self):
        h, l = ([F(getattr(b, k)) for b in self.bars] for k in ("high", "low"))
        low = [None if i < 6 else min(l[i - 6:i + 1]) for i in range(90)]
        high = [None if i < 6 else max(h[i - 6:i + 1]) for i in range(90)]
        for actual, expected in zip(ind.donchian(self.bars, 7),
                                    (low, [None if a is None else (a + b) / 2 for a, b in zip(low, high)], high)):
            self.same(actual, expected)
        middle, spread = ind.ema(self.closes, 6), ind.atr(self.bars, 9)
        for actual, sign in zip(ind.keltner(self.bars, 6, 9, D(3)), (-3, 0, 3)):
            self.same(actual, [None if s is None else F(m) + sign * F(s) for m, s in zip(middle, spread)])

    def test_ichimoku_shows_only_what_was_known(self):
        h, l = ([F(getattr(b, k)) for b in self.bars] for k in ("high", "low"))
        mid = lambda n, i: (max(h[i - n + 1:i + 1]) + min(l[i - n + 1:i + 1])) / 2 if i >= n - 1 else None
        conversion, base, a, b = ind.ichimoku(self.bars, 4, 9, 20)
        self.same(conversion, [mid(4, i) for i in range(90)])
        self.same(base, [mid(9, i) for i in range(90)])
        self.same(a, [(mid(4, i - 9) + mid(9, i - 9)) / 2 if i >= 17 else None for i in range(90)])
        self.same(b, [mid(20, i - 9) if i >= 28 else None for i in range(90)])

    def test_parabolic_sar_by_hand(self):
        # (high, low); closes in the middle. Step 0.1, limit 0.2.
        bars = [bar(n, D(h + l) / 2, h, l) for n, (h, l) in enumerate(((10, 8), (12, 9), (14, 11), (15, 12), (13, 7), (12, 6)))]
        stop, rising = ind.parabolic_sar(bars, D("0.1"), D("0.2"))
        # 8; 8+.1*(12-8)=8.4 but not above low 8; 8+.2*(14-8)=9.2 but not above low 9;
        # 9+.2*(15-9)=10.2 is broken by low 7 -> 15; 15+.1*(7-15)=14.2 but not below high 15.
        self.assertEqual(stop, [None, 8, 8, 9, 15, 15])
        self.assertEqual(rising, [None, True, True, True, False, False])

        # The speed never exceeds the limit: 8; 10.4 -> low 8; 8+.2*(30-8)=12.4.
        bars = [bar(n, h, h, l) for n, (h, l) in enumerate(((10, 8), (20, 15), (30, 22), (40, 30)))]
        self.assertEqual(ind.parabolic_sar(bars, D("0.2"), D("0.2"))[0], [None, 8, 8, D("12.4")])
        # The speed grows once per new extreme: 10; 10; 10+.2*(30-10)=14.
        bars = [bar(n, h, h, l) for n, (h, l) in enumerate(((12, 10), (20, 18), (30, 28), (40, 35)))]
        self.assertEqual(ind.parabolic_sar(bars, D("0.1"), D("0.5"))[0], [None, 10, 10, 14])
        # A lower second close starts a falling trend at the first high; a touch ends it.
        bars = [bar(0, 9, 10, 6), bar(1, 8, 9, 7), bar(2, 8, 10, 7)]
        self.assertEqual(ind.parabolic_sar(bars), ([None, 10, 7], [None, False, True]))

    def test_parabolic_sar_stays_on_its_side(self):
        for seed in range(20):
            bars = SyntheticSource(seed).history(DEMO_COIN, "1h", 200).bars
            stop, rising = ind.parabolic_sar(bars)
            self.assertEqual(set(rising[1:]), {True, False})
            for b, s, up in zip(bars[1:], stop[1:], rising[1:]):
                self.assertTrue(s <= b.low if up else s >= b.high)

    def test_fibonacci(self):
        self.assertEqual(ind.fibonacci_retracement(D(100), D(200)), tuple(D(x) for x in ("176.4", "161.8", "150", "138.2", "121.4")))
        self.assertEqual(ind.fibonacci_retracement(D(200), D(100), (D("0.5"),)), (150,))
        for bad in ((D(1), D(1)), (D(1), D(2), ()), (D(1), D(2), (D("1.1"),)), (1.0, D(2))):
            with self.assertRaises(ValueError):
                ind.fibonacci_retracement(*bad)

    def test_new_indicators_neutral_and_invalid(self):
        flat = [bar(n, 100) for n in range(8)]
        self.assertEqual((ind.commodity_channel_index(flat, 5)[-1], ind.money_flow_index(flat, 5)[-1]), (0, 50))
        self.assertEqual(ind.rate_of_change([D(0), D(1)], 1), [None, None])
        for call in (lambda: ind.keltner(flat, 5, 5, D(0)), lambda: ind.parabolic_sar(flat, D("0.3"), D("0.2")),
                     lambda: ind.parabolic_sar(flat, D(0)), lambda: ind.ichimoku(flat, 9, 9, 52), lambda: ind.donchian(flat, 0)):
            with self.assertRaises(ValueError):
                call()

    def all(self, bars):
        closes = [b.close for b in bars]
        out = [ind.sma(closes, 5), ind.ema(closes, 5), ind.rsi(closes, 5), ind.atr(bars, 5), ind.vwap(bars, 5),
               ind.on_balance_volume(bars), ind.deviation(closes, 5), ind.rate_of_change(closes, 5),
               ind.commodity_channel_index(bars, 5), ind.money_flow_index(bars, 5)]
        for group in (ind.macd(closes, 3, 6, 4), ind.bollinger(closes, 5), ind.stochastic(bars, 5), ind.adx(bars, 5),
                      ind.donchian(bars, 5), ind.keltner(bars, 5, 4), ind.parabolic_sar(bars), ind.ichimoku(bars, 2, 5, 9)):
            out.extend(group)
        return out

    def test_no_value_depends_on_a_later_bar(self):
        full = self.all(self.bars)
        for cut in (1, 5, 6, 11, 30, 60):
            for whole, part in zip(full, self.all(self.bars[:cut])):
                self.assertEqual(whole[:cut], part)

    def test_short_flat_and_invalid_input(self):
        self.assertTrue(all(x == [] for x in self.all(())))
        flat = [bar(n, 100) for n in range(20)]
        self.assertEqual((ind.rsi([D(1)] * 20, 5)[-1], ind.stochastic(flat, 5)[0][-1], ind.adx(flat, 5)[0][-1]), (50, 50, 0))
        self.assertIsNone(ind.vwap([bar(n, 100, volume=0) for n in range(5)], 5)[-1])
        for call in (lambda: ind.sma([D(1)], 0), lambda: ind.sma([D(1)], True), lambda: ind.sma([1.0], 1),
                     lambda: ind.sma([D("NaN")], 1), lambda: ind.macd([D(1)], 5, 5), lambda: ind.ema([D(1)], 1001)):
            with self.assertRaises(ValueError):
                call()


class MarketTests(unittest.TestCase):
    def refused(self, code, call, *args, **kw):
        with self.assertRaises(ValueError) as caught:
            call(*args, **kw)
        self.assertEqual(str(caught.exception), code)

    def test_instrument_and_bar_validation(self):
        for change in ({"symbol": ""}, {"symbol": "demo"}, {"symbol": "A B"}, {"symbol": "<X>"}, {"symbol": "Å"},
                       {"asset_class": "FOREX"}, {"currency": "usd"}, {"price_scale": 9}, {"quantity_scale": True}):
            with self.subTest(change), self.assertRaises(ValueError):
                replace(DEMO_STOCK, **change)
        for args in ((0, "100", "99"), (0, "100", None, "101"), (0, "0"), (0, "-1")):
            with self.subTest(args), self.assertRaises(ValueError):
                bar(*args)
        with self.assertRaises(ValueError):
            bar(0, 1, volume=-1)
        for bad in ("NaN", "sNaN", "Infinity"):
            for name in ("open", "high", "low", "close", "volume"):
                with self.subTest(bad=bad, name=name), self.assertRaises(ValueError):
                    replace(bar(0, 1), **{name: D(bad)})
        with self.assertRaises(ValueError):
            Bar(datetime(2024, 1, 1), T0 + HOUR, *[D(1)] * 5)

    def test_series_order_gaps_and_scale(self):
        make = lambda bars, i=DEMO_COIN, t="1h", **k: Series(i, t, "synthetic://test", tuple(bars), **k)
        good = [bar(n, 100) for n in range(4)]
        make(good)
        self.refused("BAR_GAP", make, good[:1] + good[2:])
        self.refused("BAR_ORDER", make, [good[1], good[0]])
        self.refused("BAR_ORDER", make, [good[0], good[0]])
        self.refused("EXCESS_PRECISION", make, [bar(0, "1.001")])
        self.refused("BARS", make, [])
        self.refused("STOCK_TIMEFRAME", make, good, DEMO_STOCK)

    def test_stock_calendar(self):
        series = SyntheticSource().history(DEMO_STOCK, "1d", 10)
        self.assertTrue(all(b.opened_at.weekday() < 5 for b in series.bars))
        missing = series.bars[:2] + series.bars[3:]
        self.refused("BAR_GAP", replace, series, bars=missing)
        day = series.bars[2].opened_at.date()
        replace(series, bars=missing, holidays=frozenset({day}))
        self.refused("BAR_ON_CLOSED_DAY", replace, series, holidays=frozenset({day}))

    def test_synthetic_source_is_repeatable_and_only_serves_invented_symbols(self):
        a, b = (SyntheticSource(5).history(DEMO_COIN, "1d", 50) for _ in range(2))
        self.assertEqual(a, b)
        self.assertNotEqual(a.bars, SyntheticSource(6).history(DEMO_COIN, "1d", 50).bars)
        self.assertTrue(a.source.startswith("synthetic://"))
        self.refused("UNKNOWN_SYNTHETIC_INSTRUMENT", SyntheticSource().history,
                     Instrument("REAL", "STOCK", "USD", 2, 0), "1d", 5)

    def test_synthetic_prices_cannot_carry_another_label(self):
        series = SyntheticSource().history(DEMO_STOCK, "1d", 5)
        self.assertTrue(series.synthetic)
        self.assertTrue(backtest.run(series, backtest.Plan("sma_cross", (1, 2)), CASH).synthetic)
        self.refused("SYNTHETIC_LABEL", replace, series, source="exchange feed")
        self.refused("SYNTHETIC_LABEL", replace, series, instrument=Instrument("REAL", "STOCK", "USD", 2, 0))

    def test_freshness(self):
        b = bar(0, 100)
        market.require_fresh(b, b.closed_at + HOUR, HOUR)
        self.refused("STALE_MARKET_DATA", market.require_fresh, b, b.closed_at + HOUR + timedelta(seconds=1), HOUR)
        self.refused("BAR_NOT_CLOSED", market.require_fresh, b, b.opened_at, HOUR)


class PaperFixture(unittest.TestCase):
    def account(self, costs=FREE, limits=WIDE, cash=CASH, first=100, **kw):
        self.a = PaperAccount(cash, costs=costs, limits=limits)
        self.n = 0
        self.bar(first, **kw)
        return self.a

    def bar(self, *args, **kw):
        filled = self.a.on_bar(DEMO_COIN, bar(self.n, *args, **kw))
        self.n += 1
        return filled

    def order(self, side=BUY, quantity="10", kind=MARKET, price=None, name=None, **kw):
        self.count = getattr(self, "count", 0) + 1
        return Order(name or f"o{self.count}", kw.pop("instrument", DEMO_COIN), side, kind, D(quantity),
                     None if price is None else D(price), **kw)

    def submit(self, *args, now=None, **kw):
        return self.a.submit(self.order(*args, **kw), now or T0 + self.n * HOUR)

    def ticket(self, ticket):
        return self.a.tickets[ticket.order.client_id]


class OrderTests(PaperFixture):
    def test_market_order_fills_at_the_next_open_never_at_a_known_price(self):
        self.account()
        t = self.submit()
        self.assertEqual((t.status, self.a.cash), (OPEN, CASH))
        self.bar(105, c=110)
        done = self.ticket(t)
        self.assertEqual((done.status, done.fill_price, done.filled_at), (FILLED, 105, T0 + HOUR))
        self.assertEqual((self.a.cash, self.a.equity, self.a.unrealized), (D("8950.00"), D("10050.00"), D("50.00")))

    def test_order_placed_after_the_open_waits_one_more_bar(self):
        self.account()
        t = self.submit(now=T0 + self.n * HOUR + timedelta(minutes=1))
        self.bar(105)
        self.assertEqual(self.ticket(t).status, OPEN)
        self.bar(106)
        self.assertEqual(self.ticket(t).fill_price, 106)

    def test_limit_and_stop_prices(self):
        cases = ((BUY, LIMIT, 95, dict(o=100, l=96), None), (BUY, LIMIT, 95, dict(o=100, l=95), None),
                 (BUY, LIMIT, 95, dict(o=100, l=94), 95), (BUY, LIMIT, 95, dict(o=95), None),
                 (BUY, LIMIT, 95, dict(o=90), 90), (BUY, STOP, 105, dict(o=100, h=104), None),
                 (BUY, STOP, 105, dict(o=100, h=106), 105), (BUY, STOP, 105, dict(o=108), 108),
                 (SELL, LIMIT, 105, dict(o=100, h=104), None), (SELL, LIMIT, 105, dict(o=100, h=105), None),
                 (SELL, LIMIT, 105, dict(o=100, h=106), 105),
                 (SELL, LIMIT, 105, dict(o=110), 110), (SELL, STOP, 95, dict(o=100, l=96), None),
                 (SELL, STOP, 95, dict(o=100, l=94), 95), (SELL, STOP, 95, dict(o=90), 90))
        for side, kind, price, move, expected in cases:
            with self.subTest(side=side, kind=kind, move=move):
                self.account()
                if side == SELL:
                    self.submit()
                    self.bar(100)
                t = self.submit(side, "5", kind, price)
                self.bar(**move)
                self.assertEqual(self.ticket(t).fill_price, expected)

    def test_costs_always_work_against_the_account(self):
        costs = Costs(D(10), D("1.00"), D(100), D(1))
        self.account(costs)
        t = self.submit(quantity="1")
        self.bar(100)
        self.assertEqual((self.ticket(t).fill_price, self.ticket(t).fee), (D(101), D("1.00")))
        s = self.submit(SELL, "1")
        self.bar(100)
        self.assertEqual((self.ticket(s).fill_price, self.ticket(s).realized), (D(99), D("-4.00")))
        self.assertEqual(costs.fee(D("1000.01")), D("1.01"))  # rounded up

    def test_fee_above_the_proceeds_never_makes_cash_negative(self):
        self.account(Costs(D(0), D("5.00"), D(0), D(1)), cash=D("105.00"))
        self.submit(quantity="1")
        self.bar(100)
        dust = self.submit(SELL, "0.01")
        self.bar(100)
        self.assertEqual((self.a.cash, self.ticket(dust).status, self.ticket(dust).reason),
                         (D("0.00"), REJECTED, "INSUFFICIENT_FUNDS"))
        self.submit(SELL, "1")
        self.bar(100)
        self.assertEqual(self.a.cash, D("95.00"))

    def test_parallel_duplicates_and_orders_are_serialised(self):
        self.account(limits=replace(WIDE, max_open_orders=5))
        same, inside, overlaps = self.order(name="same"), [0], []
        original = self.a._refusal

        def slow(order, now):
            inside[0] += 1
            overlaps.append(inside[0])
            time.sleep(0.002)
            inside[0] -= 1
            return original(order, now)
        self.a._refusal = slow
        orders = [same] * 4 + [self.order(quantity="1", name=f"p{n}") for n in range(8)]
        threads = [Thread(target=self.a.submit, args=(o, T0 + HOUR)) for o in orders]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(set(overlaps), {1})
        self.assertEqual(len(self.a.log), 9)
        self.assertLessEqual(sum(t.status == OPEN for t in self.a.tickets.values()), 5)
        self.assertEqual(sorted(t.sequence for t in self.a.tickets.values()), list(range(1, 10)))

    THIN = replace(FREE, max_volume_share=D("0.1"))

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

    def test_open_execution_comes_before_anything_inside_the_bar(self):
        self.account()
        self.submit()
        self.bar(100)
        stop = self.submit(SELL, "10", STOP, 95, group="g")
        sale = self.submit(SELL, "10", group="g")
        self.bar(100, l=90)
        self.assertEqual((self.ticket(sale).fill_price, self.ticket(stop).status), (100, CANCELLED))

    def test_expiry(self):
        end = T0 + 3 * HOUR
        self.account()
        late, held = (self.submit(BUY, "1", LIMIT, 95, expires_at=end) for _ in range(2))
        self.bar(100)
        self.a.cancel(held.order.client_id)
        self.bar(100)  # ends exactly at the limit: still valid
        self.assertEqual(self.ticket(late).status, OPEN)
        self.bar(90)
        self.assertEqual((self.ticket(late).status, self.ticket(late).fills, self.a.reserved), (EXPIRED, (), 0))
        self.assertEqual(self.ticket(held).status, CANCELLED)
        self.assertEqual(self.submit(expires_at=T0 + self.n * HOUR).reason, "ALREADY_EXPIRED")
        cut = self.submit(BUY, "1", LIMIT, 95, expires_at=T0 + self.n * HOUR + timedelta(minutes=30))
        self.bar(80)  # ends after the limit: nobody knows when the price was reached
        self.assertEqual(self.ticket(cut).status, EXPIRED)
        with self.assertRaises(ValueError):
            self.order(expires_at=datetime(2024, 1, 2))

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

    def test_group_members_must_be_real_alternatives(self):
        self.account()
        self.submit()
        self.bar(100)
        self.submit(SELL, "10", STOP, 90, group="g")
        self.assertEqual(self.submit(BUY, "1", LIMIT, 90, group="g").reason, "GROUP_MISMATCH")

    def test_fill_is_refused_midway_without_losing_the_first_part(self):
        self.account(self.THIN, limits=replace(WIDE, max_position=D("0.1")), volume=50)
        t = self.submit()
        self.bar(100)
        self.bar(150)
        done = self.ticket(t)
        self.assertEqual((done.status, done.reason, done.filled), (CANCELLED, "POSITION_LIMIT", 5))

    def test_repeated_id_never_trades_twice(self):
        self.account()
        order = self.order(name="same")
        first = self.a.submit(order, T0 + HOUR)
        self.assertEqual(self.a.submit(order, T0 + HOUR), first)
        self.bar(100)
        self.assertEqual(self.a.submit(order, T0 + 9 * HOUR).status, FILLED)
        self.bar(100)
        self.assertEqual(self.a.positions[DEMO_COIN].quantity, 10)
        with self.assertRaisesRegex(ValueError, "ORDER_ID_CONFLICT"):
            self.a.submit(replace(order, quantity=D(11)), T0 + 9 * HOUR)

    def test_group_fills_once_and_the_stop_wins_inside_one_bar(self):
        self.account()
        self.submit()
        self.bar(100)
        gain = self.submit(SELL, "10", LIMIT, 110, group="g")
        stop = self.submit(SELL, "10", STOP, 90, group="g")
        self.bar(100, h=115, l=85)
        self.assertEqual((self.ticket(stop).status, self.ticket(gain).status), (FILLED, CANCELLED))
        self.assertEqual(self.a.positions, {})

    def test_invalid_orders_do_not_exist(self):
        for change in ({"venue": "LIVE"}, {"venue": None}, {"quantity": D(-1)}, {"quantity": D(0)}, {"quantity": 1.5},
                       {"quantity": D("NaN")}, {"quantity": D("0.000000001")}, {"side": "SHORT"}, {"kind": "ICEBERG"},
                       {"price": D(1)}, {"kind": LIMIT}, {"client_id": ""}, {"client_id": None}, {"client_id": "a\n"},
                       {"client_id": "x" * 65}, {"instrument": "DEMO-COIN"}, {"group": ""}):
            with self.subTest(change), self.assertRaises(ValueError):
                replace(self.order(), **change)
        for price in ("0", "-5", "NaN", "1.001"):
            with self.subTest(price), self.assertRaises(ValueError):
                self.order(kind=LIMIT, price=price)

    def test_refusals_are_recorded_with_a_reason(self):
        self.account()
        euro = replace(DEMO_COIN, symbol="DEMO-EURO", currency="EUR")
        other = replace(DEMO_COIN, symbol="DEMO-TWO")
        for reason, args, kw in (("INSUFFICIENT_FUNDS", (BUY, "101"), {}), ("INSUFFICIENT_POSITION", (SELL, "1"), {}),
                                 ("CURRENCY", (), {"instrument": euro}), ("NO_MARKET_DATA", (), {"instrument": other}),
                                 ("STALE_MARKET_DATA", (), {"now": T0 + timedelta(days=9)})):
            with self.subTest(reason):
                self.a.now = None
                t = self.submit(*args, **kw)
                self.assertEqual((t.status, t.reason), (REJECTED, reason))
        self.assertEqual(self.a.log[-1][1], REJECTED)
        self.assertEqual(self.a.cash, CASH)

    def test_replayed_bar_reversed_time_and_open_order_limit(self):
        self.account(limits=replace(WIDE, max_open_orders=1))
        with self.assertRaisesRegex(ValueError, "BAR_REPLAYED"):
            self.a.on_bar(DEMO_COIN, bar(0, 100))
        with self.assertRaisesRegex(ValueError, "TIME_REVERSED"):
            self.submit(now=T0)
        t = self.submit()
        self.assertEqual(self.submit().reason, "TOO_MANY_ORDERS")
        self.assertEqual(self.a.cancel(t.order.client_id).status, CANCELLED)
        with self.assertRaisesRegex(ValueError, "ORDER_NOT_OPEN"):
            self.a.cancel(t.order.client_id)


class RiskTests(PaperFixture):
    TWO = replace(DEMO_COIN, symbol="DEMO-TWO")

    def test_open_purchases_reserve_cash_and_release_it(self):
        self.account(Costs(D(100), D("0.00"), D(100), D(1)))
        first = self.submit(BUY, "60", LIMIT, 100)
        self.assertEqual((self.a.reserved, self.a.buying_power), (D("6060.00"), D("3940.00")))
        self.assertEqual(self.submit(quantity="39").reason, "INSUFFICIENT_FUNDS")  # 101 each and 1 % fee
        market_order = self.submit(quantity="38")
        self.assertEqual(self.a.reserved, D("6060.00") + D("3838.00") + D("38.38"))
        self.a.cancel(first.order.client_id)
        self.a.cancel(market_order.order.client_id)
        self.assertEqual(self.a.reserved, 0)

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

    def test_limits_apply_after_fees(self):
        self.account(Costs(D(100), D("0.00"), D(0), D(1)), replace(WIDE, max_position=D("0.5")))
        self.assertEqual(self.submit(quantity="50").reason, "POSITION_LIMIT")
        self.assertEqual(self.submit(quantity="49.75").status, OPEN)

    def test_sales_of_other_instruments_do_not_count(self):
        self.account()
        self.a.on_bar(self.TWO, bar(0, 100))
        for instrument in (DEMO_COIN, self.TWO):
            self.submit(instrument=instrument)
        self.a.on_bars({DEMO_COIN: bar(1, 100), self.TWO: bar(1, 100)})
        for instrument in (DEMO_COIN, self.TWO):
            self.assertEqual(self.submit(SELL, "10", STOP, 90, instrument=instrument, now=T0 + 2 * HOUR).status, OPEN)

    def test_sales_at_the_open_come_before_purchases(self):
        self.account()
        self.a.on_bar(self.TWO, bar(0, 100))
        self.submit(quantity="60")
        self.a.on_bars({DEMO_COIN: bar(1, 100), self.TWO: bar(1, 100)})
        purchase = self.submit(quantity="40", instrument=self.TWO, now=T0 + 2 * HOUR)
        self.submit(SELL, "60", now=T0 + 2 * HOUR)
        self.a.on_bars({DEMO_COIN: bar(2, 100), self.TWO: bar(2, 101)})
        self.assertEqual(self.ticket(purchase).status, FILLED)

    def test_alternatives_reserve_only_the_larger_one(self):
        self.account()
        self.submit(BUY, "60", LIMIT, 90, group="g")
        self.submit(BUY, "60", STOP, 110, group="g")
        self.assertEqual(self.a.reserved, D("6600.00"))

    def test_open_purchases_count_towards_the_limits(self):
        for limit, reason in (("max_position", "POSITION_LIMIT"), ("max_exposure", "EXPOSURE_LIMIT"),
                              ("max_asset_class", "ASSET_CLASS_LIMIT")):
            with self.subTest(limit):
                self.account(limits=replace(WIDE, **{limit: D("0.5")}))
                self.a.on_bar(self.TWO, bar(0, 100))
                self.submit(quantity="30")
                self.assertEqual(self.submit(quantity="21").reason, reason)
                other = self.submit(quantity="21", instrument=self.TWO)
                self.assertEqual(other.reason, "" if limit == "max_position" else reason)

    def test_a_position_cannot_be_sold_twice(self):
        self.account()
        self.submit()
        self.bar(100)
        self.submit(SELL, "6", STOP, 90)
        self.assertEqual(self.submit(SELL, "5").reason, "INSUFFICIENT_POSITION")
        self.assertEqual(self.submit(SELL, "4").status, OPEN)

    def test_late_bar_of_another_symbol_is_refused_and_changes_nothing(self):
        self.account(limits=replace(WIDE, max_daily_loss=D("0.05")))
        self.submit(quantity="100")
        self.bar(100)
        self.bar(100, c=96)
        before = (self.a.day, self.a.day_start, self.a.now, dict(self.a.prices))
        with self.assertRaisesRegex(ValueError, "BAR_OUT_OF_ORDER"):
            self.a.on_bar(self.TWO, bar(0, 50))
        self.assertEqual((self.a.day, self.a.day_start, self.a.now, self.a.prices), before)
        self.bar(94)
        self.assertEqual(self.a.halted, "DAILY_LOSS")

    def test_an_earlier_session_day_does_not_restart_the_daily_loss(self):
        self.a = PaperAccount(CASH, costs=FREE, limits=replace(WIDE, max_daily_loss=D("0.05")))
        self.n = 23
        self.bar(100)
        self.submit(quantity="100")
        self.bar(100)
        self.bar(100, c=96)
        # Opened on the previous day, ends at the same moment as the last bar.
        long = Bar(T0 + 22 * HOUR, T0 + 26 * HOUR, *[D(50)] * 4, D(1))
        self.a.on_bar(self.TWO, long)
        self.assertEqual((self.a.day_start, self.a.day), (CASH, (T0 + 24 * HOUR).date()))
        self.bar(94)
        self.assertEqual(self.a.halted, "DAILY_LOSS")

    def test_joint_step_is_validated_before_it_changes_anything(self):
        self.account()
        t = self.submit()
        for bars, code in (({DEMO_COIN: bar(1, 100), self.TWO: bar(2, 50)}, "BARS_NOT_ALIGNED"),
                           ({self.TWO: bar(0, 50), DEMO_COIN: bar(0, 100)}, "BAR_REPLAYED"),
                           ({DEMO_COIN: bar(1, 100), self.TWO: bar(1, "1.001")}, "EXCESS_PRECISION"),
                           ({}, "BAR"), ([], "BAR"), ({"DEMO": bar(1, 100)}, "BAR")):
            with self.subTest(code), self.assertRaisesRegex(ValueError, f"^{code}$"):
                self.a.on_bars(bars)
            self.assertEqual((self.ticket(t).status, self.a.cash, list(self.a.prices)), (OPEN, CASH, [DEMO_COIN]))

    def test_losses_are_judged_once_all_prices_of_a_step_are_known(self):
        self.account(limits=replace(WIDE, max_drawdown=D("0.1")))
        self.a.on_bar(self.TWO, bar(0, 100))
        self.submit(quantity="50")
        self.submit(quantity="50", instrument=self.TWO)
        self.a.on_bars({DEMO_COIN: bar(1, 100), self.TWO: bar(1, 100)})
        self.a.on_bars({DEMO_COIN: bar(2, 70), self.TWO: bar(2, 130)})  # total unchanged
        self.assertEqual((self.a.equity, self.a.halted, self.a.peak), (CASH, "", CASH))

    def test_money_earned_inside_a_bar_cannot_pay_for_its_open(self):
        self.account()
        self.a.on_bar(self.TWO, bar(0, 100))
        self.submit(quantity="60")
        self.a.on_bars({DEMO_COIN: bar(1, 100), self.TWO: bar(1, 100)})
        self.submit(SELL, "60", STOP, 90, now=T0 + 2 * HOUR)
        purchase = self.submit(quantity="40", instrument=self.TWO, now=T0 + 2 * HOUR)
        self.a.on_bars({DEMO_COIN: bar(2, 100, l=80), self.TWO: bar(2, 101)})
        self.assertEqual(self.ticket(purchase).reason, "INSUFFICIENT_FUNDS")

    def test_risk_reward(self):
        self.assertEqual(paper.risk_reward(D(100), D(95), D(115)), 3)
        for bad in ((D(100), D(100), D(110)), (D(100), D(95), D(100)), (D(100), D(0), D(110)),
                    (D("NaN"), D(95), D(110)), (100, 95, 110)):
            with self.assertRaisesRegex(ValueError, "RISK_REWARD_INPUT"):
                paper.risk_reward(*bad)

    def test_position_and_exposure_limits(self):
        self.account(limits=replace(WIDE, max_position=D("0.25")))
        self.assertEqual(self.submit(quantity="25").status, OPEN)
        self.assertEqual(self.submit(quantity="25.01").reason, "POSITION_LIMIT")
        self.account(limits=replace(WIDE, max_exposure=D("0.5")))
        self.assertEqual(self.submit(quantity="50.01").reason, "EXPOSURE_LIMIT")

    def test_limits_are_checked_again_at_the_real_price(self):
        self.account(limits=replace(WIDE, max_position=D("0.25")))
        t = self.submit(quantity="25")
        self.bar(120)
        self.assertEqual((self.ticket(t).status, self.ticket(t).reason), (REJECTED, "POSITION_LIMIT"))
        self.account()
        first, second = self.submit(quantity="60"), self.submit(quantity="60")
        self.bar(100)
        self.assertEqual((self.ticket(first).status, self.ticket(second).reason), (FILLED, "INSUFFICIENT_FUNDS"))

    def test_daily_loss_halts_buying_but_not_selling(self):
        self.account(limits=replace(WIDE, max_daily_loss=D("0.05")))
        self.submit(quantity="50")
        self.bar(100)
        waiting = self.submit(BUY, "1", LIMIT, 50)
        self.bar(100, c=90)
        self.assertEqual(self.a.halted, "")  # exactly 5 % is still allowed
        self.bar(89)
        self.assertEqual((self.a.halted, self.ticket(waiting).status), ("DAILY_LOSS", CANCELLED))
        self.assertEqual(self.submit().reason, "HALTED")
        sale = self.submit(SELL, "50")
        self.bar(89)
        self.assertEqual(self.ticket(sale).status, FILLED)

    def test_drawdown_is_measured_from_the_peak_and_resume_is_deliberate(self):
        self.account(limits=replace(WIDE, max_drawdown=D("0.2")))
        self.submit(quantity="100")
        self.bar(100)
        self.bar(150)
        self.bar(121)
        self.assertEqual(self.a.halted, "")
        self.bar(119)
        self.assertEqual(self.a.halted, "DRAWDOWN")
        self.bar(150)
        self.assertEqual(self.a.halted, "DRAWDOWN")
        self.a.resume()
        self.assertEqual((self.a.halted, self.a.peak), ("", self.a.equity))

    def test_emergency_stop_cancels_purchases_only(self):
        self.account()
        self.submit()
        self.bar(100)
        buy, protect = self.submit(BUY, "1", LIMIT, 50), self.submit(SELL, "10", STOP, 90)
        self.a.halt("USER")
        self.assertEqual((self.ticket(buy).status, self.ticket(protect).status), (CANCELLED, OPEN))

    def test_volatility_size(self):
        self.assertEqual(paper.volatility_size(DEMO_STOCK, CASH, D("0.01"), D("3"), D(2)), 16)
        for bad in ((D(0), D(1)), (D(1), D(0)), (D("NaN"), D(1))):
            with self.assertRaises(ValueError):
                paper.volatility_size(DEMO_STOCK, CASH, D("0.01"), *bad)

    def test_configuration_ranges(self):
        for call in (lambda: Limits(max_position=D("1.01")), lambda: Limits(max_daily_loss=D(0)), lambda: Limits(max_open_orders=0),
                     lambda: Limits(max_drawdown=0.2), lambda: Costs(fee_bps=D(1001)), lambda: Costs(fee_bps=D(-1)),
                     lambda: PaperAccount(D("0.00")), lambda: PaperAccount(D("1.001")), lambda: PaperAccount(100)):
            with self.assertRaises(ValueError):
                call()


class MoneyTests(PaperFixture):
    def test_no_cent_appears_or_disappears_in_random_trading(self):
        for seed in range(25):
            rng = random.Random(seed)
            self.account(Costs(D("12.5"), D("0.50"), D(7), D(1)), cash=D("5000.00"))
            price = 10000
            for _ in range(120):
                side = rng.choice((BUY, SELL))
                quantity = D(rng.randint(1, 3 * 10**8)).scaleb(-8)
                kind = rng.choice((MARKET, LIMIT, STOP))
                level = None if kind == MARKET else D(price + rng.randint(-300, 300)).scaleb(-2)
                self.submit(side, quantity, kind, level, name=f"r{self.n}")
                price = max(500, price + rng.randint(-250, 250))
                o, c = D(price).scaleb(-2), D(max(400, price + rng.randint(-100, 100))).scaleb(-2)
                self.bar(o, h=max(o, c) + 1, l=min(o, c) - 1, c=c, volume=rng.choice((1, 3, 1000)))
                a = self.a
                self.assertGreaterEqual(a.reserved, 0)
                bought, sold = (sum(t.filled for t in a.tickets.values() if t.order.side == x) for x in (BUY, SELL))
                self.assertEqual(bought - sold, sum(p.quantity for p in a.positions.values()))
                self.assertTrue(all((t.remaining == 0) == (t.status == FILLED) for t in a.tickets.values()))
                self.assertEqual(a.equity, a.initial + a.realized + a.unrealized)
                self.assertGreaterEqual(a.cash, 0)
                self.assertTrue(all(p.quantity > 0 and p.cost >= 0 for p in a.positions.values()))
                self.assertEqual(a.cash.as_tuple().exponent, -2)
            self.assertGreater(sum(t.status == FILLED for t in self.a.tickets.values()), 10)
            self.assertTrue(any(len(t.fills) > 1 for t in self.a.tickets.values()))

    def test_accounts_share_nothing(self):
        one, two = self.account(), PaperAccount(CASH)
        self.submit()
        self.bar(100)
        self.assertEqual((two.positions, two.tickets, two.log, two.cash), ({}, {}, [], CASH))
        self.assertTrue(one.positions)


class BacktestTests(unittest.TestCase):
    PLAN = backtest.Plan("sma_cross", (2, 4), D("0.5"))

    def series(self, prices, **kw):
        return Series(DEMO_COIN, "1h", "synthetic://test", tuple(bar(n, p, **kw) for n, p in enumerate(prices)))

    def run_(self, prices, plan=None, **kw):
        kw = {"costs": FREE, "limits": WIDE, **kw}
        return backtest.run(self.series(prices), plan or self.PLAN, CASH, **kw)

    def test_hand_computed_round_trip(self):
        # Rise seen at close 4 -> buy at open 5 (104); averages equal at close 7 -> sell at open 8 (95).
        report = self.run_([100, 100, 100, 100, 102, 104, 106, 100, 95, 90, 90])
        quantity = (CASH / 2 / 102).quantize(D("0.00000001"), rounding="ROUND_FLOOR")
        expected = CASH - (quantity * 104).quantize(D("0.01")) + (quantity * 95).quantize(D("0.01"))
        self.assertEqual((report.equity[-1], report.trades, report.win_rate, report.profit_factor), (expected, 1, 0, 0))
        self.assertEqual(report.benchmark_return, D(90) / 100 - 1)
        self.assertAlmostEqual(report.exposure, D(3) / 11, places=20)

    def test_changing_the_future_does_not_change_the_past(self):
        base = list(SyntheticSource(9).history(DEMO_COIN, "1h", 120).bars)
        plan = backtest.Plan("sma_cross", (3, 9), D("0.2"), D("0.02"), D("0.03"))
        full = backtest.run(Series(DEMO_COIN, "1h", "synthetic://t", tuple(base)), plan, CASH)
        for cut in (30, 61, 90):
            changed = base[:cut] + [replace(b, open=b.open * 2, high=b.high * 2, low=b.low * 2, close=b.close * 2)
                                    for b in base[cut:]]
            other = backtest.run(Series(DEMO_COIN, "1h", "synthetic://t", tuple(changed)), plan, CASH)
            self.assertEqual(full.equity[:cut + 1], other.equity[:cut + 1])
            self.assertNotEqual(full.equity, other.equity)

    def test_stop_loss_and_take_profit(self):
        rise = [100, 100, 100, 100, 102, 104]
        stop = self.run_(rise + [104, 80, 80, 80], replace(self.PLAN, stop_loss=D("0.1")))
        gain = self.run_(rise + [104, 120, 130, 140], replace(self.PLAN, take_profit=D("0.1")))
        self.assertEqual((stop.trades, stop.win_rate), (1, 0))
        self.assertEqual(gain.win_rate, 1)
        self.assertIsNone(gain.profit_factor)  # no loss: a ratio would be meaningless

    def test_costs_reduce_the_result(self):
        prices = [100, 100, 100, 100, 102, 104, 106, 100, 95, 90, 90]
        self.assertLess(self.run_(prices, costs=Costs(max_volume_share=D(1))).equity[-1], self.run_(prices).equity[-1])

    def two(self, first, second, **kw):
        other = replace(self.series(second), instrument=replace(DEMO_COIN, symbol="DEMO-TWO"))
        kw = {"costs": FREE, "limits": WIDE, **kw}
        return backtest.run_portfolio(((self.series(first), self.PLAN), (other, self.PLAN)), CASH, **kw)

    def test_portfolio_shares_one_account(self):
        wave, flat = [100, 100, 100, 100, 102, 104, 106, 100, 95, 90, 90], [100] * 11
        alone, both = self.run_(wave), self.two(wave, flat)
        self.assertEqual((both.equity, both.trades), (alone.equity, 1))
        self.assertEqual(both.benchmark_return, alone.benchmark_return / 2)
        plan = replace(self.PLAN, size=D("0.6"))
        twin = replace(self.series(wave), instrument=replace(DEMO_COIN, symbol="DEMO-TWO"))
        crowded = backtest.run_portfolio(((self.series(wave), plan), (twin, plan)), CASH, costs=FREE, limits=WIDE)
        self.assertEqual(crowded.trades, 1)  # the money is already reserved for the first

    def test_portfolio_input_is_checked(self):
        coin, stock = self.series([100] * 10), SyntheticSource().history(DEMO_STOCK, "1d", 10)
        late = replace(coin, instrument=replace(DEMO_COIN, symbol="DEMO-TWO"),
                       bars=tuple(bar(n + 1, 100) for n in range(10)))
        real = replace(coin, instrument=replace(DEMO_COIN, symbol="REAL"), source="feed")
        for parts, code in (((), "INPUT"), ([(coin, self.PLAN)], "INPUT"), (((coin,),), "INPUT"),
                            (((coin, self.PLAN),) * 2, "DUPLICATE_INSTRUMENT"),
                            (((coin, self.PLAN), (late, self.PLAN)), "SERIES_NOT_ALIGNED"),
                            (((coin, self.PLAN), (stock, self.PLAN)), "SERIES_NOT_ALIGNED"),
                            (((coin, self.PLAN), (real, self.PLAN)), "MIXED_ORIGIN")):
            with self.subTest(code), self.assertRaisesRegex(ValueError, f"^{code}$"):
                backtest.run_portfolio(parts, CASH)

    def test_expectancy_turnover_and_annual_return(self):
        report = self.run_([100, 100, 100, 100, 102, 104, 106, 100, 95, 90, 90])
        bought = (CASH / 2 / 102).quantize(D("0.00000001"), rounding="ROUND_FLOOR")
        traded = (bought * 104).quantize(D("0.01")) + (bought * 95).quantize(D("0.01"))
        self.assertEqual(report.expectancy, report.equity[-1] - CASH)
        twice = self.run_([100, 100, 100, 100, 102, 104, 106, 100, 95, 90, 90, 95, 100, 105, 100, 90, 85, 80])
        self.assertEqual((twice.trades, twice.expectancy), (2, (twice.equity[-1] - CASH) / 2))
        self.assertAlmostEqual(report.turnover, traded / (sum(report.equity) / 12), places=20)
        self.assertIsNone(report.annual_return)
        days = SyntheticSource(2).history(DEMO_STOCK, "1d", 504)
        for bars, years in ((504, 2), (252, 1), (251, None)):
            part = backtest.run(replace(days, bars=days.bars[:bars]), replace(self.PLAN, size=D("0.2")), CASH)
            self.assertNotEqual(part.total_return, 0)
            if years:
                self.assertAlmostEqual((1 + part.annual_return) ** years, 1 + part.total_return, places=20)
            else:
                self.assertIsNone(part.annual_return)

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

    def test_no_trade_gives_no_invented_metrics(self):
        report = self.run_([100] * 10)
        self.assertEqual((report.trades, report.total_return, report.max_drawdown), (0, 0, 0))
        self.assertEqual((report.win_rate, report.profit_factor, report.sharpe, report.sortino, report.expectancy), (None,) * 5)

    def test_ratio_reference(self):
        equity = [D(100), D(110), D(99), D("108.9")]  # steps +10 %, -10 %, +10 %
        sharpe, sortino = backtest._ratios(equity, 1)
        self.assertAlmostEqual(float(sharpe), (0.1 / 3) / (0.04 / 3) ** 0.5, places=12)
        self.assertAlmostEqual(float(sortino), (0.1 / 3) / (0.01 / 3) ** 0.5, places=12)
        self.assertEqual(backtest._drawdown([D(100), D(120), D(90), D(130)]), D("0.25"))

    def test_only_listed_strategies_run(self):
        for change in ({"strategy": "__import__('os')"}, {"strategy": lambda bars: "ENTER"}, {"parameters": (1.5,)},
                       {"parameters": [2, 4]}, {"size": D("1.5")}, {"stop_loss": D(1)}, {"stop_loss": D("-0.1")}):
            with self.subTest(change), self.assertRaises(ValueError):
                replace(self.PLAN, **change)
        for name, parameters in (("sma_cross", (4, 2)), ("sma_cross", (0, 2)), ("rsi_reversion", (5, 80, 20))):
            with self.assertRaises(ValueError):
                self.run_([100] * 10, backtest.Plan(name, parameters))

    def test_walk_forward_chooses_without_seeing_the_test_window(self):
        bars = SyntheticSource(4).history(DEMO_COIN, "1h", 200)
        plans = tuple(backtest.Plan("sma_cross", p) for p in ((2, 6), (3, 12), (5, 20)))
        folds = backtest.walk_forward(bars, plans, CASH, train=80, test=40)
        self.assertEqual([(f.in_sample.bars, f.out_of_sample.bars) for f in folds], [(80, 40)] * 3)
        crash = replace(bars, bars=bars.bars[:80] + tuple(
            replace(b, open=D(50), high=D(50), low=D(50), close=D(50)) for b in bars.bars[80:]))
        self.assertEqual(backtest.walk_forward(crash, plans, CASH, train=80, test=40)[0].chosen, folds[0].chosen)
        for windows in ((1, 40), (80, 1), (180, 40)):
            with self.assertRaises(ValueError):
                backtest.walk_forward(bars, plans, CASH, train=windows[0], test=windows[1])

    def test_bar_limit(self):
        series = SyntheticSource().history(DEMO_COIN, "1h", backtest.MAX_BACKTEST_BARS + 1)
        with self.assertRaisesRegex(ValueError, "TOO_MANY_BARS"):
            backtest.run(series, self.PLAN, CASH)

    def test_halt_ends_new_risk_and_is_reported(self):
        report = self.run_([100, 100, 100, 100, 102, 104, 50, 50, 60, 70, 80, 90],
                           limits=replace(WIDE, max_drawdown=D("0.1")))
        self.assertEqual((report.halted, report.trades), ("DRAWDOWN", 1))


class BoundaryTests(unittest.TestCase):
    ALLOWED = {"dataclasses", "datetime", "decimal", "functools", "threading", "typing",
               "qualification.financial_research_core.core"}

    def test_core_cannot_reach_network_files_processes_or_django(self):
        folder = Path(paper.__file__).parent
        sources = sorted(folder.glob("*.py"))
        self.assertEqual([p.name for p in sources],
                         ["__init__.py", "backtest.py", "indicators.py", "market.py", "paper.py"])
        for path in sources:
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    self.assertLessEqual({a.name for a in node.names}, self.ALLOWED, path.name)
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    self.assertIn(node.module, self.ALLOWED, path.name)
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, {"eval", "exec", "open", "compile", "__import__", "input", "float"})

    def test_not_installed_and_not_routed(self):
        root = Path(paper.__file__).resolve().parents[2]
        for name in ("config/settings.py", "config/urls.py"):
            self.assertNotIn("trading_studio", (root / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
