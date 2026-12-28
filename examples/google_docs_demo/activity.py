"""The editable register shows dated milestones. Only the verifier makes decisions."""

from datetime import datetime
from textwrap import shorten

from . import docs, history, reviews


def count(n, what):
    return f"{n} {what}" + ("" if n == 1 else "s")


def checked(result, s):
    """Only summarize actual check results. Never promote historical success after edits."""
    if result.get("document_matches") is False:
        return "Plan or promises changed. Signatures out of date."
    if changed := result.get("changed_fulfillments"):
        return "Fulfillment changed. Review " + ", ".join(changed) + "."
    if "document_matches" in result and result["document_matches"] is None:
        return "Could not check the current Doc."
    if result.get("ready"):
        if result["phase"] == "pre":
            return "Pre-run checks passed."
        signatures = sum(
            len(times) for actor in result["signed_at"].values() for times in actor.values()
        )
        return (
            f"Verified {count(signatures, 'signature')}. "
            + count(len(result["outcomes"]), "promise")
            + " fulfilled."
        )
    if result.get("records_accounted_for"):
        return "All records verified. Some promises were unmet or unverified."
    if result.get("report_pending") and len(result["reasons"]) == 1:
        return result["reasons"][0]
    if "rejected" in result.get("statuses", {}).values():
        refusals = [
            f"{s['registry'][actor]['name']} declined {pid}."
            for pid, actors in result["promise_statuses"].items()
            for actor, status in actors.items()
            if status == "rejected"
        ]
        return "Launch blocked. " + " ".join(refusals)
    if "Unreviewed register" in result["reasons"]:
        return "Register awaiting review."
    if result.get("commitments_verified"):
        return "Promises signed. Execution blocked. Check fulfillment separately."
    if result["reasons"] == ["Pre-run fulfillment pending"]:
        return "Promises signed. Pre-run results pending."
    if any(" result signature from " in reason for reason in result["reasons"]):
        return "Fulfillment signatures requested."
    if "pending" in result.get("statuses", {}).values():
        return "Promise signatures pending."
    return "Verification failed. Ask the agent for details."


def proposal(previous, current):
    """Describe the edit since the last proposal, even before any version was accepted."""
    rows = {p["id"]: p for p in current["register"]}
    if not previous:
        return "Proposed " + count(len(rows), "promise")
    old = {p["id"]: p for p in previous["register"]}
    changes = []
    for label, ids in (
        ("Removed", [k for k in old if k not in rows]),
        ("Added", [k for k in rows if k not in old]),
        ("Edited", [k for k in rows if k in old and old[k] != rows[k]]),
    ):
        if ids:
            what = ", ".join(ids) if len(ids) <= 4 else count(len(ids), "promise")
            changes.append(label + " " + what)
    if changes:
        return ". ".join(changes)
    if previous["plan"] != current["plan"]:
        return "Revised the plan"
    if previous.get("author_links", []) != current.get("author_links", []):
        return "Changed document links"
    return "Reviewed the setup"


def milestones(app):
    """Project the private journal. Do not copy raw answers, errors or document text."""
    versions = {v["snapshot"]["run"]: v["snapshot"] for v in app.state["versions"]}
    committed = {e["at"] for e in app.state["events"]}
    signed, launched, entries = set(), set(), []
    previous = None
    for event in history.events(app.work):
        run = event.get("run")
        if run not in versions:
            continue
        s = versions[run]
        at, kind = event["at"], event["event"]
        detail = event.get("detail", {})
        action = detail.get("event")
        if action and detail["at"] not in committed:
            continue  # Interrupted before session.json was saved.
        op = event.get("operation") if kind == "finish" else None
        result = event.get("result") or {}
        # A resumed report can be the first observation of an interrupted launch.
        if previous is s and op in ("launch", "report") and run not in launched:
            actual = result.get("observed", result)
            if end := actual.get("finish"):
                launched.add(run)
                summary = (
                    "Practice run stopped."
                    if end["stop"]
                    else f"Ran the local test. Sum {actual['output']}, {end['incident']}."
                )
                entries.append((end["end"], run, summary, 1))
        if action == "proposed":
            change = proposal(previous, s) + "."
            if s is app.snapshot and s["issues"]:
                change = docs.review_notice(s)
            message = f"v{s['number']} · {change}"
            previous = s
        elif previous is not s:
            # Looking up an archived run cannot update the current version's status.
            continue
        elif action == "Author accepted register":
            message = "Register accepted."
        elif action == "requested":
            message = "Requested promise signatures."
        elif kind in ("signed", "restored signature"):
            if event["path"] in signed:
                continue
            signed.add(event["path"])
            at = event.get("signed_at", at)
            action = event.get("phase", "pre")
            message = {"pre": "promise", "before": "pre-run", "post": "post-run"}[action]
        elif op == "check" and run == result.get("run"):
            message = checked(result, s)
        elif op == "fulfillments":
            if result["missing"]:
                missing = result["missing"]
                message = (
                    "Missing results for " + ", ".join(missing) + "."
                    if len(missing) <= 4
                    else f"Blocked requests. {len(missing)} incomplete results."
                )
            elif result["can_request"] and not result["requested"]:
                message = (
                    "Checked "
                    + count(result["complete"], "result")
                    + " before requesting signatures."
                )
            else:
                continue
        elif op == "report" and result.get("outcomes"):
            message = "Recorded " + count(len(result["outcomes"]), "result") + " for signing."
        elif action == "refused":
            message = "Launch refused."
        else:
            continue
        # Collapse repeated checks and group a batch of signature files into one line.
        if entries and entries[-1][1:3] == (run, message) and entries[-1][0][:10] == at[:10]:
            n = entries.pop()[3]
        else:
            n = 0
        entries.append((at, run, message, n + 1))
    return entries


def register(app, *, detail="", links=None, decision=None):
    """Compute one immutable display before publication. All links come from verified files."""
    s = app.snapshot
    label = f"Register v{s['number']}"
    mode = "Fictional practice" if s.get("practice") else "Review only"
    if "signers" in s:
        mode = "Local demo signatures only. Execution blocked"
    rows = milestones(app)
    if not rows or rows[-1][1] != s["run"]:
        raise ValueError("Missing register history. Restore the original private work directory.")
    refs = dict(links or {})
    if url := refs.pop("Plan and exact setup", None):
        refs[label] = url
    if decision and decision.get("changed_fulfillments"):
        refs.pop("Synthetic checks", None)
        refs.pop("Inputs, output and local log", None)

    def render():
        day = rows[-1][0][:10]

        def date():
            return datetime.fromisoformat(day).strftime("%d %b %Y UTC")

        when = ("Checked " if decision else "") + date()
        lines = [f"{label}   •   {when}   •   {mode}. Verify again after edits."]
        for i, (at, _, message, n) in enumerate(reversed(rows)):
            if day != at[:10]:
                day = at[:10]
                lines.append(date())
            if message in ("promise", "pre-run", "post-run"):
                message = "Collected " + count(n, message + " signature") + "."
            if i == 0:
                if decision:
                    message = checked(decision, s)
                if detail:
                    message = detail
            lines.append(at[11:16] + "    " + shorten(message, width=72, placeholder="…"))
        extra = [name for name in refs if name != label]
        if extra:
            lines.append("   •   ".join(extra))
        return "\n".join(lines)

    return reviews.checked(app.work, "register history", render), refs
