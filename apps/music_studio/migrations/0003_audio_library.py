"""03B: add private audio metadata and bounded chunks; ordinary UPDATE rejected."""
import uuid
import django.db.models.deletion
from django.db import migrations, models
from django.db.models import Q, F
from django.db.models.functions import Length
from django.db.models.lookups import Exact

TABLES = ("music_studio_musicaudioasset", "music_studio_musicaudiochunk")


def install(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    for table in TABLES:
        if vendor == "postgresql":
            schema_editor.execute(
                f"CREATE TRIGGER music_studio_immutable BEFORE UPDATE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION music_studio_reject_update()")
        elif vendor == "sqlite":
            schema_editor.execute(
                f"CREATE TRIGGER {table}_immutable BEFORE UPDATE ON {table} "
                "BEGIN SELECT RAISE(ABORT, 'immutable music studio row'); END;")
        else:
            raise RuntimeError("unsupported music studio database")


def uninstall(apps, schema_editor):
    vendor = schema_editor.connection.vendor
    for table in TABLES:
        if vendor == "postgresql":
            schema_editor.execute(f"DROP TRIGGER music_studio_immutable ON {table}")
        elif vendor == "sqlite":
            schema_editor.execute(f"DROP TRIGGER {table}_immutable")
        else:
            raise RuntimeError("unsupported music studio database")


class Migration(migrations.Migration):
    dependencies = [("music_studio", "0002_immutable_versions")]
    operations = [
        migrations.CreateModel(
            name="MusicAudioAsset",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("title", models.CharField(max_length=120)),
                ("sha256", models.CharField(max_length=64)),
                ("size", models.PositiveIntegerField()),
                ("sample_rate", models.PositiveIntegerField()),
                ("channels", models.PositiveSmallIntegerField()),
                ("bits_per_sample", models.PositiveSmallIntegerField()),
                ("frames", models.PositiveIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("project", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                              related_name="audio_assets", to="music_studio.musicproject")),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("project", "sha256"), name="music_audio_project_digest_uniq"),
                models.CheckConstraint(condition=Q(size__gte=45, size__lte=67108864,
                    frames__gte=1, frames__lte=8640000, sample_rate__in=[44100, 48000],
                    channels__in=[1, 2], bits_per_sample__in=[16, 24]), name="music_audio_metadata_valid"),
            ]},
        ),
        migrations.CreateModel(
            name="MusicAudioChunk",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("number", models.PositiveIntegerField()),
                ("size", models.PositiveIntegerField()),
                ("content", models.BinaryField()),
                ("asset", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE,
                                            related_name="chunks", to="music_studio.musicaudioasset")),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("asset", "number"), name="music_audio_chunk_number_uniq"),
                models.CheckConstraint(condition=Q(number__lt=1024, size__gte=1, size__lte=65536),
                                       name="music_audio_chunk_bounds"),
                models.CheckConstraint(condition=Exact(Length("content"), F("size")),
                                       name="music_audio_chunk_exact_size"),
            ]},
        ),
        migrations.RunPython(install, uninstall),
    ]
