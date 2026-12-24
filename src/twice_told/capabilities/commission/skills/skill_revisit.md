Consultative capability. Compare an earlier manuscript and its cold reading against the current manuscript and its cold reading.

Reports what changed, what persisted, what new friction appeared, and whether to `keep` or `test`.

## How to call it

CLI:

```bash
twice-told revisit \
  --request request.json \
  --directory ./work/revisit \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.revisit(
    request=lib.RevisitRequest(
        text=revised_text,
        reading=revised_reading_handoff,
        earlier=lib.TextReading(text=earlier_text, reading=earlier_reading_handoff),
    ),
    directory=Path("work/revisit"),
)
```

## Request JSON

```json
{
  "text": "Revised manuscript.",
  "reading": { "...": "Handoff[Reading] matching SHA-256 of text" },
  "earlier": {
    "text": "Earlier manuscript.",
    "reading": { "...": "Handoff[Reading] matching SHA-256 of earlier.text" }
  },
  "direction": "Optional intent for the revision.",
  "roles": {},
  "timeout_seconds": 900
}
```

Required: `text`, `reading` (matching `text`), `earlier` (`text` and matching `reading`, distinct from `text`).
Optional: `direction`, `roles` (may configure `editor`), `timeout_seconds` (positive integer, default 900).

## CLI options

- `--request`: path to the UTF-8 JSON request file (required).
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `revisit.json`, `handoff.json`, and `result.json` in `--directory`.
Returns JSON with `status`, `revision`, `handoff` (containing `persistence`, `decision` of `keep` or `test`, `rationale`), `steps`, `directory`, `outputs`, and `next`.

## Failure and resumability

Exits 2 if either reading revision does not match its text or if both texts are identical. Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
