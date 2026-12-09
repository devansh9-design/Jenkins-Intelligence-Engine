from typing import Any, Dict

from celery import Celery
from core.config import settings

celery_app = Celery(
    "jenkins_sim",
    broker=settings.REDIS_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["tasks.scheduler", "tasks.workers", "tasks.ci_runs"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)


def build_beat_schedule(simulation_mode: bool) -> Dict[str, Dict[str, Any]]:
    """Periodic tasks for Celery beat.

    The scheduler tick always runs, so jobs that do arrive (for example from a
    real push webhook) are still assigned. Fake pushes are only generated when
    SIMULATION_MODE is on.
    """
    schedule: Dict[str, Dict[str, Any]] = {
        'assign-jobs-by-priority': {
            'task': 'tasks.scheduler.assign_jobs_to_workers',
            'schedule': 5.0, # Dequeue by priority every 5 seconds
        }
    }
    if simulation_mode:
        schedule['simulate-git-pushes'] = {
            'task': 'tasks.scheduler.simulate_git_pushes',
            'schedule': 10.0, # Simulate git pushes every 10 seconds
        }
    return schedule


celery_app.conf.beat_schedule = build_beat_schedule(settings.SIMULATION_MODE)
