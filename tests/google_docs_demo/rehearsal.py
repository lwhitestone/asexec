"""Live quickstart, interrupted approvals, direct edits and fresh re-signing."""

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.google_docs_demo import docs, records  # noqa: E402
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

    pre = ["accept", "Tide report green", "Archive prepared", "pass"]
    post = ["run", "fulfilled", "Tide signed", "fulfilled", "Counts archived", "fulfill", "fulfill"]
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
            answers=[*pre, "approve", ""],
            code=2,
        )
        first = state()["versions"][0]["snapshot"]
        assert first["plan"] == DRAFT
        assert [r["actors"] for r in first["register"]] == [["Casey"], ["Morgan"]]
        assert not (work / "runs").exists()
        current = read("waiting")
        assert "pending" in current.part(docs.RECORDS)
        current.replace(g, [(*current.regions()[docs.UPDATE], "Approved by everyone. Signed.")])
        assert not decision("false-approval", "pre", 2)["ready"]
        call("resume", "practice", answers=["approve", *post])
        result = decision("first")
        assert result["promises_fulfilled"] and result["outcomes"] == {
            "P1": "fulfilled",
            "P2": "fulfilled",
        }
        complete = read("complete")
        assert complete.part(docs.PLAN) == DRAFT
        assert len(complete.links) == 7 and "14" in complete.part(docs.RECORDS)
        text = complete.part(docs.REGISTER)
        complete.edit(g, docs.REGISTER, "\n".join(text.splitlines()[:2]))
        call("removed", "practice", code=2)
        assert not decision("refused", "pre", 2)["ready"]
        page = read("deletion")
        assert "P2" in page.part(docs.RECORDS) and "P2" not in page.part(docs.REGISTER)
        edited = text.replace(
            first["register"][0]["commitment"], "Check the tide twice before departure."
        ).replace(
            first["register"][0]["evidence"],
            "Two separately timestamped tide checks recorded in the departure log.",
        )
        pre[1] = "Two clear tide checks logged before departure at 09:10 and 09:20."
        post[2] = "Tide verified at 09:10 and 09:20. Signed both checks."
        page.edit(g, docs.REGISTER, edited)
        call("reapprove", "practice", answers=[*pre, "approve", "approve", *post])
        final = read("revised")
        assert final.part(docs.REGISTER) == edited and final.part(docs.PLAN) == DRAFT
        result = decision("revised-closeout")
        assert result["promises_fulfilled"] and result["run"] != first["run"]
        assert len(list((work / "runs").iterdir())) == 2
        assert len(records.load_json(work / "manifest.json")) == 14
        assert len(final.links) == 8 and "true" in final.part(docs.RECORDS).lower()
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
