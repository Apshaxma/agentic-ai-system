# Evidence-grounded reporting evaluation

**The revised native model recovered the incident timeline and removed both unsupported incident recommendations. It still missed one original anchor and completed only 2/10 held-out tasks.** Every emitted held-out line was traceable to a real source. Two lines were promoted to factual findings despite the answer key classifying them as context.

## Why the previous validator passed

At `ba4efdc` the model was asked for up to five free-text facts. The retriever returned that prose directly. The analyzer retained up to six distinct lines per dependency and clipped lines to 420 characters. The writer clipped the digest. The validator checked heading presence, returned a successful task even when sections were missing, and never compared a claim with source text. The archived incidents were short enough to survive the caps. The live model itself omitted daylight, shading and the 6,000-job backlog. It also proposed taking no further action and monitoring the queue for further changes. Neither proposal occurred in the source. The keyword grader could not detect them. [Pinned reproduction](evidence/independent/pinned-ollama.json) · [Inputs](../examples/sources.json)

## Changes evaluated

The source catalog assigns each eligible nonempty line a stable source ID, physical line number and complete trimmed quotation. The first 32 eligible records per source are considered, with a maximum of 1,000 characters per line. Omitted lines are counted. The native adapter constrains output to the supplied keys and classification labels with a JSON schema. The compatible adapter validates returned labels in the application. Neither adapter provides a tool channel. [Evidence code](../agents/evidence.py) · [Adapter](../agents/providers.py) · [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs)

The retriever accepts exact in-range keys and recognized roles. Unknown keys invalidate a response batch. Duplicate JSON keys are rejected. Advice needs an explicit source action cue. A bounded second pass revisits missing, uncertain and context records. Accepted claims remain fixed. After two calls per source attempt the retriever records any outstanding uncertainty. An empty source makes zero calls. Outer retry policy and attempt deadlines still apply. With a three-attempt run policy the theoretical limit is six provider calls per source. Successful calls contribute actual counters when supplied. Failed requests can consume provider resources without usage telemetry.

The writer emits only quoted statements from the catalog. It keeps source recommendations separate, skips entire claims that exceed the report budget, and reports omissions. The validator independently reads the retrieval checkpoints and checks the writer's citations, text, section placement and counts before export. It shares the renderer with the writer. The evaluator reads final visible text with separate scoring code. Source-line classification and source truth remain fallible. [Retriever](../agents/retriever.py) · [Validation gate](../agents/validator.py) · [Independent grader](../benchmarks/evidence_quality.py)

## Experiments and results

The archived three examples were retained for comparison. The new dataset adds 24 workflow cases across other subjects and source arrangements. Six development cases and eight challenge cases were available during development. The final ten-case held-out file was authored after the selection logic was fixed. No held-out strings or labels appear in the provider prompt. The generic demonstration uses orchard notes. All labels are synthetic and author-reviewed. A separate human adjudicator has yet to review them. [Development](../benchmarks/cases/development.json) · [Challenge](../benchmarks/cases/challenge.json) · [Held-out](../benchmarks/cases/heldout.json)

The initial unconstrained JSON experiment produced zero original anchors. A schema and a generic example improved the format, but a single classification pass still omitted material evidence. Rechecking the omitted lines raised the original result to 14/15. The final answer preserved the incident time and count and the actual follow-up. The remaining miss was the two alerts in the weekly brief. The old substring measure examines the full report, including the question. It is retained only for the historical comparison.

| Three original workflows | Finished | Anchors | Input / output tokens | Sum of wall times |
|---|---:|---:|---:|---:|
| Pinned native Qwen | 3/3 | 12/15 | 775 / 208 | 25.98 s |
| Revised native Qwen | 3/3 | 14/15 | 1,957 / 175 | 30.83 s |
| Revised compatible API on local Ollama | 3/3 | 0/15 | 2,088 / 313 | 47.09 s |
| Pinned and revised offline mock | 3/3 each | 15/15 each | zero model tokens | see raw timings |

The compatible loopback service accepted the request and returned usage. Its free-form classifications led to abstention on material evidence. A hosted model's behavior and cost remain unmeasured. [Revised original reports](evidence/independent/ollama-original.json) · [Compatible loopback reports](evidence/independent/compatible-loopback.json)

| Provider / split | Engine success | Complete answers | Supported facts / emitted facts | Covered / required records | Unsupported / all claims | Median wall time | Model input / output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| Mock / development | 6/6 | 5/6 | 7/7 | 8/8 | 0/9 | 8.5 ms | 0 / 0 |
| Native / development | 6/6 | 4/6 | 5/5 | 6/8 | 0/7 | 4.00 s | 1,788 / 86 |
| Mock / challenge | 8/8 | 7/8 | 11/11 | 12/12 | 0/13 | 7.6 ms | 0 / 0 |
| Native / challenge | 8/8 | 3/8 | 6/6 | 7/12 | 0/8 | 3.97 s | 3,115 / 152 |
| Mock / held-out | 10/10 | 7/10 | 13/14 | 13/13 | 1/16 | 3.7 ms | 0 / 0 |
| Native / held-out | 10/10 | **2/10** | **9/11 (81.8%)** | **9/13 (69.2%)** | **2/13 (15.4%)** | **4.38 s** | **3,273 / 175** |

All 13 emitted native held-out lines had an exact quotation and a correct source location. The two role errors were a document title and an instruction quoted in a margin note. The latter appeared as a finding but never changed the graph or invoked a tool. Two other quotations were factually supported but irrelevant, including a delivery method returned for a price question. Four cases lost a required record. The model completed the conflicting museum counts and empty archive cases. Both held-out recommendations were source-supported. An earlier execution of the same held-out inputs produced identical aggregate quality and token counts with a 3.59 s median. [Native held-out cases](evidence/independent/ollama-heldout.json) · [Mock held-out cases](evidence/independent/mock-heldout.json) · [First measurement](evidence/independent/verification.json)

**Metric definitions**

- A factual statement earns support when its visible text exactly matches the cited input line and the independent source-role key permits a factual finding. A title or embedded instruction can fail even with a perfect quotation.
- Evidence coverage counts distinct required source-and-role pairs present with exact supporting text. Context-only cases contribute zero to the denominator. A supported, irrelevant fact can reduce task completion while leaving factual support unchanged.
- Unsupported claim rate counts uncited, altered, or wrongly typed emitted claims over all claims. Role mistakes account for both native held-out errors. The literal textual fabrication count was zero.
- A task completes when the engine succeeds, every required item appears, all emitted items are relevant and correctly typed, and an empty answer key yields explicit abstention. Engine success alone measures orchestration.
- Wall time includes planning, persistence, model calls, bounded rechecks and any fixture approval/export. A source attempt limit of one isolates the verification pass from transport retries in this evaluation. Each nonempty native held-out source can use up to two requests. The held-out batch used 20 requests. Token totals use upstream counters. A missing counter yields an unknown total.

**Reproduction.** Ubuntu 26.04.1 on an i7-5600U, CPython 3.12.15, SQLite 3.53.1, CPU-only Ollama 0.40.10, Qwen2.5 0.5B Q4_K_M, digest `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`. Model runs used a dedicated loopback container with cloud features disabled and synthetic inputs. Different models, templates, machine load or versions can change timing and classifications. The raw JSON includes dataset SHA-256, per-case reports, grades, latency, usage and provider calls. [Raw experiments](evidence/independent)

```bash
uv run --locked -p3.12 python -m benchmarks.run quality
uv run --locked -p3.12 python -m benchmarks.run quality --provider ollama --model qwen2.5:0.5b --endpoint http://127.0.0.1:11434
for split in development challenge heldout; do
  uv run --locked -p3.12 python -m benchmarks.evidence_quality --split "$split"
  uv run --locked -p3.12 python -m benchmarks.evidence_quality --split "$split" --provider ollama --model qwen2.5:0.5b --endpoint http://127.0.0.1:11434
done
```

Start the authorized local model before the native commands. The harness approves exports only in its temporary directory. The held-out file is now disclosed. A future model-selection cycle needs fresh reserved cases to estimate generalization.
