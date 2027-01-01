from django.core.management.base import BaseCommand, CommandError

from apps.core.models import Entitlement
from marketplace.models import Product
from marketplace.publication import latest_valid_approval
from marketplace.releases import ReleaseFileUnavailable, _fingerprint, record_release


class Command(BaseCommand):
    help = (
        "Create release 1 for approved products that have a file but no release, and pin existing "
        "access to it. Reads every file once. Changes nothing without --apply."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write the releases. Default: report only.")

    def handle(self, *args, **options):
        done, problems = 0, []
        products = Product.objects.filter(status=Product.STATUS_APPROVED, releases__isnull=True)
        for product in products.exclude(digital_file="").exclude(digital_file=None).order_by("pk"):
            if latest_valid_approval(product) is None:
                problems.append(f"product {product.pk}: no valid approval")
                continue
            try:
                if options["apply"]:
                    if record_release(product.pk) is None:
                        problems.append(f"product {product.pk}: changed meanwhile")
                        continue
                else:
                    _fingerprint(product.digital_file)
            except ReleaseFileUnavailable:
                problems.append(f"product {product.pk}: file not readable")
                continue
            done += 1
        without = Entitlement.objects.filter(release__isnull=True).exclude(product__digital_file="").exclude(
            product__digital_file=None).exclude(product__status=Product.STATUS_APPROVED)
        for pk in without.order_by("product_id").values_list("product_id", flat=True).distinct():
            problems.append(f"product {pk}: access without release, product is not approved")
        self.stdout.write(f"{'created' if options['apply'] else 'would create'}: {done}")
        for line in problems:
            self.stdout.write(line)
        if problems:
            raise CommandError(f"{len(problems)} product(s) need a decision.")
