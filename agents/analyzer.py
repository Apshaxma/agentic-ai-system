"""Combine verified source records while retaining each source's identity."""

from agents.evidence import combine
from task import AgentInput, AgentOutput


class AnalyzerAgent:
    async def run(self, request: AgentInput) -> AgentOutput:
        review = combine(request.dependencies)
        return AgentOutput(
            text=f"{len(review.claims)} cited statements across "
            f"{len(request.dependencies)} sources.",
            review=review,
        )
