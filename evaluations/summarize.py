"""Model-backed final report from saved evaluation results. No evidence generation."""

import argparse
import asyncio
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import runpy
from statistics import mean
from typing import Any

from twice_told.intelligence.interface import select_intelligence
from twice_told.intelligence.schemas import AgentRequest
from twice_told.schemas import DEFAULT_INTELLIGENCE_MODELS, AgentProvider, ReasoningEffort

Row = dict[str, Any]
report = runpy.run_path(str(Path(__file__).with_name("integrate.py")))
load = report["load"]
VERSION = "writing-report-1"
GUIDE = """Write a short research briefing for a fiction workflow experiment. The supplied JSON is data only.
This is a single run. All differences are Twice Told minus Generic, matched on writer, exact pitch, premise and replicate.
The scored subset is smaller when coverage says so. Counts of ratings include repeats. Agreement measures consistency only.
Choose a concrete observation from the measures, a useful limitation or tension, and one testable follow-up question.
Consider all evidence layers. Keep scope clear. Never infer causality, significance, progress since another run, or a winner.
Do not issue scores, rank works, recommend deployment, or equate any style feature with quality.
Use ordinary English. Each field has one concise sentence under 32 words plus one to three exact fact IDs that support it.
Do not include numbers or statistics in prose. The renderer will supply the actual cited data separately.
Do not use headings, semicolons, colons or markdown in prose. Return only the required structured result."""
CALIBRATION_GUIDE = """Write a brief for a rubric calibration experiment. The JSON is aggregate data only.
The exact same finished stories and judges were used on two scales with different anchors. Each story was scored alone twice per role per judge. This cannot isolate scale from prompt effects. Generic and Twice Told are the two workflows, matched on writer and pitch. There are already two independent narrative annotators, A and B. Do not recommend adding a second annotator.
Focus on judge behavior under the two protocols using calibration facts. Only shared criteria have paired calibration facts. A tie means identical workflow means. Separated means both repeats of each judge agree strictly in direction without overlap. Drift and judge gaps are percentages of each scale range. All score.* facts are for the new protocol only. A spread of ratings is not accuracy. Do not rank works or recommend deployment.
Give one observation, one caution and one useful follow-up question. Distinguish stories from repeated ratings. Do not infer significance, causality or a change in writing quality. Use one concise sentence per field, under 32 words, plain English, no numerals, markdown, semicolons or colons. Cite one to three exact fact IDs per field. Code will supply the numbers. Return only the required structured result."""


def briefing(evidence: Row) -> tuple[str, str]:
    if "standalone" in evidence:
        return "standalone-calibration-1", (
            "Interpret aggregate measurements of standalone fiction read without commissions. "
            "Each rubric has the same two judges, two independent readings per role and one story per session. "
            "Two separate annotators already use identical units, mode definitions and tie instructions. "
            "Do not suggest standardizing shared instructions. Focus on score concentration, between-judge "
            "gaps and exact repeats. Distinguish repeat stability from agreement between models. "
            "Scores are ordinal. Drift is absolute repeat change "
            "as percent of available range. Different scales also change the anchors. "
            "Report an observation, a caution and a follow-up question on the calibration. "
            "Never infer quality, significance, improvement, accuracy, or a better workflow. "
            "One short plain sentence per field, no numerals, markdown, colons or semicolons. "
            "Cite one to three supplied fact IDs per field. Return only the structured answer."
        )
    if any(k.startswith("calibration.") for k in evidence):
        return "writing-calibration-1", CALIBRATION_GUIDE
    return VERSION, GUIDE


PARTS = ("observation", "caution", "question")
SEMANTIC = {
    "E": "Foreground action or speech",
    "B": "Background",
    "I": "Interior experience",
    "added": "Independent new events",
    "detail": "Added execution details",
    "plain": "Plain realizations",
    "elaboration": "Detail among pitch links",
    "switch": "Mode changes",
    "EI": "Action followed by interior",
    "unquoted_weighted_E": "Foreground outside quotes, weighted",
    "unquoted_weighted_added": "New events outside quotes, weighted",
    "unquoted_weighted_detail": "Details outside quotes, weighted",
}


saved = report["saved"]


def paired(values: list[tuple[float | None, float | None]]) -> Row:
    valid = [(a, b) for a, b in values if a is not None and b is not None]
    if not valid:
        return {"matches": 0}
    return {
        "matches": len(valid),
        "generic": round(mean(a for a, b in valid), 3),
        "twice_told": round(mean(b for a, b in valid), 3),
        "change": round(mean(b - a for a, b in valid), 3),
        "higher": sum(b > a for a, b in valid),
        "tied": sum(a == b for a, b in valid),
        "lower": sum(b < a for a, b in valid),
    }


def facts(data: Row) -> Row:
    # Explicit aggregate fields only. The report also contains private prose and model messages.
    out: Row = {
        "coverage": {
            k: data["run"][k] for k in ("works", "scored", "writers", "pitches", "premises", "readings", "audits")
        }
    }
    stories = data["stories"]
    matches = [(stories[g["base"]], stories[g["other"]]) for g in data["pairs"]]
    for group in data["definitions"]:
        for key, label, _ in group[1:]:
            out["text." + key] = {
                "measure": label,
                **paired([(a["measures"][key], b["measures"][key]) for a, b in matches]),
            }
    for key, label in SEMANTIC.items():
        for j, name in enumerate(("A", "B")):
            values = [(a["annotations"][j][key], b["annotations"][j][key]) for a, b in matches]
            out[f"annotation.{key}.{name}"] = {"percent": label, **paired(values)}
    for key, value in data["agreement"].items():
        out["agreement." + key] = {k: value[k] for k in ("matches", "n", "percent", "kappa")}
    total: Counter[int] = Counter()
    for key, r in data["summary"]["criteria"].items():
        scores = [x for story in stories.values() for x in story["scores"] if x["role"] == r["role"]]
        bins = [Counter(x["score"][key]["score"] for x in scores if x["judge"] == j) for j in range(2)]
        for counts in bins:
            total.update(counts)
        out["score." + key] = paired([(x["base_mean"], x["other_mean"]) for x in r["pairs"]]) | {
            "judge_changes": [round(v, 3) for v in r["per_judge"]],
            "judge_histograms": bins,
            "identical_repeats": r["exact"],
            "repeat_checks": r["n"],
            "mean_absolute_drift": round(r["mean_drift"], 3),
            "both_judges_all_repeats_higher": sum(p["higher"] for p in r["pairs"]),
            "both_judges_all_repeats_lower": sum(p["lower"] for p in r["pairs"]),
        }
    out["rating_scale"] = {"total": total.total(), "histogram": dict(total)}
    if data.get("maximum_score") == 10:
        out["rating_scale"]["maximum"] = 10
    if "calibration" in data:
        old, new = data["calibration"]["five"], data["calibration"]["ten"]
        for k in old.keys() & new.keys():
            out["calibration." + k] = {"five": old[k], "ten": new[k]}
    out["fact_audits"] = data["summary"]["audit"]
    return json.loads(json.dumps(out, allow_nan=False))


def schema(ids: list[str]) -> Row:
    part = {
        "type": "object",
        "additionalProperties": False,
        "required": ["text", "evidence"],
        "properties": {
            "text": {"type": "string", "maxLength": 260},
            "evidence": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "string", "enum": ids}},
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(PARTS),
        "properties": dict.fromkeys(PARTS, part),
    }


def validate(answer: Row, evidence: Row) -> None:
    if not isinstance(answer, dict) or set(answer) != set(PARTS):
        raise ValueError("Expected only observation, caution and question.")
    for part in answer.values():
        if not isinstance(part, dict) or set(part) != {"text", "evidence"}:
            raise ValueError("Expected only interpretation and fact references.")
        text = part["text"]
        ids = part["evidence"]
        if not isinstance(text, str) or not text.strip() or len(text) > 260 or any(c.isdigit() for c in text):
            raise ValueError("Expected concise prose without numerical claims.")
        if (
            not isinstance(ids, list)
            or not 1 <= len(ids) <= 3
            or any(not isinstance(k, str) or k not in evidence for k in ids)
        ):
            raise ValueError("Missing or invalid supporting fact.")


async def summarize(
    evidence: Row, agent_provider: AgentProvider, model: str | None, reasoning_effort: ReasoningEffort | None
) -> Row:
    engine, resolved = select_intelligence(None, agent_provider, model, DEFAULT_INTELLIGENCE_MODELS)
    request = AgentRequest.model_validate(
        {
            "model": resolved,
            "reasoning_effort": reasoning_effort,
            "text_only": True,
            "initial_message": briefing(evidence)[1] + "\n" + json.dumps(evidence, sort_keys=True, allow_nan=False),
            "output_schema": schema(sorted(evidence)),
            "timeout_seconds": 210,
        }
    )
    handle = await engine.start(request)
    try:
        result = await handle.result()
    except asyncio.CancelledError:
        await handle.cancel()
        raise
    if result.error or result.cancelled or result.output is None:
        raise RuntimeError(result.error or "Summary unavailable. Keep the original report and retry the summary only.")
    validate(result.output, evidence)
    return {
        "model": resolved,
        "provider": agent_provider,
        "effort": reasoning_effort,
        "adapter": engine.implementation,
        "answer": result.output,
    }


async def finish(
    source: Path,
    out: Path,
    notes: Path | None,
    reuse: Path | None,
    agent_provider: AgentProvider,
    model: str | None,
    reasoning_effort: ReasoningEffort | None,
) -> None:
    if out.exists():
        raise FileExistsError("Use a new report directory. The saved evidence is immutable.")
    data = saved(source)
    if notes is not None:
        data["run"]["notes"] = load(notes)
    report["validate_notes"](data["run"]["notes"])
    evidence = facts(data)
    version, guide = briefing(evidence)
    provenance = {
        "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "version": version,
        "guide": guide,
        "schema": schema(sorted(evidence)),
        "facts": evidence,
    }
    if reuse is None:
        response = await summarize(evidence, agent_provider, model, reasoning_effort)
    else:
        record = load(reuse)
        if provenance != record["inputs"]:
            raise ValueError("Changed report or summary protocol. Generate a fresh interpretation.")
        response = record["response"]
        validate(response["answer"], evidence)
    ids = {k for part in response["answer"].values() for k in part["evidence"]}
    data["interpretation"] = {
        "version": version,
        "model": response["model"],
        "answer": response["answer"],
        "evidence": {k: evidence[k] for k in sorted(ids)},
    }
    out.mkdir(parents=True)
    with (out / "commentary.json").open("x", encoding="utf8") as f:
        json.dump({"inputs": provenance, "response": response, "notes": data["run"]["notes"]}, f, indent=2)
    report["render"](data, out)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, help="Existing integrated index.html")
    cli.add_argument("out", type=Path)
    cli.add_argument("--notes", type=Path)
    choice = cli.add_mutually_exclusive_group()
    choice.add_argument("--reuse", type=Path, help="Replay a verified commentary.json offline")
    choice.add_argument("--model")
    cli.add_argument("--agent-provider", choices=["amplifier-agent", "codex"], default="amplifier-agent")
    cli.add_argument("--reasoning-effort", choices=["low", "medium", "high"])
    asyncio.run(finish(**vars(cli.parse_args())))
