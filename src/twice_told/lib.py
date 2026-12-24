"""Top level entry point for the Twice Told library."""

from pathlib import Path
from typing import Any

from twice_told.capabilities.commission import commission as narrative
from twice_told.capabilities.commission.commission import AssessRequest as AssessRequest
from twice_told.capabilities.commission.commission import AuthorChoice as AuthorChoice
from twice_told.capabilities.commission.commission import ColdReadRequest as ColdReadRequest
from twice_told.capabilities.commission.commission import Criticism as Criticism
from twice_told.capabilities.commission.commission import CritiqueRequest as CritiqueRequest
from twice_told.capabilities.commission.commission import Development as Development
from twice_told.capabilities.commission.commission import DevelopRequest as DevelopRequest
from twice_told.capabilities.commission.commission import DiagnoseRequest as DiagnoseRequest
from twice_told.capabilities.commission.commission import DraftRequest as DraftRequest
from twice_told.capabilities.commission.commission import Editorial as Editorial
from twice_told.capabilities.commission.commission import Handoff as Handoff
from twice_told.capabilities.commission.commission import Note as Note
from twice_told.capabilities.commission.commission import PitchRequest as PitchRequest
from twice_told.capabilities.commission.commission import Practitioner as Practitioner
from twice_told.capabilities.commission.commission import RangeCheckRequest as RangeCheckRequest
from twice_told.capabilities.commission.commission import Reading as Reading
from twice_told.capabilities.commission.commission import Reassessment as Reassessment
from twice_told.capabilities.commission.commission import RedraftRequest as RedraftRequest
from twice_told.capabilities.commission.commission import RevisitRequest as RevisitRequest
from twice_told.capabilities.commission.commission import TextReading as TextReading
from twice_told.capabilities.commission.commission import WriteRequest as WriteRequest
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


async def cold_read(
    request: ColdReadRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Obtain an uncontaminated first-time reader response to audience prose."""
    return await narrative.cold_read(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def assess(
    request: AssessRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Obtain an independent developmental assessment of a manuscript without a brief."""
    return await narrative.assess(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def critique(
    request: CritiqueRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Obtain an independent literary critique testing form and competing interpretations."""
    return await narrative.critique(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def diagnose(
    request: DiagnoseRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Diagnose a manuscript using a supplied or fresh cold reading and optional direction."""
    return await narrative.diagnose(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def revisit(
    request: RevisitRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Compare an earlier manuscript and reading against the current manuscript and its reading."""
    return await narrative.revisit(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def develop(
    request: DevelopRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Explore two competing structural directions from a premise or draft."""
    return await narrative.develop(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def range_check(
    request: RangeCheckRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Check a set of distinct manuscripts for recurring habits of voice, syntax and plot machinery."""
    return await narrative.range_check(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def pitch(
    request: PitchRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Commission standalone pitches with endings, a single repitch, or spoiler-free teasers."""
    return await narrative.pitch(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def draft(
    request: DraftRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Commission an unedited first draft from a premise or selected pitch."""
    return await narrative.draft(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def write(
    request: WriteRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Commission a complete narrative with independent reading, editorial review, revision and verification."""
    return await narrative.write(
        request=request,
        directory=directory,
        agent_provider=agent_provider,
        model=model,
        reasoning_effort=reasoning_effort,
        intelligence=intelligence,
    )


async def redraft(
    request: RedraftRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]:
    """Rewrite or revise an existing manuscript under explicit direction, editorial findings or author choice."""
    return await narrative.redraft(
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
