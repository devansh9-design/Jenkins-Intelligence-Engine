from core.celery_app import celery_app
from models.database import SessionLocal
from models.domain import JobRecord, WorkerNode
from services.parser import extract_error_block
from services.classifier import classifier
from services.llm import analyze_error
import asyncio
import time
import random
from tasks.scheduler import dummy_logs, run_async

@celery_app.task
def process_job(job_id: int, worker_id: str):
    """Simulates a worker processing a job through its stages."""
    
    async def _process():
        async with SessionLocal() as db:
            # 1. Checkout stage
            time.sleep(2)
            job = await db.get(JobRecord, job_id)
            if not job: return
            job.stage = "build"
            await db.commit()
            
            # 2. Build stage
            time.sleep(3)
            job = await db.get(JobRecord, job_id)
            job.stage = "test"
            await db.commit()
            
            # 3. Test stage (Here we decide success or failure)
            time.sleep(3)
            job = await db.get(JobRecord, job_id)
            
<<<<<<< HEAD
            is_success = random.random() > 0.4 # 60% chance of success
=======
            is_success = random.random() > 0.2 # 60% chance of success
>>>>>>> 9e8906b (Initial commit for Jenkins Intelligence Engine)
            worker = await db.get(WorkerNode, worker_id)
            
            if is_success:
                job.status = "success"
                job.log_output = "Build finished successfully."
            else:
                job.status = "failed"
                raw_log = random.choice(dummy_logs)
                job.log_output = raw_log
                job.failure_tag = classifier.classify(raw_log)
                
                # Perform LLM analysis on failure
                error_block = extract_error_block(raw_log)
                # In a real setup, analyzing might take time, so we could spawn another task,
                # but for simplicity we do it here.
                analysis = analyze_error(error_block, job.failure_tag)
                job.ai_analysis = analysis

            # Free the worker
            if worker:
                worker.status = "idle"
                worker.current_job_id = None
                worker.cpu_load = random.randint(5, 15)
                worker.memory_load = random.randint(10, 20)
                
            await db.commit()
            
    run_async(_process())
