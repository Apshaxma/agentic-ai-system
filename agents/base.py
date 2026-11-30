"""Agent and tool extension contracts. Registries are configured by trusted Python code."""

from typing import Generic, Protocol, TypeVar
from uuid import UUID

from task import AgentInput, AgentOutput, Identifier, Schema, Text


class RetryableError(Exception):
    """An execution error which can use the remaining attempt budget."""


class ProviderResponseError(Exception):
    """The upstream response could not be accepted."""


class Agent(Protocol):
    async def run(self, request: AgentInput) -> AgentOutput: ...


class ToolInput(Schema):
    run_id: UUID
    task_id: Identifier
    text: Text


class Tool(Protocol):
    @property
    def requires_approval(self) -> bool: ...

    @property
    def action(self) -> str: ...

    async def run(self, request: ToolInput) -> AgentOutput: ...


Handler = TypeVar("Handler")


class Registry(Generic[Handler]):
    def __init__(self) -> None:
        self._items: dict[str, Handler] = {}

    def register(self, name: str, handler: Handler) -> None:
        if name in self._items:
            raise ValueError(f"Handler already registered: {name}")
        self._items[name] = handler

    def get(self, name: str) -> Handler:
        if name not in self._items:
            raise ValueError(f"Handler not registered: {name}")
        return self._items[name]
