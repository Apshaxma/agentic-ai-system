# Evaluation

Measured November 30, 2026, on Linux x86-64 with an Intel Core i7-5600U, four logical CPUs and 14 GiB of reported system memory. Python reported CPython 3.12.15 and SQLite 3.53.1. The workloads are synthetic.

## Scheduler benchmark

`python -m benchmarks.run scheduler` submits the same 17-node graph at widths one and four. Sixteen independent mock source calls each await a simulated 40 ms I/O delay. The last node joins their outputs. Each configuration uses SQLite checkpoints and the same deterministic provider. The benchmark discards one warm-up pair and runs nine measured pairs, alternating which width runs first. Elapsed time includes submission, scheduling, checkpointing, and retrieving the results. The heap reading is the peak tracked Python allocation within each run. It excludes native allocations, disk cache and provider memory.

| Concurrent attempts | Median wall time | Median peak tracked heap |
|---:|---:|---:|
| 1 | 843.610 ms | 141,340 bytes |
| 4 | 247.983 ms | 140,574 bytes |

Observed median speedup was **3.402×** on this fork-join workload. The synthetic I/O accounts for most of the sequential time. These samples do not represent real LLM throughput, CPU-bound work, or multiple simultaneous operators. [Raw samples](evidence/scheduler.json)

## Workflow and model checks

The harness runs the three examples in `examples/sources.json` sequentially, using one attempt per task and approving the synthetic report export. It checks three expected headings on every report, then looks for 15 case-insensitive source evidence terms or accepted variants from `examples/evaluation.json`. This tests anchor coverage. Synonym gaps can cause misses, and occurrence alone can pass a term used out of context. The inputs are three small examples with a single trial per provider.

| Provider | Workflow completions | Structural checks | Evidence anchors |
|---|---:|---:|---:|
| Deterministic mock | 3/3 | 9/9 | 15/15 |
| Local Ollama, Qwen2.5 0.5B | 3/3 | 9/9 | 12/15 |

Ollama API reported version 0.40.10. The CPU-only model was `qwen2.5:0.5b`, Q4_K_M, with digest `a8b0c51577010a279d933d14c2a8ab4b268079d44c5c8830c0a93900f1827c67`. Ollama ran in a loopback-only Docker container with cloud features disabled. Its image digest was `sha256:4c5b27871a3239a717048f9b93057680a51b60c8119a7016aebb57f938e25e35`.

| Live workflow | Wall time | Observed quality limit |
|---|---:|---|
| Research | 8.827 s | The solar output omitted daylight and shade considerations. |
| Document analysis | 7.614 s | The output omitted the 6,000-job backlog and added an unsupported recommendation to take no further action. |
| Report generation | 8.947 s | All five fixture anchors appeared in the report. |

Across five successful source calls, Ollama reported 775 input tokens and 208 output tokens. No live compatible hosted API was called. The document case passed structural validation despite an unsupported recommendation and omitted evidence. Review sources before using model-generated reports for decisions. [Mock reports](evidence/mock-quality.json) · [Ollama reports and per-node telemetry](evidence/ollama-quality.json)

## Reproduce

```bash
uv sync --locked --python 3.12
uv run --locked python -m benchmarks.run scheduler
uv run --locked python -m benchmarks.run quality
uv run --locked python -m benchmarks.run quality --provider ollama \
  --endpoint http://127.0.0.1:11434 --model qwen2.5:0.5b
```
