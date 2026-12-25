"""V12-B3: synthetic native music continuity, no provider or live service."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import NoReverseMatch, reverse
from django.utils import timezone, translation

from apps.music_studio import services
from apps.music_studio.models import MusicArtifact, MusicProject, MusicScoreVersion
from apps.music_studio.vorneq_app import register
from apps.platform_shell.presentation.contract import Admission, CapabilityPresentation, Readiness, Reason
from apps.platform_shell.presentation.music_continuity import music_continuation
from apps.platform_shell.presentation.snapshot import PresentationSnapshot, build_snapshot, REQUEST_ATTRIBUTE
from apps.platform_shell.registry import PlatformRegistry, registry
from config.tests.test_homepage_v3 import NoProviderMixin, home_fragment
from config.tests.test_index_v11_1b import Tree, assert_navigation_only


FLAGS = dict(VORNEQ_MUSIC_STUDIO_ENABLED=True, VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=True)
URLS = "apps.music_studio.tests.urls"


@override_settings(ROOT_URLCONF=URLS, **FLAGS)
class IndexV12B3Tests(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.alice = User.objects.create_user(username="index-b3-alice")
        cls.bob = User.objects.create_user(username="index-b3-bob")
        cls.alice_projects = []
        now = timezone.now()
        for i in range(5):
            p = MusicProject.objects.create(owner=cls.alice, title=f"ALICE-{i}")
            MusicProject.objects.filter(pk=p.pk).update(updated_at=now + timedelta(seconds=i))
            cls.alice_projects.append(p.pk)
        MusicProject.objects.filter(pk=cls.alice_projects[-1]).update(title="<script>ALICE-LATEST</script>")
        cls.bob_project = MusicProject.objects.create(owner=cls.bob, title="BOB-PRIVATE-MUSIC")

    def snapshot_registry(self, *, registered=True):
        target = PlatformRegistry()
        for manifest in registry.all():
            if manifest.slug != "music-studio":
                target.register(manifest)
        if registered:
            self.assertTrue(register(target))
        return target

    def request(self, user, *, registered=True):
        request = RequestFactory().get("/")
        request.user = user
        setattr(request, REQUEST_ATTRIBUTE, build_snapshot(
            request, registry=self.snapshot_registry(registered=registered)))
        return request

    def test_domain_summary_is_bounded_owner_only_metadata_one_query(self):
        with CaptureQueriesContext(connection) as queries:
            rows = services.home_recent_projects(self.alice)
        self.assertEqual(len(queries), 1)
        sql = queries[0]["sql"].lower()
        self.assertIn("limit 3", sql)
        self.assertNotIn("score_json", sql)
        self.assertNotIn("music_score_version", sql)
        self.assertNotIn("music_artifact", sql)
        self.assertEqual([row.pk for row in rows], self.alice_projects[-1:-4:-1])
        self.assertEqual([row.pk for row in services.home_recent_projects(self.bob)], [self.bob_project.pk])

    def test_domain_summary_requires_both_flags_and_authenticated_owner(self):
        with self.assertNumQueries(0), self.assertRaises(services.NotFound):
            services.home_recent_projects(AnonymousUser())
        for service, workspace in ((False, False), (False, True), (True, False)):
            with self.subTest(service=service, workspace=workspace), override_settings(
                VORNEQ_MUSIC_STUDIO_ENABLED=service, VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=workspace
            ), self.assertNumQueries(0), self.assertRaises(services.StudioDisabled):
                services.home_recent_projects(self.alice)

    def test_projection_denied_missing_and_revoked_never_reads_projects(self):
        offered = self.request(self.alice)
        missing = self.request(self.alice, registered=False)
        guest = self.request(AnonymousUser())
        stale = self.request(self.alice)
        setattr(stale, REQUEST_ATTRIBUTE, PresentationSnapshot((
            CapabilityPresentation("ui.app.music-studio", "music-studio", "Music Studio", "app",
                                   Readiness.RESTRICTED_PREVIEW, Admission.UNKNOWN,
                                   Reason.RELEASE_EVIDENCE_STALE, None, None, True, False),
        )))
        with patch("apps.music_studio.services.home_recent_projects",
                   side_effect=AssertionError("unexpected project read")) as read:
            for request in (guest, missing, stale):
                self.assertIsNone(music_continuation(request).url)
            for service, workspace in ((False, False), (False, True), (True, False)):
                with override_settings(VORNEQ_MUSIC_STUDIO_ENABLED=service,
                                       VORNEQ_MUSIC_STUDIO_WORKSPACE_ENABLED=workspace):
                    self.assertIsNone(music_continuation(offered).url)
            with patch("apps.platform_shell.presentation.music_continuity.reverse",
                       side_effect=NoReverseMatch):
                self.assertIsNone(music_continuation(offered).url)
            read.assert_not_called()

    def test_projection_rejects_wrong_admitted_destination_and_missing_detail_route(self):
        request = self.request(self.alice)
        wrong = self.request(self.alice)
        setattr(wrong, REQUEST_ATTRIBUTE, PresentationSnapshot((
            CapabilityPresentation("ui.app.music-studio", "music-studio", "Music Studio", "app",
                                   Readiness.RESTRICTED_PREVIEW, Admission.ENTRY_OFFERED,
                                   Reason.NONE, reverse("home"), None, True, False),
        )))
        with patch("apps.music_studio.services.home_recent_projects") as read:
            self.assertIsNone(music_continuation(wrong).url)
            read.assert_not_called()

        def only_list(name, **kwargs):
            if name == "music_studio:list":
                return reverse(name)
            raise NoReverseMatch

        with patch("apps.platform_shell.presentation.music_continuity.reverse", side_effect=only_list):
            result = music_continuation(request)
        self.assertIsNone(result.url)
        self.assertEqual(result.projects, ())

    def test_real_rendered_continuity_is_separate_localized_escaped_and_owner_bound(self):
        target = self.snapshot_registry()
        self.client.force_login(self.alice)
        before = (MusicProject.objects.count(), MusicScoreVersion.objects.count(), MusicArtifact.objects.count())
        with patch("apps.platform_shell.presentation.snapshot.build_snapshot",
                   side_effect=lambda request: build_snapshot(request, registry=target)):
            for lang in ("en", "de", "fa"):
                with self.subTest(lang=lang), translation.override(lang):
                    response = self.client.get(reverse("home"))
                    self.assertEqual(response.status_code, 200)
                    html = response.content.decode()
                    tree = Tree(home_fragment(html))
                    links = [a["href"] for t, a, _ in tree.nodes if t == "a" and "data-vq-music-recent-project" in a]
                    self.assertEqual(links, [reverse("music_studio:project", kwargs={"project_id": pk})
                                             for pk in self.alice_projects[-1:-4:-1]])
                    self.assertContains(response, "&lt;script&gt;ALICE-LATEST&lt;/script&gt;")
                    self.assertNotContains(response, "<script>ALICE-LATEST</script>")
                    self.assertNotContains(response, "BOB-PRIVATE-MUSIC")
                    self.assertNotContains(response, "ALICE-0")
                    self.assertNotContains(response, "ALICE-1")
                    self.assertContains(response, reverse("documents:list"))
                    self.assertContains(response, reverse("notes:list"))
                    self.assertContains(response, reverse("documents:create"))
                    self.assertContains(response, reverse("notes:create"))
                    self.assertContains(response, reverse("platform_shell:personal_home"))
                    self.assertNotContains(response, "Interactive music studio, playback and file intake are not available.")
                    self.assertEqual(sum("data-state" in a for _, a, _ in tree.nodes), 11)
                    for tag, attrs, ancestors in tree.nodes:
                        if any("data-vq-music-foundation" in a for _, a in ancestors):
                            self.assertNotIn(tag, {"a", "button", "form", "input", "audio", "video", "iframe"})
                        if "data-vq-music-recent-project" in attrs:
                            self.assertTrue(any("data-vq-personal-workspace" in a for _, a in ancestors))
                    assert_navigation_only(self, home_fragment(html))
            self.client.force_login(self.bob)
            response = self.client.get(reverse("home"))
            self.assertContains(response, "BOB-PRIVATE-MUSIC")
            self.assertNotContains(response, "ALICE-LATEST")
            self.assertEqual(self.client.get(reverse("music_studio:project",
                kwargs={"project_id": self.alice_projects[-1]})).status_code, 404)
        self.assertEqual(before, (MusicProject.objects.count(), MusicScoreVersion.objects.count(), MusicArtifact.objects.count()))

    def test_missing_startup_registration_and_guest_hide_all_music_continuity(self):
        target = self.snapshot_registry(registered=False)
        with patch("apps.platform_shell.presentation.snapshot.build_snapshot",
                   side_effect=lambda request: build_snapshot(request, registry=target)), patch(
                   "apps.music_studio.services.home_recent_projects",
                   side_effect=AssertionError("unauthorized project read")) as read:
            for user in (None, self.alice):
                if user is not None:
                    self.client.force_login(user)
                response = self.client.get(reverse("home"))
                self.assertNotContains(response, "data-vq-music-continuation")
                self.assertNotContains(response, "ALICE-LATEST")
                self.assertNotContains(response, reverse("music_studio:list"))
            read.assert_not_called()

    def test_v12_b3_localized_music_continuation_heading(self):
        target = self.snapshot_registry()
        self.client.force_login(self.alice)
        expected = {"en": "Music Studio", "de": "Musikstudio", "fa": "استودیو موسیقی"}
        with patch("apps.platform_shell.presentation.snapshot.build_snapshot",
                   side_effect=lambda request: build_snapshot(request, registry=target)):
            for lang, label in expected.items():
                with self.subTest(lang=lang), translation.override(lang):
                    response = self.client.get(reverse("home"))
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(translation.gettext("Music Studio"), label)
                    self.assertContains(
                        response,
                        '<h3 class="vq-ix10-section__title" id="vq-ix12-music-continue-title">'
                        + label + "</h3>",
                        html=True,
                    )

