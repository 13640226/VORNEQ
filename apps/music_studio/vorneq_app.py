"""Platform-shell registration (MUSIC-STUDIO-02A).

Registered only when ``VORNEQ_MUSIC_STUDIO_ENABLED`` is True at start-up: with
the flag off (default) the studio has no route, no navigation entry and no
launcher card. Every view additionally re-checks the flag per request.
"""
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from apps.platform_shell.registry import AppManifest, registry

MANIFEST = AppManifest(
    slug="music-studio",
    label=_("Music Studio"),
    url_name="music_studio:list",
    order=40,
    show_in_primary_nav=True,
    requires_authentication=True,
    active_namespaces=("music_studio",),
    urlconf="apps.music_studio.urls",
    route_prefix="music/",
    capabilities=("music_studio.projects", "music_studio.export"),
)


def register(target=registry):
    """Register the studio in ``target`` iff the flag is on. Returns whether it did."""
    if getattr(settings, "VORNEQ_MUSIC_STUDIO_ENABLED", False) is not True:
        return False
    target.register(MANIFEST)
    return True


register()
