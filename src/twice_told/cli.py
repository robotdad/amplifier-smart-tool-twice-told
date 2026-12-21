"""Command line entry point for Twice Told."""

import asyncio
from collections.abc import Callable
import io
import json
from pathlib import Path
import sys
from typing import Annotated, Any

from pydantic import ValidationError
import typer

# Typer 0.27 vendors Click, so a command that overrides Click's own hooks has to speak the vendored types.
from typer._click import Context, Parameter
from typer._coercion import bool_flag_type_descriptor
from typer.core import TyperCommand, TyperOption
from typer.models import CommandFunctionType

from twice_told import lib
from twice_told.core.skill import DISTRIBUTION
from twice_told.schemas import DEFAULT_INTELLIGENCE_REASONING_EFFORT, AgentProvider, ReasoningEffort, TwiceToldError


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
    """Develops three standalone pitches from a premise, writes short fiction and offers reader responses, editing and revision of supplied prose."""


@app.command()
def manifest() -> None:
    """Print the tool's manifest as JSON. Deterministic."""
    typer.echo(lib.load_manifest().model_dump_json(indent=2))


@app.command()
def list_intelligence_models() -> None:
    """Print the models the model-backed capabilities run on, with their reasoning efforts, as JSON. Deterministic."""
    typer.echo(lib.list_intelligence_models().model_dump_json(indent=2))


@app.command()
def commission(
    request: Annotated[Path, typer.Option(exists=True, dir_okay=False, readable=True, help="UTF-8 JSON commission.")],
    directory: Annotated[Path, typer.Option(file_okay=False, help="Dedicated work and result directory.")],
    agent_provider: Annotated[AgentProvider | None, typer.Option()] = None,
    model: Annotated[str | None, typer.Option()] = None,
    reasoning_effort: Annotated[ReasoningEffort, typer.Option()] = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
) -> None:
    """Develop narrative prose or review supplied manuscripts. Model-backed."""
    try:
        assignment = lib.Commission.model_validate_json(request.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValidationError) as error:
        if isinstance(error, ValidationError):
            issue = error.errors(include_input=False)[0]
            field = ".".join(map(str, issue["loc"])) or "JSON"
            detail = f"{field} {issue['msg']}"
        else:
            detail = str(error)
        raise typer.BadParameter(
            f"{detail}. See commission --help for the request format.", param_hint="--request"
        ) from None
    result = asyncio.run(
        lib.commission(
            request=assignment,
            directory=directory,
            agent_provider=agent_provider,
            model=model,
            reasoning_effort=reasoning_effort,
        )
    )
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))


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
