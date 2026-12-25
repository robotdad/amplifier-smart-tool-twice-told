Consultative capability. Obtain a blind developmental editorial assessment of a manuscript without a brief.

Unlike `cold-read` (which reports a naive reader's experience), `assess` audits causality, chronology, character agency, who knows or sees what, and unmotivated leaps, then offers up to three small craft experiments. Consider running it before calling a draft finished.

The editor sees only the manuscript (and an optional general editor profile). Isolation is enforced by signature: this capability does not accept direction, briefs, or prior reports.

## How to call it

CLI:

```bash
twice-told assess \
  --request request.json \
  --directory ./work/assess \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.assess(
    request=lib.AssessRequest(text="Title\n\nManuscript prose."),
    directory=Path("work/assess"),
)
```

## Request JSON

```json
{
  "text": "Title\n\nManuscript prose.",
  "roles": {
    "editor": {"name": "Morgan", "perspective": "Developmental lens", "model": "openai/gpt-5.4"}
  },
  "timeout_seconds": 900
}
```

Required: `text` (nonblank manuscript).
Optional: `roles` (may configure `editor` with `name`, `perspective`, `model`), `timeout_seconds` (positive integer, default 900).

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when `--text-file` is supplied).
- `--text-file`: path to a UTF-8 manuscript file for `text` (overrides `request.text` if both are given).
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `assess.json`, `handoff.json`, and `result.json` in `--directory`.
Returns JSON with `status`, `revision` (SHA-256 of `text`), `handoff` (containing `protect`, `priorities`, `assessment`), `steps`, `directory`, `outputs`, and `next`.

Pass `handoff.json` as an item in `advice` to `diagnose`, `draft`, or `redraft` if useful.

## Failure and resumability

Exits 2 on invalid JSON or forbidden fields (such as `direction`, `reading`, or `advice`). Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
