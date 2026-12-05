"""Application Celery d'ImpactData (décision D3).

Lancer un worker : celery -A impactData worker -l info
Lancer le planificateur : celery -A impactData beat -l info
"""
import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'impactData.settings')

app = Celery('impactData')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

PROGRESS = 'PROGRESS'


def report_progress(task, current, total, **extra):
    """Publie l'avancement d'une tâche, lisible avec AsyncResult(task_id).info.

    Convention commune à toutes les tâches longues (opérations de masse,
    rapports, constitution des bases) : {'current', 'total', 'percent', ...}.
    """
    percent = int(current * 100 / total) if total else 100
    task.update_state(
        state=PROGRESS,
        meta={'current': current, 'total': total, 'percent': percent, **extra},
    )


@app.task(bind=True, name='impactData.demo_progress')
def demo_progress(self, total=5):
    """Tâche de démonstration : compte jusqu'à `total` en publiant sa progression."""
    for current in range(1, total + 1):
        report_progress(self, current, total)
    return {'processed': total}
