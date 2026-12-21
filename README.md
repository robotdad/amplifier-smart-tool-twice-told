# Twice Told Smart Tool

Twice Told develops pitches, drafts narrative prose and supports independent reading, editing, revision and comparisons across manuscripts. Drafts based on supplied reporting need independent fact checking. Evidence management and serial continuity remain future work.

Save `{"mode":"pitch","text":"A museum buys its first missing exhibit."}` as `brief.json`. With Codex signed in, run from this checkout

```bash
uv run --extra codex twice-told commission --request brief.json --directory museum --agent-provider codex
```

Commissioning pitches reveal their endings. Use `"mode":"teaser"` for spoiler-free invitations or `"mode":"repitch"` to develop one existing opening into a complete proposal. Check the returned status and read the pitches separately. To commission a story, put the selected pitch in a new brief as `text`, set `mode` to `write` and use a fresh directory.

Independent practitioners can use [one role at a time](docs/01-library.md#independent-practitioners) or set a model and perspective per role in managed commissions. See the [contract index](contracts/README.md) for approved promises and proposed amendments.

For a first editorial assessment without the brief or another reader's judgment, use `assess`. For a contested review, `challenge` can collect independent reports before a structured exchange. The [library reference](docs/01-library.md#commission) describes what each participant receives.

For [optional development](docs/01-library.md#optional-development-and-reassessment), try two story directions or one scene two ways. Give a fresh editor or critic only the manuscript. Compare an opening reader’s response with a whole-text reading, audit a diagnosis against the page or revisit an issue after revision. Keep advice separate from the owner’s constraints.

## Product review

Read the [vision](docs/00-vision.md), [contracts](contracts/README.md) and [review guide](docs/review.md). Research manuscripts and generated work are kept outside this source repository.

## Proposed purpose

Develops, writes and edits fiction and narrative nonfiction from premises, research and existing creative material, with reusable characters, settings and continuity for independent and continuing stories.

## Architecture

This is a [Smart Tool](https://github.com/microsoft/amplifier-smart-tools) which is a library with a thin CLI over it and model-backed capabilities sit behind an interface so many providers can be used.
We support [Amplifier Agent](https://github.com/microsoft/amplifier-agent) and the [OpenAI Codex SDK](https://github.com/openai/codex/tree/main/sdk/python).

## Installation

Clone the repository and run from the checkout with uv.

```bash
git clone https://github.com/robotdad/amplifier-smart-tool-twice-told.git
cd amplifier-smart-tool-twice-told
uv run --no-default-groups twice-told manifest
uv run --no-default-groups --extra codex twice-told commission --help
```

Use `--extra amplifier-agent` for Amplifier Agent. For a persistent CLI install, run `uv tool install ".[codex]"` from this directory. Refresh that local installation with `uv tool install --reinstall ".[codex]"` after updating the checkout. Use the same extra for both commands.

Prerequisites:
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Git](https://git-scm.com/), for uv to fetch the tool from its repository.
- For the model-backed capabilities, one of:
  - `amplifier-agent` agent provider: the model provider's credentials, for instance `OPENAI_API_KEY` for the default `openai/...` models. See [providers](https://github.com/microsoft/amplifier-agent/blob/main/docs/providers.md).
  - `codex` agent provider: the [Codex CLI](https://github.com/openai/codex) signed in with ChatGPT or an API key. See [authentication](https://developers.openai.com/codex/auth).
- (Optional) Install the Smart Tools skill so your agent knows about Smart Tools: `npx skills add microsoft/amplifier-smart-tools`

For Python use `from twice_told import lib` in the checkout environment. See the [library guide](docs/01-library.md).

## Interface

```bash
# Print the tool's manifest as JSON
twice-told manifest

# Print the models the model-backed capabilities can run on, as JSON
twice-told list-intelligence-models
```

See the [CLI reference](docs/02-cli.md) for every flag and the [library reference](docs/01-library.md) for the Python surface.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for details on how to set up your development environment.
