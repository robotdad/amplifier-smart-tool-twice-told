Consultative capability. Explore two competing structural directions from a premise or draft without writing a full manuscript.

## How to call it

CLI:

```bash
twice-told develop \
  --request request.json \
  --directory ./work/develop \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.develop(
    request=lib.DevelopRequest(text="Premise or draft.", direction="Explore the stakes."),
    directory=Path("work/develop"),
)
```

## Request JSON

```json
{
  "text": "Premise, notes, or draft.",
  "direction": "Optional authorial direction.",
  "minimum": 2700,
  "maximum": 3300,
  "length": null,
  "advice": null,
  "roles": {},
  "timeout_seconds": 900
}
```

Required: `text` (nonblank premise or draft).
Optional:
- `direction`: optional steering notes.
- `minimum` / `maximum`: hard word-count range (default 2700-3300), OR `length` (`"natural"` or positive integer soft target; cannot combine with `minimum`/`maximum`).
- `advice`: non-empty list of attributed handoffs matching `text`'s revision.
- `roles`: optional practitioner overrides (`writer`).
- `timeout_seconds`: positive integer, default 900.

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when `--text-file` is supplied).
- `--text-file`: path to a UTF-8 premise or draft file for `text`.
- `--direction`: optional short direction string for `direction`.
- `--length`: optional target body word count for `length`.
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `develop.json`, `handoff.json`, and `result.json` in `--directory`.
Returns JSON with `status`, `revision`, `handoff` (containing `conviction`, `first_path`, `second_path`, `recommendation`), `steps`, `directory`, `outputs`, and `next`.

## Failure and resumability

Exits 2 on invalid JSON, conflicting length options, or advice revision mismatch. Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
