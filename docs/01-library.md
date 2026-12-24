# Library Reference

Every capability of Twice Told is reachable from `twice_told.lib`.
All other surfaces, including the CLI, are thin wrappers over the library and add no capability of their own.

A failure the library can name raises `TwiceToldError` from `twice_told.schemas`, with a stable `code` to branch on, a `message`, and a `remedy`.

## Narrative capabilities

Twice Told exposes 11 first-class model-backed capabilities in two groups:

- **Consultative (caller holds the pen):** `cold_read`, `assess`, `critique`, `diagnose`, `revisit`, `develop`, `range_check`.
- **Explicit commissioning (Twice Told writes):** `pitch`, `draft`, `write`, `redraft`.

Each capability is an `async def` taking its own typed Pydantic request model, a dedicated work `directory: Path`, and optional `agent_provider`, `model`, `reasoning_effort`, and `intelligence` arguments:

```python
async def <capability>(
    request: <Capability>Request,
    directory: Path,
    agent_provider: AgentProvider | None = None,
    model: str | None = None,
    reasoning_effort: ReasoningEffort = DEFAULT_INTELLIGENCE_REASONING_EFFORT,
    intelligence: Intelligence | None = None,
) -> dict[str, Any]
```

Every request model forbids extra fields (`ConfigDict(extra="forbid")`), so isolation is enforced by signature. Invalid request construction raises Pydantic's `ValidationError`. Read `twice-told <command> --help` (or `lib.skill("<command>")`) for the full request JSON and output shape of each capability.

### Consultative capabilities

- `cold_read(ColdReadRequest, directory)`: uncontaminated first-time reader response. Accepts only `text`, optional `roles`, and `timeout_seconds`. Keeps what the page explicitly states separate from what the reader inferred.
- `assess(AssessRequest, directory)`: independent developmental assessment without a brief. Accepts only `text`, optional `roles`, and `timeout_seconds`. Reports observed friction and gaps honestly without constructing a preemptive defense for the author.
- `critique(CritiqueRequest, directory)`: independent literary critique testing form, earned meaning, and competing interpretations (`reading`, `counterreading`, `at_risk`). Accepts only `text`, optional `roles`, and `timeout_seconds`.
- `diagnose(DiagnoseRequest, directory)`: editorial diagnosis informed by a `reading` (or a fresh uncontaminated cold reading run automatically when `reading` is omitted), optional `direction`, optional `opening` (`{"text": prefix, "reading": prefix_handoff}`), and optional `advice`. Does not rewrite.
- `revisit(RevisitRequest, directory)`: compares `earlier` (`TextReading`) against current `text` and `reading`, with optional `direction`. Returns `persistence`, `decision` (`"keep"` or `"test"`), and `rationale`.
- `develop(DevelopRequest, directory)`: explores two competing structural directions (`conviction`, `first_path`, `second_path`, `recommendation`) from a premise or draft without writing a full manuscript.
- `range_check(RangeCheckRequest, directory)`: checks two or more distinct manuscripts in `texts` for recurring habits of voice, syntax, and plot machinery. Accepts no `direction`. Returns ordered SHA-256 `revisions` and an editorial `report`.

### Explicit commissioning capabilities

- `pitch(PitchRequest, directory)`: commissions three standalone pitches with endings, each receiving an independent cold reading and editorial pitch review (seven calls). Set `single=True` for one focused repitch (three calls), or `spoiler_free=True` for three teasers without endings or pitch review (four calls).
- `draft(DraftRequest, directory)`: commissions an unedited first draft (`draft.md`) from a premise or selected pitch, with optional `direction`, `advice`, and binding `author_choice`.
- `write(WriteRequest, directory)`: commissions a complete narrative (`story.md`) with an uncontaminated first reading, editorial review, revision, bounded length adjustment, and a fresh final reading. Accepts optional `advice` containing `Handoff[Development]` items matching the premise revision.
- `redraft(RedraftRequest, directory)`: rewrites or revises an existing manuscript under explicit `direction`, `editorial`, `advice`, or `author_choice` (at least one required), with optional `reading`. Default `verify=False` stops at an unverified `draft.md`; set `verify=True` to enforce word limits and run a fresh `final-reader` pass writing `story.md`.

For capabilities that accept length constraints (`develop`, `pitch`, `draft`, `write`, `redraft`), use `length="natural"` for no target or `length=1500` for an approximate target (both skip automatic resizing), or use `minimum` and `maximum` for hard body-word limits (default 2700 to 3300).

### Independent practitioners and handoffs

Use one directory per call. The caller owns practitioner lenses (`roles`) and decides which handoffs travel:

```python
from pathlib import Path
from twice_told import lib

roles = {
    "reader": lib.Practitioner(name="Lee", perspective="I follow family loyalties."),
    "editor": lib.Practitioner(model="github-copilot/gpt-6.3-astra"),
    "writer": lib.Practitioner(model="github-copilot/gpt-6.3-astra"),
}

reading = (await lib.cold_read(lib.ColdReadRequest(text=text, roles=roles), root / "read"))["handoff"]
diagnosis = (await lib.diagnose(lib.DiagnoseRequest(text=text, reading=reading, roles=roles), root / "diagnose"))[
    "handoff"
]
revised = await lib.redraft(
    lib.RedraftRequest(text=text, editorial=diagnosis, reading=reading, minimum=550, maximum=850, roles=roles),
    root / "redraft",
)
```

A caller can supply a handoff from elsewhere. Supply a nonblank `origin`, `perspective`, nonempty `material_seen` list, `revision` (lowercase SHA-256 of the exact UTF-8 text including title and whitespace), and `report`. A digest checks text identity; it cannot authenticate a claim of independence.

Reserve `direction` for constraints, `advice` for fallible contributions, and `author_choice` for delegated decisions on `draft` and `redraft`. An `AuthorChoice` may include `retain` and `omit` exact case-sensitive substrings; a noncompliant draft is retained with `status="needs-review"` and `choice_conflicts`.

## Intelligence

### Work files and limits

The return value names the directory, primary outputs and next step. One caller owns each directory. Keep `request.json`, prose files and stage JSON together. Each stage records the role, a digest of its prompt and schema, its answer and a checksum. Read `result.json` for completed steps and revision identities. A changed request or saved file requires a fresh directory.

Word counts split the body on whitespace and exclude the title. `write` and `redraft(verify=True)` perform at most two length adjustments. A shortfall, excess or blocking final response leaves the story available with `needs-review`. For a consultative call, `complete` means the report is available even if the passage has problems.

Pause (`PAUSE`) and cancel (`CANCEL`) marker files in the work directory take effect between stages. A running call may finish first. Interrupting the process cancels the active run.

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
A request with `text_only=True` requires a fresh context. It rejects session resumption, a supplied workspace and extra inputs such as skills, images and MCP servers.

`resolve_intelligence(agent_provider)` returns a shipped implementation, one per agent provider, each installed through the extra of the same name:

- `amplifier-agent`: `AmplifierAgentIntelligence`, built on [Amplifier Agent](https://github.com/microsoft/amplifier-agent). The model is `<provider>/<model>`.
- `codex`: `CodexIntelligence`, built on the [OpenAI Codex SDK](https://github.com/openai/codex/tree/main/sdk/python) and run with the user's Codex sign-in and `~/.codex/config.toml`.

Without an agent provider named, the first installed in that order is used; one that is not installed raises `TwiceToldError` with the command that installs it.
`select_intelligence(intelligence, agent_provider, model, DEFAULT_INTELLIGENCE_MODELS)` is what a capability calls: an injected `intelligence` wins, and `model` falls back to the agent provider's entry in `DEFAULT_INTELLIGENCE_MODELS`.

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

## Version

The installed package's version, from its metadata. The CLI's `--version` prints it.

```python
def version() -> str
```

## Adding a capability

A capability's code goes in `twice_told/capabilities/<name>/`, with its prompts and templates, and its own skill at `skills/skill_<capability>.md` in that folder, named on its row in `core/skill.py` `CAPABILITIES`, and `lib.py` gets a facade function that imports it and is the only caller of it.
Each capability of the library gets a section here: what it does and when to reach for it, the signature `lib.py` exposes, what each argument means, and what it returns or raises.
Model-backed capabilities say so, and take `agent_provider`, `model`, `reasoning_effort`, and `intelligence`. `model` defaults to the agent provider's entry in `DEFAULT_INTELLIGENCE_MODELS` and `reasoning_effort` to `DEFAULT_INTELLIGENCE_REASONING_EFFORT`, both from `twice_told.schemas`.
