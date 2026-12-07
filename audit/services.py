"""Point d'entrée unique pour écrire dans le journal d'audit et modifier les paramètres globaux."""
import hashlib
import json
from dataclasses import dataclass

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, transaction
from django.utils import timezone

from accounts.roles import is_superadmin

from .models import GENESIS_HASH, AuditLog, GlobalSettings

# Clé du verrou consultatif PostgreSQL qui sérialise l'écriture de la chaîne de hash.
_CHAIN_LOCK_KEY = 0x1A0D17


def _normalize(value):
    """Convertit en types JSON purs (dates, Decimal, UUID → str), comme ils seront relus de la base."""
    if value is None:
        return None
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def _actor_fields(actor):
    if actor is None:
        return AuditLog.ACTOR_SYSTEM, '', 'système'
    identity = getattr(actor, 'audit_identity', None)
    if identity is not None:  # comptes du portail (L8) : (type, id, libellé)
        return identity
    if not getattr(actor, 'is_authenticated', False):
        return AuditLog.ACTOR_ANONYMOUS, '', 'anonyme'
    return AuditLog.ACTOR_STAFF, str(actor.pk), getattr(actor, 'email', '') or str(actor)


def _target_fields(target):
    if target is None:
        return '', '', ''
    if isinstance(target, tuple):
        target_type, target_id, *label = target
        return target_type, str(target_id), (label[0] if label else '')
    meta = target._meta
    return f'{meta.app_label}.{meta.model_name}', str(target.pk), str(target)[:255]


def _client_ip(request):
    # REMOTE_ADDR uniquement, comme core/uploads.py : X-Forwarded-For est falsifiable.
    return request.META.get('REMOTE_ADDR') if request is not None else None


def compute_hash(entry):
    """Hash SHA-256 d'une entrée, chaîné au hash précédent. L'id n'en fait pas partie :
    il n'est connu qu'après l'insertion ; l'ordre est garanti par prev_hash."""
    payload = {
        'created_at': entry.created_at.isoformat(),
        'actor_type': entry.actor_type,
        'actor_id': entry.actor_id,
        'actor_label': entry.actor_label,
        'action': entry.action,
        'target_type': entry.target_type,
        'target_id': entry.target_id,
        'target_label': entry.target_label,
        'before': entry.before,
        'after': entry.after,
        'metadata': entry.metadata,
        'ip_address': entry.ip_address,
        'prev_hash': entry.prev_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def record(action, *, actor=None, target=None, before=None, after=None, request=None, metadata=None):
    """Ajoute une entrée au journal d'audit.

    action : code stable « domaine.verbe », ex. 'global_settings.update'.
    actor : utilisateur (None = système). target : instance de modèle ou tuple (type, id[, libellé]).
    before/after : état avant/après, idéalement limité aux champs modifiés.

    À appeler dans la même transaction que l'écriture auditée : si elle est annulée,
    l'entrée l'est aussi.
    """
    actor_type, actor_id, actor_label = _actor_fields(actor)
    target_type, target_id, target_label = _target_fields(target)
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(%s)', [_CHAIN_LOCK_KEY])
        prev_hash = AuditLog.objects.order_by('-id').values_list('hash', flat=True).first() or GENESIS_HASH
        entry = AuditLog(
            created_at=timezone.now(),
            actor_type=actor_type,
            actor_id=actor_id,
            actor_label=actor_label[:255],
            action=action,
            target_type=target_type,
            target_id=target_id,
            target_label=target_label[:255],
            before=_normalize(before),
            after=_normalize(after),
            metadata=_normalize(metadata) or {},
            ip_address=_client_ip(request),
            prev_hash=prev_hash,
        )
        entry.hash = compute_hash(entry)
        entry.save()
    return entry


@dataclass
class ChainReport:
    checked: int
    first_broken_id: int | None = None
    reason: str = ''

    @property
    def ok(self):
        return self.first_broken_id is None


def verify_chain():
    """Recalcule toute la chaîne. Détecte une entrée modifiée, supprimée ou insérée hors service."""
    expected_prev = GENESIS_HASH
    checked = 0
    for entry in AuditLog.objects.order_by('id').iterator(chunk_size=2000):
        checked += 1
        if entry.prev_hash != expected_prev:
            return ChainReport(checked, entry.id, 'lien rompu (entrée précédente supprimée ou modifiée)')
        if compute_hash(entry) != entry.hash:
            return ChainReport(checked, entry.id, 'contenu modifié')
        expected_prev = entry.hash
    return ChainReport(checked)


def snapshot(instance, fields):
    return _normalize({name: getattr(instance, name) for name in fields})


GLOBAL_SETTINGS_FIELDS = [
    'require_explicit_consent',
    'default_country',
    'internal_domain',
    'portal_domain',
    'session_duration_minutes',
    'solicitation_cap_enabled',
    'solicitation_cap',
    'solicitation_cap_period_days',
]


def update_global_settings(user, changes, request=None):
    """Modifie les paramètres globaux. Réservé au superadmin ; chaque modification est auditée
    avec l'état avant/après des seuls champs modifiés. Renvoie les paramètres à jour."""
    if not is_superadmin(user):
        raise PermissionDenied('Seul le superadmin peut modifier les paramètres globaux.')
    unknown = set(changes) - set(GLOBAL_SETTINGS_FIELDS)
    if unknown:
        raise ValidationError(f'Champs inconnus : {", ".join(sorted(unknown))}')
    with transaction.atomic():
        GlobalSettings.load()
        settings_obj = GlobalSettings.objects.select_for_update().get(pk=GlobalSettings.SINGLETON_PK)
        before = snapshot(settings_obj, GLOBAL_SETTINGS_FIELDS)
        for name, value in changes.items():
            setattr(settings_obj, name, value)
        settings_obj.full_clean()
        after = snapshot(settings_obj, GLOBAL_SETTINGS_FIELDS)
        changed = [name for name in GLOBAL_SETTINGS_FIELDS if before[name] != after[name]]
        if changed:
            settings_obj.save()
            record(
                'global_settings.update',
                actor=user,
                target=settings_obj,
                before={name: before[name] for name in changed},
                after={name: after[name] for name in changed},
                request=request,
            )
    return settings_obj
