"""Journal d'audit append-only et chaîne de hash (R22, lot L1)."""
from decimal import Decimal

import pytest
from django.db import DatabaseError, connection, transaction

from audit.models import GENESIS_HASH, AppendOnlyError, AuditLog
from audit.services import record, verify_chain
from impactData.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def _tamper(sql, params=()):
    """Simule une falsification directe en base, trigger désactivé (ce que le propriétaire de la
    table pourrait faire ; en production l'app n'en est pas propriétaire, voir audit/README.md)."""
    with connection.cursor() as cursor:
        cursor.execute('ALTER TABLE audit_auditlog DISABLE TRIGGER audit_auditlog_no_update_delete')
        cursor.execute(sql, params)
        cursor.execute('ALTER TABLE audit_auditlog ENABLE TRIGGER audit_auditlog_no_update_delete')


def test_record_stores_actor_target_and_states(rf):
    user = UserFactory(email='admin@example.test')
    request = rf.get('/', REMOTE_ADDR='10.0.0.7')
    entry = record('user.update', actor=user, target=user, before={'role': 'agent'},
                   after={'role': 'admin', 'amount': Decimal('12.50')}, request=request)
    entry.refresh_from_db()
    assert (entry.actor_type, entry.actor_id, entry.actor_label) == ('staff', str(user.pk), 'admin@example.test')
    assert (entry.target_type, entry.target_id) == ('core.user', str(user.pk))
    assert entry.after == {'role': 'admin', 'amount': '12.50'}
    assert entry.ip_address == '10.0.0.7'


def test_system_actor_and_tuple_target():
    entry = record('job.run', target=('bulkops.operation', 42, 'Opération 42'))
    assert (entry.actor_type, entry.actor_label) == ('system', 'système')
    assert (entry.target_type, entry.target_id, entry.target_label) == ('bulkops.operation', '42', 'Opération 42')


def test_entries_are_chained():
    first = record('a.one')
    second = record('a.two')
    assert first.prev_hash == GENESIS_HASH
    assert second.prev_hash == first.hash
    report = verify_chain()
    assert report.ok and report.checked == 2


def test_orm_cannot_modify_or_delete():
    entry = record('a.one')
    entry.action = 'a.changed'
    with pytest.raises(AppendOnlyError):
        entry.save()
    with pytest.raises(AppendOnlyError):
        entry.delete()
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.filter(pk=entry.pk).update(action='a.changed')
    with pytest.raises(AppendOnlyError):
        AuditLog.objects.all().delete()


@pytest.mark.parametrize('sql', [
    "UPDATE audit_auditlog SET action = 'falsifié'",
    'DELETE FROM audit_auditlog',
])
def test_database_rejects_direct_update_and_delete(sql):
    record('a.one')
    with pytest.raises(DatabaseError, match='ajout seul'):
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(sql)
    assert AuditLog.objects.filter(action='a.one').count() == 1


def test_verify_detects_modified_content():
    record('a.one')
    middle = record('a.two', after={'montant': 10})
    record('a.three')
    _tamper("UPDATE audit_auditlog SET after = '{\"montant\": 1000}' WHERE id = %s", [middle.id])
    report = verify_chain()
    assert not report.ok
    assert report.first_broken_id == middle.id
    assert report.reason == 'contenu modifié'


def test_verify_detects_deleted_entry():
    record('a.one')
    middle = record('a.two')
    last = record('a.three')
    _tamper('DELETE FROM audit_auditlog WHERE id = %s', [middle.id])
    report = verify_chain()
    assert report.first_broken_id == last.id
    assert 'lien rompu' in report.reason


def test_record_rolls_back_with_caller_transaction():
    with pytest.raises(RuntimeError), transaction.atomic():
        record('a.one')
        raise RuntimeError
    assert not AuditLog.objects.exists()


def test_audit_verify_command(capsys):
    from django.core.management import CommandError, call_command

    entry = record('a.one')
    call_command('audit_verify')
    assert 'Chaîne intègre : 1' in capsys.readouterr().out
    _tamper("UPDATE audit_auditlog SET action = 'x' WHERE id = %s", [entry.id])
    with pytest.raises(CommandError, match=f'#{entry.id}'):
        call_command('audit_verify')
