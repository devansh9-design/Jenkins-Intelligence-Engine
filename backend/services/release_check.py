"""Opt-in deployment check using synthetic data only, never user logs or sessions."""

import asyncio
import logging
import os

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from models.database import engine
from models.domain import RepositoryChoice
from services.diagnosis import diagnose

logger = logging.getLogger("uvicorn.error")
# Negative IDs are outside GitHub's account and repository ID ranges.
MARKER = -49767806179
JOB = -153318585102
# Public assertion from the diagnostic workflow on qa/controlled-failure.
SAMPLE = "AssertionError: FAILED tests/test_pagination.py::test_page_size expected 10 items, received 9"


async def check_release():
    mode = os.getenv("CI_RELEASE_CHECK")
    if mode not in {"write", "verify"}:
        return
    try:
        async with AsyncSession(engine) as db:
            row = await db.get(RepositoryChoice, MARKER)
            if mode == "verify":
                if row and row.repository_id == JOB:
                    await db.execute(
                        delete(RepositoryChoice).where(
                            RepositoryChoice.github_id == MARKER, RepositoryChoice.repository_id == JOB
                        )
                    )
                    await db.commit()
                    logger.info("Release check: %s marker recovered and removed", engine.dialect.name)
                else:
                    logger.warning("Release check: missing marker")
                    return
            elif row:
                logger.info("Release check: already ran")
                return
            else:
                db.add(RepositoryChoice(github_id=MARKER, repository_id=JOB))
                await db.commit()
                logger.info("Release check: %s marker committed", engine.dialect.name)
                return

        from services.llm import analyze_error

        result = diagnose(SAMPLE, "failure")
        answer = await asyncio.wait_for(
            asyncio.to_thread(analyze_error, "\n".join(result["evidence"]), result["category"]), timeout=18
        )
        if answer.get("provider") == "groq":
            logger.info(
                "Release check: Groq synthetic response %.300s | %.400s", answer["root_cause"], answer["suggested_fix"]
            )
        else:
            logger.warning("Release check: Groq unavailable")
    except Exception as exc:  # noqa: BLE001 - optional check must not block startup
        logger.warning("Release check: %s", type(exc).__name__)
