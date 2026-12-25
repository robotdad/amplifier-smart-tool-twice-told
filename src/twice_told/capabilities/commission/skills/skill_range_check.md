Consultative capability. Check two or more distinct manuscripts for recurring habits of voice, syntax, and plot machinery.

The critic sees only the supplied manuscripts (and an optional general critic profile). Isolation is enforced by signature: this capability does not accept direction, briefs, or prior reports.

## How to call it

CLI:

```bash
twice-told range-check \
  --request request.json \
  --directory ./work/range-check \
  --agent-provider amplifier-agent \
  --model openai/gpt-5.4 \
  --reasoning-effort high
```

Python:

```python
from pathlib import Path
from twice_told import lib

result = await lib.range_check(
    request=lib.RangeCheckRequest(texts=["Story one...", "Story two..."]),
    directory=Path("work/range-check"),
)
```

## Request JSON

```json
{
  "texts": ["First manuscript...", "Second manuscript..."],
  "roles": {
    "critic": {"name": "Nadia", "perspective": "Craft range lens", "model": "openai/gpt-5.4"}
  },
  "timeout_seconds": 900
}
```

Required: `texts` (list of two or more distinct, nonblank manuscripts).
Optional: `roles` (may configure `critic` with `name`, `perspective`, `model`), `timeout_seconds` (positive integer, default 900).

## CLI options

- `--request`: path to the UTF-8 JSON request file (optional when `--text-file` is supplied).
- `--text-file`: path to a UTF-8 manuscript file for `texts` (repeat for two or more manuscripts).
- `--directory`: dedicated work and result directory (required).
- `--agent-provider`: agent provider override (`amplifier-agent` or `codex`).
- `--model`: model identifier override.
- `--reasoning-effort`: reasoning effort (`low`, `medium`, `high`, default `high`).

## What it writes and returns

Writes `request.json`, `range-check.json`, and `result.json` in `--directory`.
Returns JSON with `status`, `revisions` (ordered SHA-256 hashes of `texts`), `report` (containing `protect`, `priorities`, `assessment`), `steps`, `directory`, `outputs`, and `next`.

## Failure and resumability

Exits 2 on fewer than two distinct texts or forbidden fields (such as `direction`). Exits 1 on provider or stage failure. Rerunning the same request in the same directory reuses intact stages; use a new directory for changed inputs.
