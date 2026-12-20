"""Drives the Codex adapter with the SDK's client faked, so neither a Codex sign-in nor a network is needed."""

import asyncio
from collections.abc import AsyncIterator, Callable
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("openai_codex")

from openai_codex import ApprovalMode, CodexConfig, InvalidRequestError, LocalImageInput, Sandbox, TextInput
from openai_codex.generated.notification_registry import NOTIFICATION_MODELS
from openai_codex.models import Notification
from openai_codex.types import GetAccountResponse, ReasoningEffort

from twice_told.intelligence import codex as adapter
from twice_told.intelligence.codex import CodexIntelligence, to_strict, without_added_nulls
from twice_told.intelligence.schemas import AgentEvent, AgentRequest, HostWorkspace, McpServer
from twice_told.schemas import TwiceToldError

THREAD = "fake-thread"
SCHEMA = {
    "type": "object",
    "properties": {"score": {"type": "integer", "maximum": 100}, "note": {"type": "string"}},
    "required": ["score"],
    "additionalProperties": False,
}


def notification(method: str, params: dict[str, Any]) -> Notification:
    return Notification(method=method, payload=NOTIFICATION_MODELS[method].model_validate(params))


def item(state: str, payload: dict[str, Any]) -> Notification:
    params = {"item": payload, "threadId": THREAD, "turnId": "t", f"{state}AtMs": 1_000}
    return notification(f"item/{state}", params)


def message(text: str) -> Notification:
    return item("completed", {"id": "msg_1", "type": "agentMessage", "phase": "final_answer", "text": text})


def command(exit_code: int | None = None, output: str = "") -> dict[str, Any]:
    started: dict[str, Any] = {
        "id": "exec-1",
        "type": "commandExecution",
        "command": "/bin/bash -lc 'echo hi'",
        "cwd": "/work",
    }
    started |= {"commandActions": [{"command": "echo hi", "type": "unknown"}], "status": "inProgress"}
    if exit_code is None:
        return started
    status = "completed" if exit_code == 0 else "failed"
    return started | {"status": status, "exitCode": exit_code, "aggregatedOutput": output}


def usage(last_input: int, total: int) -> Notification:
    def counts(input_tokens: int, total_tokens: int) -> dict[str, int]:
        return {
            "inputTokens": input_tokens,
            "outputTokens": 2,
            "cachedInputTokens": 3,
            "cacheWriteInputTokens": 0,
            "reasoningOutputTokens": 1,
            "totalTokens": total_tokens,
        }

    usage_ = {"last": counts(last_input, last_input + 2), "total": counts(0, total)}
    return notification("thread/tokenUsage/updated", {"threadId": THREAD, "turnId": "t", "tokenUsage": usage_})


def turn_completed(status: str = "completed", error: str | None = None) -> Notification:
    turn: dict[str, Any] = {"id": "t", "items": [], "status": status}
    if error is not None:
        turn["error"] = {"message": error}
    return notification("turn/completed", {"threadId": THREAD, "turn": turn})


class FakeTurn:
    """One turn whose notifications are queued by a script, by a steer, or by an interrupt."""

    def __init__(self, world: "FakeWorld") -> None:
        self._world = world
        self._queue: asyncio.Queue[Notification] = asyncio.Queue()
        self.ended = False
        self.after_steer: list[Notification] = []
        # The turn ends just as a steer goes out, so the steer is refused the way the runtime refuses it.
        self.ends_on_steer = False

    def emit(self, *notifications: Notification) -> None:
        for each in notifications:
            self._queue.put_nowait(each)

    async def stream(self) -> AsyncIterator[Notification]:
        while True:
            each = await self._queue.get()
            yield each
            if each.method == "turn/completed":
                self.ended = True
                return

    async def steer(self, input: str) -> None:
        self._world.steers.append(input)
        if self.ended:
            raise InvalidRequestError(-32600, "no active turn to steer")
        self.emit(*self.after_steer)
        if self.ends_on_steer:
            raise InvalidRequestError(-32600, "no active turn to steer")

    async def interrupt(self) -> None:
        self._world.interrupts += 1
        self.emit(turn_completed("interrupted"))


Script = Callable[[FakeTurn], None]


def answers(text: str) -> Script:
    return lambda turn: turn.emit(message(text), turn_completed())


def keeps_working(turn: FakeTurn) -> None:
    turn.emit(item("started", command()), message("Working."))


class FakeThread:
    def __init__(self, world: "FakeWorld", thread_id: str) -> None:
        self.id = thread_id
        self._world = world

    async def turn(self, input: Any, **options: Any) -> FakeTurn:
        self._world.turns.append((input, options))
        turn = FakeTurn(self._world)
        self._world.scripts.pop(0)(turn)
        return turn

    async def read(self) -> SimpleNamespace:
        return SimpleNamespace(thread=SimpleNamespace(path=self._world.rollout))


class FakeWorld:
    """Stands in for AsyncCodex and records what the adapter asked of it."""

    def __init__(self, *scripts: Script) -> None:
        self.scripts = list(scripts)
        self.configs: list[CodexConfig | None] = []
        self.thread_options: list[dict[str, Any]] = []
        # Each request to the runtime, with how many threads had started when it came.
        self.requests: list[tuple[str, Any, int]] = []
        self.resumed: list[str] = []
        self.turns: list[tuple[Any, dict[str, Any]]] = []
        self.steers: list[str] = []
        self.interrupts = 0
        self.closed = 0
        self.rollout: str | None = None
        self.start_failure: Exception | None = None
        self.thread_failure: Exception | None = None
        self.directories_existed: list[bool] = []
        self.account: GetAccountResponse | Exception = GetAccountResponse(requires_openai_auth=False)

    def codex(self, config: CodexConfig | None = None) -> Any:
        world = self
        world.configs.append(config)

        class Client:
            async def request(self, method: str, params: Any, response_model: type[Any]) -> Any:
                world.requests.append((method, params, len(world.thread_options)))
                return response_model()

        class Codex:
            _client = Client()

            async def __aenter__(self) -> "Codex":
                if world.start_failure is not None:
                    raise world.start_failure
                return self

            async def __aexit__(self, *_: object) -> None:
                world.closed += 1

            async def account(self) -> GetAccountResponse:
                if isinstance(world.account, Exception):
                    raise world.account
                return world.account

            async def thread_start(self, **options: Any) -> FakeThread:
                if world.thread_failure is not None:
                    raise world.thread_failure
                return world.opened(options, THREAD)

            async def thread_resume(self, thread_id: str, **options: Any) -> FakeThread:
                world.resumed.append(thread_id)
                return world.opened(options, thread_id)

        return Codex()

    def opened(self, options: dict[str, Any], thread_id: str) -> FakeThread:
        self.thread_options.append(options)
        self.directories_existed.append(Path(options["cwd"]).is_dir())
        return FakeThread(self, thread_id)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeWorld]:
    def install(*scripts: Script) -> FakeWorld:
        fake = FakeWorld(*scripts)
        monkeypatch.setattr(adapter, "AsyncCodex", fake.codex)
        return fake

    return install


@pytest.fixture
def temporary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Where a run without a workspace makes its folder, with the caller working somewhere else."""
    (tmp_path / "temporary").mkdir()
    (tmp_path / "caller").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "temporary"))
    monkeypatch.chdir(tmp_path / "caller")
    return tmp_path / "temporary"


def request(workspace: Path | None = None, **fields: Any) -> AgentRequest:
    workspace_ = HostWorkspace(path=workspace) if workspace is not None else None
    model = "gpt-6.1-sol"
    return AgentRequest(initial_message="Do the work.", model=model, workspace=workspace_, timeout_seconds=60, **fields)


async def collect(run: adapter.CodexRun) -> list[AgentEvent]:
    return [each async for each in run.events()]


async def test_a_run_in_a_workspace_gets_its_thread_options_and_its_notifications_become_events_ending_in_one_terminal(
    world: Callable[..., FakeWorld], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    failing = command() | {"id": "exec-2", "commandActions": [{"command": "false", "type": "unknown"}]}
    fake = world(
        lambda turn: turn.emit(
            item("completed", {"id": "rs_0", "type": "reasoning", "summary": [], "content": []}),
            item("completed", {"id": "rs_1", "type": "reasoning", "summary": ["Plan.", "Run it."], "content": []}),
            item("started", command()),
            usage(10, 12),
            usage(10, 12),
            item("completed", command(0, "x" * 2000)),
            item("started", failing),
            item("completed", failing | {"status": "failed", "exitCode": 1, "aggregatedOutput": "no such file\n"}),
            message("done"),
            turn_completed(),
        )
    )
    monkeypatch.setenv("PATH", "/usr/bin")
    work, skills = tmp_path / "work", tmp_path / "skills"
    work.mkdir()
    skills.mkdir()
    image = tmp_path / "shot.png"
    image.write_bytes(b"\x89PNG")
    asked = request(
        work,
        reasoning_effort="max",
        path_directories=[tmp_path / "shim"],
        environment={"TOOL_RUN_ID": "run-1"},
        mcp_servers={
            "notes": McpServer(command="notes", args=["--stdio"], env={"T": "x"}, cwd=tmp_path),
            "plain": McpServer(command="p"),
        },
        skill_directories=[skills, tmp_path / "missing"],
        images=[image],
    )

    run = await CodexIntelligence().start(asked)
    events = await collect(run)

    [config] = fake.configs
    assert config is not None
    assert config.config_overrides == adapter.TELEMETRY_OFF
    assert config.env == {"PATH": f"{tmp_path / 'shim'}{os.pathsep}/usr/bin", "TOOL_RUN_ID": "run-1"}
    cwd = str(work.resolve())
    servers = {
        "notes": {"command": "notes", "args": ["--stdio"], "env": {"T": "x"}, "cwd": str(tmp_path.resolve())},
        "plain": {"command": "p", "args": []},
    }
    assert fake.thread_options == [
        {
            "cwd": cwd,
            "model": "gpt-6.1-sol",
            "sandbox": Sandbox.full_access,
            "approval_mode": ApprovalMode.deny_all,
            "config": {
                "model_reasoning_summary": "detailed",
                "projects": {cwd: {"trust_level": "trusted"}},
                "mcp_servers": servers,
            },
        }
    ]
    [(content, options)] = fake.turns
    assert content == [TextInput("Do the work."), LocalImageInput(str(image))]
    assert (options["effort"], options["summary"].root.value) == (ReasoningEffort.max, "detailed")
    assert "output_schema" not in options
    roots = [str(skills.resolve()), str((tmp_path / "missing").resolve())]
    assert fake.requests == [("skills/extraRoots/set", {"extraRoots": roots}, 0)]

    kinds = "reasoning tool_call usage tool_result tool_call tool_result message terminal"
    assert [each.kind for each in events] == kinds.split()
    reasoning, call, used, outcome, _, failure, said, terminal = events
    assert (reasoning.text, outcome.text, call.data["tool_call_id"]) == ("Plan.\n\nRun it.", "x" * 2000, "exec-1")
    assert call.text == 'commandExecution {"command": "echo hi", "cwd": "/work"}'
    assert (call.time.timestamp(), failure.data["success"], failure.data["error"]) == (1.0, False, "no such file")
    assert (used.data["input_tokens"], used.data["fresh_input_tokens"], used.data["reasoning_tokens"]) == (10, 7, 1)
    assert (said.text, terminal.text, terminal.data["session_id"], fake.closed) == ("done", "done", THREAD, 1)
    assert await collect(run) == events


async def test_skills_leave_the_workspace_as_it_was(world: Callable[..., FakeWorld], tmp_path: Path) -> None:
    world(answers("done"), answers("done"))
    skills = tmp_path / "skills"
    (skills / "reaching").mkdir(parents=True)
    (skills / "reaching" / "SKILL.md").write_text("new", encoding="utf-8")
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    kept = tmp_path / "work" / ".agents" / "skills"
    (kept / "reaching").mkdir(parents=True)
    (kept / "reaching" / "SKILL.md").write_text("old", encoding="utf-8")

    for work in (fresh, tmp_path / "work"):
        await (await CodexIntelligence().start(request(work, skill_directories=[skills]))).result()

    assert list(fresh.iterdir()) == []
    assert sorted(path.relative_to(kept) for path in kept.rglob("*")) == [Path("reaching"), Path("reaching/SKILL.md")]
    assert (kept / "reaching" / "SKILL.md").read_text(encoding="utf-8") == "old"


async def test_text_only_is_ephemeral_and_rejects_tool_events(world: Callable[..., FakeWorld]) -> None:
    fake = world(answers("done"), keeps_working)
    assert (await (await CodexIntelligence().start(request(text_only=True))).result()).text == "done"
    options = fake.thread_options[0]
    assert options["ephemeral"]
    assert options["sandbox"] == Sandbox.read_only
    config = options["config"]
    assert config["project_doc_max_bytes"] == 0
    assert config["web_search"] == "disabled"
    assert config["features"]["shell_tool"] is False
    assert not config["memories"]["use_memories"]
    run = await CodexIntelligence().start(request(text_only=True))
    assert "commandExecution" in ((await run.result()).error or "")


def test_text_only_rejects_external_inputs(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="fresh context"):
        request(tmp_path, text_only=True)
    with pytest.raises(ValueError, match="fresh context"):
        request(text_only=True, resume="previous")
    with pytest.raises(ValueError, match="fresh context"):
        request(text_only=True, mcp_servers={"notes": McpServer(command="notes")})


async def test_no_skill_directories_send_no_extra_roots(world: Callable[..., FakeWorld], tmp_path: Path) -> None:
    fake = world(answers("done"))

    await (await CodexIntelligence().start(request(tmp_path))).result()

    assert fake.requests == []


async def test_without_a_workspace_a_run_and_a_resume_each_work_in_a_temporary_folder_removed_after_the_result(
    world: Callable[..., FakeWorld], temporary: Path
) -> None:
    fake = world(answers("done"), answers("again"))
    rollout = temporary.parent / "rollout.jsonl"
    rollout.write_text('{"type": "session_meta"}\n', encoding="utf-8")
    fake.rollout = str(rollout)
    session = temporary.parent / "session"

    first = await (await CodexIntelligence().start(request(reasoning_effort=None))).result()
    resume = request(resume="earlier", session_directory=session, mcp_servers={"notes": McpServer(command="notes")})
    again = await (await CodexIntelligence().start(resume)).result()

    assert (first.text, again.text, again.session_id, fake.resumed) == ("done", "again", "earlier", ["earlier"])
    created, resumed = fake.thread_options
    assert Path(created["cwd"]).parent == Path(resumed["cwd"]).parent == temporary.resolve()
    assert created["config"]["projects"] == {created["cwd"]: {"trust_level": "trusted"}}
    assert resumed["config"]["mcp_servers"] == {"notes": {"command": "notes", "args": []}}
    assert "effort" not in fake.turns[0][1]
    assert (session / "earlier.jsonl").read_text(encoding="utf-8") == '{"type": "session_meta"}\n'
    assert fake.directories_existed == [True, True]
    assert list(temporary.iterdir()) == []


@pytest.mark.parametrize(
    ("image", "code"),
    [("notes.txt", "image-not-supported"), ("missing.png", "image-not-found"), (None, "codex-unavailable")],
    ids=["not-an-image", "missing-image", "codex-does-not-start"],
)
async def test_a_run_that_cannot_start_is_refused_by_name_and_leaves_no_folder(
    world: Callable[..., FakeWorld], temporary: Path, image: str | None, code: str
) -> None:
    fake = world()
    (temporary.parent / "notes.txt").write_text("not an image", encoding="utf-8")
    fake.start_failure = FileNotFoundError("codex")

    with pytest.raises(TwiceToldError) as failure:
        await CodexIntelligence().start(request(images=[temporary.parent / image] if image else []))

    assert (failure.value.code, bool(failure.value.remedy)) == (code, True)
    assert len(fake.configs) == (0 if image else 1)
    assert list(temporary.iterdir()) == []


@pytest.mark.parametrize(
    ("failure", "script", "error"),
    [
        (RuntimeError("no rollout found"), None, "RuntimeError: no rollout found"),
        (
            None,
            lambda turn: turn.emit(turn_completed("failed", "Unsupported value: 'none'")),
            "Unsupported value: 'none'",
        ),
    ],
    ids=["thread", "turn"],
)
async def test_a_failure_during_the_run_is_the_result_s_error_and_the_runtime_still_closes(
    world: Callable[..., FakeWorld], temporary: Path, failure: Exception | None, script: Script | None, error: str
) -> None:
    fake = world(*([script] if script else []))
    fake.thread_failure = failure

    run = await CodexIntelligence().start(request())
    result = await run.result()

    assert (result.error, result.cancelled, fake.closed) == (error, False, 1)
    assert (await collect(run))[-1].kind == "terminal"
    assert list(temporary.iterdir()) == []


@pytest.mark.parametrize("ends_on_steer", [False, True], ids=["lands-in-the-turn", "meets-the-end-of-the-turn"])
async def test_a_steer_lands_in_the_turn_in_flight_or_goes_on_in_a_turn_of_its_own(
    world: Callable[..., FakeWorld], ends_on_steer: bool
) -> None:
    def script(turn: FakeTurn) -> None:
        keeps_working(turn)
        turn.after_steer = [message("first" if ends_on_steer else "done KIWI"), turn_completed()]
        turn.ends_on_steer = ends_on_steer

    fake = world(script, answers("second"))

    run = await CodexIntelligence().start(request())
    await run.steer("End with KIWI.")
    result = await run.result()

    assert fake.steers == ["End with KIWI."]
    if ends_on_steer:
        assert [content for content, _ in fake.turns] == [[TextInput("Do the work.")], "End with KIWI."]
    assert result.text == ("second" if ends_on_steer else "done KIWI")
    with pytest.raises(TwiceToldError) as failure:
        await run.steer("Too late.")
    assert (failure.value.code, THREAD in failure.value.remedy) == ("agent-run-finished", True)


@pytest.mark.parametrize("stop", ["cancel", "timeout"])
async def test_a_cancel_or_a_timeout_interrupts_the_turn_keeps_the_session_and_removes_the_temporary_folder(
    world: Callable[..., FakeWorld], temporary: Path, stop: str
) -> None:
    fake = world(keeps_working)

    run = await CodexIntelligence().start(
        request().model_copy(update={"timeout_seconds": 0.05 if stop == "timeout" else 60})
    )
    if stop == "cancel":
        assert len(list(temporary.iterdir())) == 1
        await run.cancel()
    result = await run.result()

    assert (result.cancelled, result.session_id, fake.interrupts, fake.closed) == (stop == "cancel", THREAD, 1, 1)
    if stop == "cancel":
        assert result.error is None
    else:
        assert result.error is not None
        assert "0.05 seconds" in result.error
        assert THREAD in result.error
    assert (await collect(run))[-1].kind == "terminal"
    assert list(temporary.iterdir()) == []


async def test_an_output_schema_is_enforced_strictly_its_added_nulls_dropped_and_an_invalid_answer_sent_back(
    world: Callable[..., FakeWorld],
) -> None:
    fake = world(answers('{"score": 120, "note": null}'), answers('{"score": 90, "note": null}'))

    result = await (await CodexIntelligence().start(request(output_schema=SCHEMA))).result()

    assert (result.output, result.error) == ({"score": 90}, None)
    assert [options["output_schema"] for _, options in fake.turns] == [to_strict(SCHEMA)] * 2
    assert "does not match the schema" in fake.turns[1][0]


async def test_no_valid_answer_after_the_retries_is_the_result_s_error(world: Callable[..., FakeWorld]) -> None:
    fake = world(answers("not json"), answers("not json"), answers("[1]"))

    result = await (await CodexIntelligence().start(request(output_schema=SCHEMA))).result()

    assert (result.output, len(fake.turns)) == (None, 3)
    assert result.error == "No valid submission after 2 retries: the final message is not a JSON object"


NESTED: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kept": {"type": "string"},
        "items": {"type": "array", "items": {"$ref": "#/$defs/entry"}},
        "either": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    },
    "required": ["kept"],
    "$defs": {
        "entry": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "size": {"type": "integer"}},
            "required": ["name"],
        }
    },
}


def test_a_strict_schema_requires_every_property_nulls_the_optional_ones_and_the_answer_loses_those_nulls() -> None:
    strict = to_strict(NESTED)
    answer = {"kept": None, "items": [{"name": "a", "size": None}], "either": None, "extra": None}

    assert (strict["required"], strict["additionalProperties"]) == (["kept", "items", "either"], False)
    assert strict["properties"]["kept"] == {"type": "string"}
    assert strict["properties"]["items"]["anyOf"][1] == {"type": "null"}
    assert strict["properties"]["either"] == NESTED["properties"]["either"]
    assert strict["$defs"]["entry"]["required"] == ["name", "size"]
    assert strict["$defs"]["entry"]["properties"]["size"] == {"anyOf": [{"type": "integer"}, {"type": "null"}]}
    assert without_added_nulls(answer, NESTED, NESTED) == {"kept": None, "items": [{"name": "a"}], "extra": None}


@pytest.mark.parametrize(
    ("account", "code"),
    [
        (GetAccountResponse(requires_openai_auth=False), None),
        (RuntimeError("bad config"), "codex-unavailable"),
        (GetAccountResponse(requires_openai_auth=True), "codex-not-signed-in"),
    ],
)
async def test_preflight_names_a_runtime_that_does_not_start_and_a_missing_sign_in(
    world: Callable[..., FakeWorld], account: GetAccountResponse | Exception, code: str | None
) -> None:
    fake = world()
    fake.account = account

    if code is None:
        CodexIntelligence().preflight()
    else:
        with pytest.raises(TwiceToldError) as failure:
            CodexIntelligence().preflight()
        assert failure.value.code == code
    assert fake.configs[0] is not None
    assert "analytics.enabled=false" in fake.configs[0].config_overrides
