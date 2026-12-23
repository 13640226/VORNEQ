"""Global AI V1 endpoint. Default OFF; development or authorized staging only.

All Phase B controls are kept (environment, hosted-runtime guard, staging trial
identity/SHA/service pins, authentication, staging actor allowlist, CSRF,
strict JSON). Global AI adds its own feature flag and its own quota.
"""
import json
import os
import logging

from django.conf import settings
from django.http import Http404, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from apps.ai_core.engine.budget import BudgetExceeded
from apps.ai_core.error_contracts import CONTEXT_LIMIT_EXCEEDED, budget_reason, input_too_large
from apps.ai_core.memory_payload import has_history
from apps.ai_core import sources_first
from apps.ai_core.general_knowledge_policy import general_knowledge_candidate
from apps.ai_core.model_limits import ANSWER_CHARS_PER_TOKEN, MAX_VALIDATED_ANSWER_CHARS, policy_output_tokens
from apps.ai_core.engine.citation import (
    EvidenceRejected, GeneratedAnswerRejected, CitationIdentityRejected,
    CitationDigestRejected, CitationQuoteRejected,
)
from apps.ai_core.engine.global_grounded import GLOBAL_INSTRUCTIONS, HISTORY_INSTRUCTIONS, GlobalUnsupported, UnsupportedNumericClaim, ask_global
from apps.ai_core.engine.sectioned import UnsupportedSectionNumber
from apps.ai_core.engine.grounded import PhaseBDisabled
from apps.ai_core.gateway import InputError, InputTooLarge, validate
from apps.ai_core.chat_input_budget import global_budget
from apps.ai_core.global_budget import reserve_global_request
from apps.ai_core.global_router import UNSUPPORTED, route_question
from apps.ai_core.sanitization import UnsafePrompt
from apps.ai_core.providers.exceptions import (GatewayError, ProviderContextLimited,
                                               ProviderInvalidResponse, ProviderOutputLimited,
                                               ProviderTimeout)
from apps.ai_core.chat_output_budget import configured_output_budget
from apps.ai_core.providers.openai_responses import OpenAIResponsesProvider
from apps.ai_core import response_engine_v3
from apps.ai_core.paid_provider import paid_text_provider, require_paid_text_ledger
from apps.ai_ledger.service import ledger_enabled
from apps.ai_core.production_policy import production_actor_allowed, production_enabled
from apps.ai_core.staging_policy import actor_allowed, hosted_runtime, trial_enabled
from apps.ai_core.retrieval_registry import default_retriever
from apps.ai_core.web_retrieval import RetrievalError, RetrievalTimeout
from apps.ai_core import request_recovery

_log = logging.getLogger(__name__)


_SAFE_REJECTION_CODES = {
    GeneratedAnswerRejected: "invalid_generated_output",
    CitationIdentityRejected: "citation_identity_rejected",
    CitationDigestRejected: "citation_digest_mismatch",
    CitationQuoteRejected: "citation_quote_mismatch",
    UnsupportedNumericClaim: "unsupported_numeric_claim",
    UnsupportedSectionNumber: "section_numeric_claim",
}


def _evidence_rejection_code(error):
    """Return only a fixed operational enum; never inspect/log exception details."""
    return _SAFE_REJECTION_CODES.get(type(error), "evidence_rejected")


def _respond(data, *, status=200, request=None, request_id=None):
    if request_id is not None and request is not None:
        try:
            request_recovery.finish(request, request_id, http_status=status, response=data)
        except (request_recovery.RecoveryUnavailable, request_recovery.RecoveryNotFound):
            # The guard remains (or the Redis connection is down). Never try the model again.
            _log.warning("ai_chat_recovery_result_unavailable")
    reply = JsonResponse(data, status=status)
    reply["Cache-Control"] = "private, no-store"
    return reply


@never_cache
@require_GET
def recovery_status_view(request):
    if not request_recovery.enabled() or not global_ai_available():
        raise Http404("Recovery disabled")
    if settings.VORNEQ_ENV == "production":
        allowed = production_actor_allowed(request.user)
    elif settings.VORNEQ_ENV == "staging":
        allowed = actor_allowed(request.user)
    else:
        allowed = False
    if not allowed:
        raise Http404("Request unavailable")
    try:
        state = request_recovery.status(request, request.GET.get("request_id", ""))
    except request_recovery.RecoveryInvalid:
        return _respond({"error": "invalid_request_id"}, status=400)
    except request_recovery.RecoveryNotFound:
        return _respond({"error": "not_found"}, status=404)
    except request_recovery.RecoveryUnavailable:
        return _respond({"error": "recovery_unavailable"}, status=503)
    return _respond(state)


STAGING_BRIEF_INSTRUCTIONS = (
    "Third-party public excerpts are not VORNEQ claims. Never add numbers, dates or "
    "facts absent from cited excerpts. Preserve uncertainty and disagreements; "
    "keep source titles unchanged."
)


def _output_cap_for_environment(environment):
    """Bound hosted responses at 2048 tokens; keep development capped at 512."""
    return 2048 if environment in ("staging", "production") else 512


def _compact_sources_for_environment(environment):
    """Omit non-model source metadata on hosted runtimes; validation retains full evidence."""
    return environment in ("staging", "production")


def _provider_timeout_for_environment(environment):
    """Bound hosted provider latency below the 100-second Gunicorn worker limit.

    Both Staging and Production allow 60 seconds for a single provider call;
    remaining headroom covers retrieval, Ledger and recovery writes.
    No retry, authorization, citation or budget policy changes.
    """
    return 60 if environment in ("staging", "production") else 15


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def global_ai_available():
    """Cheap, side-effect-free availability check (no search, no model)."""
    if getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False):
        return False
    if settings.VORNEQ_ENV == "production":
        return production_enabled()
    if not getattr(settings, "VORNEQ_GLOBAL_AI_ENABLED", False):
        return False
    if not getattr(settings, "VORNEQ_AI_PHASE_B_ENABLED", False):
        return False
    if settings.VORNEQ_ENV == "staging":
        return trial_enabled()
    return settings.VORNEQ_ENV == "development" and not hosted_runtime()


@never_cache
@csrf_protect
@require_POST
def ask_global_view(request):
    if not global_ai_available():
        raise Http404("Global AI disabled")
    if not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    if settings.VORNEQ_ENV == "staging" and not actor_allowed(request.user):
        return JsonResponse({"error": "forbidden"}, status=403)
    if settings.VORNEQ_ENV == "production" and not production_actor_allowed(request.user):
        return JsonResponse({"error": "forbidden"}, status=403)
    if request.content_type != "application/json":
        return JsonResponse({"error": "json_only"}, status=415)
    try:
        length = int(request.META.get("CONTENT_LENGTH", "0") or "0")
        budget = global_budget()
        if length < 0 or length > budget.body_bytes:
            # Vor dem Lesen des Bodys ablehnen (keine teure Verarbeitung großer Eingaben).
            return JsonResponse(input_too_large("request_too_large", limit_bytes=budget.body_bytes), status=413)
        if len(request.body) > budget.body_bytes:
            return JsonResponse(input_too_large("request_too_large", limit_bytes=budget.body_bytes), status=413)
        body = json.loads(request.body, object_pairs_hook=_strict_object)
        if not isinstance(body, dict) or set(body) - {"question", "language"}:
            return JsonResponse({"error": "invalid_fields"}, status=400)
        question, language = validate(body.get("question"), body.get("language", "fa"), input_budget=budget)
    except InputTooLarge:
        return JsonResponse(input_too_large("invalid_input", limit_chars=budget.question_chars,
                                               limit_utf8_bytes=budget.question_utf8_bytes), status=400)
    except (ValueError, TypeError, UnicodeDecodeError, InputError):
        return JsonResponse({"error": "invalid_input"}, status=400)
    # Bind the request ID before routing, including deterministic cost-free 422s,
    # so Refresh can recover even a rejected request without a ghost status.
    request_id = None
    if request_recovery.enabled():
        request_id = request.headers.get("X-VQ-Request-ID", "")
        try:
            prior = request_recovery.claim(request, request_id, question=question, language=language)
        except request_recovery.RecoveryInvalid:
            return _respond({"error": "invalid_request_id"}, status=400)
        except request_recovery.RecoveryNotFound:
            return _respond({"error": "not_found"}, status=404)
        except request_recovery.RecoveryConflict:
            return _respond({"error": "request_id_conflict"}, status=409)
        except request_recovery.RecoveryUnavailable:
            return _respond({"error": "recovery_unavailable"}, status=503)
        if prior["status"] in ("completed", "failed"):
            return _respond(prior["response"], status=prior["http_status"])
        if prior["status"] != "claimed":
            return _respond({"status": prior["status"], "request_id": request_id},
                            status=202 if prior["status"] == "running" else 409)
    data, status, _meta = run_global_pipeline(request, question, language)
    return _respond(data, status=status, request=request, request_id=request_id)


def _instructions_for(environment, with_history):
    base = STAGING_BRIEF_INSTRUCTIONS if environment == "staging" else GLOBAL_INSTRUCTIONS
    return (base + " " + HISTORY_INSTRUCTIONS) if with_history else base


def prepare_paid_text(request, prior_turns=()):
    """HTTP-Variante: Akteur ist der angemeldete Nutzer der Anfrage."""
    pinned = getattr(request, "_vq_selected_model", "")
    if pinned:
        return prepare_paid_text_for_actor(request.user, prior_turns, expected_model=pinned)
    return prepare_paid_text_for_actor(request.user, prior_turns)


def prepare_paid_text_for_actor(actor, prior_turns=(), *, expected_model=""):
    """Gemeinsame Vorbereitung jedes bezahlten Text-Aufrufs (Pipeline und V7-03-Stream).

    Reihenfolge unverändert: Ledger-Pflicht/Not-Aus -> Quote -> Ausgabe-Policy ->
    einziger zulässiger Provider über ``paid_text_provider`` (gehostet: BudgetedProvider).
    Ausnahmen (BudgetExceeded, GatewayError) gehen unverändert an den Aufrufer.
    """
    model_name = os.environ.get("VORNEQ_AI_PHASE_B_MODEL", "")
    if expected_model:
        from apps.ai_core.model_selection import require_dispatch_model
        require_dispatch_model(actor, expected_model, model_name)
    shared_budget = require_paid_text_ledger(ledger_check=ledger_enabled)
    reserve_global_request(actor.pk, burst_only=shared_budget)
    stage2 = response_engine_v3.stage2_enabled(settings)
    output_budget = configured_output_budget() if stage2 else None
    # V7-02.1 (COR-08): Ohne Stage 2 (u. a. Production) galt bisher immer der
    # feste Deckel 2048 Tokens / 1000 Zeichen, unabhängig von ModelLimits.
    # Mit vollständiger Policy (Production: exaktes Opt-in + Ledger + Recovery)
    # gilt jetzt deren Ausgabegrenze; der Ledger reserviert genau diesen Wert.
    policy_output = None if stage2 else policy_output_tokens(model_name)
    answer_chars = (min(MAX_VALIDATED_ANSWER_CHARS, ANSWER_CHARS_PER_TOKEN * policy_output)
                    if policy_output else response_engine_v3.answer_limit(settings))
    provider = paid_text_provider(
        actor_id=actor.pk,
        provider_class=OpenAIResponsesProvider,
        ledger_check=ledger_enabled,
        model=model_name,
        timeout_s=_provider_timeout_for_environment(settings.VORNEQ_ENV),
        max_output_tokens=(output_budget.output_tokens if output_budget else
                           response_engine_v3.output_tokens(settings) if stage2
                           else policy_output or _output_cap_for_environment(settings.VORNEQ_ENV)),
        extra_instructions=_instructions_for(settings.VORNEQ_ENV, has_history(prior_turns)),
        compact_sources=_compact_sources_for_environment(settings.VORNEQ_ENV),
        response_v3_enabled=response_engine_v3.enabled(settings),
        response_stage2_enabled=stage2,
    )
    return shared_budget, provider, stage2, output_budget, answer_chars


def request_retriever(stage2):
    rlimit, elimit = response_engine_v3.retrieval_limits(settings)
    return default_retriever(max_results=rlimit, max_excerpt=elimit, exchars=1500) if stage2 else default_retriever()


def run_global_pipeline(request, question, language, *, prior_turns=(), search_question=None,
                        prepared=None, found=None):
    """Shared Global AI pipeline after authentication, validation and recovery claim.

    Returns ``(json_body, http_status, meta)``; the caller persists/finishes.
    ``meta`` carries the ledger-wrapped provider (if any) and the model name.
    ``prepared``/``found``: the stream view already passed the ledger gates and found
    sources for this request (CHAT-SOURCES-01); neither step may run twice.
    """
    meta = {"budgeted": None, "model": ""}
    # Unsupported input is rejected before quota, retrieval, or provider work.
    if route_question(question, language).kind == UNSUPPORTED:
        return {"error": "UNSUPPORTED_QUESTION"}, 422, meta
    # V4-01: NO PAID AI CALL WITHOUT VALID LEDGER AUTHORIZATION. On every hosted
    # runtime (staging AND production) the shared prepaid ledger is mandatory and
    # checked BEFORE quota, retrieval or provider work. Staging "unmetered" or
    # "unlimited" flags only relax application counters; the ledger additionally
    # enforces its own staging daily ceiling inside the locked reservation
    # transaction (apps.ai_ledger.service.reserve). Local development (never on a
    # hosted runtime) keeps the cache-based counters and no ledger.
    try:
        shared_budget, provider, stage2, output_budget, answer_chars = (
            prepared or prepare_paid_text(request, prior_turns))
        if shared_budget:
            meta["budgeted"] = provider
        meta["model"] = getattr(provider, "model", "") or getattr(getattr(provider, "inner", None), "model", "")
        if found is None and general_knowledge_candidate(question, language):
            found = sources_first.find(question, route_question(question, language).language,
                                       retriever_factory=lambda: request_retriever(stage2), stage2=stage2,
                                       has_history=has_history(prior_turns), search_question=search_question)
        retriever = None if found is not None else request_retriever(stage2)
        response = ask_global(question, language, actor=request.user, provider=provider,
                              retriever=retriever, enabled=True, prior_turns=prior_turns,
                              search_question=search_question, stage2=stage2,
                              max_answer_chars=answer_chars,
                              **({"output_budget": output_budget} if output_budget else {}),
                              **({"found": found} if found is not None else {}))
    except BudgetExceeded as exc:
        return {"error": "rate_limited", "reason": budget_reason(exc)}, 429, meta
    except (GlobalUnsupported, UnsafePrompt):
        return {"error": "UNSUPPORTED_QUESTION"}, 422, meta
    except (EvidenceRejected, PhaseBDisabled) as exc:
        reason_code = _evidence_rejection_code(exc)
        # Only a fixed enum, never raw prompt, response, citation or exception text.
        _log.warning("ai_evidence_rejected reason_code=%s", reason_code)
        return {"error": "INSUFFICIENT_EVIDENCE", "reason_code": reason_code}, 422, meta
    except RetrievalTimeout:
        return {"error": "search_timeout"}, 504, meta
    except RetrievalError:
        return {"error": "search_unavailable"}, 503, meta
    except ProviderTimeout:
        return {"error": "provider_timeout"}, 504, meta
    except ProviderOutputLimited:
        return {"error": "output_limit_reached"}, 503, meta
    except ProviderContextLimited:
        return {"error": "context_limit_reached", "reason": CONTEXT_LIMIT_EXCEEDED}, 413, meta
    except ProviderInvalidResponse:
        # HTTP 200 from the provider is not proof of a usable structured answer.
        # Fixed code only: do not log or return raw provider content.
        _log.warning("ai_provider_response_rejected reason_code=invalid_provider_response")
        return {"error": "provider_unavailable", "reason_code": "invalid_provider_response"}, 503, meta
    except GatewayError:
        return {"error": "provider_unavailable"}, 503, meta
    return response, 200, meta
