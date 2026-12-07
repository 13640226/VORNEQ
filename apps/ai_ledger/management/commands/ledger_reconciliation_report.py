"""WP-02 step 1: read-only reconciliation report of the AI ledger.

Prerequisite for moving the ledger into the per-environment application
database (ADR-022). Reads only; on PostgreSQL the transaction is READ ONLY.
Prints no secrets and no prompts: identifiers, counts and micro-USD sums.

Exit code 0 only if
  * every account's stored totals equal the totals recomputed from its rows, and
  * no reservation is still RESERVED or UNCERTAIN (open money must be settled
    or reconciled with the provider before any move).
The ``digest`` is a SHA-256 over all money-bearing rows; it must be identical
before export and after import, or the move is rolled back.
"""
import hashlib
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.db.models import Count, Sum

from apps.ai_ledger.router import LEDGER_ALIAS


def _sum(qs, field):
    return int(qs.aggregate(v=Sum(field))["v"] or 0)


def build_report(alias=LEDGER_ALIAS):
    from apps.ai_ledger.models import (BudgetAccount, BudgetReservation, ExternalUsageRecord,
                                       ProductionImageUsage)
    R = BudgetReservation
    digest = hashlib.sha256()
    accounts = []
    for acc in BudgetAccount.objects.using(alias).order_by("ledger_id"):
        rows = R.objects.using(alias).filter(account=acc)
        expected = {
            "reserved_micro": _sum(rows.filter(status=R.RESERVED), "reserved_micro"),
            "uncertain_micro": _sum(rows.filter(status=R.UNCERTAIN), "reserved_micro"),
            "finalized_micro": _sum(rows.filter(status=R.FINALIZED), "observed_micro"),
        }
        stored = {k: getattr(acc, k) for k in expected}
        by_env = {}
        for item in rows.values("environment", "status").annotate(n=Count("id"), micro=Sum("reserved_micro")):
            by_env.setdefault(item["environment"], {})[item["status"]] = {
                "count": item["n"], "reserved_micro_sum": int(item["micro"] or 0)}
        accounts.append({
            "ledger_id": str(acc.ledger_id),
            "allowed_environments": acc.allowed_environments,
            "model_id": acc.model_id,
            "emergency_stop": acc.emergency_stop,
            "total_allowance_micro": acc.total_allowance_micro,
            "consumed_before_micro": acc.consumed_before_micro,
            "safety_reserve_micro": acc.safety_reserve_micro,
            "remaining_micro": acc.remaining_micro(),
            "stored": stored,
            "recomputed": expected,
            "consistent": stored == expected,
            "reservations": by_env,
            "external_usage_micro": _sum(ExternalUsageRecord.objects.using(alias).filter(account=acc),
                                         "amount_micro"),
        })
        digest.update(json.dumps([str(acc.ledger_id), acc.total_allowance_micro, acc.consumed_before_micro,
                                  stored], sort_keys=True).encode())
    for row in R.objects.using(alias).order_by("id").values_list(
            "id", "account__ledger_id", "environment", "status", "reserved_micro", "observed_micro"):
        digest.update(json.dumps([str(v) if v is not None else None for v in row]).encode())
    image = {s: {"count": ProductionImageUsage.objects.using(alias).filter(status=s).count(),
                 "estimated_micro_sum": _sum(ProductionImageUsage.objects.using(alias).filter(status=s),
                                             "estimated_micro")}
             for s in (ProductionImageUsage.RESERVED, ProductionImageUsage.FINALIZED,
                       ProductionImageUsage.UNCERTAIN)}
    for row in ProductionImageUsage.objects.using(alias).order_by("id").values_list(
            "id", "status", "estimated_micro", "observed_micro"):
        digest.update(json.dumps([str(v) if v is not None else None for v in row]).encode())
    open_rows = (R.objects.using(alias).filter(status__in=[R.RESERVED, R.UNCERTAIN]).count()
                 + image["reserved"]["count"] + image["uncertain"]["count"])
    blockers = []
    if not all(a["consistent"] for a in accounts):
        blockers.append("ACCOUNT_TOTALS_MISMATCH")
    if open_rows:
        blockers.append("OPEN_RESERVED_OR_UNCERTAIN")
    return {
        "alias": alias,
        "accounts": accounts,
        "production_image_usage": image,
        "open_rows": open_rows,
        "digest": digest.hexdigest(),
        "move_ready": not blockers,
        "blockers": blockers,
    }


class Command(BaseCommand):
    help = "Read-only AI ledger reconciliation report (WP-02 prerequisite)."

    def add_arguments(self, parser):
        parser.add_argument("--database", default=LEDGER_ALIAS)

    def handle(self, *args, **options):
        alias = options["database"]
        if alias not in connections.databases:
            raise CommandError("LEDGER_ALIAS_UNKNOWN")
        with transaction.atomic(using=alias):
            if connections[alias].vendor == "postgresql":
                with connections[alias].cursor() as cur:
                    cur.execute("SET TRANSACTION READ ONLY")
            report = build_report(alias)
        self.stdout.write(json.dumps(report, indent=2, sort_keys=True))
        if not report["move_ready"]:
            raise CommandError("LEDGER_NOT_MOVE_READY " + ",".join(report["blockers"]))
