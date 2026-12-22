# Single-story evaluation

Use the existing finished texts. No generation, revision or human gate is part of this run. The [standalone tools](README.md) support other research questions. This protocol makes one comparison only, after scoring.

## What each model sees

1. Code records 32 measures, fixes numbered text units and verifies identities. Measures never enter the model requests.
2. Each of two annotators gets one body and its selected pitch. [Event and mode labels](ANNOTATIONS.md) distinguish a new occurrence, an added detail of a supplied occurrence and plain realization. Code calculates the shares and agreement. Units are spans, so their counts are approximate.
3. Each of two judges audits one title and numbered story against predeclared premise facts once. Each fact gets supported, contradicted or unclear with a reason. Unit zero is allowed only for unclear. No scores or penalties.
4. Each judge reads one title and numbered story twice per role. Every reading, including each repeat and retry, starts a new text-only Amplifier Agent session. The roles can run concurrently. Each receives only its own rubric. No other story, process record, workflow, writer ID, peer answer, previous response or fact audit is supplied.
   - Craft covers perspective in the prose, character credibility, structure and payoff, and specificity.
   - Commission fit covers use of the selected pitch and the promised experience. Only this scoring role receives the brief, pitch and requested genre and style. Null means open.
   - Publication interest asks for an immediate editorial recommendation. It makes no prediction of lasting impact.
5. Local code verifies all requested records and computes differences. No model ranks works or picks a winner. Neither old recommendation records nor scores from joint presentation are eligible. Never pool them with these readings.

The three scoring roles use anchored integer scores from 1 to 5, one cited unit and a reason per criterion, plus a reservation per reading. The exact wording is in [readings.py](readings.py) and in each report. Length is delivery metadata. No exclusion, penalty, composite, weighting or automatic disqualification applies. The fit reader can see a requested length in the brief, so check its explanations for unintended reliance.

These are local experimental rubrics. [Write Michigan](https://writemichigan.org/wp-content/uploads/2024/08/Sample-Scoring-for-Adult-Stories-2024.pdf) informed the use of distinct craft dimensions. [CollingWord](https://www.collingword.com/adult_contest_rules.htm) informed the separation of craft and reader response. [Booker judges](https://thebookerprizes.com/the-booker-library/features/what-its-really-like-to-be-a-booker-prize-judge) describe rereading and variation in taste. These precedents do not validate the anchors, an automated award decision or a general measure of literary merit. See [research notes](RESEARCH.md).

## Private inputs

Use one UTF-8 manifest as described in the [README](README.md), one shared brief and two arms named exactly Generic and Twice Told. Pin writer IDs to model versions. Keep texts, assignments, evidence, reports and provider data outside the checkout. Select the sample before looking at scores.

Make two private JSON documents. Use real manuscript hashes from the packet. The first example shows one entry in the unpaired scoring list. Include every selected work individually. Keep titles, briefs and facts free of process information and other manuscripts.

```json
{"sample":["x"],"stories":{"x":{"title":"Title","body_hash":"sha256","checks":["Declared fact"],"brief":"Magazine story","genre":null,"style":null}}}
```

The second document is for offline reporting only. Include every story and match once. The labels here mean Generic for base and Twice Told for other. Select both sides for scoring or neither. Use the same fact list on both sides. Optional editor, writer_notes and steps are process records for diagnosis only.

```json
{"brief":"Magazine story","genre":null,"style":null,"minimum":900,"maximum":1100,
 "stories":{"x":{"title":"Title","body_hash":"sha256","words":955,"checks":["Declared fact"]},
            "y":{"title":"Other title","body_hash":"other sha256","words":1031,"checks":["Declared fact"]}},
 "pairs":[{"base":"x","other":"y","selected":true}]}
```

## Run from an installed Twice Told development checkout

Use the parser and GitHub Copilot overlay described in [annotation setup](ANNOTATIONS.md). Only the annotation and reading commands contact a provider. Use model identifiers available to your account. Archive versions and the source snapshot with the private run.

```powershell
uv run --no-project --python 3.10 evaluations/run.py --individual ../private/works.jsonl ../private/measures
uv run --no-project --python 3.10 evaluations/run.py --prepare ../private/works.jsonl ../private/packet.json
# Run the annotation command in ANNOTATIONS.md, omitting the standalone --summarize step.
# Set $overlay as in that file, then run the isolated scoring tasks.
uv run --no-sync --with $overlay python evaluations/readings.py ../private/packet.json ../private/solo.json ../private/individual --models github-copilot/gemini-4-neon github-copilot/claude-opus-5.5 --jobs 3
uv run --no-sync python evaluations/integrate.py ../private/packet.json ../private/comparison.json ../private/solo.json ../private/measures ../private/labels ../private/individual ../private/report
```

There are 14 required records per selected story, including two audits and twelve scored readings. The runner first validates one work across both judges and all roles before scheduling the rest. Resume the identical command for missing records. Use fresh folders if any input or model changes. The private report includes full fiction, selected excerpts, rubric instructions, individual answers and workflow differences. Its summary JSON omits manuscripts. Review both before sharing.

## Final summary from saved results

Follow [the run-agent guide](AGENTS.md). Use the original integrated index.html as a frozen input. Supply a private JSON file with the run notes object below or omit --notes to keep the embedded notes. Only this final step needs to run when adding commentary. The first command requests one structured summary through the selected Intelligence provider. The second rebuilds the same report offline. Each destination must be new.

```powershell
# Use the GitHub Copilot overlay from ANNOTATIONS.md and a provider-qualified model available to you.
uv run --no-sync --with $overlay python evaluations/summarize.py ../private/report/index.html ../private/brief --notes ../private/run-notes.json --model github-copilot/claude-sonnet-5.5 --reasoning-effort medium
uv run --no-sync python evaluations/summarize.py ../private/report/index.html ../private/replay --notes ../private/run-notes.json --reuse ../private/brief/commentary.json
```

The summarizer receives aggregate coverage, distributions, matched changes, repeat checks, premise audit counts and annotation agreement. It receives no manuscripts, story IDs, pitches, individual opinions or agent notes. The two model columns stay separate. Code validates the structured answer, links each observation to known fact IDs and supplies the numbers. A citation can still be misinterpreted. The model cannot edit evidence, set scores or decide advancement.

Keep commentary.json with the original report. It records the source hash, protocol, prompt, schema, aggregate inputs, provider configuration, response and private notes. Replay checks source and protocol equality. A fresh model call can vary. On failure the original report remains usable. No historical comparison is inferred from change notes.

## Interpret the report

The opening summary combines verified coverage with optional study notes. In comparison.json, add a top-level `run` object with text fields `name`, `date`, `intent`, `changes`, `inputs` and `limits`. State what changed in writing or evaluation, what was reused and whether the previous run is comparable. Use the evaluation date, independent of when the HTML was rebuilt. The notes are private, appear in the report and summary JSON and stay outside judge and summary requests. Missing notes imply no known history. Differences always refer to the two workflows within this run.

Start with Run results. Higher, tied and lower count the direction of each matched difference in mean scores. The stricter repeat screen is separate. Coverage for judgments can be smaller than for text measurements. The selector distinguishes the writer model from the judges, and gives different pitches with the same heading local numbers. Use exact pitch hashes for reproducible matching across studies. This report covers one run only.

The report requires matching writer, exact pitch, premise and replicate. It verifies the text hashes, annotation prompts, judge tasks and references. Reference checks establish location only. They cannot verify the interpretation.

Average the two repeats for each judge on each story. Subtract Generic from Twice Told for the same assignment and judge, then average over judges and matches with equal weight. Report all seven criteria independently. Repeat agreement is the fraction of identical same-judge scores on the same work. Drift is their mean absolute difference. Neither is a statistical significance test.

A higher or lower flag requires both repeats for each judge to fall strictly on the same side of both opposite-workflow scores for that judge, with both judges agreeing in direction. Overlap stays unresolved. Opposing signs are shown separately. A single flag suggests a passage to inspect. It cannot establish a pipeline cause. Repeated issues can guide a one-stage change tested against an unchanged baseline on fresh assignments. The optional inspection queue never blocks the run. Do not promote a change on the basis of this pilot alone.
