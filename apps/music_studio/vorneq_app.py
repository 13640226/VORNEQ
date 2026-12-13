"""Opt-in Workspace; preserve the existing FOUNDATION declarations.
The legacy service gate alone never registers a route. Both gates must be true.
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


def workspace_enabled():
    return (getattr(settings, "VORNEQ_MUSIC_STUDIO_ENABLED", False) is True
            and getattr(settings, "VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED", False) is True)


def register(target=registry):
    """Register the studio in ``target`` iff the flag is on. Returns whether it did."""
    if not workspace_enabled():
        return False
    target.register(MANIFEST)
    return True


from apps.platform_shell.presentation.contract import Readiness
from apps.platform_shell.presentation.declarations import PresentationDeclaration, presentation_declarations

presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.music.core_v2", title="Music Core V2", category="creative",
    readiness=Readiness.FOUNDATION, order=50))
presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.music.studio", title="Music Studio", category="creative",
    readiness=Readiness.FOUNDATION, order=51))

register()
