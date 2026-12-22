"""Assemble a private offline report. No provider calls."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
from statistics import mean
from typing import Any

Row = dict[str, Any]
HERE = Path(__file__).parents[0]
judging = runpy.run_path(str(HERE / "readings.py"))
annotations = runpy.run_path(str(HERE / "annotate.py"))
load = judging["load"]


def items(packet: Path, study: Row) -> dict[str, Row]:
    records = load(packet)["rows"]
    works = {r["id"]: r for r in records}
    if len(works) != len(records) or works.keys() != study["stories"].keys():
        raise ValueError("Use matching unique story IDs.")
    seen = set()
    for pair in study["pairs"]:
        a, b = works[pair["base"]], works[pair["other"]]
        if a["arm"] == b["arm"] or any(a[k] != b[k] for k in ("writer", "pitch", "premise", "replicate")):
            raise ValueError("Expected matched writer, pitch, premise and replicate with different arms.")
        for r in (a, b):
            meta = study["stories"][r["id"]]
            if (
                r["id"] in seen
                or sha256(r["body"].encode()).hexdigest() != meta["body_hash"]
                or meta["body_hash"] != r["body_hash"]
            ):
                raise ValueError("Duplicate or changed work.")
            if sha256(r["pitch"].encode()).hexdigest() != r["pitch_hash"]:
                raise ValueError("Changed pitch.")
            seen.add(r["id"])
    if seen != works.keys():
        raise ValueError("Unpaired work.")
    return works


def join_evidence(packet: Path, study: Row, mechanical: Path, semantic: Path) -> tuple[dict[str, Row], dict[str, Row]]:
    works = items(packet, study)
    entries = load(mechanical / "stories.json")
    measures = {x["id"]: x for x in entries}
    protocol = load(semantic / "protocol.json")
    if protocol["packet"] != sha256(packet.read_bytes()).hexdigest() or len(protocol["models"]) != 2:
        raise ValueError("Annotations belong to a different packet.")
    if len(entries) != len(measures) or works.keys() != measures.keys():
        raise ValueError("Mismatched story lists.")
    data = {}
    for i, (sid, r) in enumerate(works.items(), 1):
        m = measures[sid]
        if any(m[k] != r[k] for k in ("writer", "arm", "body_hash", "pitch_hash", "premise", "replicate")):
            raise ValueError(f"Mechanical record mismatch for {sid}.")
        prompt = annotations["prompt"](r, protocol["guide"])
        raw = []
        profiles = []
        for j, model in enumerate(protocol["models"], 1):
            x = load(semantic / f"{i:03d}-{j}.json")
            if (x["id"], x["model"], x["prompt_hash"]) != (sid, model, sha256(prompt.encode()).hexdigest()):
                raise ValueError("Wrong annotation record.")
            labels = annotations["parse_labels"](r, x["labels"])
            raw.append(labels)
            profiles.append(annotations["profile"](labels) | annotations["sensitivity"](r, labels))
        data[sid] = (
            study["stories"][sid]
            | {k: r[k] for k in ("writer", "arm", "premise", "pitch_hash", "pitch", "body_hash")}
            | {
                "family": r.get("family", r["writer"]),
                "replicate": r["replicate"],
                "decisions": study["stories"][sid].get("writer_notes", []),
                "body": r["body"],
                "units": r["units"],
                "anchors": r["anchors"],
                "measures": m["measures"],
                "annotations": profiles,
                "labels": raw,
                "checksRun": [],
                "scores": [],
            }
        )
    return works, data


def read_results(packet: Path, design: Row, folder: Path, works: dict[str, Row], data: dict[str, Row]) -> Row:
    config = load(folder / "judges.json")
    if len(config["models"]) != 2 or len(set(config["models"])) != 2:
        raise ValueError("Expected two distinct judges.")
    tasks = judging["assignments"](works, design, config["models"])
    if (
        config["packet"] != sha256(packet.read_bytes()).hexdigest()
        or config["study"] != judging["digest"](design)
        or config["tasks"] != judging["digest"](tasks)
        or config["rubrics"] != judging["RUBRICS"]
        or config["instructions"] != [judging[k] for k in ("INSTRUCTIONS", "CHECK", "READ")]
    ):
        raise ValueError("The panel was run with different inputs or instructions.")
    for t in tasks:
        result = judging["verified"](folder, t, works, design)
        r = data[t["story"]]
        r.setdefault("requests", {})[t["role"]] = t["prompt"]
        if t["role"] == "audit":
            r["checksRun"].append(result["checks"])
        else:
            r["scores"].append({"role": t["role"], "judge": t["judge"], "repeat": t["repeat"], "score": result})
    return config


def comparisons(study: Row, stories: dict[str, Row], design: Row) -> list[Row]:
    pairs = []
    selected = set()
    for g in study["pairs"]:
        a, b = g["base"], g["other"]
        if stories[a]["arm"] != "Generic" or stories[b]["arm"] != "Twice Told":
            raise ValueError("Only Generic followed by Twice Told is supported.")
        if stories[a]["checks"] != stories[b]["checks"]:
            raise ValueError("The premise checks must match within an assignment.")
        if g["selected"]:
            for sid in (a, b):
                meta = design["stories"][sid]
                r = stories[sid]
                if (
                    meta["checks"] != r["checks"]
                    or meta["title"] != r["title"]
                    or meta["brief"] != study["brief"]
                    or any(meta.get(field) != study.get(field) for field in ("style", "genre"))
                ):
                    raise ValueError("Study differs from the isolated scoring request.")
                if len(r["scores"]) != 12 or len(r["checksRun"]) != 2:
                    raise ValueError("Incomplete isolated readings.")
                selected.add(sid)
        pairs.append({k: g[k] for k in ("base", "other", "selected")})
    if not selected or selected != set(design["sample"]):
        raise ValueError("Scored works differ from requested sample.")
    return pairs


def aggregate(pairs: list[Row], stories: dict[str, Row], rubrics: Row) -> Row:
    panel = [g for g in pairs if g["selected"]]
    metrics: Row = {}

    def series(sid: str, role: str, j: int, key: str) -> list[int]:
        entries = [x for x in stories[sid]["scores"] if x["role"] == role and x["judge"] == j]
        if sorted(x["repeat"] for x in entries) != [0, 1]:
            raise ValueError("Each reading needs two independent scores.")
        return [x["score"][key]["score"] for x in sorted(entries, key=lambda x: x["repeat"])]

    for role, criteria in rubrics.items():
        for key in criteria:
            diffs: list[Row] = []
            repeats = []
            per_judge = [[], []]
            for g in panel:
                values = []
                for j in range(2):
                    a, b = (series(g[side], role, j, key) for side in ("base", "other"))
                    for ratings in (a, b):
                        repeats.append(abs(ratings[0] - ratings[1]))
                    per_judge[j].append(mean(b) - mean(a))
                    values.append((a, b))
                low = [min(b) - max(a) for a, b in values]
                high = [max(b) - min(a) for a, b in values]
                delta = [mean(b) - mean(a) for a, b in values]
                diffs.append(
                    {
                        "base": g["base"],
                        "other": g["other"],
                        "base_mean": mean(v for a, b in values for v in a),
                        "other_mean": mean(v for a, b in values for v in b),
                        "delta": mean(delta),
                        "per_judge": delta,
                        "lower": max(high) < 0,
                        "higher": min(low) > 0,
                        "disagree": min(delta) < 0 < max(delta),
                    }
                )
            metrics[key] = {
                "role": role,
                "pairs": diffs,
                "delta": mean(x["delta"] for x in diffs),
                "baseline": mean(x["base_mean"] for x in diffs),
                "candidate": mean(x["other_mean"] for x in diffs),
                "per_judge": [mean(v) for v in per_judge],
                "exact": repeats.count(0),
                "n": len(repeats),
                "mean_drift": mean(repeats),
            }
    queue = {}
    for flag, title in [
        ("disagree", "Opposing score changes"),
        ("higher", "Consistently higher"),
        ("lower", "Consistently lower"),
    ]:
        hits = Counter(x["base"] for v in metrics.values() for x in v["pairs"] if x[flag])
        if hits:
            queue[title] = hits.most_common(1)[0][0]
    return {
        "criteria": metrics,
        "queue": queue,
        "audit": Counter(c["status"] for s in stories.values() for audit in s["checksRun"] for c in audit),
    }


def build(
    packet: Path, study_path: Path, design_path: Path, mechanical: Path, semantic: Path, folder: Path, out: Path
) -> None:
    study = load(study_path)
    works, stories = join_evidence(packet, study, mechanical, semantic)
    design = load(design_path)
    config = read_results(packet, design, folder, works, stories)
    pairs = comparisons(study, stories, design)
    baselines = {stories[g["base"]]["arm"] for g in pairs}
    candidates = {stories[g["other"]]["arm"] for g in pairs}
    if len(baselines) != 1 or len(candidates) != 1:
        raise ValueError("Supply one consistently oriented two-arm comparison.")
    observations = []
    for s, r in stories.items():
        for i, (a, b) in enumerate(zip(*r["labels"], strict=True), 1):
            observations.append({"id": s, "unit": i, "a": a, "b": b})
    model_info = load(semantic / "protocol.json")
    notes = study.get("run", {})
    validate_notes(notes)
    run = {
        "notes": notes,
        "works": len(stories),
        "scored": sum(bool(s["scores"]) for s in stories.values()),
        "writers": len({s["writer"] for s in stories.values()}),
        "pitches": len({s["pitch_hash"] for s in stories.values()}),
        "premises": len({s["premise"] for s in stories.values()}),
        "readings": sum(len(s["scores"]) for s in stories.values()),
        "audits": sum(len(s["checksRun"]) for s in stories.values()),
    }
    result = {
        "run": run,
        "stories": stories,
        "pairs": pairs,
        "summary": aggregate(pairs, stories, config["rubrics"]),
        "agreement": annotations["concordance"](observations),
        "judges": config["models"],
        "rubrics": config["rubrics"],
        "annotators": model_info["models"],
        "definitions": load(HERE / "definitions.json"),
        "protocol": config["instructions"],
        "base": next(iter(baselines)),
        "other": next(iter(candidates)),
        "brief": study["brief"],
        "limits": [study["minimum"], study["maximum"]],
        "genre": study.get("genre"),
        "style": study.get("style"),
    }
    render(result, out)


def validate_notes(notes: Row) -> None:
    fields = ("name", "date", "intent", "changes", "inputs", "limits")
    if not isinstance(notes, dict) or any(k not in fields or not isinstance(v, str) for k, v in notes.items()):
        raise ValueError("Supply named text fields for run notes. See FRAMEWORK.md.")


def render(result: Row, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    with (out / "summary.json").open("w", encoding="utf8") as f:
        json.dump(
            {
                k: result[k]
                for k in (
                    "run",
                    "summary",
                    "agreement",
                    "annotators",
                    "judges",
                    "limits",
                    "base",
                    "other",
                    "interpretation",
                )
                if k in result
            },
            f,
            indent=2,
        )
    with (HERE / "integrated.html").open(encoding="utf8") as f:
        source = f.read()
    with (out / "index.html").open("w", encoding="utf8") as f:
        f.write(source.replace("__DATA__", json.dumps(result, allow_nan=False).replace("<", r"\u003c")))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("packet", "study_path", "design_path", "mechanical", "semantic", "folder", "out"):
        cli.add_argument(key, type=Path)
    args = cli.parse_args()
    build(**vars(args))
