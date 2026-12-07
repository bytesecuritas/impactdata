"""Contraintes du schéma de collecte, vérifiées en base et pas seulement en Python (lot L3)."""
from contextlib import contextmanager

import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.utils import timezone

from bulkops.models import BulkOperation, FieldMapping
from collecte.models import (
    CollectionCampaign,
    Form,
    FormVersion,
    Member,
    ProtectedObjectError,
    Record,
)
from impactData.tests.factories import UserFactory

from .factories import (
    BulkOperationFactory,
    CampaignFactory,
    ClientCampaignFactory,
    ClientFactory,
    FormFactory,
    FormVersionFactory,
    MemberFactory,
    PublishedFormVersionFactory,
    RecordFactory,
)

pytestmark = pytest.mark.django_db


@contextmanager
def rejected_by_db(exc=DatabaseError, match=None):
    """La base doit refuser l'écriture ; le savepoint garde la transaction de test utilisable."""
    with pytest.raises(exc, match=match), transaction.atomic():
        yield


def _sql(statement, params=()):
    with connection.cursor() as cursor:
        cursor.execute(statement, params)


# --- Member (R1) -------------------------------------------------------------------------

def test_phone_is_unique():
    MemberFactory(phone_normalized='+224620000001')
    with rejected_by_db(IntegrityError):
        MemberFactory(phone_normalized='+224620000001')


@pytest.mark.parametrize('phone', ['620000001', '+0620000001', '+224 620000001', ''])
def test_phone_must_be_e164_in_db(phone):
    with rejected_by_db(IntegrityError, match='collecte_member_phone_e164'):
        MemberFactory(phone_normalized=phone)


def test_new_member_is_restricted_until_computed():
    """Refus par défaut : la visibilité générale est attribuée explicitement par le service (A1)."""
    assert MemberFactory().visibility == Member.VISIBILITY_RESTRICTED
    assert MemberFactory().consent_marketing is None


# --- Campagne par défaut (R4) ------------------------------------------------------------

@pytest.fixture
def default_campaign():
    return CampaignFactory(type=CollectionCampaign.TYPE_DEFAULT, name='Par défaut')


def test_only_one_default_campaign(default_campaign):
    with rejected_by_db(IntegrityError, match='collecte_single_default_campaign'):
        CampaignFactory(type=CollectionCampaign.TYPE_DEFAULT)


def test_default_campaign_cannot_be_archived(default_campaign):
    with rejected_by_db(IntegrityError, match='collecte_default_campaign_not_archived'):
        CollectionCampaign.objects.filter(pk=default_campaign.pk).update(status='archived')


def test_default_campaign_can_be_closed_and_reactivated(default_campaign):
    CollectionCampaign.objects.filter(pk=default_campaign.pk).update(status='closed')
    CollectionCampaign.objects.filter(pk=default_campaign.pk).update(status='active')


def test_default_campaign_cannot_be_deleted(default_campaign):
    with pytest.raises(ProtectedObjectError):
        default_campaign.delete()
    with rejected_by_db(match='ne peut pas être supprimée'):
        _sql('DELETE FROM collecte_collectioncampaign WHERE id = %s', [default_campaign.pk])
    with rejected_by_db(match='ne peut pas être supprimée'):
        CollectionCampaign.objects.filter(pk=default_campaign.pk).delete()


def test_default_campaign_cannot_change_type(default_campaign):
    with rejected_by_db(match='changer de type'):
        CollectionCampaign.objects.filter(pk=default_campaign.pk).update(type='local')


def test_other_campaigns_can_be_deleted():
    campaign = CampaignFactory()
    campaign.delete()
    assert not CollectionCampaign.objects.filter(pk=campaign.pk).exists()


# --- Campagnes clientes ------------------------------------------------------------------

def test_client_campaign_requires_client():
    with rejected_by_db(IntegrityError, match='collecte_campaign_client_iff_client_type'):
        CampaignFactory(type=CollectionCampaign.TYPE_CLIENT)


def test_local_campaign_cannot_have_client():
    with rejected_by_db(IntegrityError, match='collecte_campaign_client_iff_client_type'):
        CampaignFactory(client=ClientFactory())


def test_migration_policy_is_forbidden_by_default_and_only_open_for_clients():
    assert ClientCampaignFactory().migration_policy == CollectionCampaign.MIGRATION_FORBIDDEN
    ClientCampaignFactory(migration_policy=CollectionCampaign.MIGRATION_ALLOWED)
    with rejected_by_db(IntegrityError, match='collecte_migration_policy_only_for_client'):
        CampaignFactory(migration_policy=CollectionCampaign.MIGRATION_ALLOWED)


def test_branding_complete_requires_all_four_elements():
    campaign = ClientCampaignFactory(
        brand_display_name='Marque', brand_color_primary='#112233', brand_color_secondary='#FFFFFF',
    )
    assert not campaign.is_branding_complete
    campaign.brand_logo.name = 'branding/logo.png'
    assert campaign.is_branding_complete


def test_brand_colors_are_validated():
    campaign = ClientCampaignFactory.build(brand_color_primary='bleu')
    with pytest.raises(ValidationError, match='hexadécimale'):
        campaign.full_clean(exclude=['client'])


# --- Formulaires et versions (R5) --------------------------------------------------------

def test_one_form_per_campaign():
    form = FormFactory()
    with rejected_by_db(IntegrityError):
        Form.objects.create(campaign=form.campaign)


def test_version_numbers_are_unique_per_form():
    version = FormVersionFactory()
    with rejected_by_db(IntegrityError, match='collecte_unique_form_version_number'):
        FormVersionFactory(form=version.form, number=1)
    FormVersionFactory(form=version.form, number=2)


def test_version_schema_is_validated_by_clean():
    version = FormVersionFactory.build(schema=[{'key': 'X', 'label': '', 'type': 'text'}])
    with pytest.raises(ValidationError):
        version.full_clean(exclude=['form'])


def test_draft_version_is_editable_then_publishable():
    version = FormVersionFactory()
    version.schema = version.schema[:1]
    version.save()
    version.published_at = timezone.now()
    version.save()
    assert FormVersion.objects.get(pk=version.pk).is_published


def test_published_version_is_immutable_in_orm():
    version = PublishedFormVersionFactory()
    version.schema = []
    with pytest.raises(ProtectedObjectError):
        version.save()
    with pytest.raises(ProtectedObjectError):
        version.delete()


@pytest.mark.parametrize('statement', [
    "UPDATE collecte_formversion SET schema = '[]' WHERE id = %s",
    'UPDATE collecte_formversion SET published_at = NULL WHERE id = %s',
    'DELETE FROM collecte_formversion WHERE id = %s',
])
def test_published_version_is_immutable_in_db(statement):
    version = PublishedFormVersionFactory()
    with rejected_by_db(match='immuable'):
        _sql(statement, [version.pk])


def test_draft_version_can_be_deleted():
    version = FormVersionFactory()
    version.delete()
    assert not FormVersion.objects.filter(pk=version.pk).exists()


def test_latest_and_published_version_helpers():
    v1 = PublishedFormVersionFactory()
    v2 = FormVersionFactory(form=v1.form, number=2)
    assert v1.form.latest_version == v2
    assert v1.form.published_version == v1


# --- Fiches (R2, R22) --------------------------------------------------------------------

def test_one_record_per_member_and_form():
    record = RecordFactory()
    with rejected_by_db(IntegrityError, match='collecte_one_record_per_member_and_form'):
        RecordFactory(member=record.member, form_version=record.form_version)


def test_same_member_can_have_records_in_several_forms():
    member = MemberFactory()
    RecordFactory(member=member)
    RecordFactory(member=member)
    assert member.records.count() == 2


def test_record_version_must_belong_to_its_form():
    other_version = PublishedFormVersionFactory()
    record = RecordFactory.build(member=MemberFactory(), form_version=other_version, form=FormFactory())
    with pytest.raises(ValidationError):
        record.clean()
    with rejected_by_db(match='appartenir à son formulaire'):
        record.save()


def test_copied_record_requires_provenance():
    source = RecordFactory()
    version = PublishedFormVersionFactory()
    with rejected_by_db(IntegrityError, match='collecte_record_provenance'):
        RecordFactory(member=source.member, form_version=version, origin=Record.ORIGIN_ATTACHMENT)
    with rejected_by_db(IntegrityError, match='collecte_record_provenance'):
        RecordFactory(form_version=version, source_record=source)
    operation = BulkOperationFactory(target_campaign=version.form.campaign)
    copy = RecordFactory(
        member=source.member, form_version=version, origin=Record.ORIGIN_ATTACHMENT,
        source_record=source, operation=operation,
    )
    assert list(source.copies.all()) == [copy]


def test_member_with_records_cannot_be_deleted_by_accident():
    record = RecordFactory()
    with rejected_by_db(IntegrityError):
        record.member.delete()


# --- Opérations de masse (R23) -----------------------------------------------------------

def test_operation_cannot_be_validated_or_executed_without_validator():
    with rejected_by_db(IntegrityError, match='bulkops_validated_before_execution'):
        BulkOperationFactory(status=BulkOperation.STATUS_VALIDATED)
    with rejected_by_db(IntegrityError, match='bulkops_validated_before_execution'):
        BulkOperationFactory(status=BulkOperation.STATUS_EXECUTED, executed_at=timezone.now())


def test_executed_operation_has_execution_date():
    validator = UserFactory()
    with rejected_by_db(IntegrityError, match='bulkops_executed_has_date'):
        BulkOperationFactory(
            status=BulkOperation.STATUS_EXECUTED, validated_by=validator, validated_at=timezone.now(),
        )


def test_one_mapping_per_form_pair():
    source, target, user = FormFactory(), FormFactory(), UserFactory()
    FieldMapping.objects.create(source_form=source, target_form=target, created_by=user)
    with rejected_by_db(IntegrityError, match='bulkops_one_mapping_per_pair'):
        FieldMapping.objects.create(source_form=source, target_form=target, created_by=user)
    with rejected_by_db(IntegrityError, match='bulkops_mapping_distinct_forms'):
        FieldMapping.objects.create(source_form=source, target_form=source, created_by=user)
