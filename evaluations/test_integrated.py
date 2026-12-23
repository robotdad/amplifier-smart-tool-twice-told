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


def test_calibration_isolation_and_v1_reuse() -> None:
    works, study = fixtures()
    design = {"stories": study["stories"], "sample": study["sample"]}
    earlier = reading["assignments"](works, design, ["one", "two"])
    revised = reading["assignments"](works, design | {"rubric": "ten-v2"}, ["one", "two"])
    assert len(revised) == 36
    assert [t for t in revised if t["role"] == "audit"] == [t for t in earlier if t["role"] == "audit"]
    for task in revised:
        role = task["role"]
        payload = json.loads(task["prompt"].splitlines()[-1])
        assert "anonymous-writer" not in task["prompt"]
        assert all(w["body"] not in task["prompt"] for k, w in works.items() if k != task["story"])
        assert ("commitments" in payload) == (role in {"fit", "invention"})
        assert ("pitch" in payload) == (role in {"fit", "invention"})
        assert ("brief" in payload) == (role == "fit")
        if role != "audit":
            assert payload["criteria"] == reading["TEN_RUBRICS"][role]
            assert "1 to 10" in task["prompt"]
            assert (
                set(payload["criteria"])
                == {
                    "craft": {"voice", "choice", "payoff", "specificity"},
                    "fit": {"fidelity", "promise"},
                    "invention": {"development", "integration"},
                    "reader": {"advocacy"},
                }[role]
            )


def test_disjoint_rating_scales() -> None:
    works, study = fixtures()
    task = {"role": "reader", "story": "baseline-hidden"}
    rating = {"advocacy": {"score": 10, "unit": 1, "why": "Exceptional."}, "reservation": "None."}
    v2 = study | {"rubric": "ten-v2"}
    reading["validate"](task, rating, works, v2)
    with pytest.raises(ValueError, match="Invalid score"):
        reading["validate"](task, rating, works, study)
    for v in [0, 11, True, 7.5]:
        with pytest.raises(ValueError, match="Invalid score"):
            reading["validate"](task, rating | {"advocacy": rating["advocacy"] | {"score": v}}, works, v2)
    with pytest.raises(ValueError, match="Choose"):
        reading["protocol"]({"rubric": "bad"})


def test_drift_separation_and_reference_integrity() -> None:
    works, study = fixtures()
    for sid, s in works.items():
        s.update(study["stories"][sid])
        s["requests"] = {role: reading["single_prompt"](s, s, role) for role in ("audit", *reading["RUBRICS"])}
        s["checksRun"] = []
        s["scores"] = [
            {
                "judge": j,
                "repeat": rep,
                "role": role,
                "score": {key: {"score": 3 if sid == "baseline-hidden" else 4 + rep} for key in rubric},
            }
            for role, rubric in reading["RUBRICS"].items()
            for j in range(2)
            for rep in range(2)
        ]
    data = study | {
        "stories": works,
        "style": None,
        "genre": None,
        "judges": ["one", "two"],
        "rubrics": reading["RUBRICS"],
        "protocol": [reading[k] for k in ("INSTRUCTIONS", "CHECK", "READ")],
        "summary": module["aggregate"](study["pairs"], works, reading["RUBRICS"]),
    }
    old = module["behavior"](data)["voice"]
    assert old["repeat_pct"] == 12.5
    assert old["match_gap_pct"] == 37.5
    assert old["same_direction"] == 1
    assert old["opposed"] == 0
    assert old["separated"] == 1
    assert old["ties"] == 0
    revised = data | {"version": "ten-v2", "maximum_score": 10}
    report = module["calibrate"](revised, data)
    assert report["ten"]["voice"]["repeat_pct"] == pytest.approx(50 / 9)
    with pytest.raises(ValueError, match="same judges"):
        module["calibrate"](revised | {"judges": ["different", "two"]}, data)
    with pytest.raises(ValueError, match="identical matched samples"):
        module["calibrate"](revised | {"pairs": []}, data)
    works["baseline-hidden"]["requests"]["fit"] = "paired"
    with pytest.raises(ValueError, match="isolated"):
        module["calibrate"](revised, data)


def test_only_identical_audits_can_cross_versions(tmp_path: Path) -> None:
    works, study = fixtures()
    jobs = reading["assignments"](works, study, ["one", "two"])
    dest = tmp_path / "run"
    dest.mkdir()
    config = {
        "models": ["one", "two"],
        "versions": ["a", "b"],
        "packet": "frozen",
        "instructions": ["base", "audit", "read"],
    }
    with (tmp_path / "judges.json").open("w", encoding="utf8") as f:
        json.dump(config, f)
    for job in jobs:
        response = (
            {"checks": [{"status": "unclear", "unit": 0, "why": "Unknown."}]}
            if job["role"] == "audit"
            else {"excluded": True}
        )
        with (tmp_path / reading["filename"](job)).open("w", encoding="utf8") as f:
            json.dump({"task": reading["digest"](job), "response": response}, f)
    updated = study | {"rubric": "ten-v2"}
    tasks = reading["assignments"](works, updated, config["models"])
    copy = reading["reuse_audits"]
    with pytest.raises(ValueError, match="identical judges"):
        copy(tmp_path, dest, config | {"models": ["one", "other"]}, tasks, works, updated)
    copy(tmp_path, dest, config, tasks, works, updated)
    assert {p.name for p in dest.iterdir()} == {reading["filename"](t) for t in tasks if t["role"] == "audit"}
    altered = tasks[0] | {"prompt": "altered"}
    with pytest.raises(ValueError, match="Stale result"):
        reading["verified"](dest, altered, works, updated)
