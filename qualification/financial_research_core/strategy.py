"""Whitelisted synthetic research rule. Not a trading signal service."""
from decimal import Context, localcontext


def regime(observation, fast, slow):
    """Only supplied completed/available bars are visible to the rule."""
    if len(observation) < slow:
        return 0
    with localcontext(Context(prec=50)):
        left = sum(b.close for b in observation[-fast:]) * slow
        right = sum(b.close for b in observation[-slow:]) * fast
        return (left > right) - (left < right)
