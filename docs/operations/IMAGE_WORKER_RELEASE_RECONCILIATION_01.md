# VORNEQ-IMAGE-WORKER-RELEASE-RECONCILIATION-01

## Boundary
Code-only qualification: no permission to deploy, enable paid processing, or spend.
The dedicated Staging image worker remains under LIVE_RELEASE_HOLD.
Production is out of scope. Never fabricate deployment evidence, change the
authorized SHA to bypass verification, or switch off follow-owner-deployments.

The existing official Deploy workflow is owner-only. A genuine successful
owner-run Staging deployment for the exact tested main SHA is necessary, then
the worker must be deployed on that exact SHA and its preflight must pass.
When an already-live SHA has no official record, a later tested main
candidate and actual owner-run deployment are required, not a same-SHA no-op.
Render LIVE status alone is not GitHub owner-deployment proof.

## Single-request admission
The dedicated paid worker additionally requires a fresh, unedited owner comment
on issue #448, read via the scoped GitHub read token used by deployment
authorization. The owner must issue it; an assistant must not impersonate the
owner or create this authorization. It is separate from the deployment proof
and the existing paid-worker grant.

The comment begins with VORNEQ_IMAGE_WORKER_QUALIFICATION_V1 on its own line,
followed by JSON with exactly these fields:

- decision: AUTHORIZE_ONE_STAGING_IMAGE_WORKER_REQUEST
- sha: exact tested deployed main SHA (40 lowercase hex)
- service_id: dedicated Staging worker service ID
- job_id: exact canonical UUIDv4 of a pre-existing, eligible queue job
- actor_id: positive integer authorized Staging test actor ID
- prompt_sha256: SHA-256 of exact UTF-8 prompt (do not publish prompt)
- model_id: configured approved image model
- size: 1024x1024
- max_cost_microusd: positive integer at most 100000 (USD 0.10)
- max_jobs: integer 1
- expires_at: UTC ISO timestamp ending in Z, no later than 15 minutes after issuance
- provider_project_budget_usd: owner-attested positive integer at most 20;
  independently verify actual billing controls before authorizing any call.

Set VORNEQ_IMAGE_WORKER_QUALIFICATION_COMMENT_ID on the dedicated worker only
after separate release authorization, never on Production. It is not secret.
Do not place actual prompts, credentials or sensitive data in the public issue;
use a disposable test actor and synthetic prompt.

The processing hold must stay closed until queue isolation, storage, ledger
identities, balance, reservation cap and external budget have been verified and
separately authorized. The worker refuses an absent, invalid or expired comment,
closed hold, missing deploy proof or mismatched job. There is no general queue
fallback, and scoped polls do not recover other jobs. A unique append-only
application DB audit receipt commits in the same transaction as the first fenced
claim. Even a failed call burns the receipt; deleting/recreating a job does not
renew it. Owner proof, existing policy, actor, ledger reservation and lease are
rechecked prior to dispatch. This is at-most-one admission per owner comment,
not proof that an image was generated or that the provider billed nothing.

After the attempt, re-close processing and remove the comment-ID setting;
verify the terminal job and ledger, receipt, artifact digest and private
download. If uncertain, reconcile manually; never replay. The project budget
is attested, not remotely enforced by this new code. CI uses synthetic
credentials, jobs and providers; native live qualification is not implied.
