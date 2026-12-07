import factory
from django.utils import timezone

from bulkops.models import BulkOperation
from collecte.models import Client, CollectionCampaign, Form, FormVersion, Member, Record
from impactData.tests.factories import UserFactory

SAMPLE_SCHEMA = [
    {'key': 'profession', 'label': 'Profession', 'type': 'text', 'required': True, 'exploitable': True},
    {'key': 'zone', 'label': 'Zone', 'type': 'select', 'options': ['Conakry', 'Kindia', 'Labé']},
    {
        'key': 'competences', 'label': 'Compétences', 'type': 'repeatable', 'required': True, 'min_items': 1,
        'fields': [
            {'key': 'intitule', 'label': 'Intitulé', 'type': 'text', 'required': True},
            {'key': 'niveau', 'label': 'Niveau', 'type': 'radio', 'options': ['Débutant', 'Confirmé', 'Expert']},
            {'key': 'annees', 'label': "Années d'expérience", 'type': 'number', 'validation': {'min': 0}},
        ],
    },
]


class ClientFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Client

    name = factory.Sequence(lambda n: f'Client {n}')
    contract_type = Client.CONTRACT_COLLECTE


class CampaignFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CollectionCampaign

    name = factory.Sequence(lambda n: f'Campagne {n}')
    type = CollectionCampaign.TYPE_LOCAL


class ClientCampaignFactory(CampaignFactory):
    type = CollectionCampaign.TYPE_CLIENT
    client = factory.SubFactory(ClientFactory)


class FormFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Form

    campaign = factory.SubFactory(CampaignFactory)


class FormVersionFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FormVersion

    form = factory.SubFactory(FormFactory)
    number = 1
    schema = factory.LazyFunction(lambda: [dict(f) for f in SAMPLE_SCHEMA])


class PublishedFormVersionFactory(FormVersionFactory):
    published_at = factory.LazyFunction(timezone.now)


class MemberFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Member

    phone_normalized = factory.Sequence(lambda n: f'+224620{n:06d}')
    first_name = factory.Faker('first_name', locale='fr_FR')
    last_name = factory.Faker('last_name', locale='fr_FR')


class RecordFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Record

    member = factory.SubFactory(MemberFactory)
    form_version = factory.SubFactory(PublishedFormVersionFactory)
    form = factory.SelfAttribute('form_version.form')
    answers = factory.LazyFunction(lambda: {'profession': 'Maçon', 'competences': [{'intitule': 'Maçonnerie'}]})


class BulkOperationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = BulkOperation

    type = BulkOperation.TYPE_ATTACHMENT
    target_campaign = factory.SubFactory(CampaignFactory)
    created_by = factory.SubFactory(UserFactory)
