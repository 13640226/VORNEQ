"""MEMORY-01 JSON API (/api/memory/v1/).

Every route: VORNEQ_MEMORY_ENABLED (otherwise 404), authenticated active user
(otherwise 401), per-user rate limit (cache-backed, fails closed with 503),
owner-bound data access (foreign or unknown IDs -> 404), strict JSON objects
with a body limit, stable error codes without input echo, Cache-Control
no-store. Unsafe methods are CSRF-protected. Content is never logged.
"""
from datetime import datetime, timezone as dt_timezone
import json
import logging
import uuid

from django.core.cache import cache
from django.db import DatabaseError
from django.http import Http404, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from . import flags, services
from .policy import MemoryServiceError

_log = logging.getLogger(__name__)
MAX_BODY = 16384
MAX_PAGE = 100
MAX_OFFSET = 100000
STATUS = {"not_found": 404, "consent_required": 403, "duplicate_memory": 409, "quota_exceeded": 409,
          "retrieval_disabled": 409, "memory_busy": 503, "scope_not_available": 400}


class _Refusal(Exception):
    def __init__(self, code, status):
        super().__init__(code)
        self.code, self.status = code, status


def _json(data, status=200):
    reply = JsonResponse(data, status=status)
    reply["Cache-Control"] = "private, no-store"
    return reply


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _body(request, allowed):
    if request.content_type != "application/json":
        raise _Refusal("json_only", 415)
    try:
        length = int(request.META.get("CONTENT_LENGTH") or "0")
    except ValueError:
        raise _Refusal("invalid_input", 400) from None
    if length < 0 or length > MAX_BODY:
        raise _Refusal("request_too_large", 413)
    raw = request.body
    if len(raw) > MAX_BODY:
        raise _Refusal("request_too_large", 413)
    try:
        body = json.loads(raw.decode("utf-8") or "{}", object_pairs_hook=_strict_object)
    except (ValueError, UnicodeDecodeError):
        raise _Refusal("invalid_json", 400) from None
    if not isinstance(body, dict):
        raise _Refusal("invalid_json", 400)
    if set(body) - set(allowed):
        raise _Refusal("invalid_fields", 400)
    return body


def _throttle(user, kind):
    limit = flags.limit(f"rate_{kind}_per_minute")
    minute = datetime.now(dt_timezone.utc).strftime("%Y%m%d%H%M")
    key = f"memory:rate:{kind}:{user.pk}:{minute}"
    try:
        cache.add(key, 0, timeout=90)
        count = cache.incr(key)
    except Exception:
        raise _Refusal("rate_limit_unavailable", 503) from None
    if count > limit:
        raise _Refusal("rate_limited", 429)


def _int(request, name, default, low, high):
    raw = request.GET.get(name)
    if raw is None:
        return default
    if not (raw.isascii() and raw.isdecimal()) or len(raw) > 7:
        raise _Refusal("invalid_input", 400)
    value = int(raw)
    if not low <= value <= high:
        raise _Refusal("invalid_input", 400)
    return value


def _uuid(raw):
    if raw is None or raw == "":
        return None
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError, AttributeError):
        raise _Refusal("invalid_input", 400) from None


def endpoint(*methods):
    def wrap(view):
        @never_cache
        @csrf_protect
        @require_http_methods(list(methods))
        def run(request, *args, **kwargs):
            if not flags.enabled():
                raise Http404("memory disabled")
            user = request.user
            if not (user.is_authenticated and user.is_active):
                return _json({"error": "authentication_required"}, 401)
            try:
                _throttle(user, "read" if request.method == "GET" else "write")
                return view(request, user, *args, **kwargs)
            except _Refusal as exc:
                return _json({"error": exc.code}, exc.status)
            except MemoryServiceError as exc:
                return _json({"error": exc.code}, STATUS.get(exc.code, 400))
            except DatabaseError as exc:
                _log.warning("memory_persistence_unavailable kind=%s", type(exc).__name__)
                return _json({"error": "persistence_unavailable"}, 503)
        run.__name__ = view.__name__
        return run
    return wrap


@endpoint("GET", "POST")
def memories_view(request, user):
    if request.method == "GET":
        limit = _int(request, "limit", 20, 1, MAX_PAGE)
        offset = _int(request, "offset", 0, 0, MAX_OFFSET)
        scope = request.GET.get("scope") or None
        items, total = services.list_memories(user, scope=scope, conversation_id=_uuid(request.GET.get("conversation_id")),
                                              trash=request.GET.get("trash") == "1", limit=limit, offset=offset)
        return _json({"memories": [services.serialize(r) for r in items], "total": total,
                      "limit": limit, "offset": offset})
    body = _body(request, {"content", "scope", "conversation_id", "tags", "importance", "retention_days",
                           "source_ref"})
    conversation_id = body.get("conversation_id")
    if conversation_id is not None and not isinstance(conversation_id, str):
        raise _Refusal("invalid_input", 400)
    record = services.create_memory(
        user, content=body.get("content"), scope=body.get("scope", "user"),
        conversation_id=_uuid(conversation_id), tags=body.get("tags"),
        importance=body.get("importance", 5), retention_days=body.get("retention_days"),
        source_ref=body.get("source_ref", ""))
    return _json({"memory": services.serialize(record)}, 201)


@endpoint("GET", "PATCH", "DELETE")
def memory_detail_view(request, user, memory_id):
    if request.method == "GET":
        record = services.get_memory(user, memory_id, include_deleted=request.GET.get("trash") == "1")
        return _json({"memory": services.serialize(record)})
    if request.method == "PATCH":
        record = services.update_memory(user, memory_id, _body(request, services.EDITABLE))
        return _json({"memory": services.serialize(record)})
    services.delete_memory(user, memory_id, permanent=request.GET.get("permanent") == "1")
    return _json({"deleted": True, "permanent": request.GET.get("permanent") == "1"})


@endpoint("POST")
def memory_restore_view(request, user, memory_id):
    _body(request, ())
    return _json({"memory": services.serialize(services.restore_memory(user, memory_id))})


@endpoint("GET")
def memory_search_view(request, user):
    query = request.GET.get("q", "")
    if not query.strip() or len(query) > 200:
        raise _Refusal("invalid_query", 400)
    limit = _int(request, "limit", 10, 1, 20)
    rows = services.search_memories(user, query, conversation_id=_uuid(request.GET.get("conversation_id")),
                                    limit=limit)
    return _json({"memories": [services.serialize(r) for r in rows]})


@endpoint("GET")
def memory_export_view(request, user):
    reply = _json(services.export_memories(user))
    reply["Content-Disposition"] = 'attachment; filename="vorneq-memory-export.json"'
    return reply


@endpoint("GET", "POST")
def consent_view(request, user):
    if request.method == "GET":
        return _json({"consent": services.consent_status(user)})
    body = _body(request, {"granted"})
    granted = body.get("granted")
    if granted is not True and granted is not False:
        raise _Refusal("invalid_consent", 400)
    return _json({"consent": services.set_consent(user, grant=granted)})


@endpoint("POST")
def delete_all_view(request, user):
    body = _body(request, {"confirm"})
    if body.get("confirm") is not True:
        raise _Refusal("confirmation_required", 400)
    return _json({"deleted": services.delete_all(user)})
