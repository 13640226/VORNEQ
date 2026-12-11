"""MUSIC-STUDIO-01 services: project, immutable score versions, export contract.

Every entry point is closed unless ``VORNEQ_MUSIC_STUDIO_ENABLED`` is true and
is owner-bound (another user's project is reported as not found).
"""
import dataclasses
import hashlib
import re
from dataclasses import dataclass

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import BinaryField, Func, IntegerField, Sum
from django.db.models.functions import Substr

from apps.ai_core.music_composer import models as cm
from apps.ai_core.music_composer.compose import compose
from apps.ai_core.music_composer.errors import ComposerError
from apps.ai_core.music_composer.midi import export_midi
from apps.ai_core.music_composer.musicxml import MusicXMLError, export_musicxml
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.compat import from_c01, to_c01
from apps.ai_core.music_core.errors import CoreError
from apps.ai_core.music_core.events import NoteEvent
from apps.ai_core.music_core.score import Score, ScoreVersion, new_version
from apps.ai_core.music_core.taxonomy import core_registry
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.ai_core.music_core.registry import LicenseRecord, RecordMeta

from .jobs import Busy, JobAborted, job_slot  # noqa: F401  (re-exported for views)
from .models import MusicArtifact, MusicProject, MusicScoreVersion
from .streaming import CHUNK_BYTES, PrivateStage, StageBusy, StageLimit

EXPORT_CONTRACT_VERSION = "music-export-v2"
FORMATS = {
    MusicArtifact.MIDI: ("audio/midi", "mid", export_midi),
    MusicArtifact.MUSICXML: ("application/vnd.recordare.musicxml+xml", "musicxml", export_musicxml),
}


class StudioDisabled(Exception):
    pass


class NotFound(Exception):
    pass


class IntegrityFailure(ValueError):
    """Stored data failed verification (corruption or tampering) - a server-side
    incident, never a user input error. Raised with a generic message only."""


class ExportUnrepresentable(ValueError):
    """The V2 score holds data the requested narrow format cannot carry losslessly."""


class ResourceLimitExceeded(Exception):
    """The job would need more memory than the per-job budget allows (refused before loading)."""


class StorageQuotaExceeded(Exception):
    """A per-user / per-project stored-bytes or per-artifact size limit was reached."""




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
        score = serialize.loads_text(text)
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


def _checked_version(row, *, with_depth=False):
    try:
        if type(row.digest) is not str or len(row.digest) != 64:
            raise ValueError("stored digest invalid")
        if with_depth:
            score, depth = serialize.loads_text(row.score_json, expected_digest=row.digest, _with_depth=True)
        else:
            score = serialize.loads_text(row.score_json, expected_digest=row.digest)
        if type(score) is not Score:
            raise ValueError("V2 score required")
    except (CoreError, ValueError, UnicodeError):
        raise IntegrityFailure("stored score integrity check failed") from None
    if score.provenance.owner != OwnerRef("user", f"user-{row.project.owner_id}"):
        raise IntegrityFailure("stored score owner mismatch")
    try:
        version = ScoreVersion(row.core_version_id, row.parent_version_id, score)
    except CoreError:
        raise IntegrityFailure("stored V2 version integrity check failed") from None
    previous = row.project.versions.filter(number=row.number - 1).values_list(
        "core_version_id", flat=True).first()
    if row.number == 1:
        if row.parent_version_id is not None:
            raise IntegrityFailure("invalid initial version")
    elif previous is None or previous != row.parent_version_id:
        raise IntegrityFailure("stored version chain mismatch")
    return (version, depth) if with_depth else version


class LimitReached(Exception):
    """A per-user product resource limit (MUSIC-STUDIO-02A) was reached."""


def max_projects():
    return int(getattr(settings, "VORNEQ_MUSIC_STUDIO_MAX_PROJECTS", 100))


def max_versions():
    return int(getattr(settings, "VORNEQ_MUSIC_STUDIO_MAX_VERSIONS", 200))


MIB = 1024 * 1024


def max_user_bytes():
    """Stored score + artifact bytes per user (all projects)."""
    return int(getattr(settings, "VORNEQ_MUSIC_STUDIO_MAX_USER_BYTES", 256 * MIB))


def max_project_bytes():
    return int(getattr(settings, "VORNEQ_MUSIC_STUDIO_MAX_PROJECT_BYTES", 128 * MIB))


# Peak resident-memory growth per stored score byte, measured per request in a fresh
# process on the 100k-note fixture (16.7 MB payload, PostgreSQL 16): read/verify 7.8x,
# download 8.8x, V2JSON export 16.4x (see docs/music/evidence/FIX05). Rounded up.
JOB_MEMORY_FACTOR = 17


def max_job_memory_bytes():
    """Per-job memory budget used for admission (preflight, before any payload is loaded)."""
    return int(getattr(settings, "VORNEQ_MUSIC_STUDIO_MAX_JOB_MEMORY_BYTES", 320 * MIB))


def _preflight_payload(nbytes):
    if nbytes * JOB_MEMORY_FACTOR > max_job_memory_bytes():
        raise ResourceLimitExceeded("score too large for the per-job memory budget")


def _preflight_version(user, version_id):
    """Cheap SQL size probe (octet_length), so oversized scores are refused unloaded."""
    size = (MusicScoreVersion.objects.filter(pk=version_id, project__owner_id=user.pk)
            .annotate(n=_OctetLength("score_json")).values_list("n", flat=True).first())
    if size is None:
        raise NotFound("version not found")
    _preflight_payload(int(size))


def max_artifact_bytes():
    """Per exported file. The Music Core V2 contract cap (64 MiB serialized) is unchanged."""
    return int(getattr(settings, "VORNEQ_MUSIC_STUDIO_MAX_ARTIFACT_BYTES", 64 * MIB))


class _OctetLength(Func):
    """Byte length of a text column (PostgreSQL octet_length; SQLite blob length)."""
    function = "OCTET_LENGTH"
    output_field = IntegerField()

    def as_sqlite(self, compiler, connection, **extra):
        return self.as_sql(compiler, connection, template="LENGTH(CAST(%(expressions)s AS BLOB))", **extra)


def stored_bytes(user, project_id=None):
    """Aggregate stored score + artifact bytes, computed from the rows (deleting a
    project frees its quota automatically). Never loads payloads into Python."""
    versions = MusicScoreVersion.objects.filter(project__owner_id=user.pk)
    artifacts = MusicArtifact.objects.filter(version__project__owner_id=user.pk)
    if project_id is not None:
        versions = versions.filter(project_id=project_id)
        artifacts = artifacts.filter(version__project_id=project_id)
    score = versions.aggregate(v=Sum(_OctetLength("score_json")))["v"] or 0
    return int(score) + int(artifacts.aggregate(v=Sum("size"))["v"] or 0)


def _lock_owner(user):
    """Serialize all quota-relevant writes of one user (lock order: user row, then project row)."""
    get_user_model().objects.select_for_update().filter(pk=user.pk).values_list("pk", flat=True).first()


def _check_storage(user, project_id, added):
    if stored_bytes(user, project_id) + added > max_project_bytes():
        raise StorageQuotaExceeded("project storage limit reached")
    if stored_bytes(user) + added > max_user_bytes():
        raise StorageQuotaExceeded("storage limit reached")


def clean_title(title):
    if type(title) is not str or not title.strip() or len(title.strip()) > 120:
        raise ValueError("invalid title")
    # XML 1.0-invalid control characters and surrogates must not reach exporters.
    if any(not (ord(c) in (9, 10, 13) or 32 <= ord(c) <= 0xD7FF or
                0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)
           for c in title):
        raise ValueError("invalid title")
    return title.strip()


def create_project(user, title):
    _require_enabled()
    _owner(user)
    title = clean_title(title)
    with transaction.atomic():
        _lock_owner(user)                 # count and create under the same per-user lock
        if MusicProject.objects.filter(owner_id=user.pk).count() >= max_projects():
            raise LimitReached("project limit reached")
        return MusicProject.objects.create(owner=user, title=title)


# ------------------------------------------------------------ workspace (MUSIC-STUDIO-02A)
def list_projects(user):
    """The caller's projects, newest first. Never loads score payloads."""
    _require_enabled()
    _owner(user)
    return list(MusicProject.objects.filter(owner_id=user.pk).order_by("-updated_at", "-created_at"))


def get_project(user, project_id):
    _require_enabled()
    return _project(user, project_id)


def rename_project(user, project_id, title):
    """Changes the project title only. Stored versions keep their export title snapshot."""
    _require_enabled()
    title = clean_title(title)
    with transaction.atomic():
        project = MusicProject.objects.select_for_update().filter(pk=project_id, owner_id=user.pk).first()
        if project is None:
            raise NotFound("project not found")
        project.title = title
        project.save(update_fields=["title", "updated_at"])
    return project


def delete_project(user, project_id):
    """Erase the project with all versions and artifacts (owner only, irreversible)."""
    _require_enabled()
    _owner(user)
    with transaction.atomic():
        _lock_owner(user)                 # same lock order as compose/export: user -> project
        project = MusicProject.objects.select_for_update().filter(pk=project_id, owner_id=user.pk).first()
        if project is None:
            raise NotFound("project not found")
        project.delete()


def project_versions(user, project_id):
    """Version history, newest first, without the (up to 64 MiB) score payload."""
    project = get_project(user, project_id)
    return list(project.versions.defer("score_json", "spec").order_by("-number"))


def get_version_row(user, version_id):
    _require_enabled()
    _owner(user)
    row = (MusicScoreVersion.objects.select_related("project").defer("score_json")
           .filter(pk=version_id, project__owner_id=user.pk).first())
    if row is None:
        raise NotFound("version not found")
    return row


def version_artifacts(row):
    """Artifact registry entries of one version, without their content bytes."""
    return list(row.artifacts.defer("content", "provenance", "license").order_by("kind"))


@dataclass(frozen=True)
class TrackSummary:
    track_id: str
    name: str
    channel: object
    program: object
    percussion: bool
    notes: int
    automation_lanes: int


@dataclass(frozen=True)
class ScoreSummary:
    title: str
    tracks: tuple
    notes: int
    events: int
    tempo_bpm: str
    meter: str
    key: str
    length_quarters: str
    sections: int


def score_summary(version):
    """Read-only facts of a canonical V2 score for display (no export, no mutation)."""
    score = version.score
    tracks, notes, events = [], 0, 0
    for tr in score.tracks:
        n = sum(1 for ev in tr.events if type(ev.payload) is NoteEvent)
        notes += n
        events += len(tr.events)
        tracks.append(TrackSummary(tr.track_id, tr.name, tr.instrument.channel, tr.instrument.program,
                                   bool(tr.instrument.percussion), n, len(tr.automation)))
    tempo = score.tempo_map.points[0].bpm_milli
    meter = score.meter_map.points[0]
    length = score.length
    return ScoreSummary(
        title=score.title, tracks=tuple(tracks), notes=notes, events=events,
        tempo_bpm=f"{tempo // 1000}" if tempo % 1000 == 0 else f"{tempo / 1000:g}",
        meter=f"{meter.numerator}/{meter.denominator}",
        key=score.key_map.points[0].label,
        length_quarters=str(length.num) if length.den == 1 else f"{length.num}/{length.den}",
        sections=len(score.sections))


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
    raw = serialize.dumps(score)
    payload_size = len(raw)
    _preflight_payload(payload_size)   # never store what could not be loaded again
    digest = hashlib.sha256(raw).hexdigest()
    score_json = raw.decode("utf-8")
    del raw
    with transaction.atomic():
        _lock_owner(user)
        project = MusicProject.objects.select_for_update().filter(pk=project_id, owner_id=user.pk).first()
        if project is None:
            raise NotFound("project not found")
        existing = project.versions.filter(digest=digest).first()
        if existing is not None:
            _checked_version(existing)
            return existing
        if project.versions.count() >= max_versions():
            raise LimitReached("version limit reached")
        _check_storage(user, project.pk, payload_size)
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
    with job_slot(user):                  # compose + persist are one admitted, time-bounded job
        score = from_c01(compose(spec), Provenance("C01_COMPOSER", _owner(user), cm.VERSION))
        return save_score_version(user, project_id, score, generator=cm.VERSION,
                                  spec=dataclasses.asdict(spec))


def read_score_version(user, version_id):
    """Parses and verifies up to the V2 contract size - admitted as a job."""
    _require_enabled()
    _owner(user)
    _preflight_version(user, version_id)
    with job_slot(user):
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


def _export_row(user, version_id, kind, *, with_depth=False):
    _require_enabled()
    _owner(user)
    if kind not in (*FORMATS, MusicArtifact.V2JSON):
        raise ValueError("unsupported export format")
    _preflight_version(user, version_id)
    version = MusicScoreVersion.objects.select_related("project").filter(
        pk=version_id, project__owner_id=user.pk).first()
    if version is None:
        raise NotFound("version not found")
    if with_depth:
        core, depth = _checked_version(version, with_depth=True)
        return version, core, depth
    return version, _checked_version(version)


def _verified_result(version, core, artifact, kind):
    content = bytes(artifact.content)
    if hashlib.sha256(content).hexdigest() != artifact.sha256 or len(content) != artifact.size:
        raise IntegrityFailure("stored artifact integrity check failed")
    if bytes(artifact.provenance) != provenance_for(version, core=core) or bytes(artifact.license) != license_for(version):
        raise IntegrityFailure("stored artifact metadata integrity check failed")
    return ExportResult(EXPORT_CONTRACT_VERSION, kind, artifact.filename, artifact.content_type,
                        artifact.sha256, artifact.size, content, bytes(artifact.provenance),
                        bytes(artifact.license))


def _render(version, core, kind):
    if kind == MusicArtifact.V2JSON:
        return "application/json", "vorneq.json", serialize.dumps(core)
    content_type, ext, writer = FORMATS[kind]
    try:
        score = to_c01(core.score)
        content = writer(score, title=version.export_title) if kind == MusicArtifact.MUSICXML else writer(score)
    except (CoreError, ComposerError, MusicXMLError) as exc:
        raise ExportUnrepresentable("EXPORT_UNREPRESENTABLE_V2: use v2json") from exc
    return content_type, ext, content


def stored_export(user, version_id, kind):
    """Read-only (safe for GET/HEAD): the already stored artifact, verified. Never creates
    one. Verification parses the score, so it runs as an admitted job."""
    if kind == MusicArtifact.V2JSON:
        return _materialized_v2json(user, version_id, create=False)
    _require_enabled()
    _owner(user)
    with job_slot(user):
        version, core = _export_row(user, version_id, kind)
        artifact = version.artifacts.filter(kind=kind).first()
        if artifact is None:
            raise NotFound("export not prepared")
        return _verified_result(version, core, artifact, kind)


def export_version(user, version_id, kind):
    """Create (once) and return the export for ``kind`` - a state-changing operation
    (POST only in the UI). Loading, rendering and storing run as one admitted job, so a
    job that loses its slot (timeout, crash) cannot store anything."""
    if kind == MusicArtifact.V2JSON:
        return _materialized_v2json(user, version_id, create=True)
    _require_enabled()
    _owner(user)
    with job_slot(user):
        version, core = _export_row(user, version_id, kind)
        artifact = version.artifacts.filter(kind=kind).first()
        if artifact is None:
            content_type, ext, content = _render(version, core, kind)
            if len(content) > max_artifact_bytes():
                raise StorageQuotaExceeded("artifact too large")
            try:
                with transaction.atomic():
                    _lock_owner(user)
                    # lock order user -> project; a concurrent delete wins cleanly (NotFound)
                    if not MusicProject.objects.select_for_update().filter(
                            pk=version.project_id, owner_id=user.pk).exists():
                        raise NotFound("project not found")
                    artifact = version.artifacts.filter(kind=kind).first()
                    if artifact is None:
                        _check_storage(user, version.project_id, len(content))
                        artifact = MusicArtifact.objects.create(
                            version=version, kind=kind, content=content,
                            sha256=hashlib.sha256(content).hexdigest(), size=len(content),
                            content_type=content_type,
                            filename=_filename(version.export_title, version.number, ext),
                            provenance=provenance_for(version, core=core), license=license_for(version))
            except IntegrityError:               # concurrent export of the same version/kind
                artifact = version.artifacts.filter(kind=kind).first()
                if artifact is None:
                    raise NotFound("version not found") from None
        return _verified_result(version, core, artifact, kind)


# FIX05D: V2JSON streaming publication and verified private download.
# BinaryField remains the durable store; one bounded materialization is needed
# for ORM INSERT. No file path or partial bytes are published.
@dataclass(frozen=True)
class StagedExport:
    contract: str
    kind: str
    filename: str
    content_type: str
    sha256: str
    size: int
    provenance: bytes
    license: bytes
    file: object

    def close(self):
        if self.file is not None:
            self.file.close()


def _artifact_chunks(qs, size):
    for offset in range(0, size, CHUNK_BYTES):
        count = min(CHUNK_BYTES, size - offset)
        part = qs.annotate(chunk=Substr("content", offset + 1, count, output_field=BinaryField())).values_list("chunk", flat=True).first()
        if part is None or len(part) != count:
            raise IntegrityFailure("stored artifact integrity check failed")
        yield bytes(part)


def _stage_stored_v2json(artifact, expected_digest, expected_filename, provenance, license, *, retain_file=True):
    if (artifact.sha256 != expected_digest or artifact.filename != expected_filename
            or artifact.content_type != "application/json"
            or bytes(artifact.provenance) != provenance or bytes(artifact.license) != license):
        raise IntegrityFailure("stored artifact metadata integrity check failed")
    if type(artifact.size) is not int or artifact.size <= 0:
        raise IntegrityFailure("stored artifact integrity check failed")
    if artifact.size > min(max_artifact_bytes(), serialize.MAX_SERIALIZED_BYTES):
        raise ResourceLimitExceeded("artifact too large for verification")
    _preflight_payload(artifact.size)
    qs = MusicArtifact.objects.filter(pk=artifact.pk)
    actual = qs.annotate(n=Func("content", function="LENGTH", output_field=IntegerField())).values_list("n", flat=True).first()
    if actual != artifact.size:
        raise IntegrityFailure("stored artifact integrity check failed")
    file = None
    if retain_file:
        with PrivateStage(artifact.size) as stage:
            try:
                for part in _artifact_chunks(qs, artifact.size):
                    stage.write(part)
                stage.seal(artifact.size, artifact.sha256)
            except (OSError, StageLimit) as exc:
                raise IntegrityFailure("stored artifact integrity check failed") from exc
            file = stage.detach()
    else:
        # POST does not return content. Verify every stored byte inside the
        # same transaction, but do not copy it to a second private file.
        h = hashlib.sha256()
        size = 0
        for part in _artifact_chunks(qs, artifact.size):
            size += len(part)
            if size > artifact.size:
                raise IntegrityFailure("stored artifact integrity check failed")
            h.update(part)
        if size != artifact.size or h.hexdigest() != artifact.sha256:
            raise IntegrityFailure("stored artifact integrity check failed")
    return StagedExport(EXPORT_CONTRACT_VERSION, MusicArtifact.V2JSON, artifact.filename,
                        artifact.content_type, artifact.sha256, artifact.size,
                        provenance, license, file)


# Only used with the exact text that _checked_version has just authenticated,
# reconstructed, fully re-encoded and compared, with its encoder depth witness.
# No untrusted-input or public admission API is added.
def _verified_version_parts(core, text, depth):
    if depth + 1 >= serialize.MAX_JSON_DEPTH:
        return None  # original encoder remains authoritative at the depth boundary
    start = '{"format":"%s","root":' % serialize.FORMAT
    end = ',"version":%d}' % serialize.FORMAT_VERSION
    if not text.startswith(start) or not text.endswith(end):
        raise IntegrityFailure("stored score integrity check failed")
    # Both IDs were validated and version_digest was independently recomputed
    # by the real ScoreVersion constructor in _checked_version.
    parent = "null" if core.parent_id is None else '"%s"' % core.parent_id
    head = (start + '{"@":"ScoreVersion","f":["%s",%s,' % (core.version_id,parent)).encode("ascii")
    tail = ("]}" + end).encode("ascii")
    return head, text, len(start), len(text)-len(end), tail


def _write_verified_version(parts, sink):
    head, text, lo, hi, tail = parts
    def chunks():
        yield head
        # At most 64 KiB of UTF-8 bytes even for astral text.
        for offset in range(lo, hi, 16384):
            yield text[offset:min(offset+16384,hi)].encode("utf-8","strict")
        yield tail
    total=0
    for raw in chunks():
        total+=len(raw)
        if total > serialize.MAX_SERIALIZED_BYTES:
            raise CoreError("SERIAL_SIZE")
        n=sink.write(raw)
        if type(n) is not int or n!=len(raw):
            raise OSError("canonical sink short write")
    return total


class _DigestSink:
    def __init__(self,h):
        self.h=h
    def write(self,raw):
        self.h.update(raw)
        return len(raw)


def _v2json_job(user, version_id, *, create, materialize=False, retain_file=True):
    if not retain_file and (not create or materialize):
        raise ValueError("invalid private staging mode")
    _require_enabled()
    _owner(user)
    result = None
    try:
        with job_slot(user):
            version, core, depth = _export_row(user, version_id, MusicArtifact.V2JSON, with_depth=True)
            provenance = provenance_for(version, core=core)
            license = license_for(version)
            filename = _filename(version.export_title, version.number, "vorneq.json")
            project_id = version.project_id
            parts = _verified_version_parts(core, version.score_json, depth)
            del version
            if parts is not None:
                # The verified text suffices; release the decoded graph before
                # staging or BinaryField materialization.
                del core
            if create:
                _lock_owner(user)
            # Stabilize ownership and concurrent project deletion until verification
            # and publication finish. Create retains the established user -> project order.
            if not MusicProject.objects.select_for_update().filter(pk=project_id, owner_id=user.pk).exists():
                raise NotFound("project not found")
            qs = MusicArtifact.objects.select_for_update().filter(version_id=version_id, kind=MusicArtifact.V2JSON).defer("content")
            artifact = qs.first()
            if artifact is None:
                if not create:
                    raise NotFound("export not prepared")
                try:
                    with PrivateStage(min(max_artifact_bytes(), serialize.MAX_SERIALIZED_BYTES)) as stage:
                        if parts is None:
                            n = serialize.write_canonical(core, stage)
                            del core
                        else:
                            n = _write_verified_version(parts, stage)
                        del parts
                        size, digest = stage.seal(expected_size=n)
                        _preflight_payload(size)
                        _check_storage(user, project_id, size)
                        # One bounded materialization is required by BinaryField.
                        file = stage.detach()
                        try:
                            content = file.read(size + 1)
                        finally:
                            file.close()
                        if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
                            raise IntegrityFailure("staged artifact integrity check failed")
                        MusicArtifact.objects.create(version_id=version_id, kind=MusicArtifact.V2JSON,
                            content=content, sha256=digest, size=size, content_type="application/json",
                            filename=filename, provenance=provenance, license=license)
                        del content
                except StageLimit as exc:
                    raise StorageQuotaExceeded("artifact too large") from exc
                except OSError as exc:
                    raise JobAborted("artifact staging failed") from exc
                artifact = qs.first()
                if artifact is None:
                    raise IntegrityFailure("stored artifact integrity check failed")
            else:
                h = hashlib.sha256()
                if parts is None:
                    serialize.update_digest(h, core)
                    del core
                else:
                    _write_verified_version(parts, _DigestSink(h))
                del parts
                digest = h.hexdigest()
            result = _stage_stored_v2json(artifact, digest, filename, provenance, license, retain_file=retain_file)
            if materialize:
                content = result.file.read(result.size + 1)
                if len(content) != result.size or hashlib.sha256(content).hexdigest() != result.sha256:
                    raise IntegrityFailure("stored artifact integrity check failed")
                legacy = ExportResult(result.contract, result.kind, result.filename, result.content_type,
                                      result.sha256, result.size, content, result.provenance, result.license)
                result.close()
                result = None
        # No file or bytes are handed to the caller until job_slot completes.
        return legacy if materialize else result
    except StageBusy as exc:
        if result is not None:
            result.close()
        raise Busy("private artifact staging busy") from exc
    except BaseException:
        if result is not None:
            result.close()
        raise


def prepare_export(user, version_id, kind):
    """POST path: publish once; do not materialize a return payload for V2JSON."""
    if kind != MusicArtifact.V2JSON:
        export_version(user, version_id, kind)
        return
    result = _v2json_job(user, version_id, create=True, retain_file=False)
    result.close()


def open_stored_v2json(user, version_id):
    """GET/HEAD path: return a verified private handle; no deferred database reads."""
    return _v2json_job(user, version_id, create=False)


def _materialized_v2json(user, version_id, *, create):
    """Retain the existing bytes-returning API inside the admitted job."""
    return _v2json_job(user, version_id, create=create, materialize=True)
