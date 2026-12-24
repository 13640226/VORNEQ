"""DISCOVER-01: starting points for visitors while (and after) public entries are few.

Fixed subjects only: nothing personal, nothing from the database, nothing sent anywhere. Each
one opens the ordinary search, where the visitor chooses public sources or the AI chat.
"""
from django.utils.translation import gettext_lazy as _

TOPIC_GROUPS = (
    (_("Nature"), (_("Sun"), _("Earthquake"), _("Rainbow"))),
    (_("Technology"), (_("Solar cell"), _("Artificial intelligence"), _("Heat pump"))),
    (_("Science"), (_("Photosynthesis"), _("Black hole"), _("Gravity"))),
    (_("History and culture"), (_("Avicenna"), _("Hafez"), _("Silk Road"))),
)
