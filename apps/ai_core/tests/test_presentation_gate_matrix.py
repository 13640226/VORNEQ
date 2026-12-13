"""V11.1F-B1: the 108 gate rows of SECURITY_GATE_MATRIX (V11.1F-A-R1) as Django integration tests.

Each row fixes the domain predicates and asserts that (a) the Index helpers in
config.views / apps.ai_core.presentation and (b) the request-scoped snapshot
produce exactly the navigation the pre-B1 code produced. Nothing may be weaker.
"""
import itertools
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory, TestCase, override_settings

from apps.ai_core.presentation import chat_navigation_state
from apps.platform_shell.presentation.contract import Admission, Readiness
from apps.platform_shell.presentation.snapshot import build_snapshot
from config import views as config_views

ENVS = ("development", "staging", "production")
BOOLS = (False, True)
CHAT_ROWS = list(itertools.product(ENVS, BOOLS, BOOLS, BOOLS, BOOLS, BOOLS))
IMAGE_ROWS = list(itertools.product(BOOLS, BOOLS, BOOLS))
MUSIC_ROWS = list(itertools.product(BOOLS, BOOLS))


def expected_chat(env, auth, chat_enabled, actor, history, global_ai):
    """Reference model of the pre-B1 behaviour (identical to scripts/security_gate_matrix.py)."""
    if not auth or not chat_enabled:
        chat = False
    elif env in ("staging", "production"):
        chat = actor
    else:
        chat = True
    hist = history and auth
    if hist and chat:
        chat = global_ai
    return "AI_ASSISTANT_LINK" if chat else "HISTORY_LINK" if hist else "NO_CHAT_LINK"


class GateMatrixTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.user = get_user_model().objects.create_user(username="gate-matrix")

    def request_for(self, user):
        request = self.factory.get("/en/")
        request.user = user
        return request

    def test_matrix_size_is_108(self):
        self.assertEqual(len(CHAT_ROWS) + len(IMAGE_ROWS) + len(MUSIC_ROWS), 108)

    def test_chat_rows_96(self):
        for row in CHAT_ROWS:
            env, auth, chat_enabled, actor, history, global_ai = row
            expected = expected_chat(*row)
            user = self.user if auth else AnonymousUser()
            with self.subTest(row=row, expected=expected), override_settings(VORNEQ_ENV=env), \
                    patch("apps.ai_core.chat_page.is_chat_enabled", return_value=chat_enabled), \
                    patch("apps.ai_core.staging_policy.actor_allowed", return_value=actor), \
                    patch("apps.ai_core.production_policy.production_actor_allowed", return_value=actor), \
                    patch("apps.ai_core.chat_page.history_available_for",
                          side_effect=lambda u, h=history: h and getattr(u, "is_authenticated", False)), \
                    patch("apps.ai_core.views_global.global_ai_available", return_value=global_ai):
                chat, hist = chat_navigation_state(user, chat_entry=config_views._ai_chat_available_for)
                got = "AI_ASSISTANT_LINK" if chat else "HISTORY_LINK" if hist else "NO_CHAT_LINK"
                self.assertEqual(got, expected)
                snapshot = build_snapshot(self.request_for(user))
                chat_entry, history_entry = snapshot.get("ui.ai.chat"), snapshot.get("ui.ai.chat_history")
                self.assertEqual(chat_entry.admission is Admission.ENTRY_OFFERED, expected == "AI_ASSISTANT_LINK")
                self.assertEqual(history_entry.admission is Admission.READ_ONLY, history and auth)
                if expected != "AI_ASSISTANT_LINK":
                    self.assertIsNone(chat_entry.destination)
                if not auth:
                    self.assertIs(chat_entry.admission, Admission.DENIED)
                    self.assertIs(history_entry.admission, Admission.DENIED)

    def test_image_rows_8(self):
        for row in IMAGE_ROWS:
            auth, preview, studio = row
            expected = auth and (preview or studio)
            user = self.user if auth else AnonymousUser()
            with self.subTest(row=row), \
                    patch("apps.ai_core.image_generation.page.production_studio_preview_allowed",
                          return_value=preview), \
                    patch("apps.ai_core.image_generation.page.image_studio_allowed", return_value=studio):
                self.assertIs(config_views._image_studio_available_for(user), expected)
                entry = build_snapshot(self.request_for(user)).get("ui.ai.image_studio")
                self.assertEqual(entry.admission is Admission.ENTRY_OFFERED, expected)
                if not expected:
                    self.assertIsNone(entry.destination)

    def test_music_rows_4(self):
        for row in MUSIC_ROWS:
            flag, auth = row
            user = self.user if auth else AnonymousUser()
            with self.subTest(row=row), override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=flag):
                snapshot = build_snapshot(self.request_for(user))
                for pid in ("ui.music.studio", "ui.music.core_v2"):
                    entry = snapshot.get(pid)
                    self.assertIs(entry.readiness, Readiness.FOUNDATION)
                    self.assertIs(entry.admission, Admission.DENIED)
                    self.assertIsNone(entry.destination)
                    self.assertIsNone(entry.read_only_destination)
