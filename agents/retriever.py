"""Review a supplied source using the configured provider."""

from agents.providers import Provider
from task import AgentInput, AgentOutput


class RetrieverAgent:
    def __init__(self, provider: Provider) -> None:
        self.provider = provider

    async def run(self, request: AgentInput) -> AgentOutput:
        return await self.provider.complete(request)
