"""SEC-01 follow-up: a seller's user name never reaches a public page."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override

from apps.core.models import ArtifactIdentityRole, Identity
from apps.core.services.context import _attribution_projection
from apps.core.services.public_names import public_identity_name, public_name
from apps.core.services.registry import register_artifact, register_user_identity
from apps.search.narrow_window import _cte_rows, _serialize_cte
from apps.search.services import ProductAdapter
from marketplace.models import Product

USERNAME = "private.person@example.org"


class SellerNameTests(TestCase):
    def setUp(self):
        self.seller = get_user_model().objects.create_user(USERNAME, USERNAME)
        self.product = Product.objects.create(
            seller=self.seller, title="Course", slug="course", short_description="s", description="d",
            category=Product.CATEGORY_EBOOK, price="5.00", status=Product.STATUS_APPROVED, is_published=True)

    def pages(self):
        return (self.client.get("/de/marketplace/"),
                self.client.get(reverse("marketplace:detail", args=[self.product.slug])))

    def rename(self, first, last=""):
        self.seller.first_name, self.seller.last_name = first, last
        self.seller.save()

    def test_pages_show_the_chosen_name_or_a_neutral_label(self):
        with override("de"):
            for response in self.pages():
                self.assertContains(response, "VORNEQ-Mitglied")
                self.assertNotContains(response, "private.person")
            self.rename("Anna", "Beispiel")
            for response in self.pages():
                self.assertContains(response, "Anna Beispiel")
                self.assertNotContains(response, "private.person")

    def test_an_address_is_not_accepted_as_a_public_name(self):
        with override("en"):
            self.assertEqual(public_name(USERNAME), "VORNEQ member")
        self.assertEqual(public_name(" Anna ", ""), "Anna")

    def test_user_names_cannot_be_guessed_through_the_search(self):
        self.assertNotContains(self.client.get("/de/marketplace/?q=private.person"), "Course")
        self.rename("Anna")
        self.assertContains(self.client.get("/de/marketplace/?q=anna"), "Course")

    def test_both_search_paths_agree_and_hide_the_user_name(self):
        adapter = ProductAdapter()
        for first, expected in (("", "VORNEQ member"), ("Anna", "Anna")):
            self.rename(first)
            with override("en"):
                queryset = adapter.get_queryset("Course", {})
                rows = [_serialize_cte(adapter, row, language="en") for row in _cte_rows(adapter, queryset, 5)]
                self.assertEqual([row.source for row in rows], [expected])
                self.assertEqual(adapter.serialize(queryset.get(), language="en").source, expected)

    def test_attribution_hides_a_label_made_from_the_user_name(self):
        identity, _ = register_user_identity(self.seller)
        self.assertEqual(identity.display_name, USERNAME)
        artifact, _ = register_artifact(self.product)
        ArtifactIdentityRole.objects.get_or_create(
            artifact=artifact, identity=identity, role=ArtifactIdentityRole.Role.SELLER)
        with override("en"):
            names = {row["display_name"] for row in _attribution_projection(artifact)}
        self.assertEqual(names, {"VORNEQ member"})
        self.rename("Anna")
        self.assertEqual(public_identity_name(Identity.objects.get(pk=identity.pk)), "Anna")

    def test_names_of_organisations_stay(self):
        self.assertEqual(public_identity_name(Identity(display_name="Example Press")), "Example Press")
