"""Dashboard tests use real AsExec signing with isolated document and model boundaries."""

import json
from copy import deepcopy

import pytest

from asexec import keys
from examples.dashboard import board, sign
from examples.google_docs_demo import policy, reviews

LINK = "https://docs.google.com/document/d/test-document-1234567890/edit?tab=t.0"


def proposal(name):
    return dict(
        contact="unknown",
        summary="Review the duties.",
        issues=["Check the plan."],
        affected=[],
        covered_edits=[],
        promises=[
            dict(
                id=f"P{i}",
                commitment=f"{name} must {duty}.",
                title=duty.capitalize(),
                when="Before the run.",
                why="Someone could get hurt.",
                actors=[name],
                clauses=[f"C{i}"],
                evidence=need,
                applies=phase,
            )
            for i, (phase, duty, need) in enumerate(
                [
                    ("Approval", "approve the plan", "By approval"),
                    ("Before launch", "check the alarm", "Alarm log"),
                    ("After run", "report anomalies", "Run report"),
                ],
                1,
            )
        ],
    )


def model_response(prompt, job, schema):
    if schema is board.DashboardProposal:
        assert "busy person who has never seen the plan" in prompt
        name = "Fake CEO" if "Fake CEO" in str(job["plan"]) else "Morgan Tester"
        return schema.model_validate(proposal(name))
    if schema is board.Questions:
        # The reader must judge the wording alone.
        assert set(job) == {"promises"} and not any("clauses" in p for p in job["promises"])
        return schema(questions=["Which alarm?"])
    if schema is reviews.EvidenceReview:
        return reviews.EvidenceReview(missing=[])
    assert job["newcomer_questions"] == ["Which alarm?"]
    return board.DashboardRevision(
        unchanged=True,
        problem="",
        upsert=[],
        remove=[],
        issues=None,
        summary=None,
        contact=None,
        affected=None,
        covered_edits=None,
    )


class Case:
    def __init__(self, tmp_path, monkeypatch):
        self.app = board.Board(tmp_path / "work")
        self.key = tmp_path / "test.key"
        self.person = "Morgan Tester"
        self.actor = "operator"
        self.kid = keys.save(keys.generate()[0], str(self.key))
        self.pub = json.loads(self.key.with_suffix(".key.pub").read_text())
        self.doc = "C1 Morgan Tester signs.\nC2 Check alarm.\nC3 Report anomalies."
        monkeypatch.setattr(board, "read_plan", lambda doc: self.doc)
        monkeypatch.setattr(board.plans, "publish", lambda run, published: None)
        monkeypatch.setattr(policy, "ask", model_response)
        self.rid = self.app.execute(
            dict(kind="document", title="Isolated test", url=LINK, demo=False), self.actor
        )
        self.do("extract")

    @property
    def r(self):
        return self.app.view()["runs"][-1]

    def do(self, kind, **fields):
        self.app.execute(
            dict(kind=kind, run=self.rid, revision=self.r["revision"]) | fields, self.actor
        )

    def upload(self, revision=0):
        self.do("upload", name=self.person, title="Engineer", file=self.pub, revision=revision)

    def grant(self):
        self.app.execute(dict(kind="approveKey", keyid=self.kid), "administrator", admin=True)

    def ask(self, phase="promise"):
        """Requests go out with the change that makes them due. Only a decline needs another."""
        key = "promiseRequest" if phase == "promise" else "evidenceRequest"
        rows = [p for p in self.r["rows"] if phase == "promise" or p["phase"] == phase]
        declined = any(
            s["status"] == "rejected" if phase == "promise" else s["resultAt"] and not s["result"]
            for p in rows
            for s in p["signers"]
        )
        if rows and all(p.get(key) for p in rows) and not declined:
            return
        self.do("request", accept=True, phase=phase)

    def decision(self, id, kind="promise", choice="approve"):
        p = board.lookup(self.r["rows"], id)
        return sign.sign(p["signers"][0]["packets"][kind], self.key, choice)

    def approve(self):
        self.upload()
        self.grant()
        self.ask()
        self.do("decide", decisions=[self.decision(f"P{i}") for i in range(1, 4)])


@pytest.fixture
def case(tmp_path, monkeypatch):
    return Case(tmp_path, monkeypatch)


def test_team_and_receipts(case):
    t = case
    assert t.r["agentReview"]["passes"] == 3
    assert t.r["rows"][1]["summary"] == "Check the alarm"
    t.approve()
    assert t.r["promisesSigned"] and not t.r["pre"]
    for kind, args in [
        ("beginPost", dict(reference="Run 90")),
        ("simulate", dict(phase="before")),
        ("result", dict(id="P2", note="TBD", outcome="fulfilled")),
        ("result", dict(id="P3", note="Run 90", outcome="fulfilled")),
    ]:
        with pytest.raises(ValueError):
            t.do(kind, **args)
    t.do("result", id="P2", note="Alarm raised in 2s", outcome="fulfilled")
    t.ask("before")
    old = t.decision("P2", "evidence")
    t.do("decide", decisions=[old])
    assert t.r["pre"] and not t.r["post"]
    t.do("verifyPre")
    t.do("result", id="P2", note="Alarm raised in 3s", outcome="fulfilled", reason="Correct time")
    assert not t.r["pre"] and not t.r.get("readyCheck")
    t.ask("before")
    with pytest.raises(ValueError, match="Signature failed"):
        t.do("decide", decisions=[old])
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    t.do("verifyPre")
    with pytest.raises(ValueError):
        t.do("beginPost", reference="Run 90", finished="2000-01-01T00:00:00Z")
    t.do("beginPost", reference="Run 90", finished=board.timestamp())
    with pytest.raises(ValueError):
        t.do("delete", id="P2", role=t.person, reason="Do not delete")
    t.do("result", id="P3", note="Run 90 anomaly count 0", outcome="fulfilled")
    t.ask("post")
    t.do("decide", decisions=[t.decision("P3", "evidence")])
    t.do("verifyPost")
    assert t.r["post"] and not t.r["simulationComplete"] and not t.r["launchAllowed"]
    assert t.r["rows"][2]["signers"][0]["evidenceReceipt"]["receivedAt"]
    assert t.r["events"][-1]["post"]
    assert not any("private_key" in json.dumps(e) for e in t.r["events"])
    t.app.execute(dict(kind="revokeKey", keyid=t.kid), "admin", admin=True)
    assert not t.r["pre"] and not t.r["post"]
    t.kid = keys.save(keys.generate()[0], str(t.key), force=True)
    t.pub = json.loads(t.key.with_suffix(".key.pub").read_text())
    t.upload(1)
    t.grant()
    assert not t.r["pre"] and not t.r["post"]
    assert not any(s["packets"] for p in t.r["rows"] for s in p["signers"])
    with pytest.raises(ValueError, match="frozen"):
        t.do("request", accept=True, phase="promise")
    assert any(e.get("receipt") for e in t.r["events"])


def test_identity_forgery_and_replay(case):
    t = case
    t.upload()
    with pytest.raises(ValueError, match="administrator"):
        t.do("approveKey", keyid=t.kid)
    with pytest.raises(ValueError, match="approved signer"):
        t.ask()
    t.grant()
    t.ask()
    d = t.decision("P1")
    first_request = t.r["rows"][0]["promiseRequest"]
    for bad in [
        dict(signature="ab" * 64),
        dict(id="P2"),
        dict(name="Eve"),
        dict(decision="decline"),
        dict(signedAt="1999-01-01T00:00:00.000Z"),
    ]:
        with pytest.raises(ValueError):
            t.do("decide", decisions=[t.decision("P3"), dict(d, **bad)])
        assert t.r["rows"][2]["signers"][0]["status"] == "pending"
    t.do("decide", decisions=[d])
    with pytest.raises(ValueError):
        t.do("decide", decisions=[d])
    t.do(
        "edit",
        id="P1",
        names=t.person,
        text="Approve the revised plan.",
        phase="approval",
        reason="Revised",
    )
    assert not t.r["pre"] and t.r["rows"][0]["promiseRequest"]["id"] != first_request["id"]
    with pytest.raises(ValueError):
        t.do("decide", decisions=[d])
    t.do("decide", decisions=[t.decision("P1", "promise", "decline")])
    assert t.r["rows"][0]["signers"][0]["status"] == "rejected"
    t.ask()
    t.do("decide", decisions=[t.decision("P1")])
    assert t.r["rows"][0]["signers"][0]["status"] == "approved"
    t.kid = keys.save(keys.generate()[0], str(t.key), force=True)
    t.pub = json.loads(t.key.with_suffix(".key.pub").read_text())
    t.upload(1)
    t.grant()
    assert t.r["rows"][0]["signers"][0]["status"] == "stale"
    t.do("decide", decisions=[t.decision("P1")])
    assert len(t.app.view()["people"][0]["history"]) == 1


def test_an_edit_keeps_other_signatures(case):
    """Signing P1 must survive changes to other promises, but not to P1 or the plan."""
    t = case
    t.approve()

    def signed():
        return [p["id"] for p in t.r["rows"] if p["signers"][0]["status"] == "approved"]

    def fields(pid, text):
        return dict(id=pid, text=text, phase="before", names=t.person, need="Log", reason="Fix")

    receipt = t.r["rows"][0]["signers"][0]["promiseReceipt"]
    t.do("edit", **fields("P2", "Check the alarm twice."))
    assert signed() == ["P1", "P3"] and not t.r["promisesSigned"]
    assert [p["id"] for p in t.r["rows"] if p["signers"][0]["packets"]] == ["P2"]
    t.do("decide", decisions=[t.decision("P2")])
    assert t.r["promisesSigned"]
    t.do("result", id="P2", note="Alarm reached 92 dB", outcome="fulfilled")
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    assert t.r["pre"]
    t.do("add", text="Call the site.", phase="approval", names=t.person)
    assert signed() == ["P1", "P2", "P3"] and not t.r["pre"]
    assert t.r["rows"][1]["signers"][0]["result"] == "fulfilled"
    t.do("decide", decisions=[t.decision("P4")])
    assert t.r["pre"] and t.r["rows"][0]["signers"][0]["promiseReceipt"] == receipt
    people = {t.person: t.app.view()["people"][0]}
    for change in (dict(plan="0" * 64), dict(title="Other"), dict(doc="other")):
        forged = deepcopy(t.r)
        forged.update(change)
        board.evaluate(forged, people)
        assert not forged["promisesSigned"] and not forged["pre"]
    for field, value in (("text", "Different"), ("need", "Less")):
        forged = deepcopy(t.r)
        forged["rows"][0][field] = value
        board.evaluate(forged, people)
        assert forged["rows"][0]["signers"][0]["status"] == "stale"
    # Editing a promise back to its old words still needs a new signature.
    old = t.r["rows"][0]["text"]
    for text in ("Something else.", old):
        t.do("edit", **dict(fields("P1", text), phase="approval"))
        assert signed() == ["P2", "P3", "P4"]
    forged = deepcopy(t.r)
    forged["rows"][0]["signers"][0]["promiseReceipt"] = receipt
    board.evaluate(forged, people)
    assert forged["rows"][0]["signers"][0]["status"] == "stale"


def test_signed_deletion_and_history(case):
    t = case
    t.approve()
    for choice in ("withdraw", "decline", "approve"):
        t.do("delete", id="P2", role=t.person, reason="Duplicate")
        assert not t.r["promisesSigned"]
        if choice == "withdraw":
            t.do("withdrawDelete", id="P2")
        else:
            t.do("decide", decisions=[t.decision("P2", "delete", choice)])
    # The other two promises did not change, so their signatures still count.
    assert len(t.r["rows"]) == 2 and t.r["promisesSigned"]
    assert t.r["history"][-1]["new"] is None
    assert len([e for e in t.r["events"] if e["kind"] == "decision"]) == 5
    t.do("add", text="Check the replacement.", phase="before", names=t.person, need="New log")
    assert t.r["rows"][-1]["id"] == "P4"
    decision = t.decision("P4")
    t.doc += "\nChanges"
    t.do("decide", decisions=[decision])
    assert t.r["sourceChanged"] and not t.r["pre"]
    assert t.r["rows"][-1]["signers"][0]["status"] == "pending"


def test_verification_and_locking(case):
    t = case
    t.approve()
    snapshot = deepcopy(t.r)
    snapshot["rows"][1]["text"] = "Different"
    board.evaluate(snapshot, {t.person: t.app.view()["people"][0]})
    assert not snapshot["promisesSigned"]
    a = dict(kind="comment", run=t.rid, revision=t.r["revision"], id="P1", note="Read this")
    t.app.execute(a, "QA", job="one")
    t.app.execute(a, "QA", job="one")
    assert len([e for e in t.r["events"] if e["kind"] == "comment"]) == 1
    with pytest.raises(ValueError):
        t.app.execute(a, "QA")
    with pytest.raises(ValueError):
        t.do(
            "upload", name=t.person, title="QA", file=dict(t.pub, private_key="secret"), revision=1
        )
    demo = board.DEMO[0]
    t.pub = dict(
        t.pub,
        public_key=demo["public_key"],
        keyid=keys.derive_keyid(bytes.fromhex(demo["public_key"])),
    )
    with pytest.raises(ValueError):
        t.upload(1)


@pytest.mark.parametrize(
    "url",
    [
        "http://docs.google.com",
        LINK.replace("google.com", "google.com.example.org"),
        LINK + "x",
        LINK.replace("t.0", "t.1"),
    ],
)
def test_document_link(url):
    with pytest.raises(ValueError):
        board.doc_id(url)


@pytest.mark.parametrize("outcome", ["violated", "blocked", "not verified"])
def test_negative_outcome_and_corrected_request(case, outcome):
    t = case
    t.approve()
    t.do("result", id="P2", outcome=outcome, note="Alarm test did not produce a reading.")
    t.ask("before")
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    assert not t.r["pre"]
    t.do("verifyPre")
    assert not t.r.get("readyCheck")
    with pytest.raises(ValueError):
        t.do("beginPost", reference="Run A", finished=board.timestamp())
    t.do("result", id="P2", outcome="fulfilled", note="Alarm log shows 92 dB.", reason="Retested.")
    t.ask("before")
    t.do("decide", decisions=[t.decision("P2", "evidence", "decline")])
    assert not t.r["pre"]
    t.ask("before")
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    assert t.r["pre"]


def test_cross_experiment_and_changed_document(case):
    t = case
    t.upload()
    t.grant()
    t.ask()
    decision = t.decision("P1")
    t.rid = t.app.execute(
        dict(kind="document", title="Isolated test", url=LINK, demo=False), t.actor
    )
    t.do("extract")
    t.ask()
    with pytest.raises(ValueError, match="Signature failed"):
        t.do("decide", decisions=[decision])
    valid = t.decision("P1")
    t.doc += "\nC4 More permissions."
    t.do("decide", decisions=[valid])
    assert t.r["sourceChanged"] and not t.r["pre"]
    assert not any(e["kind"] == "decision" for e in t.r["events"])


def test_agent_review_streak_restarts(monkeypatch):
    attempts = []

    def inspect(prompt, job, schema):
        verdict = model_response(prompt, job, schema)
        if schema is not board.DashboardRevision:
            return verdict
        attempts.append(job)
        if len(attempts) == 3:
            verdict.unchanged = False
            verdict.summary = "Review alarm location."
        return verdict

    monkeypatch.setattr(policy, "ask", inspect)
    result, receipt = board.reviewed_proposal("C1 Morgan Tester")
    assert result["summary"] == "Review alarm location."
    assert receipt["passes"] == 6 and receipt["changes"] == [3]
    assert receipt["output"] == policy.digest(result)


def test_unauthorized_relay_job(case):
    from examples.dashboard.bridge import perform

    t = case
    job = dict(
        id="job",
        actor="stranger",
        action=json.dumps(dict(kind="document", url=LINK, title="Test", demo=True)),
    )
    assert "error" in perform(t.app, job, t.actor)
    assert len(t.app.view()["runs"]) == 1


def test_receipt_from_different_key(case, tmp_path):
    t = case
    t.upload()
    t.grant()
    t.ask()
    packet = t.r["rows"][0]["signers"][0]["packets"]["promise"]
    key = tmp_path / "other"
    keys.save(keys.generate()[0], str(key))
    with pytest.raises(ValueError, match="Wrong signing key"):
        sign.sign(packet, key, "approve")


def test_directory_revocation_and_history(case):
    t = case
    t.approve()
    person = t.app.view()["people"][0]
    fields = {k: person[k] for k in ("keyid", "revision", "status")}
    t.do("editPerson", name=t.person, title="Reviewer", **fields)
    assert not t.r["promisesSigned"] and t.app.view()["people"][0]["status"] == "Pending"
    with pytest.raises(policy.RuleError, match="changed"):
        t.do("deletePerson", **fields)
    t.grant()
    assert not t.r["promisesSigned"]
    fields["revision"] += 1
    t.do("removeKey", **fields)
    assert not t.r["pre"]
    fields.update(revision=3, status="Revoked")
    t.do("deletePerson", **fields)
    assert not t.app.view()["people"]
    assert t.app.view()["directoryHistory"][-1]["action"] == "deletePerson"
    assert t.r["events"][-1]["key"]["name"] == t.person
    assert any(e.get("receipt") for e in t.r["events"])


def test_fictional_profiles_are_workspace_local(case):
    t = case
    profile = t.app.view()["demoPeople"][0]
    fields = {k: profile[k] for k in ("keyid", "revision", "status")}
    t.do("editPerson", name="Pat II", title="Engineering", **fields)
    assert board.DEMO[0]["name"] != "Pat II"
    fields["revision"] += 1
    t.do("deletePerson", **fields)
    assert all(p["name"] != "Pat II" for p in t.app.view()["demoPeople"])
    assert len(t.app.view()["demoPeople"]) == len(board.DEMO) - 1


def test_browser_and_cli_authority_and_batch(case):
    t = case
    t.upload()
    t.grant()

    def browser(kind, **fields):
        action = dict(kind=kind, run=t.rid, revision=t.r["revision"], operator="Pat Organizer")
        t.app.execute(action | fields, "device", channel="local browser")

    assert t.r["events"][-1]["kind"] == "request" and t.r["events"][-1]["automatic"]
    # Nobody reviewed this request, so the history must not claim an approval.
    assert not any(e["kind"] == "approval" for e in t.r["events"])
    with pytest.raises(policy.RuleError, match="already requested"):
        browser("request", phase="promise", accept=True)
    approvals = [t.decision(f"P{i}") for i in range(1, 4)]
    damaged = deepcopy(approvals)
    damaged[0]["signature"] = "00" * 64
    with pytest.raises(ValueError):
        browser("decide", decisions=damaged, operator=t.person)
    assert t.app.view()["activity"][-1]["failed"]
    browser("decide", decisions=approvals)
    e = next(e for e in t.r["events"] if e["kind"] == "decision")
    assert e["verifiedSigner"] == t.person and e["signerKey"] == t.kid
    assert e["actor"] == "Pat Organizer" and e["account"] == "device"
    assert e["identitySource"] == "self-reported"
    entry = dict(id="P2", note="Alarm reached 92 dB", outcome="fulfilled")
    previous = t.r
    with pytest.raises(ValueError):
        browser("report", phase="before", accept=True, entries=[entry, entry])
    assert t.r == previous
    browser("report", phase="before", accept=True, entries=[entry])
    assert [e["kind"] for e in t.r["events"][-3:]] == ["result", "approval", "request"]
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    assert t.r["pre"] and t.r["readyCheck"] and t.r["events"][-1]["automatic"]
    browser("beginPost", reference="Run 90", finished=board.timestamp())
    browser(
        "report",
        phase="post",
        accept=True,
        entries=[dict(entry, id="P3", note="Run 90 anomaly count 0")],
    )
    t.do("decide", decisions=[t.decision("P3", "evidence")])
    assert t.r["post"] and t.r["events"][-1]["automatic"]
    assert all(
        e["at"] and e["actor"] and e["action"] and e["account"] for e in t.app.view()["activity"]
    )


def test_idempotent_action_retries(case):
    t = case
    a = dict(
        kind="addPlan",
        url=LINK,
        title="New plan",
        demo=False,
        operator="Pat",
        operationId="retry-123",
    )

    def execute(action, job):
        return t.app.execute(action, "account", channel="private site", job=job)

    run = execute(a, "first")
    first = t.app.view()
    assert len(first["runs"]) == 2 and len(t.r["rows"]) == 3
    assert execute(a, "second") == run
    assert first == t.app.view()
    assert all(e["operationId"] == "retry-123" for e in t.r["events"])
    with pytest.raises(ValueError, match="different data"):
        execute(dict(a, title="Changed"), "third")
    for job in ("fourth", "fifth"):
        with pytest.raises(ValueError):
            execute(dict(kind="activity", operationId="missing-operator", description="Open"), job)
    assert (
        len([e for e in t.app.view()["activity"] if e.get("operationId") == "missing-operator"])
        == 1
    )


def test_drive_archive_recovery_and_retry(case, monkeypatch):
    from types import SimpleNamespace

    from examples.dashboard import archive

    t = case
    t.approve()
    files = {}
    failed = []

    class FakeDrive:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def private(self, folder):
            return dict(mime_type=archive.google.FOLDER)

        def ensure(self, folder, title, mime):
            files.setdefault(title, "")
            return dict(id=title, parent_ids=[folder])

        def batch(self, doc, rev, requests):
            files[doc] = requests[0]["insertText"]["text"]
            if not failed:
                failed.append(doc)
                raise OSError("Response lost")

    monkeypatch.setattr(archive.google, "Google", FakeDrive)
    monkeypatch.setattr(archive, "LIMIT", 1600)
    monkeypatch.setattr(
        archive.plans, "page", lambda client, doc: SimpleNamespace(tab="t", rev=1, text=files[doc])
    )
    with pytest.raises(OSError):
        archive.checkpoint(t.app, "folder")
    assert t.app.view()["archive"]["pending"]
    receipt = archive.checkpoint(t.app, "folder")
    assert not t.app.view()["archive"]["pending"]
    assert len(receipt["documents"]) == len(files) > 1
    assert archive.restore(list(files.values()), receipt["sha256"]) == t.app.file.read_bytes()
    assert archive.checkpoint(t.app, "folder", force=True) == receipt | {
        "at": t.app.view()["archive"]["at"]
    }
    with pytest.raises(ValueError):
        archive.restore(list(files.values()), "0" * 64)
    with pytest.raises(ValueError):
        archive.checkpoint(t.app, "differentFolder")
    files[failed[0]] = "unapproved edit"
    with pytest.raises(ValueError, match="contents differ"):
        archive.checkpoint(t.app, "folder", force=True)
    assert files[failed[0]] == "unapproved edit" and t.app.view()["archive"]["pending"]


@pytest.mark.parametrize("kind", ["revise", "add", "edit", "delete"])
def test_imported_revisions_preserve_previous_decisions(case, kind):
    t = case
    t.approve()
    with t.app.transaction() as state:
        r = state["runs"][0]
        r.pop("dashboardVersion", None)
        r.update(managed=False, editable=False, pre=True, post=True, finished=board.timestamp())
    before = t.r
    t.app.execute(dict(kind="upgrade"), "Admin", admin=True)
    prior = t.r
    assert prior["imported"] and prior["post"] and prior["pre"]
    assert prior["events"][:-1] == before["events"]
    snapshot = t.app.view()
    t.app.execute(dict(kind="upgrade"), "Admin", admin=True)
    assert snapshot == t.app.view()
    with pytest.raises(ValueError):
        t.do("revise")
    args = {}
    if kind in ("add", "edit"):
        args = dict(
            text="Confirm the revised plan.", phase="approval", names=t.person, reason="Correction"
        )
        if kind == "edit":
            args.update(id="P1")
    if kind == "delete":
        args = dict(id="P1", role=t.person, reason="No longer needed")
    t.do(kind, startRevision=True, **args)
    assert not t.r["pre"] and not t.r["post"] and not t.r["finished"]
    assert t.r["version"] == prior["version"] + 1
    revision = next(e for e in t.r["events"] if "previousRegister" in e)
    assert revision["previousRegister"]["rows"] == prior["rows"]
    # A pending deletion holds the other requests until it is decided.
    assert all(bool(p.get("promiseRequest")) == (kind != "delete") for p in t.r["rows"])
    assert not any(s.get("promiseReceipt") for p in t.r["rows"] for s in p["signers"])


def test_admin_requires_owner_and_explicit_role(case):
    t = case
    t.upload()
    action = dict(
        kind="approveKey",
        keyid=t.kid,
        name=t.person,
        title="Engineer",
        revision=1,
        confirmedId=t.kid,
        operator="Administrator",
    )
    for trusted, flag in [(False, False), (True, False), (False, True)]:
        with pytest.raises(ValueError):
            t.app.execute(
                dict(action, administrator=flag),
                "private",
                owner_session=trusted,
                channel="private site",
            )
    assert t.app.view()["people"][0]["status"] == "Pending"

    def admin(action):
        t.app.execute(
            dict(action, administrator=True, operator="Coordinator"),
            "private",
            owner_session=True,
            channel="private site",
        )

    with pytest.raises(ValueError):
        admin(dict(action, title="Wrong title"))
    admin(action)
    assert t.app.view()["directoryHistory"][-1]["administrator"]
    t.ask()
    with pytest.raises(ValueError):
        admin(
            dict(
                kind="decide",
                run=t.rid,
                revision=t.r["revision"],
                decisions=[dict(t.decision("P1"), signature="00" * 64)],
            )
        )
    t.do("delete", id="P1", role=t.person, reason="Duplicate")
    admin(dict(kind="withdrawDelete", run=t.rid, revision=t.r["revision"], id="P1"))
    assert not t.r["rows"][0]["deletion"] and t.r["events"][-1]["administrator"]


def test_individual_fake_assignment_is_bound_to_operator_and_packet(case):
    t = case
    t.person = "Fake CEO"
    t.doc = t.doc.replace("Morgan Tester", t.person)
    t.rid = t.app.execute(dict(kind="addPlan", title="Review", url=LINK), t.actor)
    t.ask()
    view = t.app.view()
    assert all(p["automatic"] for p in view["demoPeople"])
    assert "private_key" not in json.dumps(view)
    payload = t.r["rows"][0]["signers"][0]["packets"]["promise"]
    assert json.loads(payload)["fakeSigner"]
    choice = dict(kind="promise", id="P1", payload=payload, decision="approve")
    for name in ("Somebody", "Fake CTO", "Pat Example"):
        with pytest.raises(ValueError):
            t.do("decide", fakeChoice=choice, operator=name)
    with pytest.raises(ValueError):
        t.do("decide", fakeChoice=dict(choice, payload=payload + " "), operator=t.person)
    action = dict(
        kind="decide",
        run=t.rid,
        revision=t.r["revision"],
        operator=t.person,
        fakeChoice=choice,
        operationId="retry_fake",
    )
    t.app.execute(action, t.actor)
    t.app.execute(action, t.actor)
    assert [e["verifiedSigner"] for e in t.r["events"] if e["kind"] == "decision"] == [t.person]
    assert t.r["rows"][0]["signers"][0]["status"] == "approved"
    assert not t.r["promisesSigned"]
    with pytest.raises(ValueError):
        t.do("decide", fakeChoice=choice, operator=t.person)


def test_only_active_fake_can_supply_simulated_evidence(case):
    t = case
    t.approve()
    fields = dict(id="P2", note="Alarm raised in 3 seconds", outcome="fulfilled")
    with pytest.raises(ValueError, match="Only active fake"):
        t.do("result", **fields, simulated=True)
    with pytest.raises(ValueError, match="Only active fake"):
        t.do("report", phase="before", accept=True, entries=[dict(fields, note="Simulated alarm")])
    person = t.app.view()["demoPeople"][0]
    t.do("result", operator=person["name"], **fields)
    t.ask("before")
    p = t.r["rows"][1]
    assert p["note"].startswith("SIMULATED · ") and p["record"]["simulated"]
    d = json.loads(p["signers"][0]["packets"]["evidence"])
    assert not d["fakeSigner"] and d["record"]["simulated"]
    t.do("removeKey", **{k: person[k] for k in ("keyid", "revision", "status")})
    with pytest.raises(ValueError, match="Only active fake"):
        t.do("result", operator=person["name"], **fields, simulated=True, reason="Corrected")
    assert "Includes simulated evidence" == t.r["notice"]


def test_multiple_titles_are_part_of_the_verified_request(case):
    t = case
    t.do("upload", name=t.person, title="Lead, Reviewer", file=t.pub, revision=0)
    t.grant()
    t.ask()
    payload = t.r["rows"][0]["signers"][0]["packets"]["promise"]
    assert json.loads(payload)["titleOfSigner"] == "Lead, Reviewer"
    receipt = t.decision("P1")
    t.do(
        "editPerson",
        name=t.person,
        title="Lead, Auditor",
        keyid=t.kid,
        revision=1,
        status="Approved",
    )
    t.grant()
    with pytest.raises(ValueError, match="Signature failed"):
        t.do("decide", decisions=[receipt])


def test_unsigned_wording_cannot_change_requests_or_evidence(case, monkeypatch):
    t = case
    t.upload()
    t.grant()
    t.ask()
    original = deepcopy(t.r)
    items = [
        dict(
            id=p["id"],
            title="Review " + p["id"],
            promise=p["text"],
            need="" if p["phase"] == "approval" else "Meter log",
            example="" if p["phase"] == "approval" else "Log 14 recorded 92 dB",
        )
        for p in original["rows"]
    ]
    calls = []

    def review(prompt, job, schema):
        calls.append(prompt)
        return schema(items=items if len(calls) == 1 else [])

    monkeypatch.setattr(policy, "ask", review)
    draft = board.drafts.generate(original, t.app.file.parent)
    assert len(calls) == 4
    action = dict(
        kind="wording",
        run=t.rid,
        revision=original["revision"],
        original=policy.digest(board.drafts.inputs(original)),
        **draft,
    )
    with pytest.raises(ValueError, match="administrator"):
        t.app.execute(action, t.actor)
    altered = deepcopy(action)
    altered["items"][1]["example"] = "secret replacement"
    with pytest.raises(ValueError, match="three times"):
        t.app.execute(altered, t.actor, admin=True)
    t.app.execute(action, t.actor, admin=True)
    after = board.lookup(t.app.view()["runs"], t.rid)
    assert board.register(after) == board.register(original)
    assert after["events"][-1]["items"] == items
    for new, old in zip(after["rows"], original["rows"], strict=True):
        assert new["signers"] == old["signers"] and new["note"] == old["note"]
        assert new["summary"] == "Review " + old["id"]
    with pytest.raises(ValueError, match="Regenerate"):
        t.app.execute(action, t.actor, admin=True)


def test_directory_in_extraction_and_plan_scoped_names(case, monkeypatch):
    seen = []

    def model(prompt, job, schema):
        if schema is board.DashboardProposal:
            seen.append(job)
        return model_response(prompt, job, schema)

    monkeypatch.setattr(policy, "ask", model)
    case.upload()
    case.grant()
    with case.app.transaction() as state:
        state["demoPeople"][0]["originalName"] = "Joan Example"
    case.doc = (
        "C1 Joan Example signs. Joan must save Joan’s log. Joanne observes."
        "\nC2 Check the alarm.\nC3 Report anomalies."
    )
    case.rid = case.app.execute(
        dict(
            kind="addPlan",
            title="Alias test",
            url=LINK.replace("test-document", "test-document-two"),
        ),
        case.actor,
    )
    assert {"name": case.person, "titles": "Engineer"} in seen[0]["directory"]
    assert "Joan Example" not in str(seen)
    assert "Fake CEO must save Fake CEO’s log. Joanne" in str(seen)
    assert case.r["sourceText"] == case.doc
    assert case.r["rows"][0]["signers"][0]["name"] == "Fake CEO"
    assert "Joan" not in board.drafts.name_map(
        "Joan Example and Joan Sample",
        {"Joan Example": "Fake CEO", "Joan Sample": "Fake CTO"},
    )


@pytest.mark.parametrize(
    "actors", [["Morgan Tester"], ["external"], [], ["Morgan Tester", "Casey Named"]]
)
def test_import_leaves_unnamed_signers_unassigned(case, monkeypatch, actors):
    """Agents guess a person, or nobody, for "the Engineer". Neither may fail or assign."""

    def model(prompt, job, schema):
        reply = model_response(prompt, job, schema)
        if schema is board.DashboardProposal:
            for row in reply.promises:
                row.actors = ["Casey Named"]
            reply.promises[0].actors = list(actors)
            reply.promises[0].commitment = "The Engineer must approve the external audit plan."
        return reply

    monkeypatch.setattr(policy, "ask", model)
    case.upload()
    case.grant()
    text = (
        "C1 The Engineer approves the external audit plan with Casey Named."
        "\nC2 Casey Named checks the alarm.\nC3 Casey Named reports."
    )
    case.rid = case.app.execute(dict(kind="addPlan", title="Titles", source=text), case.actor)
    first, *others = case.r["rows"]
    assert first["signers"] == []
    assert all([s["name"] for s in p["signers"]] == ["Casey Named"] for p in others)
    note = next(n for n in case.r["review"] if n.startswith("P1 has no signer."))
    assert "Morgan Tester is Engineer" in note
    assert "P1 · assign a signer" in case.r["blockers"]
    assert not (case.r["promisesSigned"] or case.r["pre"] or case.r["post"])
    with pytest.raises(policy.RuleError, match="P1 needs approved signer keys"):
        case.ask()
    for p in case.r["rows"]:
        fields = dict(text=p["text"], phase=p["phase"], need=p["need"], reason="Assign.")
        with pytest.raises(policy.RuleError):
            case.do("edit", id=p["id"], names="", clauses="C1", **fields)
        case.do("edit", id=p["id"], names=case.person, clauses="C1", **fields)
    assert not any("has no signer" in n for n in case.r["review"])
    assert not any("assign a signer" in b for b in case.r["blockers"])
    case.ask()
    case.do("decide", decisions=[case.decision(f"P{i}") for i in range(1, 4)])
    assert case.r["promisesSigned"]


def test_requests_follow_every_change_and_never_write_the_doc(case, monkeypatch):
    t = case
    published = []
    monkeypatch.setattr(
        board.plans,
        "publish",
        lambda run, _: (
            published.append(run["id"]),
            run.update(publication=dict(mode="source"), publishedVersion=run["version"]),
        ),
    )

    def requests():
        return [p.get("promiseRequest") for p in t.r["rows"]]

    t.upload()
    assert requests() == [None] * 3
    t.grant()
    assert all(requests()), "approving the last missing key must send the requests"
    decisions = [t.decision(f"P{i}") for i in range(1, 4)]
    t.do("comment", id="P1", note="A comment changes nothing")
    t.do("decide", decisions=decisions)
    # A declined promise waits for a person. Nothing asks the signer again by itself.
    t.do("edit", id="P2", text="Check it.", phase="before", names=t.person, need="L", reason="x")
    t.do("decide", decisions=[t.decision("P2", choice="decline")])
    declined = t.r["rows"][1]["promiseRequest"]
    t.do("edit", id="P3", text="File it.", phase="post", names=t.person, need="L", reason="x")
    t.do("decide", decisions=[t.decision("P3")])
    assert t.r["rows"][1]["promiseRequest"] == declined
    t.ask()
    assert t.r["rows"][1]["promiseRequest"] != declined
    t.do("decide", decisions=[t.decision("P2")])
    assert t.r["promisesSigned"] and not t.r["pre"]
    t.do("result", id="P2", note="Alarm reached 92 dB", outcome="fulfilled")
    assert t.r["rows"][1]["evidenceRequest"] and not t.r["pre"]
    assert not published, "only an explicit action may write to the Google Doc"
    t.do("publish")
    assert published == [t.rid] and t.r["promisesSigned"]
    with pytest.raises(policy.RuleError, match="Already saved"):
        t.do("publish")


@pytest.mark.parametrize("changed", [False, True])
def test_others_can_work_while_a_plan_is_drafted(case, monkeypatch, changed):
    """Drafting takes minutes. It must not lock the register or use an outdated directory."""
    from threading import Thread

    t = case
    drafts = []

    def model(prompt, job, schema):
        if schema is board.DashboardProposal:
            drafts.append([p["name"] for p in job["directory"]])
            if len(drafts) == 1:
                work = t.upload if changed else lambda: t.do("comment", id="P1", note="Hello")
                other = Thread(target=lambda: (work(), changed and t.grant()), daemon=True)
                other.start()
                other.join(5)
                assert not other.is_alive(), "The register was locked while drafting"
        return model_response(prompt, job, schema)

    monkeypatch.setattr(policy, "ask", model)
    action = dict(kind="addPlan", title="Second", source=t.doc, operationId="once")
    rid = t.app.execute(action, t.actor)
    assert t.app.execute(action, t.actor) == rid, "a retry must not import twice"
    first, second = t.app.view()["runs"]
    assert second["id"] == rid and len(second["rows"]) == 3
    assert len(drafts) == (2 if changed else 1)
    assert (t.person in drafts[-1]) == changed
    if not changed:
        assert any(e["kind"] == "comment" for e in first["events"])


def test_failed_evidence_review_saves_nothing(case, monkeypatch):
    t = case
    t.approve()
    before = t.r

    def model(prompt, job, schema):
        if schema is reviews.EvidenceReview:
            return reviews.EvidenceReview(missing=["P2"])
        return model_response(prompt, job, schema)

    monkeypatch.setattr(policy, "ask", model)
    with pytest.raises(policy.RuleError, match="Clarify the evidence for P2"):
        t.do("result", id="P2", note="Looked at something else", outcome="fulfilled")
    assert t.r == before


def test_slack_messages_say_what_why_where_and_which_button(case):
    t = case
    t.app.link = "https://asexec.example"
    t.upload()
    t.grant()
    t.ask()
    name, title = t.person, t.r["title"]
    url = f"https://asexec.example/?run={t.rid}"
    assert t.r["messages"] == {
        name: f"Hi {name}, please sign 3 promises for “{title}”. "
        "It’s needed before the experiment can start.\n"
        f"Open {url} and click the blue “Sign 3 promises” button. Thanks."
    }
    t.do("decide", decisions=[t.decision("P1"), t.decision("P2")])
    assert "the blue “Sign 1 promise” button" in t.r["messages"][name]
    t.do("delete", id="P3", role=name, reason="Duplicate")
    assert "the blue “Review deletion” button" in t.r["messages"][name]
    t.do("withdrawDelete", id="P3")
    t.do("decide", decisions=[t.decision("P3")])
    assert t.r["messages"] == {}, "nobody is asked when nothing is waiting"
    t.do("result", id="P2", note="Alarm reached 92 dB", outcome="fulfilled")
    assert "sign 1 evidence item for" in t.r["messages"][name]
    assert "before the experiment can start" in t.r["messages"][name]
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    t.do("verifyPre")
    t.do("beginPost", finished=board.timestamp(), reference="Run 1")
    t.do("result", id="P3", note="Run report 7 is filed", outcome="fulfilled")
    assert "close out the experiment" in t.r["messages"][name]


def test_single_report_scopes_request_and_preserves_others(case):
    t = case
    with t.app.transaction() as state:
        state["runs"][0]["rows"][2]["phase"] = "before"
    t.approve()

    def submit(pid):
        t.do(
            "report",
            phase="before",
            entriesOnly=True,
            accept=True,
            entries=[dict(id=pid, note="Test passed", outcome="fulfilled")],
        )

    submit("P2")
    signed = t.decision("P2", "evidence")
    assert not t.r["rows"][2].get("evidenceRequest")
    submit("P3")
    assert t.decision("P3", "evidence")
    t.do("decide", decisions=[signed])
    assert not t.r["pre"]


def test_administrator_uses_own_key_and_cannot_relabel_a_signature(case, tmp_path):
    t = case
    t.upload()
    t.grant()
    path = tmp_path / "admin.key"
    kid = keys.save(keys.generate()[0], str(path))
    public = json.loads(path.with_suffix(".key.pub").read_text())
    name = "Dana Manager"
    t.app.execute(
        dict(kind="upload", name=name, title="Director", file=public, revision=0), "admin-owner"
    )
    t.app.execute(dict(kind="approveKey", keyid=kid), "admin", admin=True)
    person = next(p for p in t.app.view()["people"] if p["name"] == name)
    t.ask()

    def cover(pid, kind="promise"):
        payload = board.lookup(t.r["rows"], pid)["signers"][0]["packets"][kind]
        packet = board.administrator_packet(payload, person)
        return dict(
            kind="decide",
            operator=name,
            run=t.rid,
            revision=t.r["revision"],
            administrator=True,
            forSigner=t.person,
            decisions=[sign.sign(packet, path, "approve")],
        )

    def submit(action):
        t.app.execute(action, "owner", channel="private site", owner_session=True)

    action = cover("P1")
    for attempt in (
        dict(action, administrator=False),
        dict(action, operator="Wrong Person"),
        dict(action, forSigner="Fake CEO"),
        dict(action, decisions=[t.decision("P1")]),
        dict(action, decisions=[dict(action["decisions"][0], id="P2")]),
    ):
        with pytest.raises(ValueError):
            submit(attempt)
    with pytest.raises(ValueError):
        t.app.execute(action, "guest", channel="private site")
    submit(action)
    decision = next(e for e in t.r["events"] if e["kind"] == "decision")
    assert decision["verifiedSigner"] == name and decision["signerKey"] == kid
    assert decision["forSigner"] == t.person and decision["administrator"]
    t.do("decide", decisions=[t.decision("P2"), t.decision("P3")])
    t.do("result", id="P2", outcome="fulfilled", note="Alarm recorded at 92 dB.")
    t.ask("before")
    submit(cover("P2", "evidence"))
    assert t.r["pre"] and t.r["readyCheck"]
    t.app.execute(dict(kind="revokeKey", keyid=kid), "admin", admin=True)
    assert not t.r["pre"] and not t.r["readyCheck"]
    assert t.r["rows"][0]["signers"][0]["status"] == "stale"


def test_fake_administrator_deletion_and_migration(case):
    t = case
    t.doc = t.doc.replace("Morgan Tester", "Fake CEO")
    t.rid = t.app.execute(dict(kind="addPlan", title="Review", url=LINK), t.actor)
    t.do("delete", id="P1", role="Fake CEO", reason="Duplicate")
    person = t.app.view()["demoPeople"][1]
    original = t.r["rows"][0]["signers"][0]["packets"]["delete"]
    choice = dict(
        id="P1",
        kind="delete",
        payload=board.administrator_packet(original, person),
        decision="approve",
    )
    action = dict(
        kind="decide",
        run=t.rid,
        revision=t.r["revision"],
        operator=person["name"],
        forSigner="Fake CEO",
        fakeChoice=choice,
    )
    with pytest.raises(ValueError, match="tick Act as Administrator, click Apply"):
        t.app.execute(action, "owner")

    def submit(**extra):
        t.app.execute(
            dict(action, administrator=True) | extra,
            "owner",
            channel="local browser",
            owner_session=True,
        )

    with pytest.raises(ValueError, match="P2 is not waiting for Fake CEO. It may already be"):
        submit(fakeChoice=dict(choice, id="P2"))
    submit()
    assert len(t.r["rows"]) == 2 and t.r["history"][-1]["id"] == "P1"
    assert any(e.get("forSigner") == "Fake CEO" for e in t.r["events"])
    with t.app.transaction() as v:
        fake = v["demoPeople"][0]
        fake["name"] = fake.pop("numberedName")
    t.app.execute(dict(kind="upgrade"), "admin", admin=True)
    assert t.app.view()["demoPeople"][0]["name"] == "Fake CEO"
    assert t.r["displayAliases"]["Fake Person1"] == "Fake CEO"


def test_review_checks_live_revision_every_time(monkeypatch):
    from types import SimpleNamespace

    reads = []
    current = {"documentId": "doc", "revisionId": "A"}

    class Client:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def call(self, method, **kwargs):
            assert method == "get_document" and kwargs["document_id"] == "doc"
            reads.append("revision")
            if current.get("offline"):
                raise OSError("offline")
            return current.copy()

    def full(client, doc):
        reads.append("full")
        return SimpleNamespace(
            rev=current["revisionId"], unmarked_plan=lambda: current.get("text", "original")
        )

    monkeypatch.setattr(board.google, "Google", Client)
    monkeypatch.setattr(board.plans, "page", full)
    cache = board.LivePlans()
    cache.prepare("doc")
    cache.warming["doc"].result()
    assert cache.read("doc") == "original"
    assert reads == ["full", "revision"]
    current.update(revisionId="B", text="changed")
    assert cache.read("doc") == "changed"
    assert reads[-2:] == ["revision", "full"]
    current["offline"] = True
    with pytest.raises(OSError):
        cache.read("doc")
    current.update(offline=False, revisionId=None, text="no revision")
    assert cache.read("doc") == "no revision"
    current.update(text="new edit")
    assert cache.read("doc") == "new edit"
    assert reads[-2:] == ["full", "full"]
    cache.close()


def test_refresh_linked_doc_in_place(case):
    t = case
    t.approve()
    t.do("result", id="P2", note="Alarm raised in 2s", outcome="fulfilled")
    t.ask("before")
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    t.do("comment", id="P1", note="About the old version")
    old = t.r
    assert old["pre"]
    action = dict(kind="updateSource", url=LINK.replace("edit?tab=t.0", "view#heading=h.x"))
    with pytest.raises(ValueError, match="already up to date"):
        t.app.execute(action, t.actor)
    assert t.r == old
    # Writing the promises again is explicit. It keeps the old signed list in history.
    assert t.app.execute(dict(action, redraft=True), t.actor) == t.rid
    again = t.r
    assert again["version"] == old["version"] + 1 and not again["promisesSigned"]
    event = again["events"][-2]
    assert "Rewrote promises from the same plan" in json.dumps(event)
    assert event["kind"] == "updateSource" and event["actor"] == t.actor
    assert event["before"]["P2"]["signers"][0]["evidenceReceipt"]
    assert [p["text"] for p in again["rows"]] == [p["text"] for p in old["rows"]]
    assert again["rows"][0]["text"].endswith("When: Before the run.\nWhy: Someone could get hurt.")
    old = again
    t.doc += "\nC4 New condition."
    t.do("verifyPre")
    assert t.r["sourceChanged"]
    with pytest.raises(ValueError, match="Reopen"):
        t.app.execute(dict(action, sourceToken=old["sourceToken"]), t.actor)
    retry = dict(action, operationId="refresh")
    assert t.app.execute(retry, t.actor) == t.rid
    assert t.app.execute(retry, t.actor) == t.rid
    current = t.r
    assert len(t.app.view()["runs"]) == 1 and current["version"] == old["version"] + 1
    assert not current.get("sourceChanged") and not current["currentComments"]
    assert not current["pre"] and not current["promisesSigned"] and not current["readyCheck"]
    assert not any(p.get("record") for p in current["rows"])
    assert not any(s.get("promiseReceipt") for p in current["rows"] for s in p["signers"])
    event, asked = current["events"][-2:]
    assert asked["kind"] == "request" and asked["automatic"]
    assert event["kind"] == "updateSource" and event["actor"] == t.actor
    assert event["previousSource"] == old["sourceText"] and event["source"] == t.doc
    assert current["sources"]["C4"] == "C4 New condition."
    t.ask()
    assert t.decision("P1")


def test_refresh_never_guesses_or_commits_a_moving_source(case, monkeypatch):
    t = case
    a = dict(kind="updateSource", url=LINK)
    old = t.r
    with pytest.raises(ValueError, match="without an experiment"):
        t.app.execute(dict(a, run=t.rid), t.actor)
    with pytest.raises(ValueError, match="No open"):
        t.app.execute(dict(a, url=LINK.replace("test-document", "other-document")), t.actor)
    versions = iter([t.doc + "\nC4 Change."] * 2 + [t.doc])
    monkeypatch.setattr(board, "read_plan", lambda doc: next(versions))
    with pytest.raises(ValueError, match="during extraction"):
        t.app.execute(a, t.actor)
    assert t.r == old
    monkeypatch.setattr(board, "read_plan", lambda doc: t.doc)
    t.app.execute(dict(kind="addPlan", url=LINK, title="Second"), t.actor)
    with pytest.raises(ValueError, match="Multiple open"):
        t.app.execute(a, t.actor)
    assert t.app.view()["runs"][0] == old


def test_refresh_preserves_recorded_run(case):
    t = case
    t.approve()
    t.do("result", id="P2", note="Alarm raised in 2s", outcome="fulfilled")
    t.ask("before")
    t.do("decide", decisions=[t.decision("P2", "evidence")])
    t.do("beginPost", reference="Run 9", finished=board.timestamp())
    old = t.r
    t.doc += "\nC4 Later edit."
    t.do("verifyPost")
    with pytest.raises(ValueError, match="No open"):
        t.app.execute(dict(kind="updateSource", url=LINK), t.actor)
    t.doc = old["sourceText"]
    t.do("verifyPost")
    assert t.r["pre"] and t.r["runRecord"] == old["runRecord"]


def test_restoring_original_doc_does_not_rewrite_the_draft(case):
    t = case
    t.approve()
    old = t.r
    t.doc += "\nC4 Temporary change."
    t.do("verifyPre")
    assert t.r["sourceChanged"]
    t.doc = old["sourceText"]
    t.app.execute(dict(kind="updateSource", url=LINK), t.actor)
    assert t.r["promisesSigned"] and t.r["version"] == old["version"]
    assert t.r["events"][-1]["kind"] == "restoreSource"
    assert t.r["rows"] == old["rows"]
