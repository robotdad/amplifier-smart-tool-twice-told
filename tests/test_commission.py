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


async def test_form_and_evidence_reach_writer_and_editor_only(tmp_path: Path) -> None:
    job = lib.WriteRequest(text="Records", direction="A factual investigation", minimum=3, maximum=3)
    engine = fake(STORY, READ, EDIT, STORY, READ)
    await lib.write(job, tmp_path, intelligence=engine)
    prompts = [c.args[0].initial_message for c in engine.start.await_args_list]
    for i in (0, 2, 3):
        assert "A factual investigation" in prompts[i]
        assert "independent lines of inquiry" in prompts[i]
        assert "use only supplied evidence" in prompts[i]
    for i in (1, 4):
        assert "investigation" not in prompts[i]
        assert "independent lines of inquiry" not in prompts[i]
    assert "strongest evidence against a fit" in prompts[2]
    assert ["Test the scene as lived" in p for p in prompts] == [False, False, True, False, False]


async def test_unaided_editor_reports_friction_honestly_without_preemptive_defense(tmp_path: Path) -> None:
    text = "The gate rose. Bea crossed the yard."
    engine = fake({**EDIT, "priorities": []})
    job = lib.AssessRequest(text=text)
    out = await lib.assess(job, tmp_path, intelligence=engine)
    call = engine.start.await_args.args[0]
    assert call.text_only
    assert call.resume is None
    assert "minor participants" in call.initial_message
    assert "charitable offstage bridge" in call.initial_message
    assert "Report observed friction and gaps honestly" in call.initial_message
    assert "usher" not in call.initial_message.lower()
    assert out["handoff"]["material_seen"] == ["manuscript"]
    assert out["handoff"]["report"]["priorities"] == []
    assert out["steps"] == ["assess"]


async def test_cold_reader_separates_stated_text_from_inference(tmp_path: Path) -> None:
    engine = fake(READ)
    out = await lib.cold_read(lib.ColdReadRequest(text="Title\n\nA short scene."), tmp_path, intelligence=engine)
    prompt = engine.start.await_args.args[0].initial_message
    assert "what the page actually states separate from what you inferred" in prompt
    assert out["status"] == "complete"
    assert out["steps"] == ["reader"]


async def test_range_check_isolated_ordered_and_recoverable(tmp_path: Path) -> None:
    job = lib.RangeCheckRequest(texts=["One", "Two"], roles={"critic": lib.Practitioner(model="observer")})
    engine = fake(EDIT)
    outcome = await lib.range_check(job, tmp_path, intelligence=engine)
    assert outcome["revisions"] == [sha256(v.encode()).hexdigest() for v in ("One", "Two")]
    assert outcome["report"] == EDIT
    assert engine.start.await_args.args[0].model == "observer"
    assert "paired short anchors" in engine.start.await_args.args[0].initial_message
    await lib.range_check(job, tmp_path, intelligence=engine)
    assert engine.start.await_count == 1
    job.texts = ["One", "Changed"]
    with pytest.raises(TwiceToldError):
        await lib.range_check(job, tmp_path, intelligence=engine)


@pytest.mark.parametrize("texts", [[], ["One"], ["One", " "], ["One", " One "], ["A", "A"]])
def test_range_needs_distinct_inputs(texts: list[str]) -> None:
    with pytest.raises(ValidationError):
        lib.RangeCheckRequest(texts=texts)


def test_range_keeps_brief_out_of_signature() -> None:
    with pytest.raises(ValidationError):
        lib.RangeCheckRequest.model_validate({"texts": ["One", "Two"], "direction": "pick one"})
    with pytest.raises(ValidationError):
        lib.ColdReadRequest.model_validate({"text": "One", "texts": ["Two"]})


async def test_practitioners_are_local_to_each_job(tmp_path: Path) -> None:
    roles: dict[Literal["writer", "reader", "editor", "critic"], lib.Practitioner] = {
        job: lib.Practitioner(name=job, perspective=f"{job} lens", model=f"{job}-model")
        for job in ("writer", "reader", "editor")
    }
    job = lib.WriteRequest(text="secret premise", roles=roles, minimum=3, maximum=3)
    engine = fake(STORY, READ, EDIT, STORY, READ)
    await lib.write(job, tmp_path, intelligence=engine)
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
        await lib.write(job, tmp_path, intelligence=engine)


async def test_pitch_role_override_and_missing_model(tmp_path: Path) -> None:
    engine = fake(OPTIONS["pitches"][0], READ, REVIEW)
    job = lib.PitchRequest(text="t", single=True, roles={"editor": lib.Practitioner(model="special")})
    engine.preflight.side_effect = [None, TwiceToldError("no-model", "Unavailable", "Check models.")]
    with pytest.raises(TwiceToldError, match=r"editor-1.*special"):
        await lib.pitch(job, tmp_path, intelligence=engine, model="general")
    assert [c.args[0].model for c in engine.start.await_args_list] == ["general", "general"]
    engine.preflight.side_effect = None
    await lib.pitch(job, tmp_path, intelligence=engine, model="general")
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
    brief = lib.WriteRequest.model_validate(
        {
            "text": "Idea",
            "minimum": 4,
            "maximum": 4,
            "roles": {"writer": {"model": "W"}, "editor": {"model": "E"}, "reader": {"model": "R"}},
        }
    )
    result = await lib.write(brief, tmp_path, agent_provider="amplifier-agent", model="unused")
    assert result["status"] == "complete"
    assert resolve.call_count == 4
    for model, engine in engines.items():
        assert engine.preflight.call_count == int(model != "unused")
        assert all(call.args[0].model == model for call in engine.start.await_args_list)
    assert engines["W"].start.await_count == 3


async def test_pitch_boundaries_and_recovery(tmp_path: Path) -> None:
    brief = lib.PitchRequest(text="hidden premise")
    engine = fake(OPTIONS, READ, {})
    with pytest.raises(TwiceToldError, match="reader-2"):
        await lib.pitch(brief, tmp_path, intelligence=engine)
    request = engine.start.await_args_list[1].args[0]
    assert request.text_only
    assert request.resume is None
    assert "first" in request.initial_message
    assert "hidden premise" not in request.initial_message
    assert "second" not in request.initial_message
    engine = fake(READ, READ, REVIEW, REVIEW, REVIEW)
    outcome = await lib.pitch(brief, tmp_path, intelligence=engine)
    assert outcome["status"] == "complete"
    assert engine.start.await_count == 5
    assert not (tmp_path / "draft.md").exists()
    await lib.pitch(brief, tmp_path, intelligence=fake())
    with pytest.raises(TwiceToldError, match="differs"):
        await lib.pitch(lib.PitchRequest(text="other"), tmp_path, intelligence=fake())


async def test_pitch_editor_checks_outcome_without_other_options(tmp_path: Path) -> None:
    missing = {**REVIEW, "blocking_issues": ["Stops at the first reveal"]}
    engine = fake(OPTIONS, READ, READ, READ, REVIEW, missing, REVIEW)
    result = await lib.pitch(lib.PitchRequest(text="unseen brief"), tmp_path, intelligence=engine)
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


async def test_single_repitch_is_reviewed_as_a_standalone_story(tmp_path: Path) -> None:
    engine = fake(OPTIONS["pitches"][0], READ, REVIEW)
    brief = lib.PitchRequest(text="private source", direction="preserve the weather", single=True)
    result = await lib.pitch(brief, tmp_path, intelligence=engine)
    assert result["outputs"] == ["pitch-1.md"]
    assert result["steps"] == ["options", "reader-1", "editor-1"]
    writer, reader, editor = [call.args[0].initial_message for call in engine.start.await_args_list]
    assert "Never submit only the continuation" in writer
    assert "preserve the weather" in writer
    assert "private source" not in reader
    assert "private source" not in editor
    assert "missing opening" in editor
    assert "Test the scene as lived" in editor
    assert "Test the scene as lived" not in reader + writer
    assert result["pitches"][0]["revision"] == sha256((tmp_path / "pitch-1.md").read_bytes()).hexdigest()


async def test_spoiler_free_pitch_protects_payoff(tmp_path: Path) -> None:
    engine = fake(OPTIONS, READ, READ, READ)
    result = await lib.pitch(lib.PitchRequest(text="premise", spoiler_free=True), tmp_path, intelligence=engine)
    assert result["status"] == "complete"
    assert "Protect the central revelation and ending" in engine.start.await_args_list[0].args[0].initial_message
    assert not (tmp_path / "editor-1.json").exists()
    with pytest.raises(ValidationError):
        lib.PitchRequest(text="premise", single=True, spoiler_free=True)


async def test_revision_checked_on_actual_text(tmp_path: Path) -> None:
    engine = fake(
        STORY, READ, EDIT, STORY, {**STORY, "body": "now four words here"}, {**READ, "blocking_issues": ["speaker"]}
    )
    result = await lib.write(lib.WriteRequest(text="secret pitch", minimum=4, maximum=4), tmp_path, intelligence=engine)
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
        await lib.write(lib.WriteRequest(text="secret pitch", minimum=4, maximum=4), tmp_path, intelligence=fake())


async def test_redraft_verify_runs_length_check_and_final_reader(tmp_path: Path) -> None:
    engine = fake(STORY, READ)
    result = await lib.redraft(
        lib.RedraftRequest(text="original", direction="tighten", verify=True, minimum=3, maximum=3),
        tmp_path,
        intelligence=engine,
    )
    assert result["status"] == "complete"
    assert result["verified"] is True
    assert result["outputs"] == ["story.md", "revision.json", "final-reader.json"]
    assert (tmp_path / "story.md").exists()
    assert engine.start.await_count == 2


async def test_pause_cancel_and_interrupt(tmp_path: Path) -> None:
    request = lib.DraftRequest(text="idea")
    for marker, state in [("PAUSE", "paused"), ("CANCEL", "cancelled")]:
        (tmp_path / marker).touch()
        assert (await lib.draft(request, tmp_path, intelligence=fake()))["status"] == state
        (tmp_path / marker).unlink()
    run = Mock(result=AsyncMock(side_effect=asyncio.CancelledError), cancel=AsyncMock())
    engine = Mock(implementation="test", start=AsyncMock(return_value=run))
    with pytest.raises(asyncio.CancelledError):
        await lib.draft(request, tmp_path, intelligence=engine)
    run.cancel.assert_awaited_once()


def test_cold_reader_cannot_take_direction() -> None:
    with pytest.raises(ValidationError):
        lib.ColdReadRequest.model_validate({"text": "excerpt", "direction": "answers"})


async def test_passage_diagnose_is_not_a_manuscript_commission(tmp_path: Path) -> None:
    engine = fake(READ, EDIT)
    result = await lib.diagnose(lib.DiagnoseRequest(text="short passage"), tmp_path, intelligence=engine)
    prompt = engine.start.await_args.args[0].initial_message
    assert "2700" not in prompt
    assert prompt.count("short passage") == 1
    assert result["outputs"] == ["reader.json", "editor.json", "handoff.json"]


async def test_bounded_repairs_report_shortfall(tmp_path: Path) -> None:
    engine = fake(STORY, READ, EDIT, STORY, STORY, STORY, READ)
    result = await lib.write(lib.WriteRequest(text="pitch"), tmp_path, intelligence=engine)
    assert result["status"] == "needs-review"
    assert result["body_words"] == 3
    assert engine.start.await_count == 7


async def test_approximate_and_natural_length_do_not_resize(tmp_path: Path) -> None:
    job = lib.WriteRequest(text="test", length=20)
    engine = fake(STORY, READ, EDIT, STORY, READ)
    result = await lib.write(job, tmp_path, intelligence=engine)
    assert result["status"] == "complete"
    assert result["body_words"] == 3
    assert "about 20 body words" in engine.start.await_args_list[0].args[0].initial_message

    nat_engine = fake(STORY, READ, EDIT, STORY, READ)
    nat = await lib.write(lib.WriteRequest(text="test", length="natural"), tmp_path / "nat", intelligence=nat_engine)
    assert nat["status"] == "complete"
    for c in nat_engine.start.await_args_list:
        msg = c.args[0].initial_message
        assert "minimum" not in msg
        assert "maximum" not in msg


@pytest.mark.parametrize(
    "fields",
    [
        {"length": True},
        {"length": 0},
        {"length": "natural", "minimum": 2700},
        {"length": 1000, "maximum": 1500},
    ],
)
def test_incompatible_length(fields: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        lib.DraftRequest.model_validate({"text": "premise", **fields})
