from hashlib import sha256
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, Mock

from pydantic import BaseModel, ValidationError
import pytest

from twice_told import lib
from twice_told.intelligence.schemas import AgentResult
from twice_told.schemas import TwiceToldError

TEXT = "The raft\r\n\r\nAn oar floated by. "
REVISION = sha256(TEXT.encode()).hexdigest()
READ = {"retelling": "lost oar", "experience": "reader reaction", "blocking_issues": [], "preserve": "oar"}
EDIT = {"protect": "oar", "assessment": "editor advice", "priorities": []}
STORY = {"title": "Adrift", "body": "An oar passed.", "author_decisions": "kept the oar"}
ORIGIN = {"origin": "Kit", "perspective": "sailor", "material_seen": ["text"], "revision": REVISION}


def engine_for(*outputs: dict) -> Mock:
    engine = Mock(implementation="test")
    engine.start = AsyncMock(side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=o))) for o in outputs])
    return engine


@pytest.mark.parametrize("include_reading", [True, False])
async def test_separate_calls_round_trip(tmp_path: Path, include_reading: bool) -> None:
    reader = engine_for(READ)
    cold = lib.ColdReadRequest.model_validate(
        {
            "text": TEXT,
            "roles": {
                "reader": {"name": "Kit", "perspective": "sailor"},
                "writer": {"name": "Ann", "perspective": "private writer plan"},
            },
        }
    )
    response = await lib.cold_read(cold, tmp_path / "read", intelligence=reader)
    reading = response["handoff"]
    assert reading == {**ORIGIN, "material_seen": ["audience text"], "report": READ}
    assert reading == json.loads((tmp_path / "read/handoff.json").read_bytes())
    assert response["steps"] == ["reader"]
    assert "private writer plan" not in reader.start.await_args.args[0].initial_message
    editor = engine_for(EDIT)
    diagnose_req = lib.DiagnoseRequest(text=TEXT, reading=reading)
    result = await lib.diagnose(diagnose_req, tmp_path / "edit", intelligence=editor)
    assert result["steps"] == ["editor"]
    assert "reader reaction" in editor.start.await_args.args[0].initial_message
    assert "Test the scene as lived" in editor.start.await_args.args[0].initial_message
    assert result["handoff"] == json.loads((tmp_path / "edit/handoff.json").read_bytes())
    assert result["handoff"]["report"] == EDIT
    assert "reading from Kit" in result["handoff"]["material_seen"]
    writer = engine_for(STORY)
    request = lib.RedraftRequest(
        text=TEXT,
        direction="keep it spare",
        editorial=result["handoff"],
        reading=reading if include_reading else None,
    )
    draft = await lib.redraft(request, tmp_path / "write", intelligence=writer)
    assert draft["steps"] == ["revision"]
    assert draft["status"] == "needs-review"
    assert draft["verified"] is False
    assert draft["source_revision"] == REVISION
    assert draft["author_decisions"] == STORY["author_decisions"]
    assert (tmp_path / "write/draft.md").read_bytes() == b"Adrift\n\nAn oar passed."
    assert not (tmp_path / "write/story.md").exists()
    prompt = writer.start.await_args.args[0].initial_message
    assert ("reader reaction" in prompt) == include_reading
    assert "editor advice" in prompt
    assert "keep it spare" in prompt
    assert await lib.redraft(request, tmp_path / "write", intelligence=writer) == draft
    writer.start.assert_awaited_once()


async def test_diagnose_runs_fresh_cold_read_when_no_reading_supplied(tmp_path: Path) -> None:
    engine = engine_for(READ, EDIT)
    result = await lib.diagnose(
        lib.DiagnoseRequest(text=TEXT, direction="private brief"), tmp_path, intelligence=engine
    )
    assert result["steps"] == ["reader", "editor"]
    assert result["outputs"] == ["reader.json", "editor.json", "handoff.json"]
    reader_prompt, editor_prompt = [c.args[0].initial_message for c in engine.start.await_args_list]
    assert "private brief" not in reader_prompt
    assert "private brief" in editor_prompt
    assert "reader reaction" in editor_prompt
    assert "fresh cold reading" in result["handoff"]["material_seen"]


@pytest.mark.parametrize(
    "changes",
    [
        {"origin": " "},
        {"material_seen": []},
        {"material_seen": [" "]},
        {"perspective": ""},
        {"revision": "unknown"},
        {"report": EDIT},
    ],
)
def test_incomplete_or_wrong_kind_of_reading(changes: dict) -> None:
    with pytest.raises(ValidationError):
        lib.DiagnoseRequest.model_validate({"text": TEXT, "reading": {**ORIGIN, "report": READ, **changes}})


@pytest.mark.parametrize(
    "request_cls",
    [lib.ColdReadRequest, lib.AssessRequest, lib.CritiqueRequest, lib.DraftRequest, lib.PitchRequest, lib.WriteRequest],
)
def test_no_external_reading_in_signatures_that_forbid_it(request_cls: type[BaseModel]) -> None:
    with pytest.raises(ValidationError):
        request_cls.model_validate({"text": TEXT, "reading": {**ORIGIN, "report": READ}})


def test_redraft_requires_direction_or_findings() -> None:
    with pytest.raises(ValidationError, match="Supply"):
        lib.RedraftRequest.model_validate({"text": TEXT})


async def test_external_reports_bound_to_exact_text(tmp_path: Path) -> None:
    cases: list[tuple[Any, Any, str, dict[str, Any]]] = [
        (lib.DiagnoseRequest, lib.diagnose, "reading", READ),
        (lib.RedraftRequest, lib.redraft, "editorial", EDIT),
    ]
    for request_cls, runner, field, report in cases:
        payload = {"text": TEXT, field: {**ORIGIN, "report": report}}
        with pytest.raises(ValidationError, match="revision mismatch"):
            request_cls.model_validate({**payload, "text": TEXT.strip()})
        brief = request_cls.model_validate(payload)
        brief.text = TEXT.replace("\r\n", "\n")
        engine = engine_for(EDIT)
        with pytest.raises(TwiceToldError, match="revision mismatch"):
            await runner(brief, tmp_path, intelligence=engine)
        engine.start.assert_not_awaited()
