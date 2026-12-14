"""Reject invalid upload envelopes before Django's CSRF form parser.

This is an application boundary, not a replacement for a bounded reverse
proxy/WSGI ingress, request deadlines, or host-level temporary storage quotas.
"""
from django.http import Http404, JsonResponse
from django.utils.cache import add_never_cache_headers
from django.utils.deprecation import MiddlewareMixin

from . import audio_library as lib, services as s
from .wav_intake import MAX_BYTES


def _reject(error, status):
    response = JsonResponse({"error": error}, status=status)
    add_never_cache_headers(response)
    return response, None


def upload_envelope(request):
    if (request.content_type != "application/octet-stream" or request.content_params
            or request.META.get("HTTP_TRANSFER_ENCODING") or request.META.get("HTTP_CONTENT_ENCODING")):
        return _reject("raw_pcm_wav_required", 415)
    length = request.META.get("CONTENT_LENGTH", "")
    if not isinstance(length, str) or not length.isascii() or not length.isdecimal() or len(length) > 9:
        return _reject("content_length_required", 411)
    size = int(length)
    if not 45 <= size <= min(MAX_BYTES, s.max_artifact_bytes()):
        return _reject("size_limit", 413)
    return None, size


class AudioIngressMiddleware(MiddlewareMixin):
    def process_view(self, request, view_func, view_args, view_kwargs):
        from .audio_views import audio_upload
        if view_func is not audio_upload:
            return None
        if not lib.enabled():
            raise Http404()
        if request.method != "POST":
            return None
        rejected, _ = upload_envelope(request)
        return rejected
