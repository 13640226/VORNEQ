# AI-10-03E — Secure HTTPS fixture transport and authorization

Base: 850eeeffcf18775c500200fb0d4ffeaacff73b47 (PR #794).
Status: real loopback TLS/HTTP integration, synthetic authorization and tariff.
Not a live Claude adapter. No external endpoint or credential accepted.

The disposable PostgreSQL guard remains unchanged. A signed Ed25519 fixture
grant binds the exact provider, model, actor, account, request UUID, body digest,
immutable receipt digest, tariff version and rates, reserved amount ceiling,
expiration, loopback port and server certificate SHA-256. Authority public key
and certificate are explicit trusted **test inputs**, not a production trust root.
No signing private key is stored by the application. Synthetic grant cap is
100000 micro-units; no commercial price approval is implied.

Signature, expiry, exact canonical request and persisted receipt/tariff are
checked before dispatch. Existing durable consume revalidates the immutable
binding and active account tariff under locks, so concurrent attempts cannot
reuse the receipt. After consume, check expiry and emergency stop again.
Only fixed IPv4 127.0.0.1 and /v1/messages are reachable, without DNS, proxies,
redirects, retries, authentication headers or reconnect. SSLContext uses only
the fixture certificate as trust; SAN verification, TLS >= 1.2 and peer pin
are mandatory. No TLS bypass. No real API key is accepted.

HTTP response accepts only a single text/event-stream content type, bounded
Content-Length or chunked framing, no compression, and HTTP 200. Bounded chunks
are accumulated and passed to the existing strict SSE decoder; no partial text
is returned. Real monotonic deadline, per-socket idle timeout and cancellation
watchdog interrupt socket I/O (including handshake and headers). Global
emergency stop is also checked; account stop is checked at durable consume.
No claim of hard real-time cancellation during CPU work, database transactions
or a stop/settle race. HTTP parser is Python stdlib; low-level HTTP header and
chunk-extension limits are those of that library. This is a deliberately
restricted lab protocol, not full production HTTP/SSE conformance.

Terminal valid usage settles against the stored synthetic tariff. Every error
after consume retains the whole amount as UNCERTAIN, or leaves the consumed
receipt held if settlement fails. No retry/fallback. No schema change.
Before real use: independently verify commercial tariff, tokenizer and actual
model availability, retention/DPA, funding, trusted owner/release authorization,
restore-safe anti-replay, provider endpoint and credentials, hard transport
limits and operational cancellation policy. This fixture trust root cannot
authorize any paid call. LIVE_RELEASE_HOLD remains unchanged.
