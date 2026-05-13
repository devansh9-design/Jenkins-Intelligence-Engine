from core.celery_app import celery_app
from models.database import SessionLocal
from models.domain import JobRecord, WorkerNode
<<<<<<< HEAD
from sqlalchemy.future import select
import random
import asyncio

# Hardcoded dummy logs for simulation
=======
from services.priority import PriorityCalculator, REPO_CONFIG
from sqlalchemy.future import select
from sqlalchemy import func, and_
import random
import asyncio
import hashlib
import time

# Hardcoded dummy logs for simulation (used by workers.py)
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
dummy_logs = [
    "ModuleNotFoundError: No module named 'django'",
    "AssertionError: expected 5 but got 4\n    assert 5 == 4",
    "SyntaxError: invalid syntax\n    def foo()",
    "make: *** [all] Error 2\nbuild failed"
]

def run_async(coro):
<<<<<<< HEAD
    # A simple helper to run async code in a synchronous celery task
    loop = asyncio.get_event_loop()
    return loop.run_until_complete(coro)

@celery_app.task
def simulate_job_arrival():
    """Simulates new jobs arriving into the queue randomly."""
    async def _add_job():
        if random.random() > 0.5: # 50% chance to create a job
            async with SessionLocal() as db:
                languages = ["python", "javascript", "go", "java"]
                new_job = JobRecord(
                    job_name=f"job-{random.randint(1000, 9999)}",
                    language=random.choice(languages),
                    status="queued",
                    stage="pending"
                )
                db.add(new_job)
                await db.commit()
    run_async(_add_job())

@celery_app.task
def assign_jobs_to_workers():
    """Finds queued jobs and assigns them to idle workers."""
    async def _assign():
        async with SessionLocal() as db:
            # Get queued jobs
            result = await db.execute(select(JobRecord).where(JobRecord.status == "queued"))
            queued_jobs = result.scalars().all()
            
            # Get idle workers
            result_workers = await db.execute(select(WorkerNode).where(WorkerNode.status == "idle"))
            idle_workers = result_workers.scalars().all()
            
            for job in queued_jobs:
                if not idle_workers:
                    break
                # Simple matching: just pick the first idle worker
                worker = idle_workers.pop(0)
                
                job.status = "in_progress"
                job.worker_id = worker.id
                job.stage = "checkout"
                
=======
    """A simple helper to run async code in a synchronous celery task."""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


async def _get_failure_streak(db, repo_name: str, branch: str) -> int:
    """Count how many consecutive recent failures occurred for a repo+branch.

    Looks at the last 5 completed jobs for this repo+branch combination
    and counts how many are 'failed' from the most recent backwards.
    """
    result = await db.execute(
        select(JobRecord.status)
        .where(
            and_(
                JobRecord.repo_name == repo_name,
                JobRecord.branch == branch,
                JobRecord.status.in_(["success", "failed"]),
            )
        )
        .order_by(JobRecord.id.desc())
        .limit(5)
    )
    recent_statuses = result.scalars().all()

    streak = 0
    for status in recent_statuses:
        if status == "failed":
            streak += 1
        else:
            break
    return streak


def _generate_commit_hash() -> str:
    """Generate a realistic-looking short commit hash."""
    seed = f"{time.time()}-{random.randint(0, 99999)}"
    return hashlib.sha1(seed.encode()).hexdigest()[:7]


@celery_app.task
def simulate_git_pushes():
    """Simulates git pushes arriving from multiple repos and branches.

    Each invocation has a 60% chance to generate a push. The push is made
    to a randomly selected repo + branch from the REPO_CONFIG, with a
    random number of files changed. Priority is calculated deterministically
    based on branch type, repo criticality, change size, and failure history.
    """
    async def _push():
        if random.random() > 0.4:  # 60% chance to create a push
            async with SessionLocal() as db:
                # Pick a random repo and branch
                repo_name = random.choice(list(REPO_CONFIG.keys()))
                repo_info = REPO_CONFIG[repo_name]
                branch = random.choice(repo_info["branches"])
                language = repo_info["language"]

                # Simulate push metadata
                files_changed = random.randint(1, 80)
                commit_hash = _generate_commit_hash()

                # Calculate failure streak for this repo+branch
                failure_streak = await _get_failure_streak(db, repo_name, branch)

                # Calculate deterministic priority
                priority = PriorityCalculator.calculate(
                    repo_name=repo_name,
                    branch=branch,
                    files_changed=files_changed,
                    consecutive_failures=failure_streak,
                )

                # Create the job with full metadata
                job_name = f"{repo_name}/{branch}@{commit_hash}"
                new_job = JobRecord(
                    job_name=job_name,
                    language=language,
                    status="queued",
                    stage="pending",
                    priority=priority,
                    repo_name=repo_name,
                    branch=branch,
                    commit_hash=commit_hash,
                    files_changed=files_changed,
                )
                db.add(new_job)
                await db.commit()

    run_async(_push())


@celery_app.task
def assign_jobs_to_workers():
    """Dequeues jobs from the priority queue and assigns them to workers.

    Jobs are sorted by priority DESC (highest first), then by created_at ASC
    (earliest arrival wins ties). Workers are matched by language specialization
    when possible — if no specialist is idle, any idle worker is used.
    """
    async def _assign():
        async with SessionLocal() as db:
            # Get queued jobs sorted by PRIORITY (highest first), then FIFO for ties
            result = await db.execute(
                select(JobRecord)
                .where(JobRecord.status == "queued")
                .order_by(JobRecord.priority.desc(), JobRecord.created_at.asc())
            )
            queued_jobs = result.scalars().all()

            # Get all idle workers
            result_workers = await db.execute(
                select(WorkerNode).where(WorkerNode.status == "idle")
            )
            idle_workers = list(result_workers.scalars().all())

            for job in queued_jobs:
                if not idle_workers:
                    break

                # Try to find a language-matched worker first
                matched_worker = None
                for w in idle_workers:
                    if w.specialization == job.language:
                        matched_worker = w
                        break

                # Fall back to any idle worker if no specialist available
                worker = matched_worker if matched_worker else idle_workers[0]
                idle_workers.remove(worker)

                # Assign the job
                job.status = "in_progress"
                job.worker_id = worker.id
                job.stage = "checkout"

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
                worker.status = "busy"
                worker.current_job_id = job.id
                worker.cpu_load = random.randint(50, 95)
                worker.memory_load = random.randint(40, 90)
<<<<<<< HEAD
                
                await db.commit()
                
                # Dispatch the actual worker task
                from tasks.workers import process_job
                process_job.delay(job.id, worker.id)
=======

                await db.commit()

                # Dispatch the actual worker task
                from tasks.workers import process_job
                process_job.delay(job.id, worker.id)

>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
    run_async(_assign())
