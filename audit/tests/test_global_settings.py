"""Paramètres globaux : écriture par le superadmin seul, chaque modification auditée (lot L1)."""
import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from audit.models import AuditLog, GlobalSettings
from audit.services import update_global_settings
from impactData.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def superadmin():
    return UserFactory(is_superuser=True, is_staff=True, role='admin')


def test_singleton_row_exists_with_defaults():
    settings_obj = GlobalSettings.load()
    assert settings_obj.pk == 1
    assert settings_obj.default_country == 'GN'
    assert settings_obj.require_explicit_consent is True
    assert settings_obj.solicitation_cap_enabled is False


def test_superadmin_update_is_audited_with_changed_fields_only(superadmin):
    update_global_settings(superadmin, {'default_country': 'SN', 'session_duration_minutes': 480})
    assert GlobalSettings.load().default_country == 'SN'
    entry = AuditLog.objects.get(action='global_settings.update')
    assert entry.actor_id == str(superadmin.pk)
    assert entry.before == {'default_country': 'GN'}
    assert entry.after == {'default_country': 'SN'}


def test_no_audit_entry_when_nothing_changes(superadmin):
    update_global_settings(superadmin, {'default_country': 'GN'})
    assert not AuditLog.objects.exists()


@pytest.mark.parametrize('kwargs', [
    {'role': 'admin'},
    {'role': 'superviseur'},
    {'role': 'agent'},
    {'role': 'admin', 'is_superuser': True, 'is_active': False},
])
def test_only_superadmin_can_update(kwargs):
    user = UserFactory(**kwargs)
    with pytest.raises(PermissionDenied):
        update_global_settings(user, {'default_country': 'SN'})
    assert GlobalSettings.load().default_country == 'GN'
    assert not AuditLog.objects.exists()


def test_invalid_values_are_rejected_without_audit(superadmin):
    with pytest.raises(ValidationError):
        update_global_settings(superadmin, {'solicitation_cap_enabled': True})
    with pytest.raises(ValidationError):
        update_global_settings(superadmin, {'default_country': 'guinee'})
    with pytest.raises(ValidationError):
        update_global_settings(superadmin, {'unknown_field': 1})
    assert GlobalSettings.load().solicitation_cap_enabled is False
    assert not AuditLog.objects.exists()
