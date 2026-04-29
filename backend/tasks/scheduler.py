from core.celery_app import celery_app
from models.database import SessionLocal
from models.domain import JobRecord, WorkerNode
from sqlalchemy.future import select
import random
import asyncio

# Hardcoded dummy logs for simulation
dummy_logs = [
    "ModuleNotFoundError: No module named 'django'",
    "AssertionError: expected 5 but got 4\n    assert 5 == 4",
    "SyntaxError: invalid syntax\n    def foo()",
    "make: *** [all] Error 2\nbuild failed"
]

def run_async(coro):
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
                
                worker.status = "busy"
                worker.current_job_id = job.id
                worker.cpu_load = random.randint(50, 95)
                worker.memory_load = random.randint(40, 90)
                
                await db.commit()
                
                # Dispatch the actual worker task
                from tasks.workers import process_job
                process_job.delay(job.id, worker.id)
    run_async(_assign())
