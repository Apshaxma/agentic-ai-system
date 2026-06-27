"""
agents/base.py
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from openai import AsyncOpenAI

from config import settings
from task import Task
from utils.logger import get_logger


class BaseAgent(ABC):

    def __init__(self):
        self.log = get_logger(self.__class__.__name__)

        self._client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )

    @property
    @abstractmethod
    def system_prompt(self):
        ...

    def build_user_prompt(self, task: Task, context: str = "") -> str:

        prompt = f"""
Task:
{task.description}
"""

        if context:
            prompt += f"""

Previous Results:

{context}
"""

        return prompt

    async def _call_llm(self, user_prompt: str):

        response = await self._client.chat.completions.create(

            model=settings.openai_model,

            messages=[

                {
                    "role": "system",
                    "content": self.system_prompt,
                },

                {
                    "role": "user",
                    "content": user_prompt,
                },
            ],

            max_tokens=256,

            temperature=0.1,

        )

        return response.choices[0].message.content

    @abstractmethod
    async def run(self, task: Task, context="", **kwargs):
        ...
