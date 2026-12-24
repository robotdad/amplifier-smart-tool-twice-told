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

## Consultative capabilities

All consultative commands read a UTF-8 JSON request file validated against that capability's request model and print the result as JSON:

```bash
twice-told <command> --request request.json --directory work [--agent-provider codex] [--model ID] [--reasoning-effort high]
```

Where `<command>` is one of:

- `cold-read` -> `lib.cold_read` (`ColdReadRequest`)
- `assess` -> `lib.assess` (`AssessRequest`)
- `critique` -> `lib.critique` (`CritiqueRequest`)
- `diagnose` -> `lib.diagnose` (`DiagnoseRequest`)
- `revisit` -> `lib.revisit` (`RevisitRequest`)
- `develop` -> `lib.develop` (`DevelopRequest`)
- `range-check` -> `lib.range_check` (`RangeCheckRequest`)

Pass the contents of prior `handoff.json` files as JSON objects inside `--request`, not filenames. `cold-read`, `assess`, `critique` and `range-check` reject `direction`, briefs and prior reports with exit code 2.

## Explicit commissioning capabilities

Use these commands only when you explicitly want Twice Told to pitch or write prose:

```bash
twice-told <command> --request request.json --directory work [--agent-provider codex] [--model ID] [--reasoning-effort high]
```

Where `<command>` is one of:

- `pitch` -> `lib.pitch` (`PitchRequest`; set `"single": true` for one repitch or `"spoiler_free": true` for teasers)
- `draft` -> `lib.draft` (`DraftRequest`)
- `write` -> `lib.write` (`WriteRequest`)
- `redraft` -> `lib.redraft` (`RedraftRequest`; set `"verify": true` to enforce length and run a final cold reading)

The library selects the provider and model by default. A successful invocation still requires checking `status` for `needs-review` or incomplete work.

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
