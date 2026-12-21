from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from pydantic import ValidationError
import pytest

from twice_told import lib
from twice_told.intelligence.schemas import AgentResult
from twice_told.schemas import TwiceToldError

TEXT = "The raft\r\n\r\nAn oar floated by. "
REVISION = sha256(TEXT.encode()).hexdigest()
READ = {"retelling": "lost oar", "experience": "reader reaction", "blocking_issues": [], "preserve": "oar"}
EDIT = {"protect": "oar", "assessment": "editor advice", "priorities": []}
STORY = {"title": "Adrift", "body": "An oar passed.", "author_decisions": "kept the oar"}
ORIGIN = {"origin": "Reader A", "perspective": "sailor", "material_seen": ["text"], "revision": REVISION}


def engine_for(output: dict) -> Mock:
    engine = Mock(implementation="test")
    engine.start = AsyncMock(side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=output)))])
    return engine


@pytest.mark.parametrize("include_reading", [True, False])
async def test_separate_calls_round_trip(tmp_path: Path, include_reading: bool) -> None:
    reader = engine_for(READ)
    cold = lib.Commission.model_validate(
        {
            "mode": "cold-read",
            "text": TEXT,
            "roles": {
                "reader": {"name": "Reader A", "perspective": "sailor"},
                "writer": {"name": "Ann", "perspective": "private writer plan"},
            },
        }
    )
    response = await lib.commission(cold, tmp_path / "read", intelligence=reader)
    reading = response["handoff"]
    assert reading == {**ORIGIN, "material_seen": ["audience text"], "report": READ}
    assert reading == json.loads((tmp_path / "read/handoff.json").read_bytes())
    assert response["steps"] == ["reader"]
    assert "private writer plan" not in reader.start.await_args.args[0].initial_message
    editor = engine_for(EDIT)
    diagnose = lib.Commission(mode="diagnose", text=TEXT, reading=reading)
    result = await lib.commission(diagnose, tmp_path / "edit", intelligence=editor)
    assert result["steps"] == ["editor"]
    assert "reader reaction" in editor.start.await_args.args[0].initial_message
    assert "Test the scene as lived" in editor.start.await_args.args[0].initial_message
    assert result["handoff"] == json.loads((tmp_path / "edit/handoff.json").read_bytes())
    assert result["handoff"]["report"] == EDIT
    assert "reading from Reader A" in result["handoff"]["material_seen"]
    writer = engine_for(STORY)
    request = lib.Commission(
        mode="redraft",
        text=TEXT,
        direction="keep it spare",
        editorial=result["handoff"],
        reading=reading if include_reading else None,
    )
    draft = await lib.commission(request, tmp_path / "write", intelligence=writer)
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
    assert await lib.commission(request, tmp_path / "write", intelligence=writer) == draft
    writer.start.assert_awaited_once()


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
        lib.Commission.model_validate(
            {"mode": "diagnose", "text": TEXT, "reading": {**ORIGIN, "report": READ, **changes}}
        )


@pytest.mark.parametrize("mode", ["cold-read", "edit", "revise", "draft", "pitch"])
def test_no_external_reports_in_managed_or_blind_modes(mode: str) -> None:
    with pytest.raises(ValidationError, match="accept a reading"):
        lib.Commission.model_validate({"mode": mode, "text": TEXT, "reading": {**ORIGIN, "report": READ}})


@pytest.mark.parametrize("mode", ["diagnose", "redraft"])
def test_no_implicit_commission_of_missing_reports(mode: str) -> None:
    with pytest.raises(ValidationError, match="Supply"):
        lib.Commission.model_validate({"mode": mode, "text": TEXT})


async def test_external_reports_bound_to_exact_text(tmp_path: Path) -> None:
    for mode, field, report in (("diagnose", "reading", READ), ("redraft", "editorial", EDIT)):
        payload = {"mode": mode, "text": TEXT, field: {**ORIGIN, "report": report}}
        with pytest.raises(ValidationError, match="revision mismatch"):
            lib.Commission.model_validate({**payload, "text": TEXT.strip()})
        brief = lib.Commission.model_validate(payload)
        brief.text = TEXT.replace("\r\n", "\n")
        engine = engine_for(EDIT)
        with pytest.raises(TwiceToldError, match="revision mismatch"):
            await lib.commission(brief, tmp_path, intelligence=engine)
        engine.start.assert_not_awaited()
