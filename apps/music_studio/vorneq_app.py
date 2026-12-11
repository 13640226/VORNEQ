"""Music presentation declarations (V11.1F-B1).

FOUNDATION only: apps/music_studio has no URLconf, so there is no destination,
no AppManifest and no executable capability. VORNEQ_MUSIC_STUDIO_ENABLED is a
service gate (StudioDisabled) and never creates a navigation entry.
"""
from apps.platform_shell.presentation.contract import Readiness
from apps.platform_shell.presentation.declarations import PresentationDeclaration, presentation_declarations

presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.music.core_v2", title="Music Core V2", category="creative",
    readiness=Readiness.FOUNDATION, order=50))
presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.music.studio", title="Music Studio", category="creative",
    readiness=Readiness.FOUNDATION, order=51))
