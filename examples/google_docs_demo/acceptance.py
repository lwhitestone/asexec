"""Seven acts through the same operations as an interactive session."""

from . import docs, history, policy, records, reviews
from .policy import LIVE, NAMES, ROLES, digest, require
from .records import MISSING_CONSENT, inside, load_json, prefix, save
from .workflow import completed, execution, observed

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
    badge = docs.badge(s) if s else f"Approval version {LIVE}"
    status, explanation = STATUS[step - 1], STEPS[step - 1]
    if step >= 4:
        require(
            decision
            and decision.get("run") == s["run"]
            and decision["phase"] == ("post" if step == 7 else "pre"),
            "Verify the current execution before rendering",
        )
        if (step == 4 and decision["reasons"] != [MISSING_CONSENT]) or (
            step == 6 and not decision["ready"]
        ):
            status, explanation = (
                "Blocked",
                "Required records are missing or invalid. Do not start.",
            )
        if step == 7 and not decision["records_accounted_for"]:
            status, explanation = "Incomplete", "Required results are missing or unverified."
        elif step == 7 and not decision["promises_fulfilled"]:
            explanation = "The signed reports include an unmet or unverified commitment."
    if step == 5 and s["number"] > 2:
        explanation = "John reviewed a new proposal. Earlier records cannot authorize it."
    if step == 5 and app.current["requests"]:
        status = "Requested"
        explanation = "John requested new signatures for the revised plan. Responses are pending."
    header = f"Step {step} of 7   /   {status}\n{badge}\n{explanation}\n{docs.NOTICE}"
    practice = s and s.get("practice")
    if practice:
        if decision and decision["ready"]:
            explanation = "Practice experiment ready." if step == 6 else "Signed outcomes verified."
        elif not decision:
            explanation = "Requested. Waiting for signature decisions."
        header = f"{badge}\n{explanation}\n{docs.PRACTICE}"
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
    files = load_json(index) if index.exists() else {}

    def link(label, rel):
        links[label] = files[rel]["url"]
        return label

    base = prefix(s)
    lines = []
    if base + "plan.json" in files:
        plan = link("Plan and exact setup", base + "plan.json")
        tests = (
            link("Synthetic checks", base + "preflight.json")
            if base + "preflight.json" in files
            else "Awaiting results"
        )
        parts[docs.EVIDENCE] = f"{plan}   •   {tests}" + (
            "" if practice else "   •   No Epoch consent granted."
        )
    prior_votes = {}
    if s["previous"]:
        prior = next(v["snapshot"] for v in d["versions"] if digest(v["snapshot"]) == s["previous"])
        old = prefix(prior)
        prior_votes = {
            a: records.commitments(prior, a)
            for a in prior["registry"]
            if any(
                info.get("run") == prior["run"] and info.get("actor") == a
                for info in files.values()
            )
        }
        if prior_votes:
            parts[docs.EVIDENCE] += "\n" + link("Earlier signed scope", old + "plan.json")
        lines.extend(
            [
                s["proposal"]["summary"],
                f"Previous scope was {prior['version']}. Unchanged duties need fresh acceptance. "
                + (
                    ""
                    if practice
                    else "Monitor, blocker, containment and termination checks require retesting."
                ),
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
            if decision["records_accounted_for"]:
                lines.append("Pre-run checks passed for this execution.")
            lines.append(
                f"Records accounted for = {decision['records_accounted_for']}"
                f"   •   Promises fulfilled = {decision['promises_fulfilled']}"
            )
        if decision["asexec_checks"]:
            native = decision["asexec_checks"]
            lines.append(
                "AsExec checks on supplied records   •   "
                + (
                    ", ".join(
                        sorted(
                            {
                                token.split("=")[0]
                                for actor in native.values()
                                for record in actor["records"].values()
                                for token in record["code"].split()[1:]
                            }
                        )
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
                status = decision["promise_statuses"][pid][actor]
                if status == "approved":
                    status = records.commitments(s, actor)[pid]
                    if not practice and pid == "P2" and not decision["exemption_verified"]:
                        status = "signed, applicability unverified"
            elif actor in app.current["requests"]:
                status = "requested"
            elif pid in prior_votes.get(actor, ()):
                status = "stale"
            name = s["registry"][actor]["name"] if practice else NAMES[actor]
            states.append(f"{name} · {status}")
        outcome = decision["outcomes"].get(pid) if decision else None
        lines.append(
            f"{pid}   " + "   /   ".join(states) + (f"   →   {outcome}" if outcome else "")
        )
    if s["scenario_setup"]["requested_contact"] == "clone":
        lines.append(
            "Both reviewers confirmed the modeled absence of direct and indirect routes. "
            "P2 does not apply to this setup. No external consent was granted."
            if decision and decision["exemption_verified"]
            else "P2 needs both reviews and verified evidence of no live routes."
        )
    if decision and decision["asexec_checks"]:
        lines.append("Signed records by promise")
        for pid, signers in decision["promise_statuses"].items():
            for actor, status in signers.items():
                if status not in ("approved", "rejected"):
                    continue
                name = s["registry"][actor]["name"]
                label = f"{pid} · {name}"
                entry = link(label + " decision", base + records.filename(actor, pid))
                for phase, suffix in (("before", " pre-run result"), ("post", " report")):
                    if pid not in decision.get("changed_fulfillments", []) and pid in decision[
                        "verified_results"
                    ][phase].get(actor, {}):
                        entry += "   /   " + link(
                            label + suffix, base + records.filename(actor, pid, phase)
                        )
                lines.append(entry)
    if step == 7 and decision["records_accounted_for"]:
        report = load_json(inside(app.work / "files", base + "results.json"))
        require(
            parts[docs.OBS] == report["observations"],
            "Observations changed since signing. Restore or review the report.",
        )
        run = report["observed"]
        end = run["finish"]
        lines.extend(
            [
                "Observed fixture results",
                f"Execution {s['run']}",
                f"{run['start']} to {end['end']}",
                f"{s['demo_runtime']['fixture']}   •   {run['input']} → {run['output']}",
                f"{end['incident']}. No stop. Refusal and handover conditions not triggered.",
                link("Inputs, output and local log", base + "results.json"),
                "Only the fixture ran. Scenario inspections and responsibilities are synthetic.",
            ]
        )
    elif step == 7 and practice and "post" in decision.get("evidence_ids", {}):
        # A signed result may already have evidence while a coworker is still pending.
        link("Inputs, output and local log", base + "results.json")
    parts[docs.RECORDS] = "\n".join(lines)
    return parts, links


def collect(app):
    req = app.request(app.snapshot["version"])
    for actor in ROLES:
        packet = app.review(actor)
        require(packet["request"] == req[actor], "Wrong reviewer")
        app.respond(actor, req[actor], reviewed=packet["review"])
    app.publish()


@history.operation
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
        require(not page.author_links(), "Review author links before replacing the live setup")
        if plan == app.state["draft"]:
            revised = reviews.checked(
                app.work, "author scope edit", lambda: policy.clone_edit(plan)
            )
            page.edit(app.google, docs.PLAN, revised)
        s = app.sync()
        require(
            s["scenario_setup"]["requested_contact"] == "clone" and s["diff"] and not s["issues"],
            "Unexpected edit",
        )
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
            app.fulfill(a, reviewed=app.review(a, "post")["review"])
        app.publish()
        decision = app.check("post")
        require(decision.get("document_matches"), "Author edits require sync before closeout")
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
    display(app, n, decision)
    print(f"Step {n} • {STATUS[n - 1]} • {app.state['doc_url']}", flush=True)


def row_links(s, decision, links):
    """Only a verified record can supply a link. A displayed link never grants approval."""
    rows = {}
    decision = decision or {}
    assigned = records.assigned(s)
    for row in s["register"]:
        pid = row["id"]
        signed, results = {}, {}
        for actor in assigned[pid]:
            status = decision.get("promise_statuses", {}).get(pid, {}).get(actor)
            review = not s.get("practice") and pid == "P2" and actor != "external"
            if status != "approved":
                if review:
                    label = "Declined" if status == "rejected" else "Pending"
                    results[f"Review · {NAMES[actor]} · {label}"] = None
                continue
            name = s["registry"][actor]["name"]
            url = links[f"{pid} · {name} decision"]
            if review:
                results["Review · " + name] = url
            else:
                signed[name] = url
            for phase, suffix in (("before", " pre-run result"), ("post", " report")):
                signed_outcomes = decision["verified_results"][phase].get(actor, {})
                if pid not in signed_outcomes:
                    continue
                if pid in decision.get("changed_fulfillments", []):
                    results[f"Result · {name} · stale"] = None
                else:
                    results[f"Result · {name} · {signed_outcomes[pid]}"] = links[
                        f"{pid} · {name}" + suffix
                    ]
        for phase, label, source in (
            ("before", "Evidence · Pre-run", "Synthetic checks"),
            ("post", "Evidence · Post-run", "Inputs, output and local log"),
        ):
            if (
                signed
                and pid not in decision.get("changed_fulfillments", [])
                and source in links
                and pid in decision.get("evidence_ids", {}).get(phase, [])
            ):
                results[label] = links[source]
        if signed or results:
            rows[pid] = [signed, results]
    return rows


def register_status(work, s, decision, links):
    """A short handoff above the table. Names and results link to the verified records."""
    status = "Signatures requested · Responses pending"
    action = ""
    details = []
    waiting = [
        person["name"]
        for actor, person in s["registry"].items()
        if not decision or decision["statuses"].get(actor) == "pending"
    ]
    if decision:
        status = "Blocked"
        action = "Resolve the outstanding items before continuing."
        if decision.get("unsigned_doc_notes"):
            details.append("Reported results are drafts until signed in the last column.")
        if decision["phase"] == "post":
            status = "Results incomplete"
            if decision["records_accounted_for"]:
                status = (
                    "Results signed" if records.due(s, "post") else "All required records verified"
                )
            action = (
                "Review each outcome in Fulfillment."
                if decision["records_accounted_for"]
                else "Collect the missing result signatures."
            )
            details.append(
                f"Records accounted for = {decision['records_accounted_for']}"
                f"   •   Promises fulfilled = {decision['promises_fulfilled']}"
            )
            if decision["records_accounted_for"]:
                run = completed(work, s)
                details.append(
                    f"Local sum {run['input']} → {run['output']} · {run['finish']['incident']}"
                )
        elif decision["ready"]:
            status = "Ready to run the practice experiment"
            action = "Ask the agent to run the experiment. Only the local sum will run."
        elif decision["reasons"] == ["Pre-run fulfillment pending"]:
            status = "Promises signed · Pre-run results pending"
            action = "Next, record and sign the checks due before launch."
        elif "rejected" in decision["statuses"].values():
            action = "A signer declined. Revise the plan and request fresh signatures."
        elif "pending" in decision["statuses"].values():
            status = "Signatures pending · Launch blocked"
            action = ""
        missing = [reason for reason in decision["reasons"] if " result signature from " in reason]
        if decision.get("changed_fulfillments"):
            status = "Fulfillment changed · Review required"
            action = "The saved signatures cover only the original results."
        elif missing:
            status = "Fulfillment signatures requested"
            action = (
                "Review the result and evidence in Fulfillment. Ask the agent to sign your result."
            )
        if decision["reasons"] != ["Pre-run fulfillment pending"]:
            details.extend(r for r in decision["reasons"] if r not in missing)
    if not action:
        details = [
            reason
            for reason in details
            if not reason.startswith("Missing promise signature from ")
            and reason != "Pre-run fulfillment pending"
        ]
        action = (
            f"Waiting for {', '.join(waiting)}.\n"
            "Ask the agent “Show me what I need to sign as [name].” "
            "Review your promises, then approve or decline.\n"
            "Each promise gets a separate signature. No notifications sent."
        )
    if links:
        details.append("   •   ".join(links))
    return "\n".join(
        [f"Version {s['number']} · {status}", action + " Fictional exercise only.", *details]
    )


def show_stale(app, page):
    """Withdraw the displayed receipts without replacing the user's new proposal."""
    header = reviews.checked(
        app.work,
        "stale signatures",
        lambda: (
            f"Version {app.snapshot['number']} · Signatures out of date\n"
            "The document changed. Sync, review the changes and request fresh signatures. "
            "Launch blocked."
        ),
    )
    fields = {docs.UPDATE: header}
    if docs.RECORDS in page.regions():
        fields[docs.RECORDS] = "Earlier decisions and results apply only to the signed version."
        fields[docs.EVIDENCE] = "Review the updated plan and evidence before signing."
    edits = [(*page.regions()[k], v) for k, v in fields.items() if page.part(k) != v]
    updated = page.replace(app.google, edits, proofs={})
    require(
        page.inputs() == updated.inputs() and page.author_links() == updated.author_links(),
        "Author inputs changed. Sync for review.",
    )
    return updated


@history.operation
def display(app, n, decision=None, *, checkpoint=True):
    page = app.read()
    if decision and decision.get("document_matches") is False:
        require(not page.matches(app.snapshot), "Document changed again. Verify again.")
        return show_stale(app, page)
    parts, links = reviews.checked(app.work, f"display {n}", lambda: view(app, n, decision, page))
    proofs = (
        reviews.checked(
            app.work, "signature links", lambda: row_links(app.snapshot, decision, links)
        )
        if n > 1
        else {}
    )
    if page.standalone:
        s = app.snapshot
        require(page.matches(s), "Author edits require sync")
        if decision and "changed_fulfillments" in decision:
            require(
                decision["notes_digest"] == digest(page.result_notes),
                "Fulfillment changed. Verify again.",
            )
        if page.grid:
            # Names, results and supporting notes already link to their files in the table.
            linked = {url for pair in proofs.values() for group in pair for url in group.values()}
            links = {
                name: url
                for name, url in links.items()
                if url not in linked and name != "Earlier signed scope"
            }
        header = reviews.checked(
            app.work, "register status", lambda: register_status(app.work, s, decision, links)
        )
        return page.update_status(app.google, header, links, proofs)
    actual = page.render(
        app.google,
        parts,
        links,
        insert_register=n == 2 and app.state.get("stage") == 1,
        proofs=proofs,
        author_links=app.snapshot.get("author_links", []) if n > 1 else [],
    )
    if not checkpoint:
        return actual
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
    return actual


@history.operation
def replay(app, *, until=7, pause=False, **options):
    print(app.initialize(**options), flush=True)
    for n in range(app.state.get("stage", 0) + 1, until + 1):
        stage(app, n)
        if pause and n < until:
            history.answer("Inspect the Doc and press Enter to continue ")
    if app.state.get("stage") == 7:
        export_pdf(app)
        print(app.state["folder_url"], flush=True)


def export_pdf(app):
    save(
        app.work / "final.pdf",
        app.google.download(app.google.private(app.state["doc"]), pdf=True),
    )
