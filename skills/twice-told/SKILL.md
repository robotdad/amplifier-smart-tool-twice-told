---
name: twice-told
description: >-
  Independent narrative reading, developmental diagnosis, critique, revision comparison and story development for writers holding the pen, plus explicit commissioning of pitches and prose. Drive it from the command line as `twice-told`, or from Python through `twice_told.lib`. Triggers on "twice-told".
metadata:
  version: "0.1.0"
---

# Using twice-told

Independent narrative reading, editorial diagnosis, critique, revision comparison and story development for writers holding the pen, plus explicit commissioning of pitches and prose.

## Install

Clone https://github.com/robotdad/amplifier-smart-tool-twice-told and run from the checkout with uv.

```bash
uv run --no-default-groups twice-told manifest
uv run --no-default-groups --extra codex twice-told cold-read --help
```

Use `--extra amplifier-agent` for Amplifier Agent. For a persistent CLI install, run `uv tool install ".[codex]"` from this directory. Refresh that local installation with `uv tool install --reinstall ".[codex]"` after updating the checkout. Use the same extra for both commands.

## Use it

Run `twice-told --help`. It prints the tool's skill: when to use consultative capabilities versus explicit commissioning, every capability, sharp edges, and which files to read. Follow it. Then read the capability's own skill with `twice-told <command> --help` before calling it: it carries how to call it and what it returns. Never work from memory.

## Keep it current

Use this checkout as the source for both the tool and the skill. After changes, rerun the local uv command or refresh the persistent install. If your host uses a copy of this skill, refresh it from `skills/twice-told/SKILL.md`.
