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
    if schema is reviews.EvidenceReview:
        return reviews.EvidenceReview(missing=[])
    return reviews.Revision(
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
        monkeypatch.setattr(policy, "agent", lambda plan, commitments: proposal(self.person))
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
        t.ask()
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
    assert not t.r["pre"] and not t.r["rows"][0].get("promiseRequest")
    t.ask()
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
    assert len(t.r["rows"]) == 2 and not t.r["promisesSigned"]
    assert t.r["history"][-1]["new"] is None
    assert len([e for e in t.r["events"] if e["kind"] == "decision"]) == 5
    t.do("add", text="Check the replacement.", phase="before", names=t.person, need="New log")
    assert t.r["rows"][-1]["id"] == "P4"
    t.doc += "\nChanges"
    t.ask()
    assert t.r["sourceChanged"] and not t.r["pre"]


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
    name = "Morgan Tester"
    monkeypatch.setattr(policy, "agent", lambda plan, commitments: proposal(name))
    attempts = []

    def inspect(prompt, job, schema):
        attempts.append(job)
        verdict = model_response(prompt, job, schema)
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
