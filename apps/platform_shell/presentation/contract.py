"""Capability Presentation contract (V11.1F-B1).

A presentation entry is a *navigation hint* computed for one request. It is not
a permission, not an executable capability and not evidence of release. The
destination page and every backend control (BoundActor, ACL, ownership,
release and financial admission) always decide on their own.

This module deliberately has no Django imports so the invariants can be
checked in isolation.

Versioning: ``PRESENTATION_CONTRACT_VERSION`` versions THIS contract only. It
is independent of ``PLATFORM_CONTRACT_VERSION`` (AppManifest), which is not
changed or reinterpreted by this module.
"""

from dataclasses import dataclass
from enum import Enum

PRESENTATION_CONTRACT_VERSION = 1
PRESENTATION_ID_PREFIX = "ui."


class Readiness(str, Enum):
    PLANNED = "PLANNED"
    LAB_ONLY = "LAB_ONLY"
    FOUNDATION = "FOUNDATION"
    RESTRICTED_PREVIEW = "RESTRICTED_PREVIEW"
    RELEASED = "RELEASED"
    SUSPENDED = "SUSPENDED"
    DEPRECATED = "DEPRECATED"


class Admission(str, Enum):
    DENIED = "DENIED"
    READ_ONLY = "READ_ONLY"
    ENTRY_OFFERED = "ENTRY_OFFERED"
    UNKNOWN = "UNKNOWN"


class Reason(str, Enum):
    NONE = "NONE"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    NOT_PERMITTED = "NOT_PERMITTED"
    FEATURE_DISABLED = "FEATURE_DISABLED"
    NOT_RELEASED = "NOT_RELEASED"
    RELEASE_EVIDENCE_STALE = "RELEASE_EVIDENCE_STALE"
    HISTORY_ONLY = "HISTORY_ONLY"
    ROUTE_MISSING = "ROUTE_MISSING"
    PREDICATE_ERROR = "PREDICATE_ERROR"
    CONTRACT_VIOLATION = "CONTRACT_VIOLATION"


NON_OPERATIONAL = frozenset({Readiness.PLANNED, Readiness.FOUNDATION, Readiness.LAB_ONLY,
                             Readiness.SUSPENDED, Readiness.DEPRECATED})
OFFERABLE = frozenset({Readiness.RESTRICTED_PREVIEW, Readiness.RELEASED})


class ContractViolation(ValueError):
    """An entry would break an invariant; the snapshot drops it (fail closed)."""


@dataclass(frozen=True, slots=True)
class Availability:
    """What a domain adapter returns. Route *names*, never URLs or user input."""

    admission: Admission
    reason: Reason = Reason.NONE
    destination_name: str | None = None
    read_only_destination_name: str | None = None

    def __post_init__(self):
        if not isinstance(self.admission, Admission) or not isinstance(self.reason, Reason):
            raise ContractViolation("availability requires Admission and Reason members")
        for name in (self.destination_name, self.read_only_destination_name):
            if name is not None and (type(name) is not str or not name or name != name.strip()):
                raise ContractViolation("route names must be non-empty strings")


def denied(reason: Reason) -> Availability:
    return Availability(Admission.DENIED, reason)


@dataclass(frozen=True, slots=True)
class CapabilityPresentation:
    presentation_id: str
    app_slug: str | None
    title: object
    category: str
    readiness: Readiness
    admission: Admission
    reason: Reason
    destination: str | None
    read_only_destination: str | None
    authenticated: bool
    public: bool
    contract_version: int = PRESENTATION_CONTRACT_VERSION

    def __post_init__(self):
        check_invariants(self)

    @property
    def visible_as_entry(self) -> bool:
        return self.admission in (Admission.ENTRY_OFFERED, Admission.READ_ONLY)


def check_invariants(e: CapabilityPresentation) -> None:
    """I1–I7 of 06_CAPABILITY_PRESENTATION_CONTRACT plus negative type controls."""
    if type(e.presentation_id) is not str or not e.presentation_id.startswith(PRESENTATION_ID_PREFIX) \
            or e.presentation_id != e.presentation_id.strip() or len(e.presentation_id) <= len(PRESENTATION_ID_PREFIX):
        raise ContractViolation("presentation ids must use the 'ui.' namespace")
    if not isinstance(e.readiness, Readiness) or not isinstance(e.admission, Admission) or not isinstance(e.reason, Reason):
        raise ContractViolation("readiness, admission and reason must be contract members")
    if type(e.contract_version) is not int or e.contract_version != PRESENTATION_CONTRACT_VERSION:
        raise ContractViolation("unsupported presentation contract version")
    if type(e.authenticated) is not bool or type(e.public) is not bool:
        raise ContractViolation("authenticated and public must be booleans")
    if e.app_slug is not None and (type(e.app_slug) is not str or not e.app_slug):
        raise ContractViolation("app_slug must be a non-empty string or None")
    for url in (e.destination, e.read_only_destination):
        if url is not None and (type(url) is not str or not url.startswith("/") or url.startswith("//")
                                or "\\" in url or any(ord(ch) < 32 or ord(ch) == 127 for ch in url)):
            raise ContractViolation("destinations must be site-relative paths")
    # I1: non-operational readiness never carries a destination or an offer.
    if e.readiness in NON_OPERATIONAL and (
            e.destination is not None or e.read_only_destination is not None
            or e.admission not in (Admission.DENIED, Admission.UNKNOWN)):
        raise ContractViolation("I1: non-operational readiness must be DENIED/UNKNOWN without destination")
    # I2: an offered entry needs a destination and an offerable readiness.
    if e.admission is Admission.ENTRY_OFFERED and (e.destination is None or e.read_only_destination is not None
                                                     or e.readiness not in OFFERABLE):
        raise ContractViolation("I2: ENTRY_OFFERED requires a destination and RELEASED/RESTRICTED_PREVIEW")
    # I3: read-only entries expose only the read-only destination.
    if e.admission is Admission.READ_ONLY and (e.read_only_destination is None or e.destination is not None
                                               or e.readiness not in OFFERABLE):
        raise ContractViolation("I3: READ_ONLY requires only a read-only destination")
    # I4 + I5: DENIED and UNKNOWN never carry any destination.
    if e.admission in (Admission.DENIED, Admission.UNKNOWN) and (
            e.destination is not None or e.read_only_destination is not None):
        raise ContractViolation("I4/I5: DENIED/UNKNOWN must not carry destinations")
    # Reason consistency (negative control): an offer is never explained by a denial reason.
    if e.admission is Admission.ENTRY_OFFERED and e.reason is not Reason.NONE:
        raise ContractViolation("ENTRY_OFFERED must use reason NONE")
    if e.admission in (Admission.DENIED, Admission.UNKNOWN) and e.reason is Reason.NONE:
        raise ContractViolation("DENIED/UNKNOWN must state a reason")
    # I6: guests are offered only public entries.
    if not e.authenticated and e.admission is not Admission.DENIED and e.admission is not Admission.UNKNOWN \
            and not e.public:
        raise ContractViolation("I6: guests may only be offered public entries")
    # I7 (registry part) is enforced by the snapshot builder against PlatformRegistry.
