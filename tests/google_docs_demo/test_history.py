"""Reopen the private journal offline. Replaying events must never replay actions."""

import json
import subprocess
import sys
from datetime import UTC, datetime

import pytest

from examples.google_docs_demo import history, records


def entries(app):
    return [json.loads(line) for line in (app.work / "history.jsonl").read_bytes().splitlines()]


def test_replay_without_keys_or_google(ready):
    app = ready
    result = app.check()
    assert result["ready"]
    path = app.work / "history.jsonl"
    rows = entries(app)
    assert any(r["event"] == "Doc readback" for r in rows)
    alex = [
        r
        for r in rows
        if r["event"] == "signed" and r["actor"] == "alex" and r["run"] == app.snapshot["run"]
    ]
    assert alex and all(datetime.fromisoformat(r["at"]).tzinfo == UTC for r in alex)
    for event in alex:
        assert event["record"] == records.load_json(app.work / "files" / event["path"])
        assert event["signed_at"] == result["signed_at"]["alex"][event["promise"]]["pre"]
    assert not path.stat().st_mode & 0o077
    original = path.read_bytes()
    for key in (app.work / "keys").glob("*.key"):
        assert json.loads(key.read_bytes())["private_key"].encode() not in original
    assert not any("history" in name for name in app.google.files)
    (app.work / "keys").rename(app.work / "offline")
    args = [sys.executable, "-m", "examples.google_docs_demo", "history", "--work", str(app.work)]
    summary = [json.loads(line) for line in subprocess.check_output(args).splitlines()]
    assert len(summary) == len(rows) and summary[-1]["ready"]
    event = json.loads(subprocess.check_output([*args, "--event", str(len(rows))]))
    assert event["result"] == result
    assert original == path.read_bytes() and not (app.work / "runs").exists()


def test_archived_check_and_failed_call_have_distinct_history(ready):
    app = ready
    old = app.snapshot
    app.launch(stop=True)
    new = app.restart_review("john", "Check stop again")
    assert not app.check(run=old["run"])["ready"]
    event = entries(app)[-1]
    assert event["run"] == old["run"] != new["run"] and event["operation"] == "check"
    with pytest.raises(ValueError):
        app.respond("alex", {})
    start, end = entries(app)[-2:]
    assert start["call"] == end["call"] and end["event"] == "error"
    assert end["run"] == new["run"] and start["inputs"]["actor"] == "alex"


def test_journal_rejects_redirect_and_interrupted_tail(tmp_path):
    path = tmp_path / "history.jsonl"
    target = tmp_path / "other"
    records.save(target, b"untouched")
    path.symlink_to(target)
    with pytest.raises(OSError):
        history.append(tmp_path, "test")
    assert target.read_bytes() == b"untouched"
    path.unlink()
    records.save(path, b'{"event":')
    path.chmod(0o600)
    with pytest.raises(ValueError, match="Incomplete"):
        history.append(tmp_path, "test")
    with pytest.raises(ValueError, match="Incomplete"):
        history.replay(tmp_path)
