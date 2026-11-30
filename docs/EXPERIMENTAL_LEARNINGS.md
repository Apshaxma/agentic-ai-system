# Why the release retains the original evidence selector

**Decision.** Retain release candidate `58f9198`. Research code, raw model responses, labels, scorer and case-level failure ledger are preserved locally on `codex/model-quality` at `c544685b757ac29e29c3698be57706af5d82ddb2`. This supplement records the research outcome.

**Hypothesis.** Explicitly classifying each line and asking a second pass whether it answers the question might reduce unsupported claims while recovering missing evidence. At baseline, the model classifies numbered source lines, rechecks unclear or omitted lines once and preserves accepted claims. The experimental method assigned source roles first, then reconsidered every line for role and relevance, with power to retract accepted facts. Conflicts could trigger abstention. Both methods rendered extractive reports with citations.

**Design.** Previously inspected cases became development data. On the same CPU-only i7-5600U host, the study crossed two methods with Qwen2.5 0.5B and 3B Q4_K_M. The predeclared selection rule chose 0.5B from tied revised arms by latency. Thirty synthetic final cases and their labels were frozen before implementation. The selected model, baseline with the same model, and offline mock were then scored on those cases. One engineer authored both labels and implementation. These short documents and single runs limit generalization.

| Final 30 cases | Reviewed 0.5B | Revised 0.5B | Revised deterministic mock |
|---|---:|---:|---:|
| Complete answers | 7/30 | 6/30 | 11/30 |
| Required lines recovered | 33/45 | 12/45 | 45/45 |
| Supported factual findings | 47/57 | 2/2 | 61/62 |
| Unsupported claims across roles | 10/63 | 8/21 | 1/73 |
| Valid citations | 63/63 | 21/21 | 73/73 |
| Median wall time | 4.98 s | 9.26 s | 0.008 s |
| Sampled server memory peak | 1.64 GiB | 1.62 GiB | No model server |
| Input / output tokens | 12,733 / 809 | 13,221 / 2,320 | 0 / 0 |

The 3B verifier classified two shelf-life observations correctly at extraction and discarded both as unrelated at verification. That trace locates a loss after extraction. In the selected final run all 21 quotations resolved, yet six recommendations and two inferences had unsupported roles. A factual-error rate of 0/2 says little when most required facts were withheld. The verifier increased latency and reduced both coverage and task success. Peak memory was sampled cgroup usage including cache.

**Lesson and future research.** Score role accuracy, relevance, omissions and full answers separately. If research resumes, hold extraction fixed and measure which required lines a relevance check removes, using independent labels and a new blind set. The reviewed 3B method led the native development trials at 6/10 complete and has no final-set result. Development closes with the verifier rejected.

To inspect the preserved evidence in the local clone:

```bash
git show c544685:benchmarks/QUALITY_PROTOCOL.md
git show c544685:docs/MODEL_QUALITY_REPORT.md
git show c544685:docs/ERROR_ANALYSIS.md
git show c544685:docs/evidence/model-quality/failure-ledger.json
```
