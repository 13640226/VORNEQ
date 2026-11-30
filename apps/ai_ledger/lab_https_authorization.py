"""Signed loopback-only fixture authorization, NOT a production trust root."""
from dataclasses import dataclass
import hashlib
import json
import re
import time
import uuid

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from apps.ai_core.providers import claude_streaming
from . import bound_ledger as ledger
from .models import ProviderBoundReservation

MAX_GRANT_SECONDS = 120
MAX_RESERVED_MICRO = 100_000  # synthetic fixture ceiling, never real money
HEX = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class LabGrant:
    account_id: uuid.UUID
    request_id: uuid.UUID
    actor_id: int
    provider_id: str
    model_id: str
    body_sha256: str
    binding_sha256: str
    tariff_version: str
    input_price: int
    output_price: int
    max_reserved_micro: int
    expires_at: int
    port: int
    cert_sha256: str

    @property
    def paid_authorized(self):
        return False


def payload(grant):
    if (type(grant) is not LabGrant
            or any(type(v) is not uuid.UUID or v.version != 4
                   for v in (grant.account_id, grant.request_id))
            or type(grant.actor_id) is not int or not 1 <= grant.actor_id <= 2**63-1
            or any(type(v) is not str or not HEX.fullmatch(v)
                   for v in (grant.body_sha256, grant.binding_sha256, grant.cert_sha256))
            or any(type(v) is not str or not 1 <= len(v) <= 64
                   for v in (grant.provider_id, grant.model_id, grant.tariff_version))
            or any(type(v) is not int or not 1 <= v <= 10**12
                   for v in (grant.input_price, grant.output_price))
            or type(grant.max_reserved_micro) is not int
            or not 1 <= grant.max_reserved_micro <= MAX_RESERVED_MICRO
            or type(grant.expires_at) is not int or not 1 <= grant.expires_at <= 2**63-1
            or type(grant.port) is not int or not 1024 <= grant.port <= 65535):
        raise ledger.BindingRefused("invalid lab authorization shape")
    fields = ["VORNEQ_LOOPBACK_HTTPS_FIXTURE_V1", "development", "127.0.0.1",
              "/v1/messages", str(grant.account_id), str(grant.request_id),
              grant.actor_id, grant.provider_id, grant.model_id, grant.body_sha256,
              grant.binding_sha256, grant.tariff_version, grant.input_price,
              grant.output_price, grant.max_reserved_micro, grant.expires_at,
              grant.port, grant.cert_sha256]
    return json.dumps(fields, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def check_expiry(grant):
    remaining = grant.expires_at - time.time()
    if not 0 < remaining <= MAX_GRANT_SECONDS:
        raise ledger.BindingRefused("lab authorization expired or too distant")


def certificate_digest(pem):
    if type(pem) is not bytes or not 1 <= len(pem) <= 8192:
        raise ledger.BindingRefused("invalid lab certificate")
    try:
        certificates = x509.load_pem_x509_certificates(pem)
        if len(certificates) != 1:
            raise ValueError
        return certificates[0].fingerprint(hashes.SHA256()).hex()
    except (ValueError, TypeError):
        raise ledger.BindingRefused("invalid lab certificate") from None


def verify(plan, grant, *, signature, authority_key, certificate):
    # No socket or transport construction before the existing test-only guard.
    ledger._dispatch_guard()
    claude_streaming.require_stream(plan)
    signed = payload(grant)
    if type(authority_key) is not bytes or len(authority_key) != 32:
        raise ledger.BindingRefused("invalid fixture authority")
    if type(signature) is not bytes or len(signature) != 64:
        raise ledger.BindingRefused("invalid lab signature")
    try:
        Ed25519PublicKey.from_public_bytes(authority_key).verify(signature, signed)
    except (InvalidSignature, ValueError):
        raise ledger.BindingRefused("invalid lab signature") from None
    check_expiry(grant)
    if (grant.provider_id != plan.provider_id or grant.model_id != plan.model_id
            or grant.body_sha256 != hashlib.sha256(plan.body).hexdigest()
            or grant.cert_sha256 != certificate_digest(certificate)):
        raise ledger.BindingRefused("lab authorization binding mismatch")
    ledger._identity(plan, grant.request_id, grant.actor_id, grant.account_id)
    try:
        row = ProviderBoundReservation.objects.using(ledger.LEDGER_ALIAS).get(
            pk=grant.request_id, account_id=grant.account_id)
    except (ProviderBoundReservation.DoesNotExist, ledger.DatabaseError):
        raise ledger.BindingRefused("lab reservation unavailable") from None
    if (row.state != row.RESERVED or row.actor_id != grant.actor_id
            or row.binding_sha256 != grant.binding_sha256
            or row.body_sha256 != grant.body_sha256
            or row.tariff_version != grant.tariff_version
            or row.input_price_micro_per_mtok != grant.input_price
            or row.output_price_micro_per_mtok != grant.output_price
            or row.reserved_micro > grant.max_reserved_micro):
        raise ledger.BindingRefused("lab reservation or tariff mismatch")
