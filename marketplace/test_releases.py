import io
from unittest import mock

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse

from apps.audit.models import AuditEvent
from apps.core import account_deletion
from apps.core.models import Entitlement
from apps.core.services.entitlement import grant_entitlement, revoke_entitlement
from marketplace.admin import ProductAdmin, ProductReleaseAdmin
from marketplace.models import Product, ProductRelease, ProductReview
from marketplace.publication import transition_publication
from marketplace.releases import _fingerprint, record_release, restore_delivery, stop_delivery
from marketplace.test_sold_file import SoldFileSetup, pdf
from marketplace.tests import TEST_STORAGES


class ReleaseSetup(SoldFileSetup):
    """A product that went through the real review page, was published and given to one buyer."""

    def setUp(self):
        super().setUp()
        User = get_user_model()
        self.staff = User.objects.create_user("mod", password="x", is_staff=True)
        self.boss = User.objects.create_superuser("boss", password="x")
        Product.objects.filter(pk=self.product.pk).update(status=Product.STATUS_PENDING, is_published=False)
        self.approve()
        self.publish()
        grant_entitlement(self.buyer, self.product)

    def review_url(self):
        return reverse("marketplace:review_product", args=[self.product.pk])

    def review(self, decision, **data):
        """Open the page like a moderator, then send exactly what it showed."""
        self.client.force_login(self.staff)
        page = self.client.get(self.review_url())
        self.assertEqual(page.status_code, 200)
        seen = page.context["review_form"].initial["seen"]
        self.assertContains(page, seen)
        return self.client.post(self.review_url(), {"decision": decision, "seen": seen, "notes": "n", **data})

    def approve(self):
        self.assertRedirects(self.review("approved"), reverse("marketplace:review_queue"))

    def publish(self):
        return transition_publication(actor=self.boss, product_ids=[self.product.pk], publish=True)

    def seller_edit(self, **changes):
        self.client.force_login(self.seller)
        return self.edit(**changes)

    def download(self, user=None):
        self.client.force_login(user or self.buyer)
        response = self.client.get(reverse("marketplace:download_product", args=[self.product.pk]))
        return b"".join(response.streaming_content) if response.status_code == 200 else response.status_code

    def admin_action(self, name, user, admin=None):
        admin = admin or ProductAdmin(Product, AdminSite())
        request = RequestFactory().post("/")
        request.user = user
        with mock.patch.object(admin, "message_user"):
            getattr(admin, name)(request, admin.model.objects.all())


@override_settings(STORAGES=TEST_STORAGES)
class BuyerDeliveryTests(ReleaseSetup, TestCase):
    def test_buyer_keeps_the_file_after_a_text_edit_and_every_following_step(self):
        self.assertEqual(self.download(), b"first")
        self.assertEqual(self.seller_edit().status_code, 302)
        self.assertEqual(self.download(), b"first")          # waits for review
        self.review("changes")
        self.assertEqual(self.download(), b"first")          # sent back to the seller
        self.seller_edit(title="Third title")
        self.approve()
        self.assertEqual(self.download(), b"first")          # approved, not yet on sale
        self.publish()
        self.assertEqual(self.download(), b"first")
        self.assertEqual(ProductRelease.objects.count(), 1)  # same file, no second release

    def test_buyer_keeps_the_file_after_the_sale_ends(self):
        transition_publication(actor=self.boss, product_ids=[self.product.pk], publish=False)
        self.assertEqual(self.download(), b"first")
        self.assertEqual(self.client.get(self.product.get_absolute_url()).status_code, 404)

    def test_only_people_with_valid_access_receive_it(self):
        stranger = get_user_model().objects.create_user("stranger", password="x")
        for user in (stranger, self.seller, self.staff, self.boss):
            self.assertEqual(self.download(user), 404)
        revoke_entitlement(self.buyer, self.product)
        self.assertEqual(self.download(), 404)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("marketplace:download_product", args=[self.product.pk])).status_code, 302)

    def test_access_stays_on_its_release_when_the_file_changes(self):
        # Nobody else has access, so the seller may exchange the file ...
        Entitlement.objects.all().delete()
        self.assertEqual(self.seller_edit(digital_file=pdf(b"second")).status_code, 302)
        # ... and access given now is for the reviewed file, not the new, unreviewed one.
        grant_entitlement(self.buyer, self.product)
        self.assertEqual(self.download(), b"first")
        self.approve()
        self.assertEqual(self.download(), b"first")
        later = get_user_model().objects.create_user("later", password="x")
        grant_entitlement(later, self.product)
        self.assertEqual(self.download(later), b"second")
        revoke_entitlement(self.buyer, self.product)
        grant_entitlement(self.buyer, self.product)
        self.assertEqual(self.download(), b"first")
        self.assertEqual(list(ProductRelease.objects.order_by("number").values_list("number", flat=True)), [1, 2])

    def test_unreviewed_file_is_never_delivered(self):
        product = Product.objects.create(seller=self.seller, title="New", digital_file=pdf(b"raw"))
        grant_entitlement(self.buyer, product)
        self.product = product
        self.assertEqual(self.download(), 404)
        self.review("rejected")
        self.assertEqual(self.download(), 404)
        self.seller_edit(title="Newer")
        self.approve()
        self.assertEqual(self.download(), b"raw")

    def test_profile_offers_only_what_works(self):
        link = reverse("marketplace:download_product", args=[self.product.pk])
        self.client.force_login(self.buyer)
        page = self.client.get(reverse("profile"))
        self.assertContains(page, link)
        self.assertContains(page, self.product.get_absolute_url())
        self.seller_edit()
        self.client.force_login(self.buyer)
        page = self.client.get(reverse("profile"))
        self.assertContains(page, link)
        self.assertNotContains(page, self.product.get_absolute_url())
        stop_delivery(actor=self.staff, product_ids=[self.product.pk], reason="security")
        self.assertNotContains(self.client.get(reverse("profile")), link)


@override_settings(STORAGES=TEST_STORAGES)
class HoldTests(ReleaseSetup, TestCase):
    def test_hold_works_at_once_for_everyone_and_ends_the_sale(self):
        for reason in ("moderation", "security", "legal"):
            with self.subTest(reason):
                self.assertEqual(stop_delivery(actor=self.staff, product_ids=[self.product.pk], reason=reason), 1)
                self.assertEqual(self.download(), 404)
                self.product.refresh_from_db()
                self.assertFalse(self.product.is_published)
                self.assertEqual(self.publish(), 0)
                self.assertEqual(restore_delivery(actor=self.boss, release_ids=[ProductRelease.objects.get().pk]), 1)
                self.assertEqual(self.download(), b"first")
                self.assertEqual(self.publish(), 1)
        events = AuditEvent.objects.filter(event_name__startswith="marketplace.delivery.")
        self.assertEqual(events.filter(event_name__endswith="stopped").count(), 3)
        self.assertEqual(events.filter(event_name__endswith="restored").count(), 3)

    def test_new_approval_lifts_moderation_but_not_security_or_legal(self):
        for reason, expected in (("moderation", b"first"), ("security", 404), ("legal", 404)):
            with self.subTest(reason):
                stop_delivery(actor=self.staff, product_ids=[self.product.pk], reason=reason)
                self.seller_edit()
                self.assertEqual(self.download(), 404)
                self.approve()
                self.assertEqual(self.download(), expected)

    def test_weaker_reason_does_not_replace_a_stronger_one(self):
        stop_delivery(actor=self.staff, product_ids=[self.product.pk], reason="legal")
        self.assertEqual(stop_delivery(actor=self.staff, product_ids=[self.product.pk], reason="moderation"), 0)
        self.assertEqual(ProductRelease.objects.get().hold_reason, "legal")

    def test_admin_reject_and_reset_stop_delivery_as_before(self):
        for action in ("reject_products", "reset_products_to_pending"):
            with self.subTest(action):
                self.assertEqual(self.download(), b"first")
                self.admin_action(action, self.staff)
                self.assertEqual(self.download(), 404)
                self.seller_edit()
                self.approve()

    def test_review_can_stop_delivery_explicitly(self):
        self.seller_edit()
        response = self.review("approved", stop_delivery="on")
        self.assertIn("stop_delivery", response.context["review_form"].errors)
        self.assertEqual(self.download(), b"first")
        self.review("rejected", stop_delivery="on")
        self.assertEqual(self.download(), 404)

    def test_who_may_stop_and_restore(self):
        ids = [self.product.pk]
        for user in (self.seller, self.buyer):
            with self.assertRaises(PermissionDenied):
                stop_delivery(actor=user, product_ids=ids, reason="security")
        with self.assertRaises(ValueError):
            stop_delivery(actor=self.staff, product_ids=ids, reason="mood")
        stop_delivery(actor=self.staff, product_ids=ids, reason="security")
        with self.assertRaises(PermissionDenied):
            restore_delivery(actor=self.staff, release_ids=[ProductRelease.objects.get().pk])
        admin = ProductReleaseAdmin(ProductRelease, AdminSite())
        self.admin_action("restore", self.staff, admin)
        self.assertEqual(self.download(), 404)
        self.admin_action("restore", self.boss, admin)
        self.assertEqual(self.download(), b"first")
        self.admin_action("stop_for_legal", self.staff, admin)
        self.assertEqual(self.download(), 404)

    def test_release_admin_is_read_only_and_hides_the_storage_address(self):
        release = ProductRelease.objects.get()
        self.client.force_login(self.boss)
        page = self.client.get(reverse("admin:marketplace_productrelease_change", args=[release.pk]))
        self.assertContains(page, release.sha256)
        self.assertNotContains(page, "products/files/")
        self.assertEqual(self.client.get(reverse("admin:marketplace_productrelease_changelist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:marketplace_productrelease_delete", args=[release.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:marketplace_productrelease_add")).status_code, 403)


@override_settings(STORAGES=TEST_STORAGES)
class ReviewPageTests(ReleaseSetup, TestCase):
    def test_queue_leads_to_a_working_page_with_the_file(self):
        self.seller_edit(tags="light, camera")
        Product.objects.filter(pk=self.product.pk).update(image="products/images/cover.png")
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse("marketplace:review_queue")), self.review_url())
        page = self.client.get(self.review_url())
        link = reverse("marketplace:review_file", args=[self.product.pk])
        self.assertContains(page, link)
        for shown in ("New title", "light, camera", "products/images/cover.png"):
            self.assertContains(page, shown)
        self.assertNotContains(page, "products/files/")
        self.assertEqual(b"".join(self.client.get(link).streaming_content), b"first")

    def test_review_file_is_for_staff_and_waiting_products_only(self):
        link = reverse("marketplace:review_file", args=[self.product.pk])
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(link).status_code, 404)   # already approved
        self.seller_edit()
        for user in (self.seller, self.buyer):
            self.client.force_login(user)
            self.assertEqual(self.client.get(link).status_code, 302)

    def test_decision_on_an_outdated_page_is_refused(self):
        Entitlement.objects.all().delete()
        self.seller_edit()
        self.client.force_login(self.staff)
        seen = self.client.get(self.review_url()).context["review_form"].initial["seen"]
        self.seller_edit(digital_file=pdf(b"swapped"))
        self.client.force_login(self.staff)
        for old in (seen, "", "x"):
            response = self.client.post(self.review_url(), {"decision": "approved", "seen": old})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.context["review_form"].non_field_errors())
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.STATUS_PENDING)
        # The page now carries the present state, so the next decision counts.
        fresh = response.context["review_form"]["seen"].value()
        self.assertEqual(self.client.post(self.review_url(), {"decision": "approved", "seen": fresh}).status_code, 302)
        self.assertEqual(ProductRelease.objects.order_by("-number").first().size, len(b"swapped"))

    def test_unreadable_file_is_not_approved(self):
        self.seller_edit()
        self.product.refresh_from_db()
        self.product.digital_file.storage.delete(self.product.digital_file.name)
        reviews = ProductReview.objects.count()
        response = self.review("approved")
        self.assertRedirects(response, self.review_url(), fetch_redirect_response=False)
        page = self.client.get(self.review_url())
        self.assertEqual([m.level_tag for m in page.context["messages"]], ["error"])   # no "approved" message
        self.assertContains(page, 'role="alert"')
        self.product.refresh_from_db()
        self.assertEqual((self.product.status, ProductReview.objects.count()), (Product.STATUS_PENDING, reviews))

    def test_waiting_product_gets_no_release(self):
        Entitlement.objects.all().delete()
        self.seller_edit(digital_file=pdf(b"second"))
        self.assertIsNone(record_release(self.product.pk))   # the earlier approval was for the first file
        self.assertEqual(ProductRelease.objects.count(), 1)

    def test_self_approval_creates_no_release(self):
        product = Product.objects.create(seller=self.staff, title="Own", digital_file=pdf(b"own"))
        self.product = product
        self.approve()
        self.assertFalse(product.releases.exists())


@override_settings(STORAGES=TEST_STORAGES)
class ReleaseDataTests(ReleaseSetup, TestCase):
    def test_release_is_immutable_and_consistent(self):
        release = ProductRelease.objects.get()
        release.sha256 = "0" * 64
        for arguments in ({}, {"update_fields": ["sha256"]}, {"update_fields": ["hold_reason", "file"]}):
            with self.assertRaises(RuntimeError):
                release.save(**arguments)
        for change in ({"hold_reason": "legal"}, {"number": 1, "held_at": release.created_at}):
            with self.assertRaises(IntegrityError), transaction.atomic():
                ProductRelease.objects.filter(pk=release.pk).update(**change)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ProductRelease.objects.create(product=self.product, number=1, file="x", sha256="0", size=1, review=release.review)

    def forget(self):
        """The database as it is before the backfill."""
        Entitlement.objects.update(release=None)
        ProductRelease.objects.all().delete()

    def backfill(self, *arguments):
        out = io.StringIO()
        try:
            call_command("backfill_product_releases", *arguments, stdout=out)
        except CommandError as error:
            return out.getvalue(), str(error)
        return out.getvalue(), None

    def test_products_from_before_work_as_before_until_the_backfill(self):
        self.forget()
        self.assertEqual(self.download(), b"first")
        transition_publication(actor=self.boss, product_ids=[self.product.pk], publish=False)
        self.assertEqual(self.download(), 404)

    def test_backfill_reports_first_and_repairs_access(self):
        self.forget()
        self.assertEqual(self.backfill(), ("would create: 1\n", None))
        self.assertFalse(ProductRelease.objects.exists())
        self.assertEqual(self.backfill("--apply"), ("created: 1\n", None))
        self.assertEqual(self.backfill("--apply"), ("created: 0\n", None))
        self.assertEqual(Entitlement.objects.get().release, ProductRelease.objects.get())
        self.seller_edit()
        self.assertEqual(self.download(), b"first")

    def test_backfill_names_what_it_cannot_repair(self):
        self.forget()
        make = lambda title, **more: Product.objects.create(
            seller=self.seller, title=title, status="approved", **{"digital_file": pdf(b"x"), **more})
        unreviewed, lost = make("Unreviewed"), make("Lost")
        ProductReview.objects.create(product=lost, moderator=self.staff, decision="approved")
        lost.digital_file.storage.delete(lost.digital_file.name)
        waiting = make("Waiting")
        grant_entitlement(self.buyer, waiting)
        Product.objects.filter(pk=waiting.pk).update(status="pending")
        out, error = self.backfill("--apply")
        self.assertIn("created: 1\n", out)
        self.assertIn(f"product {unreviewed.pk}: no valid approval", out)
        self.assertIn(f"product {lost.pk}: file not readable", out)
        self.assertIn(f"product {waiting.pk}: access without release", out)
        self.assertEqual(error, "3 product(s) need a decision.")

    def test_closed_account_leaves_no_release_file(self):
        Entitlement.objects.all().delete()
        self.seller_edit(digital_file=pdf(b"second"))
        self.approve()
        files = [(r.file.storage, r.file.name) for r in ProductRelease.objects.all()]
        self.assertEqual(len(set(files)), 2)
        with self.captureOnCommitCallbacks(execute=True):
            account_deletion.request_deletion(self.seller)
        self.assertFalse(any(storage.exists(name) for storage, name in files))
        Product.objects.filter(seller=self.seller).delete()
        self.assertFalse(ProductRelease.objects.exists())


@skipUnlessDBFeature("has_select_for_update")
@override_settings(STORAGES=TEST_STORAGES)
class ReleaseConcurrencyTests(ReleaseSetup, TransactionTestCase):
    from marketplace.test_sold_file import SoldFileConcurrencyTests as _Threads
    in_thread = _Threads.in_thread
    del _Threads

    def test_grant_waits_for_a_running_approval(self):
        Entitlement.objects.all().delete()
        self.seller_edit(digital_file=pdf(b"second"))
        ProductReview.objects.create(product=self.product, moderator=self.staff, decision="approved")
        Product.objects.filter(pk=self.product.pk).update(status="approved")
        threads = []

        def read_then_grant(file):
            threads.append(self.in_thread(lambda: grant_entitlement(self.buyer, self.product)))
            threads[0].join(1)
            self.assertTrue(threads[0].is_alive(), "access was granted while the release was being made")
            return _fingerprint(file)

        with mock.patch("marketplace.releases._fingerprint", read_then_grant):
            record_release(self.product.pk, actor=self.staff)
        threads[0].join(10)
        self.assertEqual(Entitlement.objects.get().release.number, 2)
