"""Narrative consultation and commissioning capabilities. Each stage receives only its own material."""

import asyncio
from hashlib import sha256
import json
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from twice_told.intelligence.interface import Intelligence, select_intelligence
from twice_told.intelligence.schemas import AgentRequest
from twice_told.schemas import DEFAULT_INTELLIGENCE_MODELS, AgentProvider, ReasoningEffort, TwiceToldError

ROOT = Path(__file__).parent
Data = dict[str, Any]
type Job = Literal["writer", "editor", "reader", "critic"]
type LengthTarget = Literal["natural"] | Annotated[int, Field(strict=True, gt=0)]


class Reading(BaseModel):
    retelling: str = Field(min_length=1)
    experience: str = Field(min_length=1)
    preserve: str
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


class Development(BaseModel):
    conviction: str = Field(pattern=r"\S")
    first_path: str = Field(pattern=r"\S")
    second_path: str = Field(pattern=r"\S")
    recommendation: str = Field(pattern=r"\S")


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


type Advisory = Handoff[Development | Editorial | Criticism | Note | Reassessment]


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


def _check_revisions(text: str, reports: list[Handoff[Any] | None]) -> None:
    expected = digest(text)
    for report in reports:
        if report is not None and report.revision != expected:
            raise ValueError("Report revision mismatch. Restore the exact text or obtain a fresh report.")


class _BaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roles: dict[Job, Practitioner] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=900, gt=0)


class _TextRequest(_BaseRequest):
    text: str

    @model_validator(mode="after")
    def check_text(self) -> Self:
        if not self.text.strip():
            raise ValueError("Supply nonblank text.")
        return self


class _LengthRequest(_TextRequest):
    direction: str = ""
    minimum: int | None = Field(default=None, gt=0)
    maximum: int | None = Field(default=None, gt=0)
    length: LengthTarget | None = None

    @model_validator(mode="after")
    def check_length(self) -> Self:
        if self.length is not None:
            if self.minimum is not None or self.maximum is not None:
                raise ValueError("Choose a hard range, a soft target or natural length.")
        else:
            self.minimum = self.minimum or 2700
            self.maximum = self.maximum or 3300
        if self.minimum and self.maximum and self.minimum > self.maximum:
            raise ValueError("Supply an ordered word range.")
        return self

    def within_limits(self, words: int) -> bool:
        return (self.minimum is None or words >= self.minimum) and (self.maximum is None or words <= self.maximum)


class ColdReadRequest(_TextRequest):
    """Uncontaminated first-time reader request. Accepts only audience text and general reader profile."""


class AssessRequest(_TextRequest):
    """Independent developmental assessment request. Accepts only manuscript text and general editor profile."""


class CritiqueRequest(_TextRequest):
    """Independent literary criticism request. Accepts only manuscript text and general critic profile."""


class RangeCheckRequest(_BaseRequest):
    """Cross-manuscript habit check. Accepts two or more distinct manuscripts and no direction."""

    texts: list[str] = Field(min_length=2)

    @model_validator(mode="after")
    def check_corpus(self) -> Self:
        if any(not item.strip() for item in self.texts):
            raise ValueError("Supply nonblank manuscripts for range-check.")
        if len({item.strip() for item in self.texts}) != len(self.texts):
            raise ValueError("Supply distinct manuscripts for range-check.")
        return self


class DiagnoseRequest(_TextRequest):
    """Editorial diagnosis informed by a reading (supplied or freshly commissioned) and optional direction."""

    reading: Handoff[Reading] | None = None
    opening: TextReading | None = None
    direction: str = ""
    advice: list[Advisory] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def check_diagnose(self) -> Self:
        if self.opening:
            prefix = self.opening.text
            if (
                prefix == self.text
                or not self.text.startswith(prefix)
                or self.opening.reading.revision != digest(prefix)
            ):
                raise ValueError("Opening must be a shorter exact prefix with its own matching reading.")
        _check_revisions(self.text, [self.reading, *(self.advice or [])])
        return self


class RevisitRequest(_TextRequest):
    """Compare an earlier manuscript and its reading against the current manuscript and its reading."""

    reading: Handoff[Reading]
    earlier: TextReading
    direction: str = ""

    @model_validator(mode="after")
    def check_revisit(self) -> Self:
        if self.earlier.reading.revision != digest(self.earlier.text) or self.earlier.text == self.text:
            raise ValueError("Earlier revision mismatch or identical text. Provide two distinct, matched versions.")
        _check_revisions(self.text, [self.reading])
        return self


class DevelopRequest(_LengthRequest):
    """Explore competing structural directions from a premise or draft without writing a manuscript."""

    advice: list[Advisory] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def check_develop(self) -> Self:
        _check_revisions(self.text, [*(self.advice or [])])
        return self


class PitchRequest(_LengthRequest):
    """Commission standalone pitches with endings, a single repitch, or spoiler-free teasers."""

    single: bool = False
    spoiler_free: bool = False

    @model_validator(mode="after")
    def check_pitch(self) -> Self:
        if self.single and self.spoiler_free:
            raise ValueError("Choose either single (repitch) or spoiler_free (teaser), not both.")
        return self


class DraftRequest(_LengthRequest):
    """Commission an unedited first draft from a premise or selected pitch."""

    advice: list[Advisory] | None = Field(default=None, min_length=1)
    author_choice: Handoff[AuthorChoice] | None = None

    @model_validator(mode="after")
    def check_draft(self) -> Self:
        _check_revisions(self.text, [self.author_choice, *(self.advice or [])])
        return self


class WriteRequest(_LengthRequest):
    """Commission a complete narrative with independent reading, editorial review, revision and verification."""

    advice: list[Handoff[Development]] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def check_write(self) -> Self:
        _check_revisions(self.text, [*(self.advice or [])])
        return self


class RedraftRequest(_LengthRequest):
    """Rewrite or revise an existing manuscript under explicit direction, editorial findings or author choice."""

    editorial: Handoff[Editorial] | None = None
    reading: Handoff[Reading] | None = None
    advice: list[Advisory] | None = Field(default=None, min_length=1)
    author_choice: Handoff[AuthorChoice] | None = None
    verify: bool = False

    @model_validator(mode="after")
    def check_redraft(self) -> Self:
        if not any((self.direction.strip(), self.editorial, self.advice, self.author_choice)):
            raise ValueError("Supply direction, an editorial handoff, advice or author_choice for redraft.")
        _check_revisions(self.text, [self.reading, self.editorial, self.author_choice, *(self.advice or [])])
        return self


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
        roles: dict[Job, Practitioner],
        timeout_seconds: int,
        folder: Path,
        provider: Intelligence,
        model: str,
        effort: ReasoningEffort,
        intelligence: Intelligence | None = None,
        agent_provider: AgentProvider | None = None,
        length: LengthTarget | None = None,
        has_opening: bool = False,
    ) -> None:
        self.roles = roles
        self.timeout_seconds = timeout_seconds
        self.folder = folder
        self.providers = {model: provider}
        self.injected = intelligence
        self.agent_provider = agent_provider
        self.model = model
        self.effort = effort
        self.length = length
        self.has_opening = has_opening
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
        if role in {"assess", "edit", "pitch-review"}:
            parts.append("enactment")
        job: Job = "writer"
        if role == "read":
            job = "reader"
        elif role in {"edit", "pitch-review", "assess", "revisit"}:
            job = "editor"
        elif role in {"critique", "range-check"}:
            job = "critic"
        if self.has_opening and role == "edit":
            parts.append("opening")
        if "advice" in material or "author_choice" in material:
            parts.append("authority")
        if role == "revise" and "draft_author_decisions" in material:
            parts.append("draft-intent")
        practitioner = self.roles.get(job, Practitioner())
        selected = practitioner.model or self.model
        if practitioner.name or practitioner.perspective:
            parts.append("practitioner")
            material = {**material, "practitioner": practitioner.model_dump(exclude={"model"})}
        if role in {"pitch", "repitch"}:
            parts.append("arc")
        if role in {"write", "revise", "resize", "edit"}:
            parts.append("forms")
        if role in {"pitch", "repitch", "write", "revise", "resize", "edit", "develop"}:
            parts.append("evidence")
        prompt = "\n\n".join([(ROOT / f"{part}.md").read_text(encoding="utf8") for part in parts])
        if self.length is not None and role in {
            "develop",
            "write",
            "revise",
            "edit",
            "pitch",
            "repitch",
            "teaser",
        }:
            instruction = (
                "Use as much or as little space as the material warrants. Stop when the work is complete."
                if self.length == "natural"
                else f"Aim for about {self.length} body words. Allow variation for the work."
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
                timeout_seconds=self.timeout_seconds,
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

    def handoff(self, role: Job, text: str, report: Data, seen: list[str]) -> Data:
        practitioner = self.roles.get(role)
        envelope = {
            "origin": (practitioner and practitioner.name) or f"Twice Told {role}",
            "perspective": (practitioner and practitioner.perspective) or role,
            "revision": digest(text),
            "material_seen": seen,
            "report": report,
        }
        save(self.folder / "handoff.json", encode(envelope))
        return envelope


def _measure(
    item: Data,
    request: _LengthRequest,
    reading: Data | None,
    author_choice: Handoff[AuthorChoice] | None = None,
) -> Data:
    words = len(item["body"].split())
    issues = author_choice.report.conflicts(prose(item)) if author_choice else []
    ok = not issues and request.within_limits(words) and not (reading and reading["blocking_issues"])
    return {
        "status": "complete" if ok else "needs-review",
        **({"choice_conflicts": issues} if issues else {}),
        "body_words": words,
        "count_method": "whitespace-delimited body words, title excluded",
        "revision": digest(prose(item)),
        "review": reading,
    }


def _contributions(
    advice: list[Any] | None = None, author_choice: Handoff[AuthorChoice] | None = None
) -> tuple[Data, list[str]]:
    contributions: Data = {}
    witnesses: list[str] = []
    if advice:
        contributions["advice"] = [item.model_dump() for item in advice]
        witnesses.extend(f"advice from {item.origin}" for item in advice)
    if author_choice:
        contributions["author_choice"] = author_choice.model_dump(exclude_none=True)
    return contributions, witnesses


async def _run(
    capability_name: str,
    request: _BaseRequest,
    directory: Path,
    agent_provider: AgentProvider | None,
    model: str | None,
    reasoning_effort: ReasoningEffort,
    intelligence: Intelligence | None,
    work: Any,
    outputs: list[str],
    next_step: Any,
    length: LengthTarget | None = None,
    has_opening: bool = False,
) -> Data:
    provider, selected = select_intelligence(intelligence, agent_provider, model, DEFAULT_INTELLIGENCE_MODELS)
    try:
        validated = type(request).model_validate(request.model_dump())
        desk = Desk(
            roles=validated.roles,
            timeout_seconds=validated.timeout_seconds,
            folder=directory,
            provider=provider,
            model=selected,
            effort=reasoning_effort,
            intelligence=intelligence,
            agent_provider=agent_provider,
            length=length,
            has_opening=has_opening,
        )
        directory.mkdir(parents=True, exist_ok=True)
        save(
            directory / "request.json",
            encode(
                {
                    "capability": capability_name,
                    "request": validated.model_dump(
                        exclude_none=True, exclude={"roles"} if not validated.roles else set()
                    ),
                    "provider": provider.implementation,
                    "model": selected,
                    "effort": reasoning_effort,
                }
            ),
        )
        try:
            result = await work(desk, validated)
        except StopError as stop:
            return {
                "status": str(stop),
                "steps": desk.steps,
                "directory": str(directory.resolve()),
                "next": "Inspect retained stages. Remove the control file to resume the same request.",
            }
        result["steps"] = desk.steps
        save(directory / "result.json", encode(result))
        return {
            **result,
            "directory": str(directory.resolve()),
            "outputs": outputs,
            "next": next_step(result),
        }
    except (OSError, ValidationError, ValueError, KeyError, TypeError) as exc:
        raise TwiceToldError(
            "invalid-stage",
            f"Cannot complete {capability_name} in {directory}: {exc}",
            "Inspect saved stages and permissions. Retry with intact files or supply a fresh directory.",
        ) from exc


async def cold_read(
    request: ColdReadRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Obtain an uncontaminated first-time reader response to audience prose."""

    async def work(desk: Desk, req: ColdReadRequest) -> Data:
        report = await desk.ask("reader", "read", {"audience_text": req.text}, Reading)
        return {
            "status": "complete",
            "revision": digest(req.text),
            "reading": "reader",
            "blocking_issues": report["blocking_issues"],
            "handoff": desk.handoff("reader", req.text, report, ["audience text"]),
        }

    return await _run(
        "cold-read",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["reader.json", "handoff.json"],
        lambda _: "Read handoff.json or pass it as reading to diagnose or revisit.",
    )


async def assess(
    request: AssessRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Obtain an independent developmental assessment of a manuscript without a brief."""

    async def work(desk: Desk, req: AssessRequest) -> Data:
        report = await desk.ask("assess", "assess", {"manuscript": req.text}, Editorial)
        return {
            "status": "complete",
            "revision": digest(req.text),
            "handoff": desk.handoff("editor", req.text, report, ["manuscript"]),
        }

    return await _run(
        "assess",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["handoff.json", "assess.json"],
        lambda _: "Read handoff.json. Pass it as advice to diagnose, draft or redraft if useful.",
    )


async def critique(
    request: CritiqueRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Obtain an independent literary critique testing form and competing interpretations."""

    async def work(desk: Desk, req: CritiqueRequest) -> Data:
        report = await desk.ask("critique", "critique", {"manuscript": req.text}, Criticism)
        return {
            "status": "complete",
            "revision": digest(req.text),
            "handoff": desk.handoff("critic", req.text, report, ["manuscript"]),
        }

    return await _run(
        "critique",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["handoff.json", "critique.json"],
        lambda _: "Read handoff.json. Pass it as advice to diagnose, draft or redraft if useful.",
    )


async def diagnose(
    request: DiagnoseRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Diagnose a manuscript using a supplied or fresh cold reading and optional direction."""

    async def work(desk: Desk, req: DiagnoseRequest) -> Data:
        save(desk.folder / "source.md", req.text)
        contributions, witnesses = _contributions(req.advice)
        supplied: Data = {"manuscript": req.text, "commission": {"direction": req.direction}}
        supplied.update(contributions)
        seen = ["manuscript", *witnesses]
        if req.direction:
            seen.append("commission direction")
        if req.reading is not None:
            supplied["reader"] = req.reading.model_dump()
            seen.append(f"reading from {req.reading.origin}")
            reading_meta: Data = {}
        else:
            first = await desk.read("reader", req.text)
            reader_result = json.loads((desk.folder / "reader.json").read_text(encoding="utf8"))["result"]
            supplied["reader"] = reader_result
            seen.append("fresh cold reading")
            reading_meta = {"reading": first["reading"], "blocking_issues": first["blocking_issues"]}
        if req.opening:
            supplied["opening"] = req.opening.model_dump()
            seen.append(f"opening {req.opening.reading.revision} and reading by {req.opening.reading.origin}")
        diagnosis = await desk.ask("editor", "edit", supplied, Editorial)
        return {
            "status": "complete",
            "revision": digest(req.text),
            "editor": "editor.json",
            **reading_meta,
            "handoff": desk.handoff("editor", req.text, diagnosis, seen),
        }

    outputs = (
        ["editor.json", "handoff.json"]
        if request.reading is not None
        else ["reader.json", "editor.json", "handoff.json"]
    )
    return await _run(
        "diagnose",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        outputs,
        lambda _: "Read handoff.json. Act on selected findings yourself or pass handoff.json to redraft.",
        has_opening=request.opening is not None,
    )


async def revisit(
    request: RevisitRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Compare an earlier manuscript and reading against the current manuscript and its reading."""

    async def work(desk: Desk, req: RevisitRequest) -> Data:
        material = {
            "earlier": req.earlier.model_dump(),
            "current": {"text": req.text, "reading": req.reading.model_dump()},
            "direction": req.direction,
        }
        report = await desk.ask("revisit", "revisit", material, Reassessment)
        seen = [
            f"earlier manuscript {req.earlier.reading.revision} and reading by {req.earlier.reading.origin}",
            f"current manuscript and reading by {req.reading.origin}",
        ]
        if req.direction:
            seen.append("commission direction")
        return {
            "status": "complete",
            "revision": digest(req.text),
            "handoff": desk.handoff("editor", req.text, report, seen),
        }

    return await _run(
        "revisit",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["handoff.json", "revisit.json"],
        lambda _: "Read handoff.json for what changed, what persisted and whether to keep or test.",
    )


async def develop(
    request: DevelopRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Explore two competing structural directions from a premise or draft."""

    async def work(desk: Desk, req: DevelopRequest) -> Data:
        brief = req.model_dump(exclude_none=True, include={"text", "direction", "minimum", "maximum", "length"})
        contributions, witnesses = _contributions(req.advice)
        seen = ["source text", "word range", *witnesses]
        if req.direction:
            seen.append("commission direction")
        report = await desk.ask("develop", "develop", {**brief, **contributions}, Development)
        return {
            "status": "complete",
            "revision": digest(req.text),
            "handoff": desk.handoff("writer", req.text, report, seen),
        }

    return await _run(
        "develop",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["handoff.json", "develop.json"],
        lambda _: "Read handoff.json to compare the two directions or pass it as advice to draft or write.",
        length=request.length,
    )


async def range_check(
    request: RangeCheckRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Check a set of distinct manuscripts for recurring habits of voice, syntax and plot machinery."""

    async def work(desk: Desk, req: RangeCheckRequest) -> Data:
        report = await desk.ask("range-check", "range-check", {"manuscripts": req.texts}, Editorial)
        return {
            "status": "complete",
            "revisions": [digest(item) for item in req.texts],
            "report": report,
        }

    return await _run(
        "range-check",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["range-check.json", "result.json"],
        lambda _: "Read result.json for recurring habits and craft experiments across the supplied manuscripts.",
    )


async def pitch(
    request: PitchRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Commission standalone pitches with endings, a single repitch, or spoiler-free teasers."""

    async def work(desk: Desk, req: PitchRequest) -> Data:
        brief = req.model_dump(exclude_none=True, include={"text", "direction", "minimum", "maximum", "length"})
        if req.single:
            pitches = [await desk.ask("options", "repitch", brief, Prose)]
        else:
            role = "teaser" if req.spoiler_free else "pitch"
            options = await desk.ask("options", role, brief, Options)
            pitches = options["pitches"]
        readings = []
        for i, item in enumerate(pitches, 1):
            text = prose(item)
            save(desk.folder / f"pitch-{i}.md", text)
            readings.append(await desk.read(f"reader-{i}", text))
        if not req.spoiler_free:
            for i, (item, reading) in enumerate(zip(pitches, readings, strict=True), 1):
                reader = json.loads((desk.folder / f"reader-{i}.json").read_text(encoding="utf8"))["result"]
                review = await desk.ask(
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

    outputs = ["pitch-1.md"] if request.single else ["pitch-1.md", "pitch-2.md", "pitch-3.md"]

    def next_step(result: Data) -> str:
        if result["status"] == "needs-review":
            return "Inspect the flagged readings or editorial findings before selecting a pitch."
        if request.spoiler_free:
            return "Read pitch-1.md through pitch-3.md."
        return "Choose a pitch and write from it yourself, or pass it to draft or write."

    return await _run(
        "pitch",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        outputs,
        next_step,
        length=request.length,
    )


async def draft(
    request: DraftRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Commission an unedited first draft from a premise or selected pitch."""

    async def work(desk: Desk, req: DraftRequest) -> Data:
        brief = req.model_dump(exclude_none=True, include={"text", "direction", "minimum", "maximum", "length"})
        contributions, _ = _contributions(req.advice, req.author_choice)
        item = await desk.ask("draft", "write", {**brief, **contributions}, Writing)
        save(desk.folder / "draft.md", prose(item))
        return {
            **_measure(item, req, None, req.author_choice),
            "author_decisions": item["author_decisions"],
        }

    def next_step(result: Data) -> str:
        if result.get("choice_conflicts"):
            return "Resolve choice_conflicts in a new revision before a fresh reading."
        if result["status"] == "needs-review":
            return "Inspect length and draft.md before use, then obtain a fresh cold-read."
        return "Read draft.md and run cold-read or assess before relying on it."

    return await _run(
        "draft",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["draft.md"],
        next_step,
        length=request.length,
    )


async def write(
    request: WriteRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Commission a complete narrative including independent reading, editorial review, revision and final reading."""

    async def work(desk: Desk, req: WriteRequest) -> Data:
        brief = req.model_dump(exclude_none=True, include={"text", "direction", "minimum", "maximum", "length"})
        contributions, _ = _contributions(req.advice)
        first_draft = await desk.ask("draft", "write", {**brief, **contributions}, Writing)
        text = prose(first_draft)
        save(desk.folder / "draft.md", text)
        first_read = await desk.read("reader", text)
        reader = json.loads((desk.folder / "reader.json").read_text(encoding="utf8"))["result"]
        context = {"commission": brief, "manuscript": text, "reader": reader}
        editor = await desk.ask("editor", "edit", context, Editorial)
        revised = await desk.ask(
            "revision",
            "revise",
            {
                **context,
                "draft_author_decisions": first_draft["author_decisions"],
                "editor": editor,
                "measured_words_including_title": len(text.split()),
            },
            Writing,
        )
        for index in range(3):
            name = f"version-{index + 1}"
            save(desk.folder / f"{name}.md", prose(revised))
            words = len(revised["body"].split())
            if req.within_limits(words) or index == 2:
                break
            revised = await desk.ask(
                f"resize-{index + 1}", "resize", {"commission": brief, "current": revised, "body_words": words}, Writing
            )
        final = await desk.read("final-reader", prose(revised))
        result = _measure(revised, req, final)
        result["initial_reading"] = first_read
        save(desk.folder / "story.md", prose(revised))
        return result

    return await _run(
        "write",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        ["story.md"],
        lambda result: (
            "Inspect the flagged readings, editorial findings or length before use."
            if result["status"] == "needs-review"
            else "Read story.md. Use a new directory for changes."
        ),
        length=request.length,
    )


async def redraft(
    request: RedraftRequest,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = "high",
    intelligence: Intelligence | None = None,
) -> Data:
    """Rewrite or revise an existing manuscript under explicit direction, editorial findings or author choice."""

    async def work(desk: Desk, req: RedraftRequest) -> Data:
        save(desk.folder / "source.md", req.text)
        contributions, _ = _contributions(req.advice, req.author_choice)
        supplied: Data = {
            "manuscript": req.text,
            "commission": req.model_dump(exclude_none=True, include={"direction", "minimum", "maximum", "length"}),
            "measured_words_including_title": len(req.text.split()),
            **contributions,
        }
        if req.reading is not None:
            supplied["reader"] = req.reading.model_dump()
        if req.editorial is not None:
            supplied["editor"] = req.editorial.model_dump()
        revised = await desk.ask("revision", "revise", supplied, Writing)
        if not req.verify:
            save(desk.folder / "draft.md", prose(revised))
            return {
                **_measure(revised, req, None, req.author_choice),
                "verified": False,
                "author_decisions": revised["author_decisions"],
                "source_revision": digest(req.text),
            }
        brief = req.model_dump(exclude_none=True, include={"text", "direction", "minimum", "maximum", "length"})
        for index in range(3):
            name = f"version-{index + 1}"
            save(desk.folder / f"{name}.md", prose(revised))
            words = len(revised["body"].split())
            if req.within_limits(words) or index == 2:
                break
            revised = await desk.ask(
                f"resize-{index + 1}", "resize", {"commission": brief, "current": revised, "body_words": words}, Writing
            )
        final = await desk.read("final-reader", prose(revised))
        save(desk.folder / "story.md", prose(revised))
        return {
            **_measure(revised, req, final, req.author_choice),
            "verified": True,
            "author_decisions": revised["author_decisions"],
            "source_revision": digest(req.text),
        }

    outputs = ["story.md", "revision.json", "final-reader.json"] if request.verify else ["draft.md", "revision.json"]

    def next_step(result: Data) -> str:
        if result.get("choice_conflicts"):
            return "Resolve choice_conflicts in a new revision before a fresh reading."
        if request.verify:
            if result["status"] == "needs-review":
                return "Inspect the final reading, editorial findings or length before use."
            return "Read story.md. Use a new directory for further changes."
        return "Check the draft's length and run cold-read on draft.md before relying on it."

    return await _run(
        "redraft",
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
        intelligence,
        work,
        outputs,
        next_step,
        length=request.length,
    )
