"""Modèle de données de la collecte v2 (lot L3, #12).

Un adhérent unique (Member, unicité du numéro normalisé, R1) et une fiche (Record) par
formulaire rempli (R2). Chaque campagne de collecte a un formulaire (1:1), versionné ;
une version publiée est immuable (R5). Les identifiants exposés sont des UUID (R9).

Les règles qui croisent plusieurs tables sont appliquées en base quand c'est possible
(contraintes, triggers de la migration 0002) et sinon dans clean() / les services.
"""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from .phones import E164_REGEX
from .schema import validate_schema

HEX_COLOR = RegexValidator(r'^#[0-9A-Fa-f]{6}$', 'Couleur hexadécimale attendue, ex. #1D76DB.')


class ProtectedObjectError(Exception):
    """Levée sur une écriture interdite par une règle métier (campagne par défaut, version publiée)."""


class Client(models.Model):
    CONTRACT_COLLECTE = 'collecte'
    CONTRACT_PROMOTION = 'promotion'
    CONTRACT_BOTH = 'both'
    CONTRACT_TYPES = [
        (CONTRACT_COLLECTE, 'Collecte'),
        (CONTRACT_PROMOTION, 'Promotion'),
        (CONTRACT_BOTH, 'Collecte et promotion'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField('nom', max_length=200)
    contract_type = models.CharField('type de contrat', max_length=20, choices=CONTRACT_TYPES)
    contact_name = models.CharField('contact', max_length=200, blank=True)
    contact_email = models.EmailField('e-mail du contact', blank=True)
    contact_phone = models.CharField('téléphone du contact', max_length=20, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class CollectionCampaign(models.Model):
    TYPE_DEFAULT = 'default'
    TYPE_LOCAL = 'local'
    TYPE_CLIENT = 'client'
    TYPES = [(TYPE_DEFAULT, 'Par défaut'), (TYPE_LOCAL, 'Locale'), (TYPE_CLIENT, 'Client')]

    STATUS_DRAFT = 'draft'
    STATUS_ACTIVE = 'active'
    STATUS_CLOSED = 'closed'
    STATUS_ARCHIVED = 'archived'
    STATUSES = [
        (STATUS_DRAFT, 'Brouillon'),
        (STATUS_ACTIVE, 'Active'),
        (STATUS_CLOSED, 'Clôturée'),
        (STATUS_ARCHIVED, 'Archivée'),
    ]

    MIGRATION_FORBIDDEN = 'forbidden'
    MIGRATION_ALLOWED = 'allowed'
    MIGRATION_CONDITIONAL = 'conditional'
    MIGRATION_POLICIES = [
        (MIGRATION_FORBIDDEN, 'Interdite'),
        (MIGRATION_ALLOWED, 'Autorisée'),
        (MIGRATION_CONDITIONAL, 'Sous conditions'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField('nom', max_length=200)
    type = models.CharField(max_length=10, choices=TYPES)
    status = models.CharField('statut', max_length=10, choices=STATUSES, default=STATUS_DRAFT)
    client = models.ForeignKey(Client, on_delete=models.PROTECT, null=True, blank=True, related_name='campaigns')
    objective = models.PositiveIntegerField('objectif (nombre de fiches)', null=True, blank=True)
    migration_policy = models.CharField(
        'politique de migration', max_length=12, choices=MIGRATION_POLICIES, default=MIGRATION_FORBIDDEN,
    )
    migration_conditions = models.TextField('conditions de migration', blank=True)
    brand_display_name = models.CharField('nom affiché', max_length=200, blank=True)
    brand_logo = models.FileField('logo', upload_to='branding/', blank=True)
    brand_color_primary = models.CharField('couleur principale', max_length=7, blank=True, validators=[HEX_COLOR])
    brand_color_secondary = models.CharField('couleur secondaire', max_length=7, blank=True, validators=[HEX_COLOR])
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'campagne de collecte'
        constraints = [
            # R4 : une seule campagne par défaut (index unique partiel).
            models.UniqueConstraint(
                fields=['type'], condition=Q(type='default'), name='collecte_single_default_campaign',
            ),
            # R4 : la campagne par défaut n'est jamais archivée.
            models.CheckConstraint(
                condition=~Q(type='default', status='archived'), name='collecte_default_campaign_not_archived',
            ),
            # Une campagne cliente a un client ; les autres n'en ont pas.
            models.CheckConstraint(
                condition=Q(type='client', client__isnull=False) | (~Q(type='client') & Q(client__isnull=True)),
                name='collecte_campaign_client_iff_client_type',
            ),
            # Seule une campagne cliente peut avoir une politique de migration autre que « interdite ».
            models.CheckConstraint(
                condition=Q(type='client') | Q(migration_policy='forbidden'),
                name='collecte_migration_policy_only_for_client',
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def is_default(self):
        return self.type == self.TYPE_DEFAULT

    @property
    def is_branding_complete(self):
        """Branding complet exigé pour activer une campagne cliente (F1, R12)."""
        return all([
            self.brand_display_name.strip(), self.brand_logo, self.brand_color_primary, self.brand_color_secondary,
        ])

    def delete(self, *args, **kwargs):
        if self.is_default:
            raise ProtectedObjectError('La campagne par défaut ne peut pas être supprimée (R4).')
        return super().delete(*args, **kwargs)


class Form(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PUBLISHED = 'published'
    STATUS_CLOSED = 'closed'
    STATUS_ARCHIVED = 'archived'
    STATUSES = [
        (STATUS_DRAFT, 'Brouillon'),
        (STATUS_PUBLISHED, 'Publié'),
        (STATUS_CLOSED, 'Clôturé'),
        (STATUS_ARCHIVED, 'Archivé'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    campaign = models.OneToOneField(CollectionCampaign, on_delete=models.PROTECT, related_name='form')
    status = models.CharField('statut', max_length=10, choices=STATUSES, default=STATUS_DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'formulaire'

    def __str__(self):
        return f'Formulaire « {self.campaign} »'

    @property
    def latest_version(self):
        return self.versions.order_by('-number').first()

    @property
    def published_version(self):
        return self.versions.filter(published_at__isnull=False).order_by('-number').first()


class FormVersion(models.Model):
    """Version d'un formulaire. Librement modifiable en brouillon ; immuable dès que
    published_at est renseigné (garde-fou Django + trigger PostgreSQL, R5)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    form = models.ForeignKey(Form, on_delete=models.PROTECT, related_name='versions')
    number = models.PositiveIntegerField('numéro')
    schema = models.JSONField('schéma des champs', default=list)
    published_at = models.DateTimeField('publiée le', null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['form', 'number']
        verbose_name = 'version de formulaire'
        constraints = [
            models.UniqueConstraint(fields=['form', 'number'], name='collecte_unique_form_version_number'),
            models.CheckConstraint(condition=Q(number__gte=1), name='collecte_form_version_number_positive'),
        ]

    def __str__(self):
        return f'{self.form} v{self.number}'

    def save(self, *args, **kwargs):
        if not self._state.adding:
            stored = type(self).objects.filter(pk=self.pk).values_list('published_at', flat=True).first()
            if stored is not None:
                raise ProtectedObjectError('Une version publiée est immuable : créer une nouvelle version (R5).')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.is_published:
            raise ProtectedObjectError('Une version publiée ne peut pas être supprimée (R5).')
        return super().delete(*args, **kwargs)

    @property
    def is_published(self):
        return self.published_at is not None

    def clean(self):
        validate_schema(self.schema)


class FormClientApproval(models.Model):
    """Validation d'une version de formulaire client par le client (A7, A8 : saisie par l'admin en v2)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    form_version = models.OneToOneField(FormVersion, on_delete=models.PROTECT, related_name='client_approval')
    approved_by_name = models.CharField('validé par (côté client)', max_length=200)
    approved_on = models.DateField('date de validation')
    attachment = models.FileField('pièce jointe', upload_to='approvals/', blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'validation client'

    def __str__(self):
        return f'{self.form_version} validée par {self.approved_by_name}'


class Member(models.Model):
    """Adhérent unique, identifié par son numéro normalisé (R1). L'identité est portée ici et
    partagée par toutes ses fiches. Ne pas créer directement : passer par le service
    d'enregistrement (lot L6), qui normalise le numéro et route vers les cas A à D."""

    VISIBILITY_GENERAL = 'general'
    VISIBILITY_RESTRICTED = 'restricted'
    VISIBILITIES = [(VISIBILITY_GENERAL, 'Générale'), (VISIBILITY_RESTRICTED, 'Restreinte')]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phone_normalized = models.CharField('téléphone (E.164)', max_length=16, unique=True)
    first_name = models.CharField('prénom', max_length=100)
    last_name = models.CharField('nom', max_length=100)
    birth_date = models.DateField('date de naissance', null=True, blank=True)
    email = models.EmailField('e-mail', blank=True)
    phone_secondary = models.CharField('téléphone secondaire (E.164)', max_length=16, blank=True)
    consent_share_clients = models.BooleanField('consentement partage clients', null=True, blank=True)
    consent_marketing = models.BooleanField('consentement marketing', null=True, blank=True)
    opted_out_at = models.DateTimeField('opposition le', null=True, blank=True)
    origin_campaign = models.ForeignKey(
        CollectionCampaign, on_delete=models.PROTECT, null=True, blank=True, related_name='+',
    )
    # Valeur stockée et tenue à jour par le service, dérivée des fiches (A1, décision D9).
    # Par défaut « restreinte » : refus par défaut tant que le service ne l'a pas calculée.
    visibility = models.CharField(max_length=10, choices=VISIBILITIES, default=VISIBILITY_RESTRICTED)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['last_name', 'first_name']
        verbose_name = 'adhérent'
        constraints = [
            models.CheckConstraint(
                condition=Q(phone_normalized__regex=E164_REGEX), name='collecte_member_phone_e164',
            ),
            models.CheckConstraint(
                condition=Q(phone_secondary='') | Q(phone_secondary__regex=E164_REGEX),
                name='collecte_member_phone_secondary_e164',
            ),
        ]
        indexes = [models.Index(fields=['visibility'])]

    def __str__(self):
        return f'{self.first_name} {self.last_name}'


class Record(models.Model):
    """Fiche : un formulaire rempli pour un adhérent. Une seule par couple (adhérent,
    formulaire) (R2). Une fiche rattachée ou intégrée porte sa provenance (R22)."""

    ORIGIN_DIRECT = 'direct'
    ORIGIN_ATTACHMENT = 'attachment'
    ORIGIN_INTEGRATION = 'integration'
    ORIGINS = [
        (ORIGIN_DIRECT, 'Saisie directe'),
        (ORIGIN_ATTACHMENT, 'Rattachement'),
        (ORIGIN_INTEGRATION, 'Intégration'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    member = models.ForeignKey(Member, on_delete=models.PROTECT, related_name='records')
    form = models.ForeignKey(Form, on_delete=models.PROTECT, related_name='records')
    form_version = models.ForeignKey(FormVersion, on_delete=models.PROTECT, related_name='records')
    answers = models.JSONField('réponses', default=dict)
    origin = models.CharField('origine', max_length=12, choices=ORIGINS, default=ORIGIN_DIRECT)
    source_record = models.ForeignKey(
        'self', on_delete=models.PROTECT, null=True, blank=True, related_name='copies',
    )
    operation = models.ForeignKey(
        'bulkops.BulkOperation', on_delete=models.PROTECT, null=True, blank=True, related_name='records',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'fiche'
        constraints = [
            models.UniqueConstraint(fields=['member', 'form'], name='collecte_one_record_per_member_and_form'),
            # Provenance obligatoire hors saisie directe (R22).
            models.CheckConstraint(
                condition=Q(origin='direct', source_record__isnull=True, operation__isnull=True)
                | (~Q(origin='direct') & Q(source_record__isnull=False, operation__isnull=False)),
                name='collecte_record_provenance',
            ),
        ]

    def __str__(self):
        return f'{self.member} · {self.form}'

    def clean(self):
        if self.form_version_id and self.form_id and self.form_version.form_id != self.form_id:
            raise ValidationError({'form_version': 'La version doit appartenir au formulaire de la fiche.'})
