# Contributing

Use a branch and a locked environment. Open a review with a concise description, the behavior demonstrated, and the exact commands you ran. The test and browser commands are in the [README](README.md). Keep synthetic evidence separate from any real source material.

To extend the engine, implement the `Agent` or `Tool` protocol from `agents/base.py` and register it in the composition root. Add a trusted planner template or submit a typed `Workflow` directly from Python. Cover the expected result, malformed output, cancellation and any relevant failure or restart behavior. A sensitive tool must declare approval and describe the action independently of model output.

Describe benchmark environment and dataset changes when adding evidence. Keep screenshots, reports and tests free of real credentials and personal data. Review the repository [license status](LICENSE) before redistributing source.
