"""Optional Groq verification with a fixed synthetic assertion only."""
import asyncio
import logging
import os

from services.diagnosis import diagnose

logger = logging.getLogger("uvicorn.error")
SAMPLE = "AssertionError: FAILED tests/test_pagination.py::test_page_size expected 10 items, received 9"


async def check_release():
    if os.getenv("CI_RELEASE_CHECK") != "model":
        return
    from services.llm import analyze_error, groq_client

    try:
        models = await asyncio.to_thread(groq_client.with_options(timeout=6, max_retries=0).models.list)
        logger.info("Release check: available models %s", [m.id for m in models.data][:35])
    except Exception as exc:  # noqa: BLE001 - optional diagnostics must not prevent startup
        logger.warning("Release check: models %s status=%s", type(exc).__name__, getattr(exc, "status_code", None))
    result = diagnose(SAMPLE, "failure")
    answer = await asyncio.to_thread(analyze_error, "\n".join(result["evidence"]), result["category"])
    if answer.get("provider") == "groq":
        logger.info("Release check: Groq synthetic response %.300s | %.400s",
                    answer["root_cause"], answer["suggested_fix"])
    else:
        logger.warning("Release check: Groq unavailable")
