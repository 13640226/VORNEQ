"""ACCOUNT-01: closing, restoring and erasing the own account."""
from datetime import timedelta
from io import StringIO
from unittest import mock
from uuid import uuid4

from allauth.account.models import EmailAddress
from axes.models import AccessLog
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.ai_core.models import AIChatJob, AIConversation, AIImageJob, AIMessage
from apps.audit.models import AuditEvent
from apps.core import account_deletion as service
from apps.core.models import Artifact, Entitlement, Identity, IdentityHandle
from apps.core.services.registry import register_user_identity
from apps.documents.models import Document, DocumentAccess, DocumentAuditLog, RetentionHold
from apps.documents.services import DocumentService
from apps.memory.models import MemoryRecord
from apps.music_studio.models import MusicProject
from apps.notes.models import Note
from apps.notes.services import NoteService
from apps.profiles.models import UserProfile
from marketplace.models import Product

User = get_user_model()
URL = "/de/profile/delete/"
WORD = uuid4().hex
LATER = timedelta(days=15)


def person(name, **extra):
    user = User.objects.create_user(name, f"{name}@example.org", WORD, first_name=name.title(), **extra)
    EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
    register_user_identity(user)
    return user


@override_settings(VORNEQ_ACCOUNT_DELETION_ENABLED=True)
class PageTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = person("anna")
        self.client.force_login(self.user)

    def test_switched_off_page_and_link_do_not_exist(self):
        with override_settings(VORNEQ_ACCOUNT_DELETION_ENABLED=False):
            self.assertEqual(self.client.get(URL).status_code, 404)
            self.assertEqual(self.client.post(URL, {"confirmation": WORD}).status_code, 404)
            self.assertNotContains(self.client.get("/de/profile/"), URL)
        self.assertContains(self.client.get("/de/profile/"), URL)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_visitors_have_to_sign_in(self):
        self.client.logout()
        self.assertRedirects(self.client.get(URL), f"/de/accounts/login/?next={URL}")

    def test_page_is_translated_and_not_cached(self):
        for lang, title in (("de", "Konto löschen"), ("fa", "حذف حساب"), ("en", "Delete account")):
            response = self.client.get(f"/{lang}/profile/delete/")
            self.assertContains(response, title)
            self.assertContains(response, "14")
            self.assertIn("no-store", response["Cache-Control"])

    def test_research_projects_are_named_among_what_is_deleted(self):
        for lang, words in (("de", "Forschungsprojekte"), ("fa", "پروژه‌های پژوهشی"), ("en", "research projects")):
            self.assertContains(self.client.get(f"/{lang}/profile/delete/"), words)

    def test_wrong_confirmation_changes_nothing(self):
        response = self.client.post(URL, {"confirmation": "wrong"})
        self.assertContains(response, "Dieses Passwort ist nicht richtig.")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)
        self.assertFalse(AuditEvent.objects.filter(event_name=service.REQUESTED).exists())

    def test_guessing_is_limited(self):
        codes = [self.client.post(URL, {"confirmation": "wrong"}).status_code for _ in range(12)]
        self.assertEqual(codes[-1], 429)
        self.assertEqual(self.client.post(URL, {"confirmation": WORD}).status_code, 429)
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_confirmed_request_closes_the_account_everywhere(self):
        other = self.client_class()
        other.force_login(self.user)
        response = self.client.post(URL, {"confirmation": WORD})
        self.assertContains(response, "Ihr Konto ist geschlossen")
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        for client in (self.client, other):
            self.assertEqual(client.get("/de/profile/").status_code, 302)
        event = AuditEvent.objects.get(event_name=service.REQUESTED)
        self.assertEqual((event.target["identifier"], event.metadata), (self.user.pk, {"grace_days": 14}))

    def test_account_without_password_confirms_with_the_username(self):
        self.user.set_unusable_password()
        self.user.save()
        self.client.force_login(self.user)
        self.assertContains(self.client.post(URL, {"confirmation": "bob"}), "nicht Ihr Benutzername")
        self.assertContains(self.client.post(URL, {"confirmation": "anna"}), "Ihr Konto ist geschlossen")

    def test_staff_and_published_products_are_blocked(self):
        product = Product.objects.create(seller=self.user, title="P", status=Product.STATUS_APPROVED, is_published=True)
        self.assertContains(self.client.post(URL, {"confirmation": WORD}), "vom Marktplatz genommen")
        Product.objects.filter(pk=product.pk).update(is_published=False)
        Entitlement.objects.create(user=person("buyer"), product=product)
        self.assertContains(self.client.post(URL, {"confirmation": WORD}), "vom Marktplatz genommen")
        for field in ("is_staff", "is_superuser"):
            User.objects.filter(pk=self.user.pk).update(
                **{"is_staff": False, "is_superuser": False, field: True})
            self.assertContains(self.client.post(URL, {"confirmation": WORD}), "Verwaltungsrechten")
        self.assertNotContains(self.client.get(URL), "sofort geschlossen")
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_active)

    def test_files_on_the_web_server_are_removed_with_the_request(self):
        profile = UserProfile.objects.create(user=self.user)
        profile.avatar.save("a.png", ContentFile(b"x"))
        storage, name = profile.avatar.storage, profile.avatar.name
        self.assertTrue(storage.exists(name))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(URL, {"confirmation": WORD})
        self.assertFalse(storage.exists(name))
        profile.refresh_from_db()
        self.assertFalse(profile.avatar)


class CoverageTests(TestCase):
    """A new model that points to an account needs a decision here and in the service."""

    KNOWN = {
        # erased, or emptied and kept
        "account.EmailAddress", "socialaccount.SocialAccount", "marketplace.Product", "core.Entitlement",
        "profiles.UserProfile", "documents.Document", "documents.DocumentAccess", "ai_core.AIConversation",
        "ai_core.AIImageJob", "memory.MemoryConsent", "memory.MemoryRecord", "music_studio.MusicProject",
        "core.IdentityHandle", "admin.LogEntry", "research.ResearchProject",
        # kept, points to the nameless placeholder
        "ai_core.AIChatJob", "marketplace.ProductReview", "core.Reputation", "core.ReputationHistory",
        "core.ContextualReputation", "core.QualitySignal", "core.ArtifactBinding", "core.UserIdentity",
        "core.ArtifactIdentityRole", "documents.DocumentAuditLog", "documents.RetentionHold",
        "verification.VerificationRequest", "verification.VerificationResult", "evidence.Claim",
        "evidence.Evidence", "evidence.EvidenceRelation", "evidence.Perspective", "evidence.ClaimPerspective",
        "evidence.Critique", "evidence.ContentVersion", "evidence.Prediction", "evidence.PredictionResolution",
        "evidence.Dispute",
    }

    def test_every_relation_to_an_account_is_known(self):
        found = {relation.related_model._meta.label for model in (User, Identity)
                 for relation in model._meta.related_objects}
        self.assertEqual(found - self.KNOWN, set())


class ErasureTests(TestCase):
    def setUp(self):
        self.user, self.other = person("anna"), person("bert")
        self.identity = Identity.objects.get(user_binding__user=self.user)
        self.document = DocumentService.create_document(user=self.user, title="GEHEIM-D", content="GEHEIM", tags=["GEHEIM"])
        DocumentService.share_document(user=self.user, document_id=self.document.pk, collaborator=self.other, role="viewer")
        self.foreign = DocumentService.create_document(user=self.other, title="Berts Dokument", content="bleibt")
        DocumentService.share_document(user=self.other, document_id=self.foreign.pk, collaborator=self.user, role="editor")
        NoteService.create_note(user=self.user, title="GEHEIM-N", content="GEHEIM")
        NoteService.create_note(user=self.other, title="Berts Notiz", content="bleibt")
        for owner in (self.user, self.other):
            talk = AIConversation.objects.create(owner=owner, title="GEHEIM-T")
            AIMessage.objects.create(conversation=talk, sequence=1, role="user", content="GEHEIM")
            MemoryRecord.objects.create(owner=owner, content="GEHEIM", content_hash="h", search_text="GEHEIM")
            MusicProject.objects.create(owner=owner, title="GEHEIM-M")
            AccessLog.objects.create(username=owner.username, ip_address="192.0.2.1", user_agent="t")
        UserProfile.objects.create(user=self.user, bio="GEHEIM")
        self.product = Product.objects.create(seller=self.user, title="GEHEIM-P")
        self.job = AIImageJob.objects.create(owner=self.user, prompt="GEHEIM", prompt_digest="d", model_id="m",
                                             status=AIImageJob.STATUS_COMPLETED)

    def purge(self, *args, at=LATER):
        out = StringIO()
        with mock.patch("apps.core.management.commands.privacy_purge.timezone.now", return_value=timezone.now() + at):
            call_command("privacy_purge", *args, stdout=out)
        return out.getvalue()

    def test_nothing_is_erased_before_the_period_ends(self):
        service.request_deletion(self.user)
        self.assertIn("accounts=0", self.purge(at=timedelta(days=13)))
        self.assertIn("accounts=0", self.purge("--dry-run", at=timedelta(days=13)))
        self.assertIn("DRY_RUN accounts=1", self.purge("--dry-run"))
        self.assertTrue(User.objects.filter(username="anna").exists())

    def test_inactive_account_without_a_request_is_never_erased(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertIn("accounts=0", self.purge())
        self.assertTrue(User.objects.filter(username="anna").exists())

    def test_reactivation_takes_the_request_back_for_good(self):
        service.request_deletion(self.user)
        self.user.refresh_from_db()
        self.user.is_active = True
        self.user.save()
        self.assertEqual(AuditEvent.objects.filter(event_name=service.CANCELLED).count(), 1)
        self.user.is_active = False  # later blocked by an administrator
        self.user.save()
        self.assertIn("accounts=0", self.purge())
        self.assertTrue(User.objects.filter(username="anna").exists())

    def test_personal_data_is_erased_and_other_people_keep_theirs(self):
        IdentityHandle.objects.update_or_create(identity=self.identity, defaults={"handle": "anna"})
        history = DocumentAuditLog.objects.count()
        service.request_deletion(self.user)
        output = self.purge()
        self.assertIn("accounts=1", output)
        self.assertNotIn("anna", output)
        user = User.objects.get(pk=self.user.pk)
        self.assertTrue(user.username.startswith("deleted-"))
        self.assertEqual((user.email, user.first_name, user.is_active, user.has_usable_password()), ("", "", False, False))
        self.identity.refresh_from_db()
        self.assertEqual((self.identity.display_name, self.identity.is_active), ("Deleted account", False))
        self.assertNotEqual(IdentityHandle.objects.get(identity=self.identity).handle, "anna")
        self.document.refresh_from_db()
        self.assertEqual((self.document.title, self.document.content, self.document.tags, self.document.is_active),
                         ("deleted", "", [], False))
        self.assertFalse(DocumentAccess.objects.exists())
        self.assertEqual(DocumentAuditLog.objects.count(), history)
        self.assertFalse([a for a in Artifact.objects.all() if "GEHEIM" in str(a.metadata)])
        for model in (AIConversation, MemoryRecord, MusicProject):
            self.assertEqual([row.owner for row in model.objects.all()], [self.other])
        self.assertEqual(list(Note.objects.values_list("title", flat=True)), ["Berts Notiz"])
        self.foreign.refresh_from_db()
        self.assertEqual((self.foreign.content, self.foreign.is_active), ("bleibt", True))
        self.assertFalse(Product.objects.exists())
        self.assertFalse(UserProfile.objects.filter(user=self.user).exists())
        self.assertEqual(set(EmailAddress.objects.values_list("user", flat=True)), {self.other.pk})
        self.assertFalse(AccessLog.objects.filter(username="anna").exists())
        self.assertTrue(User.objects.filter(username="bert", is_active=True).exists())
        self.job.refresh_from_db()
        self.assertEqual(self.job.prompt, "")
        # A second run finds nothing, and the name can be registered again.
        self.assertIn("accounts=0", self.purge())
        person("anna")

    def test_legal_hold_waits_without_an_error(self):
        RetentionHold.objects.create(document=self.document, reason="r", scope="legal",
                                     placed_by=Identity.objects.get(user_binding__user=self.other))
        service.request_deletion(self.user)
        output = self.purge()
        self.assertIn("accounts_held=1", output)
        self.assertTrue(User.objects.filter(username="anna").exists())

    def test_missing_image_storage_changes_nothing_and_is_reported(self):
        AIImageJob.objects.filter(pk=self.job.pk).update(storage_key="ai-generated/x.png")
        service.request_deletion(self.user)
        with self.assertRaisesMessage(CommandError, "accounts"):
            self.purge()
        self.document.refresh_from_db()
        self.assertEqual(self.document.content, "GEHEIM")
        self.assertTrue(User.objects.filter(username="anna").exists())
        storage = mock.Mock()
        base = "apps.ai_core.image_generation.storage."
        with mock.patch(base + "durable_storage_ready", return_value=True), \
                mock.patch(base + "image_storage", return_value=storage):
            self.assertIn("accounts=1", self.purge())
        storage.delete.assert_called_once_with(f"ai-generated/{self.user.pk}/{self.job.pk.hex}.png")
        self.job.refresh_from_db()
        self.assertEqual(self.job.storage_key, "")

    def test_one_failing_account_does_not_stop_the_next(self):
        service.request_deletion(self.user)
        service.request_deletion(self.other)
        real = service.erase_account

        def fail_first(user_id):
            if user_id == self.user.pk:
                raise RuntimeError("anna")
            return real(user_id)

        with mock.patch.object(service, "erase_account", side_effect=fail_first), self.assertLogs(service.logger) as logs:
            with self.assertRaisesMessage(CommandError, "accounts"):
                self.purge()
        self.assertNotIn("anna", str(logs.output))
        self.assertTrue(User.objects.filter(username="anna").exists())
        self.assertFalse(User.objects.filter(username="bert").exists())

    def test_running_job_waits(self):
        AIChatJob.objects.create(owner=self.user, request_id=uuid4(), fingerprint="f")
        service.request_deletion(self.user)
        with self.assertRaises(CommandError):
            self.purge()
        self.assertTrue(User.objects.filter(username="anna").exists())
