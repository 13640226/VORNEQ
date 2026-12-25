from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.core.services import ReputationService
from apps.evidence.models import PredictionResolution, ProvenanceStep


@receiver(post_save, sender=PredictionResolution)
def refresh_prediction_reputation(sender, instance, created, **kwargs):
    if not created:
        return
    forecaster = instance.prediction.created_by
    if forecaster is not None:
        ReputationService.update_prediction_accuracy(forecaster, instance)


@receiver(post_save, sender=ProvenanceStep)
def refresh_source_quality_reputation(sender, instance, created, **kwargs):
    if not created:
        return
    author = instance.evidence.created_by
    if author is not None:
        ReputationService.update_source_quality(
            author,
            instance.evidence,
            event_id=instance.pk,
        )


@receiver(post_save, sender=get_user_model(), dispatch_uid="core.account_deletion_cancelled")
def cancel_deletion_of_reactivated_account(sender, instance, created, raw=False, update_fields=None, **kwargs):
    """ACCOUNT-01: setting an account to active again takes back its deletion request."""
    if raw or created or not instance.is_active:
        return
    if update_fields is not None and "is_active" not in update_fields:
        return
    from apps.core.account_deletion import cancel_if_pending
    cancel_if_pending(instance.pk)
