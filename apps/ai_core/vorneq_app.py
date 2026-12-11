"""AI presentation declarations (V11.1F-B1).

AI Chat, conversation history and Image Studio are NOT registered as
AppManifests: their routes live under the non-localized ``api/ai/v1/`` prefix,
which the platform contract (every registered app resolves under /<lang>/,
see core NavigationVisibilityTests) does not allow. They are presentation
entries only; their adapters reuse the existing domain gates.
"""
from django.utils.translation import gettext_lazy as _

from apps.platform_shell.presentation.contract import Readiness
from apps.platform_shell.presentation.declarations import PresentationDeclaration, presentation_declarations

presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.ai.chat", title=_("AI chat"), category="intelligence",
    readiness=Readiness.RESTRICTED_PREVIEW, adapter="apps.ai_core.presentation:chat_availability", order=20))
presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.ai.chat_history", title=_("Conversation history"), category="intelligence",
    readiness=Readiness.RESTRICTED_PREVIEW, adapter="apps.ai_core.presentation:chat_history_availability", order=21))
presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.ai.image_studio", title=_("Image Studio"), category="creative",
    readiness=Readiness.RESTRICTED_PREVIEW, adapter="apps.ai_core.presentation:image_studio_availability", order=30))
presentation_declarations.register(PresentationDeclaration(
    presentation_id="ui.ai.voice", title=_("Voice"), category="intelligence",
    readiness=Readiness.LAB_ONLY, order=40))
