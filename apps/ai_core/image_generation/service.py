"""Durable DB-backed image queue. Redis only signals wake-up; DB is truth."""
from __future__ import annotations

import hashlib
import logging
import math
import os
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, transaction
from django.db.models.functions import Now
from django.utils import timezone

from apps.ai_core.models import AIImageDailyQuota, AIImageJob
from .policy import (
    SIZES, actor_allowed, enabled, paid_provider_enabled, paid_worker_enabled, worker_enabled,
    prepaid_only_requested, min_interval_seconds, max_active_jobs_per_user, max_active_jobs_global,
)
from .providers import ImageProviderError, MockImageProvider, OpenAIImageProvider
from .leases import ImageLease, StaleImageLease, recover_expired
from .storage import image_storage, store_image


_logger = logging.getLogger(__name__)


class ImageQueueError(Exception):
    def __init__(self, message, *, code="invalid_request", retry_after=None):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


def _limit(name, ceiling):
    value = getattr(settings, name, 0)
    if type(value) is not int or not 1 <= value <= ceiling:
        raise ImageQueueError("invalid image quota", code="service_misconfigured")
    return value


def image_ledger_daily_limit():
    """Independent account-wide reservation count; unset keeps legacy limit."""
    from apps.ai_ledger.service import StagingDailyLimit

    if prepaid_only_requested():
        if not (paid_provider_enabled() or paid_worker_enabled()):
            raise ImageQueueError("prepaid-only image capability not authorized")
        return None
    count = getattr(settings, "VORNEQ_AI_IMAGE_LEDGER_DAILY_MAX_REQUESTS", None)
    if count is None:
        count = getattr(settings, "VORNEQ_AI_IMAGE_DAILY_MAX_REQUESTS", 0)
    if type(count) is not int or not 1 <= count <= 50:
        raise ImageQueueError("invalid image ledger daily request cap")
    return StagingDailyLimit(
        max_requests=count,
        cap_micro=_limit("VORNEQ_AI_IMAGE_DAILY_CAP_MICROUSD", 2_000_000_000),
    )


def submit_image_job(user, *, request_id: uuid.UUID, prompt: str, size: str):
    if not actor_allowed(user):
        raise PermissionError("image capability disabled or unauthorized")
    if type(request_id) is not uuid.UUID or request_id.version != 4:
        raise ImageQueueError("invalid request id", code="invalid_request_id")
    if not isinstance(prompt, str) or not 4 <= len(prompt) <= 2000:
        raise ImageQueueError("invalid prompt", code="invalid_prompt")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in prompt):
        raise ImageQueueError("invalid prompt", code="invalid_prompt")
    if not isinstance(size, str) or size not in SIZES:
        raise ImageQueueError("invalid image size", code="unsupported_size")
    provider = getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "")
    model = getattr(settings, "VORNEQ_AI_IMAGE_MODEL", "")
    if provider == "openai" and not paid_provider_enabled():
        raise PermissionError("paid image capability disabled")
    if provider == "mock":
        model = "mock"
    if provider not in ("mock", "openai"):
        raise PermissionError("image provider disabled")
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    day = datetime.now(dt_timezone.utc).date()
    first = datetime.combine(day, datetime.min.time(), tzinfo=dt_timezone.utc)
    with transaction.atomic():
        # Stable admission lock across UTC quota rows. Never change its IDs.
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [0x564F, 0x51454E])
        # One global row lock serializes requests and quota accounting among actors.
        quota, _ = AIImageDailyQuota.objects.get_or_create(day_utc=day)
        quota = AIImageDailyQuota.objects.select_for_update().get(pk=quota.pk)
        existing = AIImageJob.objects.filter(pk=request_id).first()
        if existing:
            if (existing.owner_id != user.pk or existing.prompt_digest != digest
                    or existing.image_size != size):
                raise ImageQueueError("request id conflict", code="request_id_conflict")
            return existing, False
        if not (provider == "openai" and prepaid_only_requested()):
            if quota.submitted >= _limit("VORNEQ_AI_IMAGE_GLOBAL_DAILY_MAX_REQUESTS", 500):
                raise ImageQueueError("global image daily cap", code="global_daily_cap",
                                      retry_after=max(1, math.ceil((first + timedelta(days=1) - timezone.now()).total_seconds())))
            today_count = AIImageJob.objects.filter(owner=user, created_at__gte=first).count()
            if today_count >= _limit("VORNEQ_AI_IMAGE_DAILY_MAX_REQUESTS", 50):
                raise ImageQueueError("user image daily cap", code="user_daily_cap",
                                      retry_after=max(1, math.ceil((first + timedelta(days=1) - timezone.now()).total_seconds())))
        active = AIImageJob.objects.filter(status__in=(
            AIImageJob.STATUS_QUEUED, AIImageJob.STATUS_RUNNING,
        ))
        if active.count() >= max_active_jobs_global():
            raise ImageQueueError("global image queue full", code="global_active_queue_full", retry_after=30)
        if active.filter(owner=user).count() >= max_active_jobs_per_user():
            raise ImageQueueError("image queue full", code="active_queue_full", retry_after=30)
        interval = min_interval_seconds()
        if interval:
            now = timezone.now()
            window = timedelta(seconds=interval)
            newest = (AIImageJob.objects.filter(owner=user, created_at__gte=now-window)
                      .order_by("-created_at").values_list("created_at", flat=True).first())
            if newest is not None:
                wait = math.ceil((newest + window - now).total_seconds())
                raise ImageQueueError("image request rate limit", code="rate_limited",
                                      retry_after=max(1, min(interval, wait)))
        job = AIImageJob.objects.create(
            pk=request_id, owner=user, prompt=prompt, prompt_digest=digest,
            model_id=model, image_size=size, provider=provider,
        )
        quota.submitted += 1
        quota.save(update_fields=["submitted"])
    # A Redis cache notification is advisory; worker always polls PostgreSQL.
    try:
        cache.set("vorneq:image-queue:wakeup", "1", timeout=30)
    except Exception:
        pass
    return job, True


def serialize_job(job):
    """Never expose original prompts, secrets, raw errors, or storage object keys."""
    result = {
        "id": str(job.pk),
        "status": job.status,
        "model": job.model_id,
        "size": job.image_size,
        "label": "AI-generated (mock preview)" if job.is_mock else "AI-generated",
        "mock": bool(job.is_mock),
        "created_at": job.created_at.isoformat(),
        "error_code": job.error_code or None,
    }
    if job.status == job.STATUS_COMPLETED and job.storage_key:
        result["image_url"] = image_storage().url(job.storage_key)
    return result


def _paid_gate(paid_worker):
    """Re-evaluated before reserving and again just before the provider call."""
    return paid_worker_enabled() if paid_worker else paid_provider_enabled()


def _resolve_image_provider(job, provider_id, *, ledger_bound, feature_enabled):
    """V7-01 Gateway-Auflösung vor dem Provider; nie nach einem Aufruf.

    Eine Ablehnung ist nachweislich "nicht gesendet": eine bestehende
    Reservierung wird über den normalen Fehlerpfad freigegeben.
    """
    from apps.ai_core.provider_registry import Capability, RegistryError
    from apps.ai_core.provider_resolution import resolve
    try:
        return resolve(Capability.IMAGE_GENERATION, actor=job.owner_id,
                       environment=getattr(settings, "VORNEQ_ENV", ""), model_id=job.model_id,
                       provider_id=provider_id, ledger_bound=ledger_bound,
                       feature_enabled=feature_enabled)
    except RegistryError as exc:
        raise ImageProviderError("provider resolution refused", code=exc.code,
                                 request_sent=False) from None


def _job_actor_allowed(job, *, worker):
    """Fetch only authorization fields, freshly at every gate; never password."""
    user = get_user_model().objects.only("pk", "is_active").filter(pk=job.owner_id).first()
    return user is not None and actor_allowed(user, worker=worker)


def process_next_image_job():
    """Run exactly one job. A claimed/uncertain job is NEVER auto-retried."""
    # No broad queue fallback on the dedicated paid Worker.
    from . import worker_preflight, qualification_scope
    dedicated = worker_preflight.dedicated_service()
    if dedicated and worker_preflight.release_hold_active():
        return None
    mock_worker = worker_enabled()
    paid_worker = not mock_worker and paid_worker_enabled()
    scope = None
    if dedicated and getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "") == "openai":
        if not paid_worker:
            return None
        scope = qualification_scope.load_scope()
        if scope is None or qualification_scope.consumed(scope):
            return None
    worker_mode = mock_worker or paid_worker
    feature_on = bool(enabled() or worker_mode)
    if not feature_on:
        return None
    # Recovery never claims expired jobs or writes the Ledger. Respect worker mode.
    if scope is None:
        recover_expired(provider="mock" if mock_worker else "openai" if paid_worker else None)
    with transaction.atomic():
        qs = AIImageJob.objects.filter(
            status=AIImageJob.STATUS_QUEUED, attempts=0, fencing_token=0,
            reservation_id__isnull=True, dispatch_intent_at__isnull=True,
            ledger_state=AIImageJob.LEDGER_NONE,
        ).order_by("created_at", "pk")
        # A mock-only Worker MUST NOT claim paid provider jobs.
        if mock_worker:
            qs = qs.filter(provider="mock")
        elif paid_worker:
            # A paid Worker only claims paid jobs; it never processes mock work.
            qs = qs.filter(provider="openai")
        if scope is not None:
            qs = qs.filter(pk=scope.job_id, owner_id=scope.actor_id,
                           prompt_digest=scope.prompt_sha256, model_id=scope.model_id,
                           image_size=scope.size, provider="openai")
        if connection.features.has_select_for_update_skip_locked:
            qs = qs.select_for_update(skip_locked=True)
        elif connection.features.has_select_for_update:
            qs = qs.select_for_update()
        job = qs.first()
        if job is None:
            return None
        # WP-01A cutover barrier, evaluated inside the claim transaction (after
        # the candidate row is locked): never claim while a job is still RUNNING
        # under the pre-lease protocol (fencing_token=0). The per-poll check in
        # run_image_jobs only reports the IDLE reason; this one is binding.
        if AIImageJob.objects.filter(status=AIImageJob.STATUS_RUNNING, fencing_token=0).exists():
            return None
        if scope is not None and (not scope.matches(job)
                                  or not _job_actor_allowed(job, worker=True)
                                  or not qualification_scope.consume(scope)):
            return None
        if not _job_actor_allowed(job, worker=worker_mode):
            job.status = AIImageJob.STATUS_FAILED
            job.error_code = "authorization_revoked"
            job.prompt = ""
            job.finished_at = timezone.now()
            job.save(update_fields=["status", "error_code", "prompt", "finished_at", "updated_at"])
            return job.pk
        lease = ImageLease.claim(job)
        job_id = job.pk
    def current_paid_gate():
        return _paid_gate(paid_worker) and (
            scope is None or qualification_scope.still_valid(scope, job)
        )

    reservation = None
    reservation_intent = None
    settlement_attempted = False
    safety_id = None
    J = AIImageJob
    try:
        with lease.keepalive():
            try:
                # Storage must exist before any model/ledger work.
                lease.require_current()
                image_storage()
                if job.provider == "openai":
                    from apps.ai_ledger.service import reserve_with_config, reserve_prepaid_image, settle
                    from .policy import image_ledger_config, max_request_micro, safety_identifier
                    if (not current_paid_gate() or not _job_actor_allowed(job, worker=worker_mode)
                            or job.model_id != getattr(settings, "VORNEQ_AI_IMAGE_MODEL", "")):
                        raise ImageQueueError("paid provider disabled")
                    per_request_cap = max_request_micro()
                    safety_id = safety_identifier(job.owner_id)
                    if per_request_cap is None or safety_id is None:
                        raise ImageQueueError("paid provider controls unavailable")
                    daily = image_ledger_daily_limit()
                    config = image_ledger_config()
                    # Persist correlation BEFORE crossing the separate DB boundary.
                    reservation_intent = uuid.uuid4()
                    lease.write(reservation_id=reservation_intent, ledger_state=J.LEDGER_RESERVING)
                    kwargs = dict(
                        service_id=os.environ.get("RENDER_SERVICE_ID", ""),
                        git_sha=os.environ.get("RENDER_GIT_COMMIT", ""),
                        actor_id=job.owner_id, model=job.model_id,
                        input_bytes=len(job.prompt.encode("utf-8")),
                        max_output_tokens=getattr(settings, "VORNEQ_AI_IMAGE_OUTPUT_TOKENS_BOUND", 0),
                        reservation_id=reservation_intent,
                    )
                    with lease.lock_current():
                        if daily is None:
                            candidate = reserve_prepaid_image(config, **kwargs)
                        else:
                            candidate = reserve_with_config(config, environment="staging", staging_daily=daily, **kwargs)
                        if candidate.id != reservation_intent:
                            raise ImageQueueError("reservation correlation mismatch")
                        reservation = candidate
                        lease.write(ledger_state=J.LEDGER_RESERVED)
                    if reservation.amount_micro > per_request_cap:
                        raise ImageProviderError("request over cost ceiling",
                                                 code="cost_ceiling_exceeded", request_sent=False)
                    if not current_paid_gate() or not _job_actor_allowed(job, worker=worker_mode):
                        raise ImageProviderError("paid provider gate closed", code="paid_disabled",
                                                 request_sent=False)
                    from apps.ai_ledger.service import reservation_still_open
                    if not reservation_still_open(reservation):
                        raise ImageProviderError("ledger stopped before call", code="ledger_stopped",
                                                 request_sent=False)
                    _resolve_image_provider(job, "openai-image", ledger_bound=True, feature_enabled=feature_on)
                    provider = OpenAIImageProvider()
                else:
                    _resolve_image_provider(job, "mock-image", ledger_bound=None, feature_enabled=feature_on)
                    provider = MockImageProvider()
                # Persist intent before an external operation. No automatic replay.
                lease.write(dispatch_intent_at=Now())
                lease.require_current()
                if reservation is not None:
                    from apps.ai_ledger.call_authorization import authorized_paid_call
                    def before_dispatch():
                        # Moderation is a separate blocking request. Recheck just
                        # before the irreversible image request as well.
                        lease.require_current()
                        if not current_paid_gate() or not _job_actor_allowed(job, worker=worker_mode):
                            raise ImageProviderError("paid provider gate closed", code="paid_disabled",
                                                     request_sent=False)
                        if not reservation_still_open(reservation):
                            raise ImageProviderError("ledger stopped before call", code="ledger_stopped",
                                                     request_sent=False)
                        lease.require_current()

                    with authorized_paid_call(reservation, kind="image"):
                        output = provider.generate(prompt=job.prompt, model=job.model_id, size=job.image_size,
                                                   safety_identifier=safety_id, before_dispatch=before_dispatch)
                else:
                    output = provider.generate(prompt=job.prompt, model=job.model_id, size=job.image_size,
                                               safety_identifier=safety_id)
                lease.require_current()
                key, digest = store_image(job=job, content=output.content)
                # Private storage evidence is retained even if settlement is ambiguous.
                lease.write(storage_key=key, image_digest=digest, is_mock=output.is_mock)
                if reservation is not None:
                    usage = None
                    if type(output.input_tokens) is int and type(output.output_tokens) is int:
                        usage = (output.input_tokens, output.output_tokens)
                    settlement_attempted = True
                    with lease.lock_current():
                        ledger_state = settle(reservation, usage=usage, outcome="image_generated")
                        state = (J.LEDGER_FINALIZED if ledger_state == "finalized" else
                                 J.LEDGER_UNCERTAIN if ledger_state == "uncertain" else J.LEDGER_UNACKNOWLEDGED)
                        bound = getattr(settings, "VORNEQ_AI_IMAGE_OUTPUT_TOKENS_BOUND", 0)
                        over_bound = usage is not None and usage[1] > bound
                        if ledger_state != "finalized" or over_bound:
                            lease.finish(
                                J.STATUS_UNCERTAIN, ledger_state=state, storage_key=key,
                                image_digest=digest, is_mock=output.is_mock,
                                error_code=("usage_exceeded_bound" if ledger_state == "finalized"
                                            else "ledger_settlement_unconfirmed"),
                            )
                            return job_id
                        lease.finish(J.STATUS_COMPLETED, ledger_state=state, storage_key=key,
                                     image_digest=digest, is_mock=output.is_mock)
                else:
                    lease.finish(J.STATUS_COMPLETED, storage_key=key,
                                 image_digest=digest, is_mock=output.is_mock)
            except StaleImageLease:
                raise
            except ImageProviderError as exc:
                _finish_after_provider_error(lease, reservation, exc,
                                             settlement_attempted=settlement_attempted,
                                             reservation_intent=reservation_intent)
            except Exception as exc:
                # Distinguish proven transactional refusals from lost commit ACKs.
                from apps.ai_core.engine.budget import BudgetExceeded
                from apps.ai_ledger.service import (
                    BudgetExhausted, EmergencyStop, LedgerUnavailable, StagingDailyCapReached,
                )
                refused = reservation is None and isinstance(exc, BudgetExceeded)
                error_code = "ledger_refused" if refused else "provider_or_storage_unavailable"
                if refused:
                    reason = ("daily_cap" if isinstance(exc, StagingDailyCapReached) else
                              "emergency_stop" if isinstance(exc, EmergencyStop) else
                              "allowance" if isinstance(exc, BudgetExhausted) else
                              "identity_or_unavailable" if isinstance(exc, LedgerUnavailable) else
                              "other_budget_refusal")
                    _logger.warning("image_ledger_reservation_refused reason=%s", reason)
                definite = isinstance(exc, (StagingDailyCapReached, EmergencyStop, BudgetExhausted))
                if reservation is None and (reservation_intent is None or definite):
                    lease.finish(J.STATUS_FAILED, error_code=error_code,
                                 ledger_state=J.LEDGER_REFUSED if reservation_intent else J.LEDGER_NONE)
                else:
                    state = J.LEDGER_UNACKNOWLEDGED
                    with lease.lock_current():
                        if reservation is not None and not settlement_attempted:
                            from apps.ai_ledger.service import settle
                            try:
                                result = settle(reservation, usage=None, outcome="image_uncertain")
                            except Exception:
                                result = None
                            if result == "uncertain":
                                state = J.LEDGER_UNCERTAIN
                        lease.finish(J.STATUS_UNCERTAIN, ledger_state=state, error_code=error_code)
    except StaleImageLease:
        # The reaper (or later reconciliation) owns the outcome. Never replay.
        _logger.warning("image_worker_stale_lease")
        return None
    return job_id


def _finish_after_provider_error(lease, reservation, exc, *, settlement_attempted,
                                 reservation_intent):
    """Release ONLY provably-unsent paid requests; everything else stays UNCERTAIN."""
    J = AIImageJob
    code = getattr(exc, "code", "provider_error") or "provider_error"
    status, state = J.STATUS_FAILED, J.LEDGER_NONE
    with lease.lock_current():
        if reservation is not None and not settlement_attempted:
            from apps.ai_ledger.service import RELEASED, release, settle
            if exc.request_sent is False:
                try:
                    released = release(reservation, reason=code[:30])
                except Exception:
                    released = None
                if released == RELEASED:
                    state = J.LEDGER_RELEASED
                else:
                    status, state, code = J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED, "ledger_release_unconfirmed"
            else:
                try:
                    result = settle(reservation, usage=None, outcome=("uncertain:" + code)[:40])
                except Exception:
                    result = None
                status = J.STATUS_UNCERTAIN
                state = J.LEDGER_UNCERTAIN if result == "uncertain" else J.LEDGER_UNACKNOWLEDGED
        elif reservation_intent is not None:
            status, state = J.STATUS_UNCERTAIN, J.LEDGER_UNACKNOWLEDGED
        lease.finish(status, ledger_state=state, error_code=code[:40])

