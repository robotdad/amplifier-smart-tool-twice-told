---
name: twice-told
description: >-
  Develops three standalone pitches from a premise, writes short fiction and offers reader responses, editing and revision of supplied prose. Drive it from the command line as `twice-told`, or from Python through
  `twice_told.lib`. Triggers on "twice-told".
metadata:
  version: "0.1.0"
---

# Using twice-told

Develops three standalone pitches from a premise, writes short fiction and offers reader responses, editing and revision of supplied prose.

For human selection of existing work use commission mode `review-brief`. Follow `twice-told commission --help` for the brief, its checks and full source.

## Install

Clone https://github.com/robotdad/amplifier-smart-tool-twice-told and run from the checkout with uv.

```bash
uv run --no-default-groups twice-told manifest
uv run --no-default-groups --extra codex twice-told commission --help
```

Use `--extra amplifier-agent` for Amplifier Agent. For a persistent CLI install, run `uv tool install ".[codex]"` from this directory. Refresh that local installation with `uv tool install --reinstall ".[codex]"` after updating the checkout. Use the same extra for both commands.

## Use it

Run `twice-told --help`. It prints the tool's skill: when to use it, every capability, sharp
edges, and which files to read. Follow it. Then read the capability's own skill with
`twice-told <command> --help` before calling it: it carries how to call it and what
it returns. Never work from memory.

## Keep it current

Use this checkout as the source for both the tool and the skill. After changes, rerun the local uv command or refresh the persistent install. If your host uses a copy of this skill, refresh it from `skills/twice-told/SKILL.md`.
