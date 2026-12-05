"""Accès aux écrans : refus par défaut, testé pour chaque rôle (lot L1)."""
import pytest
from django.urls import reverse

from audit.models import AuditLog, GlobalSettings
from audit.services import record
from impactData.tests.factories import DEFAULT_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db

LOG_URL = reverse('audit:log_list')
PARAMS_URL = reverse('audit:global_params')

ROLES = {
    'superadmin': {'is_superuser': True, 'is_staff': True, 'role': 'admin'},
    'admin': {'role': 'admin'},
    'superviseur': {'role': 'superviseur'},
    'agent': {'role': 'agent'},
}


def login(client, role):
    user = UserFactory(**ROLES[role])
    assert client.login(email=user.email, password=DEFAULT_PASSWORD)
    return user


@pytest.mark.parametrize('url', [LOG_URL, PARAMS_URL])
def test_anonymous_is_redirected_to_login(client, url):
    response = client.get(url)
    assert response.status_code == 302
    assert response.url.startswith(reverse('core:login'))


@pytest.mark.parametrize('role,expected', [
    ('superadmin', 200), ('admin', 200), ('superviseur', 403), ('agent', 403),
])
def test_audit_log_access(client, role, expected):
    login(client, role)
    record('a.one')
    assert client.get(LOG_URL).status_code == expected


def test_audit_log_filters(client):
    login(client, 'admin')
    record('global_settings.update')
    record('member.update')
    response = client.get(LOG_URL, {'action': 'member'})
    assert [e.action for e in response.context['page']] == ['member.update']


@pytest.mark.parametrize('role,expected', [
    ('superadmin', 200), ('admin', 403), ('superviseur', 403), ('agent', 403),
])
def test_global_params_read_access(client, role, expected):
    login(client, role)
    assert client.get(PARAMS_URL).status_code == expected


def _form_data(**overrides):
    data = {
        'require_explicit_consent': 'on',
        'default_country': 'GN',
        'internal_domain': '',
        'portal_domain': '',
        'session_duration_minutes': '480',
        'solicitation_cap': '',
        'solicitation_cap_period_days': '',
    }
    data.update(overrides)
    return data


def test_admin_cannot_post_global_params(client):
    login(client, 'admin')
    response = client.post(PARAMS_URL, _form_data(default_country='SN'))
    assert response.status_code == 403
    assert GlobalSettings.load().default_country == 'GN'
    assert not AuditLog.objects.exists()


def test_superadmin_can_post_global_params(client):
    user = login(client, 'superadmin')
    response = client.post(PARAMS_URL, _form_data(default_country='SN'), REMOTE_ADDR='10.1.2.3')
    assert response.status_code == 302
    assert GlobalSettings.load().default_country == 'SN'
    entry = AuditLog.objects.get()
    assert entry.actor_id == str(user.pk)
    assert entry.ip_address == '10.1.2.3'


def test_superadmin_invalid_post_shows_errors(client):
    login(client, 'superadmin')
    response = client.post(PARAMS_URL, _form_data(solicitation_cap_enabled='on'))
    assert response.status_code == 200
    assert response.context['form'].errors
    assert not AuditLog.objects.exists()
