from celery import Celery
from core.config import settings

celery_app = Celery(
    "jenkins_sim",
    broker=settings.REDIS_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["tasks.scheduler", "tasks.workers"]
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)

celery_app.conf.beat_schedule = {
<<<<<<< HEAD
    'simulate-job-arrival': {
        'task': 'tasks.scheduler.simulate_job_arrival',
        'schedule': 10.0, # Run every 10 seconds
    },
    'assign-jobs': {
        'task': 'tasks.scheduler.assign_jobs_to_workers',
        'schedule': 5.0, # Run every 5 seconds
=======
    'simulate-git-pushes': {
        'task': 'tasks.scheduler.simulate_git_pushes',
        'schedule': 10.0, # Simulate git pushes every 10 seconds
    },
    'assign-jobs-by-priority': {
        'task': 'tasks.scheduler.assign_jobs_to_workers',
        'schedule': 5.0, # Dequeue by priority every 5 seconds
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
    }
}
