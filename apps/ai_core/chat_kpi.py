"""CHAT-KPI-01: three numbers about chat quality, read from data that is stored anyway.

* success rate  - completed answers / questions the assistant actually tried to answer
* P95 wait      - from the stored question to the stored answer, completed answers only
* cost          - settled ledger cost of those requests per completed answer

Read-only. Returns counts, times and costs; never text, titles, user or message IDs.
"""
from __future__ import annotations

import math
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError
from django.utils import timezone

from apps.ai_core.models import AIMessage, AIMessageFeedback

MIN_SAMPLE = 50                 # below this, one answer moves the numbers by more than 2 %
# Refused before any model work, or stopped by the user: neither a success nor a failure.
NOT_ATTEMPTED = ("rate_limited", "UNSUPPORTED_QUESTION", "context_limit_reached", "cancelled")


def percentile(values, share):
    """Nearest-rank percentile, or None without data."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)] if ordered else None


def _ledger_costs(ids):
    """``(settled_micro, settled_count, uncertain_micro)`` or None without a reachable ledger."""
    from apps.ai_ledger.models import BudgetReservation
    from apps.ai_ledger.service import LEDGER_ALIAS
    if LEDGER_ALIAS not in settings.DATABASES:
        return None
    settled = count = uncertain = 0
    try:
        for start in range(0, len(ids), 500):
            rows = (BudgetReservation.objects.using(LEDGER_ALIAS).filter(pk__in=ids[start:start + 500])
                    .values_list("status", "observed_micro", "reserved_micro"))
            for status, observed, reserved in rows:
                if status == BudgetReservation.FINALIZED:
                    settled, count = settled + (observed or 0), count + 1
                else:
                    uncertain += reserved
    except DatabaseError:
        return None
    return settled, count, uncertain


def build(days=30, *, now=None):
    now = now or timezone.now()
    turns = AIMessage.objects.filter(role=AIMessage.ROLE_ASSISTANT, created_at__gte=now - timedelta(days=days),
                                     status__in=AIMessage.FINAL_STATUSES)
    rows = list(turns.values_list("status", "error_code", "citations", "created_at", "finalized_at",
                                  "ledger_reservation_id"))
    attempted = [row for row in rows if row[1] not in NOT_ATTEMPTED]
    completed = [row for row in attempted if row[0] == AIMessage.STATUS_COMPLETED]
    waits = [(row[4] - row[3]).total_seconds() for row in completed if row[4] and row[4] >= row[3]]
    errors = {}
    for row in attempted:
        if row[0] != AIMessage.STATUS_COMPLETED:
            errors[row[1] or row[0]] = errors.get(row[1] or row[0], 0) + 1
    costs = _ledger_costs([row[5] for row in attempted if row[5]])
    ratings = AIMessageFeedback.objects.filter(message__in=turns)
    return {
        "days": days, "attempted": len(attempted), "completed": len(completed),
        "refused_or_stopped": len(rows) - len(attempted),
        "success_rate": len(completed) / len(attempted) if attempted else None,
        "wait_median_s": percentile(waits, 0.5), "wait_p95_s": percentile(waits, 0.95),
        "cost_per_answer_usd": (costs[0] / len(completed) / 1e6 if costs and costs[1] and completed else None),
        "cost_uncertain_usd": costs[2] / 1e6 if costs else None,
        "with_sources": sum(bool(row[2]) for row in completed),
        "likes": ratings.filter(rating="like").count(), "dislikes": ratings.filter(rating="dislike").count(),
        "errors": dict(sorted(errors.items(), key=lambda item: (-item[1], item[0]))),
        "enough_data": len(attempted) >= MIN_SAMPLE,
    }
