"""Check the report's structure and mark the limits of validation."""

from task import AgentInput, AgentOutput


class ValidatorAgent:
    async def run(self, request: AgentInput) -> AgentOutput:
        report = "\n".join(output.text for output in request.dependencies.values())
        required = ("## Question", "## Findings", "## Limits")
        missing = [heading for heading in required if heading not in report.splitlines()]
        if missing:
            result = f"Missing report sections: {', '.join(missing)}."
        else:
            result = "Report structure passed. Factual accuracy requires source verification."
        return AgentOutput(text=result)
