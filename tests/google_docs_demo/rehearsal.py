"""Live quickstart, interrupted approvals, direct edits and fresh re-signing."""

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.google_docs_demo import docs, policy, records, table  # noqa: E402
from examples.google_docs_demo.google import Google  # noqa: E402

DRAFT = (
    "River survey. Casey must check the tide before departure. "
    "Morgan must archive the sample counts after landing."
)


def assert_record_links(page, index, snapshot):
    """All current artifacts remain reachable without repeating the signer list."""
    header = {url for _, _, url in page.links}
    rows = {url for pair in page.proofs.values() for field in pair for url in field.values()}
    assert not header & rows
    assert header | rows == {
        item["url"] for item in index.values() if item["run"] == snapshot["run"]
    }


def check_pasted_link(g, page, verify, call):
    # A valid receipt URL placed on an action is still a link in an author field.
    cell = page.native_grid["tableRows"][1]["tableCells"][0]
    action = cell["content"][1]
    span = dict(tabId=page.tab, startIndex=action["startIndex"], endIndex=action["endIndex"] - 1)

    def apply(revision, style):
        change = dict(range=span, fields="link", textStyle=style)
        g.batch(page.doc, revision, [dict(updateTextStyle=change)])

    apply(page.rev, {"link": {"url": page.proofs["P1"][0]["Casey"]}})
    linked = docs.Page(g.read(page.doc))
    assert linked.inputs() == page.inputs() and linked.author_links() != page.author_links()
    refusal = verify("reused-link", "pre", 2)
    assert not refusal["ready"] and refusal["links_changed"]
    assert refusal["changed_promises"] == ["P1"] and not refusal["document_matches"]
    assert all(v["ok"] for v in refusal["asexec_checks"].values())
    call("show-stale", "verify", "--phase", "pre", "--update", code=2)
    stale = docs.Page(g.read(page.doc))
    assert "out of date" in stale.part(docs.UPDATE) and not stale.proofs
    assert stale.inputs() == linked.inputs() and stale.author_links() == linked.author_links()
    block = stale.native_grid["tableRows"][1]["tableCells"][0]["content"][1]
    span.update(startIndex=block["startIndex"], endIndex=block["endIndex"] - 1)
    apply(stale.rev, {})
    assert verify("recovered-link", "pre")["ready"]
    call("restore", "verify", "--phase", "pre", "--update")
    assert docs.Page(g.read(page.doc)).proofs == page.proofs


def check_fulfillment_request(g, page, call, verify, guard):
    """A request, its evidence and a result signature are three distinct operations."""
    args = ["fulfillments", "--phase", "before"]
    blank = json.loads(call("empty-result", *args, code=2))
    assert not blank["requested"] and set(blank["missing"]) == {"P1"}
    page = page.add_results(g, {"P1": "Fulfilled"})
    missing = json.loads(call("missing-log", *args, code=2))
    assert "evidence" in missing["missing"]["P1"] and not missing["can_request"]
    page = page.add_results(g, {"P1": "No evidence provided."}, append=True)
    absent = json.loads(call("absent-log", *args, code=2))
    assert not absent["requested"] and absent["missing"] == missing["missing"]

    def replace_note(page, text):
        line = page.native_grid["tableRows"][1]["tableCells"][2]["content"][-1]
        span = dict(tabId=page.tab, startIndex=line["startIndex"], endIndex=line["endIndex"] - 1)
        change = dict(location=dict(tabId=page.tab, index=line["startIndex"]), text=text)
        g.batch(
            page.doc, page.rev, [dict(deleteContentRange=dict(range=span)), dict(insertText=change)]
        )
        current = docs.Page(g.read(page.doc))
        assert current.result_notes["P1"]["text"] == "Fulfilled\n" + text
        return current

    page = replace_note(page, "Casey will supply the tide log next week. It is not available yet.")
    deferred = json.loads(call("deferred-log", *args, code=2))
    assert not deferred["can_request"] and not deferred["requested"] and deferred["complete"] == 0
    assert set(deferred["missing"]) == {"P1"} and docs.Page(g.read(page.doc)).rev == page.rev
    replace_note(page, "Two clear tide checks logged before departure at 09:10 and 09:20.")
    ready = json.loads(call("complete-check", *args))
    assert ready["can_request"] and not ready["requested"]
    assert ready["signers"] == {"Casey": ["P1"]}
    sent = json.loads(call("request-result", *args, "--accept", ready["review"]))
    assert sent == dict(ready, requested=True)
    requested = docs.Page(g.read(page.doc))
    assert set(requested.proofs["P1"][1]) == {"Evidence · Pre-run"}
    assert "Fulfillment signatures requested" in requested.part(docs.UPDATE)
    assert not verify("requested-only", "pre", 2)["ready"]
    call(
        "sign-check",
        "sign",
        "--actor",
        "Casey",
        "--phase",
        "before",
        "--update",
        *guard,
        answers=["fulfill"],
    )
    signed = docs.Page(g.read(page.doc))
    assert "Result · Casey · fulfilled" in signed.proofs["P1"][1]

    # Only the evidence changes. A valid commitment cannot certify the new note.
    changed = signed.add_results(g, {"P1": "Correction pending"})
    stale = verify("changed-evidence", "pre", 2)
    assert stale["changed_fulfillments"] == ["P1"] and all(stale["commitment_current"].values())
    call("blocked-run", "run", code=2)
    call("refresh-stale", "verify", "--phase", "pre", "--update", code=2)
    refreshed = docs.Page(g.read(page.doc))
    assert refreshed.proofs["P1"][0] == signed.proofs["P1"][0]
    assert refreshed.proofs["P1"][1] == {"Result · Casey · stale": None}
    assert signed.proofs["P1"][1]["Result · Casey · fulfilled"] not in {
        target for _, _, target in refreshed.links
    }
    assert refreshed.result_notes == changed.result_notes
    block = refreshed.native_grid["tableRows"][1]["tableCells"][2]["content"][1]
    span = dict(tabId=page.tab, startIndex=block["startIndex"], endIndex=block["endIndex"])
    g.batch(page.doc, refreshed.rev, [dict(deleteContentRange=dict(range=span))])
    assert verify("restore-exact-evidence", "pre")["ready"]


def exercise(out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    work = out / "work"

    def call(name, *args, answers=(), code=0):
        result = subprocess.run(
            [sys.executable, "-m", "examples.google_docs_demo", "--work", str(work), *args],
            text=True,
            input="".join(a + "\n" for a in answers),
            capture_output=True,
            timeout=900,
        )
        (out / (name + ".log")).write_text(result.stdout)
        if result.stderr:
            (out / (name + ".stderr")).write_text(result.stderr)
        assert result.returncode == code, (name, result.returncode, result.stderr[-500:])
        return result.stdout

    def state():
        return records.load_json(work / "session.json")

    def decision(name, phase="post", code=0):
        return json.loads(call(name, "verify", "--phase", phase, code=code))

    pre = ["fulfilled", "@doc", "fulfill"]
    post = ["run", "fulfilled", "Counts archived", "fulfill"]
    with Google() as g:

        def read(name):
            raw = g.read(state()["doc"])
            records.save(out / (name + ".json"), raw, immutable=True)
            return docs.Page(raw)

        call(
            "start",
            "practice",
            "--draft",
            DRAFT,
            "--people",
            "Casey,Morgan",
            "--pause",
            answers=["accept"],
        )
        accepted = read("accepted")
        assert accepted.standalone and accepted.part(docs.PLAN) == DRAFT
        assert "Register accepted" in accepted.part(docs.UPDATE)
        assert not accepted.links and not accepted.proofs
        review = state()["versions"][-1]
        assert review["review"] and not review["requests"]
        first = review["snapshot"]
        guard = ["--accept", policy.digest(first)]
        call("request", "practice", "--pause", *guard, answers=["request"])
        requested = read("requested")
        assert "Waiting for Casey, Morgan." in requested.part(docs.UPDATE)
        assert not requested.proofs and "No notifications sent" in requested.part(docs.UPDATE)
        call("casey", "sign", "--actor", "Casey", "--update", *guard, answers=["approve"], code=2)
        assert first["plan"] == DRAFT
        assert [r["actors"] for r in first["register"]] == [["Casey"], ["Morgan"]]
        assert not (work / "runs").exists()
        current = read("waiting")
        assert "pending" in current.part(docs.RECORDS)
        assert "Waiting for Morgan." in current.part(docs.UPDATE)
        assert set(current.proofs["P1"][0]) == {"Casey"} and "P2" not in current.proofs
        current.replace(g, [(*current.regions()[docs.UPDATE], "Approved by everyone. Signed.")])
        assert not decision("false-approval", "pre", 2)["ready"]
        before = read("before-note")
        loc = before.native_grid["tableRows"][1]["tableCells"][2]["content"][0]["endIndex"] - 1
        note = "Tide report green 🛶"
        g.batch(
            before.doc,
            before.rev,
            [dict(insertText=dict(location=dict(tabId=before.tab, index=loc), text="\n\n" + note))],
        )
        proposed = read("doc-note")
        assert proposed.result_notes["P1"]["text"] == note and proposed.matches(first)
        unsigned = decision("draft-only", "pre", 2)
        assert unsigned["unsigned_doc_notes"] == proposed.result_notes
        assert not unsigned["ready"] and "P1" not in unsigned["outcomes"]
        call("resume", "practice", "--pause", *guard, answers=["approve", *pre])
        signed = records.load_json(work / "files" / records.prefix(first) / "preflight.json")
        assert signed["evidence"]["P1"] == note
        assert decision("ready", "pre")["ready"] and not (work / "runs").exists()
        check_pasted_link(g, read("before-run"), decision, call)
        actual = json.loads(call("run", "run"))
        assert actual["run"] == first["run"] and actual["output"] == 14
        halfway = read("ran")
        assert "Post-run report pending" in halfway.part(docs.UPDATE).splitlines()[1]
        assert "Sum 14, no incident" in halfway.part(docs.UPDATE)
        assert "Result · Casey · fulfilled" in halfway.proofs["P1"][1]
        assert not halfway.proofs["P2"][1]
        waiting = decision("awaiting-report", "post", 2)
        assert waiting["report_pending"] and not waiting["records_accounted_for"]
        call("finish", "practice", "--pause", *guard, answers=post[1:])
        result = decision("first")
        assert result["promises_fulfilled"] and result["outcomes"] == {
            "P1": "fulfilled",
            "P2": "fulfilled",
        }
        complete = read("complete")
        assert complete.part(docs.PLAN) == DRAFT
        timeline = complete.part(docs.UPDATE)
        assert timeline.startswith("Register v1 ") and "UTC" in timeline.splitlines()[0]
        assert "Verify again after edits" in timeline and "Sum 14, no incident" in timeline
        assert "Verified 4 signatures. 2 promises fulfilled." in timeline.splitlines()[1]
        assert "Approved by everyone" not in timeline and "Waiting for" not in timeline
        assert timeline.count("Collected 1 post-run signature.") == 1
        assert len([line for line in timeline.splitlines() if "Ran the local test." in line]) == 1
        manifest = records.load_json(work / "manifest.json")
        assert_record_links(complete, manifest, first)
        for pid, actor in (("P1", "signer1"), ("P2", "signer2")):
            name = first["registry"][actor]["name"]
            signed, results = complete.proofs[pid]
            assert (
                signed[name]
                == manifest[records.prefix(first) + records.filename(actor, pid)]["url"]
            )
            assert (
                results[f"Result · {name} · fulfilled"]
                == manifest[
                    records.prefix(first)
                    + records.filename(actor, pid, "before" if pid == "P1" else "post")
                ]["url"]
            )
            phase, artifact = ("Pre-run", "preflight") if pid == "P1" else ("Post-run", "results")
            evidence = manifest[records.prefix(first) + artifact + ".json"]
            assert results[f"Evidence · {phase}"] == evidence["url"]
            assert evidence["promises"] == [pid]
        header = complete.native_grid["tableRows"][0]["tableCells"]
        assert [table.value(cell) for cell in header] == [
            "Promise",
            "Promise signatures",
            "Fulfillment",
            "Fulfillment signatures",
        ]
        for idx, name in enumerate(("Casey", "Morgan"), 1):
            _, who, evidence, signature = complete.native_grid["tableRows"][idx]["tableCells"]
            assert table.value(who) == name + " ✓"
            assert "Evidence · " in table.value(evidence)
            assert table.value(signature) == name + " · fulfilled"
        text = complete.part(docs.REGISTER)
        # Deleting a visible result does not revoke a signed record. Restore from Drive.
        block = complete.native_grid["tableRows"][2]["tableCells"][3]["content"][0]
        span = dict(
            tabId=complete.tab, startIndex=block["startIndex"], endIndex=block["endIndex"] - 1
        )
        # Remove only the hyperlink on the other result, retaining its visible caption.
        assert complete.result_notes["P1"]["text"] == "Reported · fulfilled\n" + note
        assert complete.result_notes["P2"]["text"] == "Reported · fulfilled\nCounts archived"
        first_result = complete.native_grid["tableRows"][1]["tableCells"][3]["content"][0]
        unlink = dict(
            tabId=complete.tab,
            startIndex=first_result["startIndex"],
            endIndex=first_result["endIndex"] - 1,
        )
        g.batch(
            complete.doc,
            complete.rev,
            [
                dict(deleteContentRange=dict(range=span)),
                dict(updateTextStyle=dict(range=unlink, textStyle={}, fields="link")),
            ],
        )
        cleared = read("without-link")
        assert None in cleared.proofs["P1"][1].values()
        assert cleared.inputs() == complete.inputs() and cleared.proofs != complete.proofs
        call("repair", "verify", "--phase", "post", "--update")
        restored = read("repaired")
        assert restored.proofs == complete.proofs and restored.inputs() == complete.inputs()
        assert restored.result_notes == complete.result_notes
        assert records.load_json(work / "manifest.json") == manifest
        # Clear a native row as an author would, leaving the empty row in place.
        cells = restored.native_grid["tableRows"][2]["tableCells"]
        g.batch(
            restored.doc,
            restored.rev,
            [
                dict(
                    deleteContentRange=dict(
                        range=dict(
                            tabId=complete.tab,
                            startIndex=c["content"][0]["startIndex"],
                            endIndex=c["content"][-1]["endIndex"] - 1,
                        )
                    )
                )
                for c in reversed(cells)
            ],
        )
        historical = decision("edited-after-closeout", code=2)
        assert not historical["ready"] and historical["changed_fulfillments"] == ["P2"]
        assert historical["records_accounted_for"]
        assert historical["promises_fulfilled"] and not historical["document_matches"]
        assert historical["changed_promises"] == ["P2"] and not any(
            historical["commitment_current"].values()
        )
        call("removed", "practice", *guard, answers=["accept"], code=2)
        assert not decision("refused", "pre", 2)["ready"]
        page = read("deletion")
        assert "P2" in page.part(docs.RECORDS) and "P2" not in page.part(docs.REGISTER)
        assert not page.proofs
        edited = text.replace(
            first["register"][0]["commitment"], "Check the tide twice before departure."
        ).replace(
            first["register"][0]["evidence"],
            "Two separately timestamped tide checks recorded in the departure log.",
            1,
        )
        assert edited.splitlines()[2:] == text.splitlines()[2:]
        try:
            page.edit(g, docs.REGISTER, edited)
        except policy.RuleError as exc:
            assert "preserve notes" in str(exc)
        else:
            raise AssertionError("A logical table replacement would lose Casey's note")
        # Casey deliberately clears the old note before the new check.
        note_blocks = page.native_grid["tableRows"][1]["tableCells"][2]["content"]
        clear = dict(
            tabId=page.tab,
            startIndex=note_blocks[0]["endIndex"] - 1,
            endIndex=note_blocks[-1]["endIndex"] - 1,
        )
        g.batch(page.doc, page.rev, [dict(deleteContentRange=dict(range=clear))])
        page = read("note-cleared")
        assert not page.result_notes
        page.edit(g, docs.REGISTER, edited)
        call(
            "reapprove",
            "practice",
            "--pause",
            answers=["accept", "request", "approve", "approve"],
        )
        guard = ["--accept", policy.digest(state()["versions"][-1]["snapshot"])]
        check_fulfillment_request(g, read("unsigned"), call, decision, guard)
        assert len(list((work / "runs").iterdir())) == 1
        call("submit", "practice", "--pause", *guard, answers=post)
        final = read("revised")
        assert final.part(docs.REGISTER) == edited and final.part(docs.PLAN) == DRAFT
        result = decision("revised-closeout")
        assert result["promises_fulfilled"] and result["run"] != first["run"]
        assert len(list((work / "runs").iterdir())) == 2
        assert len(records.load_json(work / "manifest.json")) == 14
        assert_record_links(
            final, records.load_json(work / "manifest.json"), state()["versions"][-1]["snapshot"]
        )
        timeline = final.part(docs.UPDATE)
        assert timeline.startswith("Register v3 ")
        assert "Verified 4 signatures. 2 promises fulfilled." in timeline.splitlines()[1]
        assert timeline.count("Ran the local test.") == 2 and "v2 ·" in timeline
        assert "Missing results for P1." in timeline and "Fulfillment changed" in timeline
        assert final.proofs.keys() == complete.proofs.keys() and final.proofs != complete.proofs
        events = [json.loads(line) for line in call("history", "history").splitlines()]
        checks = [e for e in events if e.get("operation") == "check" and e["event"] == "finish"]
        assert any(e["ready"] is False for e in checks)
        assert checks[-1]["run"] == result["run"] and checks[-1]["promises_fulfilled"]
        assert checks[-1]["records_accounted_for"]
        assert {e["actor"] for e in events if e["event"] == "signed"} == {"signer1", "signer2"}
        assert {e["promise"] for e in events if e.get("action") == "drafted result"} == {"P1", "P2"}
        saved = json.loads(call("event", "history", "--event", str(checks[-1]["number"])))
        assert saved["result"] == result
        assert {e["event"] for e in events} >= {
            "answer",
            "agent response",
            "signed",
            "Doc readback",
        }
        g.private(state()["folder"])
        records.save(
            out / "result.json", dict(doc=state()["doc_url"], runs=2, files=14, complete=True)
        )
        print(state()["doc_url"], "passed")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    os.umask(0o077)
    exercise(Path(sys.argv[1]))
