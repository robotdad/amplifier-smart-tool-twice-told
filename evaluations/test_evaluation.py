"""Offline checks for study design and counting. No parser download required."""

import json
from pathlib import Path
import runpy
from typing import Any

import pytest

module = runpy.run_path(str(Path(__file__).with_name("run.py")))


def row(i: int, writer: str, arm: str, premise: str) -> dict[str, Any]:
    return {
        "id": str(i),
        "writer": writer,
        "arm": arm,
        "premise": premise,
        "pitch_hash": "same",
        "replicate": "1",
        "measures": {"words": 10 + i, "gap": None},
    }


def test_different_premises_and_shared_pitch_exclusion() -> None:
    rows = [
        row(1, "a", "G", "p"),
        row(2, "a", "G", "p"),
        row(3, "a", "G", "q"),
        row(4, "b", "G", "q"),
        row(5, "a", "T", "q"),
    ]
    patterns = {r["id"]: {"x": {"source", "again"}} for r in rows}
    patterns["1"]["x"].add("once")
    patterns["3"]["x"].add("once")
    summary, evidence = module["recurrence"](rows, patterns, {"x": {"source"}})
    same, other = summary
    assert same["pairs"] == 2
    assert same["shared"] == 3
    assert same["distinct"] == 2
    assert same["remaining"] == 1
    assert same["per_1000"] == 750
    assert other["pairs"] == 2
    assert other["remaining"] == 0
    assert all("source" not in item["shared"] for item in evidence)
    uses = module["prevalence"](rows, patterns, evidence)
    assert len(uses) == 5
    assert uses[-1]["found"] == ["again"]
    assert uses[0]["found"] == ["again", "once"]


def test_exact_match_and_missing_values() -> None:
    a, b = row(1, "writer", "G", "p"), row(2, "writer", "T", "p")
    words, gap = module["compare"]([a, b], "G")
    assert words["mean_delta"] == 1
    assert gap["n"] == 0
    assert gap["mean_delta"] is None
    b["pitch_hash"] = "different"
    with pytest.raises(ValueError, match="exact pitch"):
        module["compare"]([a, b], "G")


def test_reject_duplicate_text(tmp_path: Path) -> None:
    path = tmp_path / "in.jsonl"
    rows = [row(1, "a", "G", "p"), row(2, "b", "G", "p")]
    with path.open("w", encoding="utf8") as out:
        for r in rows:
            print(json.dumps(r | {"pitch": "prompt", "body": "One word. " * 30}), file=out)
    with pytest.raises(ValueError, match="duplicates"):
        module["read_manifest"](path)


def test_profile_definitions() -> None:
    with Path(__file__).with_name("definitions.json").open(encoding="utf8") as source:
        keys = [item[0] for group in json.load(source) for item in group[1:]]
    assert len(set(keys)) == 32
    assert set(module["KEYS"]) - set(keys) == {"parser_sentences", "unquoted_sentences", "parser_quoted_tokens"}
    assert module["echoes"]("a b c d a b c")[0] == 4
    with pytest.raises(ValueError, match="unbalanced"):
        module["obs"]('He said "hello. ' * 51)
