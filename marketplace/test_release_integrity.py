"""Checks for the findings MP-F01 to MP-F06. The MP-T numbers refer to their test list."""
import importlib
import io
import os
import time
import tracemalloc
from datetime import timedelta
from unittest import mock

from django.apps import apps
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.core.management import CommandError, call_command
from django.db import DatabaseError, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.core.models import Entitlement
from apps.core.services.entitlement import grant_entitlement, revoke_entitlement
from marketplace import releases, snapshot
from marketplace.models import DeliveryHold, Product, ProductRelease, ProductReview
from marketplace.publication import transition_publication
from marketplace.test_releases import ReleaseSetup
from marketplace.test_sold_file import SoldFileConcurrencyTests, pdf
from marketplace.tests import TEST_STORAGES


class IntegritySetup(ReleaseSetup):
    def setUp(self):
        super().setUp()
        self.product.refresh_from_db()

    @property
    def path(self):
        return self.product.digital_file.path

    def overwrite(self, content):
        """Somebody writes to the storage directly; the database does not notice."""
        with open(self.path, "wb") as handle:
            handle.write(content)

    def failures(self):
        return AuditEvent.objects.filter(event_name="marketplace.delivery.integrity_failed")

    def during_copy(self, action):
        """Run ``action`` after the bytes were verified, before the response exists."""
        original = releases.verified_copy

        def copy(*args):
            result = original(*args)
            action()
            return result
        return mock.patch("marketplace.releases.verified_copy", copy)


@override_settings(STORAGES=TEST_STORAGES)
class FileIntegrityTests(IntegritySetup, TestCase):
    def test_changed_bytes_are_never_delivered(self):
        """MP-T01 to T06: same size, shorter, longer, empty, replaced under the same name."""
        self.assertEqual(self.download(), b"first")
        for count, content in enumerate((b"EVIL!", b"fir", b"first and more", b""), 1):
            with self.subTest(content):
                self.overwrite(content)
                self.assertEqual(self.download(), 404)
                self.assertEqual(self.failures().count(), count)
        event = self.failures().first()
        self.assertEqual((event.reason_code, event.outcome), ("FILE_CHANGED", "denied"))
        self.assertNotIn("products/files", str([event.actor, event.target, event.metadata]))
        self.assertEqual(event.actor["type"], "system")          # not the buyer's fault
        storage, name = self.product.digital_file.storage, self.product.digital_file.name
        storage.delete(name)
        self.assertEqual(self.download(), 404)                    # missing
        self.assertEqual(storage.save(name, ContentFile(b"other")), name)
        self.assertEqual(self.download(), 404)
        storage.delete(name)
        storage.save(name, ContentFile(b"first"))
        self.assertEqual(self.download(), b"first")

    def test_every_storage_failure_denies(self):
        """MP-T07: while opening and in the middle of reading, whatever the backend raises."""
        class Broken(io.BytesIO):
            def read(self, *args):
                raise RuntimeError("bucket products/files/secret")

        for replacement in ({"side_effect": RuntimeError("bucket products/files/secret")}, {"return_value": Broken(b"first")}):
            with self.subTest(replacement), mock.patch.object(FileSystemStorage, "open", **replacement), \
                    self.assertLogs("marketplace.releases", "WARNING") as logs:
                self.assertEqual(self.download(), 404)
            self.assertNotIn("products/files", "".join(logs.output))

    def test_replacement_after_the_check_has_no_effect(self):
        """MP-T08: the verified bytes are the delivered bytes."""
        with self.during_copy(lambda: self.overwrite(b"EVIL!")):
            self.assertEqual(self.download(), b"first")
        self.assertEqual(self.download(), 404)

    def test_large_file_does_not_stay_in_memory(self):
        """MP-T09"""
        size = 40 * 1024 * 1024
        with open(self.path, "wb") as handle:
            handle.truncate(size)
        found = releases.fingerprint(self.product.digital_file)
        tracemalloc.start()
        copy = releases.verified_copy(self.product.digital_file, found)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.addCleanup(copy.close)
        self.assertEqual(copy.seek(0, os.SEEK_END), size)
        self.assertLess(peak, 12 * 1024 * 1024)

    def test_oversized_replacement_is_not_copied_completely(self):
        with open(self.path, "wb") as handle:
            handle.truncate(20 * 1024 * 1024)
        read = []
        original = releases._chunks
        with mock.patch("marketplace.releases._chunks", lambda file: (read.append(1) or c for c in original(file))):
            self.assertEqual(self.download(), 404)
        self.assertEqual(len(read), 1)

    def test_hash_is_visible_only_to_the_team(self):
        """MP-T10"""
        sha256 = ProductRelease.objects.get().sha256
        address = reverse("admin:marketplace_productrelease_change", args=[ProductRelease.objects.get().pk])
        for user in (self.buyer, self.seller):
            self.client.force_login(user)
            self.assertEqual(self.client.get(address).status_code, 302)
            for url in (reverse("profile"), self.product.get_absolute_url()):
                self.assertNotContains(self.client.get(url), sha256)
        self.download()
        response = self.client.get(reverse("marketplace:download_product", args=[self.product.pk]))
        self.assertNotIn(sha256, str(response.headers))
        self.assertEqual(response.headers["Content-Length"], "5")
        self.assertIn("no-store", response.headers["Cache-Control"])


@override_settings(STORAGES=TEST_STORAGES)
class HoldTimingTests(IntegritySetup, TestCase):
    def test_hold_or_revocation_before_the_response_denies(self):
        """MP-T11 to T14 and T19. Both moments: while access is checked, after the bytes were copied."""
        for reason in ("moderation", "security", "legal"):
            with self.subTest(reason), self.during_copy(lambda: self.stop(reason)):
                self.assertEqual(self.download(), 404)
            self.lift(reason)
        original = releases.has_valid_entitlement
        pending = [1]

        def check(*args):
            result = original(*args)
            if pending:
                pending.pop()
                self.stop("security")
            return result
        with mock.patch("marketplace.releases.has_valid_entitlement", check):
            self.assertEqual(self.download(), 404)
        self.lift("security")
        with self.during_copy(lambda: revoke_entitlement(self.buyer, self.product)):
            self.assertEqual(self.download(), 404)

    def test_hold_does_not_cancel_a_running_transfer(self):
        """MP-T15 documents the limit: only the next request is refused."""
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("marketplace:download_product", args=[self.product.pk]))
        self.stop("security")
        self.assertEqual(b"".join(response.streaming_content), b"first")
        self.assertEqual(self.download(), 404)

    def test_failing_readback_of_holds_denies(self):
        """MP-T20: in the first and in the second check."""
        original = releases.open_holds
        for fail_at in (1, 2):
            calls = []

            def read(product):
                calls.append(1)
                if len(calls) == fail_at:
                    raise DatabaseError("down")
                return original(product)
            self.client.force_login(self.buyer)
            self.client.raise_request_exception = False
            with self.subTest(fail_at), mock.patch("marketplace.releases.open_holds", read):
                response = self.client.get(reverse("marketplace:download_product", args=[self.product.pk]))
            self.assertEqual(response.status_code, 500)
            self.assertFalse(response.streaming)


@override_settings(STORAGES=TEST_STORAGES)
class ReviewBindingTests(IntegritySetup, TestCase):
    def setUp(self):
        super().setUp()
        Entitlement.objects.all().delete()
        self.seller_edit(digital_file=pdf(b"second"))
        self.product.refresh_from_db()

    def open_page(self, user=None):
        self.client.force_login(user or self.staff)
        return self.client.get(self.review_url()).context["review_form"].initial["seen"]

    def decide(self, seen, user=None, **data):
        self.client.force_login(user or self.staff)
        return self.client.post(self.review_url(), {"decision": "approved", "seen": seen, **data})

    def assertNotApproved(self):
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, Product.STATUS_PENDING)
        self.assertEqual(ProductRelease.objects.count(), 1)
        self.assertEqual(ProductReview.objects.filter(product=self.product).count(), 1)

    def test_replaced_file_is_not_approved(self):
        """MP-T47, T48: no change of product or timestamp. Also same size."""
        for content in (b"EVIL!!", b"longer than before"):
            seen = self.open_page()
            self.overwrite(content)
            self.assertRedirects(self.decide(seen), self.review_url(), fetch_redirect_response=False)
            self.assertNotApproved()
            shown = self.client.get(self.review_url()).context["messages"]
            self.assertEqual([message.level_tag for message in shown], ["error"])
            self.overwrite(b"second")
        self.assertEqual(self.decide(self.open_page()).url, reverse("marketplace:review_queue"))    # MP-T43
        self.assertTrue(ProductRelease.objects.get(number=2).file_reviewed)

    def test_reviewer_reads_exactly_the_file_that_will_be_approved(self):
        link = reverse("marketplace:review_file", args=[self.product.pk])
        seen = self.open_page()
        self.assertEqual(b"".join(self.client.get(link, {"seen": seen}).streaming_content), b"second")
        self.overwrite(b"EVIL!!")
        for value in (seen, "", "x"):
            self.assertRedirects(self.client.get(link, {"seen": value}), self.review_url(), fetch_redirect_response=False)
        self.overwrite(b"second")
        Product.objects.filter(pk=self.product.pk).update(title="Other")     # same file, other page
        self.assertRedirects(self.client.get(link, {"seen": seen}), self.review_url(), fetch_redirect_response=False)
        seen = self.open_page()
        self.product.digital_file.storage.delete(self.product.digital_file.name)
        self.assertEqual(self.client.get(link, {"seen": seen}).status_code, 404)

    def test_changes_without_a_new_timestamp_are_noticed(self):
        """MP-T44 to T46: bulk updates do not touch updated_at."""
        for change in ({"title": "Other"}, {"description": "Other"}, {"price": 99}, {"image": "products/images/x.png"},
                       {"digital_file": "products/files/other.pdf"}, {"tags": "x"}, {"category": "music"}):
            with self.subTest(change):
                seen = self.open_page()
                before = Product.objects.filter(pk=self.product.pk).values(*change)[0]
                Product.objects.filter(pk=self.product.pk).update(**change)
                response = self.decide(seen)
                self.assertTrue(response.context["review_form"].non_field_errors())
                self.assertNotApproved()
                Product.objects.filter(pk=self.product.pk).update(**before)

    def test_decision_counts_once(self):
        """MP-T49, T50: second click, and the same request after the product waits again."""
        seen = self.open_page()
        self.assertEqual(self.decide(seen).status_code, 302)
        self.assertEqual(self.decide(seen).status_code, 404)
        Product.objects.filter(pk=self.product.pk).update(status=Product.STATUS_PENDING)
        self.assertTrue(self.decide(seen).context["review_form"].non_field_errors())
        self.assertEqual(ProductReview.objects.filter(product=self.product).count(), 2)

    def test_last_decision_is_part_of_the_snapshot(self):
        seen = self.open_page()
        ProductReview.objects.create(product=self.product, moderator=self.boss, decision="changes")
        self.assertTrue(self.decide(seen).context["review_form"].non_field_errors())

    def test_forged_or_foreign_snapshot_is_refused(self):
        """MP-T51, T52"""
        seen = self.open_page()
        other = Product.objects.create(seller=self.seller, title="Other", digital_file=pdf(b"second"))
        values = list(snapshot.read(seen, self.product, self.staff))
        for forged in (
            seen[:-1] + ("A" if seen[-1] != "A" else "B"),
            signing.dumps(values),                                  # right content, other purpose
            signing.dumps(values, key="guess", salt=snapshot.SALT),
            snapshot.take(other, self.staff),
            snapshot.take(self.product, self.boss),
            "", "x",
        ):
            with self.subTest(forged[:20]):
                self.assertTrue(self.decide(forged).context["review_form"].non_field_errors())
                self.assertNotApproved()

    def test_unreadable_file_can_be_rejected_but_not_approved(self):
        """MP-T53, also if the file comes back after the page was opened."""
        storage, name = self.product.digital_file.storage, self.product.digital_file.name
        storage.delete(name)
        seen = self.open_page()
        self.assertRedirects(self.decide(seen), self.review_url(), fetch_redirect_response=False)
        self.assertNotApproved()
        storage.save(name, ContentFile(b"second"))
        self.assertRedirects(self.decide(seen), self.review_url(), fetch_redirect_response=False)
        self.assertNotApproved()
        storage.delete(name)
        self.assertRedirects(self.review("rejected"), reverse("marketplace:review_queue"))

    def test_recording_a_release_never_lifts_security_or_legal(self):
        """Second line of defence behind the form."""
        seen = snapshot.read(self.open_page(), self.product, self.staff)
        for reason in ("moderation", "security", "legal"):
            self.stop(reason)
        ProductReview.objects.create(product=self.product, moderator=self.staff, decision="approved")
        Product.objects.filter(pk=self.product.pk).update(status=Product.STATUS_APPROVED)
        self.assertEqual(releases.record_release(self.product.pk, actor=self.staff, seen=seen).number, 2)
        self.assertEqual(
            set(releases.open_holds(self.product).values_list("reason", flat=True)), {"security", "legal"})

    def test_failed_release_takes_the_approval_back(self):
        """MP-T54"""
        seen = self.open_page()
        self.client.raise_request_exception = False
        for target in ("marketplace.releases.ProductRelease.objects.create", "marketplace.releases.record_audit_event"):
            with self.subTest(target), mock.patch(target, side_effect=DatabaseError("down")):
                self.assertEqual(self.decide(seen).status_code, 500)
            self.assertNotApproved()


@override_settings(STORAGES=TEST_STORAGES)
class BackfillTests(IntegritySetup, TestCase):
    def setUp(self):
        super().setUp()
        self.forget()

    def forget(self):
        Entitlement.objects.update(release=None)
        ProductRelease.objects.all().delete()

    def backfill(self, *arguments):
        out = io.StringIO()
        try:
            call_command("backfill_product_releases", *arguments, stdout=out)
        except CommandError as error:
            return out.getvalue() + str(error)
        return out.getvalue()

    def more(self, count):
        made = []
        for number in range(count):
            product = Product.objects.create(
                seller=self.seller, title=f"P{number}", status="approved", digital_file=pdf(b"%d" % number))
            ProductReview.objects.create(product=product, moderator=self.staff, decision="approved")
            grant_entitlement(self.buyer, product)
            made.append(product)
        return made

    def test_report_writes_nothing(self):
        """MP-T29, T30"""
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as queries:
            self.assertIn("would create: 1", self.backfill())
        self.assertFalse([q["sql"] for q in queries if not q["sql"].lstrip().upper().startswith("SELECT")])

    def test_old_files_are_never_called_reviewed(self):
        """MP-T31, T35: access continues, the bytes are frozen, the release stays marked."""
        self.backfill("--apply")
        release = ProductRelease.objects.get()
        self.assertFalse(release.file_reviewed)
        self.assertEqual(AuditEvent.objects.filter(
            event_name="marketplace.release.created", reason_code="HISTORICAL_FILE_UNVERIFIED").count(), 1)
        self.assertEqual(self.download(), b"first")
        self.overwrite(b"EVIL!")
        self.assertEqual(self.download(), 404)
        self.overwrite(b"first")
        transition_publication(actor=self.boss, product_ids=[self.product.pk], publish=False)
        self.assertEqual(self.publish(), 0)                        # a new sale needs a real review
        self.seller_edit()
        self.approve()
        self.assertEqual(self.publish(), 1)
        self.assertEqual(
            list(ProductRelease.objects.order_by("number").values_list("number", "file_reviewed")), [(1, False), (2, True)])
        self.assertEqual(Entitlement.objects.get().release, release)    # MP-T40: not moved
        self.assertEqual(self.download(), b"first")
        self.assertNotIn("never verified", self.backfill())

    def test_file_written_after_the_approval_is_reported(self):
        """MP-T36. Only a hint: a storage without honest times cannot show it."""
        later = (timezone.now() + timedelta(hours=1)).timestamp()
        os.utime(self.path, (later, later))
        for arguments in ((), ("--apply",)):
            self.assertIn(f"product {self.product.pk}: file is newer than its approval", self.backfill(*arguments))
        self.assertFalse(ProductRelease.objects.get().file_reviewed)

    def test_interrupted_run_can_be_repeated(self):
        """MP-T32, T37, T38"""
        made = self.more(3)
        original, calls = releases.fingerprint, []

        def crash(file):
            calls.append(1)
            if len(calls) == 3:
                raise KeyboardInterrupt
            return original(file)
        with mock.patch("marketplace.releases.fingerprint", crash), self.assertRaises(KeyboardInterrupt):
            self.backfill("--apply")
        self.assertEqual(ProductRelease.objects.count(), 2)
        self.assertEqual(Entitlement.objects.filter(release__isnull=False).count(), 2)
        self.assertIn("created: 2", self.backfill("--apply"))
        self.assertIn("created: 0", self.backfill("--apply"))
        self.assertEqual(ProductRelease.objects.count(), 4)
        self.assertEqual(Entitlement.objects.count(), 4)
        for product in made:
            self.assertEqual(Entitlement.objects.get(product=product).release, product.releases.get())

    def test_report_names_no_person_title_or_address(self):
        """MP-T33, T34, T41, T42"""
        made = self.more(2)
        made[0].digital_file.storage.delete(made[0].digital_file.name)
        ProductReview.objects.create(product=made[1], moderator=self.staff, decision="rejected")
        text = self.backfill("--apply")
        self.assertIn(f"product {made[0].pk}: file not readable", text)
        self.assertIn(f"product {made[1].pk}: no valid approval", text)
        for secret in (self.seller.username, self.buyer.username, self.product.title, "P0", "products/files"):
            self.assertNotIn(secret, text)


@override_settings(STORAGES=TEST_STORAGES)
class ReturnAfterRollbackTests(IntegritySetup, TestCase):
    """N1 and N2 of the readiness review: code without releases was active in between."""

    backfill = BackfillTests.backfill

    def old_code_approves(self, content=b"second"):
        """What the code before releases leaves: new file, new approval, no release, unpinned access."""
        Entitlement.objects.all().delete()
        self.seller_edit(digital_file=pdf(content))
        ProductReview.objects.create(product=self.product, moderator=self.staff, decision="approved")
        Product.objects.filter(pk=self.product.pk).update(status="approved")
        self.product.refresh_from_db()

    def test_file_without_its_release_is_neither_sold_nor_granted(self):
        self.old_code_approves()
        self.assertEqual(self.publish(), 0)
        with self.assertRaises(ValidationError):
            grant_entitlement(self.buyer, self.product)
        self.assertFalse(Entitlement.objects.exists())
        self.assertIn(f"product {self.product.pk}: present file differs from its last release", self.backfill())
        self.assertEqual(ProductRelease.objects.count(), 1)           # report only
        self.backfill("--apply")
        self.assertEqual(
            list(ProductRelease.objects.order_by("number").values_list("number", "file_reviewed")), [(1, True), (2, False)])
        self.assertEqual(self.publish(), 0)                            # not reviewed by this code
        grant_entitlement(self.buyer, self.product)
        self.assertEqual(self.download(), b"second")
        self.assertIn("never verified", self.backfill())
        self.seller_edit()
        self.approve()
        self.assertEqual(self.publish(), 1)
        self.assertNotIn("never verified", self.backfill())

    def test_buyer_of_the_old_code_receives_what_was_on_sale(self):
        self.old_code_approves()
        Product.objects.filter(pk=self.product.pk).update(is_published=True)
        Entitlement.objects.create(user=self.buyer, product=self.product)
        self.assertEqual(self.download(), b"second")
        self.assertIn("now pinned: 1", self.backfill("--apply"))
        self.assertEqual(Entitlement.objects.get().release.number, 2)
        transition_publication(actor=self.boss, product_ids=[self.product.pk], publish=False)
        self.assertEqual(self.download(), b"second")

    def test_access_granted_by_the_old_code_to_the_same_file_is_pinned(self):
        Entitlement.objects.update(release=None)
        self.assertEqual(self.download(), b"first")
        self.assertIn("would create: 0\naccess without release, would be pinned: 1", self.backfill())
        self.assertIsNone(Entitlement.objects.get().release)
        self.backfill("--apply")
        self.assertEqual(Entitlement.objects.get().release, ProductRelease.objects.get())
        self.assertEqual(self.backfill("--apply"), "created: 0\n")
        self.assertTrue(ProductRelease.objects.get().file_reviewed)

    def test_backfill_keeps_access_that_has_a_release(self):
        mine = Entitlement.objects.create(user=self.seller, product=self.product, release=ProductRelease.objects.get())
        Entitlement.objects.exclude(pk=mine.pk).delete()
        self.seller_edit(digital_file=pdf(b"second"))
        ProductReview.objects.create(product=self.product, moderator=self.staff, decision="approved")
        Product.objects.filter(pk=self.product.pk).update(status="approved")
        self.backfill("--apply")
        mine.refresh_from_db()
        self.assertEqual((mine.release.number, ProductRelease.objects.count()), (1, 2))

    def test_product_approved_without_a_file_hands_out_no_old_file(self):
        """Also without any rollback: the seller removed the file before anybody had access."""
        Entitlement.objects.all().delete()
        self.seller_edit(**{"digital_file-clear": "on"})
        self.approve()
        self.assertEqual(self.publish(), 1)
        self.assertIsNone(grant_entitlement(self.buyer, self.product).release)
        self.assertEqual(self.download(), 404)

    def test_release_of_another_product_is_never_delivered(self):
        mine, self.product = self.product, Product.objects.create(
            seller=self.seller, title="Other", description="d", digital_file=pdf(b"secret other"))
        self.approve()
        foreign, self.product = self.product.releases.get(), mine
        Entitlement.objects.update(release=foreign)
        with self.assertLogs("marketplace.releases", "ERROR") as logs:
            self.assertEqual(self.download(), 404)
        self.assertNotIn("products/files", "".join(logs.output))
        self.assertIn(f"product {mine.pk}: access names a release of another product", self.backfill("--apply"))
        self.assertEqual(Entitlement.objects.get().release, foreign)   # reported, not guessed
        with self.assertRaises(ValidationError):
            Entitlement.objects.get().full_clean()
        with self.assertRaises(ValidationError):
            grant_entitlement(self.buyer, mine)                        # renewing does not hide it


@override_settings(STORAGES=TEST_STORAGES)
class ReverseMigrationTests(IntegritySetup, TestCase):
    def refuse(self):
        importlib.import_module("apps.core.migrations.0012_product_release").refuse_unsafe_reverse(
            apps, mock.Mock(connection=connection))

    def test_reverse_is_refused_while_the_old_code_would_deliver_something_else(self):
        """MP-T66"""
        self.refuse()
        self.stop("security")
        self.refuse()                                            # not approved: old code delivers nothing
        Product.objects.filter(pk=self.product.pk).update(status="approved")
        with self.assertRaisesRegex(RuntimeError, "1 stopped product"):
            self.refuse()
        self.lift("security")
        self.refuse()
        Product.objects.filter(pk=self.product.pk).update(digital_file="products/files/new.pdf")
        with self.assertRaisesRegex(RuntimeError, "1 access record"):
            self.refuse()


@skipUnlessDBFeature("has_select_for_update")
@override_settings(STORAGES=TEST_STORAGES)
class ConcurrencyTests(IntegritySetup, TransactionTestCase):
    in_thread = SoldFileConcurrencyTests.in_thread

    def test_hold_from_another_connection_stops_a_prepared_download(self):
        """MP-T13, T14 with a real second connection. The download holds no lock that could delay the stop."""
        def stop():
            thread = self.in_thread(lambda: self.stop("security"))
            thread.join(10)
            self.assertFalse(thread.is_alive(), "the stop had to wait for a download")
        with self.during_copy(stop):
            self.assertEqual(self.download(), 404)

    def test_hold_and_lift_at_the_same_time(self):
        """MP-T16: lifting waits for the running stop and does not touch the new hold."""
        self.stop("security")
        old = DeliveryHold.objects.get()
        with transaction.atomic():
            self.stop("legal")
            thread = self.in_thread(lambda: releases.lift_holds(actor=self.boss, hold_ids=[old.pk]))
            thread.join(1)
            self.assertTrue(thread.is_alive())
        thread.join(10)
        self.assertEqual(list(releases.open_holds(self.product).values_list("reason", flat=True)), ["legal"])
        self.assertEqual(self.download(), 404)

    def test_two_stops_create_one_hold(self):
        """MP-T17"""
        threads = [self.in_thread(lambda: self.stop("legal")) for _ in range(4)]
        for thread in threads:
            thread.join(10)
        self.assertEqual(DeliveryHold.objects.count(), 1)

    def test_two_backfills_create_one_release(self):
        """MP-T39"""
        Entitlement.objects.update(release=None)
        ProductRelease.objects.all().delete()
        original = releases.fingerprint

        def slow(file):
            time.sleep(0.3)
            return original(file)
        with mock.patch("marketplace.releases.fingerprint", slow):
            threads = [self.in_thread(lambda: releases.record_historical_release(self.product.pk)) for _ in range(3)]
            for thread in threads:
                thread.join(20)
        self.assertEqual(ProductRelease.objects.count(), 1)
        self.assertEqual(Entitlement.objects.get().release, ProductRelease.objects.get())
        self.assertEqual(AuditEvent.objects.filter(reason_code="HISTORICAL_FILE_UNVERIFIED").count(), 1)

    def test_seller_cannot_exchange_the_file_during_an_approval(self):
        """MP-T44 with a real second connection."""
        Entitlement.objects.all().delete()
        self.seller_edit(digital_file=pdf(b"second"))
        original, threads = releases.fingerprint, []

        def swap(file):
            threads.append(self.in_thread(
                lambda: Product.objects.filter(pk=self.product.pk).update(digital_file="products/files/x.pdf")))
            threads[0].join(1)
            self.assertTrue(threads[0].is_alive())
            return original(file)
        with mock.patch("marketplace.releases.fingerprint", swap):
            self.approve()
        threads[0].join(10)
        self.assertEqual(ProductRelease.objects.get(number=2).size, len(b"second"))
