import uuid

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Reputation(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reputation",
    )
    accuracy_score = models.FloatField(default=0.0)
    corrigibility_score = models.FloatField(default=0.0)
    source_quality_score = models.FloatField(default=0.0)
    fair_critique_score = models.FloatField(default=0.0)
    domain_expertise_score = models.FloatField(default=0.0)
    prediction_accuracy_score = models.FloatField(default=0.0)
    social_behavior_score = models.FloatField(default=0.0)
    overall_score = models.FloatField(default=0.0)
    last_updated = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["user", "last_updated"], name="core_rep_user_time_idx"),
        ]

    def update_overall(self):
        values = [
            self.accuracy_score,
            self.corrigibility_score,
            self.source_quality_score,
            self.fair_critique_score,
            self.domain_expertise_score,
            self.prediction_accuracy_score,
            self.social_behavior_score,
        ]
        self.overall_score = sum(values) / len(values)

    def __str__(self):
        return f"{self.user} reputation"


class ReputationHistory(models.Model):
    class Dimension(models.TextChoices):
        ACCURACY = "accuracy", "Accuracy"
        CORRIGIBILITY = "corrigibility", "Corrigibility"
        SOURCE_QUALITY = "source_quality", "Source Quality"
        FAIR_CRITIQUE = "fair_critique", "Fair Critique"
        DOMAIN_EXPERTISE = "domain_expertise", "Domain Expertise"
        PREDICTION_ACCURACY = "prediction_accuracy", "Prediction Accuracy"
        SOCIAL_BEHAVIOR = "social_behavior", "Social Behavior"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reputation_history",
    )
    dimension = models.CharField(max_length=30, choices=Dimension.choices)
    old_value = models.FloatField()
    new_value = models.FloatField()
    event_type = models.CharField(max_length=80)
    event_id = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["user", "dimension", "created_at"],
                name="core_rep_hist_user_dim_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "dimension", "event_type", "event_id"],
                name="core_rep_hist_event_unique",
            )
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("ReputationHistory is append-only and cannot be updated.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("ReputationHistory is append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.user_id} {self.dimension}: {self.old_value} -> {self.new_value}"


class ContextualReputation(models.Model):
    """Method-, role-, and domain-scoped reputation projection.

    ``user`` remains the required legacy subject during the staged migration.
    ``identity`` is the canonical subject when a pre-existing UserIdentity binding
    can be resolved. Verification activity and scored quality signals remain
    immutable events; this row is only their current projection.
    """

    class ActorRole(models.TextChoices):
        VERIFIER = "verifier", "Verifier"
        SELLER = "seller", "Seller"
        CREATOR = "creator", "Creator"
        PUBLISHER = "publisher", "Publisher"
        AUTHOR = "author", "Author"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="contextual_reputations",
    )
    identity = models.ForeignKey(
        "core.Identity",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="contextual_reputations",
    )
    actor_role = models.CharField(
        max_length=20,
        choices=ActorRole.choices,
        default=ActorRole.VERIFIER,
    )
    domain = models.SlugField(max_length=100)
    verification_method = models.ForeignKey(
        "verification.VerificationMethod",
        on_delete=models.PROTECT,
        related_name="contextual_reputations",
    )
    score = models.FloatField(default=0.0)
    sample_count = models.PositiveIntegerField(default=0)
    last_event_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user_id", "domain", "verification_method_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "domain", "verification_method"],
                name="core_ctx_rep_user_domain_method_unique",
            ),
            models.UniqueConstraint(
                fields=["identity", "actor_role", "domain", "verification_method"],
                condition=Q(identity__isnull=False),
                name="core_ctx_rep_identity_role_domain_method_unique",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "domain"],
                name="core_ctx_rep_user_domain_idx",
            ),
            models.Index(
                fields=["identity", "actor_role"],
                name="core_ctx_rep_identity_role_idx",
            ),
            models.Index(
                fields=["verification_method", "last_event_at"],
                name="core_ctx_rep_method_time_idx",
            ),
        ]

    def __str__(self):
        subject = self.identity_id or self.user_id
        return (
            f"{subject}:{self.actor_role}:{self.domain}:"
            f"{self.verification_method_id}"
        )


class QualitySignal(models.Model):
    """Append-only quality assessment signal for one VerificationResult.

    Eligibility is a versioned policy decision, not a truth claim and not a score.
    The canonical Evidence/Claim relationship stays in apps.evidence.
    """

    class SignalType(models.TextChoices):
        EXTERNAL_REFERENCE = "external_reference", "External reference"
        REPRODUCIBILITY = "reproducibility", "Reproducibility"
        ADJUDICATION = "adjudication", "Adjudication"
        INDEPENDENT_CORROBORATION = (
            "independent_corroboration",
            "Independent corroboration",
        )
        PROXY_STATISTICAL = "proxy_statistical", "Statistical or proxy"
        CONTESTATION_CORRECTION = (
            "contestation_correction",
            "Contestation or correction",
        )
        CONSENSUS = "consensus", "Consensus"

    class Direction(models.TextChoices):
        SUPPORTS_RESULT = "supports_result", "Supports result"
        CONTRADICTS_RESULT = "contradicts_result", "Contradicts result"
        INCONCLUSIVE = "inconclusive", "Inconclusive"

    verification_result = models.ForeignKey(
        "verification.VerificationResult",
        on_delete=models.PROTECT,
        related_name="quality_signals",
    )
    signal_type = models.CharField(max_length=50, choices=SignalType.choices)
    direction = models.CharField(
        max_length=30,
        choices=Direction.choices,
        default=Direction.INCONCLUSIVE,
    )
    assessor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quality_signals_assessed",
    )
    source_ref = models.CharField(max_length=255)
    provenance_ref = models.CharField(max_length=500, blank=True)
    evidence_relation = models.ForeignKey(
        "evidence.EvidenceRelation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="quality_signals",
    )
    independence_declared = models.BooleanField(default=False)
    independence_basis = models.TextField(blank=True)
    domain = models.SlugField(max_length=100)
    method = models.ForeignKey(
        "verification.VerificationMethod",
        on_delete=models.PROTECT,
        related_name="quality_signals",
    )
    observed_at = models.DateTimeField(default=timezone.now)
    policy_version = models.CharField(max_length=40, default="eligibility-v1")
    is_eligible = models.BooleanField(default=False, editable=False)
    eligibility_reasons = models.JSONField(default=list, blank=True, editable=False)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "verification_result",
                    "signal_type",
                    "source_ref",
                    "method",
                    "policy_version",
                ],
                name="core_quality_signal_unique",
            )
        ]
        indexes = [
            models.Index(
                fields=["verification_result", "signal_type"],
                name="core_quality_result_type_idx",
            ),
            models.Index(
                fields=["domain", "method"],
                name="core_quality_domain_method_idx",
            ),
            models.Index(
                fields=["is_eligible", "created_at"],
                name="core_quality_eligible_time_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("QualitySignal is append-only and cannot be updated.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("QualitySignal is append-only and cannot be deleted.")

    def __str__(self):
        return f"{self.signal_type}:{self.source_ref}:{self.is_eligible}"


class ScoringPolicy(models.Model):
    """Immutable, versioned interpretation policy for contextual reputation."""

    domain = models.SlugField(max_length=100)
    verification_method = models.ForeignKey(
        "verification.VerificationMethod",
        on_delete=models.PROTECT,
        related_name="scoring_policies",
    )
    version = models.CharField(max_length=40)
    active = models.BooleanField(default=False)
    direction_weights = models.JSONField(default=dict)
    base_weight = models.FloatField(default=1.0)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["domain", "verification_method_id", "version"]
        constraints = [
            models.UniqueConstraint(
                fields=["domain", "verification_method", "version"],
                name="core_score_policy_scope_version_unique",
            )
        ]
        indexes = [
            models.Index(
                fields=["domain", "verification_method", "version"],
                name="core_score_policy_scope_idx",
            )
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("ScoringPolicy is immutable; create a new version instead.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("ScoringPolicy is immutable and cannot be deleted.")

    def __str__(self):
        return f"{self.domain}:{self.verification_method_id}:{self.version}"


class ContextualReputationEvent(models.Model):
    """Append-only audit event for contextual reputation activity and scoring."""

    class EventType(models.TextChoices):
        VERIFICATION_SUBMITTED = "verification_submitted", "Verification submitted"
        SCORE_APPLIED = "score_applied", "Score applied"

    contextual_reputation = models.ForeignKey(
        ContextualReputation,
        on_delete=models.PROTECT,
        related_name="events",
    )
    verification_result = models.ForeignKey(
        "verification.VerificationResult",
        on_delete=models.PROTECT,
        related_name="reputation_events",
    )
    quality_signal = models.ForeignKey(
        QualitySignal,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reputation_events",
    )
    scoring_policy = models.ForeignKey(
        ScoringPolicy,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reputation_events",
    )
    event_type = models.CharField(
        max_length=50,
        choices=EventType.choices,
        default=EventType.VERIFICATION_SUBMITTED,
    )
    old_score = models.FloatField(null=True, blank=True)
    delta = models.FloatField(null=True, blank=True)
    new_score = models.FloatField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["contextual_reputation", "verification_result", "event_type"],
                condition=Q(event_type="verification_submitted"),
                name="core_ctx_rep_activity_unique",
            ),
            models.UniqueConstraint(
                fields=["contextual_reputation", "quality_signal", "scoring_policy"],
                condition=Q(event_type="score_applied"),
                name="core_ctx_rep_score_event_unique",
            ),
        ]
        indexes = [
            models.Index(
                fields=["contextual_reputation", "created_at"],
                name="core_ctx_rep_event_time_idx",
            ),
            models.Index(
                fields=["verification_result"],
                name="core_ctx_rep_result_idx",
            ),
            models.Index(
                fields=["quality_signal", "scoring_policy"],
                name="core_ctx_rep_score_signal_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError(
                "ContextualReputationEvent is append-only and cannot be updated."
            )
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError(
            "ContextualReputationEvent is append-only and cannot be deleted."
        )

    def __str__(self):
        return f"{self.contextual_reputation_id}:{self.event_type}:{self.verification_result_id}"


class Entitlement(models.Model):
    """Proof of a user's right to access a digital product during migration."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="entitlements",
    )
    product = models.ForeignKey(
        "marketplace.Product",
        on_delete=models.CASCADE,
        related_name="entitlements",
    )
    identity = models.ForeignKey(
        "core.Identity",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="entitlements",
    )
    artifact = models.ForeignKey(
        "core.Artifact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="entitlements",
    )
    # The reviewed file this person was given; stays the same when the product changes.
    release = models.ForeignKey(
        "marketplace.ProductRelease",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="entitlements",
    )
    granted_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="core_ent_user_product_unique",
            ),
            models.UniqueConstraint(
                fields=["identity", "artifact"],
                condition=Q(identity__isnull=False, artifact__isnull=False),
                name="core_ent_identity_artifact_unique",
            ),
            models.CheckConstraint(
                condition=(
                    Q(identity__isnull=True, artifact__isnull=True)
                    | Q(identity__isnull=False, artifact__isnull=False)
                ),
                name="core_ent_canonical_pair_complete",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "product", "is_active"],
                name="core_ent_user_prod_active_idx",
            ),
            models.Index(
                fields=["identity", "artifact", "is_active"],
                name="core_ent_id_art_active_idx",
            ),
            models.Index(
                fields=["expires_at"],
                name="core_ent_expires_idx",
            ),
        ]

    def clean(self):
        super().clean()
        if (self.identity_id is None) != (self.artifact_id is None):
            raise ValidationError(
                "Canonical entitlement references must be provided together or both omitted."
            )
        if self.release_id is not None and self.release.product_id != self.product_id:
            raise ValidationError("The release belongs to another product.")

    def is_valid(self):
        if not self.is_active:
            return False
        if self.expires_at and timezone.now() >= self.expires_at:
            return False
        return True

    def __str__(self):
        return f"{self.user_id} -> product:{self.product_id}"


class Artifact(models.Model):
    """Stable Core registry identity for a vertical artifact.

    Domain-specific content remains in Product, LibraryItem, and future vertical
    models. Registration alone does not imply publication or trustworthiness.
    """

    class Kind(models.TextChoices):
        PRODUCT = "product", "Product"
        LIBRARY_ITEM = "library_item", "Library item"
        DOCUMENT = "document", "Document"
        OTHER = "other", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=40, choices=Kind.choices, default=Kind.OTHER)
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(fields=["kind", "is_active"], name="core_art_kind_active_idx"),
        ]

    def __str__(self):
        return f"artifact:{self.id}:{self.kind}"


class ArtifactBinding(models.Model):
    """Transitional binding from a canonical Artifact to one vertical object."""

    ALLOWED_TARGETS = {
        ("marketplace", "product"),
        ("library", "libraryitem"),
        ("content", "article"),
        ("media", "mediaasset"),
        ("documents", "document"),
    }

    artifact = models.OneToOneField(
        Artifact,
        on_delete=models.PROTECT,
        related_name="binding",
    )
    content_type = models.ForeignKey(
        ContentType,
        on_delete=models.PROTECT,
        related_name="core_artifact_bindings",
    )
    object_id = models.CharField(max_length=255)
    content_object = GenericForeignKey("content_type", "object_id")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="artifact_bindings_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["content_type", "object_id"],
                name="core_art_binding_target_unique",
            )
        ]
        indexes = [
            models.Index(
                fields=["content_type", "object_id"],
                name="core_art_binding_target_idx",
            ),
        ]

    def clean(self):
        super().clean()
        target = (self.content_type.app_label, self.content_type.model)
        if target not in self.ALLOWED_TARGETS:
            raise ValidationError({"content_type": "Unsupported artifact binding target."})
        try:
            self.content_type.get_object_for_this_type(pk=self.object_id)
        except (ValueError, TypeError, self.content_type.model_class().DoesNotExist):
            raise ValidationError({"object_id": "Bound object does not exist."})

    def __str__(self):
        return f"{self.artifact_id} -> {self.content_type.app_label}.{self.content_type.model}:{self.object_id}"


class Identity(models.Model):
    """Canonical trust-actor identity, separate from authentication."""

    class Kind(models.TextChoices):
        HUMAN = "human", "Human"
        ORGANIZATION = "organization", "Organization"
        AGENT = "agent", "AI agent"
        SYSTEM = "system", "System/service"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=30, choices=Kind.choices)
    display_name = models.CharField(max_length=200)
    is_active = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name", "id"]
        indexes = [
            models.Index(fields=["kind", "is_active"], name="core_identity_kind_active_idx"),
        ]

    def __str__(self):
        return f"{self.display_name} ({self.kind})"


class UserIdentity(models.Model):
    """Typed binding between Django authentication and a human Identity."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="identity_binding",
    )
    identity = models.OneToOneField(
        Identity,
        on_delete=models.PROTECT,
        related_name="user_binding",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def clean(self):
        super().clean()
        if self.identity_id and self.identity.kind != Identity.Kind.HUMAN:
            raise ValidationError({"identity": "UserIdentity requires a human Identity."})

    def __str__(self):
        return f"user:{self.user_id} -> identity:{self.identity_id}"


class ArtifactIdentityRole(models.Model):
    """Explicit role of an Identity in relation to an Artifact."""

    class Role(models.TextChoices):
        AUTHOR = "author", "Author"
        SELLER = "seller", "Seller"
        CREATOR = "creator", "Creator"
        PUBLISHER = "publisher", "Publisher"
        OWNER = "owner", "Owner"
        CONTRIBUTOR = "contributor", "Contributor"

    artifact = models.ForeignKey(
        Artifact,
        on_delete=models.PROTECT,
        related_name="identity_roles",
    )
    identity = models.ForeignKey(
        Identity,
        on_delete=models.PROTECT,
        related_name="artifact_roles",
    )
    role = models.CharField(max_length=30, choices=Role.choices)
    is_primary = models.BooleanField(default=False)
    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["artifact", "identity", "role"],
                name="core_art_identity_role_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["artifact", "role"], name="core_art_role_artifact_idx"),
            models.Index(fields=["identity", "role"], name="core_art_role_identity_idx"),
        ]

    def clean(self):
        super().clean()
        if self.valid_until and self.valid_until <= self.valid_from:
            raise ValidationError({"valid_until": "valid_until must be after valid_from."})

    def __str__(self):
        return f"{self.identity_id}:{self.role}:{self.artifact_id}"


class IdentityHandle(models.Model):
    """Canonical unique handle allocated to one Identity (ADR-013)."""

    identity = models.ForeignKey(
        "core.Identity",
        on_delete=models.PROTECT,
        related_name="handles",
    )
    handle = models.SlugField(max_length=32, unique=True)
    reserved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["identity"],
                name="uniq_handle_per_identity_v1",
            ),
        ]

    @property
    def display_address(self) -> str:
        from apps.core.constants.handles import HANDLE_DISPLAY_DOMAIN

        return f"{self.handle}@{HANDLE_DISPLAY_DOMAIN}"

# P0 quarantine lab: durable signed-manifest batch, no production entrypoint.
class SyntheticQuarantineBatchQuerySet(models.QuerySet):
    IMMUTABLE = frozenset({
        "manifest", "manifest_sha256", "signature_hex", "signing_key_id",
        "signer_fingerprint", "authorization_reference", "owner_account",
        "registered_at", "batch_id",
    })

    def update(self, **kwargs):
        raise ValidationError(
            "Bulk state/manifest changes are forbidden; use the signed batch service."
        )

    def delete(self):
        raise ValidationError("SyntheticQuarantineBatch deletion is forbidden.")


class SyntheticQuarantineBatch(models.Model):
    """Append-preserved manifest with atomically updated state and external audit.

    This Python-level immutability does not protect against a privileged SQL
    writer. A DB role separation and independent provenance review are required
    before any production adaptation.
    """

    class State(models.TextChoices):
        REGISTERED = "registered", "Registered"
        HELD = "held", "Held"
        REVERTED = "reverted", "Reverted"

    batch_id = models.UUIDField(primary_key=True, editable=False)
    manifest = models.JSONField()
    manifest_sha256 = models.CharField(max_length=64, unique=True)
    signature_hex = models.CharField(max_length=128)
    signing_key_id = models.CharField(max_length=100)
    signer_fingerprint = models.CharField(max_length=64)
    authorization_reference = models.CharField(max_length=200)
    owner_account = models.CharField(max_length=100)
    state = models.CharField(max_length=12, choices=State.choices, default=State.REGISTERED)
    registered_at = models.DateTimeField(default=timezone.now, editable=False)
    held_at = models.DateTimeField(null=True, blank=True)
    reverted_at = models.DateTimeField(null=True, blank=True)

    objects = models.Manager.from_queryset(SyntheticQuarantineBatchQuerySet)()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(state__in=("registered", "held", "reverted")),
                name="core_synth_quarantine_valid_state",
            ),
        ]

    IMMUTABLE_FIELDS = SyntheticQuarantineBatchQuerySet.IMMUTABLE

    def save(self, *args, **kwargs):
        if self._state.adding:
            if kwargs.get("force_update"):
                raise ValidationError("Cannot force-update a new quarantine batch.")
            kwargs["force_insert"] = True
        else:
            old = type(self).objects.using(self._state.db).get(pk=self.pk)
            for field in self.IMMUTABLE_FIELDS:
                if field == "batch_id":
                    continue
                if getattr(old, field) != getattr(self, field):
                    raise ValidationError("Registered quarantine manifest is immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("SyntheticQuarantineBatch deletion is forbidden.")
