"""Drive transfers for the commitment-only workflow."""

import json
import subprocess
from pathlib import Path

import pytest

from examples.google_docs_demo import storage
from examples.google_docs_demo.google import Google, UploadRequired
from examples.google_docs_demo.policy import digest
from examples.google_docs_demo.records import save


def test_restore_rechecks_live_content_and_local_bytes(tmp_path, monkeypatch):
    g = Google()
    s = dict(version="v", run="one", signers=["Ari"])
    rel = "v-one/plan.json"
    local = tmp_path / "files" / rel
    data = b'{"demo":true}'
    save(local, data)
    meta = dict(id="abc", url="url")
    save(tmp_path / "manifest.json", {rel: dict(**meta, sha256=digest(data))})
    monkeypatch.setattr(g, "inventory", lambda folder: {"v-one--plan.json": meta})
    reads = []

    def download(item):
        reads.append(item)
        return data

    remote = dict(id="abc", shared=False, trashed=False, sha256_checksum=digest(data))
    monkeypatch.setattr(g, "download", download)
    monkeypatch.setattr(g, "call", lambda *a, **kw: remote)

    def restore():
        storage.restore(g, "folder", tmp_path, s, "pre", tmp_path / "restored")

    restore()
    restore()
    assert reads == [meta]
    assert (tmp_path / "restored" / rel).read_bytes() == data
    remote["sha256_checksum"] = digest(b"modified")
    with pytest.raises(ValueError, match="changed"):
        restore()
    remote["sha256_checksum"] = None
    restore()
    assert reads == [meta, meta]
    local.write_bytes(b"modified")
    with pytest.raises(ValueError, match="changed"):
        restore()
    local.write_bytes(data)
    remote["id"] = "other"
    with pytest.raises(ValueError, match="Wrong"):
        restore()


@pytest.mark.parametrize("nested", [True, False])
def test_handoff_only_missing(tmp_path, monkeypatch, nested):
    g = Google()
    monkeypatch.delenv("CODEX_THREAD_ID", raising=False)
    if not nested:
        monkeypatch.setenv("CODEX_THREAD_ID", "active")
    files = {"first.json": b"{}", "second.json": b"[]"}
    current = {"first.json": {"id": "done"}}
    monkeypatch.setattr(g, "inventory", lambda folder: current)
    calls = []

    def denied(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, stderr="MCP tool call requires approval")

    monkeypatch.setattr(subprocess, "run", denied)
    with pytest.raises(UploadRequired, match="requests.jsonl"):
        storage.deliver(
            g,
            "folder",
            tmp_path,
            {"signers": ["Ari"]},
            files if nested else {"second.json": b"[]"},
            current,
        )
    assert len(calls) == int(nested)
    (batch,) = tmp_path.glob("upload-*")
    assert batch.stat().st_mode & 0o077 == 0
    request = json.loads((batch / "requests.jsonl").read_text())
    assert request["parent_folder_id"] == "folder"
    assert request["file_name"] == "second.json"
    assert Path(request["file_uri"]).read_bytes() == b"[]"
    assert not (batch / "first.json").exists()
    with pytest.raises(ValueError):
        g.request_upload(tmp_path, "folder", {"../unsafe.json": b""})
