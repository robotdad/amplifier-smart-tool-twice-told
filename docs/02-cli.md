# CLI Reference

The CLI is a thin wrapper over the [library](01-library.md): one command per capability, taking the same arguments under the same names, and doing nothing the library does not.
What each argument means and what a capability returns or raises is documented there. This page covers only what the CLI adds: the invocation shape, and what reaches stdout, stderr, and the exit code.

Results go to stdout and diagnostics to stderr. A failure the library can name prints its message and remedy to stderr and exits 1; a bad invocation exits 2.

`twice-told --version` (or `-V`) prints the distribution name and its installed version.

## Help

```
twice-told -h                 terse summary for a person: the commands, a line each
twice-told --help             the tool's skill, written for an agent driving it
twice-told <command> -h       terse summary of one command: its arguments and defaults
twice-told <command> --help   that command's skill, written for an agent about to call it
```

`--help` on the tool prints what `lib.skill()` returns and on a command what `lib.skill("<command>")` returns; the CLI adds nothing of its own.

## twice-told commission

Pass `roles`, `reading` and `editorial` inside the request JSON. The [practitioner example](01-library.md#independent-practitioners) describes the same fields. For example, `{"mode":"cold-read","text":"The lift went sideways.","roles":{"reader":{"name":"Lee","model":"github-copilot/gpt-6.2-sol"}}}` uses `--agent-provider amplifier-agent`.

```bash
twice-told commission --request brief.json --directory work [--agent-provider codex] [--model ID] [--reasoning-effort high]
```

Reads a UTF-8 JSON [commission](01-library.md#commission) and prints the result of `lib.commission` as JSON. The library selects the provider and model by default. A successful invocation still requires checking `status` for incomplete work.

## twice-told manifest

```bash
twice-told manifest
```

`lib.load_manifest()`, printed as JSON.

## twice-told list-intelligence-models

```bash
twice-told list-intelligence-models
```

`lib.list_intelligence_models()`, printed as JSON.

## Adding a command

Each command gets a section here: the invocation shape with its options and defaults, which library function it calls, and what it prints and exits with. Argument meanings belong in the library reference, not here.
