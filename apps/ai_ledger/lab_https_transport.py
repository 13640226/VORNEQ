"""Real TLS and HTTP against IPv4 loopback ONLY, gated by disposable Ledger.

No DNS, redirects, provider credentials, external endpoint, live authorization,
or arbitrary transport callback. A fixture authority is trusted by the test
operator, not an externally authenticated production principal.
"""
import hashlib
import http.client
import re
import socket
import ssl
import threading
import time

from django.conf import settings
from apps.ai_core.providers import claude_streaming as stream
from apps.ai_core.providers.exceptions import ProviderInvalidResponse, ProviderTimeout, ProviderUnavailable
from . import bound_ledger as ledger, lab_https_authorization as auth
from .models import ProviderBoundReservation


def _check_limits(cancel, idle_ms, total_ms):
    if (type(cancel) is not threading.Event
            or type(idle_ms) is not int or not 50 <= idle_ms <= stream.IDLE_MS
            or type(total_ms) is not int or not idle_ms <= total_ms <= stream.TOTAL_MS):
        raise ledger.BindingRefused("invalid fixture transport limits")


class _Watchdog:
    """Abort blocked TLS/HTTP I/O, including response headers, on deadline."""
    def __init__(self, cancel, total_ms, expires_at):
        self.cancel = cancel
        self.deadline = time.monotonic() + total_ms / 1000
        self.expires_at = expires_at
        self.done = threading.Event()
        self.lock = threading.Lock()
        self.sock = None
        self.reason = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def attach(self, sock):
        with self.lock:
            self.sock = sock
            if self.reason:
                self._abort()

    def _abort(self):
        if self.sock is not None:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _reason(self):
        if self.cancel.is_set() or getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False):
            return "cancelled"
        if time.monotonic() >= self.deadline or time.time() >= self.expires_at:
            return "timeout"
        return None

    def _run(self):
        while not self.done.is_set():
            reason = self._reason()
            if reason:
                with self.lock:
                    self.reason = reason
                    self._abort()
                return
            self.done.wait(0.01)

    def check(self):
        reason = self.reason or self._reason()
        if reason == "cancelled":
            raise stream.StreamCancelled("lab HTTPS cancelled")
        if reason == "timeout":
            raise ProviderTimeout("lab HTTPS deadline")

    def close(self):
        self.done.set()
        self.thread.join()


def _read_response(conn, plan, watchdog):
    with conn.getresponse() as response:
        watchdog.check()
        if response.status != 200:
            raise ProviderUnavailable("lab HTTPS refused status")
        # No redirect following or content decoding. Restrict HTTP framing to a
        # single Content-Length or a single chunked encoding; no EOF-only bodies.
        headers = response.headers
        if headers.get_all("Content-Type") not in (["text/event-stream"],
                                                    ["text/event-stream; charset=utf-8"]):
            raise ProviderInvalidResponse("invalid lab content type")
        if headers.get_all("Content-Encoding") is not None:
            raise ProviderInvalidResponse("unsupported lab content encoding")
        lengths = headers.get_all("Content-Length")
        transfers = headers.get_all("Transfer-Encoding")
        if lengths is not None:
            if (transfers is not None or len(lengths) != 1
                    or not re.fullmatch(r"[0-9]{1,5}", lengths[0])
                    or not 1 <= int(lengths[0]) <= stream.MAX_STREAM_BYTES):
                raise ProviderInvalidResponse("invalid lab response length")
            expected = int(lengths[0])
        elif transfers == ["chunked"] and response.chunked:
            expected = None
        else:
            raise ProviderInvalidResponse("unsupported lab HTTP framing")
        chunks = []
        size = 0
        while True:
            watchdog.check()
            data = response.read1(4096)
            watchdog.check()
            if not data:
                break
            size += len(data)
            if size > stream.MAX_STREAM_BYTES or len(chunks) >= stream.MAX_CHUNKS:
                raise ProviderInvalidResponse("lab response exceeds bounds")
            chunks.append(stream.FixtureChunk(data))
        if expected is not None and size != expected:
            raise stream.StreamDisconnected("lab HTTPS incomplete body")
        if not response.isclosed():
            raise stream.StreamDisconnected("lab HTTPS incomplete framing")
        return stream.decode_fixture(plan, stream.FixtureTranscript(tuple(chunks)))


def _exchange(plan, grant, certificate, cancel, idle_ms, total_ms):
    # Trust ONLY the explicitly supplied fixture certificate; verify SAN and pin.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:
        context.load_verify_locations(cadata=certificate.decode("ascii"))
    except (UnicodeError, ValueError, ssl.SSLError):
        raise ProviderUnavailable("invalid lab TLS trust") from None
    watchdog = _Watchdog(cancel, total_ms, grant.expires_at)
    raw = tls = conn = None
    watchdog.thread.start()
    try:
        watchdog.check()
        raw = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        raw.settimeout(idle_ms / 1000)
        watchdog.attach(raw)
        raw.connect(("127.0.0.1", grant.port))
        watchdog.check()
        tls = context.wrap_socket(raw, server_hostname="127.0.0.1",
                                  do_handshake_on_connect=False)
        watchdog.attach(tls)
        tls.do_handshake()
        watchdog.check()
        if hashlib.sha256(tls.getpeercert(binary_form=True)).hexdigest() != grant.cert_sha256:
            raise ProviderUnavailable("lab TLS peer pin mismatch")
        conn = http.client.HTTPConnection("127.0.0.1", grant.port, timeout=idle_ms / 1000)
        conn.auto_open = 0  # cannot reconnect or open an unvalidated socket
        conn.sock = tls
        watchdog.check()
        conn.request("POST", "/v1/messages", body=plan.body, headers={
            "Content-Type": "application/json", "Accept": "text/event-stream",
            "Accept-Encoding": "identity", "Connection": "close",
            "anthropic-version": "2023-06-01",
        })
        result = _read_response(conn, plan, watchdog)
        watchdog.check()
        return result
    except (TimeoutError, socket.timeout):
        watchdog.check()
        raise ProviderTimeout("lab HTTPS idle timeout") from None
    except (OSError, http.client.HTTPException, ValueError):
        watchdog.check()
        raise ProviderUnavailable("lab HTTPS transport failed") from None
    finally:
        watchdog.close()
        if conn is not None:
            conn.close()
        if tls is not None:
            tls.close()
        if raw is not None:
            raw.close()


def dispatch_lab(plan, *, grant, signature, authority_key, certificate, cancel,
                 idle_ms=stream.IDLE_MS, total_ms=stream.TOTAL_MS):
    _check_limits(cancel, idle_ms, total_ms)
    auth.verify(plan, grant, signature=signature, authority_key=authority_key,
                certificate=certificate)
    if cancel.is_set():
        raise stream.StreamCancelled("lab HTTPS cancelled")
    kwargs = dict(account_id=grant.account_id, request_id=grant.request_id, actor_id=grant.actor_id)
    # Row binding, tariff snapshot and exact request are revalidated under the
    # existing account/receipt locks; consumed once, durably, before any I/O.
    receipt = ledger._consume(plan, **kwargs)
    try:
        if receipt.binding_sha256 != grant.binding_sha256 or receipt.reserved_micro > grant.max_reserved_micro:
            raise ledger.BindingRefused("lab receipt mismatch")
        auth.check_expiry(grant)
        ledger._dispatch_guard()
        result = _exchange(plan, grant, certificate, cancel, idle_ms, total_ms)
        if cancel.is_set() or getattr(settings, "VORNEQ_AI_EMERGENCY_STOP", False):
            raise stream.StreamCancelled("lab HTTPS cancelled")
    except BaseException:
        ledger._settle(plan, usage=None, **kwargs)
        raise
    if ledger._settle(plan, usage=result.usage, **kwargs) != ProviderBoundReservation.FINALIZED:
        raise ledger.BindingRefused("lab HTTPS receipt not finalized")
    return result
