# FIXTURE-01-R3 — static source reconciliation

Baseline 76a5050b2964882e1dfedb1f5f08f15c4681cfff. Direct GitHub file readback under labs/worker_release_r2a/r4:
- acl_catalog_lab.sql 92f4b568bd4846365625b1589c1dac886dda8682
- native_acl_harness.sh 824ac99fb5f28376730fde20cb038f85a79b67e2
- ownership_acl_lab.sql 2818e87731156b174b2d8fdb424d76d8b5ae3521
- residual_acl_lab.sql e87660ee4849a4a0bf46373dd0dd05ce8abf77f6
- bridge_acl_lab.sh d4bf1e0d87b2c43ddb4d004c77e84ecdd81e960b

META-01: no exact executable oracle established. AC-01: partial catalog and real-login coverage, not exhaustive role/object matrix. AC-02: partial default privilege and migration checks; residual probe reports exposure or denial, not a PASS; runtime outcome unknown. AC-03: partial ownership and membership checks; full search_path coverage not established. AC-04: bootstrap superuser explicitly trusted; independent trust boundary qualification absent. Existing mutation controls intentionally grant privileges in disposable historical LAB; do not execute or adapt them to circumvent restrictions. Historical markers not new test evidence.

Exact assertion binding and synthetic fixture readiness BLOCKED; 0/5 executed. No code, grant, workflow or constraint changes. Both HOLDs preserved as policy only; runtime not read back. No merge/deploy/production/financial activation. Source blob identities are historical references, not new executable test assertion blobs.
