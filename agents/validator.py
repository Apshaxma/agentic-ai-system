"""
agents/validator.py

Fast Validator Agent.

Performs validation using Python instead of another LLM call.
"""

from __future__ import annotations

from task import Task
from agents.base import BaseAgent
from utils.logger import get_logger

log = get_logger(__name__)


class ValidatorAgent(BaseAgent):

    @property
    def system_prompt(self) -> str:
        return ""

    async def run(self, task: Task, context: str = "", **kwargs) -> str:

        log.info("Validator running: %s", task.description)

        report = context.strip()

        checks = []

        # -----------------------------
        # Empty report
        # -----------------------------
        if report:
            checks.append("✅ Report generated successfully.")
        else:
            checks.append("❌ Report is empty.")

        # -----------------------------
        # Length check
        # -----------------------------
        if len(report) >= 100:
            checks.append("✅ Report length is acceptable.")
        else:
            checks.append("⚠ Report is shorter than expected.")

        # -----------------------------
        # Markdown headings
        # -----------------------------
        if "#" in report:
            checks.append("✅ Markdown formatting detected.")
        else:
            checks.append("⚠ Markdown headings missing.")

        # -----------------------------
        # LinkedIn section
        # -----------------------------
        if "LinkedIn" in report:
            checks.append("✅ LinkedIn section found.")
        else:
            checks.append("⚠ LinkedIn section missing.")

        # -----------------------------
        # Duplicate lines
        # -----------------------------
        lines = [
            line.strip()
            for line in report.splitlines()
            if line.strip()
        ]

        duplicates = len(lines) - len(set(lines))

        if duplicates == 0:
            checks.append("✅ No duplicate lines detected.")
        else:
            checks.append(f"⚠ {duplicates} duplicate line(s) detected.")

        # -----------------------------
        # Final status
        # -----------------------------
        passed = sum(
            1 for c in checks
            if c.startswith("✅")
        )

        total = len(checks)

        validation_report = f"""# Validation Report

Validation Score: {passed}/{total}

"""

        validation_report += "\n".join(checks)

        validation_report += """



Overall Status:
"""

        if passed == total:
            validation_report += "✅ PASSED"
        elif passed >= total - 1:
            validation_report += "⚠ PASSED WITH WARNINGS"
        else:
            validation_report += "❌ FAILED"

        log.info("Validator completed: %s", task.id[:8])

        return validation_report
