from hashlib import sha256
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

from pydantic import BaseModel, ValidationError
import pytest

from twice_told import lib
from twice_told.intelligence.schemas import AgentResult

TEXT = "A bell\n\nThe bell came back alone."
EDIT = {"assessment": "An independent view", "protect": "the bell", "priorities": []}
CRIT = {"reading": "an absence", "counterreading": "a return", "at_risk": "silence"}
PLAN = {"conviction": "I doubt it.", "first_path": "left", "second_path": "right", "recommendation": "left"}
READER = {"experience": "I inferred it", "retelling": "The bell came back", "preserve": "sound", "blocking_issues": []}
PROSE = {"title": "Bell", "body": "New text", "author_decisions": "Declined the advice"}
REVISIT = {"persistence": "No new difficulty", "decision": "keep", "rationale": "The ellipsis works."}

RUNNERS: dict[str, tuple[type[BaseModel], Any]] = {
    "assess": (lib.AssessRequest, lib.assess),
    "critique": (lib.CritiqueRequest, lib.critique),
    "develop": (lib.DevelopRequest, lib.develop),
    "diagnose": (lib.DiagnoseRequest, lib.diagnose),
    "draft": (lib.DraftRequest, lib.draft),
    "redraft": (lib.RedraftRequest, lib.redraft),
    "revisit": (lib.RevisitRequest, lib.revisit),
}


def attributed(report: dict, text: str = TEXT) -> dict:
    return {
        "revision": sha256(text.encode()).hexdigest(),
        "origin": "Sam",
        "perspective": "listener",
        "material_seen": ["text"],
        "report": report,
    }


async def stage(path: Path, capability: str, output: dict, **fields: object) -> tuple[dict, str]:
    engine = Mock(implementation="test")
    engine.start = AsyncMock(side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=output)))])
    request_cls, runner = RUNNERS[capability]
    request = request_cls.model_validate({"text": TEXT, **fields})
    result = await runner(request, path, intelligence=engine)
    assert engine.start.await_count == 1
    assert engine.start.await_args is not None
    call = engine.start.await_args.args[0]
    assert call.text_only
    assert call.resume is None
    assert all((path / f).is_file() for f in result["outputs"])
    return result, call.initial_message


@pytest.mark.parametrize(
    ("capability", "job", "out"),
    [
        ("assess", "editor", EDIT),
        ("critique", "critic", CRIT),
        ("develop", "writer", PLAN),
    ],
)
async def test_single_passes(tmp_path: Path, capability: str, job: str, out: dict) -> None:
    roles = {
        role: {"name": role, "model": role + "-model", "perspective": role + "-private"}
        for role in ("writer", "reader", "editor", "critic")
    }
    result, prompt = await stage(tmp_path, capability, out, roles=roles)
    assert result["handoff"]["report"] == out
    assert result["handoff"]["origin"] == job
    assert job + "-private" in prompt
    assert not any(k + "-private" in prompt for k in roles if k != job)
    assert json.loads((tmp_path / f"{capability}.json").read_bytes())["model"] == job + "-model"
    assert json.loads((tmp_path / "handoff.json").read_bytes()) == result["handoff"]
    assert not (tmp_path / "draft.md").exists()


@pytest.mark.parametrize("request_cls", [lib.AssessRequest, lib.CritiqueRequest, lib.ColdReadRequest])
@pytest.mark.parametrize(
    "fields",
    [
        {"direction": "secret"},
        {"advice": [attributed(EDIT)]},
        {"reading": attributed(READER)},
        {"author_choice": attributed({"note": "prejudice"})},
    ],
)
def test_no_anchoring(request_cls: type[BaseModel], fields: dict) -> None:
    with pytest.raises(ValidationError):
        request_cls.model_validate(dict(text=TEXT, **fields))


@pytest.mark.parametrize("developed", [True, False])
async def test_write_preserves_intent_only_for_revision(tmp_path: Path, developed: bool) -> None:
    engine = Mock(implementation="test")
    replies = [PROSE, READER, EDIT, {**PROSE, "body": "Revised text"}, READER]
    engine.start = AsyncMock(side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=r))) for r in replies])
    request = lib.WriteRequest.model_validate(
        {"text": TEXT, "length": 1000, "advice": [attributed(PLAN)] if developed else None}
    )
    await lib.write(request, tmp_path, intelligence=engine)
    messages = [call.args[0].initial_message for call in engine.start.await_args_list]
    assert len(messages) == 5
    assert [i for i, m in enumerate(messages) if PROSE["author_decisions"] in m] == [3]
    assert [i for i, m in enumerate(messages) if PLAN["conviction"] in m] == ([0] if developed else [])
    assert all(TEXT.splitlines()[-1] not in messages[i] for i in [1, 4])
    with pytest.raises(ValidationError):
        lib.WriteRequest.model_validate({"text": TEXT, "advice": [attributed(EDIT)]})
    with pytest.raises(ValidationError, match="revision mismatch"):
        lib.WriteRequest.model_validate({"text": TEXT, "advice": [attributed(PLAN, "another premise")]})


async def test_alternatives_and_authority(tmp_path: Path) -> None:
    dev, _ = await stage(tmp_path / "plan", "develop", PLAN)
    _, prompt = await stage(
        tmp_path / "write",
        "draft",
        PROSE,
        direction="Use the bell",
        author_choice=attributed({"note": "Choose left"}),
        advice=[dev["handoff"], attributed({"note": "Remove the bell"})],
    )
    assert "fallible evidence" in prompt
    assert '"direction": "Use the bell"' in prompt
    assert "Remove the bell" in prompt
    assert "Choose left" in prompt
    assert "first_path" in prompt
    result, prompt = await stage(
        tmp_path / "weigh", "diagnose", EDIT, reading=attributed(READER), advice=[attributed(EDIT)]
    )
    assert "An independent view" in prompt
    assert "advice from Sam" in result["handoff"]["material_seen"]
    rev, prompt = await stage(
        tmp_path / "rev",
        "redraft",
        PROSE,
        editorial=result["handoff"],
        advice=[attributed(CRIT), dev["handoff"]],
    )
    assert "counterreading" in prompt
    assert not rev["verified"]


@pytest.mark.parametrize("capability", ["draft", "redraft"])
async def test_delegated_literal_choices_are_checked(tmp_path: Path, capability: str) -> None:
    choice = attributed({"note": "Only change the body.", "retain": ["Bell", "New text"], "omit": ["forbidden"]})
    fields: dict[str, object] = {"author_choice": choice, "minimum": 1, "maximum": 5}
    if capability == "redraft":
        fields["editorial"] = attributed(EDIT)
    out, prompt = await stage(tmp_path / "failure", capability, {**PROSE, "body": "forbidden"}, **fields)
    assert "writer's delegated author_choice" in prompt
    assert out["status"] == "needs-review"
    assert out["choice_conflicts"] == ["Missing: New text", "Still present: forbidden"]
    assert "choice_conflicts" in out["next"]
    success, _ = await stage(tmp_path / "ok", capability, PROSE, **fields)
    assert success["status"] == "complete"


@pytest.mark.parametrize("omit", [["Bell"], [" "], []])
def test_inconsistent_choices(omit: list[str]) -> None:
    with pytest.raises(ValidationError):
        lib.DraftRequest.model_validate(
            {
                "text": TEXT,
                "author_choice": attributed({"note": "cut", "retain": ["A Bell"], "omit": omit}),
            }
        )


async def test_only_diagnose_can_compare_valid_opening_with_whole(tmp_path: Path) -> None:
    text = "A bell"
    opening = {"text": text, "reading": attributed({**READER, "experience": "who speaks?"}, text)}
    fields = {"reading": attributed(READER), "opening": opening}
    result, prompt = await stage(tmp_path, "diagnose", EDIT, **fields)
    assert "who speaks?" in prompt
    assert "I inferred it" in prompt
    assert "only the supplied opening" in prompt
    assert any("opening " in x for x in result["handoff"]["material_seen"])
    for bad in ("missing", TEXT, "A bel"):
        with pytest.raises(ValidationError):
            lib.DiagnoseRequest.model_validate(
                {"text": TEXT, **fields, "opening": {"text": bad, "reading": opening["reading"]}}
            )
    with pytest.raises(ValidationError):
        lib.AssessRequest.model_validate({"text": TEXT, "opening": opening})


async def test_revisit_requires_two_matched_readings(tmp_path: Path) -> None:
    fields = {
        "reading": attributed(READER),
        "earlier": {"text": "old", "reading": attributed(READER, "old")},
    }
    review, prompt = await stage(tmp_path, "revisit", REVISIT, **fields)
    assert "old" in prompt
    assert review["handoff"]["revision"] == attributed(READER)["revision"]
    assert review["handoff"]["report"]["decision"] == "keep"
    for change in (
        {"reading": None},
        {"earlier": None},
        {"earlier": {"text": TEXT, "reading": attributed(READER)}},
        {"earlier": {"text": "changed", "reading": attributed(READER, "old")}},
        {"reading": attributed(READER, "old")},
    ):
        with pytest.raises(ValidationError):
            lib.RevisitRequest.model_validate({"text": TEXT, **fields, **change})


@pytest.mark.parametrize(
    "fields",
    [
        {"author_choice": attributed({"note": "new"}, "old")},
        {"advice": [attributed(CRIT, "old")]},
        {"advice": [attributed({"note": " "})]},
    ],
)
def test_stale_or_empty(fields: dict) -> None:
    with pytest.raises(ValidationError):
        lib.DraftRequest.model_validate(dict(text=TEXT, **fields))
