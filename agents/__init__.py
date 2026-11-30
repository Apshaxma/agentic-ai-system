"""Compose the default trusted agent and tool registries."""

from pathlib import Path

from agents.analyzer import AnalyzerAgent
from agents.base import Agent, Registry, Tool
from agents.providers import Provider
from agents.retriever import RetrieverAgent
from agents.tools import ExportReport
from agents.validator import ValidatorAgent
from agents.writer import WriterAgent


def registries(provider: Provider, data_dir: Path) -> tuple[Registry[Agent], Registry[Tool]]:
    agents: Registry[Agent] = Registry()
    agents.register("retrieve", RetrieverAgent(provider))
    agents.register("analyze", AnalyzerAgent())
    agents.register("write", WriterAgent())
    agents.register("validate", ValidatorAgent())
    tools: Registry[Tool] = Registry()
    tools.register("export_report", ExportReport(data_dir / "artifacts"))
    return agents, tools
