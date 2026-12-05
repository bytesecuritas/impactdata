"""Tests du socle v2 (lot L0) : base de données, migrations, Celery."""
from io import StringIO
from unittest import mock

import pytest
from django.core.management import call_command
from django.db import connection

from impactData.celery import PROGRESS, demo_progress, report_progress

from .factories import UserFactory


def test_database_is_postgresql():
    """Décision D2 : PostgreSQL partout, y compris en test et en CI."""
    assert connection.vendor == 'postgresql'


@pytest.mark.django_db
def test_no_missing_migrations():
    """Tout changement de modèle doit être accompagné de sa migration."""
    call_command('makemigrations', '--check', '--dry-run', stdout=StringIO())


@pytest.mark.django_db
def test_user_factory_creates_user_without_email():
    user = UserFactory()
    assert user.pk is not None
    assert user.check_password('Motdepasse-de-test-1')


def test_report_progress_publishes_percent():
    task = mock.Mock()
    report_progress(task, 2, 8, step='copie')
    task.update_state.assert_called_once_with(
        state=PROGRESS,
        meta={'current': 2, 'total': 8, 'percent': 25, 'step': 'copie'},
    )


def test_report_progress_handles_empty_job():
    task = mock.Mock()
    report_progress(task, 0, 0)
    assert task.update_state.call_args.kwargs['meta']['percent'] == 100


def test_demo_progress_reports_each_step():
    with mock.patch.object(demo_progress, 'update_state') as update_state:
        result = demo_progress.apply(kwargs={'total': 3})
    assert result.get() == {'processed': 3}
    assert [c.kwargs['meta']['current'] for c in update_state.call_args_list] == [1, 2, 3]


@pytest.mark.celery_worker
def test_demo_progress_runs_on_real_worker(celery_app_with_worker):
    """Bout en bout : la tâche passe par Redis et un vrai worker."""
    result = demo_progress.delay(total=4)
    assert result.get(timeout=20) == {'processed': 4}
    assert result.successful()
