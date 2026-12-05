"""Configuration pytest commune."""
import pytest


def pytest_configure(config):
    config.addinivalue_line('markers', 'celery_worker: démarre un worker Celery réel (nécessite Redis)')


@pytest.fixture
def celery_app_with_worker():
    """Démarre un worker Celery dans le processus de test, branché sur le Redis configuré."""
    from celery.contrib.testing.worker import start_worker

    from impactData.celery import app

    with start_worker(app, perform_ping_check=False, pool='solo', loglevel='WARNING'):
        yield app


@pytest.fixture(autouse=True)
def _fast_password_hasher(settings):
    """Hachage rapide en test uniquement : PBKDF2 coûte plusieurs secondes par utilisateur créé."""
    settings.PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
