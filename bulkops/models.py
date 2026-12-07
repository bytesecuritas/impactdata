"""Opérations de masse (lot L7, #16) : structure posée au lot L3, logique en L7."""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class BulkOperation(models.Model):
    TYPE_ATTACHMENT = 'attachment'
    TYPE_COPY = 'copy'
    TYPE_INTEGRATION = 'integration'
    TYPE_MIGRATION = 'migration'
    TYPES = [
        (TYPE_ATTACHMENT, 'Rattachement'),
        (TYPE_COPY, 'Copie'),
        (TYPE_INTEGRATION, 'Intégration'),
        (TYPE_MIGRATION, 'Migration'),
    ]

    STATUS_PREVIEW = 'preview'
    STATUS_VALIDATED = 'validated'
    STATUS_EXECUTED = 'executed'
    STATUS_CANCELLED = 'cancelled'
    STATUSES = [
        (STATUS_PREVIEW, 'Aperçu'),
        (STATUS_VALIDATED, 'Validée'),
        (STATUS_EXECUTED, 'Exécutée'),
        (STATUS_CANCELLED, 'Annulée'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    type = models.CharField(max_length=12, choices=TYPES)
    status = models.CharField('statut', max_length=10, choices=STATUSES, default=STATUS_PREVIEW)
    target_campaign = models.ForeignKey(
        'collecte.CollectionCampaign', on_delete=models.PROTECT, related_name='incoming_operations',
    )
    source_forms = models.ManyToManyField('collecte.Form', related_name='outgoing_operations', blank=True)
    criteria = models.JSONField('critères', default=dict, blank=True)
    excluded_members = models.JSONField('candidats retirés', default=list, blank=True)
    counters = models.JSONField('compteurs', default=dict, blank=True)
    backup_reference = models.CharField('référence de sauvegarde', max_length=255, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    validated_at = models.DateTimeField(null=True, blank=True)
    executed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'opération de masse'
        constraints = [
            # R23 : pas d'exécution sans validation.
            models.CheckConstraint(
                condition=Q(status__in=['preview', 'cancelled'])
                | Q(validated_by__isnull=False, validated_at__isnull=False),
                name='bulkops_validated_before_execution',
            ),
            models.CheckConstraint(
                condition=~Q(status='executed') | Q(executed_at__isnull=False),
                name='bulkops_executed_has_date',
            ),
        ]

    def __str__(self):
        return f'{self.get_type_display()} → {self.target_campaign} ({self.get_status_display()})'


class FieldMapping(models.Model):
    """Correspondance champ → champ entre un formulaire source et un formulaire cible.
    `mapping` : {"clé_source": "clé_cible"} ; un champ cible sans correspondance reste vide."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_form = models.ForeignKey('collecte.Form', on_delete=models.PROTECT, related_name='+')
    target_form = models.ForeignKey('collecte.Form', on_delete=models.PROTECT, related_name='+')
    mapping = models.JSONField(default=dict)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'correspondance de champs'
        constraints = [
            models.UniqueConstraint(fields=['source_form', 'target_form'], name='bulkops_one_mapping_per_pair'),
            models.CheckConstraint(
                condition=~Q(source_form=models.F('target_form')), name='bulkops_mapping_distinct_forms',
            ),
        ]

    def __str__(self):
        return f'{self.source_form} → {self.target_form}'
