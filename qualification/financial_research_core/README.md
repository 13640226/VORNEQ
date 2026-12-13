# FINANCIAL-INTELLIGENCE-00A-R1-CORE — initial synthetic foundation candidate

Parent main: 6cefabb1f5a108878243bcc3412f0829a26b79ae
Parent tree: 135e40e06e67d5e072b73dbf37c1e3e650e7a715

Owner requested commit/push and GitHub-hosted tests following PRE-R1. This is
a deliberately partial CORE candidate, not final qualification. No product
registration, settings, database, broker, AI, credentials, actual market
data, external dependencies or live execution. LIVE_RELEASE_HOLD=PRESERVED.

## Historical reconciliation

Music Core V2 immutable.py and serialize.py already establish one-shot
construction and a closed bounded canonical wire format. Their types and
serializer are music-specific. This LAB adapts those patterns locally rather
than importing music types or refactoring the stable Music Core. Evidence
digests.py uses a different, more permissive JSON contract; the historical
offline admin canonical V2 uses a separate domain and explicitly denies
operational authorization. No FIN or D23 runtime control is reused. Generic
extraction, if justified by multiple stable consumers, is deferred.

FRCP-1 is a restricted JSON profile, **not** a claim of full RFC 8785
conformance. It uses UTF-16 key ordering, bounded safe integers, no floats,
NFC strings (a VORNEQ rule), and explicit decimal/timestamp projections.
Three distinct research digest domains and a dataset domain are defined;
their use in full result and execution evidence is deferred. Hashes prove
content identity, not authenticity or anti-replay. Generic canonical decode
does not reconstruct a domain object. Closed domain decoding is deferred.

Only EUR/USD H1 continuous synthetic hours, account/quote USD, fixed scale,
and nonnegative explicit total costs are supported. Actual FX calendar,
spread/fill modeling, financing, conversion and real market data are not
supported. Prices are exact or rejected, not silently rounded. Settlement
rounding is half-even to cents after arithmetic using explicit local context.
The PnL function is an arithmetic fixture, not a backtesting engine.
Seven valid deterministic scenarios; malformed input and time sequence
negative cases are tested separately. Synthetic extremes are not removed.
Contract immutability is a trusted Python API boundary, not a sandbox against
arbitrary same-process code. Observation filtering is a primitive, not a
complete future-data-resistant strategy runtime.

## Tests

Existing Django discovery path: apps/ai_core/tests/test_financial_research_core_lab.py.
Also executable independently (stdlib only) from repository root:
python -m unittest apps.ai_core.tests.test_financial_research_core_lab -v

Existing CI is unchanged. The push/PR is for GitHub-hosted qualification.
Results are NOT_RUN until actual exact-candidate logs confirm them.

## Outstanding

Complete research contracts, explicit separate provenance manifest, schema
decoder, full 15 dataset scenario inventory, full quality/validity reports,
strategy whitelist and execution boundary, reference adapter, result and
execution evidence bundle, independent oracle and full regression readback
remain unqualified. No external backtest engine selected. No statistical
qualification, strategy profitability, or operational qualification.
No live trading, capital, broker or financial authority implementation.
