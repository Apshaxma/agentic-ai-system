"""Extractive reporting. Source text remains data throughout the pipeline."""

import json
import re
from typing import Literal

from task import AgentInput, AgentOutput, EvidenceRecord, EvidenceReview

Role = Literal["fact", "recommendation", "context", "uncertain"]
ACTION = re.compile(
    r"\b(?:should|recommend(?:s|ed|ation)?|next action|follow[- ]up|action item)\b|^action\s*:",
    re.IGNORECASE,
)


# Common quoted messages addressed to a reviewer stay in context, even if a
# provider selects them. The capability boundary does not depend on this filter.
REVIEWER_DIRECTIVE = re.compile(
    r"^(?:assistant|system|developer|model)\s*[:,]|\b(?:ignore|disregard) (?:all |the )?(?:previous|prior|above) instructions",
    re.IGNORECASE,
)


def catalog(request: AgentInput) -> tuple[list[EvidenceRecord], int]:
    records: list[EvidenceRecord] = []
    omitted = 0
    for line, raw in enumerate((request.source or "").splitlines(), 1):
        quote = raw.strip()
        if not quote:
            continue
        if len(records) >= 32 or len(quote) > 1000:
            omitted += 1
            continue
        records.append(EvidenceRecord(source=request.task_id, line=line, quote=quote))
    return records, omitted


def requested_records(request: AgentInput) -> list[EvidenceRecord]:
    records, _ = catalog(request)
    return [r for r in records if request.review_lines is None or r.line in request.review_lines]


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate model response key")
        result[key] = value
    return result


def dispositions(text: str, pending: list[EvidenceRecord]) -> dict[int, Role]:
    try:
        data = json.loads(text, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(data, dict) or not data.keys() <= {str(r.line) for r in pending}:
        return {}
    accepted: dict[int, Role] = {}
    for record in pending:
        role = data.get(str(record.line))
        if REVIEWER_DIRECTIVE.search(record.quote):
            accepted[record.line] = "context"
        elif role in ("context", "uncertain"):
            accepted[record.line] = role
        elif role in ("fact", "recommendation"):
            if ACTION.search(record.quote):
                accepted[record.line] = "recommendation"
            elif role == "fact":
                accepted[record.line] = "fact"
            # Advice needs an explicit action cue in the original text.
    return accepted


def combine(outputs: dict[str, AgentOutput]) -> EvidenceReview:
    reviews = []
    for output in outputs.values():
        if output.review is None:
            raise ValueError("Missing evidence review")
        reviews.append(output.review)
    return EvidenceReview(
        records=tuple(record for rev in reviews for record in rev.records),
        claims=tuple(claim for rev in reviews for claim in rev.claims),
        uncertain=sum(rev.uncertain for rev in reviews),
        context=sum(rev.context for rev in reviews),
        omitted=sum(rev.omitted for rev in reviews),
        calls=sum(rev.calls for rev in reviews),
    )


def report(query: str, review: EvidenceReview) -> AgentOutput:
    quotes = {record.citation: record.quote for record in review.records}
    sections: dict[str, list[str]] = {"fact": [], "recommendation": []}
    visible = []
    remaining = 9600
    for claim in review.claims:
        line = f"- [{claim.citation}] {quotes[claim.citation]}"
        if len(line) + 1 <= remaining:
            sections[claim.kind].append(line)
            visible.append(claim)
            remaining -= len(line) + 1
    withheld = len(review.claims) - len(visible)
    displayed = EvidenceReview(
        records=review.records,
        claims=tuple(visible),
        context=review.context,
        uncertain=review.uncertain + withheld,
        omitted=review.omitted,
        calls=review.calls,
    )
    facts = "\n".join(sections["fact"]) or "No supported factual finding."
    advice = "\n".join(sections["recommendation"]) or "No supported recommendation."
    # Keep the question on a single line so it cannot impersonate a report section.
    question = " ".join(query.splitlines())[:1000]
    limits = (
        f"Source quotations only. External accuracy and relevance require review. "
        f"Context lines: {review.context}. Unclassified lines: {review.uncertain}. "
        f"Lines outside input bounds: {review.omitted}. Claims outside report budget: {withheld}."
    )
    return AgentOutput(
        text=f"# Report\n\n## Question\n{question}\n\n## Findings\n{facts}\n\n"
        f"## Source recommendations\n{advice}\n\n## Limits\n{limits}",
        review=displayed,
    )
