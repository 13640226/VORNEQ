"""Index V12-B2: immutable view composition, not a registry or authority.

The existing request snapshot supplies admission. Layout, existing localized
copy and icons belong to the Index, not AppManifest. The three information
surfaces preserve their existing named public destinations. No adapter is
evaluated here; no domain calls, I/O, cache or registration.
"""
from dataclasses import dataclass, replace

from django.urls import NoReverseMatch, reverse
from django.utils.translation import get_language, gettext as _

from apps.platform_shell.presentation.contract import Admission, Readiness, Reason


@dataclass(frozen=True, slots=True)
class Card:
    key: str
    title: str
    description: str
    tone: int
    icon: str
    state: str
    status: str
    href: str | None = None
    history: bool = False


@dataclass(frozen=True, slots=True)
class Group:
    key: str
    heading_id: str
    title: str
    cards: tuple[Card, ...]
    summary: str = ""


def _route(name):
    try:
        return reverse(name)
    except NoReverseMatch:
        return None


def _entry(snapshot, pid, authenticated):
    entry = snapshot.get(pid)
    if entry is None or entry.authenticated is not authenticated:
        return None
    return entry


def _offered(entry, name, authenticated, *, read_only=False, public=False):
    """Exact expected route and admission, never an alternate for a denial."""
    if entry is None or (not authenticated and not entry.public):
        return None
    if public and not entry.public:
        return None
    expected = Admission.READ_ONLY if read_only else Admission.ENTRY_OFFERED
    if entry.admission is not expected:
        return None
    destination = entry.read_only_destination if read_only else entry.destination
    url = _route(name)
    return url if url and destination == url else None


def _ai_card(snapshot, navigation, authenticated, key, pid, title, description,
             tone, icon, route, *, history=False):
    entry = _entry(snapshot, pid, authenticated)
    url = _offered(entry, route, authenticated, read_only=history)
    lang = (get_language() or "")[:2]
    if history and navigation.get("phase_c_chat_enabled"):
        # The shared notice says that new answers are off; that is only true without chat access.
        notice = _("Your saved conversations.")
    else:
        notice = navigation.get("chat_history_notice") or description
    # AI destinations are nonlocalized. Append only an existing supported locale.
    if url and authenticated and lang in ("en", "de", "fa"):
        return Card(key, navigation.get("chat_history_label") or title if history else title,
                    notice if history else description,
                    tone, icon, "AVAILABLE", _("Available for your account"),
                    url + "?lang=" + lang, history)
    # Sign-in is not a capability destination. Missing/stale entries must not
    # produce even a substitute CTA; only a genuine AUTH_REQUIRED denial does.
    if (not history and not authenticated and entry is not None
            and entry.admission is Admission.DENIED and entry.reason is Reason.AUTH_REQUIRED):
        login = _route("account_login")
        if login:
            return Card(key, title, description, tone, icon, "RESTRICTED",
                        _("Sign in required"), login)
    if history:
        return Card(key, title, _("Your saved conversations."), tone, icon, "RESTRICTED", _("Restricted"))
    status = _("Controlled testing") if (entry is not None
                and entry.admission is Admission.DENIED and entry.reason is Reason.NOT_PERMITTED) else _("Restricted")
    return Card(key, title, description, tone, icon, "RESTRICTED", status)


def _public_card(key, title, description, tone, icon, url):
    return Card(key, title, description, tone, icon,
                "AVAILABLE" if url else "RESTRICTED",
                _("Available") if url else _("Restricted"), url)


def _foundation(snapshot, pid, authenticated):
    entry = _entry(snapshot, pid, authenticated)
    return (entry is not None and entry.readiness is Readiness.FOUNDATION
            and entry.admission is Admission.DENIED and entry.reason is Reason.NOT_RELEASED)


def compose_index(snapshot, navigation, *, authenticated):
    """One deterministic view projection of the existing snapshot.

    Fixed product layout is not a capability registry. Discover's manifest
    deliberately targets home, whereas its card targets the public discover
    route. The library is one filter of Knowledge. Evidence
    vocabulary is a standalone public information route, not an app.
    """
    search = _offered(_entry(snapshot, "ui.app.search", authenticated),
                      "search_page", authenticated, public=True)
    knowledge = _offered(_entry(snapshot, "ui.app.knowledge", authenticated),
                         "discover_knowledge", authenticated, public=True)
    discover_home = _offered(_entry(snapshot, "ui.app.discover", authenticated),
                             "home", authenticated, public=True)
    voice = _entry(snapshot, "ui.ai.voice", authenticated)
    coming = (voice is not None and voice.readiness in (Readiness.LAB_ONLY, Readiness.PLANNED)
              and voice.admission is Admission.DENIED and voice.reason is Reason.NOT_RELEASED)
    core_foundation = _foundation(snapshot, "ui.music.core_v2", authenticated)
    studio_foundation = _foundation(snapshot, "ui.music.studio", authenticated)
    financial = _entry(snapshot, "ui.finance.research_studio", authenticated)
    financial_lab = (financial is not None and financial.readiness is Readiness.LAB_ONLY
                     and financial.admission is Admission.DENIED
                     and financial.reason is Reason.NOT_RELEASED)
    groups = (
        Group("intelligence", "vq-ix10-g-intel", _("Intelligence"), (
            _ai_card(snapshot, navigation, authenticated, "chat", "ui.ai.chat", _("AI chat"),
                     _("Each answer names its source or says that it has none."), 1, "vq-i-chat", "ai_core:chat"),
            _public_card("search", _("Search"), _("Find records across VORNEQ."), 3, "vq-i-search", search),
            _ai_card(snapshot, navigation, authenticated, "history", "ui.ai.chat_history",
                     _("Conversation history"), _("Not available yet"), 1, "vq-i-chat", "ai_core:chat", history=True),
        ), _("Ask a question or look something up.")),
        Group("creative", "vq-ix10-g-create", _("Creative workspace"), (
            _ai_card(snapshot, navigation, authenticated, "image", "ui.ai.image_studio", _("Image Studio"),
                     _("Create and manage images"), 2, "vq-ix-image", "ai_core:image-studio"),
            # Structural marker renders the two noninteractive foundation cards.
            Card("music-foundation", "", "", 2, "", "", ""),
            Card("voice", _("Voice"), _("Spoken conversations"), 6, "vq-ix-mic",
                 "COMING" if coming else "RESTRICTED", _("Not available yet") if coming else _("Restricted")),
        ), _("Image and music tools, opened step by step.")),
        Group("knowledge", "vq-ix10-g-know", _("Knowledge"), (
            _public_card("discover", _("Discover"), _("Knowledge, media and products"), 4, "vq-i-compass",
                         _route("discover") if discover_home else None),
            _public_card("knowledge", _("Knowledge"), _("Articles, library items and audio."), 5, "vq-i-book", knowledge),
            _public_card("evidence", _("Evidence vocabulary"), _("A citation is not a guarantee of truth."),
                         5, "vq-ix-shield", _route("orientation")),
        ), _("Public articles, media and terms. No account needed.")),
        Group("financial", "vq-ix10-g-financial", _("Financial Intelligence"), (
            Card("financial-research", _("Financial Intelligence Studio"),
                 _("Synthetic research, strategy testing and reproducible evidence. No live trading."),
                 5, "vq-ix-shield", "RESTRICTED",
                 _("Laboratory only") if financial_lab else _("Restricted")),
        ), _("Research and testing only.")),
    )
    return groups, core_foundation, studio_foundation


def split_open(groups):
    """Separate cards that lead somewhere from cards that are not open yet."""
    closed = tuple(card for group in groups for card in group.cards if card.href is None)
    opened = (replace(group, cards=tuple(card for card in group.cards if card.href))
              for group in groups)
    return tuple(group for group in opened if group.cards), closed
