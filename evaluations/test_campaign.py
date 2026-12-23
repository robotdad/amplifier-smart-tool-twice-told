"""Offline rehearsal of the chat, library and all evaluation checkpoints."""

import json
from pathlib import Path
import re
import runpy
from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest

from twice_told.intelligence.schemas import AgentRequest, AgentResult

c = runpy.run_path(str(Path(__file__).with_name("campaign.py")))
Row = dict[str, Any]
MODEL = "github-copilot/"
SAMPLE: Row = {
    "assignments": [{"writer": MODEL + "writer", "premise": "Test premise.", "early": True}],
    "simulator": MODEL + "user",
    "judges": [MODEL + "j", MODEL + "k"],
    "annotators": [MODEL + "a", MODEL + "b"],
}
NOTE = "PRIVATE draft note"
WISH = "More time here, please."


def body(label: str) -> str:
    return label + " " + "The first word in this sentence is a definite article. " * 7


class Fake:
    implementation = "test"

    def __init__(self) -> None:
        self.calls: list[AgentRequest] = []
        self.written = 0

    def preflight(self) -> None:
        pass

    async def receipts(self) -> None:
        pass

    async def start(self, request: AgentRequest, follow_up: Any = None) -> Mock:
        self.calls.append(request)
        assert request.text_only
        assert not request.resume
        text = ""
        output = None
        if follow_up:
            assert request.model == MODEL + "writer"
            message = await follow_up("Test\n\n" + body("initial"))
            assert message == WISH + "\n\n" + c["FOLLOW"]
            text = "Test\n\n" + body("final")
        elif request.model == MODEL + "user":
            assert "initial" in request.initial_message
            assert NOTE not in request.initial_message
            output = {"category": "moment", "anchor": "first word", "preference": WISH}
        elif request.model == MODEL + "writer":
            assert request.output_schema
            props = request.output_schema["properties"]
            if "conviction" in props:
                output = {"conviction": "plan only", "first_path": "a", "second_path": "b", "recommendation": "a"}
            elif "body" in props:
                self.written += 1
                output = {
                    "title": "Test",
                    "body": body("draft" if self.written == 1 else "story"),
                    "author_decisions": NOTE,
                }
            elif "blocking_issues" in props:
                output = {"experience": "read", "retelling": "test", "preserve": "test", "blocking_issues": []}
            else:
                output = {"assessment": "fine", "protect": "test", "priorities": []}
        else:
            assert NOTE not in request.initial_message
            assert WISH not in request.initial_message
            data = json.loads(request.initial_message.splitlines()[-1])
            if request.model in SAMPLE["annotators"]:
                labels = [f"{i} E P1" for i in range(1, len(data["story"]) + 1)]
                text = "\n".join(labels)
                output = {"labels": labels}
            elif "checks" in data:
                text = json.dumps(
                    {"checks": [{"unit": 1, "status": "supported", "why": "present"} for _ in data["checks"]]}
                )
            else:
                assert "promise" not in data["criteria"]
                text = json.dumps(
                    {"reservation": "none", **{k: {"score": 6, "unit": 1, "why": "test"} for k in data["criteria"]}}
                )
        return Mock(result=AsyncMock(return_value=AgentResult(text=text, output=output)))


def fake_parser(root: Path, texts: dict[str, Row], cells: list[Row]) -> tuple[list[Row], list[Row]]:
    packets = []
    measured = []
    c["freeze"](root / "parser.json", {"version": "test"})
    for t in texts.values():
        hashes = {field + "_hash": c["OFFLINE"]["digest"](t[field]) for field in ("body", "pitch")}
        packets.append(t | hashes | {"units": [[0, len(t["body"])]], "anchors": [[0, len(t["pitch"])]]})
        measures = {k: 1.0 for _, *group in c["load"](c["HERE"] / "definitions.json") for k, *_rest in group}
        measured.append(t | hashes | {"measures": measures})
    return packets, measured


@pytest.mark.parametrize(("early", "development"), [(False, False), (True, True)])
async def test_rehearsal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, early: bool, development: bool) -> None:
    fake = Fake()
    namespace = c["generate"].__globals__
    monkeypatch.setitem(namespace, "Recorded", lambda *args: fake)
    monkeypatch.setitem(namespace, "process", fake_parser)
    for mod, name in [("LABEL", "annotate"), ("JUDGE", "judge")]:
        monkeypatch.setitem(c[mod][name].__globals__, "select_intelligence", lambda *args: (fake, ""))
    plan = c["Plan"].model_validate(
        SAMPLE | {"development": development, "assignments": [SAMPLE["assignments"][0] | {"early": early}]}
    )
    manifest = c["initialize"](tmp_path, plan)
    await c["generate"](tmp_path, plan, manifest)
    await c["generate"](tmp_path, plan, manifest)
    assert len(fake.calls) == 7 + int(development)  # the second chat turn uses the first session
    prompts = [r.initial_message for r in fake.calls if r.model == MODEL + "writer"]
    assert sum(NOTE in m for m in prompts) == 1
    assert sum("plan only" in m for m in prompts) == int(development)
    assert all(WISH not in m for m in prompts)
    c["prepare"](tmp_path, plan, manifest)
    c["check"](tmp_path, plan, manifest)
    before = len(fake.calls)
    await c["score"](tmp_path, plan, 2)
    await c["score"](tmp_path, plan, 2)
    assert len(fake.calls) - before == manifest["calls"]["evaluation_calls"] == (80 if early else 40)
    c["report"](tmp_path, plan)
    assert (tmp_path / "report" / "C" / "index.html").exists()
    assert (tmp_path / "report" / "B" / "index.html").exists() == early
    assert WISH in (tmp_path / "report" / "index.html").read_text(encoding="utf8")
    assert WISH not in (tmp_path / "report" / "C" / "index.html").read_text(encoding="utf8")
    with pytest.raises(ValueError, match="Changed frozen"):
        c["initialize"](tmp_path, plan.model_copy(update={"development": not development}))
    (tmp_path / "packet.json").write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Changed frozen"):
        c["check"](tmp_path, plan, manifest)


def test_reject_duplicate_and_check_budget() -> None:
    with pytest.raises(ValueError, match="Repeated assignment"):
        c["Plan"].model_validate(SAMPLE | {"assignments": SAMPLE["assignments"] * 2})
    cells = [SAMPLE["assignments"][0] | {"replicate": i + 1} for i in range(6)]
    plan = c["Plan"].model_validate(SAMPLE | {"assignments": cells})
    assert c["budget"](plan) == {
        "assignments": 6,
        "early": 6,
        "measured": 24,
        "workflow_calls": 48,
        "evaluation_calls": 480,
    }


@pytest.mark.parametrize(
    ("text", "runs"),
    [
        ("the bell sounds once then the bell sounds once", 1),
        ('"the bell sounds" then the bell sounds', 0),
        ("Elm road curves then Elm road curves", 0),
        ("Elm road led north then Elm road led north", 1),
        ("the bell sounds " + "gone " * 51 + "the bell sounds", 0),
    ],
)
def test_recurrence(text: str, runs: int) -> None:
    class Token(str):
        idx: int
        pos_: str

    class Doc(list[Token]):
        text: str

    doc = Doc()
    doc.text = text
    for m in re.finditer(r"\w+", text):
        t = Token(m[0])
        t.idx = m.start()
        t.pos_ = "PROPN" if t == "Elm" else "NOUN" if t in {"bell", "road"} else "DET"
        doc.append(t)
    assert c["OFFLINE"]["local_returns"](doc) == pytest.approx(1000 * runs / len(doc))
