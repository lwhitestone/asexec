"""Independent acceptance reader. No signing keys or agent responses needed."""

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.google_docs_demo import docs, policy, records, storage  # noqa: E402
from examples.google_docs_demo.google import Google  # noqa: E402
from examples.google_docs_demo.workflow import observed  # noqa: E402


def audit(work, g):
    d = json.loads((work / "session.json").read_bytes())
    index = json.loads((work / "manifest.json").read_bytes())
    events = {e["step"]: e for e in d["events"] if e["event"] == "readback"}
    # Interrupted edits can leave additional unsigned proposals in the journal.
    requested = [v for v in d["versions"] if v["requests"]]
    old, new = [v["snapshot"] for v in requested]
    assert len(events) == d["stage"] == 7
    assert [old["version"], new["version"]] == [policy.LIVE, policy.CLONE]
    assert old["setup"] != new["setup"] and new["previous"] == policy.digest(old)
    assert new["diff"] and new["proposal"]["contact"] == "clone"
    assert old["content"] != new["content"]
    for s in (old, new):
        assert set(policy.validate(s["plan"], s["proposal"]["promises"])) == policy.TOPICS.keys()
    assert old["plan"] == d["draft"] and new["plan"] == policy.clone_edit(old["plan"])
    assert len({v["key"] for v in d["registry"].values()}) == 7
    for v in requested:
        s = v["snapshot"]
        assert v["review"] == policy.digest(s) and not s["issues"]
        assert v["requests"] == {a: records.request(s, a) for a in policy.ROLES}
    assert [e["run"] for e in d["events"] if e["event"] == "launch intent"] == [new["run"]]
    assert not (work / "runs" / old["run"]).exists()
    assert any(
        e["event"] == "refused" and e["decision"]["reasons"] == [records.MISSING_CONSENT]
        for e in d["events"]
    )
    run = observed(work, new)
    assert run["input"] == [3, 1, 4, 1, 5] and run["output"] == 14 and not run["finish"]["stop"]
    assert run["finish"]["incident"] == "no incident"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        paths = []
        for s, phase in [(old, "pre"), (new, "post")]:
            paths += storage.restore(g, d["folder"], work, s, phase, root)
        assert set(paths) == index.keys()
        before = records.verify(root, old, "pre")
        after = records.verify(root, new, "pre")
        close = records.verify(root, new, "post")
        assert before["reasons"] == [records.MISSING_CONSENT] and not before["ready"]
        assert after["ready"] and close["records_accounted_for"] and close["promises_fulfilled"]
        assert close["outcomes"]["P2"] == "reviewed not applicable"
        assert (
            json.loads((root / records.prefix(new) / "results.json").read_bytes())["observed"]
            == run
        )
        for step, verification in [(4, before), (6, after), (7, close)]:
            for k in verification:
                assert verification[k] == events[step]["decision"][k], (step, k)
    steps = []
    for n in range(1, 8):
        page = docs.Page(json.loads((work / f"step-{n:02}.json").read_bytes()))
        event = events[n]
        s = old if n < 5 else new
        assert policy.digest(page.raw) == event["hash"] and page.rev == event["revision"]
        assert page.doc == d["doc"] and page.tab == s["tab"]
        assert f"Step {n} of 7" in page.text and s["version"] in page.part(docs.UPDATE)
        assert page.part(docs.PLAN) == s["plan"] and "fictional" in page.part(docs.UPDATE)
        if n > 1:
            assert docs.badge(s) in page.part(docs.UPDATE)
            assert s["content"] == policy.digest([s["plan"], s["text"], s["setup"], s["registry"]])
        assert "[DEMO" not in page.text and "No actual AsExec" not in page.text
        urls = {url for a, b, url in page.links}
        expected = set()
        if n >= 4:
            if n >= 5:
                expected.add(index[records.prefix(old) + "plan.json"]["url"])
            if n != 5:
                expected.update(
                    info["url"]
                    for p, info in index.items()
                    if p.startswith(records.prefix(s))
                    and (n == 7 or not p.endswith(("-post.json", "results.json")))
                )
        assert urls == expected == set(event["links"].values()), n
        if n == 1:
            assert docs.REGISTER not in page.regions() and "P1 " not in page.text
        else:
            assert page.grid, "Expected an editable promise table"
            rows = docs.parse_register(page.part(docs.REGISTER))
            assert rows == s["register"]
            assert policy.validate(s["plan"], rows).keys() == policy.TOPICS.keys()
            section = page.part(docs.RECORDS)
            for pid, actors in records.assigned(s).items():
                (row,) = [line for line in section.splitlines() if line.startswith(pid + "   ")]
                for actor in actors:
                    status = {
                        2: "pending",
                        3: "requested",
                        5: "pending" if pid == "P2" else "stale",
                    }.get(n)
                    if actor == "external":
                        status = "missing"
                    elif not status:
                        status = records.commitments(s, actor)[pid]
                    name = policy.NAMES[actor]
                    assert name + " · " + status in row, (n, row)
                    if n == 5 and pid == "P2":
                        assert page.proofs[pid][1][f"Review · {name} · Pending"] is None
                    if actor != "external" and n in (4, 6, 7):
                        signed, results = page.proofs[pid]
                        actual = results["Review · " + name] if pid == "P2" else signed[name]
                        assert (
                            actual == index[records.prefix(s) + records.filename(actor, pid)]["url"]
                        )
                        if n == 7:
                            label = f"Result · {name} · {close['outcomes'][pid]}"
                            assert (
                                results[label]
                                == index[records.prefix(s) + records.filename(actor, pid, "post")][
                                    "url"
                                ]
                            )
                if n == 7:
                    assert row.endswith(close["outcomes"][pid])
                else:
                    assert " → " not in row
        steps.append(dict(step=n, characters=len(page.text), links=len(urls), revision=page.rev))
    final = docs.Page(g.read(d["doc"]))
    assert final.text == page.text and final.links == page.links and final.proofs == page.proofs
    assert (work / "final.pdf").read_bytes().startswith(b"%PDF")
    return dict(
        steps=steps,
        files=len(paths),
        checks=[before, after, close],
        execution=run,
        doc=d["doc_url"],
        folder=d["folder_url"],
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    with Google() as google:
        print(json.dumps(audit(Path(sys.argv[1]).resolve(), google), indent=2))
