"""Exercise generic signatures with real AsExec keys and an in-memory Docs boundary."""

import json
from argparse import Namespace
from copy import deepcopy

import pytest

from examples.google_docs_demo import docs, policy, practice, records
from examples.google_docs_demo.__main__ import sign, verify

PEOPLE = ["Ari", "Jo"]
PLAN = "Ari and Jo must check the pump. Jo must sign the count after shutdown."


def propose(plan, previous, rows, *, people):
    assert people == PEOPLE
    duties = [
        dict(
            id="P1",
            clauses=["L1"],
            commitment="Inspect pump",
            actors=PEOPLE,
            applies="Before",
            evidence="Inspection",
        ),
        dict(
            id="P2",
            clauses=["L1"],
            commitment="Sign count",
            actors=["Jo"],
            applies="After",
            evidence="Log",
        ),
    ]
    return dict(
        promises=duties,
        contact="unknown",
        summary="Pump trial",
        affected=["P1"],
        issues=[],
        covered_edits=["P1"],
    )


@pytest.fixture
def custom(app):
    app.agent = propose
    args = Namespace(people="Ari, Jo", draft=PLAN, destination=None, parent=None)
    practice.start(app, args)
    app.sync()
    return app


def approve(app):
    s = app.snapshot
    app.accept("john", policy.digest(s))
    checks = records.checks(s, {"P1": "Pump ready", "P2": "Counter prepared"})
    requests = app.request(s["version"], preflight=checks)
    for actor, request in requests.items():
        app.respond(actor, request, reviewed=app.review(actor)["review"])
    app.publish()
    assert app.check()["ready"]


def test_generic_round_trip_and_reapproval(custom):
    app = custom
    approve(app)
    old = app.snapshot
    app.launch()
    app.report("john", evidence={"P1": "Pump ready", "P2": "Count was seven"})
    app.fulfill("signer1")
    app.publish()
    assert not app.check("post")["records_accounted_for"]
    app.fulfill("signer2")
    app.publish()
    result = app.check("post")
    assert result["promises_fulfilled"] and result["outcomes"]["P2"] == "fulfilled"
    app.read().edit(
        app.google, docs.REGISTER, old["text"].replace("Inspect pump", "Inspect pump twice")
    )
    s = app.sync()
    assert s["number"] == 2 and not app.check()["ready"]
    assert s["run"] != old["run"] and app.check("post", run=old["run"])["ready"]
    approve(app)
    assert not app.check("post")["ready"]


@pytest.mark.parametrize(
    "attack", ["display", "name", "duplicate", "missing", "downgrade", "source", "outside"]
)
def test_register_cannot_grant_authority(custom, attack):
    app = custom
    s = app.snapshot
    before = s["text"]
    changes = dict(
        name=("Ari", "Mallory"),
        duplicate=("Ari", "Jo"),
        downgrade=("Ari + Jo", "Jo"),
        missing=("P2", "P3"),
        source=("L1", "L99"),
        outside=("Jo", "../Jo"),
    )
    if attack == "display":
        app.google.text = app.google.text.replace(
            "Proposed only.", "Approved by all. Signed. Ready."
        )
        assert not app.check()["ready"]
    else:
        app.read().edit(app.google, docs.REGISTER, before.replace(*changes[attack]))
        with pytest.raises(ValueError):
            proposal = app.sync()
            app.accept("john", policy.digest(proposal))
    with pytest.raises(PermissionError):
        app.launch()
    assert not (app.work / "runs").exists()


@pytest.mark.parametrize("attack", ["copy", "swap", "evidence", "delete"])
def test_signature_substitution_and_evidence(custom, attack):
    app = custom
    approve(app)
    s = app.snapshot
    folder = app.work / "files"
    base = records.prefix(s)
    first = folder / (base + "signer1.json")
    second = folder / (base + "signer2.json")
    if attack == "copy":
        second.write_bytes(first.read_bytes())
    elif attack == "swap":
        first.write_bytes(second.read_bytes())
    elif attack == "delete":
        first.unlink()
    else:
        path = folder / (base + "preflight.json")
        value = json.loads(path.read_bytes())
        value["observations"]["P1"] = "Forged"
        records.save(path, value)
    negative = records.verify(folder, s, "pre")
    assert not negative["ready"] and not app.check()["ready"]
    with pytest.raises(PermissionError):
        app.launch()


def test_declared_external_scope_and_untrusted_names(custom):
    s = custom.snapshot
    proposal = deepcopy(s["proposal"])
    proposal["contact"] = "live"
    assert policy.practice_issues(PLAN, s["register"], proposal, PEOPLE, None)
    for names in (["Ari", "ari"], ["../Jo"], ["Unassigned"], ["external"], [""]):
        with pytest.raises(ValueError):
            policy.roster(names)


def test_guide_resume_and_failed_fulfillment(app, monkeypatch):
    app.agent = propose
    args = Namespace(people="Ari, Jo", draft=PLAN, destination=None, parent=None)
    answers = iter(
        [
            "accept",
            "Pump passed",
            "Log ready",
            "pass",
            "approve",
            "approve",
            "run",
            "fulfilled",
            "Pump fine",
            "violated",
            "Count lost",
            "fulfill",
            "fulfill",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    for _ in range(2):
        with pytest.raises(SystemExit) as exc:
            practice.guide(app, args, sign, verify)
        assert exc.value.code == 2
        result = app.check("post")
        assert result["records_accounted_for"] and not result["promises_fulfilled"]
    assert len(list((app.work / "runs").iterdir())) == 1


def test_add_new_joint_review_after_approval(custom):
    app = custom
    approve(app)
    old = app.snapshot
    added = old["text"] + "\nP3  L1  |  Audit pump records.\nAri + Jo  |  Audit  |  After"
    app.read().edit(app.google, docs.REGISTER, added)
    assert not app.check()["ready"]

    def include_review(plan, previous, rows, *, people):
        revised = propose(plan, previous, rows, people=people)
        revised["promises"].append(rows[-1])
        return revised

    app.agent = include_review
    s = app.sync()
    assert s["number"] == 2 and not app.current["requests"]
    app.accept("john", policy.digest(s))
    notes = {"P1": "Inspection", "P2": "Log", "P3": "Audit scheduled"}
    req = app.request(s["version"], preflight=records.checks(s, notes))
    assert all("P3" in r["promises"] for r in req.values())
    for actor in req:
        app.respond(actor, req[actor])
    app.publish()
    app.launch()
    app.report("john", evidence={**notes, "P3": "Audit signed"})
    for actor in req:
        app.fulfill(actor)
    app.publish()
    assert app.check("post")["outcomes"]["P3"] == "fulfilled"


def test_practice_fails_on_unknown_and_missing_evidence(custom):
    s = custom.snapshot
    for notes in (None, {}, {"P1": "Log"}, {"P1": " ", "P2": "Log"}):
        with pytest.raises(ValueError):
            records.checks(s, notes)
    custom.accept("john", policy.digest(s))
    bad = records.checks(s, {"P1": "No pressure", "P2": "Log"})
    bad["results"]["P1"] = "unknown"
    req = custom.request(s["version"], preflight=bad)
    for actor in req:
        custom.respond(actor, req[actor])
    custom.publish()
    decision = custom.check()
    assert not decision["ready"] and all(v["ok"] for v in decision["asexec_checks"].values())


def test_overlapping_signer_names_have_distinct_links(app, monkeypatch):
    def extract(plan, previous, proposed, *, people):
        result = propose(plan, previous, proposed, people=PEOPLE)
        result["promises"][0]["actors"] = people
        result["promises"][1]["actors"] = people[1:]
        return result

    app.agent = extract
    args = Namespace(
        people="Ann, Mary Ann",
        draft=PLAN.replace("Ari", "Ann").replace("Jo", "Mary Ann"),
        destination=None,
        parent=None,
    )
    answers = iter(
        [
            "accept",
            "Pump checked",
            "Log ready",
            "pass",
            "approve",
            "approve",
            "run",
            "fulfilled",
            "Pump checked",
            "fulfilled",
            "Count signed",
            "fulfill",
            "fulfill",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    practice.guide(app, args, sign, verify)
    page = app.read()
    assert len({url for _, _, url in page.links}) == 7
    assert {"Ann decision", "Mary Ann decision", "Ann report", "Mary Ann report"} <= {
        page.text[a:b] for a, b, _ in page.links
    }


def test_newly_shared_doc_blocks_resume_and_launch(custom, monkeypatch):
    approve(custom)
    original = custom.google.private

    def check_access(key):
        if key == custom.state["doc"]:
            raise PermissionError("Owner-only access required")
        return original(key)

    monkeypatch.setattr(custom.google, "private", check_access)
    with pytest.raises(PermissionError, match="Owner-only"):
        custom.sync()
    with pytest.raises(PermissionError, match="Owner-only"):
        custom.launch()
    assert not (custom.work / "runs").exists()
