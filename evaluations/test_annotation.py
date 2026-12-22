"""Control cases for annotations without a provider call."""

import json
from pathlib import Path
import runpy
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

module = runpy.run_path(str(Path(__file__).with_name("annotate.py")))


def example() -> dict[str, Any]:
    return {
        "id": "blind-id",
        "writer": "hidden-writer",
        "arm": "hidden-arm",
        "premise": "hidden-premise",
        "body": "She left. It rained.",
        "pitch": "She leaves.",
        "units": [[0, 9], [10, 20]],
        "anchors": [[0, 11]],
        "pitch_hash": "same",
        "replicate": "1",
    }


def test_blind_prompt_and_anchor_check() -> None:
    r = example()
    message = module["prompt"](r)
    assert "hidden-" not in message
    assert "blind-id" not in message
    assert "1 She left." in message
    assert module["parse_labels"](r, ["1 E P1", "2 B N"]) == [["E", "P1"], ["B", "N"]]
    for invalid in (["1 E P2", "2 E A"], ["1 E A"], ["1 E A", "1 E A"], ["1 X A", "2 B N"]):
        with pytest.raises(ValueError, match=r"position|Expected"):
            module["parse_labels"](r, invalid)


def test_agreement_denominators() -> None:
    items = [
        {"a": ["E", "P1"], "b": ["E", "P2"]},
        {"a": ["I", "A"], "b": ["B", "N"]},
        {"a": ["B", "N"], "b": ["B", "N"]},
        {"a": ["I", "A"], "b": ["I", "P1"]},
    ]
    result = module["concordance"](items)
    assert result["mode"]["matches"] == 3
    assert result["joint"]["matches"] == 2
    assert result["event"]["matches"] == 3
    assert result["source"]["n"] == 2
    assert result["source"]["percent"] == 50
    assert result["anchor"]["matches"] == 0
    assert module["agreement"]([])["percent"] is None
    assert module["agreement"]([("E", "E")])["kappa"] is None
    assert module["agreement"]([("I", "E"), ("E", "I")])["kappa"] == -1


def test_details_share_an_anchor_with_plain_retentions() -> None:
    assert module["parse_labels"](example(), ["1 E D1", "2 I N"])[0][1] == "D1"
    for value in ("D", "D0", "D2"):
        with pytest.raises(ValueError, match="position"):
            module["parse_labels"](example(), [f"1 E {value}", "2 I N"])
    labels = [["E", "A"], ["E", "D1"], ["B", "P1"], ["B", "N"], ["U", "U"]]
    profile = module["profile"](labels)
    assert profile["eligible"] == 3
    assert profile["added"] == pytest.approx(100 / 3)
    assert profile["detail"] == pytest.approx(100 / 3)
    assert profile["elaboration"] == 50
    result = module["concordance"]([{"a": ["E", "D1"], "b": ["E", "P1"]}, {"a": ["E", "D1"], "b": ["E", "A"]}])
    assert result["source"]["matches"] == 0
    assert result["anchor"]["matches"] == 1
    assert result["independent"]["matches"] == 1
    assert result["detail"]["n"] == 1
    assert result["new_vs_detail"]["n"] == 1
    assert result["event"]["matches"] == 2


def test_response_transport_and_sensitivity() -> None:
    assert module["text_labels"]('{"labels":["1 E P1","2 E A"]}') == ["1 E P1", "2 E A"]
    assert module["text_labels"]("1 E P1\n2 E A") == ["1 E P1", "2 E A"]
    r = example() | {"body": '"Yes." He sat still.', "units": [[0, 6], [7, 20]]}
    result = module["sensitivity"](r, [["E", "A"], ["B", "N"]])
    assert result["unquoted_E"] == 0
    assert result["weighted_E"] == 25
    assert result["unquoted_added"] is None


def test_transition_boundaries() -> None:
    f = module["profile"]
    assert f([["E", "A"], ["U", "U"], ["I", "N"]])["EI"] is None
    assert f([["B", "N"]])["added"] is None
    assert f([["E", "A"], ["I", "N"], ["E", "P1"]])["EI"] == 100


async def test_offline_run_and_reuse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner = module["annotate"]
    if "text_only" not in runner.__globals__["AgentRequest"].model_fields:
        with pytest.raises(RuntimeError, match="text-only"):
            await runner(tmp_path / "packet.json", tmp_path, ["model1", "model2"], "amplifier-agent", "low", 1)
        return
    agent = SimpleNamespace(
        implementation="mock",
        start=AsyncMock(
            return_value=SimpleNamespace(
                result=AsyncMock(return_value=SimpleNamespace(error=None, output={"labels": ["1 E P1", "2 E A"]}))
            )
        ),
    )
    monkeypatch.setitem(runner.__globals__, "select_intelligence", lambda *args: (agent, args[2]))
    packet = tmp_path / "packet.json"
    out = tmp_path / "first"
    with packet.open("w", encoding="utf8") as f:
        json.dump({"rows": [example(), example() | {"id": "second", "arm": "other"}]}, f)
    args = (["model1", "model2"], "amplifier-agent", "low", 2)
    await runner(packet, out, *args)
    await runner(packet, out, *args)
    assert agent.start.await_count == 4
    assert agent.start.await_args.args[0].text_only
    second = tmp_path / "second"
    await runner(packet, second, *args, second_effort="medium", reuse=out)
    assert agent.start.await_count == 6
    module["summarize"](packet, second, "hidden-arm")
    report = module["load_json"](second / "analysis.json")
    assert report["overall"]["source"]["n"] == 4
    assert report["comparisons"][0]["delta"] == 0
    assert {g["field"] for g in report["groups"]} == {"writer", "family", "premise"}
    assert (second / "contrasts.csv").is_file()
    with pytest.raises(ValueError, match="Protocol changed"):
        await runner(packet, second, *args)
