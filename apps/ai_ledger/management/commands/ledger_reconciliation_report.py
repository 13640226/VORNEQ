"""WP-02 step 1: read-only reconciliation report of the shared AI ledger.

Prerequisite for splitting the shared ledger into one ledger per environment
inside each application database (ADR-022).

* One consistent snapshot: on PostgreSQL the whole report runs in a single
  ``REPEATABLE READ, READ ONLY`` transaction (first statement). The applied
  isolation is read back and reported.
* Per-environment digests (staging / production) over every money-bearing row
  including identity fields, so each destination can be verified separately.
* Conservation: the per-environment split must add up to the shared account
  totals; the shared allowance is reported once and is NEVER copied to either
  destination (destination allowances are set by the owner).
* Exit 0 only when move-ready: totals consistent, split conserved, no open
  (reserved / dispatched / uncertain) rows, all ledger tables present.

Prints identifiers, counts and micro-USD sums only; no prompts, no secrets.
"""
import hashlib
import json
from time import monotonic
import uuid

from django.apps import apps
from django.conf import settings

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.db.models import Sum

from apps.ai_ledger.router import LEDGER_ALIAS

ENVIRONMENTS = ("staging", "production")
ISOLATION_SQL = "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"


def _sum(qs, field):
    return int(qs.aggregate(v=Sum(field))["v"] or 0)


def _canon(values):
    return json.dumps([None if v is None else str(v) for v in values], separators=(",", ":")).encode()


RES_FIELDS = ("id", "environment", "service_id", "git_sha", "actor_id",
              "status", "reserved_micro", "observed_micro", "input_tokens", "output_tokens",
              "outcome", "created_at", "settled_at")
IMG_FIELDS = ("id", "service_id", "git_sha", "actor_id", "model_id", "status",
              "estimated_micro", "observed_micro", "outcome", "created_at", "settled_at")
EXT_FIELDS = ("id", "account__ledger_id", "amount_micro", "note", "recorded_at")
BOUND_FIELDS = ("id", "environment", "actor_id", "provider_id", "model_id", "tariff_version", "purpose",
                "body_sha256", "binding_sha256", "state", "reserved_micro", "observed_micro",
                "input_tokens", "output_tokens", "created_at", "dispatched_at", "settled_at")


REQUIRED_TABLES = (
    "ai_ledger_budgetaccount", "ai_ledger_budgetreservation",
    "ai_ledger_externalusagerecord", "ai_ledger_productionimageusage",
    "ai_ledger_providertariff", "ai_ledger_providerbudgetaccount",
    "ai_ledger_providerboundreservation",
)
# A future model must not silently disappear from the inventory.
SNAPSHOT_TIMEOUT_MS = 30000
STATEMENT_TIMEOUT_MS = 15000


def expected_account_ids():
    try:
        return {str(uuid.UUID(str(settings.VORNEQ_AI_LEDGER_ID)))}
    except (AttributeError, TypeError, ValueError):
        return set()



def env_digest(alias, env, account_pks=None, include_image=True):
    """Digest of one environment's money-bearing rows (optionally limited to accounts).

    Account identity is excluded from row data so that a copy into a new
    account (new ledger_id) produces the same digest; the account itself is
    covered by the global digest.
    """
    from apps.ai_ledger.models import BudgetReservation as R, ProductionImageUsage as I
    d = hashlib.sha256(b"vorneq-ledger-env-v2:" + env.encode())
    rows = R.objects.using(alias).filter(environment=env)
    if account_pks is not None:
        rows = rows.filter(account_id__in=account_pks)
    for row in rows.order_by("id").values_list(*RES_FIELDS):
        d.update(b"R" + _canon(row))
    if env == "production" and include_image and I._meta.db_table in connections[alias].introspection.table_names():
        img = I.objects.using(alias)
        if account_pks is not None:
            img = img.filter(account_id__in=account_pks)
        for row in img.order_by("id").values_list(*IMG_FIELDS):
            d.update(b"I" + _canon(row))
    return d.hexdigest()


def build_report(alias=LEDGER_ALIAS):
    from apps.ai_ledger.models import (BudgetAccount, BudgetReservation as R, ExternalUsageRecord,
                                       ProductionImageUsage as I, ProviderBoundReservation as B)
    tables = set(connections[alias].introspection.table_names())
    inventory = {m._meta.db_table for m in apps.get_app_config("ai_ledger").get_models()}
    required = set(REQUIRED_TABLES)
    missing = sorted((inventory | required) - tables)
    optional_missing = []  # compatibility field: no financial table is optional
    unexpected = sorted(t for t in tables if t.startswith("ai_ledger_") and t not in required)
    if inventory != required:
        return {"alias": alias, "tables_missing": missing, "optional_tables_missing": [],
                "accounts": [], "environments": {}, "move_ready": False,
                "blockers": ["LEDGER_MODEL_INVENTORY_CHANGED"]}

    if unexpected:
        return {"alias": alias, "tables_missing": missing, "unexpected_tables": unexpected,
                "optional_tables_missing": [], "accounts": [], "environments": {},
                "move_ready": False, "blockers": ["LEDGER_UNEXPECTED_TABLES"]}
    if missing:
        # Do not query absent tables: a precise not-ready report instead of a crash.
        return {"alias": alias, "tables_missing": missing, "optional_tables_missing": optional_missing,
                "accounts": [], "environments": {}, "move_ready": False,
                "blockers": ["LEDGER_TABLES_MISSING"]}
    has_img, has_bound = True, True
    from apps.ai_ledger.models import ProviderBudgetAccount, ProviderTariff
    provider_inventory = {
        "accounts": ProviderBudgetAccount.objects.using(alias).count(),
        "tariffs": ProviderTariff.objects.using(alias).count(),
        "reservations": B.objects.using(alias).count(),
    }

    envs = {}
    for env in ENVIRONMENTS:
        rows = R.objects.using(alias).filter(environment=env)
        section = {
            "reservations": {s: {"count": rows.filter(status=s).count(),
                                 "reserved_micro": _sum(rows.filter(status=s), "reserved_micro"),
                                 "observed_micro": _sum(rows.filter(status=s), "observed_micro")}
                             for s in (R.RESERVED, R.FINALIZED, R.UNCERTAIN)},
            "open_rows": rows.filter(status__in=[R.RESERVED, R.UNCERTAIN]).count(),
        }
        if env == "production" and has_img:
            img = I.objects.using(alias)
            section["production_image_usage"] = {
                s: {"count": img.filter(status=s).count(),
                    "estimated_micro": _sum(img.filter(status=s), "estimated_micro"),
                    "observed_micro": _sum(img.filter(status=s), "observed_micro")}
                for s in (I.RESERVED, I.FINALIZED, I.UNCERTAIN)}
            section["open_rows"] += img.filter(status__in=[I.RESERVED, I.UNCERTAIN]).count()
        if has_bound:
            bound = B.objects.using(alias).filter(environment=env)
            bd = hashlib.sha256(b"vorneq-ledger-bound-v1:" + env.encode())
            for row in bound.order_by("id").values_list(*BOUND_FIELDS):
                bd.update(b"B" + _canon(row))
            section["provider_bound_digest"] = bd.hexdigest()
            section["provider_bound_open"] = bound.filter(
                state__in=[B.RESERVED, B.DISPATCHED, B.UNCERTAIN]).count()
            section["open_rows"] += section["provider_bound_open"]
        section["digest"] = env_digest(alias, env)
        envs[env] = section

    others = R.objects.using(alias).exclude(environment__in=ENVIRONMENTS).count()
    if has_bound:
        others += B.objects.using(alias).exclude(environment__in=ENVIRONMENTS).count()
    accounts = []
    invalid_allocations = False
    external_mismatch = False
    for acc in BudgetAccount.objects.using(alias).order_by("ledger_id"):
        rows = R.objects.using(alias).filter(account=acc)
        recomputed = {
            "reserved_micro": _sum(rows.filter(status=R.RESERVED), "reserved_micro"),
            "uncertain_micro": _sum(rows.filter(status=R.UNCERTAIN), "reserved_micro"),
            "finalized_micro": _sum(rows.filter(status=R.FINALIZED), "observed_micro"),
        }
        stored = {k: getattr(acc, k) for k in recomputed}
        split = {env: {
            "reserved_micro": _sum(rows.filter(environment=env, status=R.RESERVED), "reserved_micro"),
            "uncertain_micro": _sum(rows.filter(environment=env, status=R.UNCERTAIN), "reserved_micro"),
            "finalized_micro": _sum(rows.filter(environment=env, status=R.FINALIZED), "observed_micro"),
        } for env in ENVIRONMENTS}
        conserved = all(sum(split[e][k] for e in ENVIRONMENTS) == stored[k] for k in stored)
        account_env_digests = {e: env_digest(alias, e, [acc.pk]) for e in ENVIRONMENTS}
        markers = list(ExternalUsageRecord.objects.using(alias).filter(
            account=acc, note__startswith="allocation:").values_list("note", "amount_micro"))
        allocated_envs = set()
        for note, amount in markers:
            parts = note.split(":")
            try:
                valid = (len(parts) == 3 and parts[1] in ENVIRONMENTS
                         and str(uuid.UUID(parts[2])) == parts[2] and amount > 0
                         and parts[1] not in allocated_envs
                         and parts[1] not in acc.allowed_environments.split(","))
            except (ValueError, IndexError):
                valid = False
            if not valid:
                invalid_allocations = True
            elif parts[1] in ENVIRONMENTS:
                allocated_envs.add(parts[1])
        unmoved = _sum(rows.filter(status=R.FINALIZED).exclude(
            environment__in=allocated_envs), "observed_micro")
        if markers and (sum(amount for _, amount in markers) + unmoved >
                        acc.total_allowance_micro - acc.safety_reserve_micro - acc.consumed_before_micro):
            invalid_allocations = True
        external = _sum(ExternalUsageRecord.objects.using(alias).filter(account=acc)
                        .exclude(note__startswith="allocation:"), "amount_micro")
        # A starting consumed-before balance may legitimately exceed recorded usage.
        if external > acc.consumed_before_micro:
            external_mismatch = True
        accounts.append({
            "ledger_id": str(acc.ledger_id),
            "allowed_environments": acc.allowed_environments,
            "model_id": acc.model_id,
            "currency": acc.currency,
            "input_price_micro_per_mtok": acc.input_price_micro_per_mtok,
            "output_price_micro_per_mtok": acc.output_price_micro_per_mtok,
            "emergency_stop": acc.emergency_stop,
            # Reported once. Not split, not copied: each destination gets an owner-set allowance.
            "shared_allowance_micro": acc.total_allowance_micro,
            "consumed_before_micro": acc.consumed_before_micro,
            "safety_reserve_micro": acc.safety_reserve_micro,
            "remaining_micro": acc.remaining_micro(),
            "stored": stored,
            "recomputed": recomputed,
            "consistent": stored == recomputed,
            "split_by_environment": split,
            "split_conserved": conserved,
            "environment_digests": account_env_digests,
            # allocation:* markers (ADR-022 staged transfer) are not usage.
            "external_usage_micro": external,
            "allocations": dict(ExternalUsageRecord.objects.using(alias).filter(
                account=acc, note__startswith="allocation:").values_list("note", "amount_micro")),
        })

    g = hashlib.sha256(b"vorneq-ledger-global-v2")
    for a in accounts:
        g.update(b"A" + _canon([a["ledger_id"], a["shared_allowance_micro"], a["consumed_before_micro"],
                                a["safety_reserve_micro"], json.dumps(a["stored"], sort_keys=True),
                                a["currency"], a["model_id"], a["input_price_micro_per_mtok"],
                                a["output_price_micro_per_mtok"], a["allowed_environments"],
                                a["emergency_stop"], json.dumps(a["environment_digests"], sort_keys=True)]))
    for row in ExternalUsageRecord.objects.using(alias).order_by("id").values_list(*EXT_FIELDS):
        g.update(b"X" + _canon(row))
    # These namespaces are not eligible for transfer, but their presence and
    # contents remain part of the read-only evidence digest.
    for prefix, model in ((b"T", ProviderTariff), (b"Q", ProviderBudgetAccount),
                          (b"B", B)):
        fields = tuple(field.attname for field in model._meta.concrete_fields)
        for row in model.objects.using(alias).order_by("pk").values_list(*fields):
            g.update(prefix + _canon(row))
    for env in ENVIRONMENTS:
        g.update(b"E" + env.encode() + envs[env]["digest"].encode())
        g.update(b"P" + env.encode() + envs[env].get("provider_bound_digest", "").encode())

    blockers = []
    actual_ids = {a["ledger_id"] for a in accounts}
    expected_ids = expected_account_ids()
    if not actual_ids:
        blockers.append("LEDGER_ACCOUNTS_EMPTY")
    if not expected_ids or actual_ids != expected_ids:
        blockers.append("LEDGER_ACCOUNT_IDENTITY_MISMATCH")
    if any(provider_inventory.values()):
        blockers.append("PROVIDER_BOUND_INVENTORY_NOT_EMPTY")
    if any(a["remaining_micro"] < 0 for a in accounts):
        blockers.append("LEDGER_CAP_EXCEEDED")
    if external_mismatch:
        blockers.append("EXTERNAL_USAGE_NOT_COVERED")
    if invalid_allocations:
        blockers.append("ALLOCATION_INTEGRITY_MISMATCH")
    if (R.objects.using(alias).filter(status=R.FINALIZED, observed_micro__isnull=True).exists()
            or R.objects.using(alias).filter(observed_micro__lt=0).exists()
            or I.objects.using(alias).filter(status=I.FINALIZED, observed_micro__isnull=True).exists()):
        blockers.append("INVALID_FINALIZED_OBSERVATION")
    if not all(a["consistent"] for a in accounts):
        blockers.append("ACCOUNT_TOTALS_MISMATCH")
    if not all(a["split_conserved"] for a in accounts) or others:
        blockers.append("ENVIRONMENT_SPLIT_NOT_CONSERVED")
    if any(envs[e]["open_rows"] for e in ENVIRONMENTS):
        blockers.append("OPEN_RESERVED_DISPATCHED_OR_UNCERTAIN")
    return {
        "alias": alias,
        "tables_missing": [],
        "optional_tables_missing": optional_missing,
        "accounts": accounts,
        "provider_bound_inventory": provider_inventory,
        "expected_account_ids": sorted(expected_ids),
        "environments": envs,
        "rows_with_unknown_environment": others,
        "global_digest": g.hexdigest(),
        "move_ready": not blockers,
        "blockers": blockers,
    }


def snapshot_report(alias=LEDGER_ALIAS):
    """Run build_report inside one REPEATABLE READ, READ ONLY transaction."""
    conn = connections[alias]
    if conn.vendor != "postgresql":
        raise CommandError("LEDGER_POSTGRESQL_REQUIRED")
    if conn.in_atomic_block or not conn.get_autocommit():
        raise CommandError("LEDGER_TOP_LEVEL_SNAPSHOT_REQUIRED")
    expected_db = getattr(settings, "VORNEQ_AI_LEDGER_DB_NAME", "")
    if not expected_db or alias != LEDGER_ALIAS:
        raise CommandError("LEDGER_TARGET_NOT_CONFIGURED")
    with transaction.atomic(using=alias):
        with conn.cursor() as cur:
            cur.execute(ISOLATION_SQL)
            cur.execute("SET LOCAL statement_timeout = '15000ms'")
            cur.execute("SET LOCAL lock_timeout = '1000ms'")
            if conn.pg_version >= 170000:
                cur.execute("SET LOCAL transaction_timeout = '30000ms'")
            cur.execute("SELECT current_setting('transaction_isolation'), "
                        "current_setting('transaction_read_only'), current_database()")
            iso, ro, actual_db = cur.fetchone()
        if iso != "repeatable read" or ro != "on":
            raise CommandError("LEDGER_SNAPSHOT_NOT_ENFORCED")
        if actual_db != expected_db:
            raise CommandError("LEDGER_DATABASE_IDENTITY_MISMATCH")
        snapshot = {"isolation": iso, "read_only": True}
        deadline = monotonic() + SNAPSHOT_TIMEOUT_MS / 1000

        def bounded_execute(execute, sql, params, many, context):
            remaining = int((deadline - monotonic()) * 1000)
            if remaining <= 0:
                raise CommandError("LEDGER_SNAPSHOT_DEADLINE_EXCEEDED")
            # PG16 lacks transaction_timeout. Bound each successive statement
            # by the remaining whole-report budget as well as the per-query cap.
            execute("SELECT set_config('statement_timeout', %s, true)",
                    [str(min(remaining, STATEMENT_TIMEOUT_MS)) + "ms"], False, context)
            return execute(sql, params, many, context)

        with conn.execute_wrapper(bounded_execute):
            report = build_report(alias)
        if monotonic() >= deadline:
            raise CommandError("LEDGER_SNAPSHOT_DEADLINE_EXCEEDED")
    report["snapshot"] = snapshot
    report["database_identity"] = actual_db
    return report


class Command(BaseCommand):
    help = "Read-only AI ledger reconciliation report (WP-02 prerequisite)."

    def add_arguments(self, parser):
        parser.add_argument("--database", default=LEDGER_ALIAS)

    def handle(self, *args, **options):
        alias = options["database"]
        if alias not in connections.databases:
            raise CommandError("LEDGER_ALIAS_UNKNOWN")
        report = snapshot_report(alias)
        self.stdout.write(json.dumps(report, indent=2, sort_keys=True))
        if not report["move_ready"]:
            raise CommandError("LEDGER_NOT_MOVE_READY " + ",".join(report["blockers"]))
