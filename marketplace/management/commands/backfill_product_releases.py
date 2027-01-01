from django.core.management.base import BaseCommand, CommandError

from apps.core.models import Entitlement
from marketplace.models import Product, ProductRelease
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
        "Record release 1 for approved products that have a file but no release, and pin existing "
        "access to it. These releases are marked: nobody can prove that the moderator saw exactly "
        "the present file. Reads every file once. Changes nothing without --apply. Each product is "
        "its own transaction, so the command can be repeated after an interruption."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the releases. Default: report only.")

    def handle(self, *args, **options):
        done, problems = 0, []
        products = Product.objects.filter(status=Product.STATUS_APPROVED, releases__isnull=True)
        for product in products.exclude(digital_file="").exclude(digital_file=None).order_by("pk"):
            review = latest_valid_approval(product)
            if review is None:
                problems.append(f"product {product.pk}: no valid approval")
                continue
            try:
                if options["apply"]:
                    if record_historical_release(product.pk) is None:
                        problems.append(f"product {product.pk}: changed meanwhile")
                        continue
                else:
                    fingerprint(product.digital_file)
            except ReleaseFileUnavailable:
                problems.append(f"product {product.pk}: file not readable")
                continue
            if _newer_than(product.digital_file, review.reviewed_at):
                problems.append(f"product {product.pk}: file is newer than its approval")
            done += 1
        without = Entitlement.objects.filter(release__isnull=True).exclude(product__digital_file="").exclude(
            product__digital_file=None).exclude(product__status=Product.STATUS_APPROVED)
        for pk in without.order_by("product_id").values_list("product_id", flat=True).distinct():
            problems.append(f"product {pk}: access without release, product is not approved")
        self.stdout.write(f"{'created' if options['apply'] else 'would create'}: {done}")
        reviewed = ProductRelease.objects.filter(file_reviewed=True).values("product_id")
        for pk in ProductRelease.objects.exclude(product_id__in=reviewed).order_by("product_id").values_list(
            "product_id", flat=True
        ):
            self.stdout.write(f"product {pk}: file never verified, needs a review")
        for line in problems:
            self.stdout.write(line)
        if problems:
            raise CommandError(f"{len(problems)} product(s) need a decision.")
