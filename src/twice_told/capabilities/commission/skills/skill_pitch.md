Explicit commissioning capability. Commission three standalone pitches with endings, a single repitch, or three spoiler-free teasers.

Each generated pitch receives an independent cold reading (and an editorial pitch review unless `spoiler_free` is true).

## How to call it

CLI:

```bash
twice-told pitch \
  --request request.json \
  --directory ./work/pitch \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.pitch(
    request=lib.PitchRequest(text="Premise or source material.", direction="Optional brief."),
    directory=Path("work/pitch"),
)
```

## Request JSON

```json
{
  "text": "Premise, source material, or earlier pitch to rework.",
  "direction": "Optional steering notes or brief.",
  "single": false,
  "spoiler_free": false,
  "minimum": 2700,
  "maximum": 3300,
  "length": null,
  "roles": {},
  "timeout_seconds": 900
}
```

Required: `text` (nonblank premise or source material).
Optional:
- `direction`: optional steering notes or brief.
- `single`: when `true`, commissions one focused repitch (`pitch-1.md`) instead of three options.
- `spoiler_free`: when `true`, commissions three spoiler-free teasers (`pitch-1.md` through `pitch-3.md`) without endings or editorial pitch review. Cannot combine with `single: true`.
- `minimum` / `maximum`: target word-count range for the eventual manuscript (default 2700-3300), OR `length` (`"natural"` or positive integer soft target; cannot combine with `minimum`/`maximum`).
- `roles`: optional practitioner overrides (`writer`, `reader`, `editor`).
- `timeout_seconds`: positive integer, default 900.

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when `--text-file` is supplied).
- `--text-file`: path to a UTF-8 premise or pitch file for `text`.
- `--direction`: optional short direction string for `direction`.
- `--length`: optional target body word count for `length`.
- `--single` / `--no-single`: toggle single repitch mode for `single`.
- `--spoiler-free` / `--no-spoiler-free`: toggle spoiler-free teaser mode for `spoiler_free`.
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `options.json`, `pitch-1.md` (and `pitch-2.md`, `pitch-3.md` unless `single: true`), `reader-N.json`, `editor-N.json` (unless `spoiler_free: true`), and `result.json` in `--directory`.
Returns JSON with `status` (`complete` or `needs-review`), `pitches`, `steps`, `directory`, `outputs`, and `next`.

## Failure and resumability

Exits 2 on invalid JSON, conflicting length options, or combining `single: true` with `spoiler_free: true`. Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
