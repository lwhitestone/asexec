"""Exercise generic signatures with real AsExec keys and an in-memory Docs boundary."""

import json
from argparse import Namespace
from copy import deepcopy

import pytest

from examples.google_docs_demo import acceptance, docs, history, policy, practice, records, reviews
from examples.google_docs_demo.__main__ import operate, sign, verify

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
            applies="Before launch",
            evidence="Inspection",
        ),
        dict(
            id="P2",
            clauses=["L1"],
            commitment="Sign count",
            actors=["Jo"],
            applies="After run",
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
    requests = app.request(s["version"])
    assert not (app.work / "files" / records.prefix(s) / "preflight.json").exists()
    for actor, request in requests.items():
        app.respond(actor, request, reviewed=app.review(actor)["review"])
    app.publish()
    assert not app.check()["ready"]
    app.report("john", phase="before", evidence={"P1": "Pump ready"})
    for a in requests:
        app.fulfill(a, phase="before", reviewed=app.review(a, "before")["review"])
    app.publish()
    assert app.check()["ready"]


def test_dated_register_rebuilds_from_private_events_after_edits(custom, monkeypatch):
    app = custom
    approve(app)
    check = app.check()
    recorded = list(history.events(app.work))
    # Model a user returning the following day. A private prompt is never a milestone.
    for event in recorded:
        event["at"] = "2026-10-02T23:58:00Z"
        if event["event"] == "signed":
            event["signed_at"] = event["at"]
    recorded[-1]["at"] = "2026-10-03T00:07:00Z"
    recorded.append(
        dict(at="2026-10-03T00:08:00Z", run=check["run"], event="answer", value="private draft")
    )
    monkeypatch.setattr(history, "events", lambda _: iter(recorded))
    page = app.read()
    page.replace(app.google, [(*page.regions()[docs.UPDATE], "Register v1 · forged approval")])
    restored = acceptance.display(app, 6, check, checkpoint=False)
    current = restored.part(docs.UPDATE)
    assert "03 Oct 2026 UTC" in current and "02 Oct 2026 UTC" in current
    assert current.splitlines()[1] == "00:07    Pre-run checks passed."
    assert current.count("3 promise signatures") == current.count("2 pre-run signatures") == 1
    assert "private draft" not in current and "forged" not in current
    assert restored.inputs() == page.inputs() and restored.matches(app.snapshot)
    assert acceptance.display(app, 6, check, checkpoint=False).part(docs.UPDATE) == current


def test_generic_round_trip_and_reapproval(custom, monkeypatch):
    app = custom
    approve(app)
    old = app.snapshot
    actual = practice.run(app)
    assert actual["output"] == 14
    assert "Post-run report pending" in app.read().part(docs.UPDATE)
    waiting = app.check("post")
    assert waiting["report_pending"] and not waiting["records_accounted_for"]
    assert not waiting["ready"] and not waiting["promises_fulfilled"]
    assert waiting["outcomes"] == {"P1": "fulfilled"}
    assert all(waiting["commitment_current"].values())
    with pytest.raises(SystemExit) as refusal:
        verify(app, "post", True)
    assert refusal.value.code == 2 and practice.run(app) == actual
    app.report("john", evidence={"P2": "Count was seven"})
    with pytest.raises(ValueError, match="No result due"):
        app.fulfill("signer1")
    app.publish()
    pending = app.check("post")
    assert not pending["records_accounted_for"]
    assert pending["outcomes"] == {"P1": "fulfilled", "P2": "not verified"}
    _, links = acceptance.view(app, 7, pending, app.read())
    proofs = acceptance.row_links(old, pending, links)
    assert set(proofs["P1"][0]) == {"Ari", "Jo"} and len(proofs["P1"][1]) == 3
    assert "Jo" in proofs["P2"][0]
    assert proofs["P2"][1] == {"Evidence · Post-run": links["Inputs, output and local log"]}
    app.fulfill("signer2")
    app.publish()
    result = app.check("post")
    assert result["promises_fulfilled"] and result["outcomes"]["P2"] == "fulfilled"
    assert set(result["signed_at"]["signer1"]["P1"]) == {"pre", "before"}
    assert set(result["signed_at"]["signer2"]["P1"]) == {"pre", "before"}
    assert set(result["signed_at"]["signer2"]["P2"]) == {"pre", "post"}
    assert result["document_matches"] and all(result["commitment_current"].values())
    with monkeypatch.context() as m:

        def offline(_):
            raise OSError("Unavailable")

        m.setattr(app.google, "read", offline)
        unavailable = app.check("post")
        assert unavailable["records_accounted_for"] and not unavailable["ready"]
        assert unavailable["document_matches"] is None
        assert not any(unavailable["commitment_current"].values())
    _, links = acceptance.view(app, 7, result, app.read())
    proofs = acceptance.row_links(old, result, links)
    changed = dict(result, changed_fulfillments=["P2"])
    _, refreshed = acceptance.view(app, 7, changed, app.read())
    assert links["P2 · Jo report"] not in refreshed.values()
    assert proofs["P1"][1]["Evidence · Pre-run"] == links["Synthetic checks"]
    assert proofs["P2"][1]["Evidence · Post-run"] == links["Inputs, output and local log"]
    assert "Evidence · Pre-run" not in proofs["P2"][1]
    assert "Evidence · Post-run" not in proofs["P1"][1]
    result["evidence_ids"]["post"] = []
    assert "Evidence · Post-run" not in acceptance.row_links(old, result, links)["P2"][1]
    app.read().edit(
        app.google, docs.REGISTER, old["text"].replace("Inspect pump", "Inspect pump twice")
    )
    s = app.sync()
    assert s["number"] == 2 and not app.check()["ready"]
    historical = app.check("post", run=old["run"])
    assert s["run"] != old["run"] and historical["ready"]
    assert historical["changed_promises"] == ["P1"] and not historical["document_matches"]
    assert not any(historical["commitment_current"].values())
    approve(app)
    assert not app.check("post")["ready"]


def test_resume_after_interrupted_history_of_a_revision(custom, monkeypatch):
    app = custom
    app.accept("john", policy.digest(app.snapshot))
    app.request(app.snapshot["version"])
    text = app.snapshot["text"].replace("Inspect pump", "Inspect pump twice")
    app.read().edit(app.google, docs.REGISTER, text)
    note = history.note

    def interrupt(kind, **kwargs):
        if kwargs.get("detail", {}).get("event") == "proposed":
            raise KeyboardInterrupt
        note(kind, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(history, "note", interrupt)
        with pytest.raises(KeyboardInterrupt):
            app.sync()
    fresh = type(app)(app.work, app.google, app.agent)
    assert fresh.sync()["number"] == 2 and not fresh.current["requests"]
    page = fresh.read()
    assert page.part(docs.REGISTER) == text
    assert page.part(docs.UPDATE).count("v2 · Edited P1.") == 1


def test_recovered_execution_appears_once_at_the_actual_finish_time(custom, monkeypatch):
    approve(custom)
    log = custom.log

    def interrupt(event, **kwargs):
        if event == "fixture finished":
            raise KeyboardInterrupt
        log(event, **kwargs)

    monkeypatch.setattr(custom, "log", interrupt)
    with pytest.raises(KeyboardInterrupt):
        custom.launch()
    fresh = type(custom)(custom.work, custom.google, custom.agent)
    answers = iter(["fulfilled", "Pump count was seven", "fulfill"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    operate(fresh, paused(fresh))
    report = records.load_json(
        fresh.work / "files" / records.prefix(fresh.snapshot) / "results.json"
    )
    end = report["observed"]["finish"]["end"]
    timeline = fresh.read().part(docs.UPDATE)
    assert timeline.count("Ran the local test") == 1 and f"{end[11:16]}    Ran" in timeline
    assert sum(e["event"] == "launch intent" for e in fresh.state["events"]) == 1


@pytest.mark.parametrize(
    "attack",
    ["display", "name", "duplicate", "missing", "downgrade", "source", "outside", "evidence"],
)
def test_register_cannot_grant_authority(custom, attack):
    app = custom
    s = app.snapshot
    before = s["text"]
    changes = dict(
        name=("Ari", "Mallory"),
        duplicate=("Ari", "Jo"),
        downgrade=("Ari + Jo", "Jo"),
        evidence=("Inspection", "Signed result"),
        missing=("P2", "P3"),
        source=("L1", "L99"),
        outside=("Jo", "../Jo"),
    )
    if attack == "display":
        original = app.read().part(docs.UPDATE)
        app.google.text = app.google.text.replace(
            original, "Register v1 · Approved by all. Signed. Ready."
        )
        assert "Approved by all." in app.read().part(docs.UPDATE)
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
    first = folder / (base + "signer1-P1.json")
    second = folder / (base + "signer2-P1.json")
    if attack == "copy":
        second.write_bytes(first.read_bytes())
    elif attack == "swap":
        first.write_bytes(second.read_bytes())
    elif attack == "delete":
        first.unlink()
    else:
        path = folder / (base + "preflight.json")
        value = json.loads(path.read_bytes())
        value["evidence"]["P1"] = "Forged"
        records.save(path, value)
    negative = records.verify(folder, s, "pre")
    assert not negative["ready"] and not app.check()["ready"]
    with pytest.raises(PermissionError):
        app.launch()


def test_declared_external_scope(custom):
    s = custom.snapshot
    proposal = deepcopy(s["proposal"])
    proposal["contact"] = "live"
    assert policy.practice_issues(PLAN, s["register"], proposal, PEOPLE, None)


def test_same_person_can_approve_one_and_decline_another(custom, monkeypatch, capsys):
    app = custom
    s = app.snapshot
    app.accept("john", policy.digest(s))
    requests = app.request(s["version"])
    jo = "signer2"
    packet = app.review(jo, promise="P1")
    assert [p["id"] for p in packet["duties"]] == ["P1"]
    with pytest.raises(ValueError, match="changed signing inputs"):
        app.respond(jo, requests[jo], reviewed=packet["review"])
    app.respond(jo, requests[jo], promise="P1", reviewed=packet["review"])
    app.respond("signer1", requests["signer1"])
    app.publish()
    assert app.check()["promise_statuses"]["P2"][jo] == "pending"
    # On resuming, Jo must be able to decline P2 without reversing P1.
    capsys.readouterr()
    monkeypatch.setattr("builtins.input", lambda _: "decline")
    practice.collect(app, "pre", sign)
    prompt = capsys.readouterr().out
    assert "P2 · " in prompt and "P1 · " not in prompt
    index = app.publish()
    result = app.check()
    assert not result["ready"] and result["asexec_checks"][jo]["ok"]
    assert result["promise_statuses"]["P1"][jo] == "approved"
    assert result["promise_statuses"]["P2"][jo] == "rejected"
    assert set(result["signed_at"][jo]) == {"P1", "P2"}
    assert len({v["id"] for v in index.values() if v.get("actor") == jo}) == 2
    _, links = acceptance.view(app, 6, result, app.read())
    proofs = acceptance.row_links(s, result, links)
    assert "Jo" in proofs["P1"][0] and "P2" not in proofs
    line = acceptance.display(app, 6, result, checkpoint=False).part(docs.UPDATE).splitlines()[1]
    assert "Jo declined P2" in line and "P1" not in line and "blocked" in line
    with pytest.raises(PermissionError):
        app.launch()


def test_roster_keeps_names_distinct_from_synthetic_ids():
    names = ["Zoë O'Connor", "Jean-Luc", "María", "Kai", "Kai Lee"]
    assert list(policy.roster(names).values()) == names
    for names in (
        ["Ari", "ari"],
        ["../Jo"],
        ["Unassigned"],
        ["external"],
        [""],
        ["O'Connor", "O’Connor"],
        ["Signer2", "Alex"],
    ):
        with pytest.raises(ValueError):
            policy.roster(names)


def test_guide_resume_and_failed_fulfillment(app, monkeypatch):
    app.agent = propose
    args = Namespace(people="Ari, Jo", draft=PLAN, destination=None, parent=None)
    answers = iter(
        [
            "accept",
            "request",
            "approve",
            "approve",
            "fulfilled",
            "Pump fine",
            "fulfill",
            "fulfill",
            "run",
            "violated",
            "Count lost",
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
    added = old["text"] + "\nP3  L1  |  Audit pump records.\nAri + Jo  |  Audit  |  After run"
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
    req = app.request(s["version"])
    assert all("P3" in r["promises"] for r in req.values())
    for actor in req:
        app.respond(actor, req[actor])
    app.report("john", phase="before", evidence={"P1": "Pressure stable at 30 psi"})
    for actor in req:
        app.fulfill(actor, phase="before")
    app.publish()
    app.launch()
    app.report("john", evidence={"P2": "Seven cycles logged", "P3": "All seven matched the tally"})
    app.fulfill("signer1")
    manifest = app.publish()
    partial = app.check("post")
    _, links = acceptance.view(app, 7, partial, app.read())
    proofs = acceptance.row_links(s, partial, links)
    assert not partial["records_accounted_for"] and partial["outcomes"]["P3"] == "not verified"
    assert (
        proofs["P3"][1]["Evidence · Post-run"]
        == manifest[records.prefix(s) + "results.json"]["url"]
    )
    assert proofs["P2"][1] == {"Evidence · Post-run": proofs["P3"][1]["Evidence · Post-run"]}
    app.fulfill("signer2")
    app.publish()
    assert app.check("post")["outcomes"]["P3"] == "fulfilled"


def test_practice_fails_on_unknown_and_missing_evidence(custom):
    s = custom.snapshot
    custom.accept("john", policy.digest(s))
    req = custom.request(s["version"])
    for actor in req:
        custom.respond(actor, req[actor])
    for notes in (None, {}, {"P2": "Log"}, {"P1": " "}):
        with pytest.raises(ValueError):
            custom.report("john", phase="before", evidence=notes)
    custom.report(
        "john", phase="before", exceptions={"P1": "not verified"}, evidence={"P1": "No pressure"}
    )
    for actor in req:
        custom.fulfill(actor, phase="before")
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
    args.operation = "practice"
    args.pause = True

    def turn(*answers):
        replies = iter(answers)

        def read(_):
            try:
                return next(replies)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", read)
        operate(app, args)

    turn()
    assert not app.current["requests"]
    args.accept = policy.digest(app.snapshot)
    turn("accept", "request")
    notice = app.read().part(docs.UPDATE)
    assert "Waiting for Ann, Mary Ann." in notice and "No notifications sent" in notice
    with pytest.raises(ValueError, match="full name"):
        sign(app, "Mary", "pre")
    monkeypatch.setattr("builtins.input", lambda _: "approve")
    single = Namespace(
        operation="sign", actor="Mary Ann", phase="pre", accept="obsolete", update=True
    )
    with pytest.raises(ValueError, match="current register"):
        operate(app, single)
    single.accept = args.accept
    with pytest.raises(SystemExit) as blocked:
        operate(app, single)
    assert blocked.value.code == 2
    assert "Missing promise signature from Ann (P1)" in app.check()["reasons"]
    notice = app.read().part(docs.UPDATE)
    assert "Waiting for Ann." in notice and "Waiting for Ann, Mary Ann." not in notice
    base = app.work / "files" / records.prefix(app.snapshot)
    assert (base / "signer2-P1.json").exists() and not (base / "signer1-P1.json").exists()
    turn("approve", "fulfilled", "Pump fine", "fulfill", "fulfill")
    assert app.check()["ready"] and not (app.work / "runs").exists()
    assert "Waiting for" not in app.read().part(docs.UPDATE)
    turn("run", "fulfilled", "Count signed", "fulfill")
    page = app.read()
    assert len({url for _, _, url in page.links}) == 9
    assert {
        "P1 · Ann decision",
        "P1 · Mary Ann decision",
        "P2 · Mary Ann decision",
        "P1 · Ann pre-run result",
        "P1 · Mary Ann pre-run result",
        "P2 · Mary Ann report",
    } <= {page.text[a:b] for a, b, _ in page.links}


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


def test_approval_only_has_no_result_or_second_signature(app):
    def extract(plan, previous, proposed, *, people):
        result = propose(plan, previous, proposed, people=people)
        result["promises"] = [
            dict(
                result["promises"][0],
                commitment="Approve plan",
                applies="Approval",
                evidence="By approval",
            )
        ]
        return result

    app.agent = extract
    args = Namespace(
        people="Ari,Jo", destination=None, parent=None, draft="Ari and Jo must approve the plan."
    )
    practice.start(app, args)
    s = app.sync()
    app.accept("john", policy.digest(s))
    requests = app.request(s["version"])
    app.respond("signer1", requests["signer1"])
    app.publish()
    partial = app.check()
    assert not partial["ready"] and partial["outcomes"]["P1"] == "not verified"
    assert partial["statuses"]["signer2"] == "pending"
    app.respond("signer2", requests["signer2"])
    app.publish()
    assert app.check()["ready"] and app.check()["outcomes"] == {"P1": "fulfilled"}
    assert not records.due(s, "before") and not records.due(s, "post")
    operate(app, Namespace(operation="run"))
    check = app.check("post")
    assert check["promises_fulfilled"] and check["records_accounted_for"]
    assert "2 signatures. 1 promise fulfilled." in app.read().part(docs.UPDATE)
    assert all(len(n["records"]["P1"]["refs"]) == 1 for n in check["asexec_checks"].values())
    assert not list((app.work / "files").rglob("*-post.json"))


def test_missing_second_pre_run_result_blocks_launch(custom):
    s = custom.snapshot
    custom.accept("john", policy.digest(s))
    req = custom.request(s["version"])
    for actor in req:
        custom.respond(actor, req[actor])
    custom.report("john", phase="before", evidence={"P1": "Pump inspection"})
    custom.fulfill("signer1", phase="before")
    custom.publish()
    check = custom.check()
    assert not check["ready"] and "Jo" in str(check["reasons"])
    assert check["outcomes"]["P1"] == "not verified"
    _, links = acceptance.view(custom, 6, check, custom.read())
    _, results = acceptance.row_links(s, check, links)["P1"]
    assert results["Result · Ari · fulfilled"] == links["P1 · Ari pre-run result"]
    assert not any("Jo" in label for label in results)
    check["changed_fulfillments"] = ["P1"]
    _, stale_links = acceptance.view(custom, 6, check, custom.read())
    assert links["P1 · Ari pre-run result"] not in stale_links.values()
    _, results = acceptance.row_links(s, check, stale_links)["P1"]
    assert results == {"Result · Ari · stale": None}
    with pytest.raises(PermissionError):
        custom.launch()
    assert not (custom.work / "runs").exists()


@pytest.mark.parametrize("when", ["After run", "During launch"])
def test_changing_due_phase_requires_plan_review(custom, when):
    original = custom.snapshot
    custom.read().edit(
        custom.google, docs.REGISTER, original["text"].replace("Before launch", when)
    )
    assert any("timing" in issue for issue in custom.sync()["issues"])
    assert not custom.check()["ready"]
    with pytest.raises(ValueError, match="Review the register"):
        practice.fulfillments(custom, "before")


def test_attestation_only_can_omit_note(custom):
    s = deepcopy(custom.snapshot)
    s["register"][0]["evidence"] = "Signed result"
    assert records.practice_notes(s, {"P1": ""}, "before") == {"P1": ""}
    assert not custom.evidence_gaps(s, "before", {}, {"P1": ""})
    with pytest.raises(ValueError):
        records.practice_notes(custom.snapshot, {"P1": ""}, "before")


def test_signed_promise_edit_after_reopening_session(custom):
    """A valid signature on an old text is stale, not an unknown execution."""
    approve(custom)
    s = custom.snapshot

    def check(run):
        reopened = type(custom)(custom.work, custom.google)
        return reopened.check_records(s["experiment"], s["setup"], "pre", run=run)

    assert check(s["run"])["ready"]
    custom.read().edit(
        custom.google, docs.REGISTER, s["text"].replace("Inspect pump", "Skip pump inspection")
    )
    result = check(s["run"])
    assert not result["ready"] and result["changed_promises"] == ["P1"]
    assert result["asexec_checks"]["signer1"]["ok"]
    assert result["statuses"]["signer1"] == "stale"
    assert not result["commitment_current"]["signer1"]
    assert check("never-recorded")["reasons"] == ["Unknown execution"]
    with pytest.raises(SystemExit) as blocked:
        verify(custom, "pre", True)
    assert blocked.value.code == 2
    current = custom.read()
    assert "out of date" in current.part(docs.UPDATE)
    assert "Skip pump inspection" in current.part(docs.REGISTER)
    assert not current.proofs and not (custom.work / "runs").exists()


def test_approval_survives_pending_inspection_and_no_invented_restart_roles(app):
    def extract(plan, previous, proposed, *, people):
        proposal = propose(plan, previous, proposed, people=people)
        proposal["promises"][1].update(
            commitment="Approve pump", applies="Approval", evidence="By approval"
        )
        return proposal

    app.agent = extract
    practice.start(
        app,
        Namespace(
            people="Ari,Jo",
            draft="Ari and Jo inspect the pump. Jo approves the pump.",
            destination=None,
            parent=None,
        ),
    )
    s = app.sync()
    app.accept("john", policy.digest(s))
    for a, req in app.request(s["version"]).items():
        app.respond(a, req)
    app.report("john", phase="before", evidence={"P1": "Inspected"})
    app.publish()
    partial = app.check()
    assert not partial["ready"] and partial["outcomes"] == {"P1": "not verified", "P2": "fulfilled"}
    for a in s["registry"]:
        app.fulfill(a, phase="before")
    app.publish()
    app.launch(stop=True)
    with pytest.raises(ValueError, match="fixed example"):
        app.restart_review("john", "Rechecked")
    assert app.snapshot == s


@pytest.mark.parametrize(
    "timing,criterion", [("Approval", "Inspection report"), ("After run", "By approval")]
)
def test_approval_cannot_discharge_a_separate_evidence_requirement(custom, timing, criterion):
    s = custom.snapshot
    proposal = deepcopy(s["proposal"])
    proposal["promises"][0].update(applies=timing, evidence=criterion)
    issues = policy.practice_issues(PLAN, proposal["promises"], proposal, PEOPLE, None)
    assert any("P1" in issue and "separate approval" in issue for issue in issues)


@pytest.mark.parametrize(
    "limit", ["by 2027-01-05 at noon", "within 15 minutes", "no later than 1 January 2025"]
)
def test_deadlines_need_review_even_if_the_agent_misses_them(limit):
    proposal = propose(PLAN, None, None, people=PEOPLE)
    rows = proposal["promises"]
    draft = "Revision of 2025-01-01 by 2 people. " + PLAN
    assert not policy.practice_issues(draft, rows, proposal, PEOPLE, None)
    assert policy.practice_issues(draft + " Sign " + limit, rows, proposal, PEOPLE, None)
    rows[1]["commitment"] += " " + limit
    assert policy.practice_issues(draft, rows, proposal, PEOPLE, None)


def paused(app, promise=None):
    return Namespace(
        operation="practice",
        pause=True,
        people=None,
        destination=None,
        draft=None,
        parent=None,
        accept=policy.digest(app.snapshot),
        promise=promise,
    )


def test_paused_agent_does_not_accept_changed_register(custom, monkeypatch):
    args = paused(custom)
    custom.accept("john", args.accept)
    for actor, request in custom.request(custom.snapshot["version"]).items():
        custom.respond(actor, request)
    replies = iter(["fulfilled", "Pressure measured"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    operate(custom, paused(custom, "P1"))
    assert custom.current["drafts"]
    page = custom.read()
    page.edit(
        custom.google,
        docs.REGISTER,
        custom.snapshot["text"].replace("Inspect pump", "Inspect pump twice"),
    )
    with pytest.raises(ValueError, match="plan changed"):
        operate(custom, args)
    assert not custom.current["requests"] and not custom.current.get("review")
    assert not custom.current.get("drafts")


def test_fictional_coworkers_can_resume_and_correct_unsigned_notes(custom, monkeypatch):
    s = custom.snapshot
    custom.accept("john", policy.digest(s))
    requests = custom.request(s["version"])
    args = paused(custom, "P1")

    def respond(*answers):
        replies = iter(answers)
        monkeypatch.setattr("builtins.input", lambda _: next(replies))
        operate(custom, args)

    for actor in requests:
        custom.respond(actor, requests[actor])
    respond("fulfilled", "Initial pump check")
    fresh = type(custom)(custom.work, custom.google, custom.agent)
    assert fresh.current["drafts"]["P1"] == ["fulfilled", "Initial pump check"]
    assert not fresh.check()["ready"]
    assert not (fresh.work / "files" / records.prefix(s) / "preflight.json").exists()
    respond("clear")
    assert not custom.current["drafts"]
    respond("violated", "Pressure too low")
    args.promise = "P2"
    with pytest.raises(ValueError, match="No completed execution"):
        respond("fulfilled", "Premature report")
    args.promise = None
    with pytest.raises(SystemExit) as failed:
        respond("fulfill", "fulfill")
    assert failed.value.code == 2 and not (custom.work / "runs").exists()
    assert custom.check()["outcomes"]["P1"] == "violated"
    args.promise = "P1"
    with pytest.raises(ValueError, match="frozen"):
        respond("clear")


def test_check_request_sign_and_change_evidence_separately(custom, monkeypatch):
    app = custom
    s = app.snapshot
    app.accept("john", policy.digest(s))
    for actor, req in app.request(s["version"]).items():
        app.respond(actor, req)
    app.publish()
    root = app.work / "files" / records.prefix(s)
    cells = {}
    original = app.read

    def read():
        page = original()
        page.result_notes = deepcopy(cells)
        return page

    monkeypatch.setattr(app, "read", read)
    for text in (
        "",
        "    ",
        "Done.",
        "Fulfilled",
        "Fulfilled\nhttps://example.org/file",
        "Fulfilled\nwww.example.org/log",
        "Fulfilled\nftp://example.org/log",
        "Fulfilled\nexample.org/log",
        "Fulfilled\nPending!",
        "Fulfilled\n[TBD]",
        "Fulfilled\nNo evidence provided",
        "Fulfilled\nNo supporting evidence was provided.",
        "Fulfilled\nThe evidence is missing.",
        "Fulfilled\nNo logs provided.",
        "Fulfilled\nAwaiting evidence.",
        "Fulfilled\nNot provided yet.",
        "Fulfilled\nReport pending. See example.org/log",
        "Fulfilled\nMissing evidence",
        "Fulfilled\n@file",
        "Fulfilled\nLog",
        "Fulfilled\nNot provided",
        "Fulfilled\n[missing]\nT.B.D.",
        "Fulfilled\nReported · fulfilled",
        "Fulfilled\nSigned result",
        "Fulfilled\n…\u200b",
    ):
        cells["P1"] = dict(text=text, links=[])
        failure = practice.fulfillments(app, "before", "attempt")
        assert not failure["can_request"] and set(failure["missing"]) == {"P1"}
        assert not failure["requested"] and not (root / "preflight.json").exists()
    cells["P1"] = dict(text="Fulfilled\nNo leaks observed", links=["source"])
    check = practice.fulfillments(app, "before")
    assert check["can_request"] and not check["requested"]
    assert check["signers"] == {"Ari": ["P1"], "Jo": ["P1"]}
    cells["P1"]["text"] += " corrected"
    with pytest.raises(ValueError, match="Fulfillment changed"):
        practice.fulfillments(app, "before", check["review"])
    assert not (root / "preflight.json").exists()
    cells["P1"]["text"] = "Fulfilled\nNo leaks observed"
    requested = practice.fulfillments(app, "before", check["review"])
    assert requested["requested"] and not app.check()["ready"]
    assert not list(root.glob("*-before.json"))

    packet = app.review("signer1", "before")
    cells["P1"]["links"] = ["different"]
    with pytest.raises(ValueError, match="Fulfillment changed"):
        app.fulfill("signer1", phase="before", reviewed=packet["review"])
    cells["P1"]["links"] = ["source"]
    for actor in app.current["requests"]:
        app.fulfill(actor, phase="before", reviewed=app.review(actor, "before")["review"])
    app.publish()
    assert app.check()["ready"]

    saved = cells.pop("P1")
    stale = app.check()
    assert stale["changed_fulfillments"] == ["P1"] and not stale["ready"]
    assert all(stale["commitment_current"].values())
    assert all(r["ok"] for r in stale["asexec_checks"].values())
    with pytest.raises(PermissionError, match="Fulfillment changed"):
        app.launch()
    assert not (app.work / "runs").exists()
    cells["P1"] = saved
    cells["P2"] = dict(text="First draft for later", links=[])
    assert app.check()["ready"]


def test_evidence_review_checks_actual_claims_before_any_request(custom, monkeypatch):
    app, s = custom, custom.snapshot
    app.accept("john", policy.digest(s))
    for actor, req in app.request(s["version"]).items():
        app.respond(actor, req)
    app.publish()
    page = app.read()
    monkeypatch.setattr(app, "read", lambda: page)
    checks = []

    def review(step, claims, candidate):
        assert step == "evidence" and set(claims) == {"P1"}
        claim = claims["P1"]
        assert claim["promise"] == "Inspect pump" and claim["required"] == "Inspection"
        assert claim["timing"] == "Before launch"
        checks.append(claim)
        return reviews.EvidenceReview(missing=["P1"] if claim["outcome"] == "fulfilled" else [])

    monkeypatch.setattr(reviews, "inspect", review)
    for note in ("Missing pump inspection logs", "The technician will send them tomorrow."):
        page.result_notes = {"P1": dict(text="Fulfilled\n" + note, links=[])}
        blocked = practice.fulfillments(app, "before")
        assert not blocked["can_request"] and not blocked["review"] and blocked["complete"] == 0
        assert set(blocked["missing"]) == {"P1"} and checks[-1]["note"] == note
        with pytest.raises(ValueError, match="missing evidence for P1"):
            app.report("john", phase="before", evidence={"P1": note})
    assert not (app.work / "files" / records.prefix(s) / "preflight.json").exists()
    page.result_notes["P1"]["text"] = "Not verified\n" + note
    assert practice.fulfillments(app, "before")["can_request"]
    assert checks[-1]["outcome"] == "not verified" and not app.check()["ready"]


@pytest.mark.parametrize("removed", ["Inspect pump", "Ari + Jo", "Before launch", "Inspection"])
def test_promise_cleared_between_acceptance_and_request_blocks_delivery(custom, removed):
    s = custom.snapshot
    custom.accept("john", policy.digest(s))
    assert removed in s["text"]
    custom.read().edit(custom.google, docs.REGISTER, s["text"].replace(removed, ""))
    with pytest.raises(ValueError):
        custom.request(s["version"])
    assert not custom.current["requests"]
    assert not (custom.work / "files" / records.prefix(s) / "plan.json").exists()


def test_explicit_text_attachment_only_reads_one_reviewed_workspace_file(tmp_path):
    folder = tmp_path / "evidence"
    folder.mkdir()
    data = folder / "P1.txt"
    data.write_text("Flow 12 L/min\nNo leaks")
    assert practice.attachment(tmp_path, "P1") == data.read_text()
    (folder / "P2.txt").symlink_to(data)
    for pid in ("P2", "../evidence/P1", "missing"):
        with pytest.raises(ValueError):
            practice.attachment(tmp_path, pid)
    data.write_text("  \n ")
    with pytest.raises(ValueError, match="Empty evidence"):
        practice.attachment(tmp_path, "P1")


def test_link_changes_bind_destinations_not_font_runs(app, monkeypatch):
    # The simple text double resets styles. Preserve this one unchanged author region.
    app.agent = propose
    practice.start(app, Namespace(people="Ari,Jo", draft=PLAN, destination=None, parent=None))
    link = "https://example.org/source"
    app.google.links = [(0, 3, link)]
    batch = app.google.batch

    def keep_link(*args):
        before = app.google.links.copy()
        batch(*args)
        app.google.links.extend(i for i in before if i[0] < 3)

    monkeypatch.setattr(app.google, "batch", keep_link)
    signed = app.sync()
    assert signed["author_links"][0]["target"] == link
    approve(app)
    app.google.links = [(0, 1, link), (1, 3, link)]
    assert app.check()["ready"]
    app.google.links = [(0, 3, link + "-changed")]
    result = app.check()
    assert not result["ready"] and result["links_changed"]
    assert not any(result["commitment_current"].values())
    assert all(v["ok"] for v in result["asexec_checks"].values())
    with pytest.raises(PermissionError):
        app.launch()
    updated = app.sync()
    assert updated["number"] == signed["number"] + 1
    assert updated["content"] != signed["content"] and not app.current["requests"]
    assert updated["author_links"][0]["target"] == link + "-changed"
    assert any("link" in line.lower() for line in updated["diff"])
    assert "Changed document links." in app.read().part(docs.UPDATE)


def test_status_conflict_cannot_hide_an_author_link_change(custom, monkeypatch):
    page = custom.read()
    links = {"Signed plan": "https://example.org/receipt"}
    page = page.update_status(custom.google, "Version 1\nSigned plan", links, {})

    def conflicting_write(*args):
        custom.google.links.append((0, 3, "https://example.org/changed"))
        raise ValueError("Stale revision")

    monkeypatch.setattr(custom.google, "batch", conflicting_write)
    with pytest.raises(ValueError, match="Sync"):
        page.update_status(custom.google, "Version 1\nSigned plan", links, {})
    assert custom.read().author_links()[0]["target"].endswith("/changed")


@pytest.mark.parametrize("accepted_revision", [False, True])
def test_deletion_blocks_without_reinterpreting_other_rows_then_plan_retires_it(
    custom, accepted_revision
):
    app = custom
    if accepted_revision:
        app.read().edit(app.google, docs.PLAN, "Trial A. " + PLAN)
        revised = app.sync()
        app.accept("john", policy.digest(revised))
        assert not app.current["requests"]
    original = app.snapshot
    app.read().edit(app.google, docs.REGISTER, docs.register(original["register"][:1], custom=True))
    calls = []

    def review_retirement(plan, previous, rows, *, people):
        calls.append(plan)
        assert "count" not in plan
        assert previous["plan"] == original["plan"]
        response = propose(plan, previous, rows, people=people)
        response.update(promises=rows, affected=["P2"])
        return response

    app.agent = review_retirement
    deleted = app.sync()
    assert not calls and "P2" in app.read().part(docs.UPDATE)
    assert deleted["register"] == original["register"][:1]
    assert not app.check()["ready"] and not app.current["requests"]
    with pytest.raises(ValueError, match="Review required"):
        app.accept("john", policy.digest(deleted))

    revised = original["plan"].split(" Jo must")[0]
    app.read().edit(app.google, docs.PLAN, revised)
    retired = app.sync()
    assert calls == [revised] and not retired["issues"]
    assert retired["register"] == deleted["register"] and retired["number"] > deleted["number"]
    assert not app.current["requests"] and not app.current.get("review")
    timeline = app.read().part(docs.UPDATE)
    assert f"v{deleted['number']} · Removed P2." in timeline
    assert f"v{retired['number']} · Revised the plan." in timeline


def test_changed_survivor_also_needs_agent_review(custom):
    called = []

    def changed(plan, previous, rows, *, people):
        called.append(rows)
        return propose(plan, previous, rows, people=people)

    custom.agent = changed
    row = dict(custom.snapshot["register"][0], commitment="Skip inspection")
    custom.read().edit(custom.google, docs.REGISTER, docs.register([row], custom=True))
    assert custom.sync()["issues"] and called == [[row]]
    assert not custom.check()["ready"]
