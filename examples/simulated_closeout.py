"""Separate fictional post-run reports for local Doc commitments. Never launch a run."""

import argparse
import fcntl
import json
import os
import sys
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

from asexec import keys, manifest, verifier

from .google_docs_demo import acceptance, history, records, reviews, storage
from .google_docs_demo.google import Google, UploadRequired
from .google_docs_demo.policy import NO_EXECUTION, digest, require
from .google_docs_demo.workflow import Workflow, observed

LABEL = "SIMULATED ONLY — no experiment ran"
REPORT = "simulated-results.json"


def make_report(s, examples, plan_url):
    due = records.due(s, "post")
    require(due and set(examples) == due, "Match the current post-run promise IDs exactly")
    require(
        all(
            isinstance(t, str) and t.strip() and "\n" not in t and records.has_evidence(t)
            for t in examples.values()
        ),
        "Supply a simulated observation per promise",
    )
    return dict(
        simulation=True,
        executed=False,
        phase="simulated-post",
        run=s["run"],
        version=s["version"],
        setup=s["setup"],
        snapshot=digest(s),
        approved_plan=plan_url,
        results={
            pid: dict(
                outcome="simulated fulfilled", evidence=text, signers=records.assigned(s)[pid]
            )
            for pid, text in examples.items()
        },
    )


def check_scope(app):
    s = app.snapshot
    require(
        s.get("signers") and observed(app.work, s) is None,
        "Only unexecuted custom commitments support this exercise",
    )
    check = app.check()
    require(
        check.get("commitments_verified")
        and check.get("document_matches")
        and not check["ready"]
        and check["reasons"] == [NO_EXECUTION]
        and all(
            check["outcomes"].get(pid) == "fulfilled"
            for pid in records.due(s, "approval") | records.due(s, "before")
        ),
        f"Verify every prerequisite first. {check.get('reasons')}",
    )
    return check


def read_page(app, notes, *, prepare=False, checked=False):
    page = app._matches(app.snapshot, page=app.checked_page if checked else None)
    require(page.standalone and page.grid, "Expected a private native register")
    before = records.inside(app.work / "files", records.prefix(app.snapshot) + "preflight.json")
    if before.exists():
        require(
            not records.changed_notes(records.load_json(before), page.result_notes),
            "Pre-run notes changed",
        )
    missing = {}
    for pid, text in notes.items():
        saved = page.result_notes.get(pid)
        if prepare and saved is None:
            missing[pid] = text
        else:
            require(saved == dict(text=text, links=[]), f"Review changed result for {pid}")
    if missing:
        page = page.add_results(app.google, missing)
    return page


def pairs(s, report):
    base = records.prefix(s)
    for pid, result in report["results"].items():
        for actor in result["signers"]:
            pre = base + records.filename(actor, pid)
            yield actor, pid, pre, base + "simulated-" + records.filename(actor, pid, "post")


def decision(root, s, actor, pid, pre):
    target = dict(records.request(s, actor), promises=[pid])
    return manifest.build_postreg(
        target,
        fulfills=records.ref(records.inside(root, pre)),
        item_id="outcomes",
        status="reported",
        declaration={pid: "simulated fulfilled", "simulation": True, "executed": False},
        evidence=[records.entry(root, records.prefix(s) + REPORT)],
    )


def sign_one(app, actor, path, body):
    key = app.work / "keys" / f"{actor}.key"
    require(
        key.resolve() == key
        and key.is_file()
        and key.stat().st_nlink == 1
        and not key.stat().st_mode & 0o077,
        "Unsafe local key",
    )
    secret, public = keys.load_signing_key(str(key))
    require(keys.derive_keyid(public) == app.snapshot["registry"][actor]["key"], "Wrong demo key")
    stamp = datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    signed = manifest.sign(dict(body, notes=dict(clock="local", signed_at=stamp)), secret, public)
    records.save(path, signed, immutable=True)


def verify_pair(root, s, actor, pid, pre, post):
    paths = [records.inside(root, k) for k in (pre, post)]
    result = verifier.verify_paths([str(p) for p in paths], records.POST, str(root))
    require(
        result["ok"]
        and all(m["keyid"] == s["registry"][actor]["key"] for m in result["manifests"])
        and records.read_decision(paths[0])[0] == records.body(root, s, actor, pid)
        and records.read_decision(paths[1])[0] == decision(root, s, actor, pid, pre),
        f"Invalid simulated signature for {pid}",
    )


def remote(app, paths):
    folder = app.snapshot["folder"]
    inventory = app.google.inventory(folder)
    name = storage.remote_name(records.prefix(app.snapshot) + "simulation.json")
    data = storage.bundle({k: p.read_bytes() for k, p in paths.items()})
    if name not in inventory:
        inventory = storage.deliver(
            app.google, folder, app.work, app.snapshot, {name: data}, inventory
        )
    require(name in inventory, "Upload missing simulation and retry verify")
    item = inventory[name]
    require(app.google.download(item) == data, "Drive bytes differ")
    require(
        data == storage.bundle({k: p.read_bytes() for k, p in paths.items()}),
        "Simulation changed during upload",
    )
    return dict.fromkeys(paths, item["url"])


@history.operation
def simulate(app, action, examples, accept=None, *, publish=False):
    s = app.snapshot
    check = check_scope(app)
    index = records.load_json(app.work / "manifest.json")
    base = records.prefix(s)
    report = make_report(s, examples, index[base + "plan.json"]["url"])
    notes = {pid: LABEL + "\n" + r["evidence"] for pid, r in report["results"].items()}
    token = digest(report)
    root = app.work / "files"
    report_path = records.inside(root, base + REPORT)
    if action == "prepare":
        if report_path.exists():
            require(records.load_json(report_path) == report, "Frozen simulation differs")
        evidence = {
            pid: text + " Approved setup in the report: " + report["approved_plan"]
            for pid, text in examples.items()
        }
        gaps = app.evidence_gaps(s, "post", dict.fromkeys(notes, "fulfilled"), evidence)
        require(not gaps, f"Review missing simulated evidence for {gaps}")
        read_page(app, notes, prepare=True)
        return dict(
            report=report,
            signers={
                pid: [s["registry"][a]["name"] for a in result["signers"]]
                for pid, result in report["results"].items()
            },
            review=token,
        )
    read_page(app, notes, checked=True)
    if action == "sign":
        require(token == accept, "Review the exact simulation before signing")
        records.save(report_path, report, immutable=True)
    require(records.load_json(report_path) == report, "Simulation changed")
    paths = {base + REPORT: report_path}
    for actor, pid, pre, post in pairs(s, report):
        path = records.inside(root, post)
        if action == "sign" and not path.exists():
            body = reviews.checked(
                app.work, "simulated result", partial(decision, root, s, actor, pid, pre)
            )
            sign_one(app, actor, path, body)
        verify_pair(root, s, actor, pid, pre, post)
        paths[post] = path
    summary = dict(
        simulation=True,
        executed=False,
        ready=False,
        results=len(notes),
        signatures=len(paths) - 1,
        review=token,
    )
    if action == "sign":
        if publish:
            remote(app, paths)
        return dict(summary, files=list(paths))
    urls = remote(app, paths)
    page = read_page(app, notes)
    _, links = acceptance.view(app, 6, check, page)
    proofs = acceptance.row_links(s, check, links)
    for actor, pid, _, post in pairs(s, report):
        name = s["registry"][actor]["name"]
        proofs[pid][1][f"Result · {name} · fulfilled"] = urls[post]
        proofs[pid][1]["Evidence · Post-run"] = urls[base + REPORT]
    header, _ = acceptance.register_status(app, check, {})
    title = "Simulated post-run report"
    header = "\n".join(
        [
            header.splitlines()[0],
            LABEL,
            "Step 5 blocks launch. Continue only with this simulation.",
            "Step 6. Create fictional results, then sign and verify each with demo keys.",
            f"Verified {len(paths) - 1} demo signatures for {len(notes)} fictional outcomes.",
            "Post-run signatures cover only fictional results. Execution remains blocked.",
            title + "   •   Approved setup",
            *header.splitlines()[1:],
        ]
    )
    actual = page.update_status(
        app.google,
        header,
        {title: urls[base + REPORT], "Approved setup": report["approved_plan"]},
        proofs,
    )
    require(
        actual.matches(s)
        and actual.proofs == proofs
        and actual.display_matches
        and observed(app.work, s) is None,
        "Check final register",
    )
    return dict(summary, report_url=urls[base + REPORT], doc=app.state["doc_url"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "sign", "verify"])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--accept")
    parser.add_argument("--publish", action="store_true", help="Stage the simulation while signing")
    args = parser.parse_args()
    args.work = args.work.resolve()
    os.umask(0o077)
    with (args.work / ".lock").open("a") as lock, Google() as google:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = simulate(
            Workflow(args.work, google),
            args.action,
            json.loads(args.input.read_text()),
            args.accept,
            publish=args.publish,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except UploadRequired as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(3) from None
