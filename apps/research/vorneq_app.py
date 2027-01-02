"""Opt-in registration: without the flag there is neither a route nor a menu entry."""
from django.conf import settings
from django.utils.translation import gettext_lazy as _

from apps.platform_shell.registry import AppManifest, registry

MANIFEST = AppManifest(
    slug="research",
    label=_("Research"),
    url_name="research:list",
    order=35,
    show_in_primary_nav=True,
    requires_authentication=True,
    active_namespaces=("research",),
    urlconf="apps.research.urls",
    route_prefix="research/",
    capabilities=("research.projects",),
)


def enabled():
    return getattr(settings, "VORNEQ_RESEARCH_ENABLED", False) is True


def register(target=registry):
    """Register in ``target`` if the flag is on. Returns whether it did."""
    if not enabled():
        return False
    target.register(MANIFEST)
    return True


register()
