"""Bounded fiction commissions. Each stage receives only its own material."""

import asyncio
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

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


class Commission(BaseModel):
    roles: dict[Literal["writer", "editor", "reader"], Practitioner] = Field(default_factory=dict)
    model_config = ConfigDict(extra="forbid")
    mode: Literal["pitch", "repitch", "teaser", "write", "draft", "cold-read", "edit", "revise", "diagnose", "redraft"]
    reading: Handoff[Reading] | None = None
    editorial: Handoff[Editorial] | None = None
    text: str
    direction: str = ""
    minimum: int = Field(default=2700, gt=0)
    maximum: int = Field(default=3300, gt=0)
    timeout_seconds: int = Field(default=900, gt=0)

    @model_validator(mode="after")
    def check_brief(self) -> Self:
        if not self.text.strip() or self.minimum > self.maximum:
            raise ValueError("Supply nonblank text and an ordered word range.")
        if self.mode == "cold-read" and self.direction:
            raise ValueError("Give a cold reader only audience text. Use edit for direction.")
        if self.mode == "diagnose" and self.reading is None:
            raise ValueError("Supply a reading for diagnose or use edit to commission a new reading.")
        if self.reading is not None and self.mode not in ("diagnose", "redraft"):
            raise ValueError("Only diagnose and redraft accept a reading.")
        if self.mode == "redraft" and self.editorial is None:
            raise ValueError("Supply an editorial report for redraft or use revise for a managed review.")
        if self.editorial is not None and self.mode != "redraft":
            raise ValueError("Only redraft accepts an editorial report.")
        for report in (self.reading, self.editorial):
            if report is not None and report.revision != digest(self.text):
                raise ValueError("Report revision mismatch. Restore the exact text or obtain a fresh report.")
        return self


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
        job: Literal["reader", "editor", "writer"] = (
            "reader" if role == "read" else "editor" if role in {"edit", "pitch-review"} else "writer"
        )
        practitioner = self.brief.roles.get(job, Practitioner())
        selected = practitioner.model or self.model
        if practitioner.name or practitioner.perspective:
            parts.append("practitioner")
            material = {**material, "practitioner": practitioner.model_dump(exclude={"model"})}
        if role in {"pitch", "repitch"}:
            parts.append("arc")
        if role in {"write", "revise", "resize", "edit"}:
            parts.append("disclosure")
        prompt = "\n\n".join([(ROOT / f"{part}.md").read_text(encoding="utf8") for part in parts] + [encode(material)])
        identity = digest(prompt + encode(schema.model_json_schema()))
        if path.exists():
            record = json.loads(path.read_text(encoding="utf8"))
            if record["input"] != identity or record["checksum"] != digest(encode(record["result"])):
                raise TwiceToldError(
                    "changed-stage",
                    f"{name} inputs or contents changed.",
                    "Keep earlier work and start in a new directory.",
                )
            data = schema.model_validate(record["result"]).model_dump()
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
            data = schema.model_validate(response.output).model_dump()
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

    def handoff(self, role: Literal["reader", "editor"], report: Data, seen: list[str]) -> Data:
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

    async def perform(self) -> Data:
        b = self.brief
        brief = b.model_dump(include={"text", "direction", "minimum", "maximum"})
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
            seen = ["manuscript"]
            if b.direction:
                seen.append("commission direction")
            if b.reading is not None:
                supplied["reader"] = b.reading.model_dump()
                seen.append(f"reading from {b.reading.origin}")
            if b.mode == "diagnose":
                diagnosis = await self.ask("editor", "edit", supplied, Editorial)
                return {
                    "status": "complete",
                    "revision": digest(b.text),
                    "editor": "editor.json",
                    "handoff": self.handoff("editor", diagnosis, seen),
                }
            assert b.editorial is not None
            supplied["commission"] = b.model_dump(include={"direction", "minimum", "maximum"})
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
        if b.mode in ("edit", "revise"):
            text = b.text
            save(self.folder / "source.md", text)
        else:
            draft = await self.ask("draft", "write", brief, Writing)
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
            {**context, "editor": editor, "measured_words_including_title": len(text.split())},
            Writing,
        )
        for index in range(3):
            name = f"version-{index + 1}"
            save(self.folder / f"{name}.md", prose(work))
            words = len(work["body"].split())
            if b.minimum <= words <= b.maximum or index == 2:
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
        ok = self.brief.minimum <= words <= self.brief.maximum and not (reading and reading["blocking_issues"])
        return {
            "status": "complete" if ok else "needs-review",
            "body_words": words,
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
            "draft": ["draft.md"],
            "edit": ["reader.json", "editor.json"],
            "cold-read": ["reader.json", "handoff.json"],
            "diagnose": ["editor.json", "handoff.json"],
            "redraft": ["draft.md", "revision.json"],
            "revise": ["story.md"],
            "write": ["story.md"],
        }[request.mode]
        return {
            **result,
            "directory": str(directory.resolve()),
            "outputs": outputs,
            "next": "Check the draft's length and commission a fresh cold-read of draft.md before relying on it."
            if request.mode == "redraft"
            else "Inspect the flagged readings, editorial findings or length before use."
            if result["status"] == "needs-review"
            else "Choose a pitch and submit it as text in a new write request."
            if request.mode in ("pitch", "repitch")
            else "Read the named outputs. Use a new directory for changes.",
        }
    except (OSError, ValidationError, ValueError, KeyError, TypeError) as exc:
        raise TwiceToldError(
            "invalid-stage",
            f"Cannot complete assignment in {directory}: {exc}",
            "Inspect saved stages and permissions. Retry with intact files or supply a fresh directory.",
        ) from exc
