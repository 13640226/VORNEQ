"""Private original PCM WAV admission and verified retrieval (03B LAB).

Temporary files are private process-owned snapshots; no user-controlled path.
All quota-relevant writes reuse the Music Studio owner -> project lock order.
No external provider, score conversion or publication authority.
"""
from dataclasses import asdict
import hashlib
from tempfile import TemporaryFile

from django.conf import settings
from django.db import transaction

from . import services as s
from .models import MusicAudioAsset, MusicAudioChunk, MusicProject
from .vorneq_app import workspace_enabled
from .wav_intake import inspect_wav, InvalidWav, MAX_BYTES, READ_BLOCK

MAX_FILES = 200
SOURCE = "USER_IMPORTED"
RIGHTS = "UNVERIFIED_PRIVATE"


class DuplicateAudio(Exception):
    pass


def enabled():
    return (workspace_enabled() and s.enabled()
            and getattr(settings, "VORNEQ_MUSIC_AUDIO_LIBRARY_ENABLED", False) is True)


def require(user):
    if not enabled():
        raise s.StudioDisabled("audio library disabled")
    s._owner(user)


def _locked_project(user, project_id):
    s._lock_owner(user)
    project = MusicProject.objects.select_for_update().filter(pk=project_id, owner_id=user.pk).first()
    if project is None:
        raise s.NotFound("project not found")
    return project


def _asset(user, asset_id):
    row = MusicAudioAsset.objects.filter(pk=asset_id, project__owner_id=user.pk).first()
    if row is None:
        raise s.NotFound("audio not found")
    return row


class _Tee:
    def __init__(self, source, target, limit):
        self.source, self.target, self.limit = source, target, limit
        self.total = 0

    def read(self, n):
        if not 0 < n <= READ_BLOCK:
            raise InvalidWav("invalid read size")
        data = self.source.read(n)
        if not isinstance(data, bytes) or len(data) > n:
            raise InvalidWav("invalid source stream")
        self.total += len(data)
        if self.total > self.limit:
            raise InvalidWav("declared upload length exceeded")
        self.target.write(data)
        return data


def import_wav(user, project_id, stream, declared_size):
    require(user)
    if type(declared_size) is not int or not 45 <= declared_size <= min(MAX_BYTES, s.max_artifact_bytes()):
        raise s.ResourceLimitExceeded("invalid upload size")
    # Refuse another owner's project before reading any input.
    s._project(user, project_id)
    with s.job_slot(user), TemporaryFile(mode="w+b") as snapshot:
        tee = _Tee(stream, snapshot, declared_size)
        meta = inspect_wav(tee)
        if meta.size != declared_size or tee.total != declared_size:
            raise InvalidWav("declared upload size mismatch")
        with transaction.atomic():
            project = _locked_project(user, project_id)
            if project.audio_assets.filter(sha256=meta.sha256).exists():
                raise DuplicateAudio("audio already stored in project")
            if MusicAudioAsset.objects.filter(project__owner_id=user.pk).count() >= MAX_FILES:
                raise s.LimitReached("audio library count limit")
            s._check_storage(user, project.pk, meta.size)
            row = MusicAudioAsset.objects.create(project=project, title=project.title, **asdict(meta))
            snapshot.seek(0)
            digest = hashlib.sha256()
            batch = []
            remaining = meta.size
            for number in range((meta.size + READ_BLOCK - 1) // READ_BLOCK):
                wanted = min(READ_BLOCK, remaining)
                data = snapshot.read(wanted)
                if len(data) != wanted:
                    raise s.IntegrityFailure("audio snapshot length mismatch")
                digest.update(data)
                remaining -= len(data)
                batch.append(MusicAudioChunk(asset=row, number=number, size=len(data), content=data))
                if len(batch) == 8:
                    MusicAudioChunk.objects.bulk_create(batch)
                    batch.clear()
            if batch:
                MusicAudioChunk.objects.bulk_create(batch)
            if remaining or snapshot.read(1) or digest.hexdigest() != meta.sha256:
                raise s.IntegrityFailure("audio snapshot integrity mismatch")
            project.save(update_fields=["updated_at"])
        return row


def list_audio(user, project_id):
    require(user)
    project = s._project(user, project_id)
    return list(project.audio_assets.order_by("-created_at", "pk")[:MAX_FILES])


def owned_audio(user, asset_id):
    """Owner-bound metadata only (no chunk reads): lets the HTTP layer reject invalid
    ranges before any payload is rebuilt. Other owners still get NotFound (404)."""
    require(user)
    return _asset(user, asset_id)


def verified_audio(user, asset_id):
    """Return a verified open temporary file, caller owns closure.

    Full verification precedes any emitted bytes. DB chunk reads use keyset-like
    bounded index ranges rather than an unbounded cursor (also safe on SQLite).
    """
    require(user)
    out = TemporaryFile(mode="w+b")
    try:
        with s.read_slot(user):
            row = _asset(user, asset_id)
            _locked_project(user, row.project_id)
            row = _asset(user, asset_id)
            if not 45 <= row.size <= min(MAX_BYTES, s.max_artifact_bytes()):
                raise s.IntegrityFailure("stored audio size invalid")
            count = (row.size + READ_BLOCK - 1) // READ_BLOCK
            if row.chunks.count() != count:
                raise s.IntegrityFailure("stored audio chunk count mismatch")
            remaining = row.size
            for start in range(0, count, 8):
                rows = list(row.chunks.filter(number__gte=start, number__lt=min(start+8, count))
                            .order_by("number").values_list("number", "size", "content"))
                if len(rows) != min(8, count-start):
                    raise s.IntegrityFailure("stored audio sequence mismatch")
                for i, (number, size, content) in enumerate(rows):
                    data = bytes(content)
                    wanted = min(READ_BLOCK, remaining)
                    if number != start+i or size != wanted or len(data) != wanted:
                        raise s.IntegrityFailure("stored audio chunk mismatch")
                    out.write(data)
                    remaining -= len(data)
            if remaining:
                raise s.IntegrityFailure("stored audio truncated")
            out.seek(0)
            try:
                meta = inspect_wav(out)
            except InvalidWav:
                raise s.IntegrityFailure("stored audio format mismatch") from None
            if any(getattr(row, key) != value for key, value in asdict(meta).items()):
                raise s.IntegrityFailure("stored audio metadata or digest mismatch")
            out.seek(0)
        return row, out
    except BaseException:
        out.close()
        raise


def delete_audio(user, asset_id):
    require(user)
    with transaction.atomic():
        row = _asset(user, asset_id)
        project = _locked_project(user, row.project_id)
        row = _asset(user, asset_id)
        row.delete()
        project.save(update_fields=["updated_at"])
