# R6-R3 owner authorization
Owner approval received in chat, 2026-12-20; provenance is chat attestation, not cryptographic signature.
Baseline 80d4497399b19a8b342de829fc53541235f8b58b.
Branch lab/m05-r4-native-qualification only.
Preserve runs 50562099866, 50562099792, 50562130971, 50562130984.
Execute NF-01 through NF-33; additionally NF-34 clone token replay, NF-35 expiry after lock wait, NF-36 external authority change between verification and commit.
Exact SQLSTATE, positive controls, deterministic synchronization, state readback, raw evidence and SHA binding required.
No merge, force push, deployment, secrets modification or financial activation.
LIVE_RELEASE_HOLD=PRESERVED; FINANCIAL_OPERATIONAL_HOLD=PRESERVED; RELEASE_GATE=NO_GO; WIP=1.
External issuance is not consumption; restore reconciliation required; use clock_timestamp after lock; authenticate coordinator; qualify SECURITY DEFINER and role membership; test actual wait/readback; LAB candidate not release candidate; observed PASS is not evidence closure.
