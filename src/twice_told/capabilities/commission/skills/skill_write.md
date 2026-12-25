Explicit commissioning capability. Commission a complete narrative including an uncontaminated first reading, editorial review, revision, length verification, and a fresh final reading.

## How to call it

CLI:

```bash
twice-told write \
  --request request.json \
  --directory ./work/write \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.write(
    request=lib.WriteRequest(text="Selected pitch or premise.", direction="Optional brief."),
    directory=Path("work/write"),
)
```

## Request JSON

```json
{
  "text": "Premise or selected pitch.",
  "direction": "Optional steering notes or brief.",
  "minimum": 2700,
  "maximum": 3300,
  "length": null,
  "advice": null,
  "roles": {},
  "timeout_seconds": 900
}
```

Required: `text` (nonblank premise or selected pitch).
Optional:
- `direction`: optional steering notes or brief.
- `minimum` / `maximum`: hard word-count range (default 2700-3300), OR `length` (`"natural"` or positive integer soft target; cannot combine with `minimum`/`maximum`).
- `advice`: non-empty list of `Handoff[Development]` items matching `text`'s revision.
- `roles`: optional practitioner overrides (`writer`, `reader`, `editor`).
- `timeout_seconds`: positive integer, default 900.

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when `--text-file` is supplied).
- `--text-file`: path to a UTF-8 premise or pitch file for `text`.
- `--direction`: optional short direction string for `direction`.
- `--length`: optional target body word count for `length`.
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `draft.json`, `draft.md`, `reader.json`, `editor.json`, `revision.json`, `version-N.md`, `final-reader.json`, `story.md`, and `result.json` in `--directory`.
Returns JSON with `status` (`complete` or `needs-review`), `body_words`, `count_method`, `revision`, `review`, `initial_reading`, `steps`, `directory`, `outputs`, and `next`.

## Failure and resumability

Exits 2 on invalid JSON, conflicting length options, or advice revision mismatch. Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
