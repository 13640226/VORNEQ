"""WP1, items 3 to 6 and 8: attempts, identity, benchmarks, figures and sample size."""
from dataclasses import fields, replace
from datetime import timedelta
from decimal import ROUND_UP, Decimal as D, localcontext
from fractions import Fraction as F
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

from apps.trading_studio import backtest, paper
from apps.trading_studio.backtest import Plan
from apps.trading_studio.market import DEMO_COIN, DEMO_STOCK, Series, SyntheticSource
from apps.trading_studio.paper import Costs, Limits

from .test_core import CASH, FREE, HOUR, T0, WIDE, bar

ROOT = Path(__file__).resolve().parents[3]
PLAN = Plan("sma_cross", (2, 4), D("0.5"))
WAVE = [100, 100, 100, 100, 102, 104, 106, 100, 95, 90, 90]
SHA = "0123456789abcdef0123456789abcdef01234567"


def coin(prices, symbol="DEMO-COIN", source="synthetic://t", **kw):
    return Series(replace(DEMO_COIN, symbol=symbol), "1h", source, tuple(bar(n, p, **kw) for n, p in enumerate(prices)))


def run(prices=WAVE, plan=PLAN, **kw):
    return backtest.run(coin(prices), plan, CASH, **{"costs": FREE, "limits": WIDE, **kw})


class TrialTests(unittest.TestCase):
    PLANS = (Plan("sma_cross", (2, 6)), Plan("sma_cross", (9, 3)), Plan("sma_cross", (3, 12)), Plan("rsi_reversion", (5, 30, 70)))

    def folds(self, plans=None):
        series = SyntheticSource(4).history(DEMO_COIN, "1h", 200)
        return backtest.walk_forward(series, plans or self.PLANS, CASH, train=80, test=40, code_sha=SHA)

    def test_every_attempt_of_every_fold_is_kept_in_order(self):
        folds = self.folds()
        self.assertEqual(len(folds), 3)
        for number, fold in enumerate(folds):
            self.assertEqual((fold.begin, fold.train, fold.test, fold.planned), (number * 40, 80, 40, 4))
            self.assertEqual([t.order for t in fold.trials], [0, 1, 2, 3])
            self.assertEqual([t.plan for t in fold.trials], list(self.PLANS))
            self.assertEqual([t.status for t in fold.trials].count("SELECTED"), 1)
            chosen, = (t for t in fold.trials if t.status == "SELECTED")
            self.assertEqual((fold.chosen, fold.in_sample), (chosen.plan, chosen.report))
            self.assertEqual(fold.selection, "HIGHEST_TOTAL_RETURN_THEN_FIRST_LISTED")
            usable = [t for t in fold.trials if t.report]
            self.assertEqual(chosen.order, max(usable, key=lambda t: (t.report.total_return, -t.order)).order)

    def test_a_failed_attempt_is_recorded_and_does_not_hide_the_others(self):
        for fold in self.folds():
            failed = fold.trials[1]  # fast 9, slow 3
            self.assertEqual((failed.status, failed.error, failed.report), ("FAILED", "PARAMETERS", None))
            self.assertTrue(all(t.report and not t.error for t in fold.trials if t.order != 1))

    def test_if_all_attempts_fail_nothing_is_chosen(self):
        bad = (Plan("sma_cross", (9, 3)), Plan("rsi_reversion", (5, 80, 20)))
        for fold in self.folds(bad):
            self.assertEqual([t.status for t in fold.trials], ["FAILED", "FAILED"])
            self.assertEqual((fold.chosen, fold.in_sample, fold.out_of_sample), (None, None, None))

    def test_an_incomplete_record_is_detected(self):
        fold = self.folds()[0]
        two = tuple(t for t in fold.trials if t.status != "SELECTED")
        for change in (dict(trials=fold.trials[:-1]), dict(trials=fold.trials[1:]), dict(trials=()), dict(trials=fold.trials[::-1]),
                       dict(trials=two), dict(trials=(*fold.trials[:3], replace(fold.trials[3], order=2))),
                       dict(chosen=self.PLANS[1]), dict(trials=(replace(fold.trials[0], identity="0" * 64), *fold.trials[1:]))):
            with self.subTest(list(change)), self.assertRaisesRegex(ValueError, "^TRIALS_INCOMPLETE$"):
                replace(fold, **change)

    def test_a_record_with_a_changed_plan_count_is_detected_against_the_plans(self):
        folds = self.folds()
        backtest.check_trials(folds, self.PLANS)
        last_unused = folds[0].trials[-1].status != "SELECTED"
        self.assertTrue(last_unused)
        shorter = replace(folds[0], trials=folds[0].trials[:-1], planned=3)
        for bad in ((shorter, *folds[1:]), folds[1:], folds[:-1], folds[::-1], ()):
            with self.assertRaisesRegex(ValueError, "^TRIALS_INCOMPLETE$"):
                backtest.check_trials(bad, self.PLANS)


class IdentityTests(unittest.TestCase):
    def test_same_inputs_give_the_same_identity_and_result(self):
        self.assertEqual(run(code_sha=SHA).identity, run(code_sha=SHA).identity)
        other = run(code_sha=SHA, costs=Costs(D("0.0"), D("0.00"), D("0"), D("1.0")))  # same values, other spelling
        self.assertEqual(other.identity, run(code_sha=SHA).identity)

    def test_every_input_changes_the_identity_of_the_inputs(self):
        base = run(code_sha=SHA).identity
        bars = coin(WAVE).bars
        dearer = replace(coin(WAVE), bars=(*bars[:-1], replace(bars[-1], volume=bars[-1].volume + 1)))
        changed = {
            "data": backtest.run(dearer, PLAN, CASH, costs=FREE, limits=WIDE, code_sha=SHA),
            "configuration": run(code_sha=SHA, costs=replace(FREE, fee_bps=D(1))),
            "limits": run(code_sha=SHA, limits=replace(WIDE, max_open_orders=19)),
            "age": run(code_sha=SHA, limits=replace(WIDE, max_price_age=timedelta(days=5))),
            "total": run(code_sha=SHA, limits=replace(WIDE, max_total_loss=D(1))),
            "start": run(code_sha=SHA, start=1),
            "strategy": run(plan=replace(PLAN, parameters=(2, 5)), code_sha=SHA),
            "stop": run(plan=replace(PLAN, stop_loss=D("0.9")), code_sha=SHA),
            "cash": backtest.run(coin(WAVE), PLAN, CASH + 1, costs=FREE, limits=WIDE, code_sha=SHA),
            "seed": backtest.run(coin(WAVE, source="synthetic://t?seed=1"), PLAN, CASH, costs=FREE, limits=WIDE, code_sha=SHA),
            "code": run(code_sha=SHA[::-1]), "no code": run(),
        }
        seen = {base.inputs}
        for name, report in changed.items():
            with self.subTest(name):
                self.assertNotIn(report.identity.inputs, seen)
                seen.add(report.identity.inputs)
        # Another input need not give another result: the last volume is never used.
        self.assertEqual(changed["data"].identity.result, base.result)
        self.assertEqual(changed["code"].identity.result, base.result)

    def test_parts_of_the_identity(self):
        series = SyntheticSource(7).history(DEMO_COIN, "1h", 60)
        identity = backtest.run(series, PLAN, CASH, code_sha=SHA).identity
        self.assertEqual((identity.starting_cash, identity.seeds), (CASH, ("7",)))
        self.assertEqual(run().identity.seeds, (None,))
        for name in ("data", "configuration", "inputs", "result"):
            self.assertRegex(getattr(identity, name), "^[0-9a-f]{64}$")

    def test_a_stated_code_sha_is_never_called_verified(self):
        stated, missing = run(code_sha=SHA).identity, run().identity
        self.assertEqual((stated.code_sha, stated.code_sha_status), (SHA, "STATED_BY_CALLER"))
        self.assertEqual((missing.code_sha, missing.code_sha_status), (None, "NOT_STATED"))
        for bad in ("main", SHA[:-1], SHA.upper(), SHA + "0", 5, ""):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, "^CODE_SHA$"):
                run(code_sha=bad)

    def test_blocks_are_fixed_and_cover_every_bar(self):
        """Recalculated here without the digest functions of the core."""
        def sha(domain, payload):
            tag = hashlib.sha256(f"vorneq/financial-research/{domain}".encode()).digest()
            raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
            return hashlib.sha256(tag + tag + raw).hexdigest()

        def plain(value):
            text = format(value, "f")
            return (text.rstrip("0").rstrip(".") if "." in text else text) or "0"

        def time(value):
            return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        series = SyntheticSource(3).history(DEMO_COIN, "1h", 2501)
        rows = [[time(b.opened_at), time(b.closed_at), *(plain(getattr(b, k)) for k in ("open", "high", "low", "close", "volume"))]
                for b in series.bars]
        blocks = [sha("dataset/v1", {"schema": "trading-block-1", "kind": "bars", "first": n, "items": rows[n:n + 1000]})
                  for n in (0, 1000, 2000)]
        expected = sha("dataset/v1", {"schema": "trading-data-1", "series": [{
            "symbol": "DEMO-COIN", "asset_class": "CRYPTO", "currency": "USD", "price_scale": 2, "quantity_scale": 8,
            "timeframe": "1h", "source": series.source, "holidays": [], "count": 2501, "bars": blocks}]})
        self.assertEqual(backtest.data_identity((series,)), expected)
        for position in (0, 999, 1000, 2500):
            bars = list(series.bars)
            bars[position] = replace(bars[position], volume=bars[position].volume + 1)
            self.assertNotEqual(backtest.data_identity((replace(series, bars=tuple(bars)),)), expected)

    def test_largest_series_can_be_identified(self):
        series = SyntheticSource(1).history(DEMO_COIN, "1h", 20000)
        self.assertRegex(backtest.data_identity((series,)), "^[0-9a-f]{64}$")

    def test_another_process_and_other_decimal_settings_give_the_same_result(self):
        code = ("from decimal import *;getcontext().prec=9;getcontext().rounding=ROUND_UP;"
                "from apps.trading_studio import backtest as b;from apps.trading_studio.market import *;"
                "r=b.run(SyntheticSource(7).history(DEMO_COIN,'1h',120),b.Plan('sma_cross',(3,9)),Decimal('10000.00'));"
                "print(r.identity.inputs,r.identity.result)")
        output = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=60, check=True).stdout
        here = backtest.run(SyntheticSource(7).history(DEMO_COIN, "1h", 120), Plan("sma_cross", (3, 9)), CASH).identity
        self.assertEqual(output.split(), [here.inputs, here.result])


class BenchmarkTests(unittest.TestCase):
    def named(self, report):
        return {b.name: b for b in report.benchmarks}

    def test_three_benchmarks_with_a_written_rule(self):
        report = run()
        self.assertEqual([b.name for b in report.benchmarks], ["CASH", "BUY_AND_HOLD", "EXPOSURE_MATCHED"])
        self.assertTrue(all(len(b.rule) > 20 and len(b.equity) == len(report.equity) for b in report.benchmarks))

    def test_cash_earns_nothing(self):
        cash = self.named(run())["CASH"]
        self.assertEqual((cash.total_return, set(cash.equity), cash.sharpe), (0, {CASH}, None))

    def test_buy_and_hold_pays_the_fees_of_the_account(self):
        for costs in (Costs(D(10), D("0.00"), D(5), D(1)), Costs(D(0), D("25.00"), D(0), D(1)), Costs(D(10), D("7.00"), D(0), D(1))):
            with self.subTest(costs):
                report = run(costs=costs)
                held = self.named(report)["BUY_AND_HOLD"]
                price = F(costs.slip(D(100), "BUY", 2))
                # Independent: the most that can be spent, a cent less each time until value and fee fit.
                share, least, cash = F(costs.fee_bps) / 10000, F(costs.minimum_fee), F(CASH)
                for missing in range(5):
                    spend = min(cash / (1 + share), cash - least) - F(missing, 100)
                    quantity = F(math.floor(spend / price * 10**8), 10**8)
                    value = F(round(quantity * price * 100), 100)
                    fee = max(F(math.ceil(value * share * 100), 100), least)
                    if value + fee <= cash:
                        break
                self.assertGreater(value + fee, cash - F(3, 100))
                end = cash - value - fee + F(round(quantity * 90 * 100), 100)
                self.assertEqual(F(held.equity[-1]), end)
                self.assertEqual(F(report.benchmark_return), end / cash - 1)

    def test_a_minimum_fee_above_the_money_buys_nothing(self):
        held = self.named(backtest.run(coin(WAVE), PLAN, D("5.00"), costs=Costs(D(0), D("9.00"), D(0), D(1)), limits=WIDE))
        self.assertEqual((held["BUY_AND_HOLD"].total_return, held["EXPOSURE_MATCHED"].total_return), (0, 0))

    def test_stocks_are_bought_in_whole_shares(self):
        series = SyntheticSource(2).history(DEMO_STOCK, "1d", 20)
        report = backtest.run(series, PLAN, CASH, costs=FREE, limits=WIDE)
        first, last = series.bars[0].open, series.bars[-1].close
        shares = int(CASH / first)
        self.assertEqual(self.named(report)["BUY_AND_HOLD"].equity[-1], CASH - shares * first + shares * last)

    def test_matched_benchmark_uses_the_average_share_really_held(self):
        report = run()
        # Held after bars 5, 6 and 7 at 104, 106 and 100; quantity by hand as in test_core.
        quantity = F(int(F(CASH) / 2 / 102 * 10**8), 10**8)
        cash = F(CASH) - F(round(quantity * 104 * 100), 100)
        shares = [F(round(quantity * p * 100), 100) / (cash + F(round(quantity * p * 100), 100)) for p in (104, 106, 100)]
        average = sum(shares) / 11
        self.assertLess(abs(F(report.capital_exposure) - average), F(1, 10**30))
        budget = F(int(F(CASH) * average * 100), 100)
        units = F(int(budget / 100 * 10**8), 10**8)
        end = F(CASH) - F(round(units * 100 * 100), 100) + F(round(units * 90 * 100), 100)
        self.assertEqual(F(self.named(report)["EXPOSURE_MATCHED"].equity[-1]), end)
        self.assertLess(report.capital_exposure, D("0.2"))  # far from the 50 % per entry

    def test_a_total_loss_has_no_ratio_instead_of_an_error(self):
        report = run([100] + ["0.01"] * 40, costs=replace(FREE, minimum_fee=D("9999.90")))
        held = self.named(report)["BUY_AND_HOLD"]
        self.assertEqual((held.equity[-1], held.relative, held.sharpe), (0, None, None))

    def test_differences_keep_their_sign(self):
        for prices in (WAVE, [90, 90, 90, 90, 95, 100, 110, 120, 130, 140, 150]):
            report = run(prices)
            for b in report.benchmarks:
                self.assertEqual(F(b.difference), F(report.total_return) - F(b.total_return))
                self.assertLess(abs(F(b.relative) - F(report.equity[-1]) / F(b.equity[-1])), F(1, 10**30))

    def test_several_instruments_share_the_money_equally(self):
        flat = coin([100] * 11, "DEMO-TWO")
        report = backtest.run_portfolio(((coin(WAVE), PLAN), (flat, PLAN)), D("10000.01"), costs=FREE, limits=WIDE)
        self.assertEqual(self.named(report)["BUY_AND_HOLD"].equity[-1], D("9500.01"))


class FigureTests(unittest.TestCase):
    def test_time_in_market_is_not_invested_capital(self):
        report = run(plan=replace(PLAN, size=D("0.01")))
        self.assertLess(abs(F(report.time_in_market) - F(3, 11)), F(1, 10**30))
        self.assertEqual(report.exposure, report.time_in_market)
        self.assertLess(report.capital_exposure, D("0.003"))

    def test_round_trip_costs_and_end(self):
        report = run(costs=Costs(D(100), D("0.00"), D(100), D(1)))
        quantity = F(int(F(CASH) / 2 / 102 * 10**8), 10**8)
        trip, = report.round_trips
        self.assertEqual((trip.symbol, trip.entries, trip.exits, trip.entry.at, trip.exit.at), ("DEMO-COIN", 1, 1, T0 + 5 * HOUR, T0 + 8 * HOUR))
        self.assertEqual((F(trip.entry.quantity), trip.entry.price, trip.exit.price), (quantity, D("105.04"), D("94.05")))

        def cents(value):
            return F(round(value * 100), 100)
        slipped = cents(quantity * F("105.04")) - cents(quantity * 104) + cents(quantity * 95) - cents(quantity * F("94.05"))
        self.assertEqual(F(report.slippage), slipped)
        self.assertEqual(report.fees, trip.entry.fee + trip.exit.fee)
        self.assertEqual(trip.realized, report.equity[-1] - CASH)
        self.assertEqual((report.partial_exits, report.open_positions), (0, ()))

    def test_open_position_at_the_end_is_shown_and_is_no_round_trip(self):
        report = run([100, 100, 100, 100, 102, 104, 106])
        self.assertEqual((report.round_trips, report.trades), ((), 0))
        position, = report.open_positions
        self.assertEqual(position.symbol, "DEMO-COIN")
        self.assertEqual(position.value, D(round(F(position.quantity) * 106 * 100)) / 100)
        self.assertEqual(position.value - position.cost, report.equity[-1] - CASH)

    def test_an_exit_in_parts_is_one_round_trip(self):
        bars = [bar(n, p) for n, p in enumerate([100, 100, 100, 100, 102])] + [
            bar(5, 104), bar(6, 104), bar(7, 104, volume=200), bar(8, 104, l=80, volume=10**6), bar(9, 80), bar(10, 80)]
        series = Series(DEMO_COIN, "1h", "synthetic://t", tuple(bars))
        report = backtest.run(series, replace(PLAN, stop_loss=D("0.1")), CASH, costs=replace(FREE, max_volume_share=D("0.1")), limits=WIDE)
        trip, = report.round_trips
        self.assertEqual((trip.exits, report.partial_exits), (2, 1))
        self.assertEqual((trip.exit.timing, trip.exit.at), (paper.AT_OPEN, T0 + 9 * HOUR))
        first, = (f for o, f in self.executions(series) if f.timing == paper.INSIDE_BAR)
        self.assertEqual((first.at, first.quantity, first.opened_at, first.closed_at), (None, 20, T0 + 8 * HOUR, T0 + 9 * HOUR))

    def executions(self, series):
        seen = []

        class Watched(paper.PaperAccount):
            def _fill(self, *args, **kw):
                before = len(self.executions)
                result = super()._fill(*args, **kw)
                seen.extend(self.executions[before:])
                return result
        original, backtest.PaperAccount = backtest.PaperAccount, Watched
        try:
            backtest.run(series, replace(PLAN, stop_loss=D("0.1")), CASH, costs=replace(FREE, max_volume_share=D("0.1")), limits=WIDE)
        finally:
            backtest.PaperAccount = original
        return seen


class SampleTests(unittest.TestCase):
    def ratios(self, report):
        return {r.name: r for r in report.ratios}

    def test_ratio_appears_from_thirty_observations(self):
        series = SyntheticSource(8).history(DEMO_COIN, "1h", 60)
        for bars, status in ((29, "TOO_FEW"), (30, "SHOWN"), (31, "SHOWN")):
            with self.subTest(bars=bars):
                report = backtest.run(replace(series, bars=series.bars[:bars]), Plan("sma_cross", (2, 4)), CASH)
                sharpe = self.ratios(report)["SHARPE"]
                self.assertEqual((sharpe.observations, sharpe.status, sharpe.value is None), (bars, status, status != "SHOWN"))
                self.assertEqual(sharpe.value, report.sharpe)
                expected = backtest._ratios(report.equity, 8760)
                if status == "SHOWN":
                    with localcontext() as context:
                        context.prec = 40
                        expected = backtest._ratios(report.equity, 8760)
                    self.assertEqual((report.sharpe, report.sortino), expected)

    def test_undefined_is_not_the_same_as_too_few(self):
        report = run([100] * 40)
        ratios = self.ratios(report)
        self.assertEqual((ratios["SHARPE"].status, ratios["SHARPE"].observations, report.sharpe), ("UNDEFINED", 40, None))
        self.assertEqual((ratios["WIN_RATE"].status, ratios["WIN_RATE"].observations), ("TOO_FEW", 0))

    def test_trade_ratios_state_their_sample_and_are_hidden_for_display(self):
        report = run()
        ratios = self.ratios(report)
        self.assertEqual(list(ratios), ["SHARPE", "SORTINO", "WIN_RATE", "PROFIT_FACTOR"])
        for name in ("WIN_RATE", "PROFIT_FACTOR"):
            self.assertEqual((ratios[name].observations, ratios[name].status, ratios[name].value), (1, "TOO_FEW", None))
        self.assertEqual(report.win_rate, 0)  # the raw figure stays available for checks

    def test_no_interval_is_claimed(self):
        self.assertEqual({r.interval for r in run().ratios}, {"NOT_CALCULATED"})
        names = {f.name for f in fields(backtest.Report)} | {f.name for f in fields(backtest.Ratio)}
        self.assertFalse({n for n in names if "probab" in n or "confidence" in n or n.startswith("p_")})

    def test_benchmarks_follow_the_same_minimum(self):
        few, many = run(), run(WAVE + [90 + n % 3 for n in range(40)])
        held = [next(b for b in r.benchmarks if b.name == "BUY_AND_HOLD") for r in (few, many)]
        self.assertEqual((held[0].sharpe, held[0].observations, held[0].sharpe_difference), (None, 11, None))
        self.assertEqual(held[1].observations, 51)
        self.assertLess(abs(F(held[1].sharpe_difference) - (F(many.sharpe) - F(held[1].sharpe))), F(1, 10**30))
