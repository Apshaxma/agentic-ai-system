"""Obtain a bounded, citation-checked classification of each eligible source line."""

from agents.evidence import Role, catalog, dispositions
from agents.providers import Provider
from task import AgentInput, AgentOutput, Claim, EvidenceReview, Usage


class RetrieverAgent:
    def __init__(self, provider: Provider) -> None:
        self.provider = provider

    async def run(self, request: AgentInput) -> AgentOutput:
        records, omitted = catalog(request)
        roles: dict[int, Role] = {}
        usages: list[Usage] = []
        for round_number in range(2):
            pending = [r for r in records if roles.get(r.line) not in ("fact", "recommendation")]
            if not pending:
                break
            selection = request.model_copy(
                update={
                    "review_lines": tuple(r.line for r in pending),
                    "verify_selection": bool(round_number),
                }
            )
            response = await self.provider.complete(selection)
            usages.append(response.usage)
            roles.update(dispositions(response.text, pending))

        claims = []
        for record in records:
            role = roles.get(record.line)
            if role == "fact" or role == "recommendation":
                claims.append(Claim(citation=record.citation, kind=role))
        context = sum(role == "context" for role in roles.values())
        review = EvidenceReview(
            records=tuple(records),
            claims=tuple(claims),
            context=context,
            uncertain=len(records) - len(claims) - context,
            omitted=omitted,
            calls=len(usages),
        )
        # If any call omitted a counter, the total for that counter is unknown.
        inputs = [usage.input_tokens for usage in usages]
        outputs = [usage.output_tokens for usage in usages]
        usage = Usage(
            input_tokens=None if None in inputs else sum(n for n in inputs if n is not None),
            output_tokens=None if None in outputs else sum(n for n in outputs if n is not None),
        )
        return AgentOutput(
            text=f"Reviewed {len(records)} source lines. Cited {len(claims)}.",
            usage=usage,
            review=review,
        )
