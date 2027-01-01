import django.db.models.deletion
from django.db import migrations, models


def refuse_unsafe_reverse(apps, schema_editor):
    """The code before this migration knows neither holds nor pinned releases.

    Reversing is only allowed while that code would deliver the same files to the same
    people. Going back to the old code does not need it: that code works with the new tables.
    """
    database = schema_editor.connection.alias
    Hold = apps.get_model("marketplace", "DeliveryHold")
    Entitlement = apps.get_model("core", "Entitlement")
    held = Hold.objects.using(database).filter(lifted_at__isnull=True, product__status="approved").count()
    pinned = Entitlement.objects.using(database).filter(release__isnull=False).exclude(
        release__file=models.F("product__digital_file")).count()
    if held or pinned:
        raise RuntimeError(
            f"Not reversed: {held} stopped product(s) would be delivered again, "
            f"{pinned} access record(s) would lead to another file."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0011_syntheticquarantinebatch"),
        ("marketplace", "0003_product_release"),
    ]

    operations = [
        migrations.AddField(
            model_name="entitlement",
            name="release",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="entitlements",
                to="marketplace.productrelease",
            ),
        ),
        # Last, so it runs first when reversed.
        migrations.RunPython(migrations.RunPython.noop, refuse_unsafe_reverse),
    ]
