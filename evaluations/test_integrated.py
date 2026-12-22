"""Offline checks for blind presentation, identity, isolation and diagnostic independence."""

from hashlib import sha256
import json
from pathlib import Path
import runpy
from typing import Any

import pytest

module = runpy.run_path(str(Path(__file__).with_name("integrate.py")))
reading = module["judging"]
Row = dict[str, Any]


def fixtures() -> tuple[Row, Row]:
    works = {}
    stories = {}
    for s in ("baseline-hidden", "candidate-hidden"):
        body = "A bell rang." if s == "baseline-hidden" else "The room was empty."
        h = sha256(body.encode()).hexdigest()
        works[s] = {
            "id": s,
            "body": body,
            "body_hash": h,
            "pitch": "private pitch",
            "pitch_hash": sha256(b"private pitch").hexdigest(),
            "arm": "Generic" if s == "baseline-hidden" else "Twice Told",
            "writer": "anonymous-writer",
            "premise": "p",
            "units": [[0, len(body)]],
            "replicate": "1",
        }
        stories[s] = {
            "title": "A title",
            "body_hash": h,
            "checks": ["A bell is heard."],
            "words": 999,
            "brief": "a short story",
        }
    return works, {
        "stories": stories,
        "sample": list(works),
        "pairs": [{"base": "baseline-hidden", "other": "candidate-hidden", "selected": True}],
        "brief": "a short story",
    }


@pytest.mark.parametrize("field", ["writer", "pitch", "premise", "replicate", "body_hash"])
def test_identity(tmp_path: Path, field: str) -> None:
    works, study = fixtures()
    packet = tmp_path / "p.json"

    def save() -> None:
        with packet.open("w", encoding="utf8") as f:
            json.dump({"rows": list(works.values())}, f)

    save()
    assert module["items"](packet, study) == works
    works["candidate-hidden"][field] = "unrelated"
    save()
    with pytest.raises(ValueError, match=r"matched|changed"):
        module["items"](packet, study)


def test_isolated_requests() -> None:
    works, study = fixtures()
    design = {k: study[k] for k in ("stories", "sample")}
    tasks = reading["assignments"](works, design, ["one", "two"])
    assert len(tasks) == 28
    for t in tasks:
        sid, role = t["story"], t["role"]
        payload = json.loads(t["prompt"].splitlines()[-1])
        fields = {"story", "checks"} if role == "audit" else {"story", "criteria"}
        if role == "fit":
            fields.update(["pitch", "genre", "style", "brief"])
        assert set(payload) == fields
        if role != "audit":
            assert payload["criteria"] == reading["RUBRICS"][role]
        assert payload["story"] == {"title": "A title", "text": ["1 " + works[sid]["body"]]}
        for term in ("anonymous-writer", "-hidden", "Twice Told", "999", "preference", "second manuscript"):
            assert term not in t["prompt"]
        assert ("private pitch" in t["prompt"]) == (role == "fit")
        assert ("A bell is heard." in t["prompt"]) == (role == "audit")
        assert all(r["body"] not in t["prompt"] for k, r in works.items() if k != sid)
    sid = "baseline-hidden"
    alone = reading["assignments"](
        {sid: works[sid]}, {"stories": {sid: study["stories"][sid]}, "sample": [sid]}, ["one", "two"]
    )
    assert alone == [t for t in tasks if t["story"] == sid]


def test_unit_validation() -> None:
    works, study = fixtures()
    tasks = reading["assignments"](works, study, ["one", "two"])
    check = {"status": "unclear", "unit": 0, "why": "Unstated."}
    reading["validate"](tasks[0], {"checks": [check]}, works, study)
    with pytest.raises(ValueError, match="evidence"):
        reading["validate"](tasks[0], {"checks": [check | {"status": "supported"}]}, works, study)
    craft = {k: {"score": 3, "unit": 1, "why": "Reason"} for k in reading["RUBRICS"]["craft"]} | {"reservation": "None"}
    reading["validate"](tasks[1], craft, works, study)
    with pytest.raises(ValueError, match="one rubric"):
        reading["validate"](tasks[1], craft | {"pick": "A"}, works, study)


def test_only_completed_same_assignment_workflows() -> None:
    works, study = fixtures()
    for sid, r in works.items():
        r.update(study["stories"][sid], scores=[{}] * 12, checksRun=[[], []])
    pairs = module["comparisons"](study, works, study)
    assert pairs == study["pairs"]
    item = works["baseline-hidden"]
    item["arm"] = "third"
    with pytest.raises(ValueError, match="Only Generic"):
        module["comparisons"](study, works, study)
    item["arm"] = "Generic"
    item["scores"].pop()
    with pytest.raises(ValueError, match="Incomplete"):
        module["comparisons"](study, works, study)


def test_lengths_ties_and_repeat_drift() -> None:
    works, study = fixtures()
    for sid, r in works.items():
        r["checksRun"] = []
        r["scores"] = [
            {
                "judge": j,
                "role": "craft",
                "repeat": rep,
                "score": {"voice": {"score": 3 if sid == "baseline-hidden" else 4}},
            }
            for j in range(2)
            for rep in range(2)
        ]

    def result() -> Row:
        return module["aggregate"](study["pairs"], works, {"craft": {"voice": "test"}})["criteria"]["voice"]

    initial = result()
    assert initial["delta"] == 1
    assert initial["exact"] == 4
    assert initial["pairs"][0]["higher"]
    works["baseline-hidden"]["words"] = 1800
    assert result() == initial
    works["candidate-hidden"]["scores"][0]["score"]["voice"]["score"] = 3
    assert not result()["pairs"][0]["higher"]
    assert result()["mean_drift"] == 0.25
    works["baseline-hidden"]["scores"].pop()
    with pytest.raises(ValueError, match="two independent"):
        result()
