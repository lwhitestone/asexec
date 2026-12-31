"""Project saved AsExec records without signing, publishing or authorizing execution."""

import json
from datetime import UTC, datetime
from functools import lru_cache

from examples.google_docs_demo import activity, history, policy, records
from examples.google_docs_demo.policy import digest, require
from examples.google_docs_demo.workflow import Workflow, observed


def now():
    return datetime.now(UTC).isoformat()


def approved(row):
    return bool(row["signers"]) and all(s["status"] == "approved" for s in row["signers"])


def fulfilled(row):
    if not approved(row):
        return False
    if row["phase"] == "approval":
        return True
    return (
        row["outcome"] == "fulfilled"
        and all(s["result"] == "fulfilled" for s in row["signers"])
        and (row["need"] in ("", "Signed result") or bool(row["note"].strip()))
    )


def summarize(run):
    rows = run["rows"]
    complete = (
        bool(rows)
        and not run["blockers"]
        and not run.get("retired")
        and not (run.get("draft") and not run["demo"])
        and all(approved(r) and not r.get("deletion") for r in rows)
    )
    run["pre"] = complete and all(fulfilled(r) for r in rows if r["phase"] != "post")
    run["post"] = bool(
        run["pre"]
        and run["finished"]
        and run["verified_closeout"]
        and all(fulfilled(r) for r in rows)
    )
    run["revision"] = digest({k: v for k, v in run.items() if k not in ("revision", "checked")})
    return run


def previous_rows(versions, times):
    log = []
    for old, new in zip(versions, versions[1:], strict=False):
        current = {p["id"]: p for p in new["register"]}
        for row in old["register"]:
            pid = row["id"]
            replacement = current.get(pid)
            if row != replacement:
                log.append(
                    dict(
                        id=pid,
                        text=row["commitment"],
                        new=replacement and replacement["commitment"],
                        at=times.get(new["run"]),
                        reason=f"Register v{new['number']}",
                        owners=", ".join(row["actors"]),
                        phase=row["applies"],
                        need=row["evidence"],
                    )
                )
    return log


def projection(s, check, evidence):
    assignments = records.assigned(s)
    for p in s["register"]:
        pid = p["id"]
        phase = policy.PHASES[p["applies"]]
        signers = []
        for actor in assignments[pid]:
            times = check.get("signed_at", {}).get(actor, {}).get(pid, {})
            signed = check.get("verified_results", {}).get(phase, {}).get(actor, {})
            signers.append(
                dict(
                    name=s["registry"][actor]["name"],
                    status=check.get("promise_statuses", {}).get(pid, {}).get(actor, "pending"),
                    result=signed.get(pid, ""),
                    at=times.get("pre"),
                    resultAt=times.get(phase),
                )
            )
        yield dict(
            id=pid,
            text=p["commitment"],
            phase=phase,
            signers=signers,
            need=p["evidence"],
            note=evidence.get(pid, ""),
            outcome=check.get("outcomes", {}).get(pid, ""),
        )


def verified(app, version, attempt):
    """Check both phases independently so missing post-run signatures don't undo pre-run."""
    s = version["snapshot"]
    require(version.get("review") == digest(s) and not s["issues"], "Register needs review")
    require(
        s["experiment"] == app.state["experiment"] and s["doc"] == app.state["doc"],
        "Wrong document or experiment",
    )
    require(app.trust(s) == s["registry"], "Signer keys changed")
    require(
        version["requests"] == {a: records.request(s, a) for a in s["registry"]},
        "Signature requests pending",
    )
    root = app.work / "files"
    pre = records.verify(root, s, "pre")
    reasons = [r for r in pre["reasons"] if r != policy.NO_EXECUTION]
    evidence = {}
    base = records.prefix(s)
    before = records.inside(root, base + "preflight.json")
    if before.exists():
        evidence.update(records.load_json(before)["evidence"])
    if not attempt:
        return pre, evidence, reasons
    if attempt.get("unknown") or attempt["finish"]["stop"]:
        return pre, evidence, [*reasons, "Stopped or unconfirmed run"]
    results = records.inside(root, base + "results.json")
    if not results.exists():
        return pre, evidence, reasons
    try:
        post = records.verify(root, s, "post")
        report = records.load_json(results)
        require(digest(report["observed"]) == digest(attempt), "Unconfirmed execution")
    except (KeyError, OSError, ValueError, TypeError, IndexError):
        return dict(pre, post_issue="Post-run evidence unavailable or invalid."), evidence, reasons
    # A damaged post-run receipt cannot revoke a valid original promise.
    post["promise_statuses"] = pre["promise_statuses"]
    for actor, promises in pre["signed_at"].items():
        for pid, stamps in promises.items():
            post["signed_at"].setdefault(actor, {}).setdefault(pid, stamps)
    evidence.update(report["evidence"])
    return post, evidence, reasons


@lru_cache(maxsize=24)
def milestones(work, stamp, session_stamp):
    # The private journal can be large. Expose the same summaries as the Doc, never raw events.
    events = []
    app = Workflow(work, None)
    for at, run, message, count in activity.milestones(app):
        if message in ("promise", "pre-run", "post-run"):
            message = "Collected " + activity.count(count, message + " signature") + "."
        events.append(dict(at=at, run=run, message=message))
    # Preserve each receipt separately, even when the Doc groups a whole batch.
    snapshots = {v["snapshot"]["run"]: v["snapshot"] for v in app.state["versions"]}
    times = {e["run"]: e["at"] for e in app.state["events"] if e["event"] == "proposed"}
    previous = {}
    for snap in snapshots.values():
        rows = {row["id"]: row for row in snap["register"]}
        for pid in sorted(rows.keys() | previous.keys()):
            if rows.get(pid) == previous.get(pid):
                continue
            label = "Added" if pid not in previous else "Removed" if pid not in rows else "Revised"
            events.append(
                dict(
                    run=snap["run"],
                    at=times.get(snap["run"]),
                    kind="revision",
                    id=pid,
                    version=snap["number"],
                    before=previous.get(pid),
                    after=rows.get(pid),
                    message=f"{label} {pid} in register v{snap['number']}",
                )
            )
        previous = rows
    reports = {}
    for e in history.events(work):
        run = e.get("run")
        if run not in snapshots:
            continue
        s = snapshots[run]
        kind = e["event"]
        info = e.get("detail", {})
        if kind == "start" and e.get("operation") == "report":
            reports[e["call"]] = e["inputs"].get("actor")
        if kind in ("signed", "restored signature"):
            name = s["registry"].get(e["actor"], {}).get("name", e["actor"])
            events.append(
                dict(
                    run=run,
                    at=e.get("signed_at") or e["at"],
                    actor=name,
                    id=e.get("promise"),
                    kind=kind,
                    phase=e.get("phase", "unspecified"),
                    version=s["number"],
                    message=(
                        f"{e.get('promise')} · {e.get('phase', 'unspecified')} · {kind} by {name}"
                    ),
                )
            )
        if info.get("event") == "requested" or (
            kind == "finish" and e.get("operation") == "report"
        ):
            report = e.get("result") or {}
            phase = report.get("phase", "promise")
            requester = reports.get(e["call"])
            for row in s["register"]:
                if phase != "promise" and policy.PHASES.get(row["applies"]) != phase:
                    continue
                events.append(
                    dict(
                        run=run,
                        at=info.get("at", e["at"]),
                        outcome=report.get("outcomes", {}).get(row["id"]),
                        evidence=report.get("evidence", {}).get(row["id"]),
                        actor=requester,
                        kind="nativeRequest",
                        phase=phase,
                        id=row["id"],
                        version=s["number"],
                        names=row["actors"],
                        message=f"{row['id']} · {phase} signatures requested",
                    )
                )
    return sorted(events, key=lambda e: e["at"] or "")


def detailed_rows(s, check, evidence, events):
    for p in projection(s, check, evidence):
        for e in events:
            if e.get("kind") == "nativeRequest" and e.get("run") == s["run"] and e["id"] == p["id"]:
                field = "promiseRequest" if e["phase"] == "promise" else "fulfillmentRequest"
                p[field] = e
                if field == "fulfillmentRequest" and p["note"]:
                    p["record"] = dict(id=s["run"] + "-" + p["id"], actor=e["actor"], at=e["at"])
        yield p


def plan_roles(plan):
    """Read explicit primary assignments from the saved playbook, not a later profile."""
    roles = {}
    lines = plan.splitlines()
    for title, assignment in zip(lines, lines[1:], strict=False):
        prefix = "/ Primary:"
        if assignment.strip().startswith(prefix):
            name = assignment.strip()[len(prefix) :].strip()
            if name and 0 < len(title.strip()) <= 100:
                roles.setdefault(name, set()).add(title.strip())
    return {name: ", ".join(sorted(titles)) for name, titles in roles.items()}


def workspace(work):
    app = Workflow(work, None)
    versions = app.state["versions"]
    times = {e["run"]: e["at"] for e in app.state["events"] if e["event"] == "proposed"}
    try:
        events = milestones(
            work, (work / "history.jsonl").stat().st_mtime_ns, app.file.stat().st_mtime_ns
        )
    except (OSError, ValueError, KeyError, TypeError):
        events = [dict(at=None, message="Saved activity unavailable.")]
    snapshots = []
    for v in versions:
        s = v["snapshot"]
        snapshots.append(s)
        attempt = observed(work, s)
        if not attempt and v is not app.current:
            continue
        require(policy.named_signers(s), "Use a practice or commitments register")
        try:
            check, evidence, blockers = verified(app, v, attempt)
        except (KeyError, OSError, ValueError, TypeError, IndexError) as exc:
            check, evidence = {}, {}
            blockers = [str(exc) if isinstance(exc, policy.RuleError) else "Check saved records"]
        end = (attempt or {}).get("finish", {})
        yield dict(
            id=s["run"],
            prior_runs=[snap["run"] for snap in snapshots[:-1]],
            title=s["plan"].strip().splitlines()[0],
            roles=plan_roles(s["plan"]),
            version=s["number"],
            doc=s["doc"],
            rows=list(detailed_rows(s, check, evidence, events)),
            read=times.get(s["run"]),
            started=(attempt or {}).get("start"),
            finished=None if end.get("stop") else end.get("end"),
            checked=now(),
            verified_closeout=bool(check.get("promises_fulfilled")),
            stopped=bool(end.get("stop") or (attempt or {}).get("unknown")),
            post_issue=check.get("post_issue"),
            editable=not attempt and v is app.current,
            canReport=bool(
                end
                and not end.get("stop")
                and v is app.current
                and not (work / "files" / records.prefix(s) / "results.json").exists()
            ),
            demo=False,
            practice=bool(s.get("practice")),
            blockers=blockers,
            history=previous_rows(snapshots, times),
            events=[
                e for e in events if not e.get("run") or e["run"] in {x["run"] for x in snapshots}
            ],
            notice="Saved AsExec records · verify the live Doc separately",
        )


def snapshot(path):
    # A Doc table is illustrative. Its check marks are not verified AsExec records.
    data = json.loads(path.read_text())
    data.setdefault("events", [])
    # Imported rows are observations, not newly created signatures.
    for p in data["rows"]:
        data["events"].append(
            dict(
                id=p["id"],
                at=data.get("checked"),
                kind="import",
                actor=None,
                message=f"{p['id']} · Imported register entry",
                after=p.copy(),
            )
        )
    require(len({r["id"] for r in data["rows"]}) == len(data["rows"]), "Duplicate promise")
    for row in data["rows"]:
        require(row["phase"] in ("approval", "before", "post"), "Invalid timing")
        if row["phase"] == "post" and row.get("outcome"):
            row["outcome"] = "simulated"
    return dict(
        data,
        verified_closeout=False,
        finished=None,
        editable=True,
        demo=True,
        blockers=[],
        history=[],
        notice="Doc snapshot · simulated only · no experiment ran",
    )


def revise(run, change):
    require(run["editable"], "Completed runs are read-only")
    row = next((r for r in run["rows"] if r["id"] == change["id"]), None)
    require(row is not None, "Unknown promise")
    new = change["new"]
    reason = change["reason"]
    require(isinstance(reason, str) and 0 < len(reason.strip()) <= 500, "Give a reason")
    require(
        new is None
        or (
            isinstance(new, str)
            and new == new.strip()
            and 0 < len(new) <= 3000
            and new != row["text"]
            and new.isprintable()
            and "|" not in new
        ),
        "Enter a different promise on one line",
    )
    run["history"].append(
        dict(
            id=row["id"],
            text=row["text"],
            new=new,
            at=change["at"],
            reason=reason,
            owners=", ".join(s["name"] for s in row["signers"]),
            phase=row["phase"],
            need=row["need"],
            original=row.copy(),
        )
    )
    verb = "Deleted" if new is None else "Edited"
    run.setdefault("events", []).append(
        dict(at=change["at"], message=f"{verb} {row['id']} in local draft. {reason}")
    )
    if new is None:
        run["rows"].remove(row)
    else:
        row.update(
            text=new,
            summary="",
            edited=True,
            note="",
            outcome="",
            signers=[dict(name=s["name"], status="stale", result="") for s in row["signers"]],
        )
    run["blockers"] = ["Local revision · review the plan and request fresh signatures"]
    run["draft"] = True
