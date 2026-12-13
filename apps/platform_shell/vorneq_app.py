from django.utils.translation import gettext_lazy as _

from .registry import AppManifest, registry


registry.register(
    AppManifest(
        slug="discover",
        label=_("Discover"),
        url_name="home",
        order=10,
        capabilities=("read_artifact_v1",),
    )
)

# V11.1F-B1: Knowledge is an existing localized public route owned by the
# Discover surface. Registered without primary navigation and without capabilities.
registry.register(
    AppManifest(
        slug="knowledge",
        label=_("Knowledge"),
        url_name="discover_knowledge",
        order=12,
        show_in_primary_nav=False,
    )
)


# B4: a non-operational presentation declaration, not an AppManifest or
# executable capability. The separate financial research LAB is not imported.
from .presentation.contract import Readiness
from .presentation.declarations import PresentationDeclaration, presentation_declarations

presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.finance.research_studio",
    title=_("Financial Intelligence Studio"), category="financial",
    readiness=Readiness.LAB_ONLY, order=60))
