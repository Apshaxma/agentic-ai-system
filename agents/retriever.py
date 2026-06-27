"""
agents/retriever.py — Retriever Agent.

Gathers factual information on the topic described in the task.
Includes an optional simulated timeout on the first attempt to demonstrate
the retry mechanism (controlled by config.settings.simulate_failure).
"""

from __future__ import annotations

import asyncio
import random

from config import settings
from task import Task
from utils.logger import get_logger
from utils.retry import async_retry
from agents.base import BaseAgent

log = get_logger(__name__)

# Track how many times a retriever task has been attempted across the process.
# Used to make the first attempt fail and subsequent attempts succeed.
_failure_registry: dict[str, int] = {}


class RetrieverAgent(BaseAgent):
    """
    Retrieves information about a subject using the LLM as a knowledge source.

    In a production system this would query external APIs, vector stores, or
    web search.  Here it uses the LLM directly, keeping the demo self-contained.
    """

    @property
    def system_prompt(self):

       return """
You are a Retrieval Agent.

Return ONLY factual information.

Output exactly 5 bullet points.

Maximum 80 words.

Do not explain your reasoning.

Do not invent sources.

Be concise.
"""

    @async_retry(max_attempts=settings.max_retries, base_delay=settings.retry_base_delay)
    async def run(self, task: Task, context: str = "", **kwargs) -> str:
        """
        Retrieve information for the given task.

        The first execution attempt for a given task_id will raise a simulated
        TimeoutError when `settings.simulate_failure` is True.  This lets the
        retry decorator kick in and showcases the failure-recovery path.
        """
        attempt: int = kwargs.get("_attempt", 1)

        # ── Simulated failure (first attempt only, for the first retriever task) ──
        if settings.simulate_failure and attempt == 1:
            global _failure_registry
            prior = _failure_registry.get(task.id, 0)
            if prior == 0:
                _failure_registry[task.id] = 1
                task.retries += 1
                log.warning("Simulating timeout for task %s (attempt %d)", task.id[:8], attempt)
                raise TimeoutError(f"Simulated network timeout on task {task.id[:8]}")

        log.info("Retriever running for: %s (attempt %d)", task.description[:60], attempt)

        user_prompt = self.build_user_prompt(task, context)
        result = await self._call_llm(user_prompt)
        log.info("Retriever completed: %s", task.id[:8])
        return result
