"""Live Risk Plan Signing checks for original prose, tables and a rewritten draft."""

import argparse
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.google_docs_demo import docs, policy, records  # noqa: E402
from examples.google_docs_demo.google import DOC, Google  # noqa: E402


def sign_table(g, directory, meta, original):
    """Use a separate native copy for a complete practice with one signer."""
    copy = g.call(
        "copy_file",
        url=meta["url"],
        new_title="Practice cooling " + uuid.uuid4().hex[:8],
        parent_folder=g.ensure("root", "ChatGPT")["id"],
    )
    link = g.private(copy["id"])["url"]
    work = directory / "signed"
    command = [sys.executable, "-m", "examples.google_docs_demo", "--work", str(work)]
    proc = subprocess.run(
        [*command, "practice", "--people", "Lee", "--destination", link, "--pause"],
        input="accept\nrequest\napprove\nfulfilled\nFan OK, 19 °C. Signed C-05.\nfulfill\n",
        text=True,
        capture_output=True,
        timeout=900,
    )
    (directory / "practice.log").write_text(proc.stdout)
    if proc.stderr:
        (directory / "practice.stderr").write_text(proc.stderr)
    assert proc.returncode == 0, proc.stderr[-400:]
    # No results due after this run. The standalone command must finish without a prompt.
    actual = json.loads(subprocess.check_output([*command, "run"], timeout=440))
    assert actual["output"] == 14
    result = json.loads(
        subprocess.check_output([*command, "verify", "--phase", "post"], timeout=440)
    )
    assert result["promises_fulfilled"] and len(result["outcomes"]) == 1
    page = docs.Page(g.read(copy["id"]))
    assert page.tables and page.part(docs.PLAN) == original.text
    assert "2 signatures. 1 promise fulfilled." in page.part(docs.UPDATE).splitlines()[1]
    ((signed, results),) = page.proofs.values()
    assert set(signed) == {"Lee"} and "Result · Lee · fulfilled" in results
    assert "Lee decision" not in page.part(docs.RECORDS)
    assert (
        len({url for _, _, url in page.links} | set(signed.values()) | set(results.values())) == 5
    )
    records.save(directory / "closed.json", page.raw)
    records.save(directory / "checked.json", result)


def exercise(directory, kind, source=None):
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    work = directory / "work"

    def invoke(name, *args, code=0):
        proc = subprocess.run(
            [sys.executable, "-m", "examples.google_docs_demo", *args, "--work", str(work)],
            text=True,
            capture_output=True,
            timeout=440,
        )
        (directory / (name + ".log")).write_text(proc.stdout)
        if proc.stderr:
            (directory / (name + ".stderr")).write_text(proc.stderr)
        assert proc.returncode == code, (kind, name, proc.returncode, proc.stderr[-400:])
        if not code:
            result = json.loads(proc.stdout)
            assert not result["review"]
            return result["proposal"]

    with Google() as g:

        def read(name):
            page = docs.Page(g.read(doc))
            records.save(directory / (name + ".json"), page.raw, immutable=True)
            return page

        parent = g.ensure("root", "ChatGPT")["id"]
        g.private(parent)
        title = "Risk Plan Signing test " + kind + " " + uuid.uuid4().hex[:8]
        if source:
            copy = g.call("copy_file", url=source, new_title=title, parent_folder=parent)
            doc = copy["id"]
            assert doc not in source
        else:
            doc = g.ensure(parent, title, DOC)["id"]
        meta = g.private(doc)
        print(kind, meta["url"], flush=True)
        first = read("original")
        if kind == "rewrite":
            if not source:
                plan = policy.BASE.replace("1. Experiment", "Trial design").replace(
                    "3. Required controls", "Guardrails"
                )
                plan += (
                    "\nC10. Require outside review of the entire plan before launch."
                    " Check afterward for insider tampering."
                )
                first.replace(g, [(0, 0, plan)])
        elif kind == "table":
            g.batch(
                doc,
                first.rev,
                [
                    dict(
                        insertTable=dict(rows=2, columns=2, location=dict(tabId=first.tab, index=1))
                    )
                ],
            )
            raw = g.read(doc)
            positions = [
                c["content"][0]["startIndex"]
                for block in raw["tabs"][0]["body"]["content"]
                if "table" in block
                for row in block["table"]["tableRows"]
                for c in row["tableCells"]
            ]
            values = [
                "When",
                "Required check",
                "Before launch",
                "Lee must inspect the cooling system 🧪 and sign an inspection report.",
            ]
            g.batch(
                doc,
                raw["revisionId"],
                [
                    dict(insertText=dict(location=dict(tabId=first.tab, index=i), text=v))
                    for i, v in reversed(list(zip(positions, values, strict=True)))
                ],
            )
        elif kind == "prose":
            first.replace(
                g,
                [
                    (
                        0,
                        0,
                        "River survey 🛶. Casey must sign the tide assessment "
                        "before departing. After landing Morgan must archive the sample counts.",
                    )
                ],
            )
        else:
            raise ValueError(kind)
        original = read("input")
        if kind == "table":
            sign_table(g, directory, meta, original)
        proposal = invoke("sync", "sync", "--destination", meta["url"] + "#heading=h.sample")
        page = read("proposed")
        assert page.part(docs.PLAN) == original.text == proposal["plan"]
        assert list(page.anchors) == [docs.REGISTER] and page.grid
        assert page.standalone and page.text.startswith(original.text + "\n" + docs.REGISTER + "\n")
        heading = next(
            b["paragraph"]
            for b in page.raw["tabs"][0]["body"]["content"]
            if b.get("startIndex") == page.index(page.markers()[docs.REGISTER][0])
        )
        assert heading["paragraphStyle"]["pageBreakBefore"]
        assert page.grid[1] == len(page.text)
        assert "Source lines" not in page.text
        assert page.part(docs.REGISTER) == proposal["text"]
        assert "Review required" in page.part(docs.UPDATE)
        assert proposal["issues"]
        assert proposal["registry"] == {} and not (work / "keys").exists()
        rows = docs.parse_register(page.part(docs.REGISTER))
        assert rows == proposal["register"]
        text = proposal["text"].lower()
        if kind == "rewrite":
            by_id = {r["id"]: r for r in rows}
            assert set(policy.TOPICS) <= by_id.keys() and len(rows) == len(by_id)
            audits = [r for r in rows if "C10" in r["clauses"]]
            assert len(audits) == 2 and all(not row["actors"] for row in audits)
            by_time = {row["applies"]: row["commitment"] for row in audits}
            assert re.search("outside|independent|external", by_time["Before launch"], re.I)
            assert re.search("tamper|insider|sabotage", by_time["After run"], re.I)
            ownership = " ".join(r["commitment"] for r in rows if "C7" in r["clauses"])
            for term in (
                "owner|lead",
                "backup|alternate",
                "pause|halt",
                r"hand(?: it| the run| responsibility)?[ -]?(?:over|off)|"
                r"transfer (?:of )?(?:responsibility|control|coverage)",
            ):
                assert re.search(term, ownership, re.I)
            assert all(r["applies"] in policy.PHASES for r in rows)
            assert not any(
                v["requests"] or v.get("review")
                for v in records.load_json(work / "session.json")["versions"]
            )
        elif kind == "prose":
            assert len(rows) == 2
            for actor, duty, phase in [
                ("Casey", "tide", "Before launch"),
                ("Morgan", "count", "After run"),
            ]:
                (row,) = [r for r in rows if r["actors"] == [actor]]
                assert duty in row["commitment"].lower() and row["applies"] == phase
        else:
            assert "cooling" in text and "lee" in text and page.tables
        invoke("request", "request", "--accept", policy.digest(proposal), code=2)
        invoke("launch", "run", code=2)
        assert not (work / "runs").exists() and not (work / "manifest.json").exists()
        # Rename every generated heading without changing its paragraph break.
        changes = [
            (a, b, "Section 🧪 " + str(i)) for i, (a, b) in enumerate(page.markers().values())
        ]
        renamed = page.replace(g, changes)
        assert renamed.inputs() == page.inputs()
        assert invoke("retry", "sync") == proposal
        again = read("renamed")
        # The failed run appears on refresh. The renamed heading and inputs survive.
        assert again.inputs() == page.inputs() and "Launch refused." in again.part(docs.UPDATE)
        a, b = again.markers()[docs.REGISTER]
        assert again.text[a:b] == "Section 🧪 0"
        assert invoke("unchanged", "sync") == proposal
        assert read("unchanged").rev == again.rev
        if kind == "prose":
            new = original.text + " Riley must sign a weather forecast before leaving."
            again.edit(g, docs.PLAN, new)
            revision = invoke("revision", "sync")
            after = read("updated")
            assert (
                revision["number"] > proposal["number"]
                and revision["content"] != proposal["content"]
            )
            assert after.part(docs.PLAN) == new and after.part(docs.REGISTER) == page.part(
                docs.REGISTER
            )
            assert "weather" in after.part(docs.UPDATE).lower()
        records.save(
            directory / "result.json",
            dict(doc=meta["url"], kind=kind, rows=len(rows), preserved=True, launch=False),
        )
        print(kind, len(rows), "passed", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("kind", choices=["rewrite", "prose", "table"])
    args = parser.parse_args()
    exercise(
        args.output, args.kind, os.getenv("ASEXEC_REWRITE") if args.kind == "rewrite" else None
    )
