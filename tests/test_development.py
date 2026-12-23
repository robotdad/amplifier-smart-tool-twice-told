from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from pydantic import ValidationError
import pytest

from twice_told import lib
from twice_told.intelligence.schemas import AgentResult

TEXT = "A bell\n\nThe bell came back alone."
EDIT = {"assessment": "An independent view", "protect": "the bell", "priorities": []}
CRIT = {"reading": "an absence", "counterreading": "a return", "at_risk": "silence"}
PLAN = {"conviction": "I doubt it.", "first_path": "left", "second_path": "right", "recommendation": "left"}
SCENES = {"question": "Whose bell?", "first_scene": "First", "second_scene": "Second", "tradeoff": "The sound."}
READER = {"experience": "I inferred it", "retelling": "The bell came back", "preserve": "sound", "blocking_issues": []}
PROSE = {"title": "Bell", "body": "New text", "author_decisions": "Declined the advice"}
REVISIT = {"persistence": "No new difficulty", "decision": "keep", "rationale": "The ellipsis works."}


def attributed(report: dict, text: str = TEXT) -> dict:
    return {
        "revision": sha256(text.encode()).hexdigest(),
        "origin": "Sam",
        "perspective": "listener",
        "material_seen": ["text"],
        "report": report,
    }


async def stage(path: Path, output: dict, **fields: object) -> tuple[dict, str]:
    engine = Mock(implementation="test")
    replies = [output]
    if fields["mode"] == "scene-test":
        replies = [
            {"questions": ["Sound?", "Distance?", "Timing?"]},
            {"passages": ["Alpha", "Bravo", "Charlie"], "favorite": 3, "rationale": "secret preference"},
            *[{**READER, "experience": f"reaction{i}"} for i in range(3)],
            {**output, "selected": 1},
        ]
    engine.start = AsyncMock(side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=r))) for r in replies])
    request = lib.Commission.model_validate({"text": TEXT, **fields})
    result = await lib.commission(request, path, intelligence=engine)
    assert engine.start.await_count == len(replies)
    if len(replies) == 6:
        calls = [entry.args[0] for entry in engine.start.await_args_list]
        first, samples, *readers, decision = calls
        assert all(c.resume is None and c.text_only for c in calls)
        assert first.model == samples.model == decision.model
        assert TEXT.splitlines()[1] in first.initial_message
        assert all('"advice"' not in c.initial_message for c in calls[:-1])
        assert "Sound?" in samples.initial_message
        assert result["provisional"]["favorite"] == 3
        assert result["selected"] == 1
        assert "secret preference" in decision.initial_message
        passages = ["Alpha", "Bravo", "Charlie"]
        for i, reader in enumerate(readers):
            prompt = reader.initial_message
            assert [t for t in passages if t in prompt] == [passages[i]]
            hidden = ["reaction0", "reaction1", "Sound?", "writer-private", "secret preference", "came back alone"]
            assert not any(t in prompt for t in hidden)
            if fields.get("roles"):
                assert reader.model == "reader-model"
                assert "reader-private" in prompt
            trial = result["trials"][i]
            assert trial["reading"]["revision"] == sha256(passages[i].encode()).hexdigest()
            assert f"reaction{i}" in decision.initial_message
        if fields.get("advice"):
            assert "Choose a tower" in decision.initial_message
    assert engine.start.await_args is not None
    call = engine.start.await_args.args[0]
    assert call.text_only
    assert call.resume is None
    assert all((path / f).is_file() for f in result["outputs"])
    return result, call.initial_message


@pytest.mark.parametrize(
    ("mode", "job", "out"),
    [
        ("assess", "editor", EDIT),
        ("critique", "critic", CRIT),
        ("develop", "writer", PLAN),
        ("scene-test", "writer", SCENES),
    ],
)
async def test_single_passes(tmp_path: Path, mode: str, job: str, out: dict) -> None:
    roles = {
        role: {"name": role, "model": role + "-model", "perspective": role + "-private"}
        for role in ("writer", "reader", "editor", "critic")
    }
    result, prompt = await stage(tmp_path, out, mode=mode, roles=roles)
    assert result["handoff"]["report"] == out
    assert result["handoff"]["origin"] == job
    assert job + "-private" in prompt
    allowed = {job, "reader"} if mode == "scene-test" else {job}
    assert not any(k + "-private" in prompt for k in roles if k not in allowed)
    assert json.loads((tmp_path / f"{mode}.json").read_bytes())["model"] == job + "-model"
    assert json.loads((tmp_path / "handoff.json").read_bytes()) == result["handoff"]
    assert not (tmp_path / "draft.md").exists()


@pytest.mark.parametrize("mode", ["assess", "critique", "cold-read"])
@pytest.mark.parametrize(
    "fields",
    [
        {"direction": "secret"},
        {"advice": [attributed(EDIT)]},
        {"reading": attributed(READER)},
        {"author_choice": attributed({"note": "prejudice"})},
    ],
)
def test_no_anchoring(mode: str, fields: dict) -> None:
    with pytest.raises(ValidationError):
        lib.Commission.model_validate(dict(mode=mode, text=TEXT, **fields))


@pytest.mark.parametrize("developed", [True, False])
async def test_write_preserves_intent_only_for_revision(tmp_path: Path, developed: bool) -> None:
    engine = Mock(implementation="test")
    replies = [PROSE, READER, EDIT, {**PROSE, "body": "Revised text"}, READER]
    engine.start = AsyncMock(side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=r))) for r in replies])
    request = lib.Commission.model_validate(
        {"mode": "write", "text": TEXT, "length": 1000, "advice": [attributed(PLAN)] if developed else None}
    )
    await lib.commission(request, tmp_path, intelligence=engine)
    messages = [call.args[0].initial_message for call in engine.start.await_args_list]
    assert len(messages) == 5
    assert [i for i, m in enumerate(messages) if PROSE["author_decisions"] in m] == [3]
    assert [i for i, m in enumerate(messages) if PLAN["conviction"] in m] == ([0] if developed else [])
    assert all(TEXT.splitlines()[-1] not in messages[i] for i in [1, 4])
    with pytest.raises(ValidationError, match="development handoffs"):
        lib.Commission.model_validate({"mode": "write", "text": TEXT, "advice": [attributed(EDIT)]})
    with pytest.raises(ValidationError, match="revision mismatch"):
        lib.Commission.model_validate({"mode": "write", "text": TEXT, "advice": [attributed(PLAN, "another premise")]})


async def test_alternatives_and_authority(tmp_path: Path) -> None:
    dev, _ = await stage(tmp_path / "plan", PLAN, mode="develop")
    trial, _ = await stage(
        tmp_path / "test", SCENES, mode="scene-test", advice=[dev["handoff"], attributed({"note": "Choose a tower"})]
    )
    _, prompt = await stage(
        tmp_path / "write",
        PROSE,
        mode="draft",
        direction="Use the bell",
        author_choice=attributed({"note": "Choose left"}),
        advice=[trial["handoff"], attributed({"note": "Remove the bell"})],
    )
    assert "fallible evidence" in prompt
    assert '"direction": "Use the bell"' in prompt
    assert "Remove the bell" in prompt
    assert "Choose left" in prompt
    assert "second_scene" in prompt
    result, prompt = await stage(
        tmp_path / "weigh", EDIT, mode="diagnose", reading=attributed(READER), advice=[attributed(EDIT)]
    )
    assert "An independent view" in prompt
    assert "advice from Sam" in result["handoff"]["material_seen"]
    rev, prompt = await stage(
        tmp_path / "rev",
        PROSE,
        mode="redraft",
        editorial=result["handoff"],
        advice=[attributed(CRIT), trial["handoff"]],
    )
    assert "counterreading" in prompt
    assert not rev["verified"]


@pytest.mark.parametrize("mode", ["draft", "redraft"])
async def test_delegated_literal_choices_are_checked(tmp_path: Path, mode: str) -> None:
    choice = attributed({"note": "Only change the body.", "retain": ["Bell", "New text"], "omit": ["forbidden"]})
    fields = {"mode": mode, "author_choice": choice, "minimum": 1, "maximum": 5}
    if mode == "redraft":
        fields["editorial"] = attributed(EDIT)
    out, prompt = await stage(tmp_path / "failure", {**PROSE, "body": "forbidden"}, **fields)
    assert "writer's delegated author_choice" in prompt
    assert out["status"] == "needs-review"
    assert out["choice_conflicts"] == ["Missing: New text", "Still present: forbidden"]
    assert "choice_conflicts" in out["next"]
    success, _ = await stage(tmp_path / "ok", PROSE, **fields)
    assert success["status"] == "complete"


@pytest.mark.parametrize("omit", [["Bell"], [" "], []])
def test_inconsistent_choices(omit: list[str]) -> None:
    with pytest.raises(ValidationError):
        lib.Commission.model_validate(
            {
                "mode": "draft",
                "text": TEXT,
                "author_choice": attributed({"note": "cut", "retain": ["A Bell"], "omit": omit}),
            }
        )


async def test_audit_separates_claim_from_evidence(tmp_path: Path) -> None:
    result, prompt = await stage(tmp_path, EDIT, mode="audit", editorial=attributed(EDIT))
    assert "assessment_to_check" in prompt
    assert "Test the scene as lived" in prompt
    assert "An independent view" in prompt
    assert "assessment from Sam" in result["handoff"]["material_seen"]
    for fields in ({}, {"editorial": attributed(EDIT, "old")}, {"editorial": attributed(EDIT), "direction": "affirm"}):
        with pytest.raises(ValidationError):
            lib.Commission.model_validate(dict(mode="audit", text=TEXT, **fields))


async def test_only_editor_can_compare_valid_opening_with_whole(tmp_path: Path) -> None:
    text = "A bell"
    opening = {"text": text, "reading": attributed({**READER, "experience": "who speaks?"}, text)}
    fields = {"mode": "diagnose", "reading": attributed(READER), "opening": opening}
    result, prompt = await stage(tmp_path, EDIT, **fields)
    assert "who speaks?" in prompt
    assert "I inferred it" in prompt
    assert "only the supplied opening" in prompt
    assert any("opening " in x for x in result["handoff"]["material_seen"])
    for bad in ("missing", TEXT, "A bel"):
        with pytest.raises(ValidationError):
            lib.Commission.model_validate(
                {"text": TEXT, **fields, "opening": {"text": bad, "reading": opening["reading"]}}
            )
    with pytest.raises(ValidationError):
        lib.Commission.model_validate({"text": TEXT, "mode": "assess", "opening": opening})
    with pytest.raises(ValidationError):
        lib.Commission.model_validate({"text": TEXT, **fields, "reading": None})


async def test_revisit_requires_two_matched_readings(tmp_path: Path) -> None:
    fields = {
        "mode": "revisit",
        "reading": attributed(READER),
        "earlier": {"text": "old", "reading": attributed(READER, "old")},
    }
    review, prompt = await stage(tmp_path, REVISIT, **fields)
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
            lib.Commission.model_validate({"text": TEXT, **fields, **change})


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
        lib.Commission.model_validate(dict(mode="draft", text=TEXT, **fields))
