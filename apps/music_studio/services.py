"""MUSIC-STUDIO-01 services: project, immutable score versions, export contract.

Every entry point is closed unless ``VORNEQ_MUSIC_STUDIO_ENABLED`` is true and
is owner-bound (another user's project is reported as not found).
"""
import dataclasses
import hashlib
import json
import re
from dataclasses import dataclass

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.midi import export_midi
from apps.ai_core.music_composer.musicxml import export_musicxml
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.ai_core.music_core.registry import LicenseRecord, RecordMeta

from .models import MusicArtifact, MusicProject, MusicScoreVersion

EXPORT_CONTRACT_VERSION = "music-export-v1"
FORMATS = {
    MusicArtifact.MIDI: ("audio/midi", "mid", export_midi),
    MusicArtifact.MUSICXML: ("application/vnd.recordare.musicxml+xml", "musicxml", export_musicxml),
}


class StudioDisabled(Exception):
    pass


class NotFound(Exception):
    pass


def enabled():
    return getattr(settings, "VORNEQ_MUSIC_STUDIO_ENABLED", False) is True


def _require_enabled():
    if not enabled():
        raise StudioDisabled("music studio disabled")


# ------------------------------------------------------------ canonical score JSON
def score_to_json(score):
    cm.validate_score(score)
    return json.dumps(dataclasses.asdict(score), sort_keys=True, separators=(",", ":"))


def score_from_json(text):
    d = json.loads(text)
    score = cm.Score(
        key=cm.Key(**d["key"]), meter=cm.TimeSignature(**d["meter"]), bars=d["bars"],
        tempos=tuple(cm.TempoEvent(**t) for t in d["tempos"]),
        tracks=tuple(cm.Track(name=t["name"], channel=t["channel"], program=t["program"],
                              percussion=t["percussion"], notes=tuple(cm.Note(**n) for n in t["notes"]))
                     for t in d["tracks"]),
        chords=tuple(cm.Chord(bar=c["bar"], degree=c["degree"], pitch_classes=tuple(c["pitch_classes"]))
                     for c in d["chords"]),
        sections=tuple(cm.Section(**s) for s in d["sections"]),
        seed=d["seed"], style=d["style"], version=d["version"], ppq=d["ppq"])
    cm.validate_score(score)
    if score_to_json(score) != text:
        raise ValueError("non-canonical score JSON")
    return score


# ------------------------------------------------------------ projects and versions
def _project(user, project_id):
    project = MusicProject.objects.filter(pk=project_id, owner_id=user.pk).first()
    if project is None:
        raise NotFound("project not found")
    return project


def create_project(user, title):
    _require_enabled()
    if type(title) is not str or not title.strip() or len(title.strip()) > 120:
        raise ValueError("invalid title")
    return MusicProject.objects.create(owner=user, title=title.strip())


def compose_version(user, project_id, spec):
    """Compose ``spec`` and store it as the next immutable version (idempotent by content)."""
    _require_enabled()
    cm.validate_spec(spec)
    score_json = score_to_json(compose(spec))
    digest = hashlib.sha256(score_json.encode()).hexdigest()
    with transaction.atomic():
        project = MusicProject.objects.select_for_update().filter(pk=project_id, owner_id=user.pk).first()
        if project is None:
            raise NotFound("project not found")
        existing = project.versions.filter(digest=digest).first()
        if existing is not None:
            return existing
        number = (project.versions.aggregate(m=Max("number"))["m"] or 0) + 1
        version = MusicScoreVersion.objects.create(
            project=project, number=number, generator=cm.VERSION, spec=dataclasses.asdict(spec),
            score_json=score_json, digest=digest)
        project.save(update_fields=["updated_at"])
    return version


# ------------------------------------------------------------ export contract
@dataclass(frozen=True)
class ExportResult:
    contract: str
    kind: str
    filename: str
    content_type: str
    sha256: str
    size: int
    content: bytes
    provenance: bytes
    license: bytes


def provenance_for(version):
    owner = OwnerRef("user", f"user-{version.project.owner_id}")
    return serialize.dumps(Provenance("C01_COMPOSER", owner, source_ref=f"sha256:{version.digest}"))


def license_for(version):
    uid = version.project.owner_id
    owner = OwnerRef("user", f"user-{uid}")
    record = LicenseRecord(f"vorneq:license:user-{uid}",
                           RecordMeta((("en", "All rights reserved by the creator"),), owner),
                           "USER_OWNED", f"user-{uid}")
    return serialize.dumps(record)


def _filename(title, number, ext):
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "score"
    return f"{slug}-v{number}.{ext}"


def export_version(user, version_id, kind):
    """Return the export for ``kind``; stored once per version (artifact registry)."""
    _require_enabled()
    if kind not in FORMATS:
        raise ValueError("unsupported export format")
    version = MusicScoreVersion.objects.select_related("project").filter(
        pk=version_id, project__owner_id=user.pk).first()
    if version is None:
        raise NotFound("version not found")
    artifact = version.artifacts.filter(kind=kind).first()
    if artifact is None:
        content_type, ext, writer = FORMATS[kind]
        score = score_from_json(version.score_json)
        content = writer(score, title=version.project.title) if kind == MusicArtifact.MUSICXML else writer(score)
        try:
            with transaction.atomic():
                artifact = MusicArtifact.objects.create(
                    version=version, kind=kind, content=content, sha256=hashlib.sha256(content).hexdigest(),
                    size=len(content), content_type=content_type,
                    filename=_filename(version.project.title, version.number, ext),
                    provenance=provenance_for(version), license=license_for(version))
        except IntegrityError:                       # concurrent export of the same version/kind
            artifact = version.artifacts.get(kind=kind)
    content = bytes(artifact.content)
    if hashlib.sha256(content).hexdigest() != artifact.sha256 or len(content) != artifact.size:
        raise ValueError("stored artifact integrity check failed")
    return ExportResult(EXPORT_CONTRACT_VERSION, kind, artifact.filename, artifact.content_type,
                        artifact.sha256, artifact.size, content, bytes(artifact.provenance),
                        bytes(artifact.license))
