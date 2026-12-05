"""Local synthetic music admission contracts. No hosted authorization."""
from dataclasses import dataclass

MAX_INPUT = 4 * 1024 * 1024
MAX_XML = 1024 * 1024
MAX_TRACKS = 17
MAX_NOTES = 100000
MAX_EVENTS = 200000 + 4096
MAX_META = 512
MAX_META_BYTES = 16384
MAX_TICK = 256 * 4 * 960
MAX_XML_NODES = 16000
MAX_XML_DEPTH = 10
MAX_XML_TEXT = 65536
MAX_XML_LEAF = 128

class Rejected(ValueError):
    """Fixed reason code, never attacker-controlled text."""

def require(condition, reason):
    if not condition:
        raise Rejected(reason)

@dataclass(frozen=True)
class Structure:
    format: str
    tracks_or_parts: int
    notes: int
    events: int
    end_tick: int
    division: int

@dataclass(frozen=True)
class LabReceipt:
    status: str
    reason: str
    size: int
    sha256: str | None
    structure: Structure | None
    publication_allowed: bool = False
