# RECOVERY-28C — Durable transfer and cross-database process-crash LAB

Baseline PR #820: 5e00122413956db81a9494ab635ed646643dbe46; main: 39dcbf4e3b0b514b97476b69b72017331614732d. Scope: synthetic test-only prototype and actual Django financial tables in two distinct disposable databases on one private PostgreSQL cluster. Existing product write commands, settings, router, migrations and CI workflows are unchanged.

## State protocol

1. Source is fully frozen; one account, finalized production text only, no image/provider/external usage, cap and conservation checked under account row lock. Intent binds source/destination database identity, both ledger identities, transfer UUID, exact history, policy and allowance. Source intent and allocation marker commit atomically.
2. On restart reacquire source lock, compare immutable payload and marker. Destination account stays emergency-stopped. Copy plus receipt commit in a single destination transaction. An exact durable receipt is replay-safe only when the destination policy and complete history still match.
3. Source acknowledgement follows successful destination commit. A lost acknowledgement is recovered by matching the receipt and actual rows; no automatic allocation refund, source reactivation, or destination activation. A completed intent without receipt is HOLD.

Six actual child-process abrupt exits (os._exit, no cleanup) around source commit, destination commit, acknowledgement commit. Each recovery uses a fresh process and independent connections; verify both databases at the crash boundary and on repeated recovery. Negative controls: changed request, source/destination history drift, missing completed receipt, destination collision, concurrent retry, excessive allowance and unbound allocation. No provider calls. No live DB credentials or routes.

## Limits

This is not distributed atomicity, physical independent fault-domain proof, power-loss simulation, signed receipt authority, product installer, or proof against a malicious database owner. The LAB uses privileged disposable connections; independent restricted financial roles must still be integrated (28B). The text-only single-account/full-freeze scope intentionally rejects image/provider records, external consumption and multi-environment staged migration. Actual product transfer/rollback call-sites remain unmodified. Integration, cross-cluster durability, signed authority, broader accounting, rollback (28D), and operational qualification remain HOLD. No merge or deploy authorized. LIVE_RELEASE_HOLD=PRESERVED.
