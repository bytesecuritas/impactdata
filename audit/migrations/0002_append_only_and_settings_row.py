"""Rend audit_auditlog append-only en base (R22) et crée la ligne unique des paramètres globaux.

Le trigger refuse UPDATE et DELETE pour tout rôle, y compris le superadmin applicatif.
TRUNCATE n'est pas bloqué (Django l'utilise pour vider les tables entre certains tests) :
en production, retirer ce droit au rôle applicatif, voir audit/README.md.
"""
from django.db import migrations

APPEND_ONLY_SQL = """
CREATE OR REPLACE FUNCTION audit_auditlog_append_only() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_auditlog est en ajout seul : % interdit', TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER audit_auditlog_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_auditlog
    FOR EACH ROW EXECUTE FUNCTION audit_auditlog_append_only();
"""

REVERSE_SQL = """
DROP TRIGGER IF EXISTS audit_auditlog_no_update_delete ON audit_auditlog;
DROP FUNCTION IF EXISTS audit_auditlog_append_only();
"""


def create_settings_row(apps, schema_editor):
    apps.get_model('audit', 'GlobalSettings').objects.get_or_create(pk=1)


def delete_settings_row(apps, schema_editor):
    apps.get_model('audit', 'GlobalSettings').objects.filter(pk=1).delete()


class Migration(migrations.Migration):
    dependencies = [('audit', '0001_initial')]

    operations = [
        migrations.RunSQL(APPEND_ONLY_SQL, REVERSE_SQL),
        migrations.RunPython(create_settings_row, delete_settings_row),
    ]
