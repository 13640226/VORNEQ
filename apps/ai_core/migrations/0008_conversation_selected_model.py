"""Additive schema-first rollout: blank means legacy server-managed."""
from django.db import migrations, models


def refuse_pin_loss(apps, schema_editor):
    if apps.get_model("ai_core", "AIConversation").objects.using(schema_editor.connection.alias).exclude(selected_model="").exists():
        raise RuntimeError("conversation model pins must not be discarded")


class Migration(migrations.Migration):
    dependencies = [("ai_core", "0007_image_job_lease_recovery")]
    operations = [
        migrations.AddField(
            model_name="aiconversation",
            name="selected_model",
            field=models.CharField(blank=True, default="", db_default="", max_length=100),
        ),
        migrations.RunPython(migrations.RunPython.noop, refuse_pin_loss),
    ]
