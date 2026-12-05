"""Journal d'audit append-only (R22) et paramètres globaux (lot L1, #10)."""
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models

GENESIS_HASH = '0' * 64


class AppendOnlyError(Exception):
    """Levée quand du code tente de modifier ou supprimer une entrée du journal."""


class AuditLogQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise AppendOnlyError("Le journal d'audit est en ajout seul : UPDATE interdit.")

    def delete(self):
        raise AppendOnlyError("Le journal d'audit est en ajout seul : DELETE interdit.")


class AuditLog(models.Model):
    """Une action auditée. Ne jamais créer directement : passer par audit.services.record().

    L'acteur et la cible sont stockés en texte (pas de clé étrangère) : une entrée ne doit
    jamais être modifiée, y compris par un ON DELETE SET NULL, et l'acteur peut être un
    compte interne, un compte client du portail ou le système.
    En base, un trigger PostgreSQL refuse UPDATE et DELETE (migration 0002).
    """

    ACTOR_STAFF = 'staff'
    ACTOR_CLIENT = 'client'
    ACTOR_SYSTEM = 'system'
    ACTOR_ANONYMOUS = 'anonymous'
    ACTOR_TYPES = [
        (ACTOR_STAFF, 'Personnel'),
        (ACTOR_CLIENT, 'Client'),
        (ACTOR_SYSTEM, 'Système'),
        (ACTOR_ANONYMOUS, 'Anonyme'),
    ]

    created_at = models.DateTimeField(db_index=True)
    actor_type = models.CharField(max_length=20, choices=ACTOR_TYPES)
    actor_id = models.CharField(max_length=64, blank=True)
    actor_label = models.CharField(max_length=255, blank=True)
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=100, blank=True, db_index=True)
    target_id = models.CharField(max_length=64, blank=True)
    target_label = models.CharField(max_length=255, blank=True)
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    prev_hash = models.CharField(max_length=64)
    hash = models.CharField(max_length=64, unique=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        ordering = ['-id']
        indexes = [models.Index(fields=['target_type', 'target_id'])]
        verbose_name = "Entrée du journal d'audit"
        verbose_name_plural = "Journal d'audit"

    def __str__(self):
        return f'{self.created_at:%Y-%m-%d %H:%M:%S} {self.actor_label or self.actor_type} {self.action}'

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise AppendOnlyError("Le journal d'audit est en ajout seul : modification interdite.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AppendOnlyError("Le journal d'audit est en ajout seul : suppression interdite.")


class GlobalSettings(models.Model):
    """Paramètres globaux v2 (singleton, pk=1). Écriture : superadmin seul, via
    audit.services.update_global_settings() qui audite chaque modification."""

    SINGLETON_PK = 1

    require_explicit_consent = models.BooleanField(
        default=True,
        verbose_name="Consentement explicite exigé",
        help_text="Si coché, un adhérent dont le consentement est vide (null) est exclu "
                  "du rattachement (F3) et de l'exploitation (F5).",
    )
    default_country = models.CharField(
        max_length=2,
        default='GN',
        validators=[RegexValidator(r'^[A-Z]{2}$', 'Code pays ISO 3166-1 alpha-2 en majuscules (ex. GN).')],
        verbose_name="Pays par défaut des numéros",
        help_text="Utilisé pour convertir en E.164 un numéro saisi sans indicatif (R3).",
    )
    internal_domain = models.CharField(
        max_length=255, blank=True, verbose_name="Domaine de l'app interne", help_text="Ex. app.example.org (R8).",
    )
    portal_domain = models.CharField(
        max_length=255, blank=True, verbose_name="Domaine du portail client", help_text="Ex. portail.example.org (R8).",
    )
    session_duration_minutes = models.PositiveIntegerField(
        default=480,
        validators=[MinValueValidator(5)],
        verbose_name="Durée de session (minutes)",
    )
    solicitation_cap_enabled = models.BooleanField(default=False, verbose_name="Plafond de sollicitation actif")
    solicitation_cap = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Nombre maximal de sollicitations par adhérent",
    )
    solicitation_cap_period_days = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="Période du plafond (jours)",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Paramètres globaux'
        verbose_name_plural = 'Paramètres globaux'

    def __str__(self):
        return 'Paramètres globaux'

    def clean(self):
        if self.pk is not None and self.pk != self.SINGLETON_PK:
            raise ValidationError('Il ne peut exister qu’un seul jeu de paramètres globaux.')
        if self.solicitation_cap_enabled and not (self.solicitation_cap and self.solicitation_cap_period_days):
            raise ValidationError(
                'Le plafond de sollicitation actif exige un nombre maximal et une période.'
            )

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=cls.SINGLETON_PK)
        return obj
