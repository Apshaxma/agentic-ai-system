"""Render only statements attributable to a source record."""

from agents.evidence import combine, report
from task import AgentInput, AgentOutput


class WriterAgent:
    async def run(self, request: AgentInput) -> AgentOutput:
        return report(request.query, combine(request.dependencies))
