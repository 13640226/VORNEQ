from django.utils.translation import gettext_lazy as _

from apps.platform_shell.registry import AppManifest, registry


# V11.1F-B1: Search was a real, localized, public route without a manifest.
# Not in primary navigation (unchanged menus); no capability is declared.
registry.register(
    AppManifest(
        slug="search",
        label=_("Search"),
        url_name="search_page",
        order=15,
        show_in_primary_nav=False,
    )
)
