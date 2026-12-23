Model-backed. Use `commission` for one narrative or editorial assignment. The selected provider receives the supplied material. For example, save this UTF-8 JSON as `brief.json`.

```json
{"mode":"pitch","text":"A museum buys its first missing exhibit.","direction":"Make one option comic."}
```

```bash
twice-told commission --request brief.json --directory museum --agent-provider codex
```

Choose `mode` and supply `text` as follows.

For an independent test of scene credibility, use `assess` on the whole text without identifying the suspect passage. Check `handoff.report.assessment` for what the participants could plausibly do and `priorities` for consequential gaps. Preserve the report before sharing a diagnosis or another version. The same craft check informs editorial review of a commission, supplied advice or pitch. It adds no model call.

For writing, put the desired form, genre, audience, point of view, distance and permission to invent in `direction` when known. A bare fiction premise defaults to a short story. Distinguish invented reporting from factual prose. Supply evidence in `text` for factual work. Independently verify facts, quotes and provenance before use. The tool cannot gather or certify evidence.

For three separate checks, first use `assess` or `critique` without direction or a revealing profile. Use `edit` with the original brief in `direction` for a fresh reading and a check against the commission, or `diagnose` with a matching cold reading. Finally use `range-check` with one manuscript in `text` and other distinct manuscripts in `companions` (an array of strings). It takes no direction and uses the critic. Inspect `report.assessment`, `protect` and `priorities` alongside `revisions` in input order. This joint report cannot stand in for individual readings. Only submit texts that may share a context.

A delegated writer decision may include optional literal lists in its report, for example `{"note":"Keep the question open","retain":["Who was there?"],"omit":["Obviously"]}`. Check `choice_conflicts` for exact case-sensitive mismatches in title and body. Inspect the prose separately for conceptual fidelity.

For independent agents, use one new directory per request. Optional `roles` maps `writer`, `reader`, `editor` and `critic` to objects with optional `name`, general `perspective` and `model` (overrides the default for that role on the selected provider). Keep story hints out of profiles. The whole request stays on disk. Share only the material each agent should see.

For deeper development, choose only the passes that serve the work. Each of these returns a report in `handoff.json`. Keep the same exact `text` when passing handoffs. A recommendation does not select a path.

- `develop` explores two paths from a premise. `scene-test` takes a premise or manuscript and uses six calls. The writer tries three questions in prose, records a favorite and considers three isolated reader reactions before testing one choice two ways. Set both writer and reader roles. Inspect `trials`, `provisional` and `selected` in result.json for the evidence. Pass only the resulting handoff as advice to draft or redraft. A trial never approves a full story.
- `assess` is a developmental editor’s first look. `critique` tests competing literary interpretations. Like `cold-read`, both require audience text without direction or outside reports. Use separate fresh contexts. Compare afterwards by giving `diagnose` the reading in `reading` and the independent assessment in `advice`. Criticism can go separately to the writer.
- Use `{"mode":"challenge","text":"The lift went sideways."}` to have the editor investigate a reader’s experience. Omit direction. For a second independent perspective add `"discovery":"independent"`. To question assumptions together after both independent reports are saved, use `"discovery":"huddle"`. Keep suspected problems out of role profiles. Supply any prior concerns as attributed `objections` for this revision. They enter after any discussion.
- In `findings.json`, R and E are first findings. Each huddle comment can add one more (Q1 from the reader, H1 from the editor). P identifies prior observations. The writer answers and editor rules separately on all findings. Only eligible `test` findings go to selection. Start with `priority` (null when none eligible). Read `choice` (one ID or `none`), `reason`, `experiment`, `protect` and `reconsider_if`. Only the selected experiment reaches priorities. Preserve the complete record, including risks. Pass `handoff.json` as advice for a matching `redraft`. No revision is made here.
- `audit` checks a single editorial handoff supplied as `editorial` against the exact manuscript without direction. Pass its findings as advice. This checks a reviewer's reasoning. It cannot certify a text.
- `revisit` compares the current text and `reading` with `earlier` containing the previous `text` and its `reading`. A decision of `keep` or `test` is advisory. To try another scene, pass that handoff as advice on the current version only. Re-read any changed manuscript.
- Use `direction` for actual commissioning constraints. `advice` on diagnose, scene-test, draft and redraft accepts a nonempty list of development, assessment, diagnosis, criticism, scene-test, revisit or attributed note handoffs. In draft and redraft `author_choice` accepts one delegated decision. A note or choice is a handoff with a report of the form `{"note":"..."}`. Never put a provisional diagnosis in direction.

- `cold-read` accepts audience prose without direction. Pass its `handoff.json` contents as `reading` to `diagnose` with the same exact text for an editor alone. To check hindsight, first commission a separate cold reading of only the opening. Give diagnose that shorter exact prefix and its own reading as `opening={"text": "...", "reading": {...}}`. The opening cannot replace the whole-text reading.
- `redraft` takes the diagnosis handoff as `editorial`, optionally the original `reading`, and the same text. It returns author decisions and an unverified draft. Give that new text its own cold reading. Handoffs include origin, perspective, material_seen, revision and report. Preserve the exact revision and distinguish agent comments from tool results.

- `pitch` takes a premise or three existing openings in order. It returns three complete commissioning pitches including endings. Each gets its own reader and editor. Inspect `editor-1.json` through `editor-3.json` alongside the reading with the same number. Blocking findings from either yield `needs-review`.
- `repitch` takes a single existing opening or pitch. It returns one complete proposal in `pitch-1.md` with `reader-1.json` and `editor-1.json`. Put preferred changes and details to protect in `direction`.
- `teaser` takes the same inputs and protects the endings. Use this mode for spoiler-free requests. Each teaser gets a separate reading. All three modes stop before manuscript writing. The word range describes the eventual story.
- `write` takes a premise or selected pitch and includes editing. Use `draft` for an unedited manuscript. Optional `advice` on `write` accepts only matching `develop` handoffs, for drafting alone. The revision stage receives the draft’s private creative decisions as nonbinding context.
- `cold-read`, `edit` and `revise` take the prose itself. Request a reader response, editorial diagnosis or revision respectively.

`condensed` takes a selected premise or pitch in `text` and stops at `condensed.md` (650 to 850 body words by default). Review the voice, turns and ending. After selection pass its exact contents in `approved_condensed` to a fresh `draft` or `write` with the original assignment, evidence and updated direction. The result records `approved_revision`. See the writer's `author_decisions` in the stage JSON.

For prose use `"length":"natural"` for no target or `"length":1500` for an approximate target. Both skip automatic resizing. For hard limits use `minimum` and `maximum` instead, equal for an exact count. Condensed copies require a budget. For pitches a length refers to the eventual manuscript.

`review-brief` is the standard handoff for human selection once a manuscript exists. Pass its exact contents in `text`, including the ending. Optional `direction` can adjust the emphasis or approximate summary length. Omit length fields. A writer summarizes and quotes, a cold reader sees only the summary, and an editor checks it against the manuscript and advises on the work. Open `brief.html`, with the source folded away. Use `result.json` for the source revision, summary, excerpt, judgment and issues. Address any `needs-review` before delivery. The source remains in `source.md`. Re-brief after changes. For a new story, choose its own length independently, then run this mode in a fresh directory. Use `pitch` for unwritten proposals.

A review brief costs three model calls, plus a possible quotation retry. Keep the HTML as private as the manuscript. A brief review does not verify the underlying work.

Optional JSON fields include `direction` for creative choices and constraints, `minimum` and `maximum` for body words (2700 and 3300 by default), and `timeout_seconds` per model call (900). The reader sees only audience material.

Use `--agent-provider` to choose `amplifier-agent` or `codex`, `--model` to override its default and `--reasoning-effort` to override high. See `twice-told list-intelligence-models`.

The result names the directory, primary outputs and next step. Read `pitch-1.md` through `pitch-3.md`, `draft.md` or `story.md` for clean prose. Each pitch has its own report. Match `pitch-1.md` through `pitch-3.md` to `reader-1.json` through `reader-3.json` by number. For manuscript reviews find observations under `result` in `reader.json`, `editor.json` or `final-reader.json`. A finished story gets one revision and up to two length adjustments. Check `needs-review` for length or blocking issues. For an edit or cold read the report itself can be complete even when the text needs work.

Inspect JSON `status` before using the work. Only `complete` indicates completion. Keep the dedicated `--directory` with its intermediate work and results. Create a file named `PAUSE` or `CANCEL` there for the next stage boundary. To resume a pause, remove `PAUSE` and repeat the command. To redirect, use the retained prose in a new request and directory. After a timeout, rerun the same request in the same directory to retry the unfinished stage. Changing `timeout_seconds` requires a new directory.
