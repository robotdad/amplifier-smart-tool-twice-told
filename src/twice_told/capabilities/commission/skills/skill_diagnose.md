Consultative capability. Diagnose a manuscript using a supplied cold reading (or a fresh cold reading run automatically when none is supplied), optional direction, and optional prior advice.

Does not rewrite the manuscript. The author decides what to fix and what to keep.

## How to call it

CLI:

```bash
twice-told diagnose \
  --request request.json \
  --directory ./work/diagnose \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.diagnose(
    request=lib.DiagnoseRequest(text="Title\n\nManuscript prose.", direction="Keep the ending understated."),
    directory=Path("work/diagnose"),
)
```

## Request JSON

```json
{
  "text": "Title\n\nManuscript prose.",
  "direction": "Optional authorial intent or brief.",
  "reading": null,
  "opening": null,
  "advice": null,
  "roles": {},
  "timeout_seconds": 900
}
```

Required: `text` (nonblank manuscript).
Optional:
- `reading`: a `Handoff[Reading]` from `cold-read` whose `revision` matches SHA-256 of `text`. When omitted, `diagnose` runs an uncontaminated cold reading first.
- `opening`: `{"text": "<exact prefix>", "reading": <Handoff[Reading]>}` matching an earlier reading of the opening prefix.
- `direction`: optional authorial direction or brief (never shown to the fresh cold reader).
- `advice`: non-empty list of attributed handoffs matching `text`'s revision.
- `roles`: optional practitioner overrides (`reader`, `editor`).
- `timeout_seconds`: positive integer, default 900.

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when `--text-file` is supplied).
- `--text-file`: path to a UTF-8 manuscript file for `text`.
- `--reading-file`: path to a UTF-8 JSON handoff file (`handoff.json` from `cold-read`) for `reading`.
- `--direction`: short authorial direction string for `direction`.
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `source.md`, `reader.json` (when no `reading` was supplied), `editor.json`, `handoff.json`, and `result.json` in `--directory`.
Returns JSON with `status`, `revision`, `editor`, `handoff` (containing `protect`, `priorities`, `assessment`), `steps`, `directory`, `outputs`, and `next`.

## Failure and resumability

Exits 2 on revision mismatch or invalid JSON. Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
