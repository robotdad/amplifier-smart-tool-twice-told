---
smart_tool_format: 1
name: twice-told
version: 0.1.0
description: >-
  Independent narrative reading, developmental diagnosis, critique, revision comparison and story development for writers holding the pen, plus explicit commissioning of pitches and prose.
use_cases:
  - >-
    Get an uncontaminated cold-read, developmental assessment or literary critique of a draft without leaking authorial intent.
  - >-
    Diagnose a manuscript against a cold reading and direction, or compare an earlier draft and reading against a revision with revisit.
  - >-
    Explore competing structural directions with develop, or check a set of stories for recurring habits with range-check.
  - >-
    Explicitly commission pitches, an unedited draft, a finished story or a directed redraft when you want Twice Told to write.
platforms:
  - linux
  - macos
  - windows
requires:
  - name: amplifier-agent-provider-credentials
    purpose: >-
      The credentials of the model provider the amplifier-agent agent provider calls, for
      instance OPENAI_API_KEY for its default model. Without them, the model-backed
      capabilities cannot run through amplifier-agent.
    optional: true
    install: https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md
  - name: codex-sign-in
    purpose: >-
      The Codex CLI signed in with ChatGPT or an API key, for the codex agent provider.
      Without it, the model-backed capabilities cannot run through codex.
    optional: true
    install: https://developers.openai.com/codex/auth

---

Independent narrative reading, editorial diagnosis, critique, revision comparison and story development for writers holding the pen, plus explicit commissioning of pitches and prose.

**The library is the tool.** `twice_told.lib` holds every capability. The CLI is a thin
wrapper over it, so anything you can do from the shell you can also do from Python.

## When to reach for it

Twice Told has two distinct surfaces. Choose the one that matches who holds the pen:

- **Consultative (caller holds the pen):**
  - Before drafting (or whenever a draft feels too obvious), use `develop` to explore two genuinely different structural directions and push past the first default version of a premise.
  - After drafting, pick the outside eye that matches the question:
    - `cold-read`: naive reader experience (what landed, where they stumbled, what they had to supply).
    - `assess`: blind developmental editor (audits causality, chronology, who knows or sees what, and unmotivated leaps). Before calling a draft finished, consider running `assess`; it catches structural and logic holes that a cold reader often glides past.
    - `critique`: literary critique and counterreading.
    - `diagnose`: briefed editor checking a draft against a `direction` and/or a `cold-read`.
    - `revisit`: compares an earlier draft and its cold-read against a revision.
    - `range-check`: checks a set of separate manuscripts for recurring habits.
  - `cold-read`, `assess`, `critique` and `range-check` enforce isolation by signature and do not accept briefs or direction.
- **Explicit commissioning (Twice Told writes):** use `pitch`, `draft`, `write` or `redraft` only when you explicitly want Twice Told to generate pitches or prose.
- Supply verified evidence for factual work. Reporting, independent fact checking and serial continuity remain external.

## Before writing code

Every capability has its own skill. Read `twice-told <command> --help` before calling it: it
carries how to call it and what it returns. On the CLI, you can pass `--text-file`, `--reading-file`,
`--editorial-file`, `--earlier-text-file`, `--earlier-reading-file`, `--direction`, and `--length`
directly instead of serializing manuscripts and `handoff.json` files into a temporary `--request` JSON
(or combine them with `--request`). Do not fill gaps from memory. The library source
beside this file, `lib.py`, carries the signatures. The repository's `docs/01-library.md` and
`docs/02-cli.md` carry the rest.

## Install

Clone https://github.com/robotdad/amplifier-smart-tool-twice-told and run from the checkout with uv.

```bash
uv run --no-default-groups twice-told manifest
uv run --no-default-groups --extra codex twice-told cold-read --help
```

Use `--extra amplifier-agent` for Amplifier Agent. For a persistent CLI install, run `uv tool install ".[codex]"` from this directory. Refresh that local installation with `uv tool install --reinstall ".[codex]"` after updating the checkout. Use the same extra for both commands.

## Prerequisites

Deterministic capabilities need only `uv`. Model-backed capabilities run through an agent
provider, the first installed of `amplifier-agent` and `codex`:

- `amplifier-agent`: [Amplifier Agent](https://github.com/microsoft/amplifier-agent), calling
  the model provider named in the model `<provider>/<model>` with that provider's credentials,
  for instance `OPENAI_API_KEY` for the default `openai/...` models. See its
  [providers](https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md).
- `codex`: [OpenAI Codex](https://github.com/openai/codex), with the user's Codex configuration.
  The Codex CLI must be signed in with ChatGPT or an API key, see
  [authentication](https://developers.openai.com/codex/auth).

Without one, a model-backed capability fails immediately and names what to configure; it
never falls back to a deterministic answer.

Runs on Linux, macOS, and Windows.

## Straight and smart paths

Deterministic capabilities run with no provider configured. Model-backed capabilities go
through Amplifier Agent or Codex, and say so in their help text.

## Output and failure contract

Results go to stdout, diagnostics to stderr. A failure prints a message naming what went
wrong and how to fix it, and exits non-zero: 1 for a failure the tool can name, 2 for a
bad invocation. Never treat an empty result as success.

## Choosing a surface

Import the library from Python. Shell out to the CLI from anything that cannot import
Python in-process: a shell script, a CI job, or an agent that can run commands but not
load a Python object. Both reach the same capabilities.
