"""Default-off raw WAV HTTP boundary. No multipart or external URLs."""
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from . import audio_library as lib, services as s
from .views import studio_view
from .wav_intake import InvalidWav, MAX_BYTES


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
    if (request.content_type != "application/octet-stream" or request.content_params
            or request.META.get("HTTP_TRANSFER_ENCODING") or request.META.get("HTTP_CONTENT_ENCODING")):
        return JsonResponse({"error": "raw_pcm_wav_required"}, status=415)
    length = request.META.get("CONTENT_LENGTH", "")
    if not isinstance(length, str) or not length.isascii() or not length.isdecimal() or len(length) > 9:
        return JsonResponse({"error": "content_length_required"}, status=411)
    size = int(length)
    if not 45 <= size <= min(MAX_BYTES, s.max_artifact_bytes()):
        return JsonResponse({"error": "size_limit"}, status=413)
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
    row, stream = lib.verified_audio(request.user, asset_id)
    try:
        response = FileResponse(stream, as_attachment=True, filename=f"vorneq-{row.pk}.wav",
                                content_type="audio/wav")
        response["Content-Length"] = str(row.size)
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
@require_POST
@csrf_protect
def audio_delete(request, asset_id):
    lib.delete_audio(request.user, asset_id)
    return JsonResponse({"deleted": True})
