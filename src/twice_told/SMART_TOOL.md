---
smart_tool_format: 1
name: twice-told
version: 0.1.0
description: >-
  Develops three standalone pitches from a premise, writes short fiction and offers reader responses, editing and revision of supplied prose
use_cases:
  - >-
    Develop three commissioning pitches with endings, request spoiler-free teasers or commission a story from a selected pitch.
  - >-
    Investigate a confusing passage, edit a manuscript or revise it with creative direction.
  - >-
    Explore two story directions, compare scene trials and obtain independent developmental or critical readings.
  - >-
    Prepare a commissioning brief from an existing manuscript with a verified voice sample, full arc and separate editorial judgment.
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

Develops three standalone pitches from a premise, writes short fiction and offers reader responses, editing and revision of supplied prose.

**The library is the tool.** `twice_told.lib` holds every capability. The CLI is a thin
wrapper over it, so anything you can do from the shell you can also do from Python.

## When to reach for it

- Use `commission` to draft across forms or inspect recurring habits with `range-check`. See `commission --help` for request modes and recovery.
- Supply verified evidence for factual drafts. Reporting, independent fact checking and serial continuity remain external.

## Before writing code

Every capability has its own skill. Read `twice-told <command> --help` before calling it: it
carries how to call it and what it returns. Do not fill gaps from memory. The library source beside this file, `lib.py`, carries the signatures. The
repository's `docs/01-library.md` and `docs/02-cli.md` carry the rest.

## Install

Clone https://github.com/robotdad/amplifier-smart-tool-twice-told and run from the checkout with uv.

```bash
uv run --no-default-groups twice-told manifest
uv run --no-default-groups --extra codex twice-told commission --help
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
