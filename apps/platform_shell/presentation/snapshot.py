"""Request-scoped, lazy Capability Presentation snapshot (V11.1F-B1).

* computed at most once per request and stored on that request object only —
  no module cache, no lru_cache, no Django cache (no cross-user reuse);
* adapters run inside ``cached_release_evidence_only()``: presentation never
  starts a network request; missing release evidence yields UNKNOWN;
* this module never calls ``authorize``/``execute``, the CapabilityInvoker, a
  provider, a ledger or a reservation, and never writes to the database.
"""

import logging
from dataclasses import dataclass, field
from importlib import import_module
from types import MappingProxyType
from typing import Mapping

from django.conf import settings
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied
from django.urls import NoReverseMatch, reverse

from apps.platform_shell.registry import PlatformRegistry, registry as platform_registry

from .contract import (Admission, Availability, CapabilityPresentation, ContractViolation, Readiness, Reason,
                       PRESENTATION_ID_PREFIX)
from .declarations import PresentationDeclarationRegistry, presentation_declarations

logger = logging.getLogger(__name__)
REQUEST_ATTRIBUTE = "_vorneq_presentation_snapshot"
_HOSTED = ("staging", "production")


def app_presentation_id(slug: str) -> str:
    return f"{PRESENTATION_ID_PREFIX}app.{slug}"


def _authenticated(request) -> bool:
    return getattr(getattr(request, "user", None), "is_authenticated", False) is True


def _reverse(name):
    if name is None:
        return None
    try:
        return reverse(name)
    except NoReverseMatch:
        return False  # distinguishes "route missing" from "no destination"


def _manifest_entry(manifest, authenticated):
    url = _reverse(manifest.url_name)
    public = not manifest.requires_authentication
    readiness = Readiness.RELEASED
    if manifest.slug == "music-studio":
        from apps.music_studio.vorneq_app import workspace_enabled
        readiness = Readiness.RESTRICTED_PREVIEW
        if not workspace_enabled():
            return CapabilityPresentation(
                presentation_id=app_presentation_id(manifest.slug), app_slug=manifest.slug,
                title=manifest.label, category="app", readiness=readiness,
                admission=Admission.DENIED, reason=Reason.FEATURE_DISABLED, destination=None,
                read_only_destination=None, authenticated=authenticated, public=False)
    if url is False:
        admission, reason, url = Admission.DENIED, Reason.ROUTE_MISSING, None
    elif manifest.requires_authentication and not authenticated:
        admission, reason, url = Admission.DENIED, Reason.AUTH_REQUIRED, None
    else:
        admission, reason = Admission.ENTRY_OFFERED, Reason.NONE
    return CapabilityPresentation(
        presentation_id=app_presentation_id(manifest.slug), app_slug=manifest.slug, title=manifest.label,
        category="app", readiness=readiness, admission=admission, reason=reason, destination=url,
        read_only_destination=None, authenticated=authenticated, public=public)


def _resolve_adapter(path):
    module, _, func = path.partition(":")
    return getattr(import_module(module), func)


def _evaluate(declaration, request) -> Availability:
    from apps.ai_core.deploy_authorization import ReleaseEvidenceUnavailable, cached_release_evidence_only

    if declaration.adapter is None or declaration.readiness not in (Readiness.RELEASED, Readiness.RESTRICTED_PREVIEW):
        reason = Reason.NOT_RELEASED if declaration.readiness is not Readiness.SUSPENDED else Reason.FEATURE_DISABLED
        return Availability(Admission.DENIED, reason)
    try:
        with cached_release_evidence_only():
            adapter = _resolve_adapter(declaration.adapter)
            result = adapter(request)
    except ReleaseEvidenceUnavailable:
        return Availability(Admission.UNKNOWN, Reason.RELEASE_EVIDENCE_STALE)
    except (PermissionDenied, ObjectDoesNotExist):
        return Availability(Admission.DENIED, Reason.NOT_PERMITTED)
    except Exception:
        if getattr(settings, "VORNEQ_ENV", None) not in _HOSTED:
            raise
        logger.error("presentation adapter failed: %s", declaration.presentation_id)
        return Availability(Admission.UNKNOWN, Reason.PREDICATE_ERROR)
    if not isinstance(result, Availability):
        if getattr(settings, "VORNEQ_ENV", None) not in _HOSTED:
            raise ContractViolation(f"{declaration.presentation_id}: adapter must return Availability")
        return Availability(Admission.UNKNOWN, Reason.CONTRACT_VIOLATION)
    return result


def _declared_entry(declaration, request, authenticated, registry):
    if declaration.app_slug is not None and registry.get(declaration.app_slug) is None:
        raise ContractViolation(f"I7: unknown app slug {declaration.app_slug}")
    availability = _evaluate(declaration, request)
    admission, reason = availability.admission, availability.reason
    destination = read_only = None
    if declaration.readiness not in (Readiness.RELEASED, Readiness.RESTRICTED_PREVIEW):
        # I1 by construction: the adapter cannot turn a foundation into an entry.
        if admission in (Admission.ENTRY_OFFERED, Admission.READ_ONLY):
            admission, reason = Admission.DENIED, Reason.NOT_RELEASED
        elif reason is Reason.NONE:
            reason = Reason.NOT_RELEASED
    elif admission is Admission.ENTRY_OFFERED:
        destination = _reverse(availability.destination_name)
    elif admission is Admission.READ_ONLY:
        read_only = _reverse(availability.read_only_destination_name)
    if destination is False or read_only is False or (admission is Admission.ENTRY_OFFERED and destination is None) \
            or (admission is Admission.READ_ONLY and read_only is None):
        admission, reason, destination, read_only = Admission.DENIED, Reason.ROUTE_MISSING, None, None
    return CapabilityPresentation(
        presentation_id=declaration.presentation_id, app_slug=declaration.app_slug, title=declaration.title,
        category=declaration.category, readiness=declaration.readiness, admission=admission, reason=reason,
        destination=destination, read_only_destination=read_only, authenticated=authenticated,
        public=declaration.public)


def build_snapshot(request, *, registry: PlatformRegistry = platform_registry,
                   declarations: PresentationDeclarationRegistry = presentation_declarations):
    """Compute all entries for this request. Pure read; no caching here."""
    authenticated = _authenticated(request)
    entries = []
    for manifest in registry.all():
        entries.append(_manifest_entry(manifest, authenticated))
    taken = {e.presentation_id for e in entries}
    for declaration in declarations.all():
        if declaration.presentation_id in taken:
            logger.error("presentation id shadows an app entry: %s", declaration.presentation_id)
            continue
        try:
            entries.append(_declared_entry(declaration, request, authenticated, registry))
            taken.add(declaration.presentation_id)
        except ContractViolation:
            if getattr(settings, "VORNEQ_ENV", None) not in _HOSTED:
                raise
            logger.error("presentation entry dropped (contract): %s", declaration.presentation_id)
    return PresentationSnapshot(tuple(entries))


@dataclass(frozen=True, slots=True)
class PresentationSnapshot:
    """Immutable request-local navigation data, never an authorization grant."""

    entries: tuple[CapabilityPresentation, ...]
    _by_id: Mapping[str, CapabilityPresentation] = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if type(self.entries) is not tuple:
            raise ContractViolation("snapshot entries must be an immutable tuple")
        by_id = {}
        for entry in self.entries:
            if not isinstance(entry, CapabilityPresentation) or entry.presentation_id in by_id:
                raise ContractViolation("invalid or duplicate snapshot entry")
            by_id[entry.presentation_id] = entry
        object.__setattr__(self, "_by_id", MappingProxyType(by_id))

    def get(self, presentation_id):
        return self._by_id.get(presentation_id)

    def for_app(self, slug):
        return self._by_id.get(app_presentation_id(slug))

    def offered(self):
        return tuple(e for e in self.entries if e.visible_as_entry)

    def __iter__(self):
        return iter(self.entries)


def get_snapshot(request):
    """Lazy, request-local accessor. Freezes the global declarations on first use."""
    cached = request.__dict__.get(REQUEST_ATTRIBUTE)
    if cached is None:
        presentation_declarations.freeze()
        cached = build_snapshot(request)
        request.__dict__[REQUEST_ATTRIBUTE] = cached
    return cached


def manifest_navigation(request):
    """Render registered primary navigation from the same admission snapshot."""
    snapshot = get_snapshot(request)
    match = getattr(request, "resolver_match", None)
    namespace = getattr(match, "namespace", None)
    url_name = getattr(match, "url_name", None)
    items = []
    for manifest in platform_registry.all():
        entry = snapshot.for_app(manifest.slug)
        if not manifest.show_in_primary_nav or entry is None or entry.admission is not Admission.ENTRY_OFFERED:
            continue
        active = manifest.url_name == url_name or (
            namespace is not None and namespace in manifest.active_namespaces)
        items.append({"manifest": manifest, "url": entry.destination, "active": active})
    return items


class LazySnapshot:
    """Template-facing wrapper: nothing is evaluated unless a template reads it."""

    __slots__ = ("_request",)

    def __init__(self, request):
        self._request = request

    def __iter__(self):
        return iter(get_snapshot(self._request))

    def get(self, presentation_id):
        return get_snapshot(self._request).get(presentation_id)
