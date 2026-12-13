# AI-10-04 — Conversation model selection UI/API

Base b7b1689dfb4c21338acb76fd43abee57462004d0. Existing OpenAI text path only.
The model catalog is metadata, not proof of actual model access, ledger
funding or paid authorization. No additional provider factory.

New conversations may choose Automatic (legacy server-managed), or explicitly
pin the exact configured OpenAI model ID if the existing conversation/actor,
runtime, registry and AI policy checks pass. Claude and both mock text models
are displayed as lab-only and disabled. No external provider call in catalog
or creation. A pin is immutable for the life of that conversation; a new
conversation is required to change it. Legacy conversations stay Automatic.
Explicit pins are enforced before the recovery claim and again against the
same model variable used to construct the existing paid provider, including
the queued worker default provider path. No new fallback on drift. Existing
payment/ledger/rate limits are unchanged. Pinned requests remain pinned even
when selector creation is switched off. Per-message actual model metadata
remains distinct from a conversation preference; existing history is not
backfilled or falsely attributed.

API: GET /api/ai/v1/models/ under existing ai_core URL prefix, protected by
conversation actor policy and VORNEQ_AI_MODEL_SELECTION_ENABLED. POST existing
conversations endpoint accepts optional selected_model (blank = Automatic).
Unknown, disabled or malformed explicit IDs fail closed. No PATCH of pins.
Detail, list and export expose owner-bound selected_model. No browser storage
or model-specific credentials. FA/DE/EN accessible native selector, labels
and capability hints. Actual text streaming remains controlled by existing
streaming gates.

Rollout: additive migration ai_core.0008 adds a single field with database
default blank to preserve inserts by older code. Reverse migration refuses to
remove any existing explicit pin. Apply schema FIRST in an
independently authorized, backed-up migration; new ORM code cannot read old
schema without the field, even when feature flag is off. Do not deploy this
PR until verified schema rollout. New selection flag defaults false. Never
use a code rollback to silently bypass existing explicit pins: quiesce chat
and workers first, keep the schema, and re-approve a rollback plan. No live
migration, deploy, paid request or Render change is part of this PR.
Claude remains blocked pending operational trust, funding and privacy review.
