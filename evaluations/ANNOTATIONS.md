# Event provenance and narrative modes

This optional research workflow uses the installed Twice Told library. It compares **finished works**. Each call receives only one numbered story and its numbered pitch, with the same labeling instructions. Writer, workflow, scores and the other annotator's response are withheld. Each call uses a fresh text-only session through the Intelligence adapter.

## Run a study

Start with the [matched manifest](README.md). Work in a private study directory outside Git. The example uses the historical provider overlay for Amplifier Agent 0.31.3. Run from the Twice Told repository with its development environment installed. The working checkout must include text-only Intelligence support in both AgentRequest and the adapter. The standalone evaluation archive omits the application and provider. Use the same Python and parser versions for segmentation as for the offline runner.

```powershell
uv run --no-project --python 3.10 evaluations/run.py --prepare ../private/works.jsonl ../private/packet.json
```

Preparation runs locally. Inspect fixed spans before sending anything. The next command **sends each pitch and its full story to both selected models** through the configured GitHub Copilot account. Use only authorized texts and budget for retries. Select two different model IDs from the account. The example illustrates two different response transports. Without --plain the default is structured submission for both.

```powershell
$overlay = "amplifier-module-provider-github-copilot @ git+https://github.com/microsoft/amplifier-module-provider-github-copilot@e44feec67543e287953046dd8b094dd34e28c586"
uv run --no-sync --with $overlay python evaluations/annotate.py ../private/packet.json ../private/labels --models github-copilot/gpt-6.2-sol github-copilot/claude-sonnet-5.5 --effort low --second-effort medium --plain first --jobs 3
uv run --no-sync python evaluations/annotate.py ../private/packet.json ../private/labels --summarize
```

Summary is local. Open index.html in the labels directory. It contains the manuscripts, model labels, and pitch evidence. Keep the packet, protocol, responses, analysis.json, and HTML private. Set --baseline if the reference arm is named differently. Save the environment, source version, model IDs and provider settings with the run.

The runner validates the first work before proceeding, checks every unit ID and pitch reference, and allows two outer attempts per missing result. The adapter may also retry. Resume with the same command. For a new run use a fresh output directory. Optional --reuse points to a prior directory and copies only matching columns with the same model, effort, transport, adapter, provider, packet, guide, schema and prompt hashes. The models must keep their positions. Distinct IDs alone cannot guarantee distinct model families. Output adapters and effort levels can affect agreement.

## How to read the labels

The complete instructions live in annotate.py and protocol.json. Units are spaCy sentence spans with extra boundaries at line breaks and selected punctuated clauses with explicit subjects. They vary in length and can contain several actions. The dominant label loses secondary actions. Whitespace and punctuation-only spans are skipped. Offsets refer to the original Python strings.

- **Mode** is foreground action or speech (E), interior experience (I), background (B) or uncertain (U). Speech defaults to E. A shift in dialogue can change the mode profile. Transition rates exclude adjacent pairs touching U and never cross a story boundary.
- **Occurrence** is a concrete action, utterance, change or realization. Version 2 assigns exactly one source label to the dominant occurrence in a unit. A indicates an independent new event. D plus a pitch number indicates a pitch event with an optional concrete detail of its execution. P plus a number indicates a plain realization of a supplied event. N means no qualifying occurrence. U leaves occurrence or source unresolved. A unit can have interior mode and still contain an event.
- For example, if a pitch requires a letter delivery, handing over the letter is P. Using a brass ruler to push it under a door is D. Making a copy of the key for a later visit is A. If the main action is itself added, use A even when the writer also adds details. The measure omits static description and does not count distinct scenes. Several units can describe the same occurrence.
- **Added** is relative only to the pitch. A familiar genre convention, a line of conversation or an action required by another instruction can all be labeled added. The labels locate candidate additions. They do not cluster paraphrases across works or measure creative originality.

## Agreement and differences

Report observed agreement, confusion counts and unweighted Cohen's kappa across aligned units. Kappa subtracts the match rate expected from the marginal label frequencies and divides by one minus that rate. It is undefined when both labelers use only the same category. Uneven frequencies can yield high raw agreement and low kappa.

Separate mode, event presence (A, D or P), full source category, source among jointly resolved events, A vs pitch-linked (D or P), A vs D where both see invention, D vs P where both see a pitch link, and the exact anchor for these links. Conditional estimates apply only to those subsets. Inspect the linked passages for mistaken entailment and mixed units, including cases where both annotators agree.

The main event, detail and plain shares use A + D + P as denominator. They sum to 100%, so a decline in one can reflect an increase in another. Also check D / (P + D) and rates among all units. The common-set rows restrict both estimates to the same jointly resolved units. Earlier pilot annotations used only A and P for resolved events. Summarize them separately. Run the new guide on every work in a fresh directory before comparing conditions.

Add an optional string field named family to every work in the manifest to group writers. Without it each writer is treated as a separate family. This field stays local. Use balanced writer-by-pitch coverage for family comparisons. The report and contrasts.csv show mean paired changes for each family, writer and premise. Each pair has equal weight, so families with more writers contribute more to the overall result. Compare annotators separately, especially when an annotator belongs to a writer's model family.

For workflow effects, compute percentages per work first. Compare each writer, premise, pitch and replicate against its matched baseline. Report mean paired differences, usable denominators and direction counts by annotator. Also compare additions on the shared resolved set to detect denominator shifts. Keep both annotators' estimates separate. No consensus score is inferred. Shared pitches and neighboring units are dependent. A small pilot describes those works and cannot establish broad effects or accuracy against human labels.

The report includes exploratory sensitivity checks. One removes any unit inside or touching alternating double quotes. Unbalanced double quotes leave that work undefined for this check. Another weights each label by the word count of its unit. A third combines both checks. The weighted rate concerns words covered by labels. It does not count additional occurrences within a long unit.

The design adapts [CLAUSE-ATLAS](https://aclanthology.org/2024.lrec-main.292/) to mixed sentence and clause spans. See [research notes](RESEARCH.md) for extensions, human validation and distinctions from Sui Generis.
