"""AI domain availability adapters (V11.1F-B1).

Read-only navigation hints for AI Chat, conversation history and Image Studio.
They call the SAME domain predicates as the pages (no mirror copies), import
them at call time (existing test patch targets keep working) and always run
with ``cached_release_evidence_only()`` so a navigation hint can never start a
GitHub request. Pages, APIs, workers, BoundActor, ledger and release admission
re-check everything independently; nothing here authorizes anything.
"""

from django.conf import settings

from apps.ai_core.deploy_authorization import ReleaseEvidenceUnavailable, cached_release_evidence_only
from apps.platform_shell.presentation.contract import Admission, Availability, Reason


def _authenticated(user):
    return getattr(user, "is_authenticated", False) is True


def _chat_entry_gates(user):
    """Unchanged gate order of the former config.views._ai_chat_available_for."""
    from apps.ai_core.chat_page import is_chat_enabled
    if not is_chat_enabled():
        return False
    environment = getattr(settings, "VORNEQ_ENV", "")
    if environment == "staging":
        from apps.ai_core.staging_policy import actor_allowed
        return actor_allowed(user)
    if environment == "production":
        from apps.ai_core.production_policy import production_actor_allowed
        return production_actor_allowed(user)
    return environment == "development"


def chat_entry_available(user):
    """Navigation hint for a NEW chat. Anonymous users never reach any policy."""
    if not _authenticated(user):
        return False
    try:
        with cached_release_evidence_only():
            return bool(_chat_entry_gates(user))
    except ReleaseEvidenceUnavailable:
        return False


def global_ai_available_cached_only():
    try:
        with cached_release_evidence_only():
            from apps.ai_core.views_global import global_ai_available
            return bool(global_ai_available())
    except ReleaseEvidenceUnavailable:
        return False


def chat_navigation_state(user, *, chat_entry=None):
    """(chat_enabled, history_enabled) exactly as the Index computes them.

    ``chat_entry`` lets config.views pass its own module-level function so that
    existing patches of ``config.views._ai_chat_available_for`` keep applying.
    """
    chat_enabled = (chat_entry or chat_entry_available)(user)
    from apps.ai_core.chat_page import history_available_for
    history_enabled = history_available_for(user)
    if history_enabled and chat_enabled:
        chat_enabled = global_ai_available_cached_only()
    return bool(chat_enabled), bool(history_enabled)


def image_studio_entry_available(user):
    if not _authenticated(user):
        return False
    from apps.ai_core.image_generation.page import image_studio_allowed, production_studio_preview_allowed
    try:
        with cached_release_evidence_only():
            return bool(production_studio_preview_allowed(user) or image_studio_allowed(user))
    except ReleaseEvidenceUnavailable:
        return False


# --- adapters: adapter(request) -> Availability ---------------------------------

def _strict_cached_only(fn, *args):
    """Like the helpers above, but surface missing evidence as UNKNOWN (not DENIED)."""
    with cached_release_evidence_only():
        return fn(*args)


def chat_availability(request):
    user = getattr(request, "user", None)
    if not _authenticated(user):
        return Availability(Admission.DENIED, Reason.AUTH_REQUIRED)
    chat = _strict_cached_only(_chat_entry_gates, user)
    from apps.ai_core.chat_page import history_available_for
    if chat and history_available_for(user):
        from apps.ai_core.views_global import global_ai_available
        chat = _strict_cached_only(global_ai_available)
    if chat:
        return Availability(Admission.ENTRY_OFFERED, destination_name="ai_core:chat")
    return Availability(Admission.DENIED, Reason.NOT_PERMITTED)


def chat_history_availability(request):
    user = getattr(request, "user", None)
    if not _authenticated(user):
        return Availability(Admission.DENIED, Reason.AUTH_REQUIRED)
    from apps.ai_core.chat_page import history_available_for
    if not history_available_for(user):
        return Availability(Admission.DENIED, Reason.FEATURE_DISABLED)
    return Availability(Admission.READ_ONLY, Reason.HISTORY_ONLY, read_only_destination_name="ai_core:chat")


def image_studio_availability(request):
    user = getattr(request, "user", None)
    if not _authenticated(user):
        return Availability(Admission.DENIED, Reason.AUTH_REQUIRED)
    from apps.ai_core.image_generation.page import image_studio_allowed, production_studio_preview_allowed
    allowed = _strict_cached_only(lambda: production_studio_preview_allowed(user) or image_studio_allowed(user))
    if allowed:
        return Availability(Admission.ENTRY_OFFERED, destination_name="ai_core:image-studio")
    return Availability(Admission.DENIED, Reason.NOT_PERMITTED)


def navigation_context(request):
    """One snapshot for the Index, shared shell and all consumers of AI navigation."""
    from django.utils.translation import get_language
    from apps.ai_core.chat_strings import chat_labels
    from apps.platform_shell.presentation.snapshot import get_snapshot

    snapshot = get_snapshot(request)
    chat = snapshot.get("ui.ai.chat")
    history = snapshot.get("ui.ai.chat_history")
    image = snapshot.get("ui.ai.image_studio")
    chat_enabled = chat is not None and chat.admission is Admission.ENTRY_OFFERED
    history_enabled = history is not None and history.admission is Admission.READ_ONLY
    image_enabled = image is not None and image.admission is Admission.ENTRY_OFFERED
    labels = chat_labels(get_language(), environment=settings.VORNEQ_ENV) if chat_enabled or history_enabled else {}
    return {
        "phase_c_chat_enabled": chat_enabled,
        "chat_history_available": history_enabled,
        "chat_history_label": labels.get("conv_title", ""),
        "chat_history_notice": labels.get("history_only", ""),
        "phase_c_chat_link_label": labels.get("entry", ""),
        "phase_c_chat_warning": labels.get("warning", ""),
        "image_studio_enabled": image_enabled,
        "chat_destination": chat.destination if chat_enabled else None,
        "history_destination": history.read_only_destination if history_enabled else None,
        "image_destination": image.destination if image_enabled else None,
    }
