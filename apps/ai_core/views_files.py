"""Owner-only development attachment API, raw upload (no multipart parsing)."""
from urllib.parse import unquote

from django.db import DatabaseError
from django.http import Http404
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from . import file_intake as intake
from .conversations import repository
from .views_conversations import _enabled_user, _json, may_start


def _actor(request):
    if not intake.enabled():
        raise Http404("file intake disabled")
    user=_enabled_user(request)
    if user is None:
        return None,_json({"error":"authentication_required"},401)
    if not may_start(user):
        return None,_json({"error":"forbidden"},403)
    return user,None


@never_cache
@csrf_protect
@require_http_methods(["GET","POST"])
def attachments_view(request,conversation_id):
    user,refusal=_actor(request)
    if refusal is not None:
        return refusal
    try:
        # Reject foreign/deleted IDs before reading input or parsing.
        repository.get_conversation(user,conversation_id)
        if request.method=="GET":
            return _json({"attachments":intake.list_for(user,conversation_id)})
        try:
            length=int(request.META.get("CONTENT_LENGTH",""))
        except (ValueError,TypeError):
            return _json({"error":"invalid_upload"},400)
        if not 1<=length<=intake.MAX_INPUT:
            return _json({"error":"file_too_large"},413)
        header=request.headers.get("X-Vorneq-Filename","")
        if not 1<=len(header)<=1920 or not header.isascii():
            return _json({"error":"invalid_upload"},400)
        filename=unquote(header,encoding="utf-8",errors="strict")
        mime=request.content_type
        intake.filename_kind(filename,mime)
        raw=request.read(length+1)
        if len(raw)!=length:
            return _json({"error":"invalid_upload"},400)
        row=intake.add(user,conversation_id,filename,mime,raw)
        return _json({"attachment":intake.metadata(row)},201)
    except repository.ConversationNotFound:
        return _json({"error":"not_found"},404)
    except intake.IntakeLimit:
        return _json({"error":"attachment_limit"},409)
    except (intake.IntakeRefused,UnicodeError,OSError):
        return _json({"error":"file_refused"},400)
    except DatabaseError:
        return _json({"error":"file_intake_unavailable"},503)


@never_cache
@csrf_protect
@require_http_methods(["GET","DELETE"])
def attachment_view(request,conversation_id,attachment_id):
    user,refusal=_actor(request)
    if refusal is not None:
        return refusal
    try:
        return _json(intake.get(user,conversation_id,attachment_id,delete=request.method=="DELETE"))
    except repository.ConversationNotFound:
        return _json({"error":"not_found"},404)
    except DatabaseError:
        return _json({"error":"file_intake_unavailable"},503)
