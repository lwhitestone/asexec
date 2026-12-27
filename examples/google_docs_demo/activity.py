"""The editable register shows dated milestones. Only the verifier makes decisions."""

from datetime import datetime
from textwrap import shorten

from . import history, reviews


def count(n, what):
    return f"{n} {what}" + ("" if n == 1 else "s")


def checked(result):
    """Only summarize actual check results. Never promote historical success after edits."""
    if result.get("document_matches") is False:
        return "Plan or promises changed. Signatures out of date."
    if changed := result.get("changed_fulfillments"):
        return "Fulfillment changed. Review " + ", ".join(changed) + "."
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
    if "rejected" in result.get("statuses", {}).values():
        return "A signer declined. Launch blocked."
    if result["reasons"] == ["Pre-run fulfillment pending"]:
        return "Promises signed. Pre-run results pending."
    if any(" result signature from " in reason for reason in result["reasons"]):
        return "Fulfillment signatures requested."
    if "pending" in result.get("statuses", {}).values():
        return "Promise signatures pending."
    return "Verification failed. Ask the agent for details."


def milestones(app):
    """Project the private journal. Do not copy raw answers, errors or document text."""
    versions = {v["snapshot"]["run"]: v["snapshot"] for v in app.state["versions"]}
    signed, launched, entries = set(), set(), []
    for event in history.events(app.work):
        run = event.get("run")
        if run not in versions:
            continue
        s = versions[run]
        at, kind = event["at"], event["event"]
        detail = event.get("detail", {})
        action = detail.get("event")
        op = event.get("operation") if kind == "finish" else None
        result = event.get("result") or {}
        if action == "proposed":
            ids = s.get("changed_promises", [])
            change = (
                "Changed " + ", ".join(ids)
                if ids
                else "Proposed " + count(len(s["register"]), "promise")
            )
            message = f"v{s['number']} · {change}."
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
        elif op == "check" and run == result.get("run") and not result.get("historical"):
            message = checked(result)
        elif op == "fulfillments":
            if result["missing"]:
                message = "Missing results for " + ", ".join(result["missing"]) + "."
            elif result["can_request"] and not result["requested"]:
                message = (
                    "Checked "
                    + count(result["complete"], "result")
                    + " before requesting signatures."
                )
            else:
                continue
        elif op == "report":
            message = "Recorded " + count(len(result["outcomes"]), "result") + " for signing."
        elif op == "launch" and run not in launched and result.get("finish"):
            launched.add(run)
            end = result["finish"]
            message = (
                "Practice run stopped."
                if end["stop"]
                else f"Ran the local test. Sum {result['output']}, {end['incident']}."
            )
        elif action == "refused":
            message = "Refused to start the practice run."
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
    rows = milestones(app)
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

        lines = [f"{label}   •   {date()}   •   {mode}. Verify again after edits."]
        for i, (at, _, message, n) in enumerate(reversed(rows)):
            if day != at[:10]:
                day = at[:10]
                lines.append(date())
            if message in ("promise", "pre-run", "post-run"):
                message = "Collected " + count(n, message + " signature") + "."
            if i == 0:
                if decision:
                    message = checked(decision)
                if detail:
                    message = detail
            lines.append(at[11:16] + "    " + shorten(message, width=72, placeholder="…"))
        extra = [name for name in refs if name != label]
        if extra:
            lines.append("   •   ".join(extra))
        return "\n".join(lines)

    return reviews.checked(app.work, "register history", render), refs
