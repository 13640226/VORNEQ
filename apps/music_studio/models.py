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
