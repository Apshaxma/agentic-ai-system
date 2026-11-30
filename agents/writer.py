"""Format traceable findings into a report."""

from task import AgentInput, AgentOutput


class WriterAgent:
    async def run(self, request: AgentInput) -> AgentOutput:
        evidence = "\n\n".join(output.text for output in request.dependencies.values())
        report = (
            f"# Report\n\n## Question\n{request.query[:1000]}\n\n"
            f"## Findings\n{evidence[:10_000]}\n\n"
            "## Limits\nFindings reflect the supplied material or model response. "
            "Verify material claims before external use."
        )
        return AgentOutput(text=report)
