"""Public documentation snapshot, never a production grant or provisioner."""
from dataclasses import dataclass
from datetime import date

from apps.ai_core.providers import claude_offline


@dataclass(frozen=True)
class PublicPricing:
    model_id: str = "claude-sonnet-5-5"
    provider_id: str = "anthropic-text"
    source_date: date = date(2026, 11, 30)
    input_micro_per_mtok: int = 2_000_000
    output_micro_per_mtok: int = 10_000_000
    cache_write_5m_micro_per_mtok: int = 2_500_000
    cache_write_1h_micro_per_mtok: int = 4_000_000
    cache_read_micro_per_mtok: int = 100_000
    context_tokens: int = 1_000_000
    max_output_tokens: int = 128_000
    source: str = "https://platform.claude.com/docs/en/models/sonnet-5-5/overview"

    @property
    def paid_authorized(self):
        return False


PUBLIC_PRICING = PublicPricing()
PRICING_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing"
RETENTION_SOURCE = "https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data"
TRAINING_SOURCE = "https://trust.anthropic.com/faq"
LEGAL_SOURCE = "https://www.anthropic.com/legal"
COVERED_MODELS_SOURCE = "https://privacy.claude.com/en/articles/15425996-data-retention-practices-for-covered-models"

# These are missing organization-specific facts, not editable approvals.
# Even a fully populated public documentation record cannot authorize billing.
BLOCKERS = (
    "PROJECT_MODEL_ACCESS_UNVERIFIED",
    "CONTRACT_TARIFF_AND_TOKEN_BOUND_UNVERIFIED",
    "FUNDING_AND_TOTAL_CAP_UNAPPROVED",
    "DPA_RETENTION_REGION_AND_LAWFUL_BASIS_UNVERIFIED",
    "LIVE_PROVIDER_PROTOCOL_AND_THINKING_UNVALIDATED",
    "INDEPENDENT_OPERATIONAL_ANCHOR_UNPROVISIONED",
    "PRODUCTION_AUTHORITY_AND_RELEASE_UNAPPROVED",
    "LIVE_TRANSPORT_DISABLED",
)


def base_price_estimate_micro(input_tokens, output_tokens):
    """Illustrative base-token USD micro estimate, not a reservation bound.

    Excludes cache, tools, fallback, taxes, premium modes, discounts and
    account-specific pricing. It must not be used by a paid dispatch factory.
    """
    p = PUBLIC_PRICING
    if (type(input_tokens) is not int or type(output_tokens) is not int
            or not 1 <= input_tokens <= p.context_tokens
            or not 1 <= output_tokens <= p.max_output_tokens
            or input_tokens + output_tokens > p.context_tokens):
        raise ValueError("invalid illustrative token counts")
    return (input_tokens*p.input_micro_per_mtok +
            output_tokens*p.output_micro_per_mtok + 999_999)//1_000_000


def status():
    """No credentials, account lookup, network, settings override or DB writes."""
    assert PUBLIC_PRICING.model_id == claude_offline.MODEL_ID
    return {"model": PUBLIC_PRICING.model_id, "public_price_as_of": "2026-11-30",
            "production_ready": False, "paid_authorized": False,
            "blockers": BLOCKERS, "standard_api_retention_days": 30,
            "retention_exceptions_apply": True,
            "commercial_training_default": "not_used_unless_opt_in_or_feedback",
            "project_privacy_verified": False}
