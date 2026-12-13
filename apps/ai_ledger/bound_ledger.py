"""AI-10-03C: real PostgreSQL transactional binding; disposable fixture only.

Uses the dedicated Django ai_ledger alias, real micro-USD arithmetic with
synthetic tariff fixtures, and a distinct account namespace. No live grant,
network, SDK, transport callback, provisioning path or runtime integration.
"""
from dataclasses import dataclass
import hashlib
import json
import os
import re
import uuid

from django.conf import settings
from django.db import DatabaseError, connections, transaction
from django.utils import timezone

from apps.ai_core.providers import claude_offline
from apps.ai_core.staging_policy import hosted_runtime
from apps.ai_ledger.models import ProviderBudgetAccount, ProviderBoundReservation, ProviderTariff
from apps.ai_ledger.offline_dispatch_contract import LabRefused, bind as validate_fixture_plan
from apps.ai_ledger.service import LEDGER_ALIAS, _verify_identity


class BindingRefused(RuntimeError):
    """Fixed refusal; never include wire content or database errors."""


@dataclass(frozen=True)
class BoundReceipt:
    request_id: uuid.UUID
    account_id: uuid.UUID
    binding_sha256: str
    reserved_micro: int

    @property
    def paid_authorized(self):
        return False


def _fixture_guard():
    """Unconditionally closed on hosted runtimes; only disposable test DBs."""
    conn = connections[LEDGER_ALIAS]
    name = conn.settings_dict["NAME"]
    if (getattr(settings, "VORNEQ_ENV", None) != "development"
            or hosted_runtime()
            or getattr(settings, "VORNEQ_AI_LEDGER_ENABLED", False)
            or os.environ.get("VORNEQ_AI_LEDGER_DATABASE_URL")
            or os.environ.get("VORNEQ_QUARANTINE_CI_DB_TEST_MODE") != "DISPOSABLE_DJANGO_TEST_ONLY"
            or conn.vendor != "postgresql"
            or not isinstance(name, str) or not re.fullmatch(r"test_[a-zA-Z0-9_]{1,58}", name)):
        raise BindingRefused("bound ledger is closed outside disposable PostgreSQL tests")
    try:
        _verify_identity(name)
    except Exception:
        raise BindingRefused("bound ledger identity unavailable") from None


def _dispatch_guard():
    _fixture_guard()
    if getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False):
        raise BindingRefused("emergency stop")


def _identity(plan, request_id, actor_id, account_id):
    if type(account_id) is not uuid.UUID or account_id.version != 4:
        raise BindingRefused("invalid account identity")
    try:
        return validate_fixture_plan(plan, request_id=request_id, actor_id=actor_id, allow_stream=True)
    except LabRefused:
        raise BindingRefused("invalid request identity") from None


def _ceil_cost(inp, out, in_price, out_price):
    # All integers; no float rounding or overflow in Python.
    return (inp * in_price + out * out_price + 999_999) // 1_000_000


def _binding(*, account_id, tariff_id, request_id, actor_id, provider_id, model_id,
             tariff_version, input_price, output_price, input_bound, max_output,
             body_hash, reserved_micro):
    fields = ["VORNEQ_BOUND_LEDGER_V1", str(account_id), str(tariff_id),
              str(request_id), actor_id, provider_id, model_id, tariff_version,
              "development", "text_fixture", input_price, output_price,
              input_bound, max_output, body_hash, reserved_micro]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=True,
                                     separators=(",", ":")).encode("ascii")).hexdigest()


def _receipt(row):
    return BoundReceipt(row.id, row.account_id, row.binding_sha256, row.reserved_micro)


def _lock_account(account_id):
    return ProviderBudgetAccount.objects.using(LEDGER_ALIAS).select_for_update().get(pk=account_id)


def _lock_row(account_id, request_id):
    return ProviderBoundReservation.objects.using(LEDGER_ALIAS).select_for_update().get(
        pk=request_id, account_id=account_id)


def _tariff(account, identity, plan):
    tariff = ProviderTariff.objects.using(LEDGER_ALIAS).get(pk=account.active_tariff_id)
    if (account.emergency_stop or account.currency != "USD"
            or (account.provider_id, account.model_id) != (identity.provider_id, identity.model_id)
            or (tariff.provider_id, tariff.model_id) != (account.provider_id, account.model_id)
            or tariff.verification != "fixture" or not tariff.evidence_ref.startswith("fixture:")
            or not tariff.version or len(tariff.version) > 64
            or tariff.max_input_tokens != claude_offline.MAX_USAGE_INPUT
            or not 1 <= plan.max_output_tokens <= tariff.max_output_tokens
            or not 1 <= tariff.input_price_micro_per_mtok <= 10**12
            or not 1 <= tariff.output_price_micro_per_mtok <= 10**12):
        raise BindingRefused("provider account or fixture tariff refused")
    return tariff


def reserve(plan, *, account_id, request_id, actor_id):
    """Commit account debit and immutable binding together, before dispatch."""
    _dispatch_guard()
    identity = _identity(plan, request_id, actor_id, account_id)
    try:
        with transaction.atomic(using=LEDGER_ALIAS, durable=True):
            account = _lock_account(account_id)
            tariff = _tariff(account, identity, plan)
            amount = _ceil_cost(tariff.max_input_tokens, plan.max_output_tokens,
                                tariff.input_price_micro_per_mtok, tariff.output_price_micro_per_mtok)
            if amount <= 0 or account.remaining_micro() < amount:
                raise BindingRefused("provider allowance exhausted")
            digest = _binding(account_id=account.id, tariff_id=tariff.id, request_id=request_id,
                              actor_id=actor_id, provider_id=identity.provider_id,
                              model_id=identity.model_id, tariff_version=tariff.version,
                              input_price=tariff.input_price_micro_per_mtok,
                              output_price=tariff.output_price_micro_per_mtok,
                              input_bound=tariff.max_input_tokens, max_output=plan.max_output_tokens,
                              body_hash=identity.body_sha256, reserved_micro=amount)
            row = ProviderBoundReservation.objects.using(LEDGER_ALIAS).create(
                id=request_id, account=account, tariff=tariff, actor_id=actor_id,
                provider_id=identity.provider_id, model_id=identity.model_id,
                tariff_version=tariff.version, environment="development", purpose="text_fixture",
                body_sha256=identity.body_sha256, binding_sha256=digest,
                input_price_micro_per_mtok=tariff.input_price_micro_per_mtok,
                output_price_micro_per_mtok=tariff.output_price_micro_per_mtok,
                input_token_bound=tariff.max_input_tokens, max_output_tokens=plan.max_output_tokens,
                reserved_micro=amount)
            account.reserved_micro += amount
            account.save(using=LEDGER_ALIAS, update_fields=["reserved_micro", "updated_at"])
        return _receipt(row)
    except (DatabaseError, ProviderBudgetAccount.DoesNotExist, ProviderTariff.DoesNotExist):
        raise BindingRefused("bound reservation unavailable") from None


def _check_binding(row, identity, plan):
    digest = _binding(account_id=row.account_id, tariff_id=row.tariff_id, request_id=row.id,
                      actor_id=row.actor_id, provider_id=row.provider_id, model_id=row.model_id,
                      tariff_version=row.tariff_version, input_price=row.input_price_micro_per_mtok,
                      output_price=row.output_price_micro_per_mtok, input_bound=row.input_token_bound,
                      max_output=row.max_output_tokens, body_hash=row.body_sha256,
                      reserved_micro=row.reserved_micro)
    if (row.actor_id != identity.actor_id
            or (row.provider_id, row.model_id) != (identity.provider_id, identity.model_id)
            or row.body_sha256 != identity.body_sha256 or row.max_output_tokens != plan.max_output_tokens
            or row.environment != "development" or row.purpose != "text_fixture"
            or row.binding_sha256 != digest):
        raise BindingRefused("request binding mismatch")


def _consume(plan, *, account_id, request_id, actor_id):
    """One durable transition. No paid-call authorization is returned."""
    _dispatch_guard()
    identity = _identity(plan, request_id, actor_id, account_id)
    try:
        with transaction.atomic(using=LEDGER_ALIAS, durable=True):
            account = _lock_account(account_id)
            row = _lock_row(account_id, request_id)
            _check_binding(row, identity, plan)
            tariff = _tariff(account, identity, plan)
            if (row.state != row.RESERVED or tariff.id != row.tariff_id
                    or row.tariff_version != tariff.version
                    or row.input_price_micro_per_mtok != tariff.input_price_micro_per_mtok
                    or row.output_price_micro_per_mtok != tariff.output_price_micro_per_mtok
                    or row.input_token_bound != tariff.max_input_tokens
                    or account.reserved_micro < row.reserved_micro):
                raise BindingRefused("reservation already consumed or tariff changed")
            row.state, row.dispatched_at = row.DISPATCHED, timezone.now()
            row.save(using=LEDGER_ALIAS, update_fields=["state", "dispatched_at"])
        return _receipt(row)
    except (DatabaseError, ProviderBudgetAccount.DoesNotExist, ProviderTariff.DoesNotExist,
            ProviderBoundReservation.DoesNotExist):
        raise BindingRefused("bound dispatch unavailable") from None


def _settle(plan, *, account_id, request_id, actor_id, usage):
    # Settlement remains available in emergency stop; never erase a debit.
    _fixture_guard()
    identity = _identity(plan, request_id, actor_id, account_id)
    try:
        with transaction.atomic(using=LEDGER_ALIAS, durable=True):
            account = _lock_account(account_id)
            row = _lock_row(account_id, request_id)
            _check_binding(row, identity, plan)
            if row.state != row.DISPATCHED or account.reserved_micro < row.reserved_micro:
                raise BindingRefused("settlement refused")
            valid = (type(usage) is tuple and len(usage) == 2
                     and all(type(v) is int and v > 0 for v in usage)
                     and usage[0] <= row.input_token_bound and usage[1] <= row.max_output_tokens)
            amount = (_ceil_cost(*usage, row.input_price_micro_per_mtok,
                                 row.output_price_micro_per_mtok) if valid else None)
            account.reserved_micro -= row.reserved_micro
            if amount is not None and 0 <= amount <= row.reserved_micro:
                account.finalized_micro += amount
                row.state, row.observed_micro = row.FINALIZED, amount
                row.input_tokens, row.output_tokens = usage
            else:
                account.uncertain_micro += row.reserved_micro
                row.state = row.UNCERTAIN
            row.settled_at = timezone.now()
            account.save(using=LEDGER_ALIAS, update_fields=[
                "reserved_micro", "finalized_micro", "uncertain_micro", "updated_at"])
            row.save(using=LEDGER_ALIAS, update_fields=[
                "state", "observed_micro", "input_tokens", "output_tokens", "settled_at"])
        return row.state
    except (DatabaseError, ProviderBudgetAccount.DoesNotExist, ProviderBoundReservation.DoesNotExist):
        raise BindingRefused("bound settlement not acknowledged") from None


def dispatch_fixture(plan, *, account_id, request_id, actor_id, raw):
    """A fixed offline decoder, never an externally supplied transport."""
    if claude_offline.stream_mode(plan):
        raise BindingRefused("stream plan requires streaming dispatch")
    kwargs = dict(account_id=account_id, request_id=request_id, actor_id=actor_id)
    _consume(plan, **kwargs)
    try:
        result = claude_offline.decode(plan, raw)
    except BaseException:
        _settle(plan, usage=None, **kwargs)
        raise
    if _settle(plan, usage=result.usage, **kwargs) != ProviderBoundReservation.FINALIZED:
        raise BindingRefused("fixture usage not finalized")
    return result
