# Evaluating finished fiction

For a new direct-chat versus library experiment, see [the campaign runner](CAMPAIGN.md). Planning is offline. Development is optional and off by default.

To add a model briefing to an existing run without rerunning evidence, see [final summary from saved results](FRAMEWORK.md#final-summary-from-saved-results) and the [run-agent guide](AGENTS.md).

For the combined writing report use the [single-story evaluation workflow](FRAMEWORK.md). Each model session receives one finished story. Only the final offline report matches Generic to Twice Told on the same assignment and writer. The standalone exploratory tools below also support other study designs.

This directory contains research tools for English prose. The offline runner compares matched finished works and looks for recurrence across premises. The optional [annotation workflow](ANNOTATIONS.md) uses Twice Told's Intelligence adapter to identify events and narrative modes. See [research and study design](RESEARCH.md) and [the measure definitions](definitions.json).

## Prepare a study

Keep the manifest, writer key, drafts, prompts, ratings and outputs outside the checkout. Use opaque IDs. Supply UTF-8 JSON Lines with one object per finished work. This example shows the fields only. Replace the placeholder with the full body, at least 50 words.

```json
{"id":"s01","writer":"A1","arm":"Generic","premise":"p01","pitch":"Full shared pitch","replicate":"1","body":"Full text without heading"}
```

- Use one writer label per model snapshot. Keep a private mapping to family, version, settings and date. Hold the editor, length budget and other instructions fixed when attributing a difference to the writer.
- Give alternative pitches from one premise the same premise ID. Assign the same pitch text and replicate ID to all arms in a matched block. Replicate defaults to "1". Decide the pairing in advance. Preserve the original line breaks and double quotes.
- Every arm must contain exactly the same writer, premise, pitch and replicate combinations. Duplicate IDs, bodies or cells stop a run. Audit true duplicates separately before any exclusion. Keep historically different experiments in separate runs. For recurrence alone, a single arm is valid.
- For comparisons between writers, use the same pitches and number of independent works per writer. Verify this balance in the study manifest. Record all exclusions and input transformations.

## Run

```sh
uv run --no-project --python 3.10 evaluations/run.py ../private/works.jsonl ../private/results --baseline Generic
```

The first run needs access to the pinned spaCy packages and English parser. An environment with the dependencies in the script header can also run it directly with Python 3.10 or 3.11. Analysis is local. There is no model API, story generation, revision or judging step. Choose a new output directory each time.

Open the resulting index.html. Select a pattern and compare the same writer with different writers. Inspect the matched measures below. Use the original manifest for checking passages.

- stories.json holds IDs, hashes, 32 measures and three parser denominators. run.json records versions and hashes. Archive the full environment and code revision with the private run.
- matched.csv gives means over jointly observable pairs, change from baseline, positive differences and ties by writer. Missing values stay missing. The three extra parser counts are included for audit.
- recurrence.csv compares unordered pairs within an arm across different premises. Each distinct pattern contributes once per pair. Four-, five- and six-word sequences use case-folded tokens without punctuation. Verb and object use base forms of a parsed verb and a direct common-noun object. Remove the union of patterns extracted from supplied pitches before comparison.
- The rate is 1,000 times summed intersection sizes divided by summed union sizes. Distinct counts the different shared patterns across all eligible pairs. Peak counts pairs sharing the most widespread pattern. Remaining subtracts peak once, even with ties. It is a sensitivity check on counts. Pairs reuse stories.
- The expression selector lists patterns shared by any two works from different premises within an arm. It shows counts by writer and arm, including single uses elsewhere. Both index.html and evidence.json contain text fragments and story IDs. Treat **all results as private**. Share only the source, template, definitions, tests and notes unless a particular release has been reviewed.

Use exact body hashes and study IDs to join independent rubric records. Keep judge version, replicate and score separate. The program does not substitute a score for missing judgments. See [the protocol](RESEARCH.md) for the optional annotation experiment.

## Check

From the checkout run `uv run pytest evaluations` for standalone checks. Run the repository tests separately. For a new parser version, compare per-story values on a frozen calibration set before pooling results. Alternating double quotes are an approximation to speech. Unbalanced quotes stop a run for review. Preserve the source and document any normalization. Parser errors, dialogue conventions, names, narrator and line wrapping can change the results.
