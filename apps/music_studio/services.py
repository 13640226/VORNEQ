"""MUSIC-STUDIO-01 services: project, immutable score versions, export contract.

Every entry point is closed unless ``VORNEQ_MUSIC_STUDIO_ENABLED`` is true and
is owner-bound (another user's project is reported as not found).
"""
import dataclasses
import hashlib
import re
from dataclasses import dataclass

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.midi import export_midi
from apps.ai_core.music_composer.musicxml import export_musicxml
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.compat import from_c01, to_c01
from apps.ai_core.music_core.errors import CoreError
from apps.ai_core.music_core.score import Score, ScoreVersion, new_version
from apps.ai_core.music_core.taxonomy import core_registry
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.ai_core.music_core.registry import LicenseRecord, RecordMeta

from .models import MusicArtifact, MusicProject, MusicScoreVersion

EXPORT_CONTRACT_VERSION = "music-export-v2"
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


# ------------------------------------------------------------ canonical V2 score
def score_to_json(score):
    if type(score) is not Score:
        raise ValueError("V2 score required")
    return serialize.dumps(score).decode("utf-8")


def score_from_json(text):
    if type(text) is not str:
        raise ValueError("V2 canonical text required")
    try:
        score = serialize.loads(text.encode("utf-8"))
    except (CoreError, UnicodeError) as exc:
        raise ValueError("invalid canonical V2 score") from exc
    if type(score) is not Score:
        raise ValueError("V2 score required")
    return score


def _owner(user):
    if not getattr(user, "is_authenticated", False) or user.pk is None:
        raise NotFound("project not found")
    return OwnerRef("user", f"user-{user.pk}")


def _project(user, project_id):
    _owner(user)
    project = MusicProject.objects.filter(pk=project_id, owner_id=user.pk).first()
    if project is None:
        raise NotFound("project not found")
    return project


def _checked_version(row):
    raw = row.score_json.encode("utf-8")
    if hashlib.sha256(raw).hexdigest() != row.digest:
        raise ValueError("stored score integrity check failed")
    score = score_from_json(row.score_json)
    if score.provenance.owner != OwnerRef("user", f"user-{row.project.owner_id}"):
        raise ValueError("stored score owner mismatch")
    try:
        version = ScoreVersion(row.core_version_id, row.parent_version_id, score)
    except CoreError as exc:
        raise ValueError("stored V2 version integrity check failed") from exc
    previous = row.project.versions.filter(number=row.number - 1).values_list(
        "core_version_id", flat=True).first()
    if row.number == 1:
        if row.parent_version_id is not None:
            raise ValueError("invalid initial version")
    elif previous is None or previous != row.parent_version_id:
        raise ValueError("stored version chain mismatch")
    return version


def create_project(user, title):
    _require_enabled()
    _owner(user)
    if type(title) is not str or not title.strip() or len(title.strip()) > 120:
        raise ValueError("invalid title")
    # XML 1.0-invalid control characters and surrogates must not reach exporters.
    if any(not (ord(c) in (9, 10, 13) or 32 <= ord(c) <= 0xD7FF or
                0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)
           for c in title):
        raise ValueError("invalid title")
    return MusicProject.objects.create(owner=user, title=title.strip())


def save_score_version(user, project_id, score, *, generator="music-core-v2", spec=None):
    """Trusted typed internal input only. This is not external MIDI/XML admission."""
    _require_enabled()
    owner = _owner(user)
    _project(user, project_id)
    if type(score) is not Score or score.provenance.owner != owner:
        raise ValueError("V2 score owner mismatch")
    # Cross-owner track provenance requires a separate licensed import path.
    for track in score.tracks:
        if track.provenance is not None and track.provenance.owner != owner:
            raise ValueError("V2 track owner mismatch")
    score_json = score_to_json(score)
    digest = hashlib.sha256(score_json.encode("utf-8")).hexdigest()
    with transaction.atomic():
        project = MusicProject.objects.select_for_update().filter(pk=project_id, owner_id=user.pk).first()
        if project is None:
            raise NotFound("project not found")
        existing = project.versions.filter(digest=digest).first()
        if existing is not None:
            _checked_version(existing)
            return existing
        last = project.versions.order_by("-number").first()
        parent = _checked_version(last) if last else None
        version = new_version(score, parent)
        row = MusicScoreVersion.objects.create(
            project=project, number=(last.number + 1 if last else 1),
            generator=generator, spec=spec or {}, score_json=score_json, digest=digest,
            core_version_id=version.version_id, parent_version_id=version.parent_id,
            export_title=project.title)
        project.save(update_fields=["updated_at"])
        return row


def compose_version(user, project_id, spec):
    """C01 is a generation adapter, not the persisted score model."""
    _require_enabled()
    _project(user, project_id)
    cm.validate_spec(spec)
    score = from_c01(compose(spec), Provenance("C01_COMPOSER", _owner(user), cm.VERSION))
    return save_score_version(user, project_id, score, generator=cm.VERSION,
                              spec=dataclasses.asdict(spec))


def read_score_version(user, version_id):
    _require_enabled()
    _owner(user)
    row = MusicScoreVersion.objects.select_related("project").filter(
        pk=version_id, project__owner_id=user.pk).first()
    if row is None:
        raise NotFound("version not found")
    return _checked_version(row)


def music_catalog(user):
    """Descriptive V2 registry; no device discovery, authorization or I/O."""
    _require_enabled()
    _owner(user)
    return core_registry()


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


def provenance_for(version, *, core=None):
    owner = OwnerRef("user", f"user-{version.project.owner_id}")
    core = _checked_version(version) if core is None else core
    return serialize.dumps(Provenance(core.score.provenance.source_kind, owner,
                                      source_ref=f"sha256:{version.digest}",
                                      parent_ref=core.score.provenance.parent_ref))


def license_for(version):
    uid = version.project.owner_id
    owner = OwnerRef("user", f"user-{uid}")
    record = LicenseRecord(f"vorneq:license:user-{uid}",
                           RecordMeta((("en", "Rights not verified; private export only"),), owner),
                           "UNKNOWN", "Unknown", "PENDING")
    return serialize.dumps(record)


def _filename(title, number, ext):
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "score"
    return f"{slug}-v{number}.{ext}"


def export_version(user, version_id, kind):
    """Return the export for ``kind``; stored once per version (artifact registry)."""
    _require_enabled()
    _owner(user)
    if kind not in (*FORMATS, MusicArtifact.V2JSON):
        raise ValueError("unsupported export format")
    version = MusicScoreVersion.objects.select_related("project").filter(
        pk=version_id, project__owner_id=user.pk).first()
    if version is None:
        raise NotFound("version not found")
    core = _checked_version(version)
    artifact = version.artifacts.filter(kind=kind).first()
    if artifact is None:
        if kind == MusicArtifact.V2JSON:
            content_type, ext = "application/json", "vorneq.json"
            content = serialize.dumps(core)
        else:
            content_type, ext, writer = FORMATS[kind]
            try:
                score = to_c01(core.score)
            except CoreError as exc:
                raise ValueError("EXPORT_UNREPRESENTABLE_V2: use v2json") from exc
            content = writer(score, title=version.export_title) if kind == MusicArtifact.MUSICXML else writer(score)
        try:
            with transaction.atomic():
                artifact = MusicArtifact.objects.create(
                    version=version, kind=kind, content=content, sha256=hashlib.sha256(content).hexdigest(),
                    size=len(content), content_type=content_type,
                    filename=_filename(version.export_title, version.number, ext),
                    provenance=provenance_for(version, core=core), license=license_for(version))
        except IntegrityError:                       # concurrent export of the same version/kind
            artifact = version.artifacts.get(kind=kind)
    content = bytes(artifact.content)
    if hashlib.sha256(content).hexdigest() != artifact.sha256 or len(content) != artifact.size:
        raise ValueError("stored artifact integrity check failed")
    if bytes(artifact.provenance) != provenance_for(version, core=core) or bytes(artifact.license) != license_for(version):
        raise ValueError("stored artifact metadata integrity check failed")
    return ExportResult(EXPORT_CONTRACT_VERSION, kind, artifact.filename, artifact.content_type,
                        artifact.sha256, artifact.size, content, bytes(artifact.provenance),
                        bytes(artifact.license))
