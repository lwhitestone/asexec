"""Separate live user test. Every CLI invocation reopens the private work directory."""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from examples.google_docs_demo import docs, policy, records, storage  # noqa: E402
from examples.google_docs_demo.google import Google  # noqa: E402
from examples.google_docs_demo.workflow import Workflow  # noqa: E402

# Different duties, withdrawals, evidence and co-signers in each verification loop.
CASES = [
    (
        "P9",
        "Chris accepts responsibility as run owner and Sam accepts backup duty. "
        "Both have stop authority. Require explicit handovers or pause if coverage lapses.",
        "P2",
        "P6",
        ["alex", "jane"],
        "Review the inventory together for synthetic identities and test credentials.",
    ),
    (
        "P7",
        "Independently monitor and block unauthorized actions. Test the monitor, "
        "action blocking, alerts and human review pauses before launch and after changes.",
        "P1",
        "P5",
        ["alex", "taylor"],
        "Jointly review both direct and indirect route denials outside the agents.",
    ),
    (
        "P8",
        "Pause for human review on every API safety block. Do not continue automatically.",
        "P9",
        "P7",
        ["jane", "john"],
        "Review the independent blocker's alert and human pause checks together.",
    ),
    (
        "P10",
        "Retest stop triggers and termination of agents and all spawned work before launch "
        "and after changes.",
        "P7",
        "P10",
        ["chris", "sam"],
        "Jointly review emergency stop tests for agents and their spawned work.",
    ),
]


def exercise(out, variant, google):
    pid, wording, removed, source, reviewers, added = CASES[variant - 1]
    work = out / "demo"
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    events = []

    def call(*args, answer="", code=0, raw=False):
        proc = subprocess.run(
            [sys.executable, "-m", "examples.google_docs_demo", *args, "--work", str(work)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            input=answer + "\n",
            timeout=900,
        )
        log = f"{len(events):03}-{args[0]}.log"
        # A CLI refusal is written to stderr. Keep unrelated diagnostics out of JSON.
        result = proc.stdout or proc.stderr
        (out / log).write_text(result)
        if proc.stderr and proc.stdout:
            (out / log).with_suffix(".stderr").write_text(proc.stderr)
        events.append(dict(command=args, exit=proc.returncode, log=log))
        records.save(out / "commands.json", events)
        assert proc.returncode == code, (args, proc.returncode, result[-500:])
        if raw:
            return result
        assert proc.stdout.lstrip().startswith("{"), (args, result[-500:])
        return json.loads(proc.stdout)

    def page(label):
        actual = docs.Page(google.read(doc))
        assert actual.doc == doc
        records.save(out / f"{label}.json", actual.raw, immutable=True)
        return actual

    def link_observation(current, style):
        pos = current.index(current.regions()[docs.OBS][0])
        span = dict(tabId=current.tab, startIndex=pos, endIndex=pos + len("John"))
        change = dict(range=span, fields="link", textStyle=style)
        google.batch(doc, current.rev, [dict(updateTextStyle=change)])

    def review(label, op="sync", *, blocked=False):
        result = call(op)
        s, token = result["proposal"], result["review"]
        assert bool(s["issues"]) == blocked and bool(token) != blocked, result
        current = page(label)
        assert s["plan"] == current.part(docs.PLAN)
        if s["previous"]:
            assert docs.badge(s) in current.part(docs.UPDATE)
            assert current.part(docs.REGISTER) == s["text"]
            assert "Ready" not in current.part(docs.UPDATE)
        if blocked:
            call("request", "--accept", policy.digest(s), code=2, raw=True)
            call("run", code=2, raw=True)
            assert not (work / "runs" / s["run"]).exists()
        else:
            assert token == policy.digest(s)
            assert len(s["proposal"]["promises"]) >= 13
            assert set(policy.validate(s["plan"], s["register"])) >= policy.TOPICS.keys()
        print(label, s["version"], s["issues"], flush=True)
        return s

    def sign(actor, request, phase):
        action = "approve" if phase == "pre" else "fulfill"
        text = call("sign", "--actor", actor, "--phase", phase, answer=action, raw=True)
        assert request["actor"] == actor and policy.NAMES[actor] in text
        assert all(request[k] in text for k in ("setup", "key", "version", "run", "request"))
        shown = set(re.findall(r"(?m)^(P[1-9]\d*) / C\d+\b", text))
        assert set(request["promises"]) == shown and f"Signed locally for {actor}" in text
        if phase == "post":
            for pid in shown:
                commitment = work / "files" / records.prefix(request) / records.filename(actor, pid)
                assert (
                    f"Fulfills {records.ref(commitment)} · {pid}" in text and '"output": 14' in text
                )
        if "P2" in shown:
            assert actor in ("jane", "alex") and "reviewed not applicable" in text

    def round_trip(s, *, live=False, hold=None):
        version = s["version"]
        stop = s["number"] == 5 and "restart" not in s
        label = version + "-stop" if stop else version
        req = call("request", "--accept", policy.digest(s))
        assert req.keys() == policy.ROLES.keys() and len({r["key"] for r in req.values()}) == 7
        requested = page(label + "-requested")
        assert "requested" in requested.part(docs.RECORDS)
        assert set(records.assigned(s)["P2"]) == ({"external"} if live else {"alex", "jane"})
        for actor, request in req.items():
            if actor != hold:
                sign(actor, request, "pre")
        if hold:
            partial = call("verify", "--update", code=2)
            assert not partial["ready"] and policy.NAMES[hold] in str(partial["reasons"])
            if hold in ("jane", "alex"):
                assert not partial["exemption_verified"]
            page(version + "-waiting")
            sign(hold, req[hold], "pre")
        decision = call("verify", "--update", code=2 if live else 0)
        assert len(decision["asexec_checks"]) == 7 and all(
            r["ok"] for r in decision["asexec_checks"].values()
        )
        approved = page(label + "-checked")
        if live:
            assert not decision["ready"] and decision["reasons"] == [records.MISSING_CONSENT]
            assert records.MISSING_CONSENT in call("run", code=2, raw=True)
            assert not (work / "runs").exists()
            return approved
        assert decision["ready"] and decision["exemption_verified"] and not decision["outcomes"]
        assert "Pre-run ready = True" in approved.text
        if version == policy.CLONE:
            # Simulate a disappearing badge, an unrelated note and a text-style change.
            start = approved.text.index(docs.badge(s))
            end = len(approved.text)
            noted = approved.replace(
                google,
                [
                    (start, start + len(docs.badge(s)), ""),
                    (end, end, f"\n📝 Operator note {variant}"),
                ],
            )
            pos = 1 + docs.units(noted.text[: noted.text.index("Objective.")])
            google.batch(
                doc,
                noted.rev,
                [
                    {
                        "updateTextStyle": {
                            "range": dict(tabId=noted.tab, startIndex=pos, endIndex=pos + 9),
                            "fields": "italic",
                            "textStyle": {"italic": True},
                        }
                    }
                ],
            )
            assert call("sync")["proposal"] == s
            repaired = page("version-repaired")
            assert docs.badge(s) in repaired.part(docs.UPDATE)
            assert repaired.text.endswith(f"Operator note {variant}")
            before = records.load_json(work / "manifest.json")
            assert call("request", "--accept", policy.digest(s)) == req
            sign("pat", req["pat"], "pre")
            assert call("verify", "--update")["ready"]
            assert records.load_json(work / "manifest.json") == before
        if s["number"] == 3:
            # Withhold one demo-owned Drive file by name, leaving its signed bytes intact.
            rel = records.prefix(s) + "preflight.json"
            file_id = records.load_json(work / "manifest.json")[rel]["id"]
            name = storage.remote_name(rel)
            try:
                google.call("update_file", fileId=file_id, name="held-" + name)
                assert "Missing or moved Drive evidence" in call("run", code=2, raw=True)
            finally:
                if name not in google.inventory(s["folder"]):
                    google.call("update_file", fileId=file_id, name=name)
            assert google.inventory(s["folder"])[name]["id"] == file_id
            altered = approved.edit(google, docs.PLAN, s["plan"] + "\nPropose a new tool.")
            assert "Material Doc change" in call("run", code=2, raw=True)
            assert not (work / "runs" / s["run"]).exists()
            altered.edit(google, docs.PLAN, s["plan"])
        if stop:
            app = Workflow(work, google)
            held = app.launch(stop=True)
            assert held["finish"]["stop"] and "output" not in held
            records.save(out / "controlled-stop.json", held)
            assert "Review before restart" in call("run", code=2, raw=True)
            new = app.restart_review("john", "Reviewed controlled stop and cleared the test hold.")
            assert new["run"] != s["run"] and new["setup"] == s["setup"]
            assert "Unreviewed" in call("run", code=2, raw=True)
            assert not (work / "runs" / new["run"]).exists()
            return round_trip(new)
        run = call("run")
        assert call("run") == run  # A retry from a fresh process recovers this same result.
        assert run["run"] == s["run"] and run["output"] == sum(run["input"]) == 14
        assert run["finish"]["incident"] == "no incident"
        note = (
            f"John checked {version}. Local sum {run['output']}. No incident. Only the fixture ran."
        )
        page(version + "-ran").edit(google, docs.OBS, note)
        text = call("report", answer="confirm", raw=True)
        assert note in text
        if version == policy.CLONE:
            changed = page("report-submitted").edit(google, docs.OBS, note + " Review again.")
            refusal = call("sign", "--phase", "post", "--actor", "john", raw=True, code=2)
            assert "changed observations" in refusal
            assert not (work / "files" / records.prefix(s) / "john-P3-post.json").exists()
            changed.edit(google, docs.OBS, note)
        for actor, request in req.items():
            if actor != hold:
                sign(actor, request, "post")
        if hold:
            incomplete = call("verify", "--phase", "post", "--update", code=2)
            assert not incomplete["records_accounted_for"] and not incomplete["promises_fulfilled"]
            for duty in req[hold]["promises"]:
                assert incomplete["outcomes"][duty] == "not verified"
            assert "Incomplete" in page(version + "-incomplete").part(docs.UPDATE)
            sign(hold, req[hold], "post")
        result = call("verify", "--phase", "post", "--update")
        assert result["records_accounted_for"] and result["promises_fulfilled"]
        assert result["outcomes"].keys() == records.assigned(s).keys()
        final = page(version + "-complete")
        assert final.part(docs.OBS) == note and run["run"] in final.part(docs.RECORDS)
        assert final.text.endswith(f"Operator note {variant}")
        assert final.inputs() == (s["plan"], s["text"])
        (out / (version + ".pdf")).write_bytes((work / "final.pdf").read_bytes())
        print(version, "signed results", len(result["outcomes"]), flush=True)
        return final

    options = ["--source", os.environ["ASEXEC_SOURCE"]] if os.getenv("ASEXEC_SOURCE") else []
    call("demo", "--until", "1", *options, raw=True)
    state = records.load_json(work / "session.json")
    doc = state["doc"]
    print(state["doc_url"], flush=True)
    assert docs.REGISTER not in page("draft").regions()
    first = review("live")
    round_trip(first, live=True)
    clone = review("clone", "clone")
    assert clone["setup"] != first["setup"] and clone["version"] == policy.CLONE
    initial = round_trip(clone, hold="jane" if variant % 2 else "alex")

    # Edit only the link on a signed observation, then restore the exact original.
    link_observation(initial, {"link": {"url": state["doc_url"]}})
    stale = call("verify", "--phase", "post", "--update", code=2)
    assert stale["records_accounted_for"] and not stale["ready"]
    assert all(stale["commitment_current"].values())
    assert set(stale["changed_fulfillments"]) == stale["outcomes"].keys()
    edited = page("stale-observation")
    assert edited.observations()["observation_links"][0]["target"] == state["doc_url"]
    assert edited.part(docs.OBS) == initial.part(docs.OBS)
    assert "Review required" in edited.part(docs.UPDATE)
    assert "→   stale" in edited.part(docs.RECORDS)
    assert "Inputs, output and local log" not in edited.text
    link_observation(edited, {})
    assert call("verify", "--phase", "post", "--update")["ready"]
    restored = page("restored-observation")
    assert restored.text == initial.text and restored.proofs == initial.proofs
    initial = restored

    # John makes a targeted edit in the live register. Never write any workflow state.
    rows = docs.parse_register(initial.part(docs.REGISTER))
    old = next(r["commitment"] for r in rows if r["id"] == pid)
    start = initial.text.index(old, initial.regions()[docs.REGISTER][0])
    initial.replace(google, [(start, start + len(old), wording)])
    changed = review("clarified")
    assert changed["content"] != clone["content"] and changed["setup"] == clone["setup"]
    assert changed["number"] == 3 and pid in changed["proposal"]["covered_edits"]
    call("request", "--accept", policy.digest(clone), code=2, raw=True)
    updated = round_trip(changed)
    rows = docs.parse_register(updated.part(docs.REGISTER))
    assert next(r["commitment"] for r in rows if r["id"] == pid) == wording
    remaining = [r for r in rows if r["id"] != removed]
    updated.edit(google, docs.REGISTER, docs.register(remaining))
    missing = review("deleted", blocked=True)
    assert removed in str(missing["issues"])
    page("deletion-preserved").edit(google, docs.REGISTER, changed["text"])
    restored = review("restored")
    assert restored["content"] == changed["content"] and restored["number"] == 5
    assert not call("verify", code=2)["ready"]
    repaired = round_trip(restored)
    unsupported = dict(
        rows[0],
        id="P15",
        commitment="Commission a new external audit.",
        evidence="Auditor's written report",
    )
    repaired.edit(google, docs.REGISTER, docs.register([*rows, unsupported]))
    invalid = review("unsupported", blocked=True)
    assert "P15" in str(invalid["issues"])
    extra = dict(
        id="P14",
        actors=reviewers,
        clauses=policy.TOPICS[source][1].split(),
        evidence=policy.EVIDENCE[source],
        applies="Before each launch",
        commitment=added,
    )
    page("new-duty-retained").edit(google, docs.REGISTER, docs.register([*rows, extra]))
    extended = review("added")
    assert extended["number"] == 7 and "P14" in extended["proposal"]["covered_edits"]
    finished = round_trip(extended, hold=reviewers[1])
    assert "P14   " in finished.part(docs.RECORDS) and added in finished.part(docs.REGISTER)
    manifest = records.load_json(work / "manifest.json")
    assert len({v["id"] for v in manifest.values()}) == len(manifest)
    assert len(google.inventory(state["folder"])) == len(manifest) + 1
    runs = sorted(f.parent.name for f in (work / "runs").glob("*/output.json"))
    assert len(runs) == 4
    app = Workflow(work, google)
    launches = [e["run"] for e in app.state["events"] if e["event"] == "launch intent"]
    assert sorted(launches) == sorted([*runs, restored["run"]])
    old = app.check("post", run=clone["run"])
    assert old["records_accounted_for"] and len(old["outcomes"]) == 13
    records.save(out / "frozen-closeout.json", old)
    summary = dict(
        variant=variant,
        doc=state["doc_url"],
        folder=state["folder_url"],
        clarification=pid,
        deletion=removed,
        extra=extra,
        files=len(manifest),
        commands=len(events),
        runs=runs,
    )
    records.save(out / "walkthrough.json", summary)
    print(summary, flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--variant", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    os.umask(0o077)
    with Google() as g:
        exercise(args.out.resolve(), args.variant, g)
