# Library Reference

Every capability of Twice Told is reachable from `twice_told.lib`.
All other surfaces, including the CLI, are thin wrappers over the library and add no capability of their own.

A failure the library can name raises `TwiceToldError` from `twice_told.schemas`, with a stable `code` to branch on, a `message`, and a `remedy`.

## Commission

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
