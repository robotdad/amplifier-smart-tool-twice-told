from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import AsyncMock, Mock

from pydantic import ValidationError
import pytest

from twice_told import lib
from twice_told.intelligence.schemas import AgentResult
from twice_told.schemas import TwiceToldError

STORY = "Uma waved.\r\nThe tram went on."
READ = {"experience": "I felt stranded", "findings": ["Wave unseen?"], "protect": "economy"}
EDIT = {"experience": "No sight line", "findings": ["No stop?"], "protect": "distance"}
ANSWERS = {"replies": [{"id": "E1", "response": "express"}, {"id": "R1", "response": "wave goodbye"}]}
DECISION = {
    "id": "R1",
    "possibility": "she is leaving",
    "persuasion": "single gesture",
    "effect": "momentary loss",
    "disposition": "retain-risk",
    "advice": "keep ambiguity",
}
VERDICT = {"replies": [DECISION, {**DECISION, "id": "E1", "disposition": "test", "advice": "add a sign"}]}
PRIORITY = {
    "choice": "E1",
    "reason": "The missing stop affects how the wave reads.",
    "experiment": "Compare with a stop sign in view.",
    "protect": "her ambiguous gesture",
    "reconsider_if": "readers already expect the tram to stop",
}


def fake(*values: dict) -> Mock:
    provider = Mock(implementation="fixture")
    provider.start = AsyncMock(
        side_effect=[Mock(result=AsyncMock(return_value=AgentResult(output=item))) for item in values]
    )
    return provider


async def test_challenge_keeps_dissent_and_isolates_turns(tmp_path: Path) -> None:
    q = lib.Commission.model_validate(
        {
            "text": STORY,
            "mode": "challenge",
            "roles": {j: {"name": j, "model": j} for j in ("reader", "editor", "writer")},
        }
    )
    provider = fake(READ, EDIT, ANSWERS, VERDICT, PRIORITY)
    result = await lib.commission(q, tmp_path, intelligence=provider)
    assert result["steps"] == ["reader", "editor", "writer", "decision", "priority"]
    requests = [c.args[0] for c in provider.start.await_args_list]
    assert all(r.text_only and r.resume is None for r in requests)
    assert [r.model for r in requests] == ["reader", "editor", "writer", "editor", "editor"]
    prompts = [r.initial_message for r in requests]
    assert "I felt stranded" not in prompts[0]
    assert "I felt stranded" in prompts[1]
    assert "No sight line" not in prompts[1]
    assert "No sight line" in prompts[2]
    assert "wave goodbye" not in prompts[2]
    assert "wave goodbye" in prompts[3]
    assert "add a sign" not in prompts[3]
    assert "add a sign" in prompts[4]
    assert "Wave unseen?" in prompts[4]
    assert "wave goodbye" in prompts[4]
    assert result["revision"] == sha256(STORY.encode()).hexdigest()
    assert result["findings"]["R1"] == {
        "original": "Wave unseen?",
        "source": "reader",
        "response": "wave goodbye",
        "judgment": DECISION,
    }
    report = result["handoff"]["report"]
    assert len(report["priorities"]) == 1
    assert PRIORITY["experiment"] in report["priorities"][0]
    assert PRIORITY["reconsider_if"] in report["priorities"][0]
    ledger = json.loads((tmp_path / "findings.json").read_bytes())
    assert json.loads(report["assessment"]) == ledger
    assert ledger["findings"] == result["findings"]
    assert result["priority"] == ledger["priority"] == PRIORITY
    assert ledger["turns"][-1]["material_seen"] == ["manuscript", "reader", "editor", "writer", "decision"]
    assert ledger["turns"][0]["material_seen"] == ["manuscript"]
    assert all((tmp_path / p).exists() for p in result["outputs"])
    assert await lib.commission(q, tmp_path, intelligence=fake()) == result
    lib.Commission(mode="redraft", text=STORY, editorial=result["handoff"])
    with pytest.raises(ValidationError, match="revision mismatch"):
        lib.Commission(mode="redraft", text=STORY + " ", editorial=result["handoff"])


@pytest.mark.parametrize("ids", [[], ["R1"], ["R1", "R1"], ["R1", "E1", "E2"]])
@pytest.mark.parametrize("stage", ["writer", "decision"])
async def test_missing_unknown_or_duplicate_replies_recover(tmp_path: Path, ids: list[str], stage: str) -> None:
    q = lib.Commission(mode="challenge", text=STORY)
    good: list[dict] = [READ, EDIT, ANSWERS, VERDICT, PRIORITY]
    n = 2 if stage == "writer" else 3
    invalid = {"replies": [{**good[n]["replies"][0], "id": key} for key in ids]}
    with pytest.raises(TwiceToldError, match="every supplied finding"):
        await lib.commission(q, tmp_path, intelligence=fake(*good[:n], invalid))
    assert not (tmp_path / f"{stage}.json").exists()
    assert not (tmp_path / "result.json").exists()
    before = (tmp_path / "reader.json").read_bytes()
    resumed = fake(*good[n:])
    result = await lib.commission(q, tmp_path, intelligence=resumed)
    assert resumed.start.await_count == 5 - n
    assert (tmp_path / "reader.json").read_bytes() == before
    assert result["status"] == "complete"


async def test_no_objection_needs_no_defense(tmp_path: Path) -> None:
    q = lib.Commission(mode="challenge", text=STORY)
    empty = {**READ, "findings": []}
    result = await lib.commission(q, tmp_path, intelligence=fake(empty, empty))
    assert result["steps"] == ["reader", "editor"]
    assert result["findings"] == {}
    assert result["priority"] is None
    assert result["handoff"]["report"]["priorities"] == []
    with pytest.raises(ValidationError):
        lib.Commission(mode="challenge", text=STORY, direction="explain the wave")


async def test_attributed_objection_waits_until_discovery(tmp_path: Path) -> None:
    prior = {
        "origin": "Outside reader",
        "material_seen": ["manuscript"],
        "perspective": "commuter",
        "revision": sha256(STORY.encode()).hexdigest(),
        "report": {"note": "Missing conductor"},
    }
    request = {"mode": "challenge", "text": STORY, "objections": [prior]}
    q = lib.Commission.model_validate(request)
    empty = {**READ, "findings": []}
    provider = fake(
        empty,
        empty,
        {"replies": [{"id": "P1", "response": "driver only"}]},
        {"replies": [{**DECISION, "id": "P1", "disposition": "answered"}]},
    )
    result = await lib.commission(q, tmp_path, intelligence=provider)
    assert ["Missing conductor" in c.args[0].initial_message for c in provider.start.await_args_list] == [
        False,
        False,
        True,
        True,
    ]
    assert result["findings"]["P1"]["attribution"]["origin"] == "Outside reader"
    assert result["handoff"]["report"]["priorities"] == []
    assert result["findings"]["P1"]["judgment"]["disposition"] == "answered"
    assert result["priority"] is None
    assert result["steps"][-1] == "decision"
    with pytest.raises(ValidationError, match="revision mismatch"):
        lib.Commission.model_validate({**request, "text": STORY.strip() + "!"})
    with pytest.raises(ValidationError, match="Only challenge"):
        lib.Commission.model_validate({**request, "mode": "assess"})


@pytest.mark.parametrize(
    "bad",
    [
        {"choice": "R1"},
        {"choice": "E9"},
        {"choice": "none"},
        {"choice": "E1,R1"},
        {"experiment": " "},
        {"reason": " "},
        {"protect": " "},
        {"reconsider_if": " "},
        {"second": "R1"},
    ],
)
async def test_retry_only_invalid_priority(tmp_path: Path, bad: dict) -> None:
    q = lib.Commission(mode="challenge", text=STORY)
    with pytest.raises(TwiceToldError, match="Cannot complete"):
        await lib.commission(q, tmp_path, intelligence=fake(READ, EDIT, ANSWERS, VERDICT, {**PRIORITY, **bad}))
    assert not (tmp_path / "priority.json").exists()
    assert not (tmp_path / "handoff.json").exists()
    frozen = (tmp_path / "decision.json").read_bytes()
    engine = fake({**PRIORITY, "choice": "none", "experiment": ""})
    result = await lib.commission(q, tmp_path, intelligence=engine)
    assert engine.start.await_count == 1
    assert (tmp_path / "decision.json").read_bytes() == frozen
    assert result["priority"]["choice"] == "none"
    assert result["handoff"]["report"]["priorities"] == []
    assert result["findings"]["E1"]["judgment"]["disposition"] == "test"


async def test_one_priority_keeps_other_candidates(tmp_path: Path) -> None:
    q = lib.Commission(mode="challenge", text=STORY)
    candidates = {"replies": [{**item, "disposition": "test"} for item in VERDICT["replies"]]}
    result = await lib.commission(q, tmp_path, intelligence=fake(READ, EDIT, ANSWERS, candidates, PRIORITY))
    assert len(result["handoff"]["report"]["priorities"]) == 1
    assert result["priority"]["choice"] == "E1"
    assert result["findings"]["R1"]["judgment"]["disposition"] == "test"
    assert result["findings"]["R1"]["original"] == READ["findings"][0]
    redraft = lib.Commission(mode="redraft", text=STORY, editorial=result["handoff"], length="natural")
    writer = fake({"title": "The stop", "body": STORY, "author_decisions": "Kept the gesture"})
    await lib.commission(redraft, tmp_path / "new", intelligence=writer)
    prompt = writer.start.await_args.args[0].initial_message
    assert "Only the selected priority" in prompt
    assert PRIORITY["experiment"] in prompt
    assert "Wave unseen?" in prompt


async def test_old_challenge_directory_is_preserved(tmp_path: Path) -> None:
    q = lib.Commission(mode="challenge", text=STORY)
    provider = fake()
    old = tmp_path / "request.json"
    old.write_bytes(b'{"brief":{"mode":"challenge"}}')
    with pytest.raises(TwiceToldError, match="new directory"):
        await lib.commission(q, tmp_path, intelligence=provider)
    provider.start.assert_not_called()
    assert old.read_bytes() == b'{"brief":{"mode":"challenge"}}'


async def test_independent_editor_only_sees_manuscript(tmp_path: Path) -> None:
    q = lib.Commission(mode="challenge", discovery="independent", text=STORY)
    provider = fake(READ, EDIT, ANSWERS, VERDICT, PRIORITY)
    result = await lib.commission(q, tmp_path, intelligence=provider)
    prompts = [c.args[0].initial_message for c in provider.start.await_args_list]
    assert "I felt stranded" not in prompts[1]
    assert "Wave unseen?" not in prompts[1]
    assert "No sight line" in prompts[2]
    assert "I felt stranded" in prompts[2]
    record = json.loads(result["handoff"]["report"]["assessment"])
    assert record["discovery"] == "independent"
    assert record["turns"][1]["material_seen"] == ["manuscript"]
    assert result["steps"] == ["reader", "editor", "writer", "decision", "priority"]


async def test_huddle_separates_reports_and_surfaces_dissent(tmp_path: Path) -> None:
    prior = {
        "origin": "Dana",
        "perspective": "visitor",
        "material_seen": ["story"],
        "revision": sha256(STORY.encode()).hexdigest(),
        "report": {"note": "Other platform"},
    }
    q = lib.Commission.model_validate(
        {
            "mode": "challenge",
            "text": STORY,
            "discovery": "huddle",
            "objections": [prior],
            "roles": {j: {"model": j, "perspective": "lens of " + j} for j in ("reader", "editor", "writer")},
        }
    )
    question = {"comment": "Can the driver see her?", "findings": ["Glare from glass"]}
    reply = {"comment": "No glass is mentioned.", "findings": ["Ambiguous destination"]}
    keys = ["R1", "E1", "Q1", "H1", "P1"]
    responses = {"replies": [{"id": k, "response": "reply for " + k} for k in reversed(keys)]}
    rulings = {"replies": [{**DECISION, "id": k, "disposition": "test" if k == "H1" else "answered"} for k in keys]}
    engine = fake(READ, EDIT, question, reply, responses, rulings, {**PRIORITY, "choice": "H1"})
    result = await lib.commission(q, tmp_path, intelligence=engine)
    assert result["steps"] == ["reader", "editor", "question", "reply", "writer", "decision", "priority"]
    calls = [c.args[0] for c in engine.start.await_args_list]
    assert all(r.text_only and r.resume is None for r in calls)
    assert [r.model for r in calls] == ["reader", "editor", "reader", "editor", "writer", "editor", "editor"]
    prompts = [r.initial_message for r in calls]
    assert "lens of editor" not in prompts[0]
    assert "lens of reader" not in prompts[1]
    assert "Wave unseen?" not in prompts[1]
    assert "Wave unseen?" in prompts[2]
    assert "No sight line" in prompts[2]
    assert "Can the driver see her?" in prompts[3]
    assert "No glass is mentioned" not in prompts[3]
    assert all("Other platform" not in p for p in prompts[:4])
    assert all("Other platform" in p and "No glass is mentioned" in p for p in prompts[4:])
    assert "reply for Q1" not in prompts[4]
    assert "reply for Q1" in prompts[5]
    assert set(result["findings"]) == set(keys)
    assert result["findings"]["Q1"]["source"] == "question"
    assert result["findings"]["H1"]["response"] == "reply for H1"
    assert result["priority"]["choice"] == "H1"
    record = json.loads((tmp_path / "findings.json").read_bytes())
    assert record == json.loads(result["handoff"]["report"]["assessment"])
    assert record["reader"] == READ
    assert record["editor"] == EDIT
    assert record["question"] == question
    assert record["reply"] == reply
    assert [t["material_seen"] for t in record["turns"][:4]] == [
        ["manuscript"],
        ["manuscript"],
        ["manuscript", "reader", "editor"],
        ["manuscript", "reader", "editor", "question"],
    ]
    assert all((tmp_path / name).exists() for name in result["outputs"])
    assert await lib.commission(q, tmp_path, intelligence=fake()) == result


async def test_exchange_can_add_nothing_and_retry_without_changing_reports(tmp_path: Path) -> None:
    q = lib.Commission(mode="challenge", text=STORY, discovery="huddle")
    empty = {**READ, "findings": []}
    question = {"comment": "Did the wave matter?", "findings": []}
    reply = {"comment": "I liked it.", "findings": []}
    with pytest.raises(TwiceToldError, match="Cannot complete"):
        await lib.commission(q, tmp_path, intelligence=fake(empty, empty, question, {**reply, "findings": ["a", "b"]}))
    assert not (tmp_path / "reply.json").exists()
    engine = fake(reply)
    result = await lib.commission(q, tmp_path, intelligence=engine)
    assert result["steps"] == ["reader", "editor", "question", "reply"]
    assert engine.start.await_count == 1
    assert result["findings"] == {}
    assert result["priority"] is None
    with pytest.raises(ValidationError, match="Only challenge"):
        lib.Commission(mode="assess", text=STORY, discovery="huddle")
    with pytest.raises(TwiceToldError, match="new directory"):
        await lib.commission(
            lib.Commission(mode="challenge", text=STORY, discovery="independent"), tmp_path, intelligence=fake()
        )
