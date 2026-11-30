"""Built-in tools. Only registered workflow nodes can invoke these capabilities."""

import os
import tempfile
from pathlib import Path

from agents.base import ToolInput
from task import AgentOutput


class ExportReport:
    requires_approval = True
    action = "Save the exact upstream report as a text file in this engine's artifacts directory."

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    async def run(self, request: ToolInput) -> AgentOutput:
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        filename = f"{request.run_id}-{request.task_id}.txt"
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.directory, delete=False
        ) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(request.text)
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                temporary.replace(self.directory / filename)
            finally:
                temporary.unlink(missing_ok=True)
        return AgentOutput(text=f"Saved artifacts/{filename}")
