"""CHAT-UI-02: Markdown in every mode, clear error states, helpers that never submit."""
import re

from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from unittest import mock

from apps.ai_core.chat_strings import FOLLOWUPS, chat_labels

from .test_ai_chat_ui_v2 import CSS, JS


def render_page(language="de", **extra):
    request = RequestFactory().get("/")
    request.user = mock.Mock(is_authenticated=True)
    return render_to_string("ai_core/chat.html", {
        "chat_labels": chat_labels(language, "production"), "chat_language": language, "chat_endpoint": "/ai/ask/",
        "chat_source_hosts": "en.wikipedia.org", "chat_followups": FOLLOWUPS,
        "chat_conversations_enabled": True, "chat_conversations_endpoint": "/conv/", **extra}, request=request)


class MarkdownTests(SimpleTestCase):
    def test_rendering_does_not_depend_on_the_output_policy(self):
        self.assertNotIn("data-vq-rich-text", render_page())       # the state seen on Staging
        self.assertIn("if (!sectionsRendered) {", JS)
        self.assertNotRegex(JS, r"richText \? renderMarkdown|if \(richText")

    def test_model_text_still_only_reaches_text_nodes(self):
        self.assertIn("parent.appendChild(document.createTextNode(value.slice(start)))", JS)
        self.assertNotRegex(JS, r"innerHTML|outerHTML|insertAdjacentHTML|document\.write")


class HelperTests(SimpleTestCase):
    def test_helpers_fill_the_box_but_never_send(self):
        block = JS[JS.index("Every helper below fills the box"):JS.index("const language =")]
        self.assertIn("input.value = text", block)
        for forbidden in ("requestSubmit", "submit()", "fetch(", "dispatchEvent", "send.click"):
            self.assertNotIn(forbidden, block)
        self.assertEqual(JS.count("form.requestSubmit()"), 1)      # keyboard shortcut only

    def test_followups_exist_per_language_and_need_conversations(self):
        self.assertEqual({len(text.split("|")) for text in FOLLOWUPS.values()}, {3})
        self.assertEqual(set(FOLLOWUPS), {"fa", "de", "en"})
        self.assertIn("data-vq-followups", render_page())
        self.assertNotIn("data-vq-followups", render_page(chat_conversations_enabled=False))

    def test_history_only_page_offers_no_new_requests(self):
        html = render_page(chat_history_only=True)
        for hook in ("data-vq-followups", "data-vq-chat-restart"):
            self.assertNotIn(hook, html)
        self.assertIn('role === "user" && !historyOnly', JS)

    def test_conversation_actions_are_in_one_menu(self):
        html = render_page()
        menu = html[html.index("data-vq-conv-menu"):html.index("</details>", html.index("data-vq-conv-menu"))]
        for hook in ("data-vq-conv-rename", "data-vq-conv-archive", "data-vq-conv-export", "data-vq-conv-delete"):
            self.assertIn(hook, menu)
            self.assertEqual(len(re.findall(hook + r"[ >]", html)), 1)


class ErrorStateTests(SimpleTestCase):
    def test_known_errors_have_their_own_text_in_every_language(self):
        for language in ("fa", "de", "en"):
            labels = chat_labels(language, "production")
            html = render_page(language)
            texts = [labels[key] for key in ("unavailable", "limitReached", "dailyLimit", "serverTimeout", "blocked")]
            self.assertEqual(len(set(texts + [labels["error"]])), 6)
            for text in texts:
                self.assertIn(text, html)
        for code in ("provider_unavailable", "rate_limited", "provider_timeout"):
            self.assertIn(f'data.error === "{code}"', JS)
        # The daily limit also arrives as rate_limited, so its reason must be read first.
        self.assertLess(JS.index('data.reason === "DAILY_LIMIT_REACHED"'), JS.index('data.error === "rate_limited"'))

    def test_paused_sending_is_explained_and_not_lifted_silently(self):
        self.assertIn("blockedBar.hidden = busy || !recoveryBlocked", JS)
        self.assertIn("recoveryBlocked || modelStale", JS)

    def test_colours_come_from_theme_tokens(self):
        block = CSS[CSS.index("CHAT-UI-02"):]
        self.assertNotRegex(block, r"#[0-9a-fA-F]{6}\b|rgba?\(")

    def test_log_keeps_its_height_above_the_suggestions(self):
        self.assertIn(".vq-chat__log { flex: none;", CSS)
