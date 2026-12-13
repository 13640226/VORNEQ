"""MUSIC-STUDIO-02A: studio shell and project workspace (views, flag, isolation, security)."""
import hashlib
from dataclasses import replace

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.midi import export_midi
from apps.ai_core.music_core import MusicTime, SoundingPitch, serialize
from apps.ai_core.music_core.automation import AutomationLane, AutomationPoint, AutomationTarget
from apps.ai_core.music_core.compat import from_c01
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.music_studio import services as s
from apps.music_studio import vorneq_app
from apps.music_studio.models import MusicArtifact, MusicProject, MusicScoreVersion
from apps.platform_shell.registry import PlatformRegistry
from apps.platform_shell.registry import registry as live_registry

URLS = "apps.music_studio.tests.urls"
SPEC = cm.ComposeSpec("D minor", "ambient", 90, 8, seed=11)
COMPOSE = {"key": "D minor", "style": "ambient", "tempo_bpm": "90", "bars": "8", "meter": "4", "seed": "11"}


def url(name, **kw):
    with translation.override("en"):
        return reverse(f"music_studio:{name}", kwargs=kw or None)


def fetch(client, version_id, kind):
    """UI flow: POST prepares the artifact (once), GET downloads it."""
    r = client.post(url("export", version_id=version_id, kind=kind))
    assert r.status_code == 302 and r["Location"] == url("download", version_id=version_id, kind=kind), r
    return client.get(r["Location"])


@override_settings(ROOT_URLCONF=URLS)
class FlagOffTests(TestCase):
    """Default: the studio does not exist for anyone, signed in or not."""

    @classmethod
    def setUpTestData(cls):
        cls.alice = get_user_model().objects.create_user("ms02-off")

    def test_flag_default_off_everything_404_without_login_redirect(self):
        project = MusicProject.objects.create(owner=self.alice, title="Hidden")
        targets = [("get", url("list")), ("post", url("list")), ("get", url("project", project_id=project.pk)),
                   ("post", url("compose", project_id=project.pk)), ("post", url("delete", project_id=project.pk))]
        for authenticated in (False, True):
            if authenticated:
                self.client.force_login(self.alice)
            for method, target in targets:
                with self.subTest(authenticated=authenticated, target=target, method=method):
                    self.assertEqual(getattr(self.client, method)(target).status_code, 404)
        self.assertTrue(MusicProject.objects.filter(pk=project.pk).exists())

    def test_not_registered_in_platform_shell_when_off(self):
        self.assertIsNone(live_registry.get("music-studio"))
        target = PlatformRegistry()
        self.assertFalse(vorneq_app.register(target))
        self.assertIsNone(target.get("music-studio"))

    @override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True, VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=False)
    def test_legacy_service_gate_alone_never_exposes_workspace(self):
        target = PlatformRegistry()
        self.assertFalse(vorneq_app.register(target))
        self.assertIsNone(target.get("music-studio"))
        self.assertEqual(self.client.get(url("list")).status_code, 404)
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(url("list")).status_code, 404)

    @override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=True, VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True)
    def test_registered_with_route_and_nav_when_on(self):
        target = PlatformRegistry()
        self.assertTrue(vorneq_app.register(target))
        manifest = target.get("music-studio")
        self.assertEqual((manifest.route_prefix, manifest.url_name, manifest.requires_authentication),
                         ("music/", "music_studio:list", True))


@override_settings(ROOT_URLCONF=URLS, VORNEQ_MUSIC_STUDIO_ENABLED=True,
                   VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True)
class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user("ms02-alice")
        cls.bob = User.objects.create_user("ms02-bob")

    def setUp(self):
        self.client.force_login(self.alice)

    # ---- acceptance path: create, compose, view, export, delete
    def test_full_project_lifecycle(self):
        r = self.client.post(url("list"), {"title": "  Night Song "})
        project = MusicProject.objects.get(owner=self.alice)
        self.assertRedirects(r, url("project", project_id=project.pk), fetch_redirect_response=False)
        self.assertEqual(project.title, "Night Song")
        self.assertContains(self.client.get(url("list")), "Night Song")

        r = self.client.post(url("compose", project_id=project.pk), COMPOSE)
        v1 = MusicScoreVersion.objects.get(project=project)
        self.assertRedirects(r, url("version", version_id=v1.pk), fetch_redirect_response=False)
        page = self.client.get(url("version", version_id=v1.pk))
        self.assertEqual(page.status_code, 200)
        notes = sum(len(t.notes) for t in compose(SPEC).tracks)
        self.assertEqual(page.context["summary"].notes, notes)
        self.assertContains(page, v1.digest)

        midi = fetch(self.client, v1.pk, "midi")
        self.assertEqual(midi.status_code, 200)
        self.assertEqual(midi.content, export_midi(compose(SPEC)))
        self.assertEqual(midi["Content-Disposition"], 'attachment; filename="night-song-v1.mid"')
        self.assertEqual(midi["X-Content-Type-Options"], "nosniff")
        self.assertEqual(midi["X-VORNEQ-Export-SHA256"], hashlib.sha256(midi.content).hexdigest())
        self.assertIn("no-store", midi["Cache-Control"])
        for kind in ("musicxml", "v2json"):
            self.assertEqual(fetch(self.client, v1.pk, kind).status_code, 200)
        self.assertEqual(MusicArtifact.objects.filter(version=v1).count(), 3)

        # second compose = new immutable version with parent chain; v1 unchanged
        self.client.post(url("compose", project_id=project.pk), {**COMPOSE, "seed": "12"})
        v2 = MusicScoreVersion.objects.get(project=project, number=2)
        self.assertEqual(v2.parent_version_id, v1.core_version_id)
        again = self.client.get(url("download", version_id=v1.pk, kind="midi"))
        self.assertEqual(again.content, midi.content)
        history = self.client.get(url("project", project_id=project.pk))
        self.assertEqual([v.number for v in history.context["versions"]], [2, 1])

        r = self.client.post(url("delete", project_id=project.pk), {"confirm_title": "Night Song"})
        self.assertRedirects(r, url("list"), fetch_redirect_response=False)
        self.assertFalse(MusicProject.objects.filter(pk=project.pk).exists())
        self.assertFalse(MusicScoreVersion.objects.filter(project_id=project.pk).exists())
        self.assertFalse(MusicArtifact.objects.filter(version__project_id=project.pk).exists())

    def test_delete_requires_exact_title(self):
        project = s.create_project(self.alice, "Keep Me")
        self.client.post(url("delete", project_id=project.pk), {"confirm_title": "keep me"})
        self.assertTrue(MusicProject.objects.filter(pk=project.pk).exists())

    def test_rename_keeps_export_title_snapshot(self):
        project = s.create_project(self.alice, "First")
        v = s.compose_version(self.alice, project.pk, SPEC)
        self.client.post(url("rename", project_id=project.pk), {"title": "Second"})
        project.refresh_from_db()
        self.assertEqual(project.title, "Second")
        r = fetch(self.client, v.pk, "midi")
        self.assertEqual(r["Content-Disposition"], 'attachment; filename="first-v1.mid"')

    # ---- owner isolation: other user's objects are 404 (never 403) and untouched
    def test_other_users_objects_are_404_and_unchanged(self):
        project = s.create_project(self.bob, "Bob Only")
        v = s.compose_version(self.bob, project.pk, SPEC)
        cases = [("get", url("project", project_id=project.pk), {}),
                 ("post", url("rename", project_id=project.pk), {"title": "pwned"}),
                 ("post", url("compose", project_id=project.pk), COMPOSE),
                 ("post", url("delete", project_id=project.pk), {"confirm_title": "Bob Only"}),
                 ("get", url("version", version_id=v.pk), {}),
                 ("get", url("download", version_id=v.pk, kind="midi"), {}),
                 ("post", url("export", version_id=v.pk, kind="midi"), {})]
        for method, target, data in cases:
            with self.subTest(target=target):
                self.assertEqual(getattr(self.client, method)(target, data).status_code, 404)
        project.refresh_from_db()
        self.assertEqual(project.title, "Bob Only")
        self.assertEqual(project.versions.count(), 1)
        self.assertFalse(MusicArtifact.objects.filter(version=v).exists())
        self.assertNotContains(self.client.get(url("list")), "Bob Only")

    def test_anonymous_redirected_to_login(self):
        self.client.logout()
        r = self.client.get(url("list"))
        self.assertEqual(r.status_code, 302)
        self.assertIn("login", r["Location"])

    # ---- HTTP method and CSRF discipline
    def test_mutations_are_post_only(self):
        project = s.create_project(self.alice, "Methods")
        for name in ("rename", "compose", "delete"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(url(name, project_id=project.pk)).status_code, 405)
        v = s.compose_version(self.alice, project.pk, SPEC)
        self.assertEqual(self.client.get(url("export", version_id=v.pk, kind="midi")).status_code, 405)
        self.assertEqual(self.client.post(url("download", version_id=v.pk, kind="midi")).status_code, 405)
        self.assertFalse(MusicArtifact.objects.filter(version=v).exists())
        self.assertEqual(self.client.put(url("list")).status_code, 405)
        self.assertTrue(MusicProject.objects.filter(pk=project.pk).exists())

    def test_csrf_enforced(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.alice)
        project = s.create_project(self.alice, "CSRF")
        self.assertEqual(client.post(url("list"), {"title": "x"}).status_code, 403)
        self.assertEqual(client.post(url("delete", project_id=project.pk), {"confirm_title": "CSRF"}).status_code, 403)
        v = s.compose_version(self.alice, project.pk, SPEC)
        self.assertEqual(client.post(url("export", version_id=v.pk, kind="midi")).status_code, 403)
        self.assertFalse(MusicArtifact.objects.filter(version=v).exists())
        self.assertTrue(MusicProject.objects.filter(pk=project.pk).exists())
        page = client.get(url("project", project_id=project.pk))
        body = page.content.decode()
        self.assertGreaterEqual(body.count('method="post"'), 3)
        self.assertEqual(body.count("csrfmiddlewaretoken"), body.count('method="post"'))

    # ---- XSS: titles are escaped everywhere
    def test_title_is_escaped(self):
        evil = '<script>alert(1)</script>"><img src=x onerror=alert(2)>'
        project = s.create_project(self.alice, evil)
        v = s.compose_version(self.alice, project.pk, SPEC)
        for target in (url("list"), url("project", project_id=project.pk), url("version", version_id=v.pk)):
            with self.subTest(target=target):
                body = self.client.get(target).content.decode()
                self.assertNotIn("<script>alert(1)</script>", body)
                self.assertNotIn("<img src=x", body)
                self.assertIn("&lt;script&gt;", body)
        r = fetch(self.client, v.pk, "midi")
        self.assertRegex(r["Content-Disposition"], r'^attachment; filename="[a-z0-9-]+-v1\.mid"$')

    # ---- input validation and resource limits
    def test_invalid_inputs_rejected_without_side_effects(self):
        for title in ("", "   ", "x" * 121, "bad\x00title", "bad\x07bell"):
            with self.subTest(title=repr(title)):
                self.assertEqual(self.client.post(url("list"), {"title": title}).status_code, 400)
        self.assertFalse(MusicProject.objects.filter(owner=self.alice).exists())
        project = s.create_project(self.alice, "Inputs")
        bad = [{"bars": "0"}, {"bars": str(cm.MAX_BARS + 1)}, {"tempo_bpm": "19"}, {"tempo_bpm": "401"},
               {"meter": "5"}, {"style": "metal"}, {"key": "H major"}, {"seed": "-1"}, {"seed": str(2**31)}]
        for change in bad:
            with self.subTest(change=change):
                self.assertEqual(self.client.post(url("compose", project_id=project.pk),
                                                  {**COMPOSE, **change}).status_code, 400)
        self.assertEqual(project.versions.count(), 0)
        self.assertEqual(self.client.get(url("download", version_id=project.pk, kind="midi")).status_code, 404)

    @override_settings(VORNEQ_MUSIC_STUDIO_MAX_PROJECTS=2, VORNEQ_MUSIC_STUDIO_MAX_VERSIONS=2)
    def test_resource_limits(self):
        for i in range(2):
            s.create_project(self.alice, f"P{i}")
        self.assertEqual(self.client.post(url("list"), {"title": "P3"}).status_code, 409)
        self.assertEqual(MusicProject.objects.filter(owner=self.alice).count(), 2)
        s.create_project(self.bob, "Bob unaffected")
        project = MusicProject.objects.filter(owner=self.alice).first()
        for seed in ("1", "2"):
            self.client.post(url("compose", project_id=project.pk), {**COMPOSE, "seed": seed})
        self.assertEqual(self.client.post(url("compose", project_id=project.pk),
                                          {**COMPOSE, "seed": "3"}).status_code, 409)
        self.assertEqual(project.versions.count(), 2)
        # re-composing an identical piece is idempotent, not a new version
        r = self.client.post(url("compose", project_id=project.pk), {**COMPOSE, "seed": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(project.versions.count(), 2)

    def test_unknown_export_kind_404(self):
        project = s.create_project(self.alice, "Kinds")
        v = s.compose_version(self.alice, project.pk, SPEC)
        self.assertEqual(self.client.get(url("download", version_id=v.pk, kind="wav")).status_code, 404)

    # ---- V2 data is never silently narrowed
    def test_unrepresentable_v2_export_redirects_with_message_and_v2json_works(self):
        project = s.create_project(self.alice, "Micro")
        base = from_c01(compose(SPEC), Provenance("USER_AUTHORED", OwnerRef("user", f"user-{self.alice.pk}")))
        tr = base.tracks[0]
        ev = tr.events[0]
        changed = replace(tr, events=(replace(ev, payload=replace(ev.payload, sounding=SoundingPitch.from_midi(60, 25))),)
                          + tr.events[1:],
                          automation=(AutomationLane("cc1", AutomationTarget("CC", 1),
                                                     (AutomationPoint(MusicTime.of(0), 64),)),))
        score = replace(base, tracks=(changed,) + base.tracks[1:])
        v = s.save_score_version(self.alice, project.pk, score)
        r = self.client.post(url("export", version_id=v.pk, kind="midi"))
        self.assertRedirects(r, url("version", version_id=v.pk), fetch_redirect_response=False)
        page = self.client.get(url("version", version_id=v.pk))
        self.assertContains(page, "V2 JSON")
        self.assertEqual(page.context["summary"].tracks[0].automation_lanes, 1)
        js = fetch(self.client, v.pk, "v2json")
        self.assertEqual(serialize.loads(js.content).score, score)
        self.assertFalse(MusicArtifact.objects.filter(version=v, kind="midi").exists())

    # ---- bounded memory: list pages never load score payloads
    def test_history_does_not_load_score_payload(self):
        project = s.create_project(self.alice, "Lazy")
        s.compose_version(self.alice, project.pk, SPEC)
        versions = s.project_versions(self.alice, project.pk)
        self.assertIn("score_json", versions[0].get_deferred_fields())
        row = s.get_version_row(self.alice, versions[0].pk)
        self.assertIn("score_json", row.get_deferred_fields())
        self.assertTrue(all("content" in a.get_deferred_fields() for a in s.version_artifacts(row)))

    def test_sidebar_link_only_when_registered(self):
        from unittest import mock
        self.assertNotContains(self.client.get(url("list")), 'href="/en/music/"')
        with mock.patch.dict(live_registry._apps, {"music-studio": vorneq_app.MANIFEST}):
            page = self.client.get(url("list"))
        self.assertContains(page, 'href="/en/music/" aria-current="page"')

    # ---- i18n / RTL
    def test_persian_is_rtl_and_german_ltr(self):
        project = s.create_project(self.alice, "Sprachen")
        for lang, direction in (("fa", "rtl"), ("de", "ltr"), ("en", "ltr")):
            with self.subTest(lang=lang), translation.override(lang):
                target = reverse("music_studio:project", kwargs={"project_id": project.pk})
                self.assertTrue(target.startswith(f"/{lang}/music/"))
                body = self.client.get(target).content.decode()
                self.assertIn(f'dir="{direction}"', body)
        with translation.override("fa"):
            self.assertContains(self.client.get(reverse("music_studio:list")), "پروژه‌های موسیقی من")
        with translation.override("de"):
            self.assertContains(self.client.get(reverse("music_studio:list")), "Meine Musikprojekte")

    def test_large_score_version_page_is_bounded(self):
        """100k-note V2 score: the page renders per-track facts, never one element per note."""
        from apps.ai_core.music_core import (InstrumentAssignment, KeyMap, KeyPoint, MeterMap, MeterPoint,
                                             MusicEvent, NoteEvent, Score, TempoMap, TempoPoint, Track, ZERO)
        owner = OwnerRef("user", f"user-{self.alice.pk}")
        tracks = tuple(
            Track("t%02d" % k, "Track %d" % k, "vorneq:role:generic", "AUTHORED", InstrumentAssignment(k % 16, k),
                  tuple(MusicEvent(MusicTime.of(i, 4), NoteEvent(SoundingPitch.from_midi(24 + k * 5, 0),
                                                                MusicTime.of(1, 8), 1 + (i % 127)))
                        for i in range(6250)))
            for k in range(16))
        score = Score("Big", Provenance("USER_AUTHORED", owner), MusicTime.of(6250 // 4 + 4),
                      TempoMap((TempoPoint(ZERO, 140000),)), MeterMap((MeterPoint(ZERO, 4, 4),)),
                      KeyMap((KeyPoint(ZERO, "C major"),)), tracks)
        project = s.create_project(self.alice, "Big")
        v = s.save_score_version(self.alice, project.pk, score)
        page = self.client.get(url("version", version_id=v.pk))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context["summary"].notes, 100000)
        self.assertEqual(page.content.decode().count("<tr>"), 1 + 16)
        self.assertLess(len(page.content), 200_000)
        history = self.client.get(url("project", project_id=project.pk))
        self.assertLess(len(history.content), 200_000)
