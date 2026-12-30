import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.models import Entitlement
from marketplace.models import Product
from marketplace.tests import TEST_STORAGES


def pdf(content):
    return SimpleUploadedFile("work.pdf", content, content_type="application/pdf")


@override_settings(STORAGES=TEST_STORAGES)
class SoldFileTests(TestCase):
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
