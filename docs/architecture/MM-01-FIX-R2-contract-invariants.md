# MM-01-FIX-R2 - Quarantine-safe financial state machine and contract integrity

Parent c3b1898023db410e342c07151aea5809086585b7. Parent final seal 18072424e0dbff6d851fc7a1ceb293aca6e0bb4d0f6762ab53668b933215d408.
LIVE_RELEASE_HOLD = PRESERVED.

- MMF-FIN12-01: preserve invalid-result disposition through reconciliation. A quarantined result enters RECONCILIATION_WITHHELD and can only settle to SETTLED_WITHHELD. Exhaust the finite reachable state/history graph, including uncertain paths. This proves an invariant of the pure transition graph, not production publication safety or trusted receipt verification.
- Validate all supplied prior identity records before classifying. No persistent replay protection; request fingerprint v2 domain changes because complete rights/voice evidence is now bound. Old V2 fingerprints must not be silently compared as the same schema; there is no persisted V2 admission to migrate.
- Synthetic-only USD tariff, no external tariff admission, verification time not in future, model version from independent fixed lab catalog. No actual provider prices or trustworthy tariff source claim.
- Reject billed quantity overflow, retain over-reserve reconciliation rather than silently capping. Structural floors for known image/frame/generation count and explicit output duration; actual measurement of media duration/token/compute remains pending.
- Validate capability input/output roles, cardinality, instruction bound, exact parameter shape and allowed model pairs; existing fixed V2 catalog unchanged.
- Rights bind exact asset version (legacy synthetic version 1 default), nonzero grant/consent UUID, complete synthetic grant/voice metadata in content fingerprint, canonical ordering of grants matching slots; no claim of actual license verification, authentication, commercial permission, consent proof or revocation delivery.
- No changes to V1, real provider registry, HTTP routes, schema, live worker, workflow, ruleset or policy. No real media, no paid requests, no new dependencies. Prior evidence remains immutable.
