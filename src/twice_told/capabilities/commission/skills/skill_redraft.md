Explicit commissioning capability. Commission a rewrite or revision of an existing manuscript under explicit direction, editorial findings, advice, or binding author choices.

By default (`verify: false`), produces an unverified `draft.md` for you to inspect and test with `cold-read`. Set `verify: true` to run length checking/resizing and a fresh final cold reading, writing `story.md`.

## How to call it

CLI:

```bash
twice-told redraft \
  --request request.json \
  --directory ./work/redraft \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.redraft(
    request=lib.RedraftRequest(
        text="Title\n\nExisting manuscript.",
        direction="Tighten the middle scene and clarify the turn.",
        verify=True,
    ),
    directory=Path("work/redraft"),
)
```

## Request JSON

```json
{
  "text": "Title\n\nExisting manuscript.",
  "direction": "Explicit revision direction.",
  "editorial": null,
  "reading": null,
  "advice": null,
  "author_choice": null,
  "verify": false,
  "minimum": 2700,
  "maximum": 3300,
  "length": null,
  "roles": {},
  "timeout_seconds": 900
}
```

Required: `text` (nonblank manuscript) plus at least one of `direction`, `editorial`, `advice`, or `author_choice`.
Optional:
- `direction`: explicit revision direction.
- `editorial`: a `Handoff[Editorial]` from `diagnose` or `assess` matching `text`'s revision.
- `reading`: a `Handoff[Reading]` from `cold-read` matching `text`'s revision.
- `advice`: non-empty list of attributed handoffs matching `text`'s revision.
- `author_choice`: a `Handoff[AuthorChoice]` specifying binding `note`, optional `retain` exact phrases, and optional `omit` exact phrases, matching `text`'s revision.
- `verify`: when `true`, enforces word limits (with up to two resize passes) and runs a fresh `final-reader` pass, writing `story.md`. Default `false` (writes `draft.md`).
- `minimum` / `maximum`: hard word-count range (default 2700-3300), OR `length` (`"natural"` or positive integer soft target; cannot combine with `minimum`/`maximum`).
- `roles`: optional practitioner overrides (`writer`, `reader`).
- `timeout_seconds`: positive integer, default 900.

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when file flags are supplied).
- `--text-file`: path to a UTF-8 manuscript file for `text`.
- `--reading-file`: path to a UTF-8 JSON handoff file (`handoff.json` from `cold-read`) for `reading`.
- `--editorial-file`: path to a UTF-8 JSON handoff file (`handoff.json` from `diagnose` or `assess`) for `editorial`.
- `--direction`: optional short direction string for `direction`.
- `--length`: optional target body word count for `length`.
- `--verify` / `--no-verify`: toggle resize and final cold-read verification for `verify`.
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `source.md`, `revision.json`, and `draft.md` (when `verify: false`) or `version-N.md`, `final-reader.json`, and `story.md` (when `verify: true`), plus `result.json` in `--directory`.
Returns JSON with `status` (`complete` or `needs-review`), `verified`, `body_words`, `count_method`, `revision`, `source_revision`, `review`, `author_decisions`, optional `choice_conflicts`, `steps`, `directory`, `outputs`, and `next`.

## Failure and resumability

Exits 2 on invalid JSON, missing direction/findings, conflicting length options, or revision mismatch. Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
