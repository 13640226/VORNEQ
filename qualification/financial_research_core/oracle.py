"""Independent fixture oracle: rational arithmetic and index-based scheduling.

Valid only for the regenerated continuous H1 generator, with availability at
close. Does not import the strategy, fixture or their arithmetic helpers.
"""
from fractions import Fraction


def expected(config, dataset):
    bars = dataset.bars
    prices = [Fraction(b.close) for b in bars]
    openings = [Fraction(b.open) for b in bars]
    fast, slow = config.strategy.fast, config.strategy.slow
    last = len(bars) - 1

    def compare(i):
        if i + 1 < slow:
            return 0
        a = sum(prices[i-fast+1:i+1]) / fast
        b = sum(prices[i-slow+1:i+1]) / slow
        return (a > b) - (a < b)

    entry_i = next((i for i in range(max(0, last-2)) if compare(i) > 0), None)
    if entry_i is None:
        return ("NO_ENTRY", None, 0)
    j = entry_i + 2
    cost = Fraction(config.total_cost_usd)
    if openings[j] * 100 + cost > Fraction(config.initial_capital):
        return ("INSUFFICIENT_CAPITAL", None, 0)
    exit_i = next((i for i in range(j, last-1) if compare(i) < 0), None)
    k = last if exit_i is None else exit_i + 2
    decision = bars[j].opened_at if exit_i is None else bars[exit_i].closed_at
    cents = round(((openings[k] - openings[j])*100 - cost)*100)
    return ("COMPLETED", (bars[entry_i].closed_at, bars[j].opened_at, decision,
                          bars[k].opened_at, openings[j], openings[k], Fraction(100),
                          cost, "HORIZON" if exit_i is None else "REGIME"), cents)
