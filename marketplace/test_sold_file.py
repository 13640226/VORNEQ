import tempfile
import threading
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse

from apps.core.models import Entitlement
from apps.core.services.entitlement import grant_entitlement
from marketplace.forms import ProductForm
from marketplace.models import Product
from marketplace.tests import TEST_STORAGES


def pdf(content):
    return SimpleUploadedFile("work.pdf", content, content_type="application/pdf")


class SoldFileSetup:
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(MEDIA_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        User = get_user_model()
        self.seller = User.objects.create_user("seller", password="x")
        self.buyer = User.objects.create_user("buyer", password="x")
        self.product = Product.objects.create(
            seller=self.seller, title="Work", description="Text", price=5, category="ebook",
            status=Product.STATUS_APPROVED, is_published=True, digital_file=pdf(b"first"))
        self.client.force_login(self.seller)

    def edit(self, **changes):
        data = {"title": "New title", "description": "Text", "category": "ebook", "price": "5", "version": "1.0"}
        return self.client.post(reverse("marketplace:product_edit", args=[self.product.pk]), data | changes)

    def stored(self):
        self.product.refresh_from_db()
        if not self.product.digital_file:
            return None
        with self.product.digital_file.open("rb") as handle:
            return handle.read()


@override_settings(STORAGES=TEST_STORAGES)
class SoldFileTests(SoldFileSetup, TestCase):
    def test_file_others_have_access_to_cannot_be_replaced_or_removed(self):
        access = Entitlement.objects.create(user=self.buyer, product=self.product)
        for active in (True, False):  # access that was withdrawn may be restored
            Entitlement.objects.filter(pk=access.pk).update(is_active=active)
            for change in ({"digital_file": pdf(b"second")}, {"digital_file-clear": "on"}):
                with self.subTest(active=active, change=list(change)):
                    response = self.edit(**change)
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(len(response.context["form"].errors["digital_file"]), 1)
                    self.assertEqual(self.stored(), b"first")
                    self.assertTrue(self.product.is_published)
                    self.assertEqual(self.product.title, "Work")

    def test_text_can_still_be_edited(self):
        Entitlement.objects.create(user=self.buyer, product=self.product)
        self.assertEqual(self.edit().status_code, 302)
        self.assertEqual(self.stored(), b"first")
        self.assertEqual((self.product.title, self.product.status), ("New title", Product.STATUS_PENDING))

    def test_file_without_other_holders_can_be_replaced(self):
        Entitlement.objects.create(user=self.seller, product=self.product)
        self.assertEqual(self.edit(digital_file=pdf(b"second")).status_code, 302)
        self.assertEqual(self.stored(), b"second")

    def test_new_product_accepts_a_file(self):
        response = self.client.post(reverse("marketplace:product_create"), {
            "title": "Other", "description": "Text", "category": "ebook", "price": "0", "version": "1.0",
            "digital_file": pdf(b"other")})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Product.objects.get(title="Other").digital_file)

    def test_admin_follows_the_same_rule(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", password="x"))
        Product.objects.filter(pk=self.product.pk).update(status=Product.STATUS_PENDING, is_published=False)
        url = reverse("admin:marketplace_product_change", args=[self.product.pk])
        self.assertIn("digital_file", self.client.get(url).context["adminform"].form.fields)
        Entitlement.objects.create(user=self.buyer, product=self.product)
        self.assertNotIn("digital_file", self.client.get(url).context["adminform"].form.fields)
        response = self.client.post(url, {
            "seller": self.seller.pk, "title": "By admin", "slug": self.product.slug, "description": "Text",
            "category": "ebook", "price": "5", "version": "1.0", "digital_file": pdf(b"second"),
            "reviews-TOTAL_FORMS": "0", "reviews-INITIAL_FORMS": "0"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual((self.stored(), self.product.title), (b"first", "By admin"))


@skipUnlessDBFeature("has_select_for_update")
@override_settings(STORAGES=TEST_STORAGES)
class SoldFileConcurrencyTests(SoldFileSetup, TransactionTestCase):
    def in_thread(self, work):
        def run():
            try:
                work()
            finally:
                connection.close()
        thread = threading.Thread(target=run)
        thread.start()
        self.addCleanup(thread.join, 10)
        return thread

    def test_access_cannot_be_granted_between_check_and_save(self):
        checked, started = ProductForm.is_valid, []

        def check_then_grant(form):
            result = checked(form)
            started.append(self.in_thread(lambda: grant_entitlement(self.buyer, self.product)))
            started[0].join(1)
            self.assertTrue(started[0].is_alive(), "access was granted during the replacement")
            return result

        with mock.patch.object(ProductForm, "is_valid", check_then_grant):
            self.assertEqual(self.edit(digital_file=pdf(b"second")).status_code, 302)
        started[0].join(10)
        self.assertTrue(Entitlement.objects.filter(user=self.buyer).exists())
        self.assertEqual(self.edit(digital_file=pdf(b"third")).status_code, 200)
        self.assertEqual(self.stored(), b"second")

    def test_replacement_waits_for_a_running_grant(self):
        answers = []
        with transaction.atomic():
            grant_entitlement(self.buyer, self.product)
            thread = self.in_thread(lambda: answers.append(self.edit(digital_file=pdf(b"second")).status_code))
            thread.join(1)
            self.assertEqual(answers, [])
        thread.join(10)
        self.assertEqual(answers, [200])
        self.assertEqual(self.stored(), b"first")
