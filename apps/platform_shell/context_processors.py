from django.utils.functional import SimpleLazyObject

from .presentation.snapshot import LazySnapshot, manifest_navigation
from .presentation.music_continuity import music_continuation
from .registry import registry


def platform_shell(request):
    """Expose installable app navigation to every template."""
    from apps.ai_core.presentation import navigation_context
    return {
        "platform_apps": registry.all(),
        "platform_navigation": SimpleLazyObject(lambda: manifest_navigation(request)),
        # V11.1F-B1: request-scoped, evaluated only if a template reads it.
        "vorneq_presentation": LazySnapshot(request),
        "vorneq_ai_navigation": SimpleLazyObject(lambda: navigation_context(request)),
        # B3: only the Index consumes this lazy optional, owner-bound projection.
        "index_music_continuation": SimpleLazyObject(lambda: music_continuation(request)),
    }
