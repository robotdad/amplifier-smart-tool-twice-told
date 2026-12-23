"""Offline checks for the final report step."""

from copy import deepcopy
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

module = runpy.run_path(str(Path(__file__).with_name("summarize.py")))
Row = dict[str, Any]


def sample() -> Row:
    def story(length: int) -> Row:
        return {
            "body": "private manuscript",
            "pitch": "private pitch",
            "title": "private title",
            "requests": {"craft": "private prompt"},
            "scores": [],
            "measures": {"sent": length},
            "annotations": [dict.fromkeys(module["SEMANTIC"], 12.5) for _ in range(2)],
        }

    return {
        "run": {
            "notes": {"intent": "private intent"},
            "works": 2,
            "scored": 0,
            "writers": 1,
            "pitches": 1,
            "premises": 1,
            "readings": 0,
            "audits": 0,
        },
        "summary": {"criteria": {}, "audit": {}, "queue": {"example": "private id"}},
        "pairs": [{"base": "private id", "other": "other id"}],
        "stories": {"private id": story(15), "other id": story(10)},
        "agreement": {},
        "definitions": [["Length", ["sent", "Words per sentence", "description"]]],
    }


def test_only_aggregates() -> None:
    inputs = sample()
    original = deepcopy(inputs)
    facts = module["facts"](inputs)
    assert inputs == original
    assert "private" not in json.dumps(facts)
    assert facts["text.sent"]["change"] == -5
    assert module["paired"]([(2, None), (None, 1)]) == {"matches": 0}
    assert module["paired"]([(1, 2), (4, 4), (6, 3)])["tied"] == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"text": "Rank this", "evidence": ["missing"]},
        {"text": "99 points", "evidence": ["coverage"]},
        {"text": "ok", "evidence": ["coverage"], "score": 2},
    ],
)
def test_reject_unsupported_outputs(bad: Row) -> None:
    with pytest.raises(ValueError, match=r"Expected|Missing or invalid"):
        module["validate"](dict.fromkeys(module["PARTS"], bad), {"coverage": {}})


@pytest.mark.asyncio
async def test_replay_with_no_model_and_no_mutation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = sample()
    source = tmp_path / "index.html"
    module["report"]["render"](data, tmp_path)
    answer = {part: {"text": "Check another sample.", "evidence": ["coverage"]} for part in module["PARTS"]}
    engine = SimpleNamespace(
        implementation="fake",
        start=AsyncMock(
            return_value=SimpleNamespace(
                result=AsyncMock(return_value=SimpleNamespace(output=answer, error=None, cancelled=False))
            )
        ),
    )
    finish = module["finish"]
    monkeypatch.setitem(finish.__globals__, "select_intelligence", lambda *_args: (engine, "fake"))
    first = tmp_path / "first"
    second = tmp_path / "second"
    await finish(source, first, None, None, "amplifier-agent", None, None)
    request = engine.start.await_args.args[0]
    assert request.text_only
    assert "private" not in request.initial_message
    assert engine.start.await_count == 1
    await finish(source, second, None, first / "commentary.json", "amplifier-agent", None, None)
    assert engine.start.await_count == 1
    assert (first / "index.html").read_bytes() == (second / "index.html").read_bytes()
    copy = module["saved"](second / "index.html")
    assert copy.pop("interpretation")["answer"] == answer
    assert copy == data
    assert module["saved"](source) == data
    with source.open("a", encoding="utf8") as f:
        f.write("changed")
    with pytest.raises(ValueError, match="Changed report"):
        await finish(source, tmp_path / "third", None, first / "commentary.json", "amplifier-agent", None, None)
    assert engine.start.await_count == 1


def test_calibration_brief_uses_only_shared_diagnostics() -> None:
    data = sample()
    assert module["briefing"](module["facts"](data))[0] == "writing-report-1"
    data["maximum_score"] = 10
    data["calibration"] = {"five": {"voice": {"ties": 1}, "use": {}}, "ten": {"voice": {"ties": 0}, "fidelity": {}}}
    evidence = module["facts"](data)
    assert module["briefing"](evidence)[0] == "writing-calibration-1"
    assert evidence["calibration.voice"]["five"]["ties"] == 1
    assert evidence["calibration.voice"]["ten"]["ties"] == 0
    assert "calibration.fidelity" not in evidence
    assert "calibration.use" not in evidence
    assert "private" not in json.dumps(evidence)
