"""Source identity and ownership for every score, track and registry record.

These are descriptive contracts. They do NOT authorize anything: a Provenance
cannot be turned into an admission, publication or render right. Authorization
is a separate, server-minted, durable record in a later stage (C02C-C).
"""
import re
from .immutable import ContractMeta, sealed_dataclass

from .errors import CoreError, require
from .ids import ascii_label

OWNER_KINDS = ("user", "system", "device", "synthetic")
SOURCE_KINDS = (
    "USER_AUTHORED", "LIVE_PERFORMANCE", "C01_COMPOSER", "C02B_INTAKE", "AI_GENERATED",
    "DERIVED", "IMPORTED_LICENSED", "SYNTHETIC_TEST",
)
_OWNER = re.compile(r"\A[a-z0-9](?:[a-z0-9_.-]{0,62}[a-z0-9])?\Z")
_REF = re.compile(r"\A[A-Za-z0-9:_./+-]{1,128}\Z")
_UTC = re.compile(r"\A\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")


@sealed_dataclass
class OwnerRef(metaclass=ContractMeta):
    kind: str
    owner_id: str

    def __post_init__(self):
        require(type(self.kind) is str and self.kind in OWNER_KINDS, "OWNER_INVALID")
        if type(self.owner_id) is not str or not self.owner_id.isascii() or not _OWNER.match(self.owner_id):
            raise CoreError("OWNER_INVALID")


SYNTHETIC_OWNER = OwnerRef("synthetic", "music-core-v2-lab")


@sealed_dataclass
class Provenance(metaclass=ContractMeta):
    """Where content came from and who owns it.

    source_ref is an opaque ASCII reference (e.g. a SHA-256 of the input, a C01
    spec digest, a session id). created_utc is audit-only and optional, so that
    deterministic content (e.g. C01 output) hashes identically across runs.
    """
    source_kind: str
    owner: OwnerRef
    source_ref: object = None
    created_utc: object = None
    parent_ref: object = None

    def __post_init__(self):
        require(type(self.source_kind) is str and self.source_kind in SOURCE_KINDS, "PROVENANCE_INVALID")
        require(type(self.owner) is OwnerRef, "PROVENANCE_INVALID")
        for ref in (self.source_ref, self.parent_ref):
            if ref is not None and (type(ref) is not str or not ref.isascii() or not _REF.match(ref)):
                raise CoreError("PROVENANCE_INVALID")
        if self.created_utc is not None:
            if type(self.created_utc) is not str or not _UTC.match(self.created_utc):
                raise CoreError("PROVENANCE_INVALID")
        if self.source_kind == "DERIVED":
            require(self.parent_ref is not None, "PROVENANCE_DERIVED_PARENT")


def metadata(pairs, max_items, code="METADATA_INVALID"):
    """Sorted, unique (key, value) ASCII pairs; never interpreted as instructions."""
    if type(pairs) is not tuple or len(pairs) > max_items:
        raise CoreError(code)
    keys = []
    for p in pairs:
        if type(p) is not tuple or len(p) != 2:
            raise CoreError(code)
        ascii_label(p[0], code)
        ascii_label(p[1], code, allow_empty=True)
        keys.append(p[0])
    require(keys == sorted(set(keys)), code)
    return pairs
