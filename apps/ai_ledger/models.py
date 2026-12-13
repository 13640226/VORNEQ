"""Shared prepaid AI budget ledger (integer micro-USD).

Amounts are conservative ESTIMATES derived from token bounds and configured
prices, plus owner-recorded external consumption. They are not provider
invoices and cannot guarantee zero overrun. Reservations are never refunded
automatically: a reservation becomes either FINALIZED (observed usage) or
UNCERTAIN (counted at its full reserved amount).
"""
from django.db import models
from django.db.models import F, Q


class BudgetAccount(models.Model):
    ledger_id = models.UUIDField(unique=True)
    currency = models.CharField(max_length=3, default="USD")
    total_allowance_micro = models.BigIntegerField()
    safety_reserve_micro = models.BigIntegerField(default=0)
    consumed_before_micro = models.BigIntegerField(default=0)
    reserved_micro = models.BigIntegerField(default=0)
    finalized_micro = models.BigIntegerField(default=0)
    uncertain_micro = models.BigIntegerField(default=0)
    emergency_stop = models.BooleanField(default=False)
    model_id = models.CharField(max_length=100)
    input_price_micro_per_mtok = models.BigIntegerField()
    output_price_micro_per_mtok = models.BigIntegerField()
    allowed_environments = models.CharField(max_length=40, default="staging,production")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(currency="USD"), name="ai_ledger_currency_usd"),
            models.CheckConstraint(condition=Q(total_allowance_micro__gt=0), name="ai_ledger_total_positive"),
            models.CheckConstraint(
                condition=Q(safety_reserve_micro__gte=0) & Q(consumed_before_micro__gte=0)
                & Q(reserved_micro__gte=0) & Q(finalized_micro__gte=0) & Q(uncertain_micro__gte=0),
                name="ai_ledger_amounts_nonnegative"),
            models.CheckConstraint(
                condition=Q(input_price_micro_per_mtok__gt=0) & Q(output_price_micro_per_mtok__gt=0),
                name="ai_ledger_prices_positive"),
            models.CheckConstraint(
                condition=Q(reserved_micro__lte=F("total_allowance_micro")),
                name="ai_ledger_reserved_within_total"),
        ]

    def remaining_micro(self):
        return (self.total_allowance_micro - self.safety_reserve_micro - self.consumed_before_micro
                - self.reserved_micro - self.finalized_micro - self.uncertain_micro)


class BudgetReservation(models.Model):
    RESERVED, FINALIZED, UNCERTAIN = "reserved", "finalized", "uncertain"
    STATUS = [(RESERVED, RESERVED), (FINALIZED, FINALIZED), (UNCERTAIN, UNCERTAIN)]

    id = models.UUIDField(primary_key=True)
    account = models.ForeignKey(BudgetAccount, on_delete=models.PROTECT, related_name="reservations")
    environment = models.CharField(max_length=20)
    service_id = models.CharField(max_length=64)
    git_sha = models.CharField(max_length=40)
    actor_id = models.BigIntegerField()
    reserved_micro = models.BigIntegerField()
    observed_micro = models.BigIntegerField(null=True, blank=True)
    input_tokens = models.IntegerField(null=True, blank=True)
    output_tokens = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default=RESERVED)
    outcome = models.CharField(max_length=40, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["account", "status"], name="ai_ledger_res_status")]
        constraints = [
            models.CheckConstraint(condition=Q(reserved_micro__gt=0), name="ai_ledger_res_positive"),
            models.CheckConstraint(condition=Q(environment__in=["staging", "production"]),
                                   name="ai_ledger_res_environment"),
            models.CheckConstraint(condition=Q(status__in=["reserved", "finalized", "uncertain"]),
                                   name="ai_ledger_res_status_valid"),
        ]


class ExternalUsageRecord(models.Model):
    """Owner-recorded consumption observed in the provider billing console."""
    account = models.ForeignKey(BudgetAccount, on_delete=models.PROTECT, related_name="external_usage")
    amount_micro = models.BigIntegerField()
    note = models.CharField(max_length=200)
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(amount_micro__gt=0), name="ai_ledger_ext_positive")]

class ProductionImageUsage(models.Model):
    """Independent, uncapped image expense journal; not a prepaid allowance."""
    RESERVED, FINALIZED, UNCERTAIN = "reserved", "finalized", "uncertain"
    id = models.UUIDField(primary_key=True)
    account = models.ForeignKey(BudgetAccount, on_delete=models.PROTECT, related_name="production_image_usage")
    actor_id = models.BigIntegerField()
    service_id = models.CharField(max_length=64)
    git_sha = models.CharField(max_length=40)
    model_id = models.CharField(max_length=100)
    estimated_micro = models.BigIntegerField()
    observed_micro = models.BigIntegerField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=[(RESERVED, RESERVED), (FINALIZED, FINALIZED), (UNCERTAIN, UNCERTAIN)], default=RESERVED)
    outcome = models.CharField(max_length=40, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    settled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(estimated_micro__gt=0), name="ai_ledger_prod_img_est_positive"),
            models.CheckConstraint(condition=Q(observed_micro__gte=0) | Q(observed_micro__isnull=True), name="ai_ledger_prod_img_obs_nonneg"),
            models.CheckConstraint(condition=Q(status__in=["reserved", "finalized", "uncertain"]), name="ai_ledger_prod_img_state_valid"),
        ]



class ProviderTariff(models.Model):
    """Versioned tariff; no external provider is approved by creating a row."""
    id = models.UUIDField(primary_key=True)
    provider_id = models.CharField(max_length=64)
    model_id = models.CharField(max_length=100)
    version = models.CharField(max_length=64)
    input_price_micro_per_mtok = models.BigIntegerField()
    output_price_micro_per_mtok = models.BigIntegerField()
    max_input_tokens = models.PositiveIntegerField()
    max_output_tokens = models.PositiveIntegerField()
    evidence_ref = models.CharField(max_length=300)
    # This slice accepts fixture tariffs ONLY, even if a future operator inserts
    # a verified row. Commercial pricing/approval is a separate release.
    verification = models.CharField(max_length=16, default="fixture")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider_id", "model_id", "version"],
                                    name="ai_bound_tariff_version_unique"),
            models.CheckConstraint(condition=Q(input_price_micro_per_mtok__gt=0,
                                                input_price_micro_per_mtok__lte=10**12,
                                                output_price_micro_per_mtok__gt=0,
                                                output_price_micro_per_mtok__lte=10**12),
                                   name="ai_bound_tariff_prices"),
            models.CheckConstraint(condition=Q(max_input_tokens__gt=0, max_input_tokens__lte=10**7,
                                                max_output_tokens__gt=0, max_output_tokens__lte=10**7),
                                   name="ai_bound_tariff_limits"),
            models.CheckConstraint(condition=Q(verification__in=["fixture", "verified"]),
                                   name="ai_bound_tariff_verification"),
        ]


class ProviderBudgetAccount(models.Model):
    """Separate allowance namespace; legacy BudgetAccount is never touched."""
    id = models.UUIDField(primary_key=True)
    provider_id = models.CharField(max_length=64)
    model_id = models.CharField(max_length=100)
    active_tariff = models.ForeignKey(ProviderTariff, on_delete=models.PROTECT)
    currency = models.CharField(max_length=3, default="USD")
    total_allowance_micro = models.BigIntegerField()
    safety_reserve_micro = models.BigIntegerField(default=0)
    reserved_micro = models.BigIntegerField(default=0)
    finalized_micro = models.BigIntegerField(default=0)
    uncertain_micro = models.BigIntegerField(default=0)
    emergency_stop = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(currency="USD", total_allowance_micro__gt=0,
                                                total_allowance_micro__lte=10**15),
                                   name="ai_bound_account_currency_cap"),
            models.CheckConstraint(condition=Q(safety_reserve_micro__gte=0, reserved_micro__gte=0,
                                                finalized_micro__gte=0, uncertain_micro__gte=0),
                                   name="ai_bound_account_nonnegative"),
            models.CheckConstraint(condition=Q(total_allowance_micro__gte=F("safety_reserve_micro")
                                                + F("reserved_micro") + F("finalized_micro")
                                                + F("uncertain_micro")),
                                   name="ai_bound_account_within_cap"),
        ]

    def remaining_micro(self):
        return (self.total_allowance_micro - self.safety_reserve_micro - self.reserved_micro
                - self.finalized_micro - self.uncertain_micro)


class ProviderBoundReservation(models.Model):
    """Persist exact binding and tariff snapshot before one-time consumption."""
    RESERVED, DISPATCHED, FINALIZED, UNCERTAIN = "reserved", "dispatched", "finalized", "uncertain"
    id = models.UUIDField(primary_key=True)
    account = models.ForeignKey(ProviderBudgetAccount, on_delete=models.PROTECT, related_name="reservations")
    tariff = models.ForeignKey(ProviderTariff, on_delete=models.PROTECT)
    actor_id = models.BigIntegerField()
    provider_id = models.CharField(max_length=64)
    model_id = models.CharField(max_length=100)
    tariff_version = models.CharField(max_length=64)
    environment = models.CharField(max_length=20)
    purpose = models.CharField(max_length=32)
    body_sha256 = models.CharField(max_length=64)
    binding_sha256 = models.CharField(max_length=64)
    input_price_micro_per_mtok = models.BigIntegerField()
    output_price_micro_per_mtok = models.BigIntegerField()
    input_token_bound = models.PositiveIntegerField()
    max_output_tokens = models.PositiveIntegerField()
    reserved_micro = models.BigIntegerField()
    observed_micro = models.BigIntegerField(null=True)
    input_tokens = models.PositiveIntegerField(null=True)
    output_tokens = models.PositiveIntegerField(null=True)
    state = models.CharField(max_length=12, default=RESERVED)
    created_at = models.DateTimeField(auto_now_add=True)
    dispatched_at = models.DateTimeField(null=True)
    settled_at = models.DateTimeField(null=True)

    class Meta:
        indexes = [models.Index(fields=["account", "state"], name="ai_bound_res_account_state")]
        constraints = [
            models.CheckConstraint(condition=Q(actor_id__gt=0, reserved_micro__gt=0,
                                                input_price_micro_per_mtok__gt=0,
                                                output_price_micro_per_mtok__gt=0,
                                                input_token_bound__gt=0, max_output_tokens__gt=0),
                                   name="ai_bound_res_positive"),
            models.CheckConstraint(condition=Q(environment__in=["development", "staging", "production"],
                                                purpose="text_fixture"),
                                   name="ai_bound_res_scope"),
            models.CheckConstraint(condition=(
                Q(state="reserved", dispatched_at__isnull=True, settled_at__isnull=True,
                  observed_micro__isnull=True, input_tokens__isnull=True, output_tokens__isnull=True)
                | Q(state="dispatched", dispatched_at__isnull=False, settled_at__isnull=True,
                    observed_micro__isnull=True, input_tokens__isnull=True, output_tokens__isnull=True)
                | Q(state="uncertain", dispatched_at__isnull=False, settled_at__isnull=False,
                    observed_micro__isnull=True, input_tokens__isnull=True, output_tokens__isnull=True)
                | Q(state="finalized", dispatched_at__isnull=False, settled_at__isnull=False,
                    observed_micro__isnull=False, observed_micro__gte=0,
                    observed_micro__lte=F("reserved_micro"), input_tokens__isnull=False,
                    input_tokens__gt=0, input_tokens__lte=F("input_token_bound"),
                    output_tokens__isnull=False, output_tokens__gt=0,
                    output_tokens__lte=F("max_output_tokens"))),
                                   name="ai_bound_res_state_shape"),
        ]
