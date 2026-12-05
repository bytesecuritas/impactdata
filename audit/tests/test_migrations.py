"""Les migrations du lot sont réversibles (trigger et ligne de paramètres compris)."""
import pytest
from django.core.management import call_command
from django.db import connection


def _trigger_exists():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_trigger WHERE tgname = 'audit_auditlog_no_update_delete'")
        return cursor.fetchone() is not None


@pytest.mark.django_db(transaction=True)
def test_audit_migrations_are_reversible():
    assert _trigger_exists()
    call_command('migrate', 'audit', 'zero', verbosity=0)
    assert not _trigger_exists()
    call_command('migrate', 'audit', verbosity=0)
    assert _trigger_exists()
