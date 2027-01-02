from django.core.management.base import BaseCommand, CommandError
from django.db.models import F

from apps.core.models import Entitlement
from marketplace.models import Product
from marketplace.publication import latest_valid_approval
from marketplace.releases import ReleaseFileUnavailable, fingerprint, record_historical_release


def _newer_than(file, moment):
    """True if the storage says the file was written after this moment. Only a hint."""
    try:
        return file.storage.get_modified_time(file.name) > moment
    except Exception:
        return False


class Command(BaseCommand):
    help = (
        "Record a release for every approved product whose present file has none, and pin access that "
        "has no release yet. This covers products from before releases and files approved by older code "
        "during a rollback; run it after every return to this code. These releases are marked: nobody "
        "can prove that the moderator saw exactly the present file. Reads every such file once. Changes "
        "nothing without --apply. Each product is its own transaction, so the command can be repeated "
        "after an interruption."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the releases. Default: report only.")

    def handle(self, *args, **options):
        created, pinned, unreviewed, problems = 0, 0, [], []
        approved = Product.objects.filter(status=Product.STATUS_APPROVED)
        for product in approved.exclude(digital_file="").exclude(digital_file=None).order_by("pk"):
            release = product.release_of_present_file()
            replaced = release is None and product.current_release() is not None
            open_access = Entitlement.objects.filter(product=product, release__isnull=True).count()
            if release is not None and not open_access:
                if not release.file_reviewed:
                    unreviewed.append(product.pk)
                continue
            review = latest_valid_approval(product)
            if review is None:
                problems.append(f"product {product.pk}: no valid approval")
                continue
            try:
                if options["apply"]:
                    if record_historical_release(product.pk) is None:
                        problems.append(f"product {product.pk}: changed meanwhile")
                        continue
                elif release is None:
                    fingerprint(product.digital_file)
            except ReleaseFileUnavailable:
                problems.append(f"product {product.pk}: file not readable")
                continue
            pinned += open_access
            if release is None:
                created += 1
                if replaced:
                    problems.append(f"product {product.pk}: present file differs from its last release")
                if _newer_than(product.digital_file, review.reviewed_at):
                    problems.append(f"product {product.pk}: file is newer than its approval")
            if options["apply"] and not product.release_of_present_file().file_reviewed:
                unreviewed.append(product.pk)
        without = Entitlement.objects.filter(release__isnull=True).exclude(product__digital_file="").exclude(
            product__digital_file=None).exclude(product__status=Product.STATUS_APPROVED)
        for pk in without.order_by("product_id").values_list("product_id", flat=True).distinct():
            problems.append(f"product {pk}: access without release, product is not approved")
        foreign = Entitlement.objects.filter(release__isnull=False).exclude(release__product_id=F("product_id"))
        for pk in foreign.order_by("product_id").values_list("product_id", flat=True).distinct():
            problems.append(f"product {pk}: access names a release of another product")
        self.stdout.write(f"{'created' if options['apply'] else 'would create'}: {created}")
        if pinned:
            self.stdout.write(f"access without release, {'now pinned' if options['apply'] else 'would be pinned'}: {pinned}")
        for pk in unreviewed:
            self.stdout.write(f"product {pk}: file never verified, needs a review")
        for line in problems:
            self.stdout.write(line)
        if problems:
            raise CommandError(f"{len(problems)} product(s) need a decision.")
