"""Command line entry point for Twice Told."""

import asyncio
from collections.abc import Callable, Coroutine
import io
import json
from pathlib import Path
import sys
from typing import Annotated, Any

from pydantic import BaseModel, ValidationError
import typer

# Typer 0.27 vendors Click, so a command that overrides Click's own hooks has to speak the vendored types.
from typer._click import Context, Parameter
from typer._coercion import bool_flag_type_descriptor
from typer.core import TyperCommand, TyperOption
from typer.models import CommandFunctionType

from twice_told import lib
from twice_told.core.skill import DISTRIBUTION
from twice_told.schemas import DEFAULT_INTELLIGENCE_REASONING_EFFORT, AgentProvider, ReasoningEffort, TwiceToldError

RequestPath = Annotated[
    Path | None, typer.Option(exists=True, dir_okay=False, readable=True, help="UTF-8 JSON request file.")
]
TextFileOpt = Annotated[
    Path | None, typer.Option(exists=True, dir_okay=False, readable=True, help="UTF-8 text file for request.text.")
]
TextsFileOpt = Annotated[
    list[Path] | None,
    typer.Option(
        "--text-file",
        exists=True,
        dir_okay=False,
        readable=True,
        help="UTF-8 manuscript file for request.texts (repeat for each manuscript).",
    ),
]
ReadingFileOpt = Annotated[
    Path | None,
    typer.Option(exists=True, dir_okay=False, readable=True, help="UTF-8 JSON handoff file for request.reading."),
]
EditorialFileOpt = Annotated[
    Path | None,
    typer.Option(exists=True, dir_okay=False, readable=True, help="UTF-8 JSON handoff file for request.editorial."),
]
EarlierTextFileOpt = Annotated[
    Path | None,
    typer.Option(exists=True, dir_okay=False, readable=True, help="UTF-8 text file for request.earlier.text."),
]
EarlierReadingFileOpt = Annotated[
    Path | None,
    typer.Option(
        exists=True, dir_okay=False, readable=True, help="UTF-8 JSON handoff file for request.earlier.reading."
    ),
]
DirectionOpt = Annotated[str | None, typer.Option(help="Short direction string for request.direction.")]
LengthOpt = Annotated[int | None, typer.Option(help="Target body word count for request.length.")]
SingleOpt = Annotated[bool | None, typer.Option("--single/--no-single", help="Single repitch mode for pitch.")]
SpoilerFreeOpt = Annotated[
    bool | None, typer.Option("--spoiler-free/--no-spoiler-free", help="Spoiler-free teaser mode for pitch.")
]
VerifyOpt = Annotated[
    bool | None, typer.Option("--verify/--no-verify", help="Run resize + final cold-read on redraft.")
]
WorkDir = Annotated[Path, typer.Option(file_okay=False, help="Dedicated work and result directory.")]
ProviderOpt = Annotated[AgentProvider | None, typer.Option()]
ModelOpt = Annotated[str | None, typer.Option()]
EffortOpt = Annotated[ReasoningEffort, typer.Option()]


class CapabilityCommand(TyperCommand):
    """Every capability answers `-h` with the generated summary and `--help` with its skill from the library."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["add_help_option"] = False
        super().__init__(*args, **kwargs)

    def get_params(self, ctx: Context) -> list[Parameter]:
        def short(ctx: Context, param: Parameter, value: bool) -> None:
            if value and not ctx.resilient_parsing:
                typer.echo(ctx.get_help())
                ctx.exit()

        def capability_skill(ctx: Context, param: Parameter, value: bool) -> None:
            if value and not ctx.resilient_parsing:
                typer.echo(lib.skill(self.name))
                ctx.exit()

        return [
            *super().get_params(ctx),
            TyperOption(
                param_decls=["-h"],
                type_descriptor=bool_flag_type_descriptor(),
                is_flag=True,
                is_eager=True,
                expose_value=False,
                callback=short,
                help="Terse summary of this capability.",
            ),
            TyperOption(
                param_decls=["--help"],
                type_descriptor=bool_flag_type_descriptor(),
                is_flag=True,
                is_eager=True,
                expose_value=False,
                callback=capability_skill,
                help="This capability's skill, for an agent about to call it.",
            ),
        ]


class SmartToolTyper(typer.Typer):
    """A Typer whose commands are CapabilityCommand by default, so a capability added later inherits the help split."""

    def command(
        self, *args: Any, cls: type[TyperCommand] | None = None, **kwargs: Any
    ) -> Callable[[CommandFunctionType], CommandFunctionType]:
        return super().command(*args, cls=cls or CapabilityCommand, **kwargs)


app = SmartToolTyper(
    no_args_is_help=True,
    pretty_exceptions_show_locals=False,
    # `-h` is the terse summary and `--help` is the skill, at both scopes. On the root, the callback's parameter
    # claims `--help` and Click drops a help option name a parameter already took, which leaves the generated
    # summary on `-h`; on a capability, CapabilityCommand splits the two itself.
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _print_skill(value: bool) -> None:
    """Answer the root `--help` with the skill the library composes, leaving `-h` to Typer."""
    if value:
        typer.echo(lib.skill())
        raise typer.Exit()


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"{DISTRIBUTION} {lib.version()}")
        raise typer.Exit()


def _read_text(path: Path, param_hint: str, name: str) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as error:
        raise typer.BadParameter(f"{error}. See {name} --help for the request format.", param_hint=param_hint) from None


def _read_json(path: Path, param_hint: str, name: str) -> Any:
    raw = _read_text(path, param_hint, name)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as error:
        raise typer.BadParameter(
            f"JSON {error.msg}. See {name} --help for the request format.", param_hint=param_hint
        ) from None


def _load_request_base(request: Path | None, name: str) -> dict[str, Any]:
    if request is None:
        return {}
    loaded = _read_json(request, "--request", name)
    if not isinstance(loaded, dict):
        raise typer.BadParameter(
            f"JSON Input should be a valid dictionary. See {name} --help for the request format.",
            param_hint="--request",
        )
    return loaded


def _assemble_payload(
    name: str,
    request: Path | None,
    text_file: Path | None = None,
    text_files: list[Path] | None = None,
    reading_file: Path | None = None,
    editorial_file: Path | None = None,
    earlier_text_file: Path | None = None,
    earlier_reading_file: Path | None = None,
    direction: str | None = None,
    length: int | None = None,
    single: bool | None = None,
    spoiler_free: bool | None = None,
    verify: bool | None = None,
) -> dict[str, Any]:
    payload = _load_request_base(request, name)
    if text_file is not None:
        payload["text"] = _read_text(text_file, "--text-file", name)
    if text_files is not None:
        payload["texts"] = [_read_text(path, "--text-file", name) for path in text_files]
    if reading_file is not None:
        payload["reading"] = _read_json(reading_file, "--reading-file", name)
    if editorial_file is not None:
        payload["editorial"] = _read_json(editorial_file, "--editorial-file", name)
    if earlier_text_file is not None or earlier_reading_file is not None:
        existing_earlier = payload.get("earlier")
        earlier: dict[str, Any] = dict(existing_earlier) if isinstance(existing_earlier, dict) else {}
        if earlier_text_file is not None:
            earlier["text"] = _read_text(earlier_text_file, "--earlier-text-file", name)
        if earlier_reading_file is not None:
            earlier["reading"] = _read_json(earlier_reading_file, "--earlier-reading-file", name)
        payload["earlier"] = earlier
    scalars = {
        "direction": direction,
        "length": length,
        "single": single,
        "spoiler_free": spoiler_free,
        "verify": verify,
    }
    payload.update({key: value for key, value in scalars.items() if value is not None})
    return payload


def _run_capability[T: BaseModel](
    name: str,
    model_cls: type[T],
    runner: Callable[..., Coroutine[Any, Any, dict[str, Any]]],
    payload: dict[str, Any],
    directory: Path,
    agent_provider: AgentProvider | None,
    model: str | None,
    reasoning_effort: ReasoningEffort,
) -> None:
    try:
        assignment = model_cls.model_validate(payload)
    except ValidationError as error:
        issue = error.errors(include_input=False)[0]
        field = ".".join(map(str, issue["loc"])) or "JSON"
        detail = f"{field} {issue['msg']}"
        raise typer.BadParameter(
            f"{detail}. See {name} --help for the request format.", param_hint="--request"
        ) from None
    result = asyncio.run(
        runner(
            request=assignment,
            directory=directory,
            agent_provider=agent_provider,
            model=model,
            reasoning_effort=reasoning_effort,
        )
    )
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


@app.callback()
def cli(
    version: Annotated[
        bool,
        typer.Option("--version", "-V", is_eager=True, callback=_print_version, help="Print the version and exit."),
    ] = False,
    help: Annotated[
        bool,
        typer.Option(
            "--help", is_eager=True, callback=_print_skill, help="This tool's skill, for an agent driving it."
        ),
    ] = False,
) -> None:
    """Independent narrative reading, editorial diagnosis, critique, revision comparison and story development, plus explicit commissioning of pitches and prose."""


@app.command()
def manifest() -> None:
    """Print the tool's manifest as JSON. Deterministic."""
    typer.echo(lib.load_manifest().model_dump_json(indent=2))


@app.command()
def list_intelligence_models() -> None:
    """Print the models the model-backed capabilities run on, with their reasoning efforts, as JSON. Deterministic."""
    typer.echo(lib.list_intelligence_models().model_dump_json(indent=2))


@app.command()
def cold_read(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Uncontaminated first-time reader response to audience prose without a brief. Model-backed."""
    payload = _assemble_payload("cold-read", request=request, text_file=text_file)
    _run_capability(
        "cold-read", lib.ColdReadRequest, lib.cold_read, payload, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def assess(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Independent developmental assessment of a manuscript without a brief. Model-backed."""
    payload = _assemble_payload("assess", request=request, text_file=text_file)
    _run_capability(
        "assess", lib.AssessRequest, lib.assess, payload, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def critique(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Independent literary critique testing form and competing interpretations. Model-backed."""
    payload = _assemble_payload("critique", request=request, text_file=text_file)
    _run_capability(
        "critique", lib.CritiqueRequest, lib.critique, payload, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def diagnose(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    reading_file: ReadingFileOpt = None,
    direction: DirectionOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Editorial diagnosis informed by a reading and optional direction. Model-backed."""
    payload = _assemble_payload(
        "diagnose", request=request, text_file=text_file, reading_file=reading_file, direction=direction
    )
    _run_capability(
        "diagnose", lib.DiagnoseRequest, lib.diagnose, payload, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def revisit(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    reading_file: ReadingFileOpt = None,
    earlier_text_file: EarlierTextFileOpt = None,
    earlier_reading_file: EarlierReadingFileOpt = None,
    direction: DirectionOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Compare an earlier manuscript and reading against a revised version and its reading. Model-backed."""
    payload = _assemble_payload(
        "revisit",
        request=request,
        text_file=text_file,
        reading_file=reading_file,
        earlier_text_file=earlier_text_file,
        earlier_reading_file=earlier_reading_file,
        direction=direction,
    )
    _run_capability(
        "revisit", lib.RevisitRequest, lib.revisit, payload, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def develop(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    direction: DirectionOpt = None,
    length: LengthOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Explore two competing structural directions from a premise or draft. Model-backed."""
    payload = _assemble_payload("develop", request=request, text_file=text_file, direction=direction, length=length)
    _run_capability(
        "develop", lib.DevelopRequest, lib.develop, payload, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def range_check(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextsFileOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Check distinct manuscripts for recurring habits of voice, syntax and plot machinery. Model-backed."""
    payload = _assemble_payload("range-check", request=request, text_files=text_file)
    _run_capability(
        "range-check",
        lib.RangeCheckRequest,
        lib.range_check,
        payload,
        directory,
        agent_provider,
        model,
        reasoning_effort,
    )


@app.command()
def pitch(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    direction: DirectionOpt = None,
    length: LengthOpt = None,
    single: SingleOpt = None,
    spoiler_free: SpoilerFreeOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission three standalone pitches with endings, a single repitch, or spoiler-free teasers. Model-backed."""
    payload = _assemble_payload(
        "pitch",
        request=request,
        text_file=text_file,
        direction=direction,
        length=length,
        single=single,
        spoiler_free=spoiler_free,
    )
    _run_capability("pitch", lib.PitchRequest, lib.pitch, payload, directory, agent_provider, model, reasoning_effort)


@app.command()
def draft(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    direction: DirectionOpt = None,
    length: LengthOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission an unedited first draft from a premise or selected pitch. Model-backed."""
    payload = _assemble_payload("draft", request=request, text_file=text_file, direction=direction, length=length)
    _run_capability("draft", lib.DraftRequest, lib.draft, payload, directory, agent_provider, model, reasoning_effort)


@app.command()
def write(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    direction: DirectionOpt = None,
    length: LengthOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission a complete narrative with reading, editorial review, revision and final reading. Model-backed."""
    payload = _assemble_payload("write", request=request, text_file=text_file, direction=direction, length=length)
    _run_capability("write", lib.WriteRequest, lib.write, payload, directory, agent_provider, model, reasoning_effort)


@app.command()
def redraft(
    directory: WorkDir,
    request: RequestPath = None,
    text_file: TextFileOpt = None,
    reading_file: ReadingFileOpt = None,
    editorial_file: EditorialFileOpt = None,
    direction: DirectionOpt = None,
    length: LengthOpt = None,
    verify: VerifyOpt = None,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission a rewrite or revision of an existing manuscript under explicit direction or findings. Model-backed."""
    payload = _assemble_payload(
        "redraft",
        request=request,
        text_file=text_file,
        reading_file=reading_file,
        editorial_file=editorial_file,
        direction=direction,
        length=length,
        verify=verify,
    )
    _run_capability(
        "redraft", lib.RedraftRequest, lib.redraft, payload, directory, agent_provider, model, reasoning_effort
    )


def main() -> int:
    # A Windows console or pipe defaults to a legacy code page, which cannot encode much of what a tool prints.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")
    try:
        app()
    except TwiceToldError as error:
        typer.echo(error, err=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
