"""Build a bounded, provenance-labelled digest from direct dependencies."""

from task import AgentInput, AgentOutput


class AnalyzerAgent:
    async def run(self, request: AgentInput) -> AgentOutput:
        sections = []
        for node, output in request.dependencies.items():
            lines = dict.fromkeys(line.strip() for line in output.text.splitlines() if line.strip())
            findings = "\n".join(f"- {line[:420]}" for line in list(lines)[:6])
            sections.append(f"[{node}]\n{findings}")
        return AgentOutput(text="\n\n".join(sections)[:10_000] or "No findings were available.")
