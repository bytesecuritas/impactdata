"""Factories partagées par les tests (factory_boy)."""
import factory
from django.contrib.auth import get_user_model

DEFAULT_PASSWORD = 'Motdepasse-de-test-1'


class UserFactory(factory.django.DjangoModelFactory):
    """Utilisateur interne v1 (core.User). Le mot de passe est fixé pour ne déclencher aucun e-mail."""

    class Meta:
        model = get_user_model()
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f'user{n}@example.test')
    matricule = factory.Sequence(lambda n: f'M{n:05d}')
    first_name = factory.Faker('first_name', locale='fr_FR')
    last_name = factory.Faker('last_name', locale='fr_FR')
    profession = 'Testeur'
    telephone = factory.Sequence(lambda n: f'6{n:08d}')
    role = 'agent'

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        password = kwargs.pop('password', DEFAULT_PASSWORD)
        return model_class.objects.create_user(*args, password=password, **kwargs)
