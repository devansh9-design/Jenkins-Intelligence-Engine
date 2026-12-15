from core.celery_app import celery_app
from services.ci_analysis import analyse_ci_run
from services.github_actions import GitHubActionsClient
from tasks.database import worker_session
from tasks.scheduler import run_async


@celery_app.task
def analyse_ci_run_task(ci_run_id: int) -> str:
    """Fetch and analyse the logs of a failed workflow run stored by the webhook."""

    async def _analyse() -> str:
        async with worker_session() as db, GitHubActionsClient() as gh:
            run = await analyse_ci_run(db, ci_run_id, gh)
            return run.status if run else "skipped"

    return run_async(_analyse())
