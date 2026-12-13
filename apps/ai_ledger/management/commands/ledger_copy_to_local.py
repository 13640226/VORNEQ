"""ADR-022: read-only transfer planning and gated durable transfer entrypoint.

Confirmed transfer never uses the historical copy implementation. No production
financial authority is qualified here; the default authority provider denies.
The historical algorithm survives exclusively as a regression fixture.
"""
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.db.models import Sum

from apps.ai_ledger import router
from apps.ai_ledger.durable_transfer import TransferHold, run_transfer, validate_request
from apps.ai_ledger.management.commands.ledger_reconciliation_report import (
    ENVIRONMENTS, ISOLATION_SQL, build_report, env_digest)

SOURCE, DEST = router.SHARED_ALIAS, "default"
RES_COLUMNS = ("id", "environment", "service_id", "git_sha", "actor_id", "reserved_micro", "observed_micro",
               "input_tokens", "output_tokens", "status", "outcome", "created_at", "settled_at")
IMG_COLUMNS = ("id", "actor_id", "service_id", "git_sha", "model_id", "estimated_micro", "observed_micro",
               "status", "outcome", "created_at", "settled_at")


ALLOCATION = "allocation:"


def _has_rows(alias, model):
    return (model._meta.db_table in connections[alias].introspection.table_names()
            and model.objects.using(alias).exists())


def _snapshot(alias):
    conn = connections[alias]
    if conn.vendor == "postgresql":
        with conn.cursor() as cur:
            cur.execute(ISOLATION_SQL)


def _check_allocation(account, env, note, allowance, current):
    """Count unmoved history in addition to committed destination allowances."""
    from apps.ai_ledger.models import BudgetReservation as R
    if type(allowance) is not int or allowance <= 0:
        raise CommandError("HOLD_INVALID_ALLOWANCE")
    if len({n for n, _ in current}) != len(current):
        raise CommandError("HOLD_DUPLICATE_ALLOCATION_MARKERS")
    environments = set()
    for marker, amount in current:
        parts = marker.split(":")
        if len(parts) != 3 or parts[0] != "allocation" or parts[1] not in ENVIRONMENTS or amount <= 0:
            raise CommandError("HOLD_INVALID_ALLOCATION_MARKER")
        try:
            if str(uuid.UUID(parts[2])) != parts[2]:
                raise ValueError
        except ValueError:
            raise CommandError("HOLD_INVALID_ALLOCATION_MARKER") from None
        if parts[1] in environments:
            raise CommandError("HOLD_DUPLICATE_ENVIRONMENT_ALLOCATIONS")
        environments.add(parts[1])
    same_env = [(n, a) for n, a in current if n.startswith(f"{ALLOCATION}{env}:")]
    if same_env and same_env != [(note, allowance)]:
        raise CommandError("HOLD_ENVIRONMENT_ALREADY_ALLOCATED_DIFFERENTLY")
    rows = R.objects.using(SOURCE).filter(account=account, status=R.FINALIZED)
    history = int(rows.filter(environment=env).aggregate(v=Sum("observed_micro"))["v"] or 0)
    if allowance < history:
        raise CommandError("HOLD_ALLOWANCE_BELOW_HISTORY")
    unmoved = int(rows.exclude(environment__in=environments | {env}).aggregate(
        v=Sum("observed_micro"))["v"] or 0)
    cap = account.total_allowance_micro - account.safety_reserve_micro - account.consumed_before_micro
    if sum(a for n, a in current if n != note) + allowance + unmoved > cap:
        raise CommandError("HOLD_ALLOWANCE_TOTAL_EXCEEDS_SOURCE")
    return bool(same_env)


class Command(BaseCommand):
    help = "Copy one environment's history from the shared ledger to the local ledger (owner, ADR-022)."

    def add_arguments(self, parser):
        parser.add_argument("--environment", required=True, choices=ENVIRONMENTS)
        parser.add_argument("--source-ledger-id", required=True)
        parser.add_argument("--ledger-id", required=True, help="new destination ledger UUID")
        parser.add_argument("--allowance-micro", required=True, type=int)
        parser.add_argument("--confirm", action="store_true")
        parser.add_argument("--transfer-id", help="stable UUID for durable transfer and recovery")

    def durable_authority(self, request):
        # No environment flag or fallback can grant financial write authority.
        raise CommandError("HOLD_DURABLE_TRANSFER_AUTHORITY_NOT_QUALIFIED")

    def handle(self, *args, **o):
        if o["confirm"]:
            if router.LEDGER_ALIAS != DEST:
                raise CommandError("HOLD_NOT_LOCAL_MODE")
            if SOURCE not in connections.databases:
                raise CommandError("HOLD_SOURCE_LEDGER_NOT_CONFIGURED")
            if not o.get("transfer_id"):
                raise CommandError("HOLD_DURABLE_TRANSFER_ID_REQUIRED")
            request = dict(transfer=o["transfer_id"], source=o["source_ledger_id"],
                           destination=o["ledger_id"], environment=o["environment"],
                           allowance=o["allowance_micro"])
            try:
                validate_request(request)
                with self.durable_authority(request) as (src, dst, backend):
                    seal = run_transfer(src, dst, request, backend)
            except TransferHold as exc:
                raise CommandError("HOLD " + str(exc)) from None
            except CommandError:
                raise
            except Exception:
                raise CommandError("HOLD_DURABLE_TRANSFER_INDETERMINATE") from None
            self.stdout.write("LEDGER_TRANSFER_COMPLETED_FROZEN " + seal)
            return
        self._plan(*args, **o)

    def _plan(self, *args, **o):
        from apps.ai_ledger.models import (BudgetAccount, BudgetReservation as R, ExternalUsageRecord as X,
                                           ProductionImageUsage as I, ProviderBoundReservation,
                                           ProviderBudgetAccount)
        env = o["environment"]
        if router.LEDGER_ALIAS != DEST:
            raise CommandError("HOLD_NOT_LOCAL_MODE")
        if SOURCE not in connections.databases:
            raise CommandError("HOLD_SOURCE_LEDGER_NOT_CONFIGURED")
        try:
            src_id, dst_id = uuid.UUID(o["source_ledger_id"]), uuid.UUID(o["ledger_id"])
        except ValueError:
            raise CommandError("HOLD_INVALID_LEDGER_ID") from None
        if src_id == dst_id:
            raise CommandError("HOLD_DESTINATION_ID_MUST_BE_NEW")

        with transaction.atomic(using=SOURCE):
            _snapshot(SOURCE)
            report = build_report(SOURCE)
            if not report["move_ready"]:
                raise CommandError("HOLD_SOURCE_NOT_MOVE_READY " + ",".join(report["blockers"]))
            src = BudgetAccount.objects.using(SOURCE).filter(ledger_id=src_id).first()
            if src is None:
                raise CommandError("HOLD_SOURCE_ACCOUNT_UNKNOWN")
            if env in src.allowed_environments.split(","):
                raise CommandError("HOLD_SOURCE_WRITES_NOT_FROZEN")
            if _has_rows(SOURCE, ProviderBoundReservation) or _has_rows(SOURCE, ProviderBudgetAccount):
                raise CommandError("HOLD_PROVIDER_BOUND_LEDGER_NOT_EMPTY")
            allocations = list(X.objects.using(SOURCE).filter(
                account=src, note__startswith=ALLOCATION).values_list("note", "amount_micro"))
            allowance = o["allowance_micro"]
            note = f"{ALLOCATION}{env}:{dst_id}"
            _check_allocation(src, env, note, allowance, allocations)
            cap = src.total_allowance_micro - src.safety_reserve_micro - src.consumed_before_micro
            rows = list(R.objects.using(SOURCE).filter(account=src, environment=env)
                        .order_by("id").values_list(*RES_COLUMNS))
            images = (list(I.objects.using(SOURCE).filter(account=src).order_by("id").values_list(*IMG_COLUMNS))
                      if env == "production" and I._meta.db_table in connections[SOURCE].introspection.table_names()
                      else [])
            finalized = int(R.objects.using(SOURCE).filter(account=src, environment=env, status=R.FINALIZED)
                            .aggregate(v=Sum("observed_micro"))["v"] or 0)
            source_digest = env_digest(SOURCE, env, [src.pk])
            template = {f: getattr(src, f) for f in ("currency", "model_id", "input_price_micro_per_mtok",
                                                     "output_price_micro_per_mtok")}

        others = sum(a for n, a in allocations if n != note)
        plan = {"environment": env, "rows": len(rows), "image_rows": len(images),
                "history_finalized_micro": finalized, "allowance_micro": allowance,
                "other_allocations_micro": others, "source_cap_micro": cap,
                "source_digest": source_digest}
        self.stdout.write(f"DRY_RUN {plan}")
