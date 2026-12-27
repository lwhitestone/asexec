"""Live quickstart, interrupted approvals, direct edits and fresh re-signing."""

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.google_docs_demo import docs, records, table  # noqa: E402
from examples.google_docs_demo.google import Google  # noqa: E402

DRAFT = (
    "River survey. Casey must check the tide before departure. "
    "Morgan must archive the sample counts after landing."
)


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
        (out / (name + ".log")).write_text(result.stdout + result.stderr)
        assert result.returncode == code, (name, result.returncode, result.stderr[-500:])
        return result.stdout

    def state():
        return records.load_json(work / "session.json")

    def decision(name, phase="post", code=0):
        return json.loads(call(name, "verify", "--phase", phase, code=code))

    pre = ["fulfilled", "Tide report green", "fulfill"]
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
            answers=["accept", ""],
            code=2,
        )
        accepted = read("accepted")
        assert accepted.standalone and accepted.part(docs.PLAN) == DRAFT
        assert "Register accepted" in accepted.part(docs.UPDATE)
        assert not accepted.links and not accepted.proofs
        review = state()["versions"][-1]
        assert review["review"] and not review["requests"]
        call("request", "practice", answers=["request", "approve", ""], code=2)
        first = state()["versions"][0]["snapshot"]
        assert first["plan"] == DRAFT
        assert [r["actors"] for r in first["register"]] == [["Casey"], ["Morgan"]]
        assert not (work / "runs").exists()
        current = read("waiting")
        assert "pending" in current.part(docs.RECORDS)
        current.replace(g, [(*current.regions()[docs.UPDATE], "Approved by everyone. Signed.")])
        assert not decision("false-approval", "pre", 2)["ready"]
        call("resume", "practice", answers=["approve", *pre, *post])
        result = decision("first")
        assert result["promises_fulfilled"] and result["outcomes"] == {
            "P1": "fulfilled",
            "P2": "fulfilled",
        }
        complete = read("complete")
        assert complete.part(docs.PLAN) == DRAFT
        assert len(complete.links) == 7 and "14" in complete.part(docs.RECORDS)
        manifest = records.load_json(work / "manifest.json")
        for pid, actor in (("P1", "signer1"), ("P2", "signer2")):
            name = first["registry"][actor]["name"]
            signed, results = complete.proofs[pid]
            assert signed[name] == manifest[records.prefix(first) + actor + ".json"]["url"]
            assert (
                results[f"Result · {name} · fulfilled"]
                == manifest[
                    records.prefix(first)
                    + actor
                    + ("-before.json" if pid == "P1" else "-post.json")
                ]["url"]
            )
            phase, artifact = ("Pre-run", "preflight") if pid == "P1" else ("Post-run", "results")
            assert (
                results[f"Evidence · {phase}"]
                == manifest[records.prefix(first) + artifact + ".json"]["url"]
            )
        header = complete.native_grid["tableRows"][0]["tableCells"]
        assert [table.value(cell) for cell in header] == ["Promise", "Who signs", "Fulfillment"]
        text = complete.part(docs.REGISTER)
        # Clear a native row as an author would, leaving the empty row in place.
        cells = complete.native_grid["tableRows"][2]["tableCells"]
        g.batch(
            complete.doc,
            complete.rev,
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
        call("removed", "practice", code=2)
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
        pre[1] = "Two clear tide checks logged before departure at 09:10 and 09:20."
        page.edit(g, docs.REGISTER, edited)
        call(
            "reapprove",
            "practice",
            answers=["accept", "request", "approve", "approve", *pre, *post],
        )
        final = read("revised")
        assert final.part(docs.REGISTER) == edited and final.part(docs.PLAN) == DRAFT
        result = decision("revised-closeout")
        assert result["promises_fulfilled"] and result["run"] != first["run"]
        assert len(list((work / "runs").iterdir())) == 2
        assert len(records.load_json(work / "manifest.json")) == 14
        assert len(final.links) == 8 and "true" in final.part(docs.RECORDS).lower()
        assert final.proofs.keys() == complete.proofs.keys() and final.proofs != complete.proofs
        events = [json.loads(line) for line in call("history", "history").splitlines()]
        checks = [e for e in events if e.get("operation") == "check" and e["event"] == "finish"]
        assert any(e["ready"] is False for e in checks)
        assert checks[-1]["run"] == result["run"] and checks[-1]["promises_fulfilled"]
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
