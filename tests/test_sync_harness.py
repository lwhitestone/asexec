"""Selection must be explicit even when both clients are installed."""

import os
import subprocess
from pathlib import Path

import pytest

from examples.google_docs_demo import policy

SYNC = Path(__file__).parents[1] / "tests/google_docs_demo/team_sync"


@pytest.mark.parametrize("mode", [["IMPORT"], ["SETUP"], ["PRACTICE"], ["MCP", "--handoffs"]])
@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--harness", "auto"],
        ["--harness", ""],
        ["--harness", "codex", "--harness", "claude"],
        ["--harness", "codex", "--harness=claude"],
    ],
)
def test_no_implicit_harness(tmp_path, mode, args):
    result = subprocess.run(
        ["bash", SYNC / "run.sh", *mode, *args],
        env=dict(os.environ, HOME=str(tmp_path), ASEXEC_REVIEWER="claude", CODEX_THREAD_ID="test"),
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 2
    assert "--harness" in result.stderr
    assert not (tmp_path / ".asexec").exists()


@pytest.mark.parametrize("reviewer", [None, "", "auto"])
def test_no_implicit_reviewer(monkeypatch, reviewer):
    if reviewer is None:
        monkeypatch.delenv("ASEXEC_REVIEWER", raising=False)
    else:
        monkeypatch.setenv("ASEXEC_REVIEWER", reviewer)
    with pytest.raises(policy.RuleError, match="ASEXEC_REVIEWER"):
        policy.ask("test", {}, None)


@pytest.mark.parametrize("client", ["codex", "claude"])
def test_independent_import_uses_chosen_client(monkeypatch, tmp_path, client):
    pytest.importorskip("playwright.async_api")
    pytest.importorskip("mcp")
    monkeypatch.syspath_prepend(str(SYNC))
    from argparse import Namespace

    from import_check import Flow

    (tmp_path / "home").mkdir()
    (tmp_path / "home/agent.code").write_text("dummy-value")
    calls = []

    def invoke(command, **kw):
        if client == "codex":
            assert command[0] == "bash" and command[1].endswith("/scripts/practice.sh")
            assert kw["env"]["ASEXEC_HOME"] == str(tmp_path / "home")
            assert kw["env"]["ASEXEC_PORT"] == "7777"
            calls.append(command[2])
        else:
            assert kw["env"]["ASEXEC_TEST_ACCESS"] == "dummy-value"
            calls.append(command[0])
        assert "dummy-value" not in str(command)
        assert kw["input"].endswith("example plan")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", invoke)
    flow = Flow("http://127.0.0.1:7777", tmp_path, Namespace(harness=client), None)
    flow.agent_import("example plan")
    assert calls == [client]
