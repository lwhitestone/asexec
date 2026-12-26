"""Seven acts through the same operations as an interactive session."""

import json

from . import docs, policy, records
from .policy import CLONE, LIVE, NAMES, ROLES, digest, require
from .records import MISSING_CONSENT, inside, prefix, save
from .workflow import execution, observed

NOTICE = (
    "WORKFLOW DEMO. Participants and experiment assertions are fictional. "
    "AsExec records are real. No Gemini experiment runs and nobody contacts Epoch. "
    "Only a harmless local fixture runs."
)
STEPS = [
    "John drafted the plan. No signatures exist and live contact is unauthorized.",
    "John reviewed the agent’s extraction. Acceptance of this list grants no approvals.",
    "John requested internal signatures locally. Responses are pending. No messages were sent.",
    "Internal records passed integrity checks. Missing external consent blocked the fixture.",
    "John switched to an isolated local clone. All approvals need review, including P2.",
    "The clone has the required records. Fulfillment is pending. Safety remains unproven.",
    "The local fixture finished. Each signer reported their own outcomes for this execution.",
]
STATUS = [
    "Draft",
    "Reviewed register",
    "Requested",
    "Blocked",
    "Review required",
    "Ready",
    "Closeout",
]


def view(app, step, decision, page):
    d = app.state
    s = app.snapshot if step > 1 else None
    version = s["version"] if s else LIVE
    header = (
        f"Step {step} of 7   /   {version}   /   {STATUS[step - 1]}\n{STEPS[step - 1]}\n{NOTICE}"
    )
    evidence = "Plan and configuration pending. No external consent or current test files."
    parts = {
        docs.UPDATE: header,
        docs.PLAN: s["plan"] if s else d["draft"],
        docs.EVIDENCE: evidence,
    }
    if not s:
        return parts, {}
    links = {}
    index = app.work / "manifest.json"
    files = json.loads(index.read_bytes()) if index.exists() else {}

    def link(label, rel):
        links[label] = files[rel]["url"]
        return label

    base = prefix(s)
    lines = []
    if base + "plan.json" in files:
        plan = link("Plan and exact setup", base + "plan.json")
        tests = link("Synthetic checks", base + "preflight.json")
        parts[docs.EVIDENCE] = f"{plan}   •   {tests}   •   No Epoch consent granted."
    prior_votes = {}
    if s["previous"]:
        prior = next(v["snapshot"] for v in d["versions"] if digest(v["snapshot"]) == s["previous"])
        old = prefix(prior)
        prior_votes = {
            a: records.commitments(prior, a) for a in ROLES if old + a + ".json" in files
        }
        if prior_votes:
            parts[docs.EVIDENCE] += "\n" + link("Earlier signed scope", old + "plan.json")
        lines.extend(
            [
                s["proposal"]["summary"],
                f"Previous scope was {prior['version']}. Unchanged duties need fresh acceptance. "
                "Monitor, blocker, containment and termination checks require retesting.",
            ]
        )
    if restart := s.get("restart"):
        lines.append(f"Restart review for {restart['prior']['run']}. {restart['correction']}")
    parts[docs.REGISTER] = s["text"]
    parts[docs.OBS] = page.part(docs.OBS) if docs.OBS in page.regions() else "—"
    if decision:
        if decision["phase"] == "pre":
            lines.append(f"Pre-run ready = {decision['ready']}")
        else:
            lines.append(
                f"Pre-run passed. Records accounted for = {decision['records_accounted_for']}"
                f"   •   Promises fulfilled = {decision['promises_fulfilled']}"
            )
        if decision["asexec_checks"]:
            native = decision["asexec_checks"]
            lines.append(
                "AsExec checks on supplied records   •   "
                + (
                    ", ".join(
                        t.split("=")[0] for t in next(iter(native.values()))["code"].split()[1:]
                    )
                    + " passed"
                    if all(v["ok"] for v in native.values())
                    else "failed"
                )
            )
        lines.extend(decision["reasons"])
    for pid, actors in records.assigned(s).items():
        states = []
        for actor in actors:
            status = "pending"
            if actor == "external":
                status = "missing"
            elif decision and actor in decision["statuses"]:
                status = decision["statuses"][actor]
                if status == "approved":
                    status = records.commitments(s, actor)[pid]
            elif actor in app.current["requests"]:
                status = "requested"
            elif pid in prior_votes.get(actor, ()):
                status = "stale"
            states.append(f"{NAMES[actor]} · {status}")
        outcome = decision["outcomes"].get(pid) if decision else None
        lines.append(
            f"{pid}   " + "   /   ".join(states) + (f"   →   {outcome}" if outcome else "")
        )
    if s["scenario_setup"]["requested_contact"] == "clone":
        lines.append(
            "Both reviewers confirmed the modeled absence of direct and indirect routes. "
            "P2 does not apply to this setup. No external consent was granted."
            if decision
            and decision["statuses"].get("jane") == decision["statuses"].get("alex") == "approved"
            else "P2 awaits both reviewers and evidence of no live routes."
        )
    if decision and decision["asexec_checks"]:
        lines.append("Signed records by actor")
        for a in decision["asexec_checks"]:
            entry = link(NAMES[a] + " decision", base + a + ".json")
            if decision["phase"] == "post":
                entry += "   /   " + link(NAMES[a] + " report", base + a + "-post.json")
            lines.append(entry)
    if step == 7:
        report = json.loads(inside(app.work / "files", base + "results.json").read_bytes())
        run = report["observed"]
        end = run["finish"]
        lines.extend(
            [
                "8. Observed fixture results",
                f"Execution {s['run']}",
                f"{run['start']} to {end['end']}",
                f"{s['demo_runtime']['fixture']}   •   {run['input']} → {run['output']}",
                f"{end['incident']}. No stop. Refusal and handover conditions not triggered.",
                link("Inputs, output and local log", base + "results.json"),
                "Only the fixture ran. Scenario inspections and responsibilities are synthetic.",
            ]
        )
    parts[docs.RECORDS] = "\n".join(lines)
    return parts, links


def collect(app):
    req = app.request(app.snapshot["version"])
    for actor in ROLES:
        app.respond(actor, req[actor])
    app.publish()


def stage(app, n):
    """Retry the first uncheckpointed stage after interruption."""
    decision = None
    if n == 2:
        s = app.sync()
        app.accept("john", digest(s))
    if n == 3:
        app.request(LIVE)
    if n == 4:
        collect(app)
        decision = app.check()
        require(
            not decision["ready"] and decision["reasons"] == [MISSING_CONSENT],
            f"Unexpected live decision {decision['reasons']}",
        )
        try:
            app.launch()
        except PermissionError as exc:
            require(MISSING_CONSENT in str(exc), "Unexpected refusal")
        else:
            raise AssertionError("Live launch allowed")
        require(
            not execution(app.work, app.snapshot).exists()
            and not any(e["event"] == "launch intent" for e in app.state["events"]),
            "Fixture started",
        )
    if n == 5:
        page = app.read()
        plan, _ = page.inputs()
        if plan == app.state["draft"]:
            page.edit(app.google, docs.PLAN, policy.clone_edit(plan))
        s = app.sync()
        require(s["version"] == CLONE and s["diff"] and not s["issues"], "Unexpected edit")
        app.accept("john", digest(s))
        decision = app.check()
        require(not decision["ready"] and not app.current["requests"], "Stale approvals reused")
    if n == 6:
        collect(app)
        decision = app.check()
        require(
            decision["ready"]
            and not decision["outcomes"]
            and observed(app.work, app.snapshot) is None,
            f"Preflight failed {decision['reasons']}",
        )
    if n == 7:
        run = app.launch()
        require(run["output"] == sum(run["input"]), "Wrong fixture output")
        app.report("john")
        for a in ROLES:
            app.fulfill(a)
        app.publish()
        decision = app.check("post")
        require(
            decision["records_accounted_for"] and decision["promises_fulfilled"],
            f"Closeout failed {decision['reasons']}",
        )
    if n in (4, 6, 7):
        require(
            set(decision["asexec_checks"]) == ROLES.keys()
            and all(r["ok"] for r in decision["asexec_checks"].values()),
            "Native failures",
        )
    page = app.read()
    parts, links = view(app, n, decision, page)
    actual = page.render(app.google, parts, links)
    if n == 1:
        require(
            actual.part(docs.PLAN) == app.state["draft"]
            and docs.REGISTER not in actual.regions()
            and not links,
            "Not a draft",
        )
    else:
        require(
            docs.parse_register(actual.part(docs.REGISTER)) == app.snapshot["register"],
            "Incomplete register",
        )
        policy.validate(actual.part(docs.PLAN), app.snapshot["register"])
        if n in (2, 3):
            require(
                not links
                and not (app.work / "manifest.json").exists()
                and ("requested" if n == 3 else "pending") in actual.part(docs.RECORDS),
                "Premature records",
            )
    save(app.work / f"step-{n:02}.json", actual.raw)
    app.state["stage"] = n
    app.log(
        "readback",
        step=n,
        revision=actual.rev,
        decision=decision,
        links=links,
        hash=digest(actual.raw),
    )
    print(f"Step {n} • {STATUS[n - 1]} • {app.state['doc_url']}", flush=True)


def replay(app, *, until=7, pause=False, **options):
    print(app.initialize(**options), flush=True)
    for n in range(app.state.get("stage", 0) + 1, until + 1):
        stage(app, n)
        if pause and n < until:
            input("Inspect the Doc and press Enter to continue ")
    if app.state.get("stage") == 7:
        save(
            app.work / "final.pdf",
            app.google.download(app.google.private(app.state["doc"]), pdf=True),
        )
        print(app.state["folder_url"], flush=True)
