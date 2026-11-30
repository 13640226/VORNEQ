"""Add private extracted attachment data; no original binary storage."""
import uuid
from django.db import migrations, models
import django.db.models.deletion


def refuse_loss(apps,schema_editor):
    if apps.get_model("ai_core","AIConversationAttachment").objects.using(schema_editor.connection.alias).exists():
        raise RuntimeError("private attachments must not be discarded")


class Migration(migrations.Migration):
    dependencies=[("ai_core","0008_conversation_selected_model")]
    operations=[
        migrations.CreateModel(
            name="AIConversationAttachment",
            fields=[
                ("id",models.UUIDField(default=uuid.uuid4,editable=False,primary_key=True,serialize=False)),
                ("filename",models.CharField(max_length=160)),
                ("mime_type",models.CharField(max_length=120)),
                ("byte_size",models.PositiveIntegerField()),
                ("sha256",models.CharField(max_length=64)),
                ("extraction_kind",models.CharField(max_length=20)),
                ("sections",models.JSONField(default=list)),
                ("created_at",models.DateTimeField(auto_now_add=True)),
                ("conversation",models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,related_name="attachments",to="ai_core.aiconversation")),
            ],
            options={"indexes":[models.Index(fields=["conversation","created_at"],name="ai_attach_conv_time_idx")]},
        ),
        migrations.RunPython(migrations.RunPython.noop,refuse_loss),
    ]
