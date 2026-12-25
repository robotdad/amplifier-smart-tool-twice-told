Consultative capability. Obtain an uncontaminated first-time reader response to audience prose.

The reader receives only the supplied text (and an optional general reader profile). Isolation is enforced by signature: this capability does not accept direction, briefs, or prior reports.

## How to call it

CLI:

```bash
twice-told cold-read \
  --text-file draft.md \
  --directory ./work/cold-read \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.cold_read(
    request=lib.ColdReadRequest(text="Title\n\nAudience prose."),
    directory=Path("work/cold-read"),
)
```

## Request JSON

```json
{
  "text": "Title\n\nAudience prose.",
  "roles": {
    "reader": {"name": "Sam", "perspective": "General reader lens", "model": "openai/gpt-5.4"}
  },
  "timeout_seconds": 900
}
```

Required: `text` (nonblank audience prose).
Optional: `roles` (may configure `reader` with `name`, `perspective`, `model`), `timeout_seconds` (positive integer, default 900).

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when `--text-file` is supplied).
- `--text-file`: path to a UTF-8 manuscript file for `text` (overrides `request.text` if both are given).
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `reader.json`, `handoff.json`, and `result.json` in `--directory`.
Returns JSON with `status`, `revision` (SHA-256 of `text`), `reading`, `blocking_issues`, `handoff`, `steps`, `directory`, `outputs`, and `next`.

Pass `handoff.json` as `reading` to `diagnose` or `revisit`.

## Failure and resumability

Exits 2 on invalid JSON or unknown request fields (including `direction` or prior reports). Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
