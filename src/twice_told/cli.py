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

RequestPath = Annotated[Path, typer.Option(exists=True, dir_okay=False, readable=True, help="UTF-8 JSON request file.")]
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


def _run_capability[T: BaseModel](
    name: str,
    model_cls: type[T],
    runner: Callable[..., Coroutine[Any, Any, dict[str, Any]]],
    request: Path,
    directory: Path,
    agent_provider: AgentProvider | None,
    model: str | None,
    reasoning_effort: ReasoningEffort,
) -> None:
    try:
        assignment = model_cls.model_validate_json(request.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValidationError) as error:
        if isinstance(error, ValidationError):
            issue = error.errors(include_input=False)[0]
            field = ".".join(map(str, issue["loc"])) or "JSON"
            detail = f"{field} {issue['msg']}"
        else:
            detail = str(error)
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
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Uncontaminated first-time reader response to audience prose without a brief. Model-backed."""
    _run_capability(
        "cold-read", lib.ColdReadRequest, lib.cold_read, request, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def assess(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Independent developmental assessment of a manuscript without a brief. Model-backed."""
    _run_capability(
        "assess", lib.AssessRequest, lib.assess, request, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def critique(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Independent literary critique testing form and competing interpretations. Model-backed."""
    _run_capability(
        "critique", lib.CritiqueRequest, lib.critique, request, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def diagnose(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Editorial diagnosis informed by a reading and optional direction. Model-backed."""
    _run_capability(
        "diagnose", lib.DiagnoseRequest, lib.diagnose, request, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def revisit(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Compare an earlier manuscript and reading against a revised version and its reading. Model-backed."""
    _run_capability(
        "revisit", lib.RevisitRequest, lib.revisit, request, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def develop(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Explore two competing structural directions from a premise or draft. Model-backed."""
    _run_capability(
        "develop", lib.DevelopRequest, lib.develop, request, directory, agent_provider, model, reasoning_effort
    )


@app.command()
def range_check(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Check distinct manuscripts for recurring habits of voice, syntax and plot machinery. Model-backed."""
    _run_capability(
        "range-check",
        lib.RangeCheckRequest,
        lib.range_check,
        request,
        directory,
        agent_provider,
        model,
        reasoning_effort,
    )


@app.command()
def pitch(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission three standalone pitches with endings, a single repitch, or spoiler-free teasers. Model-backed."""
    _run_capability("pitch", lib.PitchRequest, lib.pitch, request, directory, agent_provider, model, reasoning_effort)


@app.command()
def draft(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission an unedited first draft from a premise or selected pitch. Model-backed."""
    _run_capability("draft", lib.DraftRequest, lib.draft, request, directory, agent_provider, model, reasoning_effort)


@app.command()
def write(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission a complete narrative with reading, editorial review, revision and final reading. Model-backed."""
    _run_capability("write", lib.WriteRequest, lib.write, request, directory, agent_provider, model, reasoning_effort)


@app.command()
def redraft(
    request: RequestPath,
    directory: WorkDir,
    agent_provider: ProviderOpt = None,
    model: ModelOpt = None,
    reasoning_effort: EffortOpt = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Commission a rewrite or revision of an existing manuscript under explicit direction or findings. Model-backed."""
    _run_capability(
        "redraft", lib.RedraftRequest, lib.redraft, request, directory, agent_provider, model, reasoning_effort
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
