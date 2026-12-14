"""MUSIC-STUDIO-01: the smallest persistent model the product needs.

Project -> ScoreVersion (immutable, content-addressed) -> Artifact (export).
This is deliberately music-specific; shared "Creation Core" pieces will be
extracted from it once a second Studio needs them.
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class MusicProject(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="music_projects")
    title = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "-updated_at"], name="music_project_owner_idx")]


class MusicScoreVersion(models.Model):
    """Immutable snapshot of a score. ``digest`` = SHA-256 of ``score_json``."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(MusicProject, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    generator = models.CharField(max_length=32)
    spec = models.JSONField()
    score_json = models.TextField()
    digest = models.CharField(max_length=64)
    core_version_id = models.CharField(max_length=64)
    parent_version_id = models.CharField(max_length=64, null=True)
    export_title = models.CharField(max_length=120)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "number"], name="music_version_number_uniq"),
            models.UniqueConstraint(fields=["project", "digest"], name="music_version_digest_uniq"),
            models.CheckConstraint(condition=Q(number__gte=1), name="music_version_number_positive"),
        ]


class MusicArtifact(models.Model):
    """Artifact registry entry: exact exported bytes + provenance + licence."""
    MIDI, MUSICXML, V2JSON = "midi", "musicxml", "v2json"
    KINDS = [(MIDI, MIDI), (MUSICXML, MUSICXML), (V2JSON, V2JSON)]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.ForeignKey(MusicScoreVersion, on_delete=models.CASCADE, related_name="artifacts")
    kind = models.CharField(max_length=16, choices=KINDS)
    content = models.BinaryField()
    sha256 = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    content_type = models.CharField(max_length=64)
    filename = models.CharField(max_length=160)
    provenance = models.BinaryField()     # canonical music_core Provenance bytes
    license = models.BinaryField()        # canonical music_core LicenseRecord bytes
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["version", "kind"], name="music_artifact_kind_uniq"),
            models.CheckConstraint(condition=Q(size__gt=0), name="music_artifact_size_positive"),
            models.CheckConstraint(condition=Q(kind__in=["midi", "musicxml", "v2json"]), name="music_artifact_kind_valid"),
        ]


class MusicAudioAsset(models.Model):
    """Private original PCM WAV, not an immutable score version or generated export."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(MusicProject, on_delete=models.CASCADE, related_name="audio_assets")
    title = models.CharField(max_length=120)
    sha256 = models.CharField(max_length=64)
    size = models.PositiveIntegerField()
    sample_rate = models.PositiveIntegerField()
    channels = models.PositiveSmallIntegerField()
    bits_per_sample = models.PositiveSmallIntegerField()
    frames = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["project", "sha256"], name="music_audio_project_digest_uniq"),
            models.CheckConstraint(condition=Q(size__gte=45, size__lte=67108864,
                                               frames__gte=1, frames__lte=8640000,
                                               sample_rate__in=[44100, 48000],
                                               channels__in=[1, 2], bits_per_sample__in=[16, 24]),
                                   name="music_audio_metadata_valid"),
        ]


class MusicAudioChunk(models.Model):
    asset = models.ForeignKey(MusicAudioAsset, on_delete=models.CASCADE, related_name="chunks")
    number = models.PositiveIntegerField()
    size = models.PositiveIntegerField()
    content = models.BinaryField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["asset", "number"], name="music_audio_chunk_number_uniq"),
            models.CheckConstraint(condition=Q(number__lt=1024, size__gte=1, size__lte=65536),
                                   name="music_audio_chunk_bounds"),
            models.CheckConstraint(
                condition=models.lookups.Exact(models.functions.Length("content"), models.F("size")),
                name="music_audio_chunk_exact_size"),
        ]
