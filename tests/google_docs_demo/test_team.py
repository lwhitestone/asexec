"""Regression checks for authenticated access, register isolation and conditional commits."""

import hashlib
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("mcp")
import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from nacl.exceptions import CryptoError
from starlette.testclient import TestClient

from asexec import keys
from asexec.canonical import serialize_canonical
from examples.dashboard import board, storage, team
from examples.dashboard.access import Access
from examples.google_docs_demo import policy, reviews

ORIGIN = "https://asexec.example"
SOURCE = "C1 Only test a replica.\nC2 Check monitor logs."


def plan():
    return dict(
        kind="snapshot",
        operationId=uuid.uuid4().hex,
        title="Test",
        source=SOURCE,
        promises=[
            dict(text="Stay on replica", phase="approval", names=["Fake CEO"], clauses=["C1"]),
            dict(
                text="Check monitor logs",
                phase="before",
                names=["Fake CEO"],
                need="Log",
                clauses=["C2"],
            ),
        ],
    )


def init(path):
    path.mkdir(mode=0o700, exist_ok=True)
    data = dict(
        keys=[],
        runs=[],
        revision=0,
        jobs={},
        demoPeople=board.provision_fakes(path, board.demo_profiles({})),
    )
    storage.initialize(path, dict(provider="sqlite"), serialize_canonical(data))
    return team.Gateway(path, ORIGIN)


@pytest.fixture
def gateway(tmp_path):
    return init(tmp_path)


def test_storage_concurrency_and_confidentiality(tmp_path):
    plain = storage.SQLite(tmp_path)
    vault = storage.Encrypted(plain, os.urandom(32))
    vault.write(None, b"original")
    version, raw = vault.read()
    assert raw == b"original" and "original" not in plain.read()[1]
    with pytest.raises(storage.Conflict):
        vault.write(None, b"overwrite")

    def writer(i):
        try:
            vault.write(version, str(i).encode())
        except storage.Conflict:
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(writer, range(5))) == 1
    with pytest.raises(CryptoError):
        storage.Encrypted(plain, os.urandom(32)).read()


def test_anthropic_contract(tmp_path):
    credential = tmp_path / "secret"
    credential.write_text("test")
    credential.chmod(0o600)
    config = dict(access=credential, database="example")
    instance = storage.Anthropic(config)
    instance.client.close()
    head = {}

    def respond(req):
        assert req.headers["anthropic-version"] == "2026-10-21"
        assert req.headers["anthropic-beta"] == "agent-memory-2026-07-22"
        assert req.headers["x-api-key"] == "test"
        data = json.loads(req.content or b"{}")
        if req.url.path.endswith("memory_stores"):
            assert "name" in data
            return httpx.Response(200, json={"id": "memstore_test"})
        if req.url.path.endswith("/memories"):
            assert data["path"] == "/register.txt"
        else:
            assert req.url.path.endswith("memstore_test/memories/mem_test")
            if req.method == "GET":
                return httpx.Response(200, json=head)
            cond = data["precondition"]
            assert cond["type"] == "content_sha256"
            if cond["content_sha256"] != head["content_sha256"]:
                return httpx.Response(409)
        head.update(
            content=data["content"],
            id="mem_test",
            content_sha256=hashlib.sha256(data["content"].encode()).hexdigest(),
        )
        return httpx.Response(200, json=head)

    instance.client = httpx.Client(
        base_url="https://api.anthropic.com/v1/memory_stores/",
        transport=httpx.MockTransport(respond),
        headers=instance.client.headers,
    )
    store = storage.Encrypted(instance, os.urandom(32))
    store.write(None, b"initial")
    v, data = store.read()
    assert data == b"initial"
    store.write(v, b"next")
    with pytest.raises(storage.Conflict):
        store.write(v, b"other")
    assert store.read()[1] == b"next"
    assert "next" not in head["content"]


def run_team(monkeypatch, root, *args):
    monkeypatch.setattr("sys.argv", ["team", "--workspace", str(root), *map(str, args)])
    team.main()


def test_checkpoints_stay_small_and_old_ones_still_open(tmp_path):
    """Long histories repeat whole promises far apart. Backups must not outgrow the limit."""
    import base64
    import gzip

    from nacl.secret import SecretBox
    from nacl.utils import random

    key = tmp_path / "storage.key"
    key.write_text(random(32).hex())
    key.chmod(0o600)
    event = random(40_000).hex()
    raw = json.dumps(dict(revision=7, events=[event] * 30)).encode()
    storage.SQLite(tmp_path).write(None, raw)
    saved = storage.checkpoint(tmp_path, dict(provider="claude", database="d" * 32))
    assert storage.open_checkpoint(saved, key) == raw
    old = base64.b64encode(
        SecretBox(bytes.fromhex(key.read_text())).encrypt(gzip.compress(raw))
    ).decode()
    assert len(old) > storage.CHECKPOINT_LIMIT
    assert storage.open_checkpoint(dict(saved, value=old), key) == raw


def test_subscription_checkpoint_and_restore(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    root, out = tmp_path / "live", tmp_path / "checkpoint.json"
    run_team(monkeypatch, root, "init", "--provider", "anthropic", "--practice")
    assert json.loads((root / "storage.json").read_text())["provider"] == "claude"
    gateway = team.Gateway(root, ORIGIN)
    gateway.board.execute(plan(), "Fake CEO")
    run_team(monkeypatch, root, "checkpoint", "--out", out)
    assert SOURCE.split("\n")[0] not in out.read_text()
    run_team(monkeypatch, root, "verify-checkpoint", out)

    # The Artifact tool saves the document inside an envelope.
    envelope = dict(notice="Data", id="x", data=json.loads(out.read_text()), version=1)
    out.write_text(json.dumps(envelope) + "\n")
    run_team(monkeypatch, root, "verify-checkpoint", out)

    copy = tmp_path / "copy"
    run_team(monkeypatch, copy, "restore", out, "--key", root / "storage.key")
    assert storage.SQLite(copy).read()[1] == storage.SQLite(root).read()[1]
    with pytest.raises(policy.RuleError, match="fresh"):
        run_team(monkeypatch, copy, "restore", out, "--key", root / "storage.key")

    gateway.board.execute(dict(plan(), title="Second"), "Fake CEO")
    with pytest.raises(policy.RuleError, match="differs"):
        run_team(monkeypatch, root, "verify-checkpoint", out)
    document = json.loads(out.read_text())["data"]
    document["value"] = "A" * 8 + document["value"][8:]
    with pytest.raises(CryptoError):
        storage.open_checkpoint(document, root / "storage.key")
    monkeypatch.setattr(storage, "CHECKPOINT_LIMIT", 10)
    with pytest.raises(policy.RuleError, match="too large"):
        run_team(monkeypatch, root, "checkpoint", "--out", out)


def test_api_key_is_never_silently_ignored(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    with pytest.raises(policy.RuleError, match="--access"):
        run_team(monkeypatch, tmp_path / "live", "init", "--provider", "anthropic")


def test_access_isolation_and_expiration(gateway, tmp_path, monkeypatch):
    auth = gateway.access
    account, token = auth.grant("Team agent", days=1)
    assert auth.verify(token).account == account
    assert init(tmp_path / "other").access.verify(token) is None
    assert token.encode() not in auth.path.read_bytes()
    session = auth.login(token)
    assert auth.verify(session, cookie=True)
    assert not auth.verify(session)
    assert not auth.verify(token, cookie=True)
    auth.logout(session)
    assert auth.verify(session, cookie=True) is None
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 86401)
    assert auth.verify(token) is None


def test_oauth_access_token(tmp_path):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    path = tmp_path / "verification.pem"
    path.write_bytes(
        key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    issuer = "https://id.example/"
    access = Access(tmp_path, ORIGIN, issuer, path)
    account, _ = access.grant("Agent", issuer=issuer, subject="team", client="bot")
    now = int(time.time())
    claims = dict(
        exp=now + 300,
        iat=now,
        sub="team",
        client_id="bot",
        iss=issuer,
        aud=ORIGIN + "/mcp",
        jti="sample",
    )

    def token(typ="at+jwt", **fields):
        return jwt.encode(claims | fields, key, algorithm="RS256", headers={"typ": typ})

    assert access.verify(token()).account == account
    init(tmp_path)
    app = team.Gateway(tmp_path, ORIGIN, issuer, path).app()
    with TestClient(app, base_url=ORIGIN) as c:
        response = c.post("/mcp", json={})
        assert response.status_code == 401
        assert "resource_metadata" in response.headers["www-authenticate"]
        meta = c.get("/.well-known/oauth-protected-resource/mcp").json()
        assert meta == dict(resource=ORIGIN + "/mcp", authorization_servers=[issuer])
        auth = {
            "Authorization": "Bearer " + token(),
            "Accept": "application/json, text/event-stream",
        }
        assert c.post(
            "/mcp", headers=auth, json=dict(jsonrpc="2.0", method="tools/list", id=1)
        ).json()["result"]["tools"]
        assert (
            c.post(
                "/mcp", headers=auth | {"Authorization": "Bearer " + token(aud=ORIGIN)}, json={}
            ).status_code
            == 401
        )
    for bad in [
        token(aud=ORIGIN),
        token(iss="https://other.example/"),
        token(sub="other"),
        token(client_id="other"),
        token(exp=now - 1),
        token(typ="JWT"),
    ]:
        assert access.verify(bad) is None
    access.revoke(account)
    assert access.verify(token()) is None


def test_browser_and_agent_http(gateway):
    account, token = gateway.access.grant("Team Agent")
    auth = {"Authorization": "Bearer " + token}
    browser = {"origin": ORIGIN, "X-AsExec": "dashboard"}
    with TestClient(gateway.app(), base_url=ORIGIN) as c:
        assert "access code" in c.get("/").text
        assert c.get("/board").status_code == 401
        assert c.get("/status").status_code == 401
        assert c.post("/mcp", json={}).status_code == 401
        assert c.post("/login", headers=browser, data={"token": token}).status_code == 200
        assert c.get("/board").json()["authenticatedName"] == "Team Agent"
        assert c.get("/board", headers={"Host": "other.example"}).status_code == 403
        assert c.post("/board", json=plan()).status_code == 403
        assert (
            c.post(
                "/board", headers=browser | {"origin": "https://other.example"}, json=plan()
            ).status_code
            == 403
        )
        assert (
            c.post("/board", headers=browser, json=plan() | {"operator": "Other"}).status_code
            == 409
        )
        assert c.post("/board", headers=browser, json=plan()).status_code == 200
        assert c.post("/mcp", json={}).status_code == 401
        assert c.post("/mcp", headers=auth, content=b" " * 180001).status_code == 413
        headers = auth | {"Accept": "application/json, text/event-stream"}
        rpc = dict(
            jsonrpc="2.0",
            id=2,
            method="tools/call",
            params=dict(name="list_experiments", arguments={}),
        )
        result = c.post("/mcp", headers=headers, json=rpc).json()["result"]
        assert not result.get("isError"), result
        assert result["structuredContent"]["experiments"][0]["title"] == "Test"
        gateway.access.revoke(account)
        assert c.post("/mcp", headers=headers, json=rpc).status_code == 401
        assert c.get("/board").status_code == 401
        assert [e["action"] for e in gateway.access.list(True)][-2:] == [
            "revoke",
            "invalid MCP credential",
        ]


DOC = "https://docs.google.com/document/d/test-document-1234567890/edit"


@pytest.fixture
def linked(tmp_path, monkeypatch):
    """A gateway following one Doc. Only Google and the model are replaced."""
    from test_board import model_response

    doc = dict(text="C1 Fake CEO signs.\nC2 Check alarm.\nC3 Report anomalies.", drafts=0)

    def read(_):
        if doc.get("offline"):
            raise OSError("no connection")
        return doc["text"]

    def model(prompt, job, schema):
        if schema is board.DashboardProposal:
            doc["drafts"] += 1
            if doc.get("model_down"):
                raise OSError("limit reached")
        return model_response(prompt, job, schema)

    monkeypatch.setattr(board, "read_plan", read)
    monkeypatch.setattr(policy, "ask", model)
    gateway = init(tmp_path)
    gateway.docs = gateway.board.allowed_docs = frozenset([board.doc_id(DOC)])
    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])

    def add():
        action = dict(kind="addPlan", operationId=uuid.uuid4().hex, title="Linked", url=DOC)
        return gateway.change(person, action, "MCP")

    return gateway, person, doc, add


def test_promises_follow_the_doc(linked):
    gateway, person, doc, add = linked
    # Two experiments may share a Doc. Both must follow it.
    add(), add()
    runs = lambda: gateway.view(person)["runs"]  # noqa: E731
    check = gateway.watcher.check
    original, before = doc["text"], runs()
    check()
    assert runs() == before, "an unchanged Doc must leave no trace"
    # An undone edit pauses the signatures, then restores them without a new draft.
    doc["text"] += "\nC4 Typo"
    check()
    assert all(r["sourceChanged"] and r["version"] == 1 for r in runs())
    doc["text"] = original
    check()
    assert not any(r.get("sourceChanged") for r in runs()) and doc["drafts"] == 2
    assert [r["rows"] for r in runs()] == [r["rows"] for r in before]
    # Nothing is drafted while someone is still typing.
    for text in ("C4 Arch", "C4 Archive the log."):
        doc["text"] = original + "\n" + text
        check()
        assert doc["drafts"] == 2
    check()
    assert doc["drafts"] == 4
    for r in runs():
        assert r["version"] == 2 and r["sources"]["C4"] == "C4 Archive the log."
        assert all(p["promiseRequest"] for p in r["rows"]) and not r.get("sourceChanged")
        assert r["events"][-1]["actor"] == "AsExec"
        assert r["events"][-1]["identitySource"] == "automatic"
    gateway.change(
        person,
        dict(
            kind="archive",
            operationId="a",
            reason="Done",
            run=runs()[0]["id"],
            revision=runs()[0]["revision"],
        ),
        "MCP",
    )
    doc["text"] = original
    check(), check()
    assert [r["version"] for r in runs()] == [2, 3], "an archived experiment stays as it is"


def test_doc_failures_are_shown_and_retried(linked, monkeypatch):
    gateway, person, doc, add = linked
    add()
    run = lambda: gateway.view(person)["runs"][0]  # noqa: E731
    check = gateway.watcher.check
    doc["offline"] = True
    check()
    assert "Could not read the Google Doc" in run()["sourceStatus"]["error"]
    doc["offline"] = False
    check()
    assert not run()["sourceStatus"]
    doc.update(text=doc["text"] + "\nC4 New.", model_down=True)
    check(), check()
    assert "could not draft" in run()["sourceStatus"]["error"]
    assert run()["sourceChanged"] and run()["version"] == 1 and not run()["pre"]
    drafts = doc["drafts"]
    check()
    assert doc["drafts"] == drafts, "a failing model must not be called every 30 seconds"
    later = time.monotonic() + 601
    doc["model_down"] = False
    monkeypatch.setattr("examples.dashboard.background.time.monotonic", lambda: later)
    check()
    assert run()["version"] == 2 and not run()["sourceStatus"]


def test_slow_imports_survive_short_client_limits(linked, monkeypatch):
    from threading import Event

    gateway, person, doc, _ = linked
    release, ask = Event(), policy.ask

    def slow(prompt, job, schema):
        assert release.wait(20)
        return ask(prompt, job, schema)

    monkeypatch.setattr(policy, "ask", slow)
    monkeypatch.setattr(team, "ANSWER_SECONDS", 0.05)
    action = dict(kind="addPlan", operationId="slow", title="Long", url=DOC)
    call = lambda: gateway.tool(person, "create_experiment", dict(action=dict(action)))  # noqa: E731
    for _ in range(3):
        reply = call()
        assert reply["drafting"] and not reply["saved"]
    with pytest.raises(ValueError, match="already used"):
        gateway.tool(person, "create_experiment", dict(action=action | dict(title="Other")))
    browser = dict(action, operationId="browser")
    job = gateway.dashboard(person, browser)["job"]
    assert gateway.dashboard(person, browser)["job"] == job, "a resent save joins the first"
    assert gateway.job(person, job) == {"done": False}
    other = gateway.access.verify(gateway.access.grant("Fake CTO")[1])
    with pytest.raises(policy.RuleError):
        gateway.job(other, job)
    release.set()
    deadline = time.monotonic() + 20
    while not (reply := call())["saved"] or not gateway.job(person, job)["done"]:
        assert time.monotonic() < deadline
    assert len(gateway.view(person)["runs"]) == 2 and doc["drafts"] == 2
    assert gateway.job(person, job)["run"] != reply["run"]


def test_equal_permissions_and_idempotency(gateway):
    def enroll(name):
        return gateway.access.verify(gateway.access.grant(name)[1])

    first = enroll("Agent A")
    second = enroll("Agent B")
    data = plan()
    run = gateway.change(first, data, "MCP")
    assert gateway.change(first, data, "MCP") == run
    with pytest.raises(policy.RuleError, match="already used"):
        gateway.change(first, data | {"title": "Changed"}, "MCP")
    action = dict(kind="comment", id="P1", run=run, revision=2, note="Reviewed", operationId="post")
    gateway.change(second, action, "MCP")
    with pytest.raises(policy.RuleError, match="changed register"):
        gateway.change(first, action, "MCP")
    assert len(gateway.view(first)["runs"]) == 1
    r = gateway.view(first)["runs"][0]
    assert r["events"][-1]["actor"] == second.name
    assert r["events"][-1]["account"] == second.account
    assert r["events"][-1]["identitySource"] == "authenticated"
    with pytest.raises(policy.RuleError, match="own identity"):
        gateway.change(first, action | {"operator": second.name}, "MCP")
    with pytest.raises(policy.RuleError, match="authorize"):
        gateway.change(
            first,
            dict(
                kind="addPlan",
                operationId="doc",
                url="https://docs.google.com/document/d/test-document-1234567890/edit",
            ),
            "MCP",
        )


def test_snapshot_signature_workflow(gateway, monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail("Unexpected document or model call")

    monkeypatch.setattr(board, "read_plan", denied)
    monkeypatch.setattr(board.plans, "publish", denied)
    monkeypatch.setattr(policy, "ask", denied)
    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])
    run = gateway.change(person, plan(), "MCP")

    def view():
        return gateway.view(person)["runs"][0]

    def do(kind, **args):
        gateway.change(
            person,
            dict(
                kind=kind,
                operationId=uuid.uuid4().hex,
                run=run,
                revision=view()["revision"],
                **args,
            ),
            "MCP",
        )

    def approve(index, kind):
        p = view()["rows"][index]
        payload = p["signers"][0]["packets"][kind]
        do("decide", fakeChoice=dict(id=p["id"], kind=kind, payload=payload, decision="approve"))

    approve(0, "promise")
    approve(1, "promise")
    do(
        "report",
        phase="before",
        accept=True,
        entries=[dict(id="P2", note="Monitor log 42 tested the stop signal.", outcome="fulfilled")],
    )
    approve(1, "evidence")
    assert view()["pre"] and not view()["post"]
    do("beginPost", finished=board.timestamp(), reference="Simulated run 1")
    assert view()["post"]
    assert len([e for e in view()["events"] if e["kind"] == "decision"]) == 3
    assert set(team.ACTIONS) == set().union(*(x[0] for x in team.TOOLS.values()))


@pytest.mark.parametrize("key", [None, "test"])
def test_claude_review_contract(monkeypatch, key):
    import subprocess

    # Bare mode ignores a subscription login, so it is only right with an API key.
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    if key:
        monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    monkeypatch.setenv("ASEXEC_REVIEWER", "claude")

    def cli(command, **kw):
        assert command[0] == "claude" and "--strict-mcp-config" in command
        assert ("--bare" in command, "--safe-mode" in command) == (bool(key), not key)
        assert command[command.index("--tools") + 1] == ""
        assert kw["input"].startswith("Review")
        return subprocess.CompletedProcess(
            command, 0, stdout=json.dumps({"structured_output": {"missing": []}})
        )

    monkeypatch.setattr(subprocess, "run", cli)
    assert not policy.ask("Review", {}, reviews.EvidenceReview).missing


def test_real_signer_and_independent_agent(tmp_path):
    from asexec import keys
    from examples.dashboard.sign import sign

    root = tmp_path / "real"
    root.mkdir(mode=0o700)
    storage.initialize(
        root,
        dict(provider="sqlite"),
        serialize_canonical(dict(keys=[], runs=[], revision=0, jobs={}, demoPeople=[])),
    )
    gateway = team.Gateway(root, ORIGIN)
    a = gateway.access.verify(gateway.access.grant("Kai")[1])
    b = gateway.access.verify(gateway.access.grant("Independent agent")[1])
    assert not gateway.view(a)["demoPeople"]
    private = tmp_path / "person"
    keyid = keys.save(keys.generate()[0], str(private))
    pub = json.loads((tmp_path / "person.pub").read_text())

    def act(person, kind, **kw):
        return gateway.change(person, dict(kind=kind, operationId=uuid.uuid4().hex, **kw), "MCP")

    profile = dict(name="Kai", title="Lead, Reviewer")
    act(a, "upload", file=pub, revision=0, **profile)
    act(b, "approveKey", keyid=keyid, confirmedId=keyid, revision=1, **profile)
    source = "  C1 Limit test to one replica.\n"
    rid = act(
        b,
        "snapshot",
        title="One",
        source=source,
        promises=[dict(text="Test one replica.", phase="approval", names=["Kai"], clauses=["C1"])],
    )

    def run():
        return gateway.view(a)["runs"][0]

    assert run()["sourceText"] == source
    assert run()["revision"] == 2 and run()["events"][-1]["automatic"]
    payload = run()["rows"][0]["signers"][0]["packets"]["promise"]
    receipt = sign(payload, private, "approve")
    other = keys.generate()[0]
    wrong = keys.sign(other, board.message(payload, "approve", receipt["signedAt"])).hex()
    with pytest.raises(policy.RuleError):
        act(b, "decide", run=rid, revision=2, decisions=[receipt | dict(signature=wrong)])
    assert not run()["pre"]
    act(b, "decide", run=rid, revision=2, decisions=[receipt])
    assert run()["pre"]
    event = next(e for e in run()["events"] if e["kind"] == "decision")
    assert event["verifiedSigner"] == "Kai" and event["account"] == b.account
    assert "private_key" not in gateway.board.raw().decode()
    with pytest.raises(policy.RuleError):
        act(b, "decide", run=rid, revision=run()["revision"], decisions=[receipt])


def test_screens_coverage_and_signed_deletion(gateway):
    from typing import get_args

    from examples.dashboard.actions import SCHEMAS
    from examples.dashboard.screens import Screen

    assert set(SCHEMAS) == set(team.TOOLS)
    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])
    other = gateway.access.verify(gateway.access.grant("Fake CTO")[1])
    run = gateway.change(person, plan(), "MCP")

    def read(name, **options):
        return gateway.tool(person, "get_screen", dict(screen=name, run=run, **options))

    def do(kind, **kw):
        revision = gateway.view(person)["runs"][0]["revision"]
        gateway.change(
            person,
            dict(kind=kind, run=run, revision=revision, operationId=uuid.uuid4().hex, **kw),
            "MCP",
        )

    for name in get_args(Screen):
        assert read(name)["screen"] == name
    assert read("promises", sort="id", descending=True)["items"][0]["id"] == "P2"
    assert read("promises", query="replica", limit=1)["total"] == 1
    for name, cols in [
        ("experiments", "title stage signed read pre post"),
        ("people", "name title public_key profile"),
        ("promises", "id due promise promiseSignatures evidence outcome evidenceSignatures"),
    ]:
        for column in cols.split():
            assert read(name, sort=column)["items"]
    assert read("evidence")["items"][0]["source"]["C2"] == "C2 Check monitor logs."
    do("delete", id="P2", role="Fake CEO", reason="Duplicate")
    opts = dict(run=run, promise="P2", kind="delete", signer="Fake CEO", cover=True)
    delegated = gateway.tool(other, "get_signing_packet", opts)
    assert json.loads(delegated["payload"])["administratorFor"] == "Fake CEO"
    gateway.change(
        other,
        dict(
            kind="decide",
            run=run,
            revision=delegated["revision"],
            operationId="delete-approval",
            forSigner=delegated["forSigner"],
            fakeChoice=dict(
                id="P2", kind="delete", decision="approve", payload=delegated["payload"]
            ),
        ),
        "MCP",
    )
    assert read("changes")["items"][0]["id"] == "P2"
    assert read("promises")["total"] == 1
    do("archive", reason="Old run")
    assert read("archive")["total"] == 1 and not read("experiments")["total"]
    with pytest.raises(policy.RuleError, match="Restore"):
        do("comment", id="P1", note="Locked")
    do("restore", reason="Recheck")
    assert read("experiments")["total"] == 1


def test_evidence_removal_and_new_plan(gateway):
    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])
    run = gateway.change(person, plan(), "MCP")

    def state():
        return gateway.view(person)["runs"][0]

    def apply(kind, **fields):
        gateway.change(
            person,
            dict(
                kind=kind,
                operationId=uuid.uuid4().hex,
                run=run,
                revision=state()["revision"],
                **fields,
            ),
            "MCP",
        )

    def sign(index, kind):
        p = state()["rows"][index]
        choice = dict(
            id=p["id"], kind=kind, decision="approve", payload=p["signers"][0]["packets"][kind]
        )
        apply("decide", fakeChoice=choice)
        return choice

    sign(0, "promise")
    sign(1, "promise")
    apply(
        "report",
        phase="before",
        accept=True,
        entries=[dict(id="P2", outcome="fulfilled", note="Monitor log shows only replica 5.")],
    )
    old = sign(1, "evidence")
    assert state()["readyCheck"]
    apply("deleteEvidence", id="P2", reason="Wrong log")
    assert not state()["pre"] and not state()["readyCheck"] and state()["promisesSigned"]
    assert not state()["rows"][1].get("record")
    with pytest.raises(policy.RuleError):
        apply("decide", fakeChoice=old)
    apply("updatePlan", source=SOURCE + "\nC3 Check time.", reason="Add a clause")
    assert not state()["promisesSigned"] and state()["version"] == 2
    assert state()["events"][-2]["previousSource"] == SOURCE
    assert state()["events"][-1]["kind"] == "request"


def test_quickstart_and_tool_contracts(gateway):
    from pathlib import Path

    from examples.dashboard.actions import SCHEMAS

    doc = Path("examples/dashboard/TEAM.md").read_text()
    for name in team.READS | set(team.TOOLS):
        assert "`" + name + "`" in doc
    sample = json.loads(doc.split("```json\n", 1)[1].split("```", 1)[0])
    person = gateway.access.verify(gateway.access.grant("Planning agent")[1])
    assert gateway.tool(person, "create_experiment", sample)["saved"]
    from pydantic import TypeAdapter

    for tool, (kinds, _) in team.TOOLS.items():
        schema = TypeAdapter(SCHEMAS[tool]).json_schema()
        assert all('"' + kind + '"' in json.dumps(schema) for kind in kinds)
    assert not gateway.view(person)["runs"][0]["pre"]


def test_login_limits_and_discovery(gateway):
    account, code = gateway.access.grant("Agent")
    with TestClient(gateway.app(), base_url=ORIGIN) as c:
        h = {"Origin": ORIGIN}
        for _ in range(42):
            assert (
                c.post(
                    "/login", headers=h, data=dict(token=code), follow_redirects=False
                ).status_code
                == 303
            )
        assert c.get("/board").status_code == 200
        gateway.access.revoke(account)
        for _ in range(40):
            assert c.post("/login", headers=h, data=dict(token="wrong")).status_code == 401
        assert c.post("/login", headers=h, data=dict(token="wrong")).status_code == 429
    assert "wrong" not in json.dumps(gateway.access.list(True))


@pytest.mark.parametrize("channel", ["team browser", "MCP"])
def test_pasted_plan_drafts_promises(gateway, monkeypatch, channel):
    from pydantic import TypeAdapter
    from test_board import model_response

    from examples.dashboard.actions import SCHEMAS

    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])
    source = "C1 Fake CEO signs.\nC2 Check the alarm.\nC3 Report anomalies."
    monkeypatch.setattr(policy, "ask", model_response)

    def create(**action):
        action["operationId"] = uuid.uuid4().hex
        TypeAdapter(SCHEMAS["create_experiment"]).validate_python(action)
        return gateway.change(person, action, channel)

    rid = create(kind="addPlan", title="Pasted", source=source)
    run = board.lookup(gateway.view(person)["runs"], rid)
    assert run["rows"] and run["sourceText"] == source and run["sourceType"] == "snapshot"
    assert {c for p in run["rows"] for c in p["clauses"]} == {"C1", "C2", "C3"}

    # A plan saved without promises can be extracted later, once.
    rid = create(kind="snapshot", title="Later", source=source)
    create(kind="extract", run=rid, revision=1)
    run = board.lookup(gateway.view(person)["runs"], rid)
    assert run["rows"]
    with pytest.raises(policy.RuleError, match="Already extracted"):
        create(kind="extract", run=rid, revision=run["revision"])

    for bad in (dict(), dict(source=source, url="https://docs.google.com/document/d/x/edit")):
        with pytest.raises(policy.RuleError):
            create(kind="addPlan", title="Bad", **bad)
    with pytest.raises(policy.RuleError, match="link, not the plan text"):
        create(kind="snapshot", title="Bad", source="https://docs.google.com/document/d/x/edit")


def test_failed_import_gives_a_reason_and_saves_nothing(tmp_path, monkeypatch):
    import subprocess

    from test_board import LINK

    init(tmp_path)
    gateway = team.Gateway(tmp_path, "http://127.0.0.1:8788", any_doc=True)
    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])

    def fail(*args):
        raise error

    def add(**kw):
        gateway.change(
            person,
            dict(kind="addPlan", title="Test", operationId=uuid.uuid4().hex, **kw),
            "team browser",
        )

    monkeypatch.setattr(board, "read_plan", fail)
    error = FileNotFoundError("codex")
    with pytest.raises(policy.RuleError, match="Could not read the Google Doc.*Nothing was saved"):
        add(url=LINK)
    monkeypatch.setattr(policy, "ask", fail)
    error = subprocess.CalledProcessError(1, "claude")
    with pytest.raises(policy.RuleError, match="could not draft.*Nothing was saved"):
        add(source="C1 Test.")
    assert not gateway.view(person)["runs"]


def test_any_doc_is_limited_to_this_computer(tmp_path):
    init(tmp_path)
    gateway = team.Gateway(tmp_path, "http://127.0.0.1:8788", any_doc=True)
    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])
    assert gateway.view(person)["linkedDocsEnabled"]
    with pytest.raises(policy.RuleError, match="shared gateway"):
        team.Gateway(tmp_path, ORIGIN, any_doc=True)
    assert not team.Gateway(tmp_path, ORIGIN).view(person)["linkedDocsEnabled"]


def test_mcp_link_updates_the_browser_and_checks_authorization(tmp_path, monkeypatch):
    from pydantic import TypeAdapter
    from test_board import LINK, model_response

    from examples.dashboard.actions import SCHEMAS

    init(tmp_path)
    gateway = team.Gateway(tmp_path, ORIGIN, docs=[board.doc_id(LINK)])
    person = gateway.access.verify(gateway.access.grant("Fake CEO")[1])
    source = "C1 Fake CEO signs.\nC2 Check the alarm.\nC3 Report anomalies."
    monkeypatch.setattr(board, "read_plan", lambda doc: source)
    monkeypatch.setattr(policy, "ask", model_response)
    rid = gateway.change(
        person, dict(kind="addPlan", url=LINK, title="Test", operationId="first"), "team browser"
    )
    other = gateway.change(person, plan(), "team browser")
    source += "\nC4 Updated condition."

    def update(**action):
        TypeAdapter(SCHEMAS["manage_experiment"]).validate_python(action)
        return gateway.tool(person, "manage_experiment", dict(action=action))

    with pytest.raises(ValueError, match="authorize"):
        update(
            kind="updateSource",
            url=LINK.replace("test-document", "not-authorized"),
            operationId="bad",
        )
    result = update(kind="updateSource", url=LINK, operationId="refresh")
    assert result["saved"] and result["run"] == rid and result["title"] == "Test"
    runs = gateway.dashboard(person, None)["runs"]
    assert board.lookup(runs, rid)["sourceText"] == source
    assert board.lookup(runs, rid)["events"][-1]["channel"] == "MCP"
    saved = board.lookup(runs, other)
    assert saved["sourceText"] == SOURCE
    action = dict(
        kind="updatePlan",
        previousPlan=saved["plan"],
        source=SOURCE + "\nC3 New.",
        reason="Added clause",
    )
    assert update(**action, operationId="saved")["run"] == other
    with pytest.raises(ValueError, match="No open"):
        update(**action, operationId="stale")


LOCAL = "http://127.0.0.1:8787"


@pytest.fixture
def mine(tmp_path):
    """A practice gateway on this computer. Morgan is real and their key is in a private folder."""
    folder = tmp_path / "keys"
    folder.mkdir(mode=0o700)
    keys.save(keys.generate()[0], str(folder / "morgan.key"))
    public = json.loads((folder / "morgan.key.pub").read_text())
    init(tmp_path / "work")
    gateway = team.Gateway(tmp_path / "work", LOCAL, keys=folder)
    token = gateway.access.grant("Morgan")[1]
    person = gateway.access.verify(token)

    def act(kind, **extra):
        return gateway.change(person, dict(kind=kind, operationId=uuid.uuid4().hex, **extra), "MCP")

    act("upload", revision=0, name="Morgan", title="Lead", file=public, enroll=True)
    action = plan()
    action["promises"][0]["names"] = ["Morgan"]
    rid = gateway.change(person, action, "MCP")
    return gateway, person, token, rid, folder


def waiting(gateway, person, rid, pid, name):
    run = board.lookup(gateway.view(person)["runs"], rid)
    signer = next(s for s in board.lookup(run["rows"], pid)["signers"] if s["name"] == name)
    return run["revision"], signer


def test_your_key_signs_on_this_computer_only_for_your_click(mine, tmp_path):
    gateway, person, _, rid, folder = mine
    assert gateway.view(person)["localKey"]
    secret = json.loads((folder / "morgan.key").read_text())["private_key"]
    revision, signer = waiting(gateway, person, rid, "P1", "Morgan")
    payload = signer["packets"]["promise"]

    def action(**choice):
        choice = dict(kind="promise", id="P1", decision="approve", payload=payload) | choice
        return dict(
            kind="decide", operationId="sign", run=rid, revision=revision, localChoice=choice
        )

    # An agent signed in as the same person cannot use the key.
    with pytest.raises(policy.RuleError, match="Only you can sign"):
        gateway.change(person, action(), "MCP")
    with pytest.raises(Exception, match="Only you can sign"):
        gateway.tool(person, "submit_signature", dict(action=action()))
    # Neither can someone else, nor can a changed request be signed.
    other = gateway.access.verify(gateway.access.grant("Fake CEO")[1])
    assert not gateway.view(other)["localKey"]
    with pytest.raises(policy.RuleError, match="not on this computer"):
        gateway.change(other, action() | dict(operationId="other"), "team browser")
    changed = json.loads(payload)
    changed["promise"]["text"] = "Something else"
    changed = json.dumps(changed, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with pytest.raises(ValueError):
        gateway.change(
            person, action(payload=changed) | dict(operationId="changed"), "team browser"
        )
    assert waiting(gateway, person, rid, "P1", "Morgan")[1]["status"] != "approved"
    gateway.change(person, action(), "team browser")
    gateway.change(person, action(), "team browser")  # A repeated click changes nothing.
    assert waiting(gateway, person, rid, "P1", "Morgan")[1]["status"] == "approved"
    assert secret.encode() not in gateway.board.raw() and secret not in json.dumps(
        gateway.view(person)
    )
    # A key others can read is refused, and a shared gateway never holds keys.
    (folder / "morgan.key").chmod(0o644)
    assert not gateway.view(person)["localKey"]
    with pytest.raises(policy.RuleError, match="shared gateway"):
        team.Gateway(tmp_path / "work", ORIGIN, keys=folder)


def test_practice_can_switch_person_without_a_code(mine):
    gateway, person, token, rid, _ = mine
    gateway.access.grant("Real Colleague")
    browser = {"origin": LOCAL, "X-AsExec": "dashboard"}
    with TestClient(gateway.app(), base_url=LOCAL) as c:
        assert c.get("/switch").status_code == 401
        c.post("/login", headers=browser, data={"token": token})

        def now():
            return c.get("/board").json()["authenticatedName"]

        def switch(name, **extra):
            return c.post("/switch", headers=browser | extra, json={"name": name}).status_code

        names = c.get("/switch").json()["people"]
        assert names[0] == "Morgan" and "Fake CEO" in names and "Real Colleague" not in names
        assert switch("Real Colleague") == 409 and switch("Nobody") == 409
        assert switch("Fake CEO", origin="https://other.example") == 403
        assert now() == "Morgan"
        assert switch("Fake CEO") == 200 and now() == "Fake CEO"
        assert c.get("/switch").json()["people"][0] == "Morgan"
        assert switch("Fake CTO") == 200 and now() == "Fake CTO"
        assert switch("Morgan") == 200 and now() == "Morgan"
        notes = [e["message"] for e in json.loads(gateway.board.raw())["activity"]]
        assert "Switched from Morgan to Fake CEO" in notes
        assert "Switched from Fake CEO to Fake CTO · signed in as Morgan" in notes
        # Revoking the real account ends the browser session, whoever it acts as.
        switch("Fake CEO")
        gateway.access.revoke(person.account)
        assert c.get("/board").status_code == 401
    # Someone who entered a fake person's code cannot become a real one.
    with TestClient(gateway.app(), base_url=LOCAL) as c:
        c.post("/login", headers=browser, data={"token": gateway.access.grant("Fake CTO")[1]})
        assert "Morgan" not in c.get("/switch").json()["people"]
        assert c.post("/switch", headers=browser, json={"name": "Morgan"}).status_code == 409


def test_a_shared_gateway_has_no_switching(gateway):
    token = gateway.access.grant("Fake CEO")[1]
    browser = {"origin": ORIGIN, "X-AsExec": "dashboard"}
    with TestClient(gateway.app(), base_url=ORIGIN) as c:
        c.post("/login", headers=browser, data={"token": token})
        assert c.get("/switch").json() == {"people": []}
        c.post("/switch", headers=browser, json={"name": "Fake CTO"})
        assert c.get("/board").json()["authenticatedName"] == "Fake CEO"


def test_adding_a_person_makes_their_key_on_this_computer(mine):
    gateway, person, _, _, folder = mine

    def act(kind, **extra):
        action = dict(kind=kind, operationId=uuid.uuid4().hex, **extra)
        return gateway.tool(person, "manage_people", dict(action=action)), action

    def riley():
        people = gateway.view(person)["people"]
        return next(p for p in people if p["name"].startswith("Riley"))

    def current():
        return {k: riley()[k] for k in ("name", "title", "status", "revision", "keyid")}

    _, added = act("upload", revision=0, name="Riley O'Neil", title="Lead")
    first = riley()
    secrets = list(folder.glob("riley*.key"))
    assert first["status"] == "Approved" and len(secrets) == 1
    assert secrets[0].stat().st_mode & 0o777 == 0o600
    # A retry changes nothing and makes no second key.
    gateway.tool(person, "manage_people", dict(action=added))
    assert riley() == first and list(folder.glob("riley*.key")) == secrets
    # The person signs with no key file, and a new title or key needs no extra step.
    me = gateway.access.verify(gateway.access.grant("Riley O'Neil")[1])
    assert gateway.view(me)["localKey"]
    act("editPerson", **current() | dict(title="Run lead"))
    assert riley()["status"] == "Approved" and riley()["title"] == "Run lead"
    act("replaceKey", **current())
    assert riley()["status"] == "Approved" and riley()["keyid"] != first["keyid"]
    assert gateway.view(me)["localKey"]
    # A key made somewhere else still needs its ID checked.
    other = json.loads((folder / "morgan.key.pub").read_text())
    public = keys.generate()[1]
    other.update(public_key=public.hex(), keyid=keys.derive_keyid(public))
    act("replaceKey", **current() | dict(file=other))
    assert riley()["status"] == "Pending" and not gateway.view(me)["localKey"]
    raw = gateway.board.raw()
    for file in folder.glob("*.key"):
        assert json.loads(file.read_text())["private_key"].encode() not in raw
