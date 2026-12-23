# Library Reference

Every capability of Twice Told is reachable from `twice_told.lib`.
All other surfaces, including the CLI, are thin wrappers over the library and add no capability of their own.

A failure the library can name raises `TwiceToldError` from `twice_told.schemas`, with a stable `code` to branch on, a `message`, and a `remedy`.

## Commission

Use `lib.Commission(mode="challenge", text=manuscript)` for a contested review. Omit direction. Keep optional `roles` general enough to avoid giving away the intended reading. Choose how to collect the first two reports.

- By default a reader records friction (R) and the editor investigates it and adds discoveries (E).
- With `discovery="independent"` the reader and editor each get the manuscript alone. Both reports are saved before either is shared.
- With `discovery="huddle"` those independent reports are followed by a reader question and an editor reply in separate calls. Each sees both reports. The editor also sees the question. Each can add one finding (Q1 or H1) or none. Keep the comments even if neither adds a finding. They can change the interpretation of a passage.

Optional `objections` are attributed note handoffs for this revision (P), introduced after discovery and any discussion. If there are findings, the writer answers and the editor rules in separate calls. Only a `test` ruling triggers a further call for selection. Expect two, four or five calls, plus two for a huddle. Inspect `findings.json` for the original reports, any exchange and the material seen at each turn. No revision is made.

Start with `result["priority"]`. It is null if nothing was eligible. Otherwise `choice` names one eligible ID or `none` if the editor declines. Read `reason`, `experiment` (empty for none), `protect` and `reconsider_if` together. Only a selected test enters the editorial handoff's priorities. A test is advisory.

`result["findings"]` keeps all original observations, sources, responses and judgments by ID. `test` means eligible, `retain-risk` keeps a cost visible and `answered` explains why the concern is closed. `findings.json` includes the revision, turns, first reports and selection. The handoff assessment carries this record as JSON for `redraft`. Use a new directory for reviews made with earlier formats.

For an unprompted editorial assessment use `assess` with the manuscript alone. Inspect `handoff.report.assessment` as well as `priorities`. Editors test consequential actions from each participant's position, including what the telling may have supplied only in retrospect. A plausible scene can pass without a repair. This check also informs editing, editorial audits and pitch reviews within their existing calls.

`condensed` takes a selected premise or pitch in `text` and stops at `condensed.md` (650 to 850 body words by default). Review the voice, turns and ending. After selection pass its exact contents in `approved_condensed` to a fresh `draft` or `write` with the original assignment, evidence and updated direction. The result records `approved_revision`. See the writer's `author_decisions` in the stage JSON.

For prose use `"length":"natural"` for no target or `"length":1500` for an approximate target. Both skip automatic resizing. For hard limits use `minimum` and `maximum` instead, equal for an exact count. Condensed copies require a budget. For pitches a length refers to the eventual manuscript.

`review-brief` is the standard handoff for human selection once a manuscript exists. Pass its exact contents in `text`, including the ending. Optional `direction` can adjust the emphasis or approximate summary length. Omit length fields. A writer summarizes and quotes, a cold reader sees only the summary, and an editor checks it against the manuscript and advises on the work. Open `brief.html`, with the source folded away. Use `result.json` for the source revision, summary, excerpt, judgment and issues. Address any `needs-review` before delivery. The source remains in `source.md`. Re-brief after changes. For a new story, choose its own length independently, then run this mode in a fresh directory. Use `pitch` for unwritten proposals.

The brief takes three model calls plus one possible retry for a quotation mismatch. The summary runs before the reader and editor. This review does not confer a finished editorial or independent reading status on the manuscript. The HTML contains the entire text. Keep it within the same audience permissions as the source.

Model-backed. Use `lib.Commission` to validate an assignment, then await `lib.commission`. For example, inside an async function

```python
from pathlib import Path
from twice_told import lib

request = lib.Commission(mode="pitch", text="A museum buys its first missing exhibit.")
result = await lib.commission(request, Path("museum"), agent_provider="codex")
```

```python
async def commission(
    request: Commission, directory: Path, agent_provider: AgentProvider | None = None,
    model: str | None = None, reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]
```

Use the [commission skill](../src/twice_told/capabilities/commission/skills/skill_commission.md) for request fields, mode boundaries and how to resume. Give each assignment a dedicated directory. Inspect the returned `status` before delivering the files. Invalid request construction raises Pydantic's `ValidationError`. Provider selection and injection follow the rules below.

In `pitch` mode one call develops three complete proposals. Each gets its own reader and commissioning editor, seven calls in total. The editor sees only one pitch and its reading. Both can flag issues for review. Use `repitch` for one existing opening or proposal with its own reading and edit, three calls total. Use `teaser` for a spoiler-free request with three independent readings, four calls total. All three modes stop before prose development. When writing from a pitch, the author and editor reconsider when the audience learns each fact.

### Independent practitioners

Keep initial readings isolated. For editorial fit pass the actual commission in `direction` to `edit` or to `diagnose` with a matched reading. For recurring habits across work use `Commission(mode="range-check", text=first, companions=[second, third])`. One critic sees all supplied manuscripts together without direction. The result includes an ordered list of SHA-256 `revisions` and an editorial `report` with assessment, strengths to protect and priorities. It issues no single-work handoff.

Use one directory per assignment. A single agent can run a managed commission, or different agents can do one job each. The caller owns the personas and decides which advice travels. For example, inside an async function with a string `text` and a Path `root`

```python
roles = {
    "reader": lib.Practitioner(name="Lee", perspective="I follow family loyalties."),
    "editor": lib.Practitioner(model="github-copilot/claude-opus-5.5"),
    "writer": lib.Practitioner(model="github-copilot/gemini-4-neon"),
}


async def run(mode, **fields):
    job = lib.Commission(mode=mode, text=text, roles=roles, **fields)
    return await lib.commission(job, root / mode, agent_provider="amplifier-agent", model="github-copilot/gpt-6.2-sol")


reading = (await run("cold-read"))["handoff"]
advice = (await run("diagnose", reading=reading))["handoff"]
draft = await run("redraft", editorial=advice, reading=reading, minimum=550, maximum=850)
```

Check available model IDs locally. Each of these modes makes one model call. All roles share the provider and reasoning effort. A role model overrides the call default. Writing includes pitch generation, revision and resizing. Editing includes pitch review. Every reading uses the reader. Only the active profile enters a stage prompt directly. Reports deliberately carry attribution and perspective forward. The local request retains all supplied roles, so give independent agents only their own inputs.

A caller can supply a handoff from elsewhere. Use a nonblank `origin`, `perspective`, nonempty `material_seen` list, `revision` (lowercase SHA-256 of the exact UTF-8 text including title and whitespace) and `report`. For reading supply strings `retelling`, `experience`, `preserve` and a string list `blocking_issues`. For editorial supply strings `protect`, `assessment` and a string list `priorities`. See `lib.Commission.model_json_schema()` for the full shape. A digest checks text identity. It cannot authenticate a claim of independence. Screen profiles for spoilers and preserve separate agent comments. Redraft produces an unverified draft even when in range. Cold-read the exact new text in a fresh directory.

### Optional development and reassessment

For an integrated story, pass the `develop` result’s `handoff` in `advice=[handoff]` to `write` with the exact same premise. Only drafting receives this optional advice. With or without development, revision receives the first draft’s `author_decisions` as context it may reconsider. The readers and editor never receive the private note. Start older commissions in a fresh directory if a cached revision has a different input.

A delegated author decision may specify exact wording in the report, for example `{"note":"Keep the question open","retain":["Who was there?"],"omit":["Obviously"]}`. Both lists are optional. Matching uses literal, case-sensitive substrings of the delivered title and body. The tool retains a noncompliant draft and returns `needs-review` with `choice_conflicts`. This check does not determine whether a passage honors a broader artistic intention.

For a disputed finding, `mode="audit"` accepts the exact manuscript and one matching `editorial` handoff without direction. The editor checks the reviewer's claims against the source and returns a new editorial handoff. Use it as advice, with the original retained. As with any model judgment, inspect the quotes yourself.

To distinguish first impressions from hindsight, send only an exact prefix to a fresh `cold-read`. Keep its result. Obtain a separate whole-text reading. On `diagnose` supply `opening={"text": prefix, "reading": prefix_handoff}` alongside the whole-text `reading`. The opening must be a proper prefix and both digests must match. This samples two independent responses. It cannot track one person's changing mind.

Every operation below uses one model-backed stage. Each accepts the same per-role configuration as above, now including `critic`. Existing managed calls do not start extra stages. Stage completion says that the report exists. The writer retains the decision.

```python
# Inside an async function. Use a different folder for each job.
async def report(folder, mode, text, **fields):
    job = lib.Commission(mode=mode, text=text, **fields)
    result = await lib.commission(job, root / folder, agent_provider="amplifier-agent")
    if result["status"] != "complete":
        raise RuntimeError(result["next"])
    return result["handoff"]


paths = await report("paths", "develop", premise)
scenes = await report("scenes", "scene-test", premise, advice=[paths])
# The writer can now draft with the original premise and advice=[paths, scenes].
# For an existing manuscript, begin with the next three independent calls.
first = await report("first", "assess", manuscript)
reader = await report("reader", "cold-read", manuscript)
critic = await report("critic", "critique", manuscript)
editor = await report("weigh", "diagnose", manuscript, reading=reader, advice=[first])
trial = await report("trial", "scene-test", manuscript, advice=[editor])
request = lib.Commission(mode="redraft", text=manuscript, reading=reader, editorial=editor, advice=[trial, critic])
result = await lib.commission(request, root / "revision", agent_provider="amplifier-agent")
if result["status"] == "complete":
    new = (root / "revision/draft.md").read_bytes().decode("utf8")
    if new != manuscript:
        current = await report("fresh", "cold-read", new)
        comparison = await report(
            "comparison", "revisit", new, reading=current, earlier={"text": manuscript, "reading": reader}
        )
```

`develop` returns conviction, first_path, second_path and recommendation. `assess` uses the editorial report shape. `critique` returns reading, counterreading and at_risk. `scene-test` keeps question, first_scene, second_scene and tradeoff in the handoff. `revisit` returns persistence, decision (keep or test) and rationale. Each is attached to its input revision, including a premise when used. Only revisit takes a prior version, matched separately. A comparison can inform a trial on the newer revision. It cannot replace a fresh reading.

A scene test uses six fresh calls. The writer finds three questions, tries each in prose and records a provisional preference before advice. Each reader gets one excerpt alone. The writer then weighs the three readings and any advice, selects one question and tests it two ways. Inspect `result["trials"]` for each question, text and attributed reading. Compare `result["provisional"]["favorite"]` with `result["selected"]` (both one-based). These are experiments. A finished work needs its own reading.

Reserve direction for constraints. Use advice for fallible contributions. Use author_choice only for delegated decisions on draft and redraft. Both notes and choices use the usual handoff with a report containing a nonblank note. Caller assertions about identity and authority cannot be authenticated by the digest. The named profiles are included in local receipts, so use a new agent context with just audience material for independent work.

## Intelligence

### Commission files and limits

The return value names the directory, primary outputs and next step. One caller owns each directory. Keep request.json, the numbered prose files and the stage JSON together. Each stage records the role, a digest of its prompt and schema, its answer and a checksum. Read result.json for completed steps and revision identities. A changed request or saved file requires a fresh directory. Copy the selected text into the next request. Preserve the prior directory for comparison.

Word counts split the body on whitespace and exclude the title. The finished story gets one revision and at most two length adjustments. A shortfall, excess or blocking final response leaves the story available with `needs-review`. For a critique, `complete` means the report is available even if the passage has problems. A whole-text reader can see later paragraphs. This is no test of forward-only inference.

Text-only calls send material to the selected provider. The caller must trust its configuration and any injected implementation to respect the request. The reader gets one work with no brief or prior diagnosis. Host instructions can still influence results. Use only material authorized for that provider.

Pause and cancel take effect between stages. A running call may finish first. Interrupting the process can require repeating that call. There is no cost meter, live steering within a call, parallel writer support or automatic continuation between directories.

### Provider interface

Model-backed capabilities run through the `Intelligence` protocol in `twice_told.intelligence.interface`:

```python
class Intelligence(Protocol):
    implementation: str
    steering: Steering  # "mid-turn", "queued", or "restart"

    def preflight(self) -> None: ...
    async def start(self, request: AgentRequest) -> AgentRun: ...


class AgentRun(Protocol):
    session_id: str | None

    def events(self) -> AsyncIterator[AgentEvent]: ...
    async def steer(self, message: str) -> None: ...
    async def cancel(self) -> None: ...
    async def result(self) -> AgentResult: ...
```

`preflight` raises `TwiceToldError` naming what to configure when the implementation cannot run.
`start` starts one agent and returns an `AgentRun` to stream its events, steer it, cancel it, or await its result. The request, event, and result models are in `twice_told.intelligence.schemas`.
Permissions depend on the implementation. Without a workspace the shipped adapters use a new temporary folder, removed when the run ends. A temporary folder alone does not establish independent reading.
Setting `AgentRequest.resume` to an earlier `AgentResult.session_id` continues that session instead of starting a fresh one. A request with `text_only=True` requires a fresh context. It rejects session resumption, a supplied workspace and extra inputs such as skills, images and MCP servers. The shipped adapters reject steering during text-only runs.

A model-backed library function is `async def`: it awaits `result()` and cancels the run if it is interrupted.

`resolve_intelligence(agent_provider)` returns a shipped implementation, one per agent provider, each installed through the extra of the same name:

- `amplifier-agent`: `AmplifierAgentIntelligence`, built on [Amplifier Agent](https://github.com/microsoft/amplifier-agent). The model is `<provider>/<model>`.
- `codex`: `CodexIntelligence`, built on the [OpenAI Codex SDK](https://github.com/openai/codex/tree/main/sdk/python) and run with the user's Codex sign-in and `~/.codex/config.toml`.

Without an agent provider named, the first installed in that order is used; one that is not installed raises `TwiceToldError` with the command that installs it.
`select_intelligence(intelligence, agent_provider, model, DEFAULT_INTELLIGENCE_MODELS)` is what a capability calls: an injected `intelligence` wins, and `model` falls back to the agent provider's entry in `DEFAULT_INTELLIGENCE_MODELS`.
Another implementation is a module satisfying the protocol and a branch in that factory.

In `pitch` mode one call develops three complete proposals. Each gets its own reader and commissioning editor, seven calls in total. The editor sees only one pitch and its reading. Both can flag issues for review. Use `repitch` for one existing opening or proposal with its own reading and edit, three calls total. Use `teaser` for a spoiler-free request with three independent readings, four calls total. All three modes stop before prose development. When writing from a pitch, the author and editor reconsider when the audience learns each fact.

## Intelligence models

The models the model-backed capabilities support for the installed agent providers, with their reasoning efforts, and the default. The list is `INTELLIGENCE_MODELS` in `twice_told.schemas`, so it needs no sign-in.

```python
def list_intelligence_models() -> IntelligenceModels
```

## Manifest

The tool's `SMART_TOOL.md` as structured data: the frontmatter as fields, the Markdown below it as `Manifest.body`.

```python
def load_manifest() -> Manifest
```

## Skill

What an agent reads once it has decided to drive the tool: the manifest body and the capability list, wrapped so the reader knows where the tool's files are.
Naming a capability returns that capability's own skill instead: the same wrapper, a heading carrying the capability's name, whether it is deterministic or model-backed, and the Markdown in the `skills/` folder beside its code, which covers how to call it and what it returns.
The CLI's `--help` prints exactly this, the tool's at the root and the capability's on a command.
Raises `TwiceToldError` when the name is not a capability, naming the ones that are.

```python
def skill(capability: str | None = None) -> str
```

The capabilities the skill lists, one entry each, driven by the same table the CLI is built from:

```python
class Capability(NamedTuple):
    name: str
    summary: str
    model_backed: bool
    skill: str
    resources: tuple[str, ...] = ()
```

- `name` and `summary`: the command's name and its line in the tool's capability list.
- `model_backed`: whether it runs through the `Intelligence` interface, which decides the kind shown in both skills.
- `skill`: the capability's skill body, a Markdown file relative to the installed package root, written without frontmatter, title, or kind line because the renderer supplies them.
- `resources`: the files that body refers to, relative to the installed package root, listed under `<skill_resources>` in the capability's skill. The block is omitted when there are none.

## Version

The installed package's version, from its metadata. The CLI's `--version` prints it.

```python
def version() -> str
```

## Adding a capability

A capability's code goes in `twice_told/capabilities/<name>/`, with its prompts and templates, and its own skill at `skills/skill_<capability>.md` in that folder, named on its row in `core/skill.py` `CAPABILITIES`, and `lib.py` gets a facade function that imports it and is the only caller of it.
Each capability of the library gets a section here: what it does and when to reach for it, the signature `lib.py` exposes, what each argument means, and what it returns or raises.
Model-backed capabilities say so, and take `agent_provider`, `model`, `reasoning_effort`, and `intelligence`. `model` defaults to the agent provider's entry in `DEFAULT_INTELLIGENCE_MODELS` and `reasoning_effort` to `DEFAULT_INTELLIGENCE_REASONING_EFFORT`, both from `twice_told.schemas`.
