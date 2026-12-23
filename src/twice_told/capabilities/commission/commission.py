"""Narrative commissions. Each stage receives only its own material."""

import asyncio
from hashlib import sha256
from html import escape
import json
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from twice_told.capabilities.commission.challenge import Answer, Discovery, Exchange, Judgment, Priority, Replies
from twice_told.intelligence.interface import Intelligence, select_intelligence
from twice_told.intelligence.schemas import AgentRequest
from twice_told.schemas import DEFAULT_INTELLIGENCE_MODELS, AgentProvider, ReasoningEffort, TwiceToldError

ROOT = Path(__file__).parent
Data = dict[str, Any]


class Reading(BaseModel):
    retelling: str = Field(min_length=1)
    experience: str = Field(min_length=1)
    preserve: str
    blocking_issues: list[str]


class BriefCopy(BaseModel):
    summary: str = Field(pattern=r"\S")
    excerpt: str = Field(pattern=r"\S")


class BriefJudgment(BaseModel):
    recommendation: str = Field(pattern=r"\S")
    concerns: list[str]
    blocking_issues: list[str]


class Editorial(BaseModel):
    protect: str
    priorities: list[str]
    assessment: str = Field(min_length=1)


class Handoff[T: BaseModel](BaseModel):
    """One attributed observation or diagnosis about a specific text."""

    model_config = ConfigDict(extra="forbid")
    revision: str = Field(pattern="^[0-9a-f]{64}$")
    origin: str = Field(pattern=r"\S")
    perspective: str = Field(pattern=r"\S")
    material_seen: list[str] = Field(min_length=1)
    report: T

    @model_validator(mode="after")
    def check_material(self) -> Self:
        if any(not item.strip() for item in self.material_seen):
            raise ValueError("Describe each item the practitioner saw.")
        return self


class Practitioner(BaseModel):
    """Optional project-owned lens and model for one job."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = ""
    perspective: str = ""
    model: str | None = Field(default=None, min_length=1)


type Job = Literal["writer", "editor", "reader", "critic"]


class Development(BaseModel):
    conviction: str = Field(pattern=r"\S")
    first_path: str = Field(pattern=r"\S")
    second_path: str = Field(pattern=r"\S")
    recommendation: str = Field(pattern=r"\S")


class Questions(BaseModel):
    questions: list[str] = Field(min_length=3, max_length=3)


class Samples(BaseModel):
    passages: list[str] = Field(min_length=3, max_length=3)
    favorite: int = Field(ge=1, le=3)
    rationale: str = Field(pattern=r"\S")

    @model_validator(mode="after")
    def distinct(self) -> Self:
        texts = {p.strip() for p in self.passages}
        if "" in texts or len(texts) != 3:
            raise ValueError("Write three distinct nonblank passages before soliciting reactions.")
        return self


class SceneTest(BaseModel):
    question: str = Field(pattern=r"\S")
    first_scene: str = Field(pattern=r"\S")
    second_scene: str = Field(pattern=r"\S")
    tradeoff: str = Field(pattern=r"\S")


class Selection(SceneTest):
    selected: int = Field(ge=1, le=3)


class Criticism(BaseModel):
    reading: str = Field(pattern=r"\S")
    counterreading: str = Field(pattern=r"\S")
    at_risk: str = Field(pattern=r"\S")


class Note(BaseModel):
    note: str = Field(pattern=r"\S")


class AuthorChoice(Note):
    model_config = ConfigDict(extra="forbid")
    retain: list[str] | None = Field(default=None, min_length=1)
    omit: list[str] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def check_phrases(self) -> Self:
        keep, cut = self.retain or [], self.omit or []
        if any(not phrase.strip() for phrase in keep + cut):
            raise ValueError("Supply nonblank exact phrases.")
        if any(fragment in phrase for fragment in cut for phrase in keep):
            raise ValueError("An omitted fragment occurs in a required phrase.")
        return self

    def conflicts(self, text: str) -> list[str]:
        return [f"Missing: {s}" for s in self.retain or [] if s not in text] + [
            f"Still present: {s}" for s in self.omit or [] if s in text
        ]


class TextReading(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(pattern=r"\S")
    reading: Handoff[Reading]


class Reassessment(BaseModel):
    persistence: str = Field(pattern=r"\S")
    decision: Literal["keep", "test"]
    rationale: str = Field(pattern=r"\S")


class Commission(BaseModel):
    discovery: Literal["independent", "huddle"] | None = None
    objections: list[Handoff[Note]] | None = Field(default=None, min_length=1)
    companions: list[str] | None = Field(default=None, min_length=1)
    earlier: TextReading | None = None
    opening: TextReading | None = None
    roles: dict[Job, Practitioner] = Field(default_factory=dict)
    advice: list[Handoff[Development | SceneTest | Editorial | Criticism | Note | Reassessment]] | None = Field(
        default=None, min_length=1
    )
    author_choice: Handoff[AuthorChoice] | None = None
    model_config = ConfigDict(extra="forbid")
    mode: Literal[
        "review-brief",
        "condensed",
        "range-check",
        "pitch",
        "repitch",
        "teaser",
        "write",
        "draft",
        "cold-read",
        "challenge",
        "edit",
        "revise",
        "diagnose",
        "redraft",
        "develop",
        "assess",
        "audit",
        "critique",
        "scene-test",
        "revisit",
    ]
    reading: Handoff[Reading] | None = None
    editorial: Handoff[Editorial] | None = None
    text: str
    direction: str = ""
    minimum: int | None = Field(default=None, gt=0)
    maximum: int | None = Field(default=None, gt=0)
    length: Literal["natural"] | Annotated[int, Field(strict=True, gt=0)] | None = None
    approved_condensed: str | None = None
    timeout_seconds: int = Field(default=900, gt=0)

    @model_validator(mode="after")
    def check_brief(self) -> Self:
        if self.discovery and self.mode != "challenge":
            raise ValueError("Only challenge accepts a discovery method.")
        if self.objections and self.mode != "challenge":
            raise ValueError("Only challenge accepts prior objections.")
        if self.mode == "range-check":
            corpus = [self.text, *(self.companions or [])]
            if self.direction or len(corpus) < 2 or any(not item.strip() for item in corpus):
                raise ValueError("Range-check needs at least two manuscripts and no direction.")
            if len({item.strip() for item in corpus}) != len(corpus):
                raise ValueError("Supply distinct manuscripts for range-check.")
        elif self.companions is not None:
            raise ValueError("Only range-check accepts companions.")
        if self.approved_condensed is not None and (
            self.mode not in ("draft", "write") or not self.approved_condensed.strip()
        ):
            raise ValueError("Supply approved condensed prose only for draft or write.")
        if self.mode == "review-brief":
            if any(v is not None for v in (self.minimum, self.maximum, self.length)):
                raise ValueError("Review the supplied manuscript as written. Put brief preferences in direction.")
        elif self.length is not None:
            if self.mode not in (
                "write",
                "draft",
                "revise",
                "redraft",
                "pitch",
                "repitch",
                "teaser",
                "condensed",
                "develop",
            ):
                raise ValueError("Length needs a narrative commission.")
            if self.minimum is not None or self.maximum is not None:
                raise ValueError("Choose a hard range, a soft target or natural length.")
            if self.mode == "condensed" and self.length == "natural":
                raise ValueError("Set a review budget or use the condensed default.")
        else:
            low, high = (650, 850) if self.mode == "condensed" else (2700, 3300)
            self.minimum = self.minimum or low
            self.maximum = self.maximum or high
        if not self.text.strip() or (self.minimum and self.maximum and self.minimum > self.maximum):
            raise ValueError("Supply nonblank text and an ordered word range.")
        if self.mode in ("assess", "critique", "challenge") and self.direction:
            raise ValueError("Independent assessment and criticism take only the manuscript and general profile.")
        if self.advice and self.mode not in ("diagnose", "redraft", "draft", "scene-test", "write"):
            raise ValueError("Advisory material requires diagnose, draft, write, scene-test or redraft.")
        if (
            self.mode == "write"
            and self.advice
            and any(not isinstance(item.report, Development) for item in self.advice)
        ):
            raise ValueError("Use only development handoffs for write. Use draft for other advice.")
        if self.author_choice and self.mode not in ("draft", "redraft"):
            raise ValueError("Only draft and redraft accept a delegated author choice.")
        if self.mode == "cold-read" and self.direction:
            raise ValueError("Give a cold reader only audience text. Use edit for direction.")
        if self.opening:
            if self.mode != "diagnose":
                raise ValueError("Only diagnose accepts a separate opening reading.")
            prefix = self.opening.text
            if (
                prefix == self.text
                or not self.text.startswith(prefix)
                or self.opening.reading.revision != digest(prefix)
            ):
                raise ValueError("Opening must be a shorter exact prefix with its own matching reading.")
        if self.mode == "revisit":
            if not self.earlier or not self.reading:
                raise ValueError("Supply the earlier text and its reading plus a fresh reading of the present version.")
            if self.earlier.reading.revision != digest(self.earlier.text) or self.earlier.text == self.text:
                raise ValueError("Earlier revision mismatch or identical text. Provide two distinct, matched versions.")
        elif self.earlier:
            raise ValueError("Earlier readings are only accepted for revisit.")
        if self.mode == "diagnose" and self.reading is None:
            raise ValueError("Supply a reading for diagnose or use edit to commission a new reading.")
        if self.reading is not None and self.mode not in ("diagnose", "redraft", "revisit"):
            raise ValueError("Only diagnose, redraft and revisit accept a reading.")
        if self.mode == "redraft" and self.editorial is None:
            raise ValueError("Supply an editorial report for redraft or use revise for a managed review.")
        if self.mode == "audit" and (not self.editorial or self.direction):
            raise ValueError("Supply the manuscript and one editorial handoff for audit, without direction.")
        if self.editorial is not None and self.mode not in ("redraft", "audit"):
            raise ValueError("Only redraft and audit accept an editorial report.")
        for report in (
            self.reading,
            self.editorial,
            self.author_choice,
            *(self.advice or []),
            *(self.objections or []),
        ):
            if report is not None and report.revision != digest(self.text):
                raise ValueError("Report revision mismatch. Restore the exact text or obtain a fresh report.")
        return self

    def within_limits(self, words: int) -> bool:
        return (self.minimum is None or words >= self.minimum) and (self.maximum is None or words <= self.maximum)


class Prose(BaseModel):
    title: str
    body: str

    @model_validator(mode="after")
    def nonempty(self) -> Self:
        if not self.body.strip():
            raise ValueError("Missing prose")
        return self


class Options(BaseModel):
    pitches: list[Prose]

    @model_validator(mode="after")
    def three(self) -> Self:
        if len(self.pitches) != 3 or len({p.body.strip() for p in self.pitches}) != 3:
            raise ValueError("Expected three distinct pitches")
        return self


class Writing(Prose):
    author_decisions: str


class PitchReview(Editorial):
    blocking_issues: list[str]


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def encode(value: Data) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)


def prose(item: Data) -> str:
    return (item["title"] + "\n\n" + item["body"]).strip()


def render_brief(copy: Data, report: Data, issues: list[str], text: str) -> str:
    """Keep the review readable offline without treating any manuscript as markup."""

    def field(value: str) -> str:
        return escape(value).replace("\n", "<br>")

    notes = "".join(f"<li>{field(item)}</li>" for item in report["concerns"])
    warning = "".join(f"<p><strong>Check before use</strong> {field(item)}</p>" for item in issues)
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<title>Commissioning brief</title><style>body{max-width:65ch;margin:3em auto;padding:0 5%;"
        "font:19px/1.55 Georgia;color:#1e3032;background:#fcfaf5}blockquote{margin:1em 0;"
        "border-left:3px solid #217062;padding-left:1em;font-style:italic}summary{cursor:pointer}"
        "summary,small{color:#20645b;font-family:system-ui}</style><body>"
        "<small>Twice Told · Includes the ending</small><h1>Commissioning brief</h1>"
        f"{warning}<blockquote>{field(copy['excerpt'])}</blockquote><p>{field(copy['summary'])}</p>"
        f"<h2>Editorial judgment</h2><p>{field(report['recommendation'])}</p><ul>{notes}</ul>"
        f"<details><summary>Read the full manuscript</summary><p>{field(text)}</p></details></body></html>"
    )


def save(path: Path, content: str) -> None:
    if path.exists():
        if path.read_bytes() != content.encode("utf8"):
            raise TwiceToldError(
                "changed-file", f"{path} differs from the retained work.", "Use a new directory for changed work."
            )
        return
    temp = path.with_suffix(path.suffix + ".part")
    with temp.open("w", encoding="utf8", newline="") as stream:
        stream.write(content)
    temp.replace(path)


class StopError(Exception):
    pass


class Desk:
    def __init__(
        self,
        brief: Commission,
        folder: Path,
        provider: Intelligence,
        model: str,
        effort: ReasoningEffort,
        intelligence: Intelligence | None = None,
        agent_provider: AgentProvider | None = None,
    ) -> None:
        self.brief = brief
        self.folder = folder
        self.providers = {model: provider}
        self.injected = intelligence
        self.agent_provider = agent_provider
        self.model = model
        self.effort = effort
        self.steps: list[str] = []
        self.ready: set[str] = set()

    def control(self) -> None:
        for marker in ("CANCEL", "PAUSE"):
            if (self.folder / marker).exists():
                raise StopError("cancelled" if marker == "CANCEL" else "paused")

    async def ask(self, name: str, role: str, material: Data, schema: type[BaseModel]) -> Data:
        self.control()
        path = self.folder / f"{name}.json"
        parts = ["boundary", role]
        if role == "revise" and self.brief.editorial and "editor investigation" in self.brief.editorial.material_seen:
            parts.append("contested")
        if role in {"assess", "edit", "audit", "pitch-review"}:
            parts.append("enactment")
        if role in {"write", "revise", "edit", "resize"} and self.brief.approved_condensed:
            parts.append("expand")
        job: Job = "writer"
        if role in {"read", "sample-read", "witness", "reader-question"}:
            job = "reader"
        elif role in {
            "brief-check",
            "edit",
            "pitch-review",
            "assess",
            "revisit",
            "audit",
            "investigate",
            "discover",
            "editor-reply",
            "adjudicate",
            "prioritize",
        }:
            job = "editor"
        elif role in {"critique", "range-check"}:
            job = "critic"
        if self.brief.opening:
            parts.append("opening")
        if "advice" in material or "author_choice" in material:
            parts.append("authority")
        if role == "revise" and "draft_author_decisions" in material:
            parts.append("draft-intent")
        practitioner = self.brief.roles.get(job, Practitioner())
        selected = practitioner.model or self.model
        if practitioner.name or practitioner.perspective:
            parts.append("practitioner")
            material = {**material, "practitioner": practitioner.model_dump(exclude={"model"})}
        if role in {"pitch", "repitch"}:
            parts.append("arc")
        if role in {"write", "revise", "resize", "edit", "condensed"}:
            parts.append("forms")
        if role in {"pitch", "repitch", "write", "revise", "resize", "edit", "develop", "condensed"}:
            parts.append("evidence")
        prompt = "\n\n".join([(ROOT / f"{part}.md").read_text(encoding="utf8") for part in parts])
        if self.brief.length is not None and role in {
            "develop",
            "write",
            "revise",
            "edit",
            "pitch",
            "repitch",
            "teaser",
            "condensed",
        }:
            instruction = (
                "Use as much or as little space as the material warrants. Stop when the work is complete."
                if self.brief.length == "natural"
                else f"Aim for about {self.brief.length} body words. Allow variation for the work."
            )
            if role in {"pitch", "repitch", "teaser"}:
                instruction = "For the eventual manuscript only. " + instruction
            prompt = prompt.replace("Aim near the middle of the body word range.", "").replace(
                "Use the measured count and requested range.", ""
            )
            prompt = instruction + "\n" + prompt
        prompt += "\n\n" + encode(material)
        identity = digest(prompt + encode(schema.model_json_schema()))
        if path.exists():
            record = json.loads(path.read_text(encoding="utf8"))
            if record["input"] != identity or record["checksum"] != digest(encode(record["result"])):
                raise TwiceToldError(
                    "changed-stage",
                    f"{name} inputs or contents changed.",
                    "Keep earlier work and start in a new directory.",
                )
            data = schema.model_validate(record["result"], context=material).model_dump()
        else:
            if selected not in self.providers:
                self.providers[selected], _ = select_intelligence(
                    self.injected, self.agent_provider, selected, DEFAULT_INTELLIGENCE_MODELS
                )
            provider = self.providers[selected]
            if selected not in self.ready:
                try:
                    provider.preflight()
                except TwiceToldError as exc:
                    raise TwiceToldError(exc.code, f"{name} ({selected}): {exc.message}", exc.remedy) from exc
                self.ready.add(selected)
            request = AgentRequest(
                initial_message=prompt,
                model=selected,
                reasoning_effort=self.effort,
                timeout_seconds=self.brief.timeout_seconds,
                output_schema=schema.model_json_schema(),
                text_only=True,
            )
            try:
                run = await provider.start(request)
            except TwiceToldError as exc:
                raise TwiceToldError(exc.code, f"{name} ({selected}): {exc.message}", exc.remedy) from exc
            try:
                response = await run.result()
            except asyncio.CancelledError:
                await run.cancel()
                raise
            if response.error or response.cancelled or not response.output:
                raise TwiceToldError(
                    "stage-failed",
                    f"{name}: {response.error or 'No usable result'}",
                    "Check provider access and retry the same request to reuse saved stages.",
                )
            data = schema.model_validate(response.output, context=material).model_dump()
            save(
                path,
                encode(
                    {
                        "input": identity,
                        "role": role,
                        "job": job,
                        "practitioner": practitioner.name,
                        "model": selected,
                        "effort": self.effort,
                        "checksum": digest(encode(data)),
                        "result": data,
                    }
                ),
            )
        self.steps.append(name)
        return data

    async def read(self, name: str, text: str) -> Data:
        response = await self.ask(name, "read", {"audience_text": text}, Reading)
        return {"revision": digest(text), "reading": name, "blocking_issues": response["blocking_issues"]}

    def handoff(self, role: Job, report: Data, seen: list[str]) -> Data:
        practitioner = self.brief.roles.get(role)
        envelope = {
            "origin": (practitioner and practitioner.name) or f"Twice Told {role}",
            "perspective": (practitioner and practitioner.perspective) or role,
            "revision": digest(self.brief.text),
            "material_seen": seen,
            "report": report,
        }
        save(self.folder / "handoff.json", encode(envelope))
        return envelope

    async def challenge(self) -> Data:
        text = self.brief.text
        reader = await self.ask("reader", "witness", {"audience_text": text}, Discovery)
        material = {"manuscript": text, "reader": reader}
        if self.brief.discovery:
            editor = await self.ask("editor", "discover", {"manuscript": text}, Discovery)
        else:
            editor = await self.ask("editor", "investigate", material, Discovery)
        reports = [("R", "reader", reader), ("E", "editor", editor)]
        exchange: Data = {}
        if self.brief.discovery == "huddle":
            both = {**material, "editor": editor}
            question = await self.ask("question", "reader-question", both, Exchange)
            reply = await self.ask("reply", "editor-reply", {**both, "question": question}, Exchange)
            exchange = {"question": question, "reply": reply}
            reports.extend([("Q", "question", question), ("H", "reply", reply)])
        findings: dict[str, Data] = {
            f"{prefix}{i}": {"source": role, "original": note}
            for prefix, role, report in reports
            for i, note in enumerate(report["findings"], 1)
        }
        ledger: Data = {
            "revision": digest(text),
            "reader": reader,
            "editor": editor,
            "findings": findings,
        }
        seen = ["manuscript", "reader response", "editor investigation"]
        if self.brief.discovery:
            ledger.update(discovery=self.brief.discovery, **exchange)
            seen.extend(exchange)
            material = {**material, **exchange}
        for index, prior in enumerate(self.brief.objections or [], 1):
            findings[f"P{index}"] = {
                "source": "prior",
                "original": prior.report.note,
                "attribution": prior.model_dump(exclude={"report"}),
            }
            seen.append(f"prior observation from {prior.origin}")
        if findings:
            packet = {**material, "editor": editor, "findings": findings}
            defense = await self.ask("writer", "defend", packet, Replies[Answer])
            ruling = await self.ask("decision", "adjudicate", {**packet, "writer": defense}, Replies[Judgment])
            seen.append("writer response")
            for reply in defense["replies"]:
                ledger["findings"][reply["id"]]["response"] = reply["response"]
            for decision in ruling["replies"]:
                ledger["findings"][decision["id"]]["judgment"] = decision
        eligible = [key for key, item in findings.items() if item["judgment"]["disposition"] == "test"]
        priority = None
        priorities: list[str] = []
        if eligible:
            selection = {**material, "editor": editor, "findings": findings, "eligible": eligible}
            priority = await self.ask("priority", "prioritize", selection, Priority)
            seen.append("editor rulings")
            if priority["choice"] != "none":
                priorities.append(
                    f"{priority['choice']}: {priority['experiment']} "
                    f"Protect: {priority['protect']} Reconsider if: {priority['reconsider_if']}"
                )
        ledger["priority"] = priority
        ledger["turns"] = []
        for index, stage in enumerate(self.steps):
            receipt = json.loads((self.folder / f"{stage}.json").read_text(encoding="utf8"))
            job = receipt["job"]
            person = self.brief.roles.get(job, Practitioner())
            ledger["turns"].append(
                {
                    "stage": stage,
                    "job": job,
                    "model": receipt["model"],
                    "origin": person.name or f"Twice Told {job}",
                    "perspective": person.perspective or job,
                    "material_seen": [
                        "manuscript",
                        *([] if stage == "editor" and self.brief.discovery else self.steps[:index]),
                        *(
                            [f"prior observation from {p.origin}" for p in self.brief.objections or []]
                            if stage in ("writer", "decision", "priority")
                            else []
                        ),
                    ],
                }
            )
        save(self.folder / "findings.json", encode(ledger))
        report = {"assessment": encode(ledger), "protect": editor["protect"], "priorities": priorities}
        return {
            "status": "complete",
            "revision": digest(text),
            "findings": ledger["findings"],
            "priority": priority,
            "handoff": self.handoff("editor", report, seen),
        }

    async def try_scenes(self, brief: Data, contributions: Data, witnesses: list[str]) -> Data:
        ideas = await self.ask("questions", "questions", brief, Questions)
        samples = await self.ask("samples", "samples", {**brief, **ideas}, Samples)
        reader = self.brief.roles.get("reader", Practitioner())
        trials = []
        for i, text in enumerate(samples["passages"], 1):
            response = await self.ask(f"reaction-{i}", "sample-read", {"audience_text": text}, Reading)
            reaction = Handoff[Reading](
                revision=digest(text),
                origin=reader.name or "Twice Told reader",
                perspective=reader.perspective or "reader",
                material_seen=["excerpt alone"],
                report=Reading.model_validate(response),
            )
            trials.append({"question": ideas["questions"][i - 1], "text": text, "reading": reaction.model_dump()})
        preference = {"favorite": samples["favorite"], "rationale": samples["rationale"]}
        evidence = {"trials": trials, "provisional": preference}
        material = {**brief, **contributions, **evidence}
        choice = await self.ask("scene-test", "scene-test", material, Selection)
        seen = ["source text", "word range", "questions and samples", "three isolated reactions", *witnesses]
        if self.brief.direction:
            seen.append("commission direction")
        return {
            "status": "complete",
            "revision": digest(self.brief.text),
            **evidence,
            "selected": choice["selected"],
            "handoff": self.handoff("writer", SceneTest.model_validate(choice).model_dump(), seen),
        }

    async def review_brief(self) -> Data:
        text = self.brief.text
        save(self.folder / "source.md", text)
        material = {"manuscript": text, "direction": self.brief.direction}
        copy = await self.ask("summary", "summarize", material, BriefCopy)
        if copy["excerpt"] not in text:
            copy = await self.ask(
                "corrected",
                "summarize",
                {**material, "retry": "The sample did not match. Copy a continuous passage exactly."},
                BriefCopy,
            )
        if copy["excerpt"] not in text:
            raise TwiceToldError(
                "excerpt-mismatch",
                "The proposed quotation is absent from this revision.",
                "Inspect source.md and try a new brief in a fresh directory.",
            )
        reading = await self.read("brief-reader", copy["summary"])
        report = await self.ask(
            "brief-editor",
            "brief-check",
            {
                **material,
                **copy,
                "reading": json.loads((self.folder / "brief-reader.json").read_text(encoding="utf8"))["result"],
            },
            BriefJudgment,
        )
        issues = list(dict.fromkeys(reading["blocking_issues"] + report["blocking_issues"]))
        status = "needs-review" if issues else "complete"
        save(self.folder / "brief.html", render_brief(copy, report, issues, text))
        return {
            "status": status,
            "revision": digest(text),
            "brief": copy,
            "summary_words": len(copy["summary"].split()),
            "judgment": report,
            "reading": reading,
            "blocking_issues": issues,
        }

    async def perform(self) -> Data:
        b = self.brief
        brief = b.model_dump(
            exclude_none=True, include={"text", "direction", "minimum", "maximum", "length", "approved_condensed"}
        )
        if b.mode == "review-brief":
            return await self.review_brief()
        if b.mode == "challenge":
            return await self.challenge()
        if b.mode == "condensed":
            item = await self.ask("condensed", "condensed", brief, Writing)
            save(self.folder / "condensed.md", prose(item))
            return self.measure(item, None)
        contributions: Data = {}
        witnesses = []
        if b.advice:
            contributions["advice"] = [item.model_dump() for item in b.advice]
            witnesses.extend(f"advice from {item.origin}" for item in b.advice)
        if b.author_choice:
            contributions["author_choice"] = b.author_choice.model_dump(exclude_none=True)
        if b.mode == "range-check":
            manuscripts = [b.text, *(b.companions or [])]
            material = {"manuscripts": manuscripts}
            report = await self.ask("range-check", "range-check", material, Editorial)
            return {
                "status": "complete",
                "revisions": [digest(item) for item in manuscripts],
                "report": report,
            }
        if b.mode == "audit":
            assert b.editorial is not None
            material = {"manuscript": b.text, "assessment_to_check": b.editorial.model_dump()}
            findings = await self.ask("audit", "audit", material, Editorial)
            seen = ["manuscript", f"assessment from {b.editorial.origin}"]
            return {"status": "complete", "revision": digest(b.text), "handoff": self.handoff("editor", findings, seen)}
        if b.mode == "revisit":
            assert b.earlier is not None
            assert b.reading is not None
            material = {
                "earlier": b.earlier.model_dump(),
                "current": {"text": b.text, "reading": b.reading.model_dump()},
                "direction": b.direction,
            }
            report = await self.ask("revisit", "revisit", material, Reassessment)
            seen = [
                f"earlier manuscript {b.earlier.reading.revision} and reading by {b.earlier.reading.origin}",
                f"current manuscript and reading by {b.reading.origin}",
            ]
            if b.direction:
                seen.append("commission direction")
            return {"status": "complete", "revision": digest(b.text), "handoff": self.handoff("editor", report, seen)}
        if b.mode == "scene-test":
            return await self.try_scenes(brief, contributions, witnesses)
        if b.mode in ("assess", "critique", "develop"):
            stages: dict[str, tuple[Job, type[BaseModel]]] = {
                "assess": ("editor", Editorial),
                "critique": ("critic", Criticism),
                "develop": ("writer", Development),
            }
            job, schema = stages[b.mode]
            material = {"manuscript": b.text} if job != "writer" else {**brief, **contributions}
            seen = ["manuscript"] if job != "writer" else ["source text", "word range", *witnesses]
            if b.direction:
                seen.append("commission direction")
            report = await self.ask(b.mode, b.mode, material, schema)
            return {"status": "complete", "revision": digest(b.text), "handoff": self.handoff(job, report, seen)}
        if b.mode in ("pitch", "repitch", "teaser"):
            if b.mode == "repitch":
                pitches = [await self.ask("options", b.mode, brief, Prose)]
            else:
                options = await self.ask("options", b.mode, brief, Options)
                pitches = options["pitches"]
            readings = []
            for i, item in enumerate(pitches, 1):
                text = prose(item)
                save(self.folder / f"pitch-{i}.md", text)
                readings.append(await self.read(f"reader-{i}", text))
            if b.mode != "teaser":
                for i, (item, reading) in enumerate(zip(pitches, readings, strict=True), 1):
                    reader = json.loads((self.folder / f"reader-{i}.json").read_text(encoding="utf8"))["result"]
                    review = await self.ask(
                        f"editor-{i}", "pitch-review", {"pitch": prose(item), "reader": reader}, PitchReview
                    )
                    reading["editor"] = f"editor-{i}.json"
                    reading["editor_issues"] = review["blocking_issues"]
            return {
                "pitches": readings,
                "status": "needs-review"
                if any(r["blocking_issues"] or r.get("editor_issues") for r in readings)
                else "complete",
            }
        if b.mode == "cold-read":
            report = await self.ask("reader", "read", {"audience_text": b.text}, Reading)
            return {
                "status": "complete",
                "revision": digest(b.text),
                "reading": "reader",
                "blocking_issues": report["blocking_issues"],
                "handoff": self.handoff("reader", report, ["audience text"]),
            }
        if b.mode in ("diagnose", "redraft"):
            save(self.folder / "source.md", b.text)
            supplied: Data = {"manuscript": b.text, "commission": {"direction": b.direction}}
            supplied.update(contributions)
            seen = ["manuscript", *witnesses]
            if b.direction:
                seen.append("commission direction")
            if b.reading is not None:
                supplied["reader"] = b.reading.model_dump()
                seen.append(f"reading from {b.reading.origin}")
            if b.opening:
                supplied["opening"] = b.opening.model_dump()
                seen.append(f"opening {b.opening.reading.revision} and reading by {b.opening.reading.origin}")
            if b.mode == "diagnose":
                diagnosis = await self.ask("editor", "edit", supplied, Editorial)
                return {
                    "status": "complete",
                    "revision": digest(b.text),
                    "editor": "editor.json",
                    "handoff": self.handoff("editor", diagnosis, seen),
                }
            assert b.editorial is not None
            supplied["commission"] = b.model_dump(
                exclude_none=True, include={"direction", "minimum", "maximum", "length"}
            )
            supplied["editor"] = b.editorial.model_dump()
            supplied["measured_words_including_title"] = len(b.text.split())
            revised = await self.ask("revision", "revise", supplied, Writing)
            save(self.folder / "draft.md", prose(revised))
            return {
                **self.measure(revised, None),
                "verified": False,
                "author_decisions": revised["author_decisions"],
                "source_revision": digest(b.text),
            }
        draft_context: Data = {}
        if b.mode in ("edit", "revise"):
            text = b.text
            save(self.folder / "source.md", text)
        else:
            draft = await self.ask("draft", "write", {**brief, **contributions}, Writing)
            draft_context["draft_author_decisions"] = draft["author_decisions"]
            text = prose(draft)
            save(self.folder / "draft.md", text)
            if b.mode == "draft":
                return self.measure(draft, None)
        first = await self.read("reader", text)
        reader = json.loads((self.folder / "reader.json").read_text(encoding="utf8"))["result"]
        context = {"commission": brief, "manuscript": text, "reader": reader}
        if b.mode == "edit":
            context["commission"] = {"task": "Assess the supplied passage on its own terms.", "direction": b.direction}
        editor = await self.ask("editor", "edit", context, Editorial)
        if b.mode == "edit":
            return {"status": "complete", "editor": "editor.json", **first}
        work = await self.ask(
            "revision",
            "revise",
            {**context, **draft_context, "editor": editor, "measured_words_including_title": len(text.split())},
            Writing,
        )
        for index in range(3):
            name = f"version-{index + 1}"
            save(self.folder / f"{name}.md", prose(work))
            words = len(work["body"].split())
            if b.within_limits(words) or index == 2:
                break
            work = await self.ask(
                f"resize-{index + 1}", "resize", {"commission": brief, "current": work, "body_words": words}, Writing
            )
        final = await self.read("final-reader", prose(work))
        result = self.measure(work, final)
        save(self.folder / "story.md", prose(work))
        return result

    def measure(self, item: Data, reading: Data | None) -> Data:
        words = len(item["body"].split())
        choice = self.brief.author_choice
        issues = choice.report.conflicts(prose(item)) if choice else []
        ok = not issues and self.brief.within_limits(words) and not (reading and reading["blocking_issues"])
        return {
            "status": "complete" if ok else "needs-review",
            **({"choice_conflicts": issues} if issues else {}),
            "body_words": words,
            "count_method": "whitespace-delimited body words, title excluded",
            **({"approved_revision": digest(self.brief.approved_condensed)} if self.brief.approved_condensed else {}),
            "revision": digest(prose(item)),
            "review": reading,
        }


async def commission(
    request: Commission,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Run or recover one assignment in a dedicated folder."""
    provider, selected = select_intelligence(intelligence, agent_provider, model, DEFAULT_INTELLIGENCE_MODELS)
    try:
        request = Commission.model_validate(request.model_dump())
        desk = Desk(request, directory, provider, selected, reasoning_effort, intelligence, agent_provider)
        directory.mkdir(parents=True, exist_ok=True)
        save(
            directory / "request.json",
            encode(
                {
                    "brief": request.model_dump(exclude_none=True, exclude={"roles"} if not request.roles else set()),
                    "provider": provider.implementation,
                    **({"challenge_format": 2} if request.mode == "challenge" else {}),
                    "model": selected,
                    "effort": reasoning_effort,
                }
            ),
        )
        try:
            result = await desk.perform()
        except StopError as stop:
            return {
                "status": str(stop),
                "steps": desk.steps,
                "directory": str(directory.resolve()),
                "next": "Inspect retained stages. Remove the control file to resume the same request.",
            }
        result["steps"] = desk.steps
        save(directory / "result.json", encode(result))
        outputs = {
            "repitch": ["pitch-1.md"],
            "teaser": ["pitch-1.md", "pitch-2.md", "pitch-3.md"],
            "pitch": ["pitch-1.md", "pitch-2.md", "pitch-3.md"],
            "review-brief": ["brief.html", "source.md", "result.json"],
            "condensed": ["condensed.md"],
            "draft": ["draft.md"],
            "assess": ["handoff.json", "assess.json"],
            "audit": ["handoff.json", "audit.json"],
            "critique": ["handoff.json", "critique.json"],
            "range-check": ["range-check.json", "result.json"],
            "develop": ["handoff.json", "develop.json"],
            "scene-test": ["handoff.json", "result.json", *(f"{s}.json" for s in desk.steps)],
            "revisit": ["handoff.json", "revisit.json"],
            "edit": ["reader.json", "editor.json"],
            "cold-read": ["reader.json", "handoff.json"],
            "challenge": ["findings.json", "handoff.json", *(f"{s}.json" for s in desk.steps)],
            "diagnose": ["editor.json", "handoff.json"],
            "redraft": ["draft.md", "revision.json"],
            "revise": ["story.md"],
            "write": ["story.md"],
        }[request.mode]
        return {
            **result,
            "directory": str(directory.resolve()),
            "outputs": outputs,
            "next": "Resolve choice_conflicts in a new revision before a fresh reading."
            if result.get("choice_conflicts")
            else "Check the draft's length and commission a fresh cold-read of draft.md before relying on it."
            if request.mode == "redraft"
            else "Inspect the flagged readings, editorial findings or length before use."
            if result["status"] == "needs-review"
            else "Review the turns, voice and ending. Only after selection supply approved_condensed to draft or write."
            if request.mode == "condensed"
            else "Choose a pitch and supply it to condensed, draft or write."
            if request.mode in ("pitch", "repitch")
            else "Read the named outputs. Use a new directory for changes.",
        }
    except (OSError, ValidationError, ValueError, KeyError, TypeError) as exc:
        raise TwiceToldError(
            "invalid-stage",
            f"Cannot complete assignment in {directory}: {exc}",
            "Inspect saved stages and permissions. Retry with intact files or supply a fresh directory.",
        ) from exc
