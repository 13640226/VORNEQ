"""ADR-022 rollback: fold postings made in the LOCAL ledger back into the shared ledger.

Switching ``VORNEQ_AI_LEDGER_MODE`` back to ``shared`` alone would lose every
cost booked locally after the cutover. This command books exactly those costs
into the shared account as ONE ``ExternalUsageRecord`` and raises
``consumed_before_micro`` by the same amount, in one source transaction.

Idempotent: the record's note ``rollback:<env>:<local-ledger-uuid>`` binds
the allocation identity, not an operator-supplied cutover label. A repeat with
a different label books nothing; a changed amount or legacy marker is HOLD.

Costs folded back (every money-bearing local type):
* BudgetReservation rows created locally (FINALIZED, ``observed_micro``);
* ProductionImageUsage rows created locally (FINALIZED; ``observed_micro``,
  or ``estimated_micro`` when no observation exists - conservative);
* local ExternalUsageRecord entries (manual usage booked after the cutover).

Preconditions: local account has ``emergency_stop`` set; no local reserved /
uncertain text or image rows (reconcile with the provider first); no
provider-bound ledger rows locally.
"""
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction
from django.db.models import F, Sum

from apps.ai_ledger import router
from apps.ai_ledger.management.commands.ledger_reconciliation_report import ENVIRONMENTS, ISOLATION_SQL

SOURCE, LOCAL = router.SHARED_ALIAS, "default"


class Command(BaseCommand):
    help = "Book local-ledger costs since cutover into the shared ledger (owner, idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--environment", required=True, choices=ENVIRONMENTS)
        parser.add_argument("--source-ledger-id", required=True)
        parser.add_argument("--local-ledger-id", required=True)
        parser.add_argument("--cutover-id", required=True)
        parser.add_argument("--confirm", action="store_true")

    def handle(self, *args, **o):
        from apps.ai_ledger.models import (BudgetAccount, BudgetReservation as R, ExternalUsageRecord,
                                           ProductionImageUsage as I, ProviderBoundReservation,
                                           ProviderBudgetAccount)
        local_tables = set(connections[LOCAL].introspection.table_names())
        env, cutover = o["environment"], o["cutover_id"]
        if not cutover.replace("-", "").isalnum() or len(cutover) > 64:
            raise CommandError("HOLD_INVALID_CUTOVER_ID")
        try:
            src_id, local_id = uuid.UUID(o["source_ledger_id"]), uuid.UUID(o["local_ledger_id"])
        except ValueError:
            raise CommandError("HOLD_INVALID_LEDGER_ID") from None
        note = f"rollback:{env}:{local_id}"
        allocation = f"allocation:{env}:{local_id}"

        with transaction.atomic(using=LOCAL):
            if connections[LOCAL].vendor == "postgresql":
                with connections[LOCAL].cursor() as cur:
                    cur.execute(ISOLATION_SQL)
            local = BudgetAccount.objects.using(LOCAL).filter(ledger_id=local_id).first()
            if local is None:
                raise CommandError("HOLD_LOCAL_ACCOUNT_UNKNOWN")
            if not local.emergency_stop:
                raise CommandError("HOLD_LOCAL_EMERGENCY_STOP_NOT_SET")
            if local.allowed_environments != env:
                raise CommandError("HOLD_LOCAL_ENVIRONMENT_MISMATCH")
            if R.objects.using(LOCAL).filter(account=local).exclude(environment=env).exists():
                raise CommandError("HOLD_LOCAL_ENVIRONMENT_MISMATCH")
            local_rows = R.objects.using(LOCAL).filter(account=local, environment=env)
            if local_rows.filter(status__in=[R.RESERVED, R.UNCERTAIN]).exists():
                raise CommandError("HOLD_LOCAL_OPEN_ROWS_RECONCILE_FIRST")
            for model in (ProviderBoundReservation, ProviderBudgetAccount):
                if model._meta.db_table in local_tables and model.objects.using(LOCAL).exists():
                    raise CommandError("HOLD_LOCAL_PROVIDER_BOUND_LEDGER_NOT_EMPTY")
            text_rows = dict(local_rows.filter(status=R.FINALIZED).values_list("id", "observed_micro"))
            local_ids = set(text_rows)
            images = (I.objects.using(LOCAL).filter(account=local)
                      if I._meta.db_table in local_tables else I.objects.none())
            if images.filter(status__in=[I.RESERVED, I.UNCERTAIN]).exists():
                raise CommandError("HOLD_LOCAL_OPEN_ROWS_RECONCILE_FIRST")
            image_rows = list(images.filter(status=I.FINALIZED).values_list("id", "observed_micro",
                                                                            "estimated_micro"))
            external = int(ExternalUsageRecord.objects.using(LOCAL).filter(account=local)
                           .aggregate(v=Sum("amount_micro"))["v"] or 0)
        source_ids = set(R.objects.using(SOURCE).filter(
            account__ledger_id=src_id, environment=env, id__in=local_ids).values_list("id", flat=True))
        new_ids = local_ids - source_ids
        if any(text_rows[rid] is None or text_rows[rid] < 0 for rid in new_ids):
            raise CommandError("HOLD_INVALID_LOCAL_OBSERVATION")
        text = sum(text_rows[rid] for rid in new_ids)
        source_image_ids = set(I.objects.using(SOURCE).filter(
            account__ledger_id=src_id, id__in=[r[0] for r in image_rows])
                               .values_list("id", flat=True))
        image = sum(obs if obs is not None else est
                    for rid, obs, est in image_rows if rid not in source_image_ids)
        amount = text + image + external
        plan = {"environment": env, "note": note, "cutover_label": cutover,
                "new_postings": len(new_ids), "amount_micro": amount,
                "text_micro": text, "image_micro": image, "external_micro": external}
        if not o["confirm"]:
            self.stdout.write(f"DRY_RUN {plan}")
            return

        with transaction.atomic(using=SOURCE):
            src = BudgetAccount.objects.using(SOURCE).select_for_update().filter(ledger_id=src_id).first()
            if src is None:
                raise CommandError("HOLD_SOURCE_ACCOUNT_UNKNOWN")
            markers = list(ExternalUsageRecord.objects.using(SOURCE).filter(
                account=src, note__startswith=f"allocation:{env}:").values_list("note", "amount_micro"))
            if markers != [(allocation, local.total_allowance_micro)]:
                raise CommandError("HOLD_ROLLBACK_ALLOCATION_MISMATCH")
            if ExternalUsageRecord.objects.using(SOURCE).filter(
                    account=src, note__startswith=f"rollback:{env}:").exclude(note=note).exists():
                raise CommandError("HOLD_LEGACY_OR_CONFLICTING_ROLLBACK")
            existing_rows = list(ExternalUsageRecord.objects.using(SOURCE).filter(note=note))
            if len(existing_rows) > 1:
                raise CommandError("HOLD_DUPLICATE_ROLLBACK_MARKERS")
            existing = existing_rows[0] if existing_rows else None
            if existing is not None:
                if existing.amount_micro != amount or existing.account_id != src.pk:
                    raise CommandError("HOLD_ROLLBACK_ALREADY_BOOKED_WITH_DIFFERENT_AMOUNT")
                self.stdout.write(f"LEDGER_ROLLBACK_ALREADY_BOOKED {plan}")
                return
            if amount == 0:
                self.stdout.write(f"LEDGER_ROLLBACK_NOTHING_TO_BOOK {plan}")
                return
            ExternalUsageRecord.objects.using(SOURCE).create(account=src, amount_micro=amount, note=note)
            BudgetAccount.objects.using(SOURCE).filter(pk=src.pk).update(
                consumed_before_micro=F("consumed_before_micro") + amount)
        self.stdout.write(f"LEDGER_ROLLBACK_BOOKED {plan}")
