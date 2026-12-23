# Direct chat and Twice Told

Use `campaign.py` to run two writing workflows from the same short premise and writer model. Keep every config, manuscript, receipt and report outside the checkout. Select the assignments, methods and evaluation sample before generating. This experiment uses no human reference works. No assigned premises or results ship with the tool.

## What runs

| Branch | Operation | What the model sees |
|---|---|---|
| Chat | First turn | Premise and request for a complete story of about 1,000 words |
| Chat | Separate simulated user | Original premise and first story. One casual request grounded in the text. No rubric or competing story |
| Chat | Second turn | The original ephemeral conversation plus the preference and a request for the whole revised story. The category and grounding phrase stay private |
| Twice Told | Optional development | Off by default. One call explores two approaches to the original premise. Its advice goes only to drafting |
| Twice Told | One library write | Draft → blind reading → editorial assessment → revision → fresh blind reading. Revision receives the first writer’s decision note as context. Readers see the relevant prose alone |

The runner supplies the same writer model to all five library stages, with no practitioner overrides. Each branch revises once. The follow-up applies to chat alone. The two branches spend different amounts of compute. This comparison estimates the effect of using each complete workflow.

A separate text-only Amplifier Agent simulates a user who might change the plot, explore a character, extend a moment or shift the tone. It can like the story. Research on [story prompt edits](https://arxiv.org/abs/2609.14677) and [writing conversations](https://aclanthology.org/2025.emnlp-main.852/) motivates these choices. The simulator does not establish how often real users behave this way. The exact grounding phrase is checked for presence, not for a correct interpretation.

## Freeze a private design

Use JSON with the following shape. Replace the placeholders with provider-qualified model IDs and the selected original premises. Choose two distinct families per panel. The runner checks distinct IDs. Keep the simulator fixed and record the pinned model versions and date.

```json
{
  "assignments": [
    {"premise": "<short premise>", "writer": "github-copilot/<writer>", "replicate": 1, "early": false}
  ],
  "simulator": "github-copilot/<simulator>",
  "annotators": ["github-copilot/<first>", "github-copilot/<second>"],
  "judges": ["github-copilot/<first>", "github-copilot/<second>"],
  "effort": "medium",
  "seed": 1,
  "development": false,
  "notes": {"date": "<date>", "intent": "<question>", "changes": "<baseline or change>"}
}
```

One assignment is one matched pair. Repeat by increasing the replicate number. The seed shuffles assignment scheduling only. First run without development. After reviewing that baseline, a later exploratory run can select a subset of assignments and set `development` to true in a new config and directory. This adds one call per match. Retain the exact original premises, writer IDs, settings and replicate labels. The second campaign generates a new chat control too. Record the selection rule and avoid treating a selected subset as independent confirmation.

## Run each phase explicitly

Use the development environment and the GitHub Copilot overlay from [annotation setup](ANNOTATIONS.md). The plan command reads only the config and prints counts. It never connects to a provider.

```powershell
$config = "../private/design.json"
$out = "../private/baseline"
uv run --no-sync python evaluations/campaign.py plan $config $out
```

Only **generate** and **score** send requests. Use the same environment and checkout throughout a run. See [the evaluation guide](AGENTS.md) for the run notes. When ready for live work, set `$overlay` as above and run the following stages in order.

```powershell
uv run --no-sync --with $overlay python evaluations/campaign.py generate $config $out
uv run --no-sync --with $overlay python evaluations/campaign.py prepare $config $out
uv run --no-sync --with $overlay python evaluations/campaign.py score $config $out --jobs 2
uv run --no-sync --with $overlay python evaluations/campaign.py report $config $out
```

- **generate** freezes the source fingerprint, model configuration and order. Private branch folders contain the first and final writing, simulated preference, library records and request and usage receipts where available. An incomplete branch stops the run. Inspect its retained attempts. Resume the identical command to reuse completed records. A broken ephemeral chat must restart from its first turn. The library reuses verified completed stages. A changed configuration needs a fresh directory. Preserve failed attempts.
- **prepare** uses the pinned Python 3.10 parser environment in `run.py` via uv. It may download dependencies at first use. Four texts per match get the existing 32 local measures. A separate diagnostic counts runs of repeated three-word phrases with start positions 3 to 50 words apart, excluding quoted words and proper names, requiring a content word and merging adjacent hits. It reports runs per 1,000 words. Unbalanced quotes and invalid or duplicate works within a checkpoint stop preparation for inspection.
- **score** uses the [isolated protocol](FRAMEWORK.md). Two annotators describe events and modes. Each judge audits the original premise sentences once and makes two independent readings per role. The ten-point variant `ten-sparse` omits promised experience because these premises carry no explicit effect requirement. It retains fidelity, creative development, integration, four craft criteria and publication interest. No one scores the simulated preference or sees another text. Use the first annotator for plain responses and the second for structured submissions.
- **report** is offline. Open `report/index.html` for the final comparison, local measures, request mix and individual request evidence. Follow the checkpoint links for independent judgments and annotations. Reports are private and contain story text. Missing or mismatched records stop the report. A later summary must remain separate from scoring.

| View | Direct chat | Twice Told |
|---|---|---|
| A · first generation | First reply | Draft |
| B · first delivery | Same first reply | Completed story |
| C · primary | Revised reply | Same completed story |

Only C receives model evaluation by default. Set `early` per assignment to score its two additional texts. Reuse each saved record across views. The early subset also gets its own C view when needed. Each scored text costs 20 planned evaluation calls. Six assignments cost 48 baseline workflow calls and 240 evaluation calls, rising to 480 evaluation calls if all six include early coverage. These counts exclude retries, preflight and optional summaries.

Report publication interest first, with other dimensions separately. Look at both the paired mean and the mean giving each original premise equal weight. The same work can support two views. Do not pool checkpoints or treat repeated readings as independent stories. Review cost, uncertainty, failure cases and judge disagreement before changing the writing pipeline.

For an offline rehearsal use `uv run pytest evaluations/test_campaign.py`. It substitutes synthetic responses and a parser fixture. No provider access is needed.
