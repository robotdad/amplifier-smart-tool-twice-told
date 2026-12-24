# Invocation, results and recovery

**Approved 18 December 2026 | Amended 24 December 2026**

**For agents, developers, scripts and people using any supported interface.**

## Promises

1. Every substantive capability is callable through the public library. CLI and optional interactive surfaces are thin wrappers over those same capabilities. Distinct jobs are distinct capabilities: expose consultative workflows (`cold-read`, `assess`, `critique`, `diagnose`, `revisit`, `develop`, `range-check`) and explicit commissioning workflows (`pitch`, `draft`, `write`, `redraft`) as separate library functions and CLI subcommands with typed inputs, completion conditions and their own capability skill (`--help`), rather than a single polymorphic dispatcher.

2. Document which operations require intelligence and which work without it. Deterministic operations remain available without model credentials. Present consultative capabilities (where the caller holds the pen) separately from explicit commissioning capabilities (where Twice Told pitches or writes) in the manifest and top-level skill so callers do not default to outsourcing prose when they only want outside reading or development.

3. Callers can supply material directly, as data in the library or file paths on the CLI, without creating a project or commissioning creation through this tool. Enforce reader and reviewer isolation by signature, not just prose: uncontaminated capabilities (`cold-read`, `assess`, `critique`, `range-check`) do not accept briefs, authorial direction or prior judgments in their input interface.

4. Describe the requested work, expected result, available context, significant external resources, applicable limits and persistent effects.

5. Model-backed operations respect supplied provider, time, cost and revision limits. Missing prerequisites fail explicitly with a useful remedy. Callers may choose a model for each role. Use the capability default for unspecified roles. Record the model requested for each stage. If a chosen model is unavailable, identify the affected stage and stop without silently substituting another model.

6. A failed operation identifies the cause, available partial work and appropriate recovery. A result is complete only under the documented completion conditions.

7. Where longer work can be resumed, progress is associated with the identified assignment and revision. Reopening a result does not regenerate it. Retrying after uncertain completion must avoid duplicating accepted revisions or other persistent effects.

8. Caller material and project assets remain under the caller's control. Publication, changes to external collections and use of separately authorized services require the corresponding authority.

9. For substantial, long-running assignments, callers can inspect progress and available intermediate work, redirect remaining work, pause and resume, or cancel. Report when each requested change takes effect. Preserve usable results and identify work produced under earlier direction.

**Check.** Exercise the same consultative and commissioning capabilities through library and CLI. Verify that `cold-read`, `assess`, `critique` and `range-check` reject `direction` or prior reports at the interface boundary. Verify that `--help` on the tool routes to distinct capability skills and `<capability> --help` documents its own inputs and outputs. Inspect an intermediate draft, pause, change direction and resume. Cancel during redrafting, and disconnect the model provider during a diagnosis. In both cases verify that the original is intact, usable results remain available, incomplete work is identified and the caller can recover without repeating unrelated work.

**Left open.** Internal provider abstraction, persistence implementation, service topology and optional interactive host.

[All contracts](README.md) | [Vision](../docs/00-vision.md)
