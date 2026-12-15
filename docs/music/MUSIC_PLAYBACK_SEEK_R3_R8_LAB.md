# SEEK-01B-A-R3-R8 — integrated default-off LAB candidate

Parent a083eb374108549139ffc6b2dbf222b84203b973.
R5 CI 49487219822 complete (11 success, 1 skip). PG18.7/3.12: 4105 tests,
25 skips, 536.505s, plus two supplementary tests PASS. R7 CI 49488361377
still running at registration. LIVE_RELEASE_HOLD = PRESERVED.

R8 connects the R7 same-host authority to the existing HTTP snapshot budget
only with a strict Boolean LAB opt-in, development environment, non-Render
context, approved canonical manifest digest and private pre-provisioned root.
Default remains existing R4 process-local admission. On host exhaustion
return Busy (429); failed acquisition or reconstruction releases local
reservation. The existing snapshot wrapper closes file before releasing
both leases. Tests cover actual Django response ownership, saturation before
rebuild, failed rebuild cleanup, flag gates and preflight environment checks.

Important limits: not a production or fleet authority. No fork of workers
while live snapshot files are held; R7 lock-fd handling does not close
inherited snapshot data fds or reset process-local budget state. Trusted
same UID/root/manifest and fixed inodes are preconditions. Physical disk,
RSS, real disconnects, per-user streaming quotas, config rollover and
mixed-version deployment remain unqualified. Range full-file rebuild remains.
No product flags or live settings changed. Historical R5/R7 harnesses retained.

Browser entrypoint:
  python -m qualification.music_seek_r3_r8.run_browser
Only after independent disposable PG18.7 provisioning, approved browser
distribution and wheel verification and network isolation. It invokes R7
preflight before Django settings/test runner and checks both resolved aliases.
No browser provisioning or execution claimed. The old direct test module
is historical; use the preflight entrypoint in the new LAB. No workflow
or dependency changes. No merge/deploy/migration.
