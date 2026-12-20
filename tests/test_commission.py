import asyncio
from hashlib import sha256
import json
from pathlib import Path
from typing import Literal
from unittest.mock import AsyncMock, Mock

from pydantic import ValidationError
import pytest

from twice_told import lib
from twice_told.intelligence.schemas import AgentResult
from twice_told.schemas import TwiceToldError

STORY = {"title": "A title", "body": "three more words", "author_decisions": "preserve"}
READ = {"retelling": "reading", "experience": "read", "blocking_issues": [], "preserve": "first line"}
EDIT = {"protect": "opening", "assessment": "check", "priorities": ["secret finding"]}
REVIEW = {**EDIT, "blocking_issues": []}
OPTIONS = {"pitches": [{"title": "T", "body": s} for s in ("first", "second", "third")]}


def fake(*outputs: dict) -> Mock:
    engine = Mock(implementation="test")
    engine.start = AsyncMock(side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=o))) for o in outputs])
    return engine


async def test_practitioners_are_local_to_each_job(tmp_path: Path) -> None:
    roles: dict[Literal["writer", "reader", "editor"], lib.Practitioner] = {
        job: lib.Practitioner(name=job, perspective=f"{job} lens", model=f"{job}-model")
        for job in ("writer", "reader", "editor")
    }
    job = lib.Commission(mode="write", text="secret premise", roles=roles, minimum=3, maximum=3)
    engine = fake(STORY, READ, EDIT, STORY, READ)
    await lib.commission(job, tmp_path, intelligence=engine)
    requests = [c.args[0] for c in engine.start.await_args_list]
    assert engine.preflight.call_count == 3
    for request, role in zip(requests, ("writer", "reader", "editor", "writer", "reader"), strict=True):
        assert request.model == role + "-model"
        assert role + " lens" in request.initial_message
        assert all(other + " lens" not in request.initial_message for other in roles if other != role)
        if role == "reader":
            assert "secret premise" not in request.initial_message
            assert "secret finding" not in request.initial_message
    assert json.loads((tmp_path / "revision.json").read_text())["model"] == "writer-model"
    roles["reader"].model = "changed"
    with pytest.raises(TwiceToldError, match="differs"):
        await lib.commission(job, tmp_path, intelligence=engine)


async def test_pitch_role_override_and_missing_model(tmp_path: Path) -> None:
    engine = fake(OPTIONS["pitches"][0], READ, REVIEW)
    job = lib.Commission(mode="repitch", text="t", roles={"editor": lib.Practitioner(model="special")})
    engine.preflight.side_effect = [None, TwiceToldError("no-model", "Unavailable", "Check models.")]
    with pytest.raises(TwiceToldError, match=r"editor-1.*special"):
        await lib.commission(job, tmp_path, intelligence=engine, model="general")
    assert [c.args[0].model for c in engine.start.await_args_list] == ["general", "general"]
    engine.preflight.side_effect = None
    await lib.commission(job, tmp_path, intelligence=engine, model="general")
    assert engine.start.await_args.args[0].model == "special"


async def test_managed_models_are_preflighted_and_reused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engines = {
        "unused": fake(),
        "W": fake(STORY, STORY, {**STORY, "body": "four words here now"}),
        "R": fake(READ, READ),
        "E": fake(EDIT),
    }
    resolve = Mock(side_effect=lambda provider, model: engines[model])
    monkeypatch.setattr("twice_told.intelligence.interface.resolve_intelligence", resolve)
    brief = lib.Commission(
        mode="write",
        text="Idea",
        minimum=4,
        maximum=4,
        roles={"writer": {"model": "W"}, "editor": {"model": "E"}, "reader": {"model": "R"}},
    )
    result = await lib.commission(brief, tmp_path, agent_provider="amplifier-agent", model="unused")
    assert result["status"] == "complete"
    assert resolve.call_count == 4
    for model, engine in engines.items():
        assert engine.preflight.call_count == int(model != "unused")
        assert all(call.args[0].model == model for call in engine.start.await_args_list)
    assert engines["W"].start.await_count == 3


async def test_pitch_boundaries_and_recovery(tmp_path: Path) -> None:
    brief = lib.Commission(mode="pitch", text="hidden premise")
    engine = fake(OPTIONS, READ, {})
    with pytest.raises(TwiceToldError, match="reader-2"):
        await lib.commission(brief, tmp_path, intelligence=engine)
    request = engine.start.await_args_list[1].args[0]
    assert request.text_only
    assert request.resume is None
    assert "first" in request.initial_message
    assert "hidden premise" not in request.initial_message
    assert "second" not in request.initial_message
    engine = fake(READ, READ, REVIEW, REVIEW, REVIEW)
    outcome = await lib.commission(brief, tmp_path, intelligence=engine)
    assert outcome["status"] == "complete"
    assert engine.start.await_count == 5
    assert not (tmp_path / "draft.md").exists()
    await lib.commission(brief, tmp_path, intelligence=fake())
    with pytest.raises(TwiceToldError, match="differs"):
        await lib.commission(lib.Commission(mode="pitch", text="other"), tmp_path, intelligence=fake())


async def test_pitch_editor_checks_outcome_without_other_options(tmp_path: Path) -> None:
    missing = {**REVIEW, "blocking_issues": ["Stops at the first reveal"]}
    engine = fake(OPTIONS, READ, READ, READ, REVIEW, missing, REVIEW)
    result = await lib.commission(lib.Commission(mode="pitch", text="unseen brief"), tmp_path, intelligence=engine)
    assert result["status"] == "needs-review"
    assert result["pitches"][1]["editor_issues"] == missing["blocking_issues"]
    assert result["pitches"][1]["editor"] == "editor-2.json"
    requests = [call.args[0] for call in engine.start.await_args_list]
    assert "actual ending" in requests[0].initial_message
    assert "second" in requests[5].initial_message
    assert "third" not in requests[5].initial_message
    assert "unseen brief" not in requests[5].initial_message
    assert requests[5].text_only
    assert requests[5].resume is None
    assert not (tmp_path / "story.md").exists()


async def test_repitched_opening_is_reviewed_as_a_standalone_story(tmp_path: Path) -> None:
    engine = fake(OPTIONS["pitches"][0], READ, REVIEW)
    brief = lib.Commission(mode="repitch", text="private source", direction="preserve the weather")
    result = await lib.commission(brief, tmp_path, intelligence=engine)
    assert result["outputs"] == ["pitch-1.md"]
    assert result["steps"] == ["options", "reader-1", "editor-1"]
    writer, reader, editor = [call.args[0].initial_message for call in engine.start.await_args_list]
    assert "Never submit only the continuation" in writer
    assert "preserve the weather" in writer
    assert "private source" not in reader
    assert "private source" not in editor
    assert "missing opening" in editor
    assert result["pitches"][0]["revision"] == sha256((tmp_path / "pitch-1.md").read_bytes()).hexdigest()


async def test_teaser_protects_payoff(tmp_path: Path) -> None:
    engine = fake(OPTIONS, READ, READ, READ)
    result = await lib.commission(lib.Commission(mode="teaser", text="premise"), tmp_path, intelligence=engine)
    assert result["status"] == "complete"
    assert "Protect the central revelation and ending" in engine.start.await_args_list[0].args[0].initial_message
    assert not (tmp_path / "editor-1.json").exists()


async def test_revision_checked_on_actual_text(tmp_path: Path) -> None:
    engine = fake(
        STORY, READ, EDIT, STORY, {**STORY, "body": "now four words here"}, {**READ, "blocking_issues": ["speaker"]}
    )
    result = await lib.commission(
        lib.Commission(mode="write", text="secret pitch", minimum=4, maximum=4), tmp_path, intelligence=engine
    )
    final = engine.start.await_args.args[0].initial_message
    for index in (0, 2, 3, 4):
        assert "Design the reader's experience" in engine.start.await_args_list[index].args[0].initial_message
    assert "Design the reader's experience" not in final
    assert "secret" not in final
    assert "now four words here" in final
    assert result["body_words"] == 4
    assert result["status"] == "needs-review"
    assert result["review"]["revision"] == sha256((tmp_path / "story.md").read_bytes()).hexdigest()
    assert (tmp_path / "version-1.md").read_text().endswith("three more words")
    (tmp_path / "story.md").write_text("manual change")
    with pytest.raises(TwiceToldError, match="differs"):
        await lib.commission(
            lib.Commission(mode="write", text="secret pitch", minimum=4, maximum=4), tmp_path, intelligence=fake()
        )


@pytest.mark.parametrize(
    ("mode", "outputs"),
    [("cold-read", [READ]), ("edit", [READ, EDIT]), ("revise", [READ, EDIT, STORY, READ]), ("draft", [STORY])],
)
async def test_standalone(mode, outputs, tmp_path: Path) -> None:
    engine = fake(*outputs)
    result = await lib.commission(
        lib.Commission(mode=mode, text="original", minimum=3, maximum=3), tmp_path, intelligence=engine
    )
    assert result["status"] == "complete"
    assert engine.start.await_count == len(outputs)


async def test_pause_cancel_and_interrupt(tmp_path: Path) -> None:
    request = lib.Commission(mode="draft", text="idea")
    for marker, state in [("PAUSE", "paused"), ("CANCEL", "cancelled")]:
        (tmp_path / marker).touch()
        assert (await lib.commission(request, tmp_path, intelligence=fake()))["status"] == state
        (tmp_path / marker).unlink()
    run = Mock(result=AsyncMock(side_effect=asyncio.CancelledError), cancel=AsyncMock())
    engine = Mock(implementation="test", start=AsyncMock(return_value=run))
    with pytest.raises(asyncio.CancelledError):
        await lib.commission(request, tmp_path, intelligence=engine)
    run.cancel.assert_awaited_once()


def test_cold_reader_cannot_take_direction() -> None:
    with pytest.raises(ValidationError):
        lib.Commission(mode="cold-read", text="excerpt", direction="answers")


async def test_passage_is_not_a_manuscript_commission(tmp_path: Path) -> None:
    engine = fake(READ, EDIT)
    result = await lib.commission(lib.Commission(mode="edit", text="short passage"), tmp_path, intelligence=engine)
    prompt = engine.start.await_args.args[0].initial_message
    assert "2700" not in prompt
    assert prompt.count("short passage") == 1
    assert result["outputs"] == ["reader.json", "editor.json"]


async def test_bounded_repairs_report_shortfall(tmp_path: Path) -> None:
    engine = fake(STORY, READ, EDIT, STORY, STORY, STORY, READ)
    result = await lib.commission(lib.Commission(mode="write", text="pitch"), tmp_path, intelligence=engine)
    assert result["status"] == "needs-review"
    assert result["body_words"] == 3
    assert engine.start.await_count == 7
