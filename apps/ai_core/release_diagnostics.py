"""Operator-only, observational diagnostics. Never authorizes a request.

Only explicit verify=True may contact GitHub's deployment evidence API.
No provider, database queries, cache writes, or arbitrary values in output.
"""
import os

from django.conf import settings

from apps.ai_core import deploy_authorization as proof
from apps.ai_core import production_policy, staging_policy, request_recovery
from apps.ai_core.image_generation import policy as image
from apps.ai_core.provider_resolution import Capability, legacy_model_matches
from apps.ai_ledger.service import ledger_enabled


def _flag(name):
    return bool(getattr(settings, name, False))


def _matches(pattern, value):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def _official_reason(environment, verify):
    token = os.environ.get("VORNEQ_AI_DEPLOY_READ_TOKEN", "")
    if not token:
        return "DEPLOY_READ_TOKEN_MISSING"
    if not verify:
        return "NOT_VERIFIED"
    try:
        return proof._deployment_reason(
            environment, os.environ.get("RENDER_GIT_COMMIT", ""), token
        )
    except proof.DeploymentDrift:
        return "DEPLOYMENT_SHA_OR_ENVIRONMENT_DRIFT"
    except Exception:
        return "DEPLOYMENT_EVIDENCE_UNAVAILABLE"


def verify_network(official):
    """True only for the explicit verify=True path (official is then a real evidence reader)."""
    return getattr(official, "network", False) is True


def _release_reason(environment, pin, follow, official, trust=False):
    live = os.environ.get("RENDER_GIT_COMMIT", "")
    if trust:
        if not proof.render_deployment_identity_ok(environment):
            return "INVALID_RELEASE_IDENTITY"
        # GitHub proof (tested main commit) only when the caller allows network reads.
        return proof.tested_main_commit(live) if official is not None and verify_network(official) else "NOT_VERIFIED"
    if not follow:
        return "VERIFIED" if _matches(proof.SHA, pin) and pin == live else "LEGACY_SHA_MISMATCH"
    if (settings.VORNEQ_ENV != environment or settings.DEBUG is not False
            or os.environ.get("RENDER_SERVICE_ID") != proof.SERVICES[environment]
            or not _matches(proof.SHA, live)):
        return "INVALID_RELEASE_IDENTITY"
    return official()


def _result(checks, release=None):
    reasons = [reason for ok, reason in checks if not ok]
    if release not in (None, "VERIFIED"):
        reasons.append(release)
    return {
        "status": ("BLOCKED" if any(r != "NOT_VERIFIED" for r in reasons)
                   else "NOT_VERIFIED" if reasons else "CONFIGURATION_READY"),
        "reasons": reasons,
        "release_evidence": release if release is not None else "NOT_APPLICABLE",
        "actor_access": "NOT_VERIFIED",
        "provider_delivery": "NOT_VERIFIED",
    }


def _chat_checks(environment):
    staging = environment == "staging"
    prefix = "VORNEQ_AI_STAGING" if staging else "VORNEQ_AI_PRODUCTION"
    owner_pattern = staging_policy._OWNER_REF if staging else production_policy._OWNER_REF
    owner = getattr(settings, prefix + "_OWNER_AUTH", "")
    model = getattr(settings, prefix + "_APPROVED_MODEL", "")
    checks = [
        (not _flag("VORNEQ_AI_EMERGENCY_STOP"), "EMERGENCY_STOP_ACTIVE"),
        (settings.DEBUG is False, "DEBUG_ENABLED"),
        (os.environ.get("RENDER_SERVICE_ID") == proof.SERVICES[environment], "WRONG_SERVICE"),
        (_matches(owner_pattern, owner), "OWNER_AUTH_INVALID"),
        (isinstance(model, str) and bool(model) and len(model) <= 100
         and legacy_model_matches("openai-text", Capability.TEXT,
                                  os.environ.get("VORNEQ_AI_PHASE_B_MODEL", ""), (model,)),
         "APPROVED_MODEL_MISMATCH"),
        (bool(os.environ.get("OPENAI_API_KEY", "")), "TEXT_KEY_MISSING"),
    ]
    if staging:
        checks += [
            (_flag("VORNEQ_AI_STAGING_TRIAL_ENABLED"), "STAGING_TRIAL_DISABLED"),
            (_flag("VORNEQ_AI_CORE_ENABLED"), "AI_CORE_DISABLED"),
            (_flag("VORNEQ_AI_PHASE_B_ENABLED"), "PHASE_B_DISABLED"),
            (bool(staging_policy._ids_from_setting()), "CHAT_ALLOWLIST_INVALID"),
        ]
        if not _flag("VORNEQ_AI_STAGING_UNMETERED"):
            checks.append((staging_policy.budget_config_valid(), "STAGING_BUDGET_CONFIG_INVALID"))
    else:
        checks += [
            (_flag("VORNEQ_GLOBAL_AI_PRODUCTION_ENABLED"), "PRODUCTION_CHAT_DISABLED"),
            (request_recovery.enabled(), "PRODUCTION_RECOVERY_DISABLED"),
            (ledger_enabled(), "LEDGER_CONFIG_INVALID"),
        ]
    return checks, getattr(settings, prefix + "_AUTHORIZED_SHA", "")


def _image_checks():
    provider = getattr(settings, "VORNEQ_AI_IMAGE_PROVIDER", "")
    checks = [
        (_flag("VORNEQ_AI_IMAGE_ENABLED"), "IMAGE_DISABLED"),
        (_flag("VORNEQ_AI_IMAGE_UI_ENABLED"), "IMAGE_UI_DISABLED"),
        (not _flag("VORNEQ_AI_EMERGENCY_STOP"), "EMERGENCY_STOP_ACTIVE"),
        (settings.DEBUG is False, "DEBUG_ENABLED"),
        (os.environ.get("RENDER_SERVICE_ID") == proof.SERVICES["staging"], "WRONG_SERVICE"),
        (provider in ("mock", "openai"), "IMAGE_PROVIDER_INVALID"),
        (_matches(image._OWNER, getattr(settings, "VORNEQ_AI_IMAGE_OWNER_AUTH", "")),
         "IMAGE_OWNER_AUTH_INVALID"),
        (bool(image._ids()), "IMAGE_ALLOWLIST_INVALID"),
    ]
    if provider == "openai":
        # The existing policy helper only validates configuration; no SDK or storage call.
        try:
            paid_ready = image._paid_controls_ready()
        except Exception:
            paid_ready = False
        checks.append((paid_ready, "IMAGE_PAID_CONTROLS_NOT_READY"))
    return checks, provider


def build_report(environment, *, verify=False):
    if environment not in proof.SERVICES or settings.VORNEQ_ENV != environment:
        raise ValueError("INVALID_ENVIRONMENT")

    # Share a single fresh evidence observation across capabilities. Do not
    # touch the authorization cache; its TTL may make live observations differ.
    observed = []

    def official():
        if not observed:
            observed.append(_official_reason(environment, verify))
        return observed[0]
    official.network = verify is True

    chat_checks, chat_pin = _chat_checks(environment)
    chat_release = _release_reason(
        environment, chat_pin, getattr(settings, "VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS", False) is True, official,
        trust=proof.trusts_render_deployment(),
    )
    chat_page = _result(chat_checks, chat_release)
    global_checks = list(chat_checks)
    if environment == "staging":
        global_checks.append((_flag("VORNEQ_GLOBAL_AI_ENABLED"), "GLOBAL_AI_DISABLED"))
    if environment == "staging":
        image_checks, provider = _image_checks()
        image_release = _release_reason(
            environment, getattr(settings, "VORNEQ_AI_IMAGE_AUTHORIZED_SHA", ""),
            provider == "openai" and getattr(settings, "VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS", False) is True,
            official,
        )
        studio = _result(image_checks, image_release)
    else:
        # Production Studio is an independent read-only preview. Release
        # evidence, chat authorization and paid image policy do not grant it.
        studio = _result([
            (getattr(settings, "VORNEQ_AI_IMAGE_PRODUCTION_UI_ENABLED", False) is True,
             "PRODUCTION_IMAGE_PREVIEW_DISABLED"),
            (settings.DEBUG is False, "DEBUG_ENABLED"),
            (os.environ.get("RENDER_SERVICE_ID") == proof.SERVICES["production"], "WRONG_SERVICE"),
        ])
        studio["mode"] = "READ_ONLY_PREVIEW"

    return {
        "environment": environment,
        "evidence_mode": "FRESH_GITHUB_READ" if verify else "OFFLINE",
        "chat_page": chat_page,
        "global_chat": _result(global_checks, chat_release),
        "image_studio": studio,
        "note": "CONFIGURATION_READY is not actor authorization, worker health or paid-call permission.",
    }


# ---------------------------------------------------------------- CONFIG-01A
# Effective Chat configuration. Observational only: it reuses the runtime
# predicates above and in the gate modules, prints no values (only booleans,
# fixed codes and numeric limits) and never contacts GitHub, a provider, the
# database or the cache. A READY status is never an authorization.

ENABLED, DISABLED, BLOCKED = "ENABLED", "DISABLED", "BLOCKED"
NOT_VERIFIED, NOT_APPLICABLE = "NOT_VERIFIED", "NOT_APPLICABLE"

# Variables whose *presence* (never value) is reported as "requested".
CHAT_REQUEST_VARIABLES = (
    "VORNEQ_AI_EMERGENCY_STOP", "VORNEQ_AI_CORE_ENABLED", "VORNEQ_AI_PHASE_B_ENABLED",
    "VORNEQ_AI_PHASE_C_ENABLED", "VORNEQ_GLOBAL_AI_ENABLED", "VORNEQ_GLOBAL_AI_PRODUCTION_ENABLED",
    "VORNEQ_AI_STAGING_TRIAL_ENABLED", "VORNEQ_AI_CONVERSATIONS_ENABLED",
    "VORNEQ_AI_FEEDBACK_ENABLED", "VORNEQ_AI_CHAT_STREAMING_ENABLED",
    "VORNEQ_AI_CHAT_STREAMING_PRODUCTION_ENABLED", "VORNEQ_AI_CHAT_RECOVERY_ENABLED",
    "VORNEQ_AI_CHAT_RECOVERY_PRODUCTION_ENABLED", "VORNEQ_AI_CHAT_JOBS_ENABLED",
    "VORNEQ_AI_CHAT_JOBS_PRODUCTION_ENABLED", "VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED",
    "VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED",
    "VORNEQ_AI_CONTEXT_RETRIEVAL_ENABLED", "VORNEQ_AI_MODEL_SELECTION_ENABLED",
    "VORNEQ_AI_FILE_INTAKE_ENABLED", "VORNEQ_AI_LEDGER_ENABLED",
    "VORNEQ_AI_CHAT_INPUT_TOKEN_BUDGET", "VORNEQ_AI_CHAT_PRODUCTION_EXTENDED_INPUT",
    "VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS", "VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT",
)


def _component(configured, effective, reasons=()):
    """configured = settings value; effective = runtime predicate result."""
    if effective in (NOT_VERIFIED, NOT_APPLICABLE):
        status = effective
    elif effective is True:
        status = ENABLED
    else:
        status = BLOCKED if configured else DISABLED
    return {"configured": bool(configured), "status": status,
            "reasons": list(reasons) if status in (BLOCKED, NOT_VERIFIED) else []}


def _development_chat_reasons():
    # Mirrors views_global.global_ai_available for development; drift is detected below.
    reasons = []
    if _flag("VORNEQ_AI_EMERGENCY_STOP"):
        reasons.append("EMERGENCY_STOP_ACTIVE")
    if not _flag("VORNEQ_GLOBAL_AI_ENABLED"):
        reasons.append("GLOBAL_AI_DISABLED")
    if not _flag("VORNEQ_AI_PHASE_B_ENABLED"):
        reasons.append("PHASE_B_DISABLED")
    if staging_policy.hosted_runtime():
        reasons.append("HOSTED_RUNTIME_REFUSED")
    return reasons


def _chat_availability(environment):
    """Return (status, reasons, release) using the existing hosted predicates."""
    from apps.ai_core.views_global import global_ai_available
    if environment not in ("development", "staging", "production"):
        return BLOCKED, ["INVALID_ENVIRONMENT"], NOT_APPLICABLE
    follow = getattr(settings, "VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS", False) is True
    if environment == "development":
        reasons, release = _development_chat_reasons(), NOT_APPLICABLE
    else:
        checks, pin = _chat_checks(environment)
        if environment == "staging":
            checks.append((_flag("VORNEQ_GLOBAL_AI_ENABLED"), "GLOBAL_AI_DISABLED"))
        # Offline: the evidence callback never reads GitHub, it only reports NOT_VERIFIED.
        release = _release_reason(environment, pin, follow, lambda: NOT_VERIFIED,
                                  trust=proof.trusts_render_deployment())
        result = _result(checks, release)
        reasons = result["reasons"]
    # Official-deployment mode may read GitHub evidence: never call it here.
    if not (follow and environment != "development"):
        actual = global_ai_available()
        if actual != (not reasons):
            reasons = list(reasons) + ["DIAGNOSTIC_POLICY_DRIFT"]
            return BLOCKED, reasons, release
    if not reasons:
        return "CONFIGURATION_READY", [], release
    if all(r == NOT_VERIFIED for r in reasons):
        return NOT_VERIFIED, reasons, release
    return BLOCKED, reasons, release


def chat_configuration():
    from apps.ai_core import chat_jobs, file_intake, model_selection, sources_first, streaming
    from apps.ai_core.chat_page import history_runtime_ready
    from apps.ai_core.conversations import feedback
    from apps.ai_core.management.commands.ai_gateway_report import _chat_limits_section
    from apps.ai_core.retrieval_registry import configured_provider_names
    from apps.ai_core.web_retrieval import RetrievalError

    environment = getattr(settings, "VORNEQ_ENV", None)
    hosted = staging_policy.hosted_runtime()
    availability, blocking, release = _chat_availability(environment)
    chat_ready = availability == "CONFIGURATION_READY"
    chat_effective = NOT_VERIFIED if availability == NOT_VERIFIED else chat_ready
    gated = ["CHAT_UNAVAILABLE"] if not chat_ready else []

    conversations = _flag("VORNEQ_AI_CONVERSATIONS_ENABLED")
    history_ready = conversations and history_runtime_ready()
    try:
        providers = list(configured_provider_names())
    except RetrievalError:
        providers = []
    hosted_env = environment in ("staging", "production")

    def depends(configured, own_ok=True, own_reasons=(), extra=()):
        # A sub-feature is only effective when its own gate AND chat are effective.
        if not configured:
            return _component(False, False)
        if not own_ok:
            return _component(True, False, [*own_reasons, *extra])
        if chat_effective == NOT_VERIFIED:
            return _component(True, NOT_VERIFIED, ["CHAT_NOT_VERIFIED", *extra])
        return _component(True, chat_ready, [*gated, *extra])

    model_present = bool(model_selection.configured_model())
    limits = _chat_limits_section()
    policy = getattr(settings, "VORNEQ_AI_CONVERSATIONS_ACTOR_POLICY", "allowlist")
    allowlist = production_policy._ids(
        getattr(settings, "VORNEQ_AI_CONVERSATIONS_ALLOWED_USER_IDS", ""))
    paid_actor = {
        "development": "LOCAL_RUNTIME",
        "staging": "STAFF_SUPERUSER_ALLOWLIST",
        "production": ("AUTHENTICATED" if getattr(settings, "VORNEQ_AI_PRODUCTION_ACTOR_POLICY",
                                                   "allowlist") == "authenticated"
                       else "ALLOWLIST"),
    }.get(environment, "INVALID")
    components = {
        "emergency_stop": {"configured": _flag("VORNEQ_AI_EMERGENCY_STOP"),
                           "status": "ACTIVE" if _flag("VORNEQ_AI_EMERGENCY_STOP") else "CLEAR",
                           "reasons": []},
        "core": _component(_flag("VORNEQ_GLOBAL_AI_PRODUCTION_ENABLED" if environment == "production"
                                 else "VORNEQ_GLOBAL_AI_ENABLED"), chat_effective, blocking),
        "conversations": _component(conversations, conversations),
        "history": _component(conversations, history_ready,
                              [] if history_ready else ["HISTORY_RUNTIME_IDENTITY_INVALID"]),
        "feedback": _component(_flag("VORNEQ_AI_FEEDBACK_ENABLED"),
                               feedback.enabled() and history_ready,
                               ["CONVERSATIONS_DISABLED"] if not conversations
                               else ["HISTORY_RUNTIME_IDENTITY_INVALID"]),
        "streaming": depends(streaming.enabled(),
                             conversations and (not hosted_env or request_recovery.enabled()),
                             [r for r, missing in (
                                 ("CONVERSATIONS_DISABLED", not conversations),
                                 ("RECOVERY_DISABLED", hosted_env and not request_recovery.enabled()),
                             ) if missing]),
        "recovery": (_component(request_recovery.enabled(), request_recovery.enabled())
                     if hosted_env else _component(False, NOT_APPLICABLE)),
        "chat_jobs": dict(depends(chat_jobs.enabled()), worker_health=NOT_VERIFIED),
        "general_knowledge": depends(_flag("VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED")),
        "sources_first": depends(sources_first.enabled()),
        "web_retrieval": dict(depends(True, bool(providers), ["INVALID_PROVIDER_CONFIGURATION"]),
                              providers=providers),
        "context_retrieval": depends(_flag("VORNEQ_AI_CONTEXT_RETRIEVAL_ENABLED")),
        "model_selection": _component(model_selection.enabled(),
                                      model_selection.enabled() and conversations and model_present,
                                      [r for r, bad in (("CONVERSATIONS_DISABLED", not conversations),
                                                        ("CONFIGURED_MODEL_MISSING", not model_present))
                                       if bad]),
        "file_intake": _component(_flag("VORNEQ_AI_FILE_INTAKE_ENABLED"), file_intake.enabled(),
                                  ["DEVELOPMENT_LOCAL_LINUX_NON_ROOT_DEBUG_ONLY"]),
        "ledger": (_component(_flag("VORNEQ_AI_LEDGER_ENABLED"), ledger_enabled(),
                              ["LEDGER_CONFIG_INVALID"])
                   if hosted_env else _component(False, NOT_APPLICABLE)),
    }
    legacy = limits.get("source") == "LEGACY_DEFAULT"
    return {
        "schema": "CONFIG-01A/1",
        "environment": environment if environment in ("development", "staging", "production") else "INVALID",
        "runtime": "HOSTED" if hosted else "LOCAL",
        "environment_runtime_mismatch": environment == "development" and hosted,
        "requested": {name: ("SET" if os.environ.get(name, "").strip() else "UNSET")
                      for name in CHAT_REQUEST_VARIABLES},
        "model": {
            "configured_model": "PRESENT" if os.environ.get("VORNEQ_AI_PHASE_B_MODEL", "").strip() else "MISSING",
            "configured_model_selectable": model_present,
            "effective_model": NOT_VERIFIED,
            "text_provider_key": "PRESENT" if os.environ.get("OPENAI_API_KEY", "") else "MISSING",
        },
        "components": components,
        "limits": {
            "input_character_limit": limits.get("max_message_characters"),
            "input_byte_limit": limits.get("max_request_bytes"),
            "input_token_budget": limits.get("max_input_tokens"),
            "output_token_budget": limits.get("effective_output_tokens"),
            "pipeline_output_tokens": limits.get("pipeline_output_tokens"),
            "pipeline_output_source": limits.get("pipeline_output_source"),
            "context_window": limits.get("context_window"),
            "source": limits.get("source"),
            "legacy_fallback": legacy,
            "legacy_fallback_reasons": list(limits.get("conflicts") or []) if legacy else [],
        },
        "authorization": {
            "conversation_actor_policy": policy.upper() if policy in ("allowlist", "authenticated") else "INVALID",
            "conversation_allowlist": "CONFIGURED" if allowlist else "EMPTY_OR_INVALID",
            "paid_actor_policy": paid_actor,
            "actor": NOT_VERIFIED,
            "provider": NOT_VERIFIED,
            "schema": NOT_VERIFIED,
            "release": release,
        },
        "effective_chat_availability": availability,
        "blocking_reasons": blocking,
        "note": ("Observation only. CONFIGURATION_READY is not actor, provider, schema, "
                 "release or payment authorization; schema state is in audit_runtime migrations."),
    }
