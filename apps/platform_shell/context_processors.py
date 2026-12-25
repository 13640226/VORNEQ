from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .presentation.snapshot import LazySnapshot, manifest_navigation
from .presentation.music_continuity import music_continuation
from .registry import registry


def platform_shell(request):
    """Expose installable app navigation to every template."""
    from apps.ai_core.presentation import navigation_context
    from apps.content.legal import legal_links
    from apps.memory import flags as memory_flags
    return {
        "vorneq_signup_open": settings.VORNEQ_SIGNUP_OPEN,
        "vorneq_account_deletion_enabled": settings.VORNEQ_ACCOUNT_DELETION_ENABLED,
        # PRIVACY-01: evaluated only where a template shows the links.
        "vorneq_legal_links": SimpleLazyObject(legal_links),
        # MEMORY-02: settings-only gate (no query); the page itself checks it again.
        "vorneq_memory_page_enabled": memory_flags.enabled(),
        "platform_apps": registry.all(),
        "platform_navigation": SimpleLazyObject(lambda: manifest_navigation(request)),
        # V11.1F-B1: request-scoped, evaluated only if a template reads it.
        "vorneq_presentation": LazySnapshot(request),
        "vorneq_ai_navigation": SimpleLazyObject(lambda: navigation_context(request)),
        # B3: only the Index consumes this lazy optional, owner-bound projection.
        "index_music_continuation": SimpleLazyObject(lambda: music_continuation(request)),
    }
