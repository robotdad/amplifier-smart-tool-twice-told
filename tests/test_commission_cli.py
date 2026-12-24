import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from typer.testing import CliRunner

from twice_told import lib
from twice_told.cli import app


def test_capability_cli_passes_validated_request_and_prints_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assignment = lib.PitchRequest(text="A caf\u00e9 for former spies.")
    brief = tmp_path / "brief.json"
    brief.write_text(assignment.model_dump_json(), encoding="utf-8-sig")
    directory = tmp_path / "result"
    command = AsyncMock(return_value={"status": "paused"})
    monkeypatch.setattr(lib, "pitch", command)
    result = CliRunner().invoke(
        app,
        [
            "pitch",
            "--request",
            str(brief),
            "--directory",
            str(directory),
            "--agent-provider",
            "codex",
            "--model",
            "chosen",
            "--reasoning-effort",
            "medium",
        ],
    )
    assert result.exit_code == 0, result.output
    command.assert_awaited_once_with(
        request=assignment, directory=directory, agent_provider="codex", model="chosen", reasoning_effort="medium"
    )
    assert json.loads(result.stdout) == {"status": "paused"}


@pytest.mark.parametrize(
    "payload",
    [b"{}", b"{", b"\xff", b'{"text": "Story", "direction": "forbidden"}'],
)
def test_bad_request_reports_a_usage_error_before_creating_work(tmp_path: Path, payload: bytes) -> None:
    brief = tmp_path / "brief.json"
    brief.write_bytes(payload)
    directory = tmp_path / "result"
    result = CliRunner().invoke(app, ["cold-read", "--request", str(brief), "--directory", str(directory)])
    assert result.exit_code == 2
    assert "cold-read --help" in result.stderr
    assert not directory.exists()
