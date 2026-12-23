"""Operate the shared prepaid AI ledger. Never calls the provider or billing APIs.

  ai_ledger status
  ai_ledger provision --ledger-id UUID --total-usd 8.00 --safety-usd 2.00 \
      --consumed-before-usd 0 --model MODEL --input-usd-per-mtok X --output-usd-per-mtok Y \
      --confirm-ledger-id UUID
  ai_ledger stop | resume --confirm-ledger-id UUID
  ai_ledger record-external --usd 0.42 --note "billing console 2026-11-20" --confirm-ledger-id UUID
  ai_ledger change-model --expect-model OLD --expect-input-usd-per-mtok X --expect-output-usd-per-mtok Y \
      --model NEW --input-usd-per-mtok X --output-usd-per-mtok Y \
      --note "price source and date" --confirm-ledger-id UUID [--apply]

``change-model`` replaces the approved text model and its prices on the existing
account. Without ``--apply`` it only checks and prints the plan. It requires the
ledger emergency stop and no open reservation, never touches allowance, usage or
reservation rows, and leaves the emergency stop ON; ``resume`` is a separate step.

Values are USD (the ledger currency). EUR-denominated credit must be converted
by the owner with a documented rate and margin BEFORE provisioning.
Every write runs in one transaction on the ``ai_ledger`` alias after the
database identity check.
"""
import json
import logging
import re
import uuid
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, InvalidOperation

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import F

from apps.ai_ledger.service import LEDGER_ALIAS, LedgerUnavailable, _verify_identity, ledger_configuration

_log = logging.getLogger(__name__)
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}\Z")
MAX_PRICE_MICRO_PER_MTOK = 1_000_000_000      # 1000 USD per 1M tokens: typo guard, not a tariff


def _micro(value, rounding):
    try:
        amount = (Decimal(value) * 1_000_000).to_integral_value(rounding=rounding)
    except (InvalidOperation, TypeError) as exc:
        raise CommandError("invalid amount") from exc
    if amount < 0:
        raise CommandError("negative amount")
    return int(amount)


def _price(value, option):
    """Positive, finite USD price per 1M tokens as micro-USD (rounded up)."""
    try:
        usable = Decimal(value).is_finite() and Decimal(value) > 0
    except (InvalidOperation, TypeError) as exc:
        raise CommandError(f"{option} requires a price") from exc
    amount = _micro(value, ROUND_CEILING) if usable else 0
    if not 0 < amount <= MAX_PRICE_MICRO_PER_MTOK:
        raise CommandError(f"{option} is outside the accepted price range")
    return amount


def _model_change(opts):
    """Validate all arguments before any database access: (expected, new, note)."""
    sides = []
    for prefix in ("expect_", ""):
        option = "--" + prefix.replace("_", "-")
        model = opts.get(prefix + "model")
        if not isinstance(model, str) or not _MODEL.fullmatch(model):
            raise CommandError(f"{option}model requires a valid model id")
        sides.append({
            "model_id": model,
            "input_price_micro_per_mtok": _price(opts.get(prefix + "input_usd_per_mtok"),
                                                 option + "input-usd-per-mtok"),
            "output_price_micro_per_mtok": _price(opts.get(prefix + "output_usd_per_mtok"),
                                                  option + "output-usd-per-mtok"),
        })
    expected, new = sides
    if expected == new:
        raise CommandError("nothing to change: expected and new values are identical")
    note = " ".join((opts.get("note") or "").split())
    if not 0 < len(note) <= 200:
        raise CommandError("change-model requires --note (price source and date, at most 200 characters)")
    return expected, new, note


class Command(BaseCommand):
    help = "Inspect or administer the shared prepaid AI budget ledger."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=["status", "provision", "stop", "resume", "record-external",
                                               "change-model"])
        parser.add_argument("--ledger-id")
        parser.add_argument("--confirm-ledger-id")
        parser.add_argument("--total-usd")
        parser.add_argument("--safety-usd", default="0")
        parser.add_argument("--consumed-before-usd", default="0")
        parser.add_argument("--model")
        parser.add_argument("--input-usd-per-mtok")
        parser.add_argument("--output-usd-per-mtok")
        parser.add_argument("--usd")
        parser.add_argument("--note", default="")
        parser.add_argument("--expect-model")
        parser.add_argument("--expect-input-usd-per-mtok")
        parser.add_argument("--expect-output-usd-per-mtok")
        parser.add_argument("--apply", action="store_true",
                            help="change-model only: write the change (default: check and print the plan)")

    def handle(self, *args, **opts):
        from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord
        try:
            config = ledger_configuration()
        except LedgerUnavailable as exc:
            raise CommandError(f"ledger not configured: {exc}") from exc
        action = opts["action"]
        if action != "status" and opts.get("confirm_ledger_id") != str(config.ledger_id):
            raise CommandError("--confirm-ledger-id must equal the configured VORNEQ_AI_LEDGER_ID")
        if opts.get("apply") and action != "change-model":
            raise CommandError("--apply is only valid for change-model")
        change = _model_change(opts) if action == "change-model" else None
        with transaction.atomic(using=LEDGER_ALIAS):
            _verify_identity(config.expected_db_name)
            accounts = BudgetAccount.objects.using(LEDGER_ALIAS)
            if action == "provision":
                if accounts.filter(ledger_id=config.ledger_id).exists():
                    raise CommandError("ledger account already provisioned")
                if opts.get("ledger_id") != str(config.ledger_id):
                    raise CommandError("--ledger-id must equal the configured VORNEQ_AI_LEDGER_ID")
                accounts.create(
                    ledger_id=config.ledger_id,
                    total_allowance_micro=_micro(opts["total_usd"], ROUND_FLOOR),
                    safety_reserve_micro=_micro(opts["safety_usd"], ROUND_CEILING),
                    consumed_before_micro=_micro(opts["consumed_before_usd"], ROUND_CEILING),
                    model_id=opts["model"] or "",
                    input_price_micro_per_mtok=_micro(opts["input_usd_per_mtok"], ROUND_CEILING),
                    output_price_micro_per_mtok=_micro(opts["output_usd_per_mtok"], ROUND_CEILING),
                )
            account = accounts.select_for_update().get(ledger_id=config.ledger_id)
            if action in ("stop", "resume"):
                accounts.filter(pk=account.pk).update(emergency_stop=(action == "stop"))
            elif action == "record-external":
                amount = _micro(opts["usd"], ROUND_CEILING)
                if amount <= 0 or not opts["note"]:
                    raise CommandError("record-external requires --usd > 0 and --note")
                ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(
                    account=account, amount_micro=amount, note=opts["note"][:200])
                accounts.filter(pk=account.pk).update(consumed_before_micro=F("consumed_before_micro") + amount)
            elif action == "change-model":
                expected, new, note = change
                # The account row is locked; reserve() takes the same lock, so no
                # call can be priced with the old values after this check.
                if not account.emergency_stop:
                    raise CommandError("change-model requires the ledger emergency stop (ai_ledger stop)")
                if any(getattr(account, field) != value for field, value in expected.items()):
                    raise CommandError("current model or prices differ from the --expect-* values")
                if account.reserved_micro != 0 or BudgetReservation.objects.using(LEDGER_ALIAS).filter(
                        account=account, status=BudgetReservation.RESERVED).exists():
                    raise CommandError("open reservations exist; reconcile them first")
                if opts["apply"] and accounts.filter(pk=account.pk, emergency_stop=True, **expected).update(**new) != 1:
                    raise CommandError("account changed concurrently")
            account.refresh_from_db(using=LEDGER_ALIAS)
        fields = ("total_allowance_micro", "safety_reserve_micro", "consumed_before_micro", "reserved_micro",
                  "finalized_micro", "uncertain_micro", "emergency_stop", "model_id", "input_price_micro_per_mtok",
                  "output_price_micro_per_mtok", "allowed_environments")
        for field in fields:
            self.stdout.write(f"{field}={getattr(account, field)}")
        self.stdout.write(f"remaining_micro={account.remaining_micro()}")
        if change is not None:
            # Copy this line into the owner record: the ledger schema has no
            # journal for model changes. No secrets, no ledger id.
            record = json.dumps({"applied": bool(opts["apply"]), "from": change[0], "to": change[1],
                                 "note": change[2]}, sort_keys=True, ensure_ascii=False)
            self.stdout.write(f"model_change={record}")
            if opts["apply"]:
                _log.warning("ai_ledger_model_changed from=%s to=%s", change[0]["model_id"], change[1]["model_id"])
