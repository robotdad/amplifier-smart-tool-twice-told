from collections.abc import Mapping
import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from typer.testing import CliRunner

from twice_told import lib
from twice_told.capabilities.commission.commission import digest
from twice_told.cli import app


def _handoff(text: str, origin: str, report: Mapping[str, object]) -> dict[str, object]:
    return {
        "revision": digest(text),
        "origin": origin,
        "perspective": "test",
        "material_seen": ["manuscript"],
        "report": report,
    }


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


def test_cold_read_accepts_text_file_without_request_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    draft = tmp_path / "draft.md"
    draft.write_text("Title\n\nAudience prose.", encoding="utf-8")
    directory = tmp_path / "read-1"
    command = AsyncMock(return_value={"status": "complete"})
    monkeypatch.setattr(lib, "cold_read", command)
    result = CliRunner().invoke(app, ["cold-read", "--text-file", str(draft), "--directory", str(directory)])
    assert result.exit_code == 0, result.output
    command.assert_awaited_once()
    assert command.await_args is not None
    assert command.await_args.kwargs["request"] == lib.ColdReadRequest(text="Title\n\nAudience prose.")


def test_revisit_hydrates_text_and_reading_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    earlier_text = "Title\n\nFirst draft."
    revised_text = "Title\n\nRevised draft."
    reading_report = {
        "retelling": "Summary.",
        "experience": "Quiet.",
        "preserve": "Opening.",
        "blocking_issues": [],
    }
    earlier_md = tmp_path / "draft1.md"
    revised_md = tmp_path / "draft2.md"
    earlier_read = tmp_path / "read1.json"
    revised_read = tmp_path / "read2.json"
    earlier_md.write_text(earlier_text, encoding="utf-8")
    revised_md.write_text(revised_text, encoding="utf-8")
    earlier_read.write_text(json.dumps(_handoff(earlier_text, "cold-read", reading_report)), encoding="utf-8")
    revised_read.write_text(json.dumps(_handoff(revised_text, "cold-read", reading_report)), encoding="utf-8")
    directory = tmp_path / "revisit-1"
    command = AsyncMock(return_value={"status": "complete"})
    monkeypatch.setattr(lib, "revisit", command)
    result = CliRunner().invoke(
        app,
        [
            "revisit",
            "--text-file",
            str(revised_md),
            "--reading-file",
            str(revised_read),
            "--earlier-text-file",
            str(earlier_md),
            "--earlier-reading-file",
            str(earlier_read),
            "--direction",
            "Tighten the ending.",
            "--directory",
            str(directory),
        ],
    )
    assert result.exit_code == 0, result.output
    command.assert_awaited_once()
    assert command.await_args is not None
    req = command.await_args.kwargs["request"]
    assert isinstance(req, lib.RevisitRequest)
    assert req.text == revised_text
    assert req.earlier.text == earlier_text
    assert req.direction == "Tighten the ending."


def test_range_check_accepts_repeated_text_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s1 = tmp_path / "s1.md"
    s2 = tmp_path / "s2.md"
    s1.write_text("Story one.", encoding="utf-8")
    s2.write_text("Story two.", encoding="utf-8")
    directory = tmp_path / "range-1"
    command = AsyncMock(return_value={"status": "complete"})
    monkeypatch.setattr(lib, "range_check", command)
    result = CliRunner().invoke(
        app,
        ["range-check", "--text-file", str(s1), "--text-file", str(s2), "--directory", str(directory)],
    )
    assert result.exit_code == 0, result.output
    command.assert_awaited_once()
    assert command.await_args is not None
    assert command.await_args.kwargs["request"] == lib.RangeCheckRequest(texts=["Story one.", "Story two."])


def test_file_flags_overlay_request_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = tmp_path / "base.json"
    base.write_text(json.dumps({"direction": "Keep it spare."}), encoding="utf-8")
    premise = tmp_path / "premise.txt"
    premise.write_text("Someone opens their door.", encoding="utf-8")
    directory = tmp_path / "dev-1"
    command = AsyncMock(return_value={"status": "complete"})
    monkeypatch.setattr(lib, "develop", command)
    result = CliRunner().invoke(
        app,
        [
            "develop",
            "--request",
            str(base),
            "--text-file",
            str(premise),
            "--length",
            "1000",
            "--directory",
            str(directory),
        ],
    )
    assert result.exit_code == 0, result.output
    command.assert_awaited_once()
    assert command.await_args is not None
    assert command.await_args.kwargs["request"] == lib.DevelopRequest(
        text="Someone opens their door.", direction="Keep it spare.", length=1000
    )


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
