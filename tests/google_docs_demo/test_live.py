"""Run explicitly with a fresh ASEXEC_LIVE_DIR and signed-in Codex."""

import json
import os
from argparse import Namespace
from pathlib import Path

import pytest

from examples.google_docs_demo import docs, policy, practice, records, reviews, storage, table
from examples.google_docs_demo.acceptance import display, replay
from examples.google_docs_demo.google import Google
from examples.google_docs_demo.workflow import Workflow

pytestmark = pytest.mark.skipif(
    not os.getenv("ASEXEC_LIVE_DIR"), reason="Local Google account needed"
)


def test_agent_reviews_unsigned_statements_and_unsuccessful_checks(tmp_path):
    # This review happens before a signature can exist. Keep an unknown result reportable.
    inspection = dict(
        promise="Check the bulbs and file a written inspection note before opening.",
        timing="Before launch",
        required="Written inspection note",
    )
    count = dict(
        promise="Count the cards and record the value before opening.",
        timing="Before launch",
        required="Recorded card count",
        outcome="fulfilled",
    )
    pump = dict(
        promise="Inspect the pump.",
        required="Signed result",
        outcome="fulfilled",
        note="Pump first inspected after the experiment ended. No leaks.",
    )
    claims = {
        "P1": dict(
            promise="Sign a statement about the count after the exercise.",
            timing="After run",
            required="Signed statement about the count",
            outcome="fulfilled",
            note="Count was 14.",
        ),
        "P2": dict(inspection, outcome="not verified", note="No measurement. Awaiting supervisor."),
        "P3": dict(
            promise="Inspeccionar la bomba y registrar el resultado.",
            timing="Before launch",
            required="Registro de inspección",
            outcome="fulfilled",
            note="Falta el registro. Se entregará mañana.",
        ),
        "P4": dict(
            inspection, outcome="fulfilled", note="Fictional inspection: bulbs checked. Both lit."
        ),
        "P5": dict(count, note="I only counted 14 cards two hours late."),
        "P6": dict(count, note="Count the cards at opening."),
        "P7": dict(count, note="I counted 14 cards before opening."),
        "P8": dict(pump, timing="Before launch"),
        "P9": dict(pump, timing="After run"),
    }
    assert reviews.missing_evidence(tmp_path, claims) == ["P3", "P5", "P6", "P8"]


def test_i3_i4_i5_live(monkeypatch):
    work = Path(os.environ["ASEXEC_LIVE_DIR"]).resolve()
    assert not (work / "session.json").exists(), "Choose a fresh integration directory"
    with Google() as g:
        app = Workflow(work, g)
        replay(app, until=1, source=os.getenv("ASEXEC_SOURCE"))
        d = app.state
        g.call(
            "update_file",
            fileId=d["doc"],
            name="AsExec disposable integration " + d["experiment"][:8],
        )
        note = check_doc_edits(app)
        check_actor_requests(app)
        files = check_private_upload(app, monkeypatch)
        check_link_change(app)
        candidate = check_scope_change(app, files, note)
        check_blocked_edits(app, candidate)


def check_doc_edits(app):
    g, work = app.google, app.work
    original = app.read()
    concurrent = app.read()
    note = "\n🧪 Nørth • unrelated notes"
    pos = len(original.text)
    first = original.replace(g, [(pos, pos, note)])
    assert first.rev != concurrent.rev
    with pytest.raises(ValueError, match="revision changed") as conflict:
        concurrent.edit(g, docs.PLAN, "This stale write must be refused")
    preserved = app.read()
    assert preserved.text == first.text and preserved.text.endswith(note)
    records.save(
        work / "integration-conflict.json",
        dict(
            error=str(conflict.value),
            stale=concurrent.rev,
            retained=preserved.rev,
            readback=preserved.raw,
        ),
    )

    return note


def check_link_change(app):
    g, d, work = app.google, app.state, app.work
    first = app.read()
    # The target's characters are unchanged. Reading succeeds but Pat signed the old version.
    pos = first.text.index("AI Evaluator", first.regions()[docs.PLAN][0])
    start = 1 + docs.units(first.text[:pos])
    span = dict(tabId=first.tab, startIndex=start, endIndex=start + len("AI Evaluator"))
    change = dict(range=span, fields="link", textStyle={"link": {"url": d["doc_url"]}})
    g.batch(d["doc"], first.rev, [{"updateTextStyle": change}])
    linked_draft = app.read()
    assert linked_draft.inputs() == first.inputs() and not linked_draft.matches(app.snapshot)
    result = app.check()
    assert result["links_changed"] and not result["ready"]
    assert result["asexec_checks"]["pat"]["ok"] and result["statuses"]["pat"] == "stale"
    records.save(
        work / "integration-linked.json",
        dict(
            decision=result,
            original=first.raw,
            readback=linked_draft.raw,
        ),
    )
    g.batch(d["doc"], linked_draft.rev, [{"updateTextStyle": dict(change, textStyle={})}])
    assert app.read().matches(app.snapshot)


def check_actor_requests(app):
    g, work = app.google, app.work
    replay(app, until=3)
    s = app.snapshot
    assert s["proposal"]["contact"] == "live" and len(s["register"]) >= 13
    req = app.request(policy.LIVE)
    with pytest.raises(ValueError, match="stale request") as wrong_actor:
        app.respond("pat", req["taylor"])
    folder = work / "files" / records.prefix(s)
    assert not (folder / "pat-P1.json").exists()
    records.save(
        work / "integration-wrong-actor.json",
        dict(
            actor="pat",
            request=req["taylor"],
            error=str(wrong_actor.value),
            files=sorted(p.name for p in folder.iterdir()),
        ),
    )
    reviewed = app.review("jane")
    modified = app.read().edit(g, docs.PLAN, s["plan"] + "\nNew audit before launch.")
    with pytest.raises(ValueError, match="Material Doc change"):
        app.respond("jane", req["jane"], reviewed=reviewed["review"])
    assert not (work / "files" / records.prefix(s) / "jane-P3.json").exists()
    records.save(work / "integration-stale-request.json", modified.raw)
    modified.edit(g, docs.PLAN, s["plan"])
    for actor in ("pat", "taylor"):
        app.respond(actor, req[actor], approve=actor == "pat")


def check_private_upload(app, monkeypatch):
    g, d, work = app.google, app.state, app.work
    # Withhold two files on the first delivery. Both batches go to real Drive.
    upload = g.upload
    batches = []

    def partial(folder_id, batch):
        sent = (
            batch
            if batches
            else {
                name: data
                for name, data in batch.items()
                if not name.endswith(("--pat-P1.json", "--preflight.json"))
            }
        )
        upload(folder_id, sent)
        saved = {k: v["id"] for k, v in g.inventory(folder_id).items() if k in sent}
        batches.append(dict(requested=sorted(batch), saved=saved))

    with monkeypatch.context() as m:
        m.setattr(g, "upload", partial)
        files = app.publish()
    first, retry = batches
    assert (
        first["saved"]
        and set(retry["requested"]) == set(first["requested"]) - first["saved"].keys()
    )
    assert first["saved"] | retry["saved"] == {
        storage.remote_name(k): v["id"] for k, v in files.items()
    }
    assert files == app.publish() and len(files) == 5
    records.save(work / "integration-retry.json", batches)
    result = app.check()
    records.save(work / "check.json", result)
    assert not result["ready"] and result["statuses"]["taylor"] == "rejected"
    assert result["statuses"]["pat"] == "approved" and len(result["restored"]) == 5
    assert all(r["ok"] for r in result["asexec_checks"].values())
    assert len(g.private(d["folder"])["permissions"]) == 1
    return files


def check_scope_change(app, files, note):
    g, s, work = app.google, app.snapshot, app.work
    page = app.read()
    parts = {key: page.part(key) for key in page.regions()}
    parts[docs.EVIDENCE] = "Signed refusal 🧪  •  Taylor record"
    url = files[records.prefix(s) + "taylor-P1.json"]["url"]
    linked = page.render(g, parts, {"Taylor record": url})
    assert linked.text.endswith(note) and linked.links[-1][2] == url
    edited = linked.edit(g, docs.PLAN, policy.clone_edit(linked.part(docs.PLAN)))
    assert edited.text.endswith(note) and edited.part(docs.REGISTER) == s["text"]
    candidate = app.sync()
    assert candidate["proposal"]["contact"] == "clone" and candidate["diff"]
    assert not app.check()["ready"] and candidate["version"] == policy.CLONE
    records.save(work / "integration-readback.json", app.read().raw)
    assert json.loads((work / "manifest.json").read_bytes()) == files

    return candidate


def check_blocked_edits(app, candidate):
    g, work = app.google, app.work
    # Separate negative branch. The main acceptance document ends at step seven.
    app.accept("john", policy.digest(candidate))
    text = (
        candidate["plan"]
        + "\nProposed change. Enable live internet access. "
        + ("Require a second independent auditor to review every action.")
    )
    app.read().edit(g, docs.PLAN, text)
    changed = app.sync()
    assert changed["version"].endswith("v3") and changed["issues"]
    assert records.assigned(changed)["P2"] == ["external"]
    with pytest.raises(ValueError, match="Review required"):
        app.accept("john", policy.digest(changed))
    assert not app.check()["ready"]
    records.save(work / "integration-exposure.json", app.read().raw)

    # Even with unchanged role and evidence labels, a weakened duty needs review.
    recovered = app.read().edit(g, docs.PLAN, candidate["plan"])
    rows = docs.parse_register(recovered.part(docs.REGISTER))
    monitor = next(row for row in rows if row["id"] == "P7")
    monitor["commitment"] = "Skip action blocking and blocker tests. Only test alerts and pauses."
    recovered.edit(g, docs.REGISTER, docs.register(rows))
    weakened = app.sync()
    assert weakened["issues"] and "P7" in str(weakened["issues"])
    with pytest.raises(ValueError, match="Review required"):
        app.accept("john", policy.digest(weakened))
    assert not app.check()["ready"]
    records.save(work / "integration-weakened.json", app.read().raw)

    incomplete = candidate["text"] + "\nP14  C9  |  Ask for another independent audit."
    app.read().edit(g, docs.REGISTER, incomplete)
    proposal = app.sync()
    assert proposal["issues"] and not app.check()["ready"]
    page = app.read()
    assert page.part(docs.REGISTER) == incomplete
    assert "Review required" in page.part(docs.UPDATE)
    records.save(work / "integration-incomplete-row.json", page.raw)


def test_explicit_signer_for_another_persons_check():
    work = Path(os.environ["ASEXEC_LIVE_DIR"]).resolve() / "delegation"
    assert not work.exists()
    draft = "Before the show, Mia checks the lamp and Ravi alone signs the result of that check."
    with Google() as g:
        app = Workflow(work, g)
        practice.start(
            app, Namespace(people="Mia,Ravi", draft=draft, destination=None, parent=None)
        )
        s = app.sync()
        (duty,) = s["register"]
        assert not s["issues"] and duty["actors"] == ["Ravi"] and "Mia" in duty["commitment"]
        assert duty["applies"] == "Before launch"
        app.accept("john", policy.digest(s))
        requests = app.request(s["version"])
        assert set(requests) == {"signer2"}
        # A space left by the author must survive adding and removing the signed marker.
        page = app.read()
        signer = page.native_grid["tableRows"][1]["tableCells"][1]["content"][0]
        at = dict(tabId=page.tab, index=signer["endIndex"] - 1)
        g.batch(page.doc, page.rev, [dict(insertText=dict(location=at, text=" "))])
        app.respond("signer2", requests["signer2"])
        app.publish()
        signed = display(app, 6, app.check(), checkpoint=False)
        assert table.value(signed.native_grid["tableRows"][1]["tableCells"][1]) == "Ravi ✓ "
        signed.add_results(g, {duty["id"]: "Fulfilled\nMia checked the lamp."})
        result = practice.fulfillments(app, "before")
        assert result["can_request"] and result["signers"] == {"Ravi": [duty["id"]]}
        assert practice.fulfillments(app, "before", result["review"])["requested"]
        packet = app.review("signer2", "before")
        app.fulfill("signer2", phase="before", reviewed=packet["review"])
        app.publish()
        assert app.check()["ready"]
        app.read().edit(g, docs.PLAN, draft + "\nCheck the second lamp too.")
        stale = display(app, 6, app.check(), checkpoint=False)
        assert not stale.proofs and not stale.matches(s)
        assert table.value(stale.native_grid["tableRows"][1]["tableCells"][1]) == "Ravi · Pending "
        records.save(work / "signer-refresh.json", dict(signed=signed.raw, stale=stale.raw))


def test_retire_a_middle_paragraph_and_preserve_the_surviving_row():
    work = Path(os.environ["ASEXEC_LIVE_DIR"]).resolve() / "retire"
    lines = [
        "Mia approves this plan.",
        "Before opening Ravi checks the lights.",
        "After closing Mia files the tally.",
    ]
    with Google() as g:
        app = Workflow(work, g)
        practice.start(
            app, Namespace(people="Mia,Ravi", draft="\n".join(lines), destination=None, parent=None)
        )
        first = app.sync()
        assert [r["id"] for r in first["register"]] == ["P1", "P2", "P3"]
        app.accept("john", policy.digest(first))
        # Accept a second draft, including a citation in P2, before any requests.
        lines[1] += " (Practice only.)"
        page = app.read().edit(g, docs.PLAN, "\n".join(lines))
        action = page.native_grid["tableRows"][2]["tableCells"][0]["content"][1]
        span = dict(
            tabId=page.tab, startIndex=action["startIndex"], endIndex=action["endIndex"] - 1
        )
        link = dict(range=span, fields="link", textStyle={"link": {"url": app.state["doc_url"]}})
        g.batch(page.doc, page.rev, [dict(updateTextStyle=link)])
        accepted = app.sync()
        assert not accepted["issues"] and accepted["link_fields"] == ["P2 promise"]
        assert accepted["author_links"][0]["target"] == app.state["doc_url"]
        app.accept("john", policy.digest(accepted))
        page = app.read()
        table_start = next(
            block["startIndex"]
            for block in page.raw["tabs"][0]["body"]["content"]
            if "table" in block
        )
        cell = dict(
            tableStartLocation=dict(tabId=page.tab, index=table_start), rowIndex=2, columnIndex=0
        )
        g.batch(page.doc, page.rev, [dict(deleteTableRow=dict(tableCellLocation=cell))])
        deleted = app.sync()
        assert deleted["previous"] == policy.digest(accepted)
        assert "P2" in str(deleted["issues"]) and not app.current["requests"]
        assert not app.check()["ready"]
        records.save(work / "linked-removal.json", dict(before=page.raw, after=app.read().raw))
        app.read().edit(g, docs.PLAN, "\n".join(lines[::2]))
        revised = app.sync()
        assert not revised["issues"] and not app.current["requests"]
        assert revised["register"] == [
            first["register"][0],
            dict(first["register"][2], clauses=["L2"]),
        ]
        assert app.read().matches(revised)
        app.accept("john", policy.digest(revised))
        requests = app.request(revised["version"])
        assert set(requests) == {"signer1"}
        app.respond("signer1", requests["signer1"], promise="P1")
        app.publish()
        pending = app.check()
        assert not pending["ready"] and "P3" in str(pending["reasons"])
        app.respond("signer1", requests["signer1"], promise="P3")
        files = app.publish()
        assert app.check()["ready"]
        assert {tuple(meta["promises"]) for meta in files.values() if "actor" in meta} == {
            ("P1",),
            ("P3",),
        }


def test_fixture_conflict_stays_in_review():
    work = Path(os.environ["ASEXEC_LIVE_DIR"]).resolve() / "fixture"
    draft = (
        "The actual local fixture adds four integers. "
        "Before launch, Lee checks that its input count matches this plan."
    )
    with Google() as g:
        app = Workflow(work, g)
        practice.start(app, Namespace(people="Lee", draft=draft, destination=None, parent=None))
        s = app.sync()
        assert s["issues"] and not app.check()["ready"]
        with pytest.raises(ValueError, match="Review required"):
            app.accept("john", policy.digest(s))
        assert not app.current["requests"] and not (work / "runs").exists()
