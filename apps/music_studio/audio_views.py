"""Default-off raw WAV HTTP boundary. No multipart or external URLs."""
from functools import wraps
import logging
import os
import re
import time
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import FileResponse, Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from . import audio_library as lib, services as s
from .views import studio_view
from .wav_intake import InvalidWav, READ_BLOCK
from .audio_ingress import upload_envelope
from .stream_budget import reserve_snapshot, BudgetedSnapshot
from .range_admission import range_queue

logger = logging.getLogger("vorneq.music_audio")


def audio_gate(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not lib.enabled():
            raise Http404()
        return view(request, *args, **kwargs)
    return wrapped


def metadata(row):
    return {"id": str(row.pk), "title": row.title, "size": row.size,
            "sha256": row.sha256, "sample_rate": row.sample_rate, "channels": row.channels,
            "bits_per_sample": row.bits_per_sample, "frames": row.frames,
            "source": lib.SOURCE, "rights": lib.RIGHTS}


@studio_view
@audio_gate
@login_required
@never_cache
@require_GET
def audio_list(request, project_id):
    return JsonResponse({"audio": [metadata(row) for row in lib.list_audio(request.user, project_id)]})


@studio_view
@audio_gate
@login_required
@never_cache
@require_POST
@csrf_protect
def audio_upload(request, project_id):
    rejected, size = upload_envelope(request)
    if rejected is not None:
        return rejected
    try:
        row = lib.import_wav(request.user, project_id, request, size)
    except InvalidWav:
        return JsonResponse({"error": "invalid_wav"}, status=400)
    except (s.StorageQuotaExceeded, s.LimitReached, lib.DuplicateAudio):
        return JsonResponse({"error": "quota_or_duplicate"}, status=409)
    return JsonResponse(metadata(row), status=201)


@studio_view
@audio_gate
@login_required
@never_cache
@require_GET
def audio_download(request, asset_id):
    try:
        return _audio_response(request.user, asset_id, attachment=True)
    except s.Busy:
        return _busy()


class _InvalidRange(ValueError):
    pass


def max_range_bytes():
    """SEEK-01B-A: upper bound of one 206 body. Browsers request the next range
    themselves, so no single response holds a sync worker for the whole remainder."""
    value = getattr(settings, "VORNEQ_MUSIC_AUDIO_MAX_RANGE_BYTES", 2 * 1024 * 1024)
    if type(value) is not int or not READ_BLOCK <= value <= 64 * 1024 * 1024:
        raise ImproperlyConfigured("VORNEQ_MUSIC_AUDIO_MAX_RANGE_BYTES invalid")
    return value


def _busy():
    """Media elements cannot render HTML: empty 429 with Retry-After, never cached."""
    response = HttpResponse(status=429)
    response["Retry-After"] = "2"
    response["Content-Length"] = "0"
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


def _byte_range(header, size):
    """Single byte range; bounded integer parsing, inclusive endpoints."""
    if len(header) > 80:
        raise _InvalidRange
    match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", header, re.ASCII)
    if not match:
        raise _InvalidRange
    first, last = match.groups()
    if not first:
        suffix = int(last) if last else 0
        if suffix <= 0:
            raise _InvalidRange
        return max(0, size-suffix), size-1
    start = int(first)
    end = min(int(last), size-1) if last else size-1
    if start >= size or end < start:
        raise _InvalidRange
    return start, end


class _BoundedRange:
    """Own a verified snapshot; no file-wrapper bypass of byte limit."""
    def __init__(self, stream, start, length):
        self.stream, self.remaining = stream, length
        stream.seek(start)

    def __iter__(self):
        return self

    def __next__(self):
        if not self.remaining:
            self.close()
            raise StopIteration
        try:
            data = self.stream.read(min(READ_BLOCK, self.remaining))
        except BaseException:
            self.close()
            raise
        if not data:
            self.close()
            raise s.IntegrityFailure("verified audio snapshot truncated")
        self.remaining -= len(data)
        # The last block is already copied into bounded memory. Release the
        # snapshot now rather than waiting for another iterator pull or close.
        if not self.remaining:
            self.close()
        return data

    def close(self):
        self.stream.close()


def _range_request(user, asset_id, request, attachment):
    """Owner check and range validation BEFORE any chunk is read (SEEK-01B-A).

    Returns (start, end, row) for 206, (None, None, row|None) for a full response;
    raises _InvalidRange for 416. Other owners raise NotFound (404) before parsing."""
    header = request.headers.get("Range") if request is not None and not attachment else None
    if header is None:
        return None, None, None
    row = lib.owned_audio(user, asset_id)           # NotFound (404) for other owners first
    etag = '"' + row.sha256 + '"'
    if request.headers.get("If-Range", etag) != etag:
        return None, None, row
    start, end = _byte_range(header, row.size)       # may raise _InvalidRange
    end = min(end, start + max_range_bytes() - 1)
    return start, end, row


def _not_satisfiable(size):
    response = HttpResponse(status=416)
    response["Content-Range"] = f"bytes */{size}"
    response["Content-Length"] = "0"
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    return response


def _audio_response(user, asset_id, *, attachment, request=None):
    try:
        start, end, checked = _range_request(user, asset_id, request, attachment)
    except _InvalidRange:
        # Size comes from owner-bound metadata; no payload was rebuilt for this answer.
        return _not_satisfiable(lib.owned_audio(user, asset_id).size)
    # Reserve the whole temporary snapshot, not only the requested range.
    checked = checked if checked is not None else lib.owned_audio(user, asset_id)
    try:
        lease = reserve_snapshot(checked.size)
    except s.Busy:
        logger.info("music_audio_admission_busy stage=snapshot")
        raise
    try:
        row, raw = lib.verified_audio(user, asset_id)
    except s.Busy:
        lease.close()
        logger.info("music_audio_admission_busy stage=verified_read")
        raise
    except BaseException:
        lease.close()
        raise
    stream = BudgetedSnapshot(raw, lease)
    try:
        # The complete immutable snapshot is checked before any 200/206 bytes.
        # Private ETag is only returned after owner authorization and verification.
        if checked.size != row.size or checked.sha256 != row.sha256:
            raise s.IntegrityFailure("audio identity changed between range check and read")
        etag = '"' + row.sha256 + '"'
        if start is not None:
            length = end-start+1
            response = StreamingHttpResponse(
                _BoundedRange(stream, start, length), status=206,
                content_type="audio/wav")
            response["Content-Range"] = f"bytes {start}-{end}/{row.size}"
            response["Content-Length"] = str(length)
            response["Content-Disposition"] = f'inline; filename="vorneq-{row.pk}.wav"'
        else:
            response = FileResponse(stream, as_attachment=attachment, filename=f"vorneq-{row.pk}.wav",
                                    content_type="audio/wav")
            response["Content-Length"] = str(row.size)
        if not attachment:
            response["Accept-Ranges"] = "bytes"
            response["ETag"] = etag
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        response["X-VORNEQ-Export-SHA256"] = row.sha256
        return response
    except BaseException:
        stream.close()
        raise


@studio_view
@audio_gate
@login_required
@never_cache
@require_GET
def audio_play(request, asset_id):
    return _play_with_admission(request, asset_id)


def _play_with_admission(request, asset_id):
    """LAB-only bounded retry of transient admission, before any response bytes.

    Never sleep with a snapshot lease or inside an enclosing DB transaction.
    Permanent contention still returns the historical empty 429. No retries
    for integrity errors or downloads. Default-off keeps live behavior intact.
    """
    enabled = getattr(settings, "VORNEQ_MUSIC_AUDIO_LAB_RANGE_RETRY_ENABLED", False)
    if type(enabled) is not bool:
        raise ImproperlyConfigured("invalid LAB range retry flag")
    if enabled and (getattr(settings, "VORNEQ_ENV", None) != "development"
                    or os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID")):
        raise ImproperlyConfigured("range retry prototype is LAB-only")
    retry = enabled and request.headers.get("Range") is not None and not connection.in_atomic_block
    if not retry:
        return _retry_admission(request, asset_id, False)
    # Reject foreign owners and malformed ranges before entering the queue.
    # The actual response rechecks owner, range and integrity after admission.
    try:
        start, _, _ = _range_request(request.user, asset_id, request, False)
    except _InvalidRange:
        return _not_satisfiable(lib.owned_audio(request.user, asset_id).size)
    if start is None:
        return _retry_admission(request, asset_id, True)
    try:
        with range_queue.enter(request.user.pk):
            return _retry_admission(request, asset_id, True)
    except s.Busy:
        logger.info("music_audio_admission_busy stage=range_queue")
        return _busy()


def _retry_admission(request, asset_id, retry):
    # R11-FIX03 LAB bridge: give a paced concurrent reader time to release
    # its snapshot. The existing 31-attempt cap and all resource limits stay.
    # This is not a fairness or production admission qualification.
    began = time.monotonic()
    deadline = began + 6.0
    for attempt in range(31):
        try:
            response = _audio_response(request.user, asset_id, attachment=False, request=request)
            if attempt:
                logger.info("music_audio_admission_recovered retries=%s elapsed_ms=%d",
                            attempt, (time.monotonic() - began) * 1000)
            return response
        except s.Busy:
            if not retry or attempt == 30 or time.monotonic() >= deadline:
                if retry:
                    logger.info("music_audio_admission_exhausted retries=%s elapsed_ms=%d",
                                attempt, (time.monotonic() - began) * 1000)
                return _busy()
            # _audio_response has already released any reserved snapshot.
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return _busy()
            time.sleep(min(0.20, remaining))
    raise AssertionError("unreachable admission loop")



@studio_view
@audio_gate
@login_required
@never_cache
@require_POST
@csrf_protect
def audio_delete(request, asset_id):
    lib.delete_audio(request.user, asset_id)
    return JsonResponse({"deleted": True})
