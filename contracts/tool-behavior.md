# Invocation, results and recovery

**Proposed amendment | Baseline approved 18 December 2026**

**For agents, developers, scripts and people using any supported interface.**

## Promises

1. Every substantive capability is callable through the public library. CLI and optional interactive surfaces use those same capabilities.

2. Document which operations require intelligence and which work without it. Deterministic operations remain available without model credentials.

3. Callers can supply material directly. A caller can request a critique of a passage without creating a project or commissioning its creation through this tool.

4. Describe the requested work, expected result, available context, significant external resources, applicable limits and persistent effects.

5. Model-backed operations respect supplied provider, time, cost and revision limits. Missing prerequisites fail explicitly with a useful remedy. Callers may choose a model for each role. Use the commission default for unspecified roles. Record the model requested for each stage. If a chosen model is unavailable, identify the affected stage and stop without silently substituting another model.

6. A failed operation identifies the cause, available partial work and appropriate recovery. A result is complete only under the documented completion conditions.

7. Where longer work can be resumed, progress is associated with the identified commission and revision. Reopening a result does not regenerate it. Retrying after uncertain completion must avoid duplicating accepted revisions or other persistent effects.

8. Caller material and project assets remain under the caller's control. Publication, changes to external collections and use of separately authorized services require the corresponding authority.

9. For substantial, long-running assignments, callers can inspect progress and available intermediate work, redirect remaining work, pause and resume, or cancel. Report when each requested change takes effect. Preserve usable results and identify work produced under earlier direction.

**Check.** Exercise the same assignment through library and CLI. Inspect an intermediate draft, pause, change direction and resume. Verify that the new work follows the change and the earlier draft remains identifiable. Cancel during revision. In a separate run, disconnect the model provider during an edit. In both cases verify that the original is intact, usable results remain available, incomplete work is identified and the user can recover without repeating unrelated work.

**Left open.** Internal provider abstraction, persistence implementation, service topology and optional interactive host.

[All contracts](README.md) | [Vision](../docs/00-vision.md)
