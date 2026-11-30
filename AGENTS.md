# Repository guide

- Work on the existing branch unless the task requests a separate branch.
- Keep scheduling and state transitions independent of FastAPI and agent frameworks.
- Keep graph definitions and registered capabilities under trusted Python code. Treat inputs and outputs as data.
- Store each transition with its event inside the same transaction. Preserve cancellation, replay and recovery behavior when changing state transitions.
- Translate provider errors to stable codes. Keep prompts, credentials and raw upstream responses out of logs.
- Use the lockfile and `uv run --locked`. Run Ruff, mypy and pytest before handoff. Run `pytest verification` with the browser dependency group after API or dashboard changes.
- Update benchmarks and documentation when changing evaluation methodology. Record measured results with versions, environment and dataset.
- Keep local secrets and engine artifacts untracked. Review the scope in [SECURITY.md](SECURITY.md).
