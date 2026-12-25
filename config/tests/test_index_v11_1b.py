"""V11.1B: structural and fail-closed presentation regression."""
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import resolve, reverse
from django.utils import translation
from unittest.mock import patch
from html.parser import HTMLParser
from config.tests.test_homepage_v3 import NoProviderMixin, DEV_AI, home_fragment
from django.test import override_settings
from urllib.parse import urlsplit, parse_qs, unquote
from apps.ai_core.image_generation.page import image_studio_page
from apps.ai_core.chat_page import chat_page


def assert_navigation_only(test, html):
    allowed = {reverse("ai_core:image-studio"): image_studio_page,
               reverse("ai_core:chat"): chat_page}
    raw_occurrences = 0
    for tag, attrs, _ in Tree(html).nodes:
        test.assertNotEqual(tag, "script")
        for key, value in attrs.items():
            test.assertFalse(key.startswith("on"), key)
            if value is None:
                continue
            decoded = unquote(value)
            if "/api/ai/" not in decoded.lower():
                continue
            test.assertEqual((tag, key), ("a", "href"))
            u = urlsplit(decoded)
            test.assertFalse(u.scheme or u.netloc or u.fragment)
            test.assertIn(u.path, allowed)
            test.assertIs(resolve(u.path).func, allowed[u.path])
            test.assertIn(u.query, ("", "lang=en", "lang=de", "lang=fa"))
            test.assertNotIn("ping", attrs)
            test.assertNotIn("download", attrs)
            raw_occurrences += value.count("/api/ai/")
    test.assertEqual(html.count("/api/ai/"), raw_occurrences)



class Tree(HTMLParser):
    VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}
    def __init__(self, html):
        super().__init__()
        self.stack = []
        self.nodes = []
        self.feed(html)
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.nodes.append((tag, attrs, tuple(self.stack)))
        if tag not in self.VOID:
            self.stack.append((tag, attrs))
    def handle_startendtag(self, tag, attrs):
        self.nodes.append((tag, dict(attrs), tuple(self.stack)))
    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                return


class IndexV111BTests(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="index-v111b-synthetic",password="synthetic-only")
    def page(self, lang="en", **settings):
        with translation.override(lang), override_settings(**settings):
            response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()
    def test_open_workspaces_closed_area_and_four_primary_blocks(self):
        for signed_in in (False, True):
            if signed_in:
                self.client.force_login(self.user)
            tree = Tree(home_fragment(self.page()))
            groups = [a["data-workspace"] for t,a,_ in tree.nodes if "data-workspace" in a]
            # TIDY-01: areas without an open entry are listed once, in the closed area.
            self.assertEqual(groups, ["intelligence","knowledge","closed"] if signed_in
                             else ["intelligence","creative","knowledge","closed"])
            blocks = [(t,a.get("class","")) for t,a,anc in tree.nodes if anc and "data-vq-index-v11" in anc[-1][1]]
            self.assertEqual(len(blocks),4)
            self.assertEqual([x[0] for x in blocks],["section","section","section","footer"])
            self.assertIn("vq-ix10-hero",blocks[0][1])
            # INDEX-13: own work first for signed-in users, applications first for guests.
            apps, personal = (2, 1) if signed_in else (1, 2)
            self.assertIn("vq-ix10-apps",blocks[apps][1])
            self.assertIn("vq-ix11-personal",blocks[personal][1])
    def test_music_foundation_is_in_the_closed_area_not_a_link(self):
        tree = Tree(home_fragment(self.page()))
        music = [(t,a,anc) for t,a,anc in tree.nodes if "data-vq-music-foundation" in a]
        self.assertEqual(len(music),1)
        self.assertTrue(any(a.get("data-workspace")=="closed" for _,a in music[0][2]))
        descendants = [(t,a) for t,a,anc in tree.nodes if any("data-vq-music-foundation" in x for _,x in anc)]
        self.assertTrue(descendants)
        for t,a in descendants:
            self.assertNotIn(t,{"a","button","form","input","audio","video","iframe"})
            if t=="svg":
                self.assertEqual((a.get("aria-hidden"),a.get("focusable")),("true","false"))
        foundations = [(t, a) for t, a in descendants if a.get("data-state") == "FOUNDATION"]
        self.assertEqual(len(foundations), 2)
        self.assertEqual(sum("data-vq-music-studio-foundation" in a for _, a in foundations), 1)
        for tag, attrs in foundations:
            self.assertEqual(tag, "div")
            self.assertEqual(attrs.get("aria-disabled"), "true")
            self.assertNotIn("href", attrs)
    def test_state_and_real_destinations(self):
        for signed_in in (False, True):
            if signed_in:
                self.client.force_login(self.user)
            for settings in ({},DEV_AI):
                tree=Tree(home_fragment(self.page(**settings)))
                cards=[(t,a) for t,a,_ in tree.nodes if "data-state" in a]
                self.assertEqual(len(cards),11)
                for t,a in cards:
                    state=a["data-state"]
                    self.assertIn(state,{"AVAILABLE","RESTRICTED","FOUNDATION","COMING"})
                    if state=="AVAILABLE":
                        self.assertEqual(t,"a")
                        self.assertIn("href",a)
                        resolve(a["href"].split("?")[0])
                    elif t=="a":
                        self.assertEqual(state,"RESTRICTED")
                        self.assertFalse(signed_in)
                        self.assertEqual(a["href"],reverse("account_login"))
                    else:
                        self.assertNotIn("href",a)
                        self.assertEqual(a.get("aria-disabled"),"true")
    def test_history_only_does_not_open_chat_generation(self):
        self.client.force_login(self.user)
        with patch("apps.ai_core.chat_page.history_available_for",return_value=True):
            html=self.page()
        self.assertIn("data-vq-history-link",html)
        self.assertIn("data-vq-workspace-history",html)
        self.assertNotIn("data-vq-phase-c-link",html)
    def test_guest_no_queries_or_private_routes(self):
        with CaptureQueriesContext(connection) as q:
            html=self.page(**DEV_AI)
        self.assertEqual(len(q),0)
        for name in ("documents:list","notes:list","documents:create","notes:create","platform_shell:personal_home","ai_core:chat","ai_core:image-studio"):
            self.assertNotIn(reverse(name),html)
    def test_footer_marketplace_and_evidence_are_real(self):
        tree=Tree(home_fragment(self.page()))
        footer=[a["href"] for t,a,anc in tree.nodes if t=="a" and any("data-vq-index-footer" in x for _,x in anc)]
        for name in ("orientation","inspect_entry","discover_knowledge","marketplace:index"):
            self.assertIn(reverse(name),footer)
        for href in footer:
            resolve(href.split("?")[0])
        for t,a,anc in tree.nodes:
            if t=="a" and a.get("href")==reverse("marketplace:index"):
                self.assertTrue(any("data-vq-index-footer" in x for _,x in anc))
    def test_localized_actual_h1(self):
        import re
        for lang,title in (("en","Know where every answer comes from."),("de","Wissen, woher jede Antwort kommt."),("fa","بدانید هر پاسخ از کجا آمده است.")):
            html=self.page(lang)
            self.assertEqual(re.findall(r"<h1[^>]*>(.*?)</h1>",html),[title])
    def test_image_preview_gate_reflected_without_api(self):
        self.client.force_login(self.user)
        with patch("apps.ai_core.image_generation.page.production_studio_preview_allowed",return_value=True):
            html=self.page()
        tree=Tree(home_fragment(html))
        cards=[a for t,a,_ in tree.nodes if t=="a" and a.get("href","").split("?")[0]==reverse("ai_core:image-studio")]
        self.assertEqual(len(cards),1)
        self.assertEqual(cards[0]["data-state"],"AVAILABLE")
        assert_navigation_only(self, home_fragment(html))

    def test_v12_b2_exact_card_identity_order_and_destinations(self):
        expected = ["chat", "search", "image", "discover", "knowledge", "evidence",
                    "history", "music-core", "music-studio", "voice", "financial-research"]
        for lang in ("en", "de", "fa"):
            with self.subTest(lang=lang), translation.override(lang):
                tree = Tree(home_fragment(self.page(lang)))
                cards = [(t, a) for t, a, _ in tree.nodes if "data-vq-index-card" in a]
                self.assertEqual([a["data-vq-index-card"] for _, a in cards], expected)
                by_key = {a["data-vq-index-card"]: (t, a) for t, a in cards}
                for key, href in (
                    ("search", reverse("search_page")),
                    ("discover", reverse("discover")),
                    ("knowledge", reverse("discover_knowledge")),
                    ("evidence", reverse("orientation")),
                ):
                    tag, attrs = by_key[key]
                    self.assertEqual((tag, attrs["href"], attrs["data-state"]), ("a", href, "AVAILABLE"))
                self.assertNotEqual(by_key["discover"][1]["href"], reverse("home"))
                for key in ("chat", "image"):
                    self.assertEqual(by_key[key][1]["href"], reverse("account_login"))
                for key in ("history", "music-core", "music-studio", "voice", "financial-research"):
                    self.assertNotIn("href", by_key[key][1])
                assert_navigation_only(self, home_fragment(self.page(lang)))

    def test_v12_b2_missing_snapshot_entries_never_create_capability_links(self):
        from apps.platform_shell.presentation.snapshot import PresentationSnapshot
        with patch("apps.platform_shell.presentation.snapshot.build_snapshot",
                   return_value=PresentationSnapshot(())) as build:
            html = self.page()
        build.assert_called_once()
        cards = {a["data-vq-index-card"]: (t, a)
                 for t, a, _ in Tree(home_fragment(html)).nodes if "data-vq-index-card" in a}
        self.assertEqual(len(cards), 11)
        for key, (tag, attrs) in cards.items():
            if key == "evidence":  # independent named information route
                self.assertEqual(tag, "a")
                continue
            self.assertEqual(tag, "div", key)
            self.assertNotIn("href", attrs)
            self.assertEqual(attrs["data-state"], "RESTRICTED")

    def test_v12_b2_history_and_unknown_are_not_promoted(self):
        from apps.platform_shell.presentation.contract import Admission, CapabilityPresentation, Readiness, Reason
        from apps.platform_shell.presentation.snapshot import PresentationSnapshot
        self.client.force_login(self.user)
        route = reverse("ai_core:chat")
        snapshot = PresentationSnapshot((
            CapabilityPresentation("ui.ai.chat", None, "Chat", "intelligence",
                                   Readiness.RESTRICTED_PREVIEW, Admission.UNKNOWN,
                                   Reason.RELEASE_EVIDENCE_STALE, None, None, True, False),
            CapabilityPresentation("ui.ai.chat_history", None, "History", "intelligence",
                                   Readiness.RESTRICTED_PREVIEW, Admission.READ_ONLY,
                                   Reason.HISTORY_ONLY, None, route, True, False),
        ))
        with patch("apps.platform_shell.presentation.snapshot.build_snapshot", return_value=snapshot):
            html = self.page()
        cards = {a["data-vq-index-card"]: (t, a)
                 for t, a, _ in Tree(home_fragment(html)).nodes if "data-vq-index-card" in a}
        self.assertNotIn("href", cards["chat"][1])
        self.assertNotIn("data-vq-phase-c-link", html)
        self.assertEqual(cards["history"][1]["href"], route + "?lang=en")
        self.assertIn("data-vq-workspace-history", cards["history"][1])
        assert_navigation_only(self, home_fragment(html))

    def test_v12_b2_wrong_public_destination_and_missing_route_fail_closed(self):
        from apps.platform_shell.presentation.contract import Admission, CapabilityPresentation, Readiness, Reason
        from apps.platform_shell.presentation.snapshot import PresentationSnapshot
        from config.index_composition import compose_index
        from django.urls import NoReverseMatch
        snapshot = PresentationSnapshot((
            CapabilityPresentation("ui.app.search", "search", "Search", "app",
                                   Readiness.RELEASED, Admission.ENTRY_OFFERED, Reason.NONE,
                                   reverse("home"), None, False, True),
            CapabilityPresentation("ui.app.knowledge", "knowledge", "Knowledge", "app",
                                   Readiness.RELEASED, Admission.ENTRY_OFFERED, Reason.NONE,
                                   reverse("discover_knowledge"), None, False, True),
        ))
        with patch("config.index_composition.reverse", side_effect=NoReverseMatch):
            groups, core, studio = compose_index(snapshot, {}, authenticated=False)
        self.assertTrue(all(card.href is None for group in groups for card in group.cards))
        self.assertFalse(core or studio)
        groups, _, _ = compose_index(snapshot, {}, authenticated=False)
        cards = {card.key: card for group in groups for card in group.cards}
        self.assertIsNone(cards["search"].href)  # mismatched admitted destination
        self.assertEqual(cards["knowledge"].href, reverse("discover_knowledge"))
        groups, _, _ = compose_index(snapshot, {}, authenticated=True)
        self.assertTrue(all(card.href is None for group in groups for card in group.cards
                            if card.key != "evidence"))  # no reuse across actor classes
