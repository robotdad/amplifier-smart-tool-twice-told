"""Top level entry point for the Twice Told library."""

from pathlib import Path
from typing import Any

from twice_told.capabilities.commission import commission as narrative
from twice_told.capabilities.commission.commission import Commission as Commission
from twice_told.capabilities.commission.commission import Practitioner as Practitioner
from twice_told.capabilities.intelligence_models import intelligence_models
from twice_told.core import manifest
from twice_told.core import skill as skill_module
from twice_told.intelligence.interface import Intelligence
from twice_told.schemas import (
    DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    AgentProvider,
    IntelligenceModels,
    Manifest,
    ReasoningEffort,
)


async def commission(
    request: Commission,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Run or resume a model-backed narrative or editorial commission in its own directory."""
    return await narrative.commission(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


def list_intelligence_models() -> IntelligenceModels:
    """The models of the installed agent providers, each with its reasoning efforts, and what runs when given none."""
    return intelligence_models.list_intelligence_models()


def load_manifest() -> Manifest:
    """The tool's manifest as structured data, read from the SMART_TOOL.md shipped inside the package."""
    return manifest.load_manifest()


def skill(capability: str | None = None) -> str:
    """The tool's skill, or the named capability's own skill, wrapped so a reader knows where the tool's files are."""
    return skill_module.skill(capability)


def version() -> str:
    """The installed package's version, from its metadata."""
    return skill_module.version()
