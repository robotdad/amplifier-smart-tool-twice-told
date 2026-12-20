Model-backed. Use `commission` for one fiction assignment. The selected provider receives the supplied material. For example, save this UTF-8 JSON as `brief.json`.

```json
{"mode":"pitch","text":"A museum buys its first missing exhibit.","direction":"Make one option comic."}
```

```bash
twice-told commission --request brief.json --directory museum --agent-provider codex
```

Choose `mode` and supply `text` as follows.

For independent agents, use one new directory per request. Optional `roles` maps `writer`, `reader` and `editor` to objects with optional `name`, general `perspective` and `model` (overrides the default for that role on the selected provider). Keep story hints out of reader profiles. The whole request stays on disk. Share only the material each agent should see.

- `cold-read` accepts audience prose without direction. Pass its `handoff.json` contents as `reading` to `diagnose` with the same exact text for an editor alone.
- `redraft` takes the diagnosis handoff as `editorial`, optionally the original `reading`, and the same text. It returns author decisions and an unverified draft. Give that new text its own cold reading. Handoffs include origin, perspective, material_seen, revision and report. Preserve the exact revision and distinguish agent comments from tool results.

- `pitch` takes a premise or three existing openings in order. It returns three complete commissioning pitches including endings. Each gets its own reader and editor. Inspect `editor-1.json` through `editor-3.json` alongside the reading with the same number. Blocking findings from either yield `needs-review`.
- `repitch` takes a single existing opening or pitch. It returns one complete proposal in `pitch-1.md` with `reader-1.json` and `editor-1.json`. Put preferred changes and details to protect in `direction`.
- `teaser` takes the same inputs and protects the endings. Use this mode for spoiler-free requests. Each teaser gets a separate reading. All three modes stop before manuscript writing. The word range describes the eventual story.
- `write` takes a selected pitch and includes editing. Use `draft` for an unedited manuscript.
- `cold-read`, `edit` and `revise` take the prose itself. Request a reader response, editorial diagnosis or revision respectively.

Optional JSON fields include `direction` for creative choices and constraints, `minimum` and `maximum` for body words (2700 and 3300 by default), and `timeout_seconds` per model call (900). The reader sees only audience material.

Use `--agent-provider` to choose `amplifier-agent` or `codex`, `--model` to override its default and `--reasoning-effort` to override high. See `twice-told list-intelligence-models`.

The result names the directory, primary outputs and next step. Read `pitch-1.md` through `pitch-3.md`, `draft.md` or `story.md` for clean prose. Each pitch has its own report. Match `pitch-1.md` through `pitch-3.md` to `reader-1.json` through `reader-3.json` by number. For manuscript reviews find observations under `result` in `reader.json`, `editor.json` or `final-reader.json`. A finished story gets one revision and up to two length adjustments. Check `needs-review` for length or blocking issues. For an edit or cold read the report itself can be complete even when the text needs work.

Inspect JSON `status` before using the work. Only `complete` indicates completion. Keep the dedicated `--directory` with its intermediate work and results. Create a file named `PAUSE` or `CANCEL` there for the next stage boundary. To resume a pause, remove `PAUSE` and repeat the command. To redirect, use the retained prose in a new request and directory. After a timeout, rerun the same request in the same directory to retry the unfinished stage. Changing `timeout_seconds` requires a new directory.
