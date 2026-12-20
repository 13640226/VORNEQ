# USB-02B-R3-FIX04 — Sanitized recovery evidence

Date: 2026-12-20 UTC. Documentation only; no release or financial authorization.

| Control | Result |
|---|---|
| Source inventory | 362/362 matched; 640807717 bytes; exit 0 |
| Encrypted container copy | 364/364 matched including two recovery documents; 640904676 bytes; exit 0 |
| Container size | 1073741824 bytes |
| Cloud object existence and size | Verified via provider folder readback; not shared reported, effective permissions not independently audited |
| Browser download | Owner reported download; downloaded local binary SHA-256 matched reference |
| Read-only mount | Owner screenshot showed read-only and AES-XTS |
| Downloaded content validation | 364/364; exact inventory; 640904676 bytes; exit 0; 2026-12-20T08:18:57.0162463Z |
| Post-unmount SHA-256 | MATCH; exit 0; 2026-12-20T08:19:39.1962312Z |

Encrypted container SHA-256: `ac50adc54ae334cb6b43c94eaa4bee08a38ca8c458ab088175fa4c5d079c3024`.

Evidence is a sanitized summary of remote PowerShell results and owner screenshot/attestation, not a signed independent audit. Same-device recovery verified; independent-device recovery NOT_TESTED. Confidentiality scan PARTIAL; encrypted storage verified, key custody not independently verified. Offline failure-domain independence not established by cloud storage. Permanent USB detachment BLOCKED pending recovery independence and owner decision. No deletion authorized. LIVE_RELEASE_HOLD and FINANCIAL_HOLD preserved by scope; runtime readback not performed.

No private paths, cloud identifiers, credentials, raw manifests or payloads are published here.
