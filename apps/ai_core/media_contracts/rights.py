"""Synthetic rights and consent evidence (MM-01-FIX F7).

A grant is bound to one actor, one immutable asset version (id + digest), a set
of purposes and a half-open validity window ``[valid_from, valid_until)``; a
revocation at or before ``now`` denies. These are evidence *shapes* for tests:
no legal clearance, identity proofing or real voice cloning is implied.
Revocation cannot recall a request already dispatched or an artifact already
published; that limitation is documented in ADR-0012.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

from .errors import RightsDenied
from .identity import is_sha256_hex


class Purpose(str, Enum):
    ANALYZE = "analyze"
    TRANSFORM = "transform"
    GENERATE_VOICE = "generate_voice"


class RightsBasis(str, Enum):
    OWNER = "owner"
    LICENSE = "license"
    SUBJECT_CONSENT = "subject_consent"


def _aware(value):
    return type(value) is datetime and value.tzinfo is not None and value.utcoffset() is not None


def _active(now, valid_from, valid_until, revoked_at):
    if not _aware(now) or not _aware(valid_from):
        raise RightsDenied("timezone-aware clock and window required")
    if valid_until is not None and not _aware(valid_until):
        raise RightsDenied("invalid window")
    if revoked_at is not None and not _aware(revoked_at):
        raise RightsDenied("invalid revocation time")
    if now < valid_from or (valid_until is not None and now >= valid_until):
        raise RightsDenied("grant not in validity window")
    if revoked_at is not None and revoked_at <= now:
        raise RightsDenied("grant revoked")


def _purposes(value):
    return (type(value) is frozenset and value
            and all(type(p) is Purpose for p in value))


@dataclass(frozen=True)
class RightsGrant:
    grant_id: UUID
    version: int
    actor_ref: int
    asset_id: UUID
    asset_version_digest: str
    purposes: frozenset
    basis: RightsBasis
    valid_from: datetime
    valid_until: datetime | None = None
    revoked_at: datetime | None = None
    commercial_use: bool = False
    asset_version: int = 1  # V2 synthetic default; callers must bind actual version


def check_asset_grant(grant, *, actor_ref, asset_id, asset_version_digest, purpose, now, asset_version=1):
    if type(grant) is not RightsGrant:
        raise RightsDenied("rights grant required")
    if (type(grant.grant_id) is not UUID or grant.grant_id.int == 0
            or type(grant.version) is not int or grant.version < 1
            or type(grant.basis) is not RightsBasis or not _purposes(grant.purposes)
            or type(grant.commercial_use) is not bool or not is_sha256_hex(grant.asset_version_digest)):
        raise RightsDenied("malformed grant")
    if (type(actor_ref) is not int or actor_ref <= 0 or type(grant.actor_ref) is not int
            or grant.actor_ref != actor_ref or type(purpose) is not Purpose):
        raise RightsDenied("grant belongs to another actor")
    if (type(asset_version) is not int or asset_version < 1
            or type(grant.asset_version) is not int or grant.asset_version != asset_version
            or type(grant.asset_id) is not UUID or grant.asset_id.int == 0
            or grant.asset_id != asset_id or grant.asset_version_digest != asset_version_digest):
        raise RightsDenied("grant covers another asset version")
    if purpose not in grant.purposes:
        raise RightsDenied("purpose not granted")
    _active(now, grant.valid_from, grant.valid_until, grant.revoked_at)
    return grant


@dataclass(frozen=True)
class VoiceConsent:
    """Consent of a real voice subject for a custom voice identity."""

    consent_id: UUID
    version: int
    subject_ref: str
    voice_identity: str
    grantee_actor_ref: int
    purposes: frozenset
    valid_from: datetime
    valid_until: datetime | None = None
    revoked_at: datetime | None = None
    request_scope: UUID | None = None


@dataclass(frozen=True)
class CatalogVoice:
    """Licensed synthetic catalog voice: no personal consent, verified license."""

    voice_identity: str
    license_ref: str
    license_verified: bool
    commercial_use: bool = False


def _voice_id(value):
    return type(value) is str and 0 < len(value) <= 100 and value.isascii() and value.isprintable()


def check_voice(voice, *, actor_ref, request_uuid, now):
    if type(actor_ref) is not int or actor_ref <= 0 or type(request_uuid) is not UUID or request_uuid.int == 0:
        raise RightsDenied("invalid actor or request identity")
    if not _aware(now):
        raise RightsDenied("timezone-aware clock required")
    if type(voice) is CatalogVoice:
        if not _voice_id(voice.voice_identity) or not _voice_id(voice.license_ref):
            raise RightsDenied("malformed catalog voice")
        if voice.license_verified is not True or type(voice.commercial_use) is not bool:
            raise RightsDenied("catalog voice license not verified")
        return voice
    if type(voice) is not VoiceConsent:
        raise RightsDenied("voice consent or licensed catalog voice required")
    if (type(voice.consent_id) is not UUID or voice.consent_id.int == 0
            or type(voice.version) is not int or voice.version < 1
            or not _voice_id(voice.voice_identity) or not _voice_id(voice.subject_ref)
            or not _purposes(voice.purposes)):
        raise RightsDenied("malformed voice consent")
    if type(voice.grantee_actor_ref) is not int or voice.grantee_actor_ref != actor_ref:
        raise RightsDenied("consent granted to another actor")
    if Purpose.GENERATE_VOICE not in voice.purposes:
        raise RightsDenied("voice generation not consented")
    if voice.request_scope is not None and (type(voice.request_scope) is not UUID
            or voice.request_scope != request_uuid):
        raise RightsDenied("consent scoped to another request")
    _active(now, voice.valid_from, voice.valid_until, voice.revoked_at)
    return voice
