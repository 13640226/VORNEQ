"""Index V11: public static preview, no provider or operational admission."""
from html.parser import HTMLParser
from django.test import TestCase
from django.urls import reverse
from django.utils import translation
from config.tests.test_homepage_v3 import NoProviderMixin, DEV_AI


class MusicSectionParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_section = False
        self.tags = []
    def handle_starttag(self, tag, attrs):
        if tag == "section" and "data-vq-music-foundation" in dict(attrs):
            self.in_section = True
        if self.in_section:
            self.tags.append((tag, dict(attrs)))
    def handle_endtag(self, tag):
        if tag == "section" and self.in_section:
            self.in_section = False


class IndexV11Tests(NoProviderMixin, TestCase):
    def test_preview_has_no_operational_controls(self):
        with translation.override("en"):
            response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn("data-vq-index-v11", html)
        self.assertIn("Music Core V2", html)
        self.assertIn("Music Studio", html)
        self.assertIn("data-vq-music-studio-foundation", html)
        self.assertIn("MIDI, MusicXML and native score export are service foundations, not interactive tools.", html)
        self.assertIn("Interactive music studio, playback and file intake are not available.", html)
        p = MusicSectionParser()
        p.feed(html)
        self.assertTrue(p.tags)
        for tag, attrs in p.tags:
            self.assertNotIn(tag, {"a", "button", "input", "form", "audio", "video", "iframe"})
            self.assertNotIn("href", attrs if tag != "use" else {})
        self.assertEqual(html.count("<h1"), 1)
        self.assertNotIn(reverse("ai_core:chat"), html)

    def test_localization(self):
        for lang, title, direction in (
            ("fa", "فضای کار خلاقانه", "rtl"),
            ("de", "Kreativer Arbeitsbereich", "ltr"),
            ("en", "Creative workspace", "ltr"),
        ):
            with translation.override(lang):
                response = self.client.get(reverse("home"))
            self.assertContains(response, title)
            self.assertContains(response, 'dir="'+direction+'"')
