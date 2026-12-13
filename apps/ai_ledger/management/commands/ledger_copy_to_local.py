"""ADR-022 step 3: copy ONE environment's ledger history into the local ledger.

Source: the shared ledger (alias ``ai_ledger``), read in one REPEATABLE READ,
READ ONLY snapshot. Destination: this environment's application DB
(``default``), written in ONE transaction that is rolled back on any mismatch.

Preconditions (all checked, otherwise HOLD):
* this process runs in ``VORNEQ_AI_LEDGER_MODE=local``;
* the source report is move-ready (no open reserved/dispatched/uncertain rows,
  totals consistent, split conserved);
* writes for this environment are frozen at the source: the environment is no
  longer in the source account's ``allowed_environments`` (so ``reserve`` for it
  is refused there);
* the destination ledger id does not exist yet.

Accounting (no double counting): the copied FINALIZED rows are the history and
are counted once, in ``finalized_micro``; ``consumed_before_micro`` of the new
account is 0. The shared allowance is NOT copied: ``--allowance-micro`` is set
by the owner. The new account starts with ``emergency_stop=True``.

Staged transfer, total cap: each copy records its allowance in the SOURCE as an
``ExternalUsageRecord`` with note ``allocation:<env>:<destination-id>`` (it does
NOT change ``consumed_before_micro``; it is an allocation, not usage). A copy is
refused if the sum of all allocations would exceed
``total_allowance - safety_reserve - consumed_before`` of the source account, so
staging + production can never spend more than the shared ledger allowed.
Re-running with the same destination reuses the allocation (idempotent).

Not copied, by design: source ``ExternalUsageRecord`` usage (already contained
in the source ``consumed_before_micro``, hence in the cap above).
Provider-bound accounts/reservations: if ANY exist, the copy is a HOLD (they are
a separate, test-only ledger and have no migration path yet).

Verification before commit: digest(source, env, account) == digest(destination,
env, new account), and the source digest re-read after the copy is unchanged.
"""
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.db.models import Sum

from apps.ai_ledger import router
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


def _insert(alias, table, columns, rows, account_pk):
    cols = list(columns) + ["account_id"]
    sql = "INSERT INTO {} ({}) VALUES ({})".format(table, ", ".join(cols), ", ".join(["%s"] * len(cols)))
    with connections[alias].cursor() as cur:
        for row in rows:
            cur.execute(sql, list(row) + [account_pk])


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


def _record_allocation(source_pk, env, note, allowance):
    """Serialize allocation admission on the source account; never trust a prior snapshot."""
    from apps.ai_ledger.models import BudgetAccount, ExternalUsageRecord as X
    with transaction.atomic(using=SOURCE):
        locked = BudgetAccount.objects.using(SOURCE).select_for_update().get(pk=source_pk)
        if env in locked.allowed_environments.split(","):
            raise CommandError("HOLD_SOURCE_WRITES_NOT_FROZEN")
        current = list(X.objects.using(SOURCE).filter(
            account=locked, note__startswith=ALLOCATION).values_list("note", "amount_micro"))
        if locked.reserved_micro or locked.uncertain_micro:
            raise CommandError("HOLD_SOURCE_NOT_MOVE_READY")
        exists = _check_allocation(locked, env, note, allowance, current)
        if not exists:
            X.objects.using(SOURCE).create(account=locked, amount_micro=allowance, note=note)


class Command(BaseCommand):
    help = "Copy one environment's history from the shared ledger to the local ledger (owner, ADR-022)."

    def add_arguments(self, parser):
        parser.add_argument("--environment", required=True, choices=ENVIRONMENTS)
        parser.add_argument("--source-ledger-id", required=True)
        parser.add_argument("--ledger-id", required=True, help="new destination ledger UUID")
        parser.add_argument("--allowance-micro", required=True, type=int)
        parser.add_argument("--confirm", action="store_true")

    def handle(self, *args, **o):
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
        if not o["confirm"]:
            self.stdout.write(f"DRY_RUN {plan}")
            return

        if BudgetAccount.objects.using(DEST).filter(ledger_id=dst_id).exists():
            raise CommandError("HOLD_DESTINATION_EXISTS")
        _record_allocation(src.pk, env, note, allowance)
        with transaction.atomic(using=DEST):
            dst = BudgetAccount.objects.using(DEST).create(
                ledger_id=dst_id, total_allowance_micro=allowance, safety_reserve_micro=0,
                consumed_before_micro=0,           # history is counted once: in finalized_micro
                reserved_micro=0, finalized_micro=finalized, uncertain_micro=0,
                emergency_stop=True, allowed_environments=env, **template)
            _insert(DEST, R._meta.db_table, RES_COLUMNS, rows, dst.pk)
            _insert(DEST, I._meta.db_table, IMG_COLUMNS, images, dst.pk)
            dest_digest = env_digest(DEST, env, [dst.pk])
            if dest_digest != source_digest:
                raise CommandError("HOLD_DIGEST_MISMATCH_ROLLED_BACK")
            with transaction.atomic(using=SOURCE):
                _snapshot(SOURCE)
                if env_digest(SOURCE, env, [src.pk]) != source_digest:
                    raise CommandError("HOLD_SOURCE_CHANGED_DURING_COPY_ROLLED_BACK")
        self.stdout.write(f"LEDGER_COPIED {plan} destination_digest={dest_digest}")
