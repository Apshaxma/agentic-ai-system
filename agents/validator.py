"""Gate export on agreement between the report and independent retrieval checkpoints."""

from agents.evidence import combine, report
from task import AgentInput, AgentOutput


class ValidatorAgent:
    async def run(self, request: AgentInput) -> AgentOutput:
        sources = dict(request.dependencies)
        written = sources.pop("write")
        expected = report(request.query, combine(sources))
        if written.text != expected.text or written.review != expected.review:
            raise ValueError("Report disagrees with verified source citations")
        return AgentOutput(
            text="Report citations, rendered statements and omission counts verified."
        )
