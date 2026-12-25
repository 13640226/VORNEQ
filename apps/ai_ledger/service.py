"""Shared prepaid budget authority for Global AI (Staging + Production).

Reserve BEFORE every model call, settle AFTER it. All amounts are integer
micro-USD. Every failure fails closed (no model call). Reservations are never
returned after a provider request may have been sent: a settled reservation is
FINALIZED at observed usage (authoritative token counts returned by the
provider) or UNCERTAIN at its full amount. The only exception is ``release()``
for a request that provably never left the process (FINALIZED at zero).

This is an application-side estimate. It cannot guarantee zero overrun: the
provider does not expose a synchronous authoritative balance, prices may
change, and usage reporting can lag. Keep a safety reserve and the provider
project spend limit as independent controls.
"""
from __future__ import annotations

import logging
import math
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, time as dt_time, timezone as dt_timezone

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import connections, transaction
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

from apps.ai_core.engine.budget import BudgetExceeded
from apps.ai_ledger.production_pilot import read_pilot

from apps.ai_ledger.router import checked_alias, LEDGER_ALIAS  # noqa: E402  (ADR-022: mode-dependent)
INPUT_OVERHEAD_TOKENS = 2000     # message framing + structured-output schema (conservative)
SAFETY_FACTOR_NUM, SAFETY_FACTOR_DEN = 5, 4   # x1.25 on the worst-case estimate
MAX_TOTAL_MICRO = 9_223_372_036_854_775_807  # PostgreSQL bigint bound; no fixed business spend cap
EXPECTED_SERVICES = {"staging": "srv-dbm7dvc9v7es7393g70g", "production": "srv-dadn07eq1p3s73eccau0"}
_SHA = re.compile(r"[0-9a-f]{40}\Z")
_DB_NAME = re.compile(r"[A-Za-z0-9_]{1,63}\Z")
_logger = logging.getLogger(__name__)


class LedgerUnavailable(BudgetExceeded):
    """Configuration, identity or database failure: no model call."""


class BudgetExhausted(BudgetExceeded):
    """Remaining allowance below the worst-case cost of this request."""


class EmergencyStop(BudgetExceeded):
    """Kill switch active (environment or ledger)."""


class DailyCapReached(BudgetExhausted):
    """Daily ceiling reached; new requests are possible from the next UTC day."""


class StagingDailyCapReached(DailyCapReached):
    """Independent STAGING daily ceiling (paid model calls or money) reached."""


class ProductionDailyCapReached(DailyCapReached):
    """PRODUCTION daily money ceiling (all users or one user) reached."""


@dataclass(frozen=True)
class StagingDailyLimit:
    """Per-UTC-day ceiling for STAGING model calls on the shared ledger.

    Enforced inside the same locked ledger transaction as the reservation, so
    concurrent requests (threads, workers, processes) can never exceed it.
    Counts every staging reservation of the day: FINALIZED at observed cost,
    RESERVED and UNCERTAIN at their full reserved amount (never optimistic).
    """
    max_requests: int
    cap_micro: int


def staging_daily_limit() -> StagingDailyLimit:
    """Read the staging ceiling; missing or invalid configuration fails closed."""
    max_requests = getattr(settings, "VORNEQ_AI_STAGING_MAX_DAILY_REQUESTS", 0)
    cap_micro = getattr(settings, "VORNEQ_AI_STAGING_DAILY_CAP_MICROUSD", 0)
    if (type(max_requests) is not int or type(cap_micro) is not int
            or not 1 <= max_requests <= 100_000 or not 1 <= cap_micro <= MAX_TOTAL_MICRO):
        raise LedgerUnavailable("staging daily ceiling not configured")
    return StagingDailyLimit(max_requests, cap_micro)


MAX_PRODUCTION_DAILY_CAP_MICRO = 50_000_000     # 50 USD per day: typo guard


@dataclass(frozen=True)
class ProductionDailyLimit:
    """LED-01: per-UTC-day money ceilings for PRODUCTION, for everybody and per user."""
    cap_micro: int
    user_cap_micro: int


def production_daily_limit() -> ProductionDailyLimit:
    """Read the production ceilings; an invalid value fails closed."""
    caps = (getattr(settings, "VORNEQ_AI_PRODUCTION_DAILY_CAP_MICROUSD", 0),
            getattr(settings, "VORNEQ_AI_PRODUCTION_USER_DAILY_CAP_MICROUSD", 0))
    if any(type(cap) is not int or not 1 <= cap <= MAX_PRODUCTION_DAILY_CAP_MICRO for cap in caps):
        raise LedgerUnavailable("production daily ceiling not configured")
    return ProductionDailyLimit(*caps)


def _utc_day_start(now=None):
    now = (now or timezone.now()).astimezone(dt_timezone.utc)
    return datetime.combine(now.date(), dt_time.min, tzinfo=dt_timezone.utc)


def _usage_today(account, environment, **filters):
    """(count, committed_micro): FINALIZED at observed cost, everything else in full."""
    from apps.ai_ledger.models import BudgetReservation

    agg = (BudgetReservation.objects.using(LEDGER_ALIAS)
           .filter(account=account, environment=environment, created_at__gte=_utc_day_start(), **filters)
           .aggregate(n=Count("pk"),
                      held=Sum("reserved_micro", filter=~Q(status=BudgetReservation.FINALIZED)),
                      spent=Sum("observed_micro", filter=Q(status=BudgetReservation.FINALIZED))))
    return agg["n"] or 0, (agg["held"] or 0) + (agg["spent"] or 0)


def _staging_usage_today(account):
    """(count, committed_micro) of today's staging reservations for this account."""
    return _usage_today(account, "staging")


def _enforce_production_day(account, limit, actor_id, amount):
    """Call only while the account row is locked: serialized with every reservation."""
    for kind, cap, filters in (("total", limit.cap_micro, {}),
                               ("user", limit.user_cap_micro, {"actor_id": actor_id})):
        _count, committed = _usage_today(account, "production", **filters)
        if committed + amount > cap:
            _logger.warning("ai_ledger_production_daily_cap_reached kind=%s", kind)
            raise ProductionDailyCapReached("production daily ceiling reached")


@dataclass(frozen=True)
class LedgerConfig:
    ledger_id: uuid.UUID
    expected_db_name: str


@dataclass(frozen=True)
class Reservation:
    id: uuid.UUID
    amount_micro: int
    input_price: int
    output_price: int


def ledger_enabled() -> bool:
    try:
        ledger_configuration()
        return True
    except LedgerUnavailable:
        return False


def ledger_configuration() -> LedgerConfig:
    if not getattr(settings, "VORNEQ_AI_LEDGER_ENABLED", False):
        raise LedgerUnavailable("shared ledger disabled")
    if LEDGER_ALIAS not in connections.databases:
        raise LedgerUnavailable("shared ledger alias missing")
    try:
        ledger_id = uuid.UUID(str(getattr(settings, "VORNEQ_AI_LEDGER_ID", "")))
    except ValueError as exc:
        raise LedgerUnavailable("invalid ledger id") from exc
    name = getattr(settings, "VORNEQ_AI_LEDGER_DB_NAME", "")
    if not isinstance(name, str) or not _DB_NAME.fullmatch(name):
        raise LedgerUnavailable("invalid ledger database name")
    return LedgerConfig(ledger_id, name)


def emergency_stop_active() -> bool | None:
    """V7-03: Not-Aus während eines laufenden Streams prüfen (nur lesend).

    ``True`` = Umgebung oder Ledger-Konto gestoppt, ``False`` = nicht gestoppt,
    ``None`` = Ledger nicht erreichbar (der laufende, bereits reservierte Aufruf
    wird dann nicht abgebrochen; neue Reservierungen scheitern ohnehin fail-closed).
    """
    if getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False):
        return True
    if not getattr(settings, "VORNEQ_AI_LEDGER_ENABLED", False):
        return None          # Ledger bewusst aus (z. B. lokale Entwicklung): kein Ausfall, kein Log
    try:
        config = ledger_configuration()
        from apps.ai_ledger.models import BudgetAccount
        flag = (BudgetAccount.objects.using(LEDGER_ALIAS).filter(ledger_id=config.ledger_id)
                .values_list("emergency_stop", flat=True).first())
    except Exception as exc:  # Ledger nicht erreichbar: protokollieren, nicht abbrechen
        _logger.warning("ai_ledger_emergency_check_unavailable kind=%s", type(exc).__name__)
        return None
    return bool(flag) if flag is not None else None


def worst_case_cost_micro(*, input_bytes: int, max_output_tokens: int, input_price: int, output_price: int) -> int:
    """Upper bound: a BPE token covers >= 1 UTF-8 byte, so tokens <= bytes."""
    if min(input_bytes, max_output_tokens, input_price, output_price) < 0:
        raise LedgerUnavailable("invalid cost inputs")
    raw = (input_bytes + INPUT_OVERHEAD_TOKENS) * input_price + max_output_tokens * output_price
    base = math.ceil(raw / 1_000_000)
    return max(1, math.ceil(base * SAFETY_FACTOR_NUM / SAFETY_FACTOR_DEN))


def observed_cost_micro(input_tokens: int, output_tokens: int, input_price: int, output_price: int) -> int:
    return max(0, math.ceil((input_tokens * input_price + output_tokens * output_price) / 1_000_000))


def _verify_identity(expected_db_name: str):
    connection = connections[LEDGER_ALIAS]
    if connection.vendor != "postgresql":
        raise LedgerUnavailable("shared ledger requires PostgreSQL")
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_database()")
        actual = cursor.fetchone()[0]
    if actual != expected_db_name:
        raise LedgerUnavailable("shared ledger database identity mismatch")


def reserve(*, actor_id: int, model: str, input_bytes: int, max_output_tokens: int,
            reservation_id=None, pilot_payload_sha256=None, on_reserved=None) -> Reservation:
    """Reserve for the CURRENT runtime (environment, Render service and SHA).

    ``reservation_id`` (V7-03.1a, optional UUIDv4): vom Aufrufer VOR der Reservierung
    dauerhaft vermerkte Korrelations-ID (z. B. am Chat-Job). So bleibt eine
    Reservierung auch nach einem Absturz zwischen Reservierung und Job-Bindung
    auffindbar. Eine bereits vergebene ID schlägt fail-closed fehl.
    """
    import os
    if getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False):
        raise EmergencyStop("emergency stop (environment)")
    environment = getattr(settings, "VORNEQ_ENV", "")
    # Staging always carries its own daily ceiling, independent of the shared
    # allowance and of every request-quota or "unmetered" flag. The production
    # ceilings are read in reserve_with_config, so no production caller can skip them.
    staging_daily = None
    if environment == "staging":
        if getattr(settings, "VORNEQ_AI_CHAT_STAGING_PREPAID_ONLY", False) is True:
            from apps.ai_core.staging_policy import trial_enabled
            if not trial_enabled():
                raise LedgerUnavailable("prepaid-only chat not authorized")
        else:
            staging_daily = staging_daily_limit()
    return reserve_with_config(
        ledger_configuration(), environment=environment,
        service_id=os.environ.get("RENDER_SERVICE_ID", ""),
        git_sha=os.environ.get("RENDER_GIT_COMMIT", ""), actor_id=actor_id, model=model,
        input_bytes=input_bytes, max_output_tokens=max_output_tokens, staging_daily=staging_daily,
        reservation_id=reservation_id, on_reserved=on_reserved,
        **({"pilot_payload_sha256": pilot_payload_sha256} if pilot_payload_sha256 is not None else {}))


_WORKER_SERVICE = re.compile(r"srv-[a-z0-9]{20,32}\Z")
# Same format as the paid-worker owner grant in image policy. Duplicated ON
# PURPOSE: the ledger re-validates independently of the caller (defense in
# depth) and never imports apps.ai_core.image_generation (no import cycle).
_PAID_WORKER_GRANT = re.compile(r"OWNER-AUTH-AI-IMAGE-PAID-WORKER-STAGING-[A-Z0-9-]{6,100}\Z")


def _image_worker_client(config: LedgerConfig, environment, service_id, git_sha) -> bool:
    """The ONLY non-web ledger client: the separate paid Staging image Worker.

    Re-validated here, independently of the image policy: staging runtime,
    paid-worker switch and owner grant, configured worker service ID equal to
    the running process identity, authorized SHA equal to both the running
    commit and the SHA recorded on the reservation, and the configured image
    account (never the chat account). The account itself must still be
    staging-only and not stopped (checked under lock in reserve_with_config).
    """
    import os
    from apps.ai_core.deploy_authorization import image_release_allowed
    worker_id = getattr(settings, "VORNEQ_AI_IMAGE_WORKER_SERVICE_ID", "")
    authorized_sha = getattr(settings, "VORNEQ_AI_IMAGE_AUTHORIZED_SHA", "")
    grant = getattr(settings, "VORNEQ_AI_IMAGE_PAID_WORKER_OWNER_AUTH", "")
    if (environment != "staging"
            or getattr(settings, "VORNEQ_ENV", "") != "staging"
            or getattr(settings, "DEBUG", True) is not False
            or getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False)
            or getattr(settings, "VORNEQ_AI_IMAGE_ENABLED", False) is not True
            or getattr(settings, "VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED", False) is not True
            or getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "") != "openai"
            or getattr(settings, "VORNEQ_AI_IMAGE_PAID_WORKER_ENABLED", False) is not True
            or not isinstance(grant, str) or not _PAID_WORKER_GRANT.fullmatch(grant)
            or not isinstance(worker_id, str) or not _WORKER_SERVICE.fullmatch(worker_id)
            or worker_id in EXPECTED_SERVICES.values()
            or service_id != worker_id or os.environ.get("RENDER_SERVICE_ID") != worker_id
            or not image_release_allowed(authorized_sha, worker=True)
            or git_sha != os.environ.get("RENDER_GIT_COMMIT")):
        return False
    try:
        image_id = uuid.UUID(str(getattr(settings, "VORNEQ_AI_IMAGE_LEDGER_ID", "")))
        chat_id = uuid.UUID(str(getattr(settings, "VORNEQ_AI_LEDGER_ID", "")))
    except ValueError:
        return False
    return config.ledger_id == image_id and image_id != chat_id


def _approved_client(config: LedgerConfig, environment, service_id, git_sha) -> bool:
    if EXPECTED_SERVICES.get(environment) is not None and service_id == EXPECTED_SERVICES[environment]:
        return True
    return _image_worker_client(config, environment, service_id, git_sha)


def reservation_still_open(reservation: Reservation) -> bool:
    """Read-only re-check right before an irreversible provider call.

    True only if the reservation is still RESERVED and its account is not
    emergency-stopped. Any error is False (fail closed). Closes the window in
    which an owner stop between reserve and call would otherwise be ignored.
    """
    from apps.ai_ledger.models import BudgetReservation
    try:
        with transaction.atomic(using=LEDGER_ALIAS):
            row = (BudgetReservation.objects.using(LEDGER_ALIAS).select_related("account")
                   .get(id=reservation.id))
            return row.status == BudgetReservation.RESERVED and not row.account.emergency_stop
    except Exception:
        return False


def reserve_prepaid_image(config: LedgerConfig, *, service_id, git_sha, actor_id, model,
                          input_bytes, max_output_tokens, reservation_id=None) -> Reservation:
    """Paid Staging image account only; no independent daily ceiling."""
    import os
    from apps.ai_core.deploy_authorization import image_release_allowed
    if (getattr(settings, "VORNEQ_AI_IMAGE_STAGING_PREPAID_ONLY", False) is not True
            or getattr(settings, "VORNEQ_ENV", "") != "staging"
            or getattr(settings, "DEBUG", True) is not False
            or getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False)
            or getattr(settings, "VORNEQ_AI_IMAGE_ENABLED", False) is not True
            or getattr(settings, "VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED", False) is not True
            or getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "") != "openai"
            or model != getattr(settings, "VORNEQ_AI_IMAGE_MODEL", "")
            or service_id != os.environ.get("RENDER_SERVICE_ID")
            or git_sha != os.environ.get("RENDER_GIT_COMMIT")
            or not image_release_allowed(getattr(settings, "VORNEQ_AI_IMAGE_AUTHORIZED_SHA", ""),
                                         worker=service_id != EXPECTED_SERVICES["staging"])):
        raise LedgerUnavailable("prepaid-only image runtime not authorized")
    try:
        image_id = uuid.UUID(str(getattr(settings, "VORNEQ_AI_IMAGE_LEDGER_ID", "")))
        chat = ledger_configuration()
        if config.ledger_id != image_id or image_id == chat.ledger_id or config.expected_db_name != chat.expected_db_name:
            raise LedgerUnavailable("prepaid-only image account mismatch")
    except (ValueError, TypeError) as exc:
        raise LedgerUnavailable("invalid image account") from exc
    if service_id == EXPECTED_SERVICES["staging"]:
        grant = getattr(settings, "VORNEQ_AI_IMAGE_OWNER_AUTH", "")
        if not isinstance(grant, str) or not re.fullmatch(r"OWNER-AUTH-AI-IMAGE-STAGING-[A-Z0-9-]{6,100}", grant):
            raise LedgerUnavailable("image web grant missing")
    elif not _image_worker_client(config, "staging", service_id, git_sha):
        raise LedgerUnavailable("image worker grant missing")
    return reserve_with_config(
        config, environment="staging", service_id=service_id, git_sha=git_sha,
        actor_id=actor_id, model=model, input_bytes=input_bytes,
        max_output_tokens=max_output_tokens, staging_daily=None, image_only=True,
        reservation_id=reservation_id,
    )


def reserve_with_config(config: LedgerConfig, *, environment, service_id, git_sha, actor_id, model,
                        input_bytes, max_output_tokens, staging_daily=None, image_only=False,
                        reservation_id=None, pilot_payload_sha256=None, on_reserved=None) -> Reservation:
    from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord

    # Deny new reservations before any DB access. Do not reroute or block
    # settlement/reconciliation of existing reservations on the established alias.
    try:
        checked_alias(LEDGER_ALIAS)
    except ImproperlyConfigured as exc:
        raise LedgerUnavailable("ledger routing not qualified") from exc

    if not _approved_client(config, environment, service_id, git_sha):
        raise LedgerUnavailable("runtime is not an approved ledger client")
    if not isinstance(git_sha, str) or not _SHA.fullmatch(git_sha):
        raise LedgerUnavailable("runtime SHA unavailable")
    if type(actor_id) is not int or actor_id <= 0 or not isinstance(model, str) or not model:
        raise LedgerUnavailable("invalid reservation request")
    if type(input_bytes) is not int or type(max_output_tokens) is not int:
        raise LedgerUnavailable("invalid reservation size")
    if reservation_id is not None and (type(reservation_id) is not uuid.UUID or reservation_id.version != 4):
        raise LedgerUnavailable("invalid reservation id")
    if staging_daily is not None and (environment != "staging"
                                      or not isinstance(staging_daily, StagingDailyLimit)):
        raise LedgerUnavailable("staging daily ceiling misapplied")
    production_daily = production_daily_limit() if environment == "production" else None
    try:
        with transaction.atomic(using=LEDGER_ALIAS):
            _verify_identity(config.expected_db_name)
            account = (BudgetAccount.objects.using(LEDGER_ALIAS).select_for_update()
                       .get(ledger_id=config.ledger_id))
            if account.emergency_stop:
                raise EmergencyStop("emergency stop (ledger)")
            if environment not in account.allowed_environments.split(","):
                raise LedgerUnavailable("environment not allowed by ledger")
            # Allocation markers commit under this same account lock. Until a
            # qualified cutover/recovery protocol exists, do not spend the
            # shared account after any part of its allowance was allocated.
            if LEDGER_ALIAS != "default" and ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(
                    account=account, note__startswith="allocation:").exists():
                raise LedgerUnavailable("shared ledger allowance allocated; cutover hold")
            if (image_only or service_id not in EXPECTED_SERVICES.values()) and account.allowed_environments != "staging":
                raise LedgerUnavailable("worker client requires a staging-only account")
            if account.model_id != model:
                raise LedgerUnavailable("model not approved by ledger")
            if account.total_allowance_micro <= 0 or account.total_allowance_micro > MAX_TOTAL_MICRO:
                raise LedgerUnavailable("invalid ledger allowance")
            amount = worst_case_cost_micro(
                input_bytes=input_bytes, max_output_tokens=max_output_tokens,
                input_price=account.input_price_micro_per_mtok,
                output_price=account.output_price_micro_per_mtok)
            # Admission, ceiling and one-use receipt share the account lock.
            if environment == "production":
                pilot = read_pilot()
                if pilot is not None:
                    if image_only or reservation_id is not None:
                        raise LedgerUnavailable("pilot requires synchronous text reservation")
                    pilot.verify(git_sha=git_sha, actor_id=actor_id, model=model,
                                 amount=amount, max_output_tokens=max_output_tokens,
                                 payload_sha256=pilot_payload_sha256)
                    if (account.reserved_micro != 0 or
                            BudgetReservation.objects.using(LEDGER_ALIAS).filter(
                                account=account, status=BudgetReservation.RESERVED).exists()):
                        raise LedgerUnavailable("pilot requires an idle account")
                    reservation_id = pilot.receipt_id
                    if BudgetReservation.objects.using(LEDGER_ALIAS).filter(pk=reservation_id).exists():
                        raise LedgerUnavailable("pilot grant already consumed")
                elif pilot_payload_sha256 is not None:
                    raise LedgerUnavailable("pilot configuration disappeared")
            if account.remaining_micro() < amount:
                raise BudgetExhausted("shared prepaid allowance exhausted")
            if staging_daily is not None:
                # Same transaction, account row still locked: serialized with
                # every other reservation of this account.
                count, committed = _staging_usage_today(account)
                if count >= staging_daily.max_requests:
                    _logger.warning("ai_ledger_staging_daily_cap_reached kind=requests")
                    raise StagingDailyCapReached("staging daily request ceiling reached")
                if committed + amount > staging_daily.cap_micro:
                    _logger.warning("ai_ledger_staging_daily_cap_reached kind=amount")
                    raise StagingDailyCapReached("staging daily amount ceiling reached")
            if production_daily is not None:
                _enforce_production_day(account, production_daily, actor_id, amount)
            BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=account.pk).update(
                reserved_micro=F("reserved_micro") + amount)
            reservation = BudgetReservation.objects.using(LEDGER_ALIAS).create(
                id=reservation_id or uuid.uuid4(), account=account, environment=environment, service_id=service_id,
                git_sha=git_sha, actor_id=actor_id, reserved_micro=amount)
            if on_reserved is not None:
                # ADR-022: only in local mode is the caller's write (e.g. the job's
                # ledger binding) in the SAME database and therefore the SAME
                # transaction. If it fails, the reservation is rolled back too.
                if LEDGER_ALIAS != "default":
                    raise LedgerUnavailable("atomic binding requires the local ledger")
                on_reserved(reservation.id)
    except BudgetExceeded:
        raise
    except Exception as exc:  # DatabaseError, DoesNotExist, programming errors: fail closed
        raise LedgerUnavailable("shared ledger unavailable") from exc
    return Reservation(reservation.id, amount, account.input_price_micro_per_mtok,
                       account.output_price_micro_per_mtok)


def settle(reservation: Reservation, *, usage=None, outcome: str) -> str | None:
    """Return the *committed* ledger state (finalized/uncertain), or None.

    The return value is an acknowledgement only after the transaction commits.
    A failed transaction or an already-settled reservation returns None; neither
    is an acknowledgement of this attempt. Existing text-chat callers may
    continue to ignore the result. Never raises: failed settlements retain the
    full RESERVED allowance for manual reconciliation.
    """
    from apps.ai_ledger.models import BudgetAccount, BudgetReservation

    valid_usage = (isinstance(usage, tuple) and len(usage) == 2
                   and all(type(v) is int and 0 <= v <= 10_000_000 for v in usage))
    try:
        with transaction.atomic(using=LEDGER_ALIAS):
            row = (BudgetReservation.objects.using(LEDGER_ALIAS).select_for_update()
                   .get(id=reservation.id))
            if row.status != BudgetReservation.RESERVED:
                return
            BudgetAccount.objects.using(LEDGER_ALIAS).select_for_update().get(pk=row.account_id)
            updates = {"reserved_micro": F("reserved_micro") - row.reserved_micro}
            if valid_usage:
                observed = observed_cost_micro(usage[0], usage[1], reservation.input_price,
                                               reservation.output_price)
                updates["finalized_micro"] = F("finalized_micro") + observed
                row.status, row.observed_micro = BudgetReservation.FINALIZED, observed
                row.input_tokens, row.output_tokens = usage
            else:
                updates["uncertain_micro"] = F("uncertain_micro") + row.reserved_micro
                row.status = BudgetReservation.UNCERTAIN
            BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=row.account_id).update(**updates)
            row.outcome = (outcome or "")[:40]
            row.settled_at = timezone.now()
            row.save(using=LEDGER_ALIAS, update_fields=["status", "observed_micro", "input_tokens", "output_tokens", "outcome", "settled_at"])
        # Do not return from within atomic(): the DB commit must have succeeded.
        return row.status
    except Exception:
        _logger.warning("ai_ledger_settle_failed reservation=%s", reservation.id)
        return None


RELEASE_PREFIX = "released:"
RELEASED = "released"
_RELEASE_REASON = re.compile(r"[a-z0-9_]{1,30}\Z")


def release(reservation: Reservation, *, reason: str) -> str | None:
    """Return ``"released"`` only after commit, for a reservation whose paid
    provider request provably never left this process.

    Callers must NOT use this for timeouts, disconnects, HTTP 400/401/429/5xx
    or any outcome after the request was sent: without proof of no charge they
    stay UNCERTAIN (``settle(usage=None)``). No schema change: the reservation
    is closed as FINALIZED at zero observed cost with outcome
    ``released:<reason>`` (auditable). Atomic and idempotent: a reservation
    that is no longer RESERVED is never touched again (returns None).
    """
    from apps.ai_ledger.models import BudgetAccount, BudgetReservation

    if not isinstance(reason, str) or not _RELEASE_REASON.fullmatch(reason):
        _logger.warning("ai_ledger_release_rejected_reason reservation=%s", reservation.id)
        return None
    try:
        with transaction.atomic(using=LEDGER_ALIAS):
            row = (BudgetReservation.objects.using(LEDGER_ALIAS).select_for_update()
                   .get(id=reservation.id))
            if row.status != BudgetReservation.RESERVED:
                return None
            BudgetAccount.objects.using(LEDGER_ALIAS).select_for_update().get(pk=row.account_id)
            BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=row.account_id).update(
                reserved_micro=F("reserved_micro") - row.reserved_micro)
            row.status, row.observed_micro = BudgetReservation.FINALIZED, 0
            row.input_tokens, row.output_tokens = 0, 0
            row.outcome = (RELEASE_PREFIX + reason)[:40]
            row.settled_at = timezone.now()
            row.save(using=LEDGER_ALIAS, update_fields=["status", "observed_micro", "input_tokens", "output_tokens", "outcome", "settled_at"])
        return RELEASED
    except Exception:
        _logger.warning("ai_ledger_release_failed reservation=%s", reservation.id)
        return None
