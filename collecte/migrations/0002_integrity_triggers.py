"""Règles d'intégrité qu'une contrainte CHECK ne peut pas exprimer, appliquées en base.

- R4 : la campagne par défaut ne peut être ni supprimée, ni changer de type
  (sinon on la contournerait en la passant en « locale » avant de la supprimer).
- R5 : une version de formulaire publiée (published_at renseigné) est immuable et indélébile.
- Une fiche référence une version de son propre formulaire.
"""
from django.db import migrations

SQL = """
CREATE OR REPLACE FUNCTION collecte_protect_default_campaign() RETURNS trigger AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'La campagne par défaut ne peut pas être supprimée (R4)'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    IF NEW.type <> 'default' THEN
        RAISE EXCEPTION 'La campagne par défaut ne peut pas changer de type (R4)'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER collecte_default_campaign_protected
    BEFORE UPDATE OR DELETE ON collecte_collectioncampaign
    FOR EACH ROW WHEN (OLD.type = 'default')
    EXECUTE FUNCTION collecte_protect_default_campaign();

CREATE OR REPLACE FUNCTION collecte_protect_published_version() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Une version de formulaire publiée est immuable (R5) : % interdit', TG_OP
        USING ERRCODE = 'integrity_constraint_violation';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER collecte_published_version_immutable
    BEFORE UPDATE OR DELETE ON collecte_formversion
    FOR EACH ROW WHEN (OLD.published_at IS NOT NULL)
    EXECUTE FUNCTION collecte_protect_published_version();

CREATE OR REPLACE FUNCTION collecte_check_record_version() RETURNS trigger AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM collecte_formversion v WHERE v.id = NEW.form_version_id AND v.form_id = NEW.form_id
    ) THEN
        RAISE EXCEPTION 'La version de la fiche doit appartenir à son formulaire'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER collecte_record_version_matches_form
    BEFORE INSERT OR UPDATE OF form_id, form_version_id ON collecte_record
    FOR EACH ROW EXECUTE FUNCTION collecte_check_record_version();
"""

REVERSE_SQL = """
DROP TRIGGER IF EXISTS collecte_record_version_matches_form ON collecte_record;
DROP FUNCTION IF EXISTS collecte_check_record_version();
DROP TRIGGER IF EXISTS collecte_published_version_immutable ON collecte_formversion;
DROP FUNCTION IF EXISTS collecte_protect_published_version();
DROP TRIGGER IF EXISTS collecte_default_campaign_protected ON collecte_collectioncampaign;
DROP FUNCTION IF EXISTS collecte_protect_default_campaign();
"""


class Migration(migrations.Migration):
    dependencies = [('collecte', '0001_initial')]

    operations = [migrations.RunSQL(SQL, REVERSE_SQL)]
