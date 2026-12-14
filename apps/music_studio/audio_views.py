"""Default-off raw WAV HTTP boundary. No multipart or external URLs."""
from functools import wraps
import re
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponse, JsonResponse, StreamingHttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from . import audio_library as lib, services as s
from .views import studio_view
from .wav_intake import InvalidWav, READ_BLOCK
from .audio_ingress import upload_envelope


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
    return _audio_response(request.user, asset_id, attachment=True)


class _InvalidRange(ValueError):
    pass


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
        data = self.stream.read(min(READ_BLOCK, self.remaining))
        if not data:
            self.close()
            raise s.IntegrityFailure("verified audio snapshot truncated")
        self.remaining -= len(data)
        return data

    def close(self):
        self.stream.close()


def _audio_response(user, asset_id, *, attachment, request=None):
    row, stream = lib.verified_audio(user, asset_id)
    try:
        # The complete immutable snapshot is checked before any 200/206 bytes.
        # Private ETag is only returned after owner authorization and verification.
        etag = '"' + row.sha256 + '"'
        header = request.headers.get("Range") if request is not None and not attachment else None
        if header is not None and request.headers.get("If-Range", etag) == etag:
            try:
                start, end = _byte_range(header, row.size)
            except _InvalidRange:
                stream.close()
                response = HttpResponse(status=416)
                response["Content-Range"] = f"bytes */{row.size}"
                response["Content-Length"] = "0"
            else:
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
    return _audio_response(request.user, asset_id, attachment=False, request=request)


@studio_view
@audio_gate
@login_required
@never_cache
@require_POST
@csrf_protect
def audio_delete(request, asset_id):
    lib.delete_audio(request.user, asset_id)
    return JsonResponse({"deleted": True})
