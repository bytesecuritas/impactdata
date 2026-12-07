"""Les migrations du lot sont réversibles, triggers compris."""
import pytest
from django.core.management import call_command
from django.db import connection

TRIGGERS = {
    'collecte_default_campaign_protected',
    'collecte_published_version_immutable',
    'collecte_record_version_matches_form',
}


def _triggers():
    with connection.cursor() as cursor:
        cursor.execute("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'collecte_%%'")
        return {row[0] for row in cursor.fetchall()}


def _tables():
    return set(connection.introspection.table_names())


@pytest.mark.django_db(transaction=True)
def test_collecte_and_bulkops_migrations_are_reversible():
    assert _triggers() == TRIGGERS
    call_command('migrate', 'bulkops', 'zero', verbosity=0)
    call_command('migrate', 'collecte', 'zero', verbosity=0)
    assert not _triggers()
    assert not {t for t in _tables() if t.startswith(('collecte_', 'bulkops_'))}
    call_command('migrate', verbosity=0)
    assert _triggers() == TRIGGERS
