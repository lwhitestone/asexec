"""Commands for John, each local signer, and the unattended demo."""

import argparse
import fcntl
import json
import os
import re
import sys
from pathlib import Path
from subprocess import SubprocessError

from asexec.errors import AsexecError

from . import docs, history, records
from .acceptance import display, export_pdf, replay
from .google import Google, UploadRequired
from .policy import NO_EXECUTION, digest, explanation, name_key, named_signers, require
from .workflow import Workflow, completed, observed, verification_phase


def show(data):
    print(json.dumps(data, indent=2, ensure_ascii=False), flush=True)


def request(app, token):
    """Only the author's explicit acceptance of the exact proposal creates requests."""
    s = app.snapshot
    app.accept("author" if "signers" in s else "john", token)
    changed = bool(s["previous"])
    requests = app.request(s["version"])
    # A prior process may have saved requests but failed to refresh the Doc.
    # Never rewind the display once any signer has already responded.
    if not any((app.work / "files" / rel).is_file() for rel in records.record_files(s)):
        if s.get("signers"):
            display(app, 3, checkpoint=False)
        elif changed:
            display(app, 5, app.check(), checkpoint=app.state["stage"] == 4)
        elif app.state["stage"] < 3:
            display(app, 3)
    show(requests)


def sign(app, actor, phase, promise=None, *, batch=False):
    if named_signers(app.snapshot) and actor not in app.snapshot["registry"]:
        by_name = {
            name_key(person["name"]): key for key, person in app.snapshot["registry"].items()
        }
        require(name_key(actor) in by_name, "Use a listed signer’s full name")
        actor = by_name[name_key(actor)]
    packet = app.review(actor, phase, promise=promise, batch=batch)
    req = packet["request"]
    practice = named_signers(app.snapshot)
    if practice:
        task = {"pre": "promises", "before": "before launch", "post": "after run"}[phase]
        print(f"{packet['name']} · {app.snapshot['version']} · {task}")
        if not app.snapshot.get("signers"):
            print("Practice experiment", packet["runtime"]["fixture"], packet["runtime"]["input"])
    else:
        print(f"{packet['name']} / {packet['role']} / {phase}")
        print(docs.badge(app.snapshot))
        print(f"Run {req['run']}\nRequest {req['request']}\nSetup {req['setup']}\nKey {req['key']}")
        print(
            f"Frozen snapshot in {app.work / 'files' / records.prefix(app.snapshot) / 'plan.json'}"
        )
        scenario = packet["scenario"]
        print(f"Modeled target {scenario['target']} / {scenario['network']}")
    print(f"Read the plan in {packet['doc']}")
    if packet.get("author_links"):
        show(packet["author_links"])
    if app.snapshot.get("signers"):
        print("Local demo keys only. No proof of identity or external consent.", NO_EXECUTION)
        print(*app.snapshot["review_notes"], sep="\n")
    else:
        print(docs.PRACTICE if practice else docs.NOTICE)
    evidence = packet["evidence"]
    if phase == "pre":
        print("Proposed decisions if you approve. Declining rejects all listed duties.")
        print(
            "Sign the promises only. Submit results when due."
            if practice
            else "Synthetic preflight evidence. No external consent has been granted."
        )
    else:
        print("Review each proposed result before signing.")
        if phase == "post":
            print(evidence["observations"])
            if evidence.get("observation_links"):
                print("Observation references only. Linked contents are unverified.")
                show(evidence["observation_links"])
            show(evidence["observed"])
    for row in packet["duties"]:
        pid = row["id"]
        if phase != "pre":
            print(f"Fulfills {packet['fulfills'][pid]} · {pid}")
        who = " + ".join(app.snapshot["registry"][a]["name"] for a in row["reviewers"])
        if practice:
            print(f"{pid} · {who} · {row['applies']} · {row['commitment']}")
            if row["evidence"] not in ("By approval", "Signed result"):
                print(f"Evidence needed · {row['evidence']}")
            if phase != "pre":
                note = evidence["evidence"][pid] or "Signed statement"
                print(f"Result · {packet['declaration'][pid]} · {note}")
                if refs := evidence.get("doc_notes", {}).get(pid, {}).get("links"):
                    print("References only. Linked contents are unverified.")
                    show(refs)
        else:
            print(f"\n{pid} / {' '.join(row['clauses'])} / {who} / {packet['declaration'][pid]}")
            print(f"{row['commitment']}  [{row['applies']}]")
        if phase == "pre" and not practice:
            print(f"{row['evidence']} / {evidence['results'].get(pid, 'missing')}")
            observation = evidence["observations"].get(pid)
            print(observation if isinstance(observation, str) else json.dumps(observation))
    options = "approve or decline" if phase == "pre" else "fulfill"
    action = history.answer(f"{packet['name']}, type {options}. Enter alone cancels. ").strip()
    if not action:
        print("Cancelled. No signature written.")
        return False
    if phase == "pre":
        require(action in ("approve", "decline"), "Expected approve or decline")
        app.respond(
            actor,
            packet["request"],
            approve=action == "approve",
            reviewed=packet["review"],
            promise=promise,
        )
    else:
        require(action == "fulfill", "Expected fulfill")
        app.fulfill(actor, reviewed=packet["review"], phase=phase, promise=promise)
    print(f"Signed locally for {packet['name'] if practice else actor}.")
    return True


def report(app):
    actual = completed(app.work, app.snapshot)
    observations = app.read().observations()
    show(dict(**observations, execution=actual))
    answer = history.answer(
        "John, type confirm if duties were met with P2 exempt, or enter outcome exceptions "
        'as JSON (for example {"P7":"violated"}). Enter alone cancels. '
    ).strip()
    if answer:
        exceptions = {} if answer == "confirm" else json.loads(answer)
        require(isinstance(exceptions, dict), "Expected outcome exceptions by promise")
        show(app.report("john", exceptions=exceptions, reviewed=observations))


def verify(app, phase, update, *, run=None):
    if update:
        require(app.current["requests"], "Review and request approvals first")
        s = app.snapshot
        if phase is None:
            phase = verification_phase(app.work, s)
        if phase == "post":
            completed(app.work, s)
            report_file = app.work / "files" / records.prefix(s) / "results.json"
            require(s.get("practice") or report_file.is_file(), "John must submit a report first")
        else:
            require(observed(app.work, s) is None, "Execution already attempted. Use --phase post.")
        try:
            app.publish()
        except (ValueError, OSError, SubprocessError) as exc:
            # No verification ran. A publication failure differs from a policy refusal.
            show(
                dict(
                    ready=False,
                    phase=phase,
                    version=s["version"],
                    run=s["run"],
                    error="publication",
                    asexec_checks={},
                    reasons=[explanation(exc)],
                )
            )
            raise SystemExit(1) from exc
    result = app.check(phase, run=run)
    if update:
        if phase == "post":
            n = 7
            complete = result["records_accounted_for"] and not result.get("changed_fulfillments")
        elif app.snapshot["scenario_setup"]["requested_contact"] == "live":
            n, complete = 4, result["reasons"] == [records.MISSING_CONSENT]
        else:
            n, complete = 6, result["ready"]
        if phase == "post" and result.get("document_matches") is None:
            show(result)
            raise SystemExit(2)
        display(app, n, result, checkpoint=complete and app.state["stage"] == n - 1)
        if n == 7 and complete and result["document_matches"]:
            export_pdf(app)
    if app.state.get("people") and update:
        if phase == "post" and not result["document_matches"]:
            print("Document changed. Results cover only the recorded run.")
        if phase == "pre":
            print("Ready to run the practice experiment:", result["ready"])
        else:
            print("Records accounted for:", result["records_accounted_for"])
            print("Promises fulfilled:", result["promises_fulfilled"])
        for reason in result["reasons"]:
            print(reason)
    else:
        show(result)
    if not result["ready"]:
        raise SystemExit(2)


@history.operation
def command(app, options):
    operate(app, argparse.Namespace(**options))


def operate(app, args):
    match args.operation:
        case "practice":
            from .practice import guide

            try:
                guide(app, args, sign, verify)
            except EOFError:
                if not args.pause:
                    raise
                history.note("paused")
                print("\nPaused. Resume practice with the same work directory.")
        case "fulfillments":
            from .practice import fulfillments

            result = fulfillments(app, args.phase, args.accept)
            show(result)
            if not result["can_request"]:
                raise SystemExit(2)
        case "demo":
            require(
                not app.state.get("existing"),
                "Use sync for an existing plan. Replay needs a fresh work directory.",
            )
            replay(
                app,
                until=args.until,
                pause=args.pause,
                source=args.source,
                parent=args.parent,
                destination=args.destination,
            )
        case "sync" | "clone":
            s = app.sync(
                clone=args.operation == "clone",
                reextract=args.reextract,
                commitments=getattr(args, "commitments", False),
            )
            token = digest(s) if not s["issues"] else None
            if sys.stdout.isatty():
                print(docs.badge(s), app.state["doc_url"], s["proposal"]["summary"], sep="\n")
                print("\n".join(s["diff"]) or s["text"])
                if "signers" in s:
                    if s["diff"]:
                        print(s["text"])
                    print(NO_EXECUTION, *s["review_notes"], sep="\n")
                print(*s["issues"], sep="\n")
                if token and s.get("practice"):
                    print("Review token", token)
                    print("Resume with practice to review this register.")
                elif token:
                    print(f"After reviewing the register, use request --accept {token}")
            else:
                show(dict(proposal=s, review=token))
        case "request":
            request(app, args.accept)
        case "sign":
            if args.accept:
                require(args.accept == digest(app.snapshot), "Review the current register first")
            actors = args.actor if isinstance(args.actor, list) else [args.actor]
            if len(actors) > 1:
                require(app.snapshot.get("signers"), "Use one actor for this workflow")
                roster = {name_key(name) for name in app.snapshot["signers"]}
                names = {name_key(name) for name in actors}
                require(len(names) == len(actors) and names <= roster, "Use distinct signer names")
            signed = False
            try:
                for actor in actors:
                    if not sign(
                        app,
                        actor,
                        args.phase,
                        getattr(args, "promise", None),
                        batch=len(actors) > 1,
                    ):
                        break
                    signed = True
            finally:
                app._preview_page = None
            if signed and args.update:
                verify(app, "post" if args.phase == "post" else "pre", True)
        case "run":
            from .practice import run

            show(run(app))
        case "report":
            report(app)
        case "verify":
            verify(app, args.phase, args.update, run=args.run_id)


def doc_id(value):
    """Accept the link copied from the browser, including a tab or heading."""
    match = re.fullmatch(
        r"(?:https://docs\.google\.com/document/(?:u/\d+/)?d/)?([a-zA-Z0-9_-]+)(?:[/?#].*)?", value
    )
    if not match or ("/" in value and not value.startswith("https://docs.google.com/document/")):
        raise argparse.ArgumentTypeError("Paste a Google Docs URL or document ID")
    return match[1]


def main():
    parser = argparse.ArgumentParser(description="Risk Plan Signing")
    parser.add_argument(
        "operation",
        choices=[
            "history",
            "practice",
            "evidence",
            "fulfillments",
            "demo",
            "sync",
            "clone",
            "request",
            "sign",
            "verify",
            "run",
            "report",
        ],
    )
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--people", help="Comma-separated fictional signers")
    parser.add_argument("--draft", help="Create a new private Doc from plain text")
    parser.add_argument("--source")
    parser.add_argument("--parent")
    parser.add_argument(
        "--destination", type=doc_id, help="Google Doc URL or ID. Sync edits the document in place."
    )
    parser.add_argument(
        "--reextract",
        action="store_true",
        help="Replace an unsigned proposal from the current plan, ignoring the old register",
    )
    parser.add_argument(
        "--commitments",
        action="store_true",
        help="Propose local demo signatures from the document roster without execution",
    )
    parser.add_argument("--pause", action="store_true")
    parser.add_argument("--until", type=int, choices=range(1, 8), default=7)
    parser.add_argument(
        "--phase",
        choices=["pre", "before", "post"],
        help="verify automatically selects pre or post for the selected run",
    )
    parser.add_argument("--actor", action="append", help="Repeat for each document signer")
    parser.add_argument("--promise", help="Sign one promise or draft one practice result")
    parser.add_argument("--run-id", help="Verify one execution against its saved records")
    parser.add_argument("--accept", help="bind decisions to the reviewed snapshot")
    parser.add_argument("--update", action="store_true", help="publish and refresh on verify")
    parser.add_argument("--event", type=int, help="Read one full private history entry")
    args = parser.parse_args()
    if args.operation == "evidence":
        args.operation = "fulfillments"  # Stable operation in saved histories.
    if args.operation != "verify" and args.phase is None:
        args.phase = "pre"
    if args.promise is not None and (
        not args.promise
        or args.operation not in ("practice", "sign")
        or (args.operation == "practice" and not args.accept)
    ):
        parser.error("Use sign --promise ID or practice --promise ID --accept TOKEN")
    if args.actor and args.operation != "sign":
        parser.error("Use sign --actor for one person's decision")
    if args.accept and args.operation not in ("request", "sign", "practice", "fulfillments"):
        parser.error("--accept requires request, sign, practice or evidence")
    if args.update and args.operation not in ("verify", "sign"):
        parser.error("--update requires verify or sign")
    if args.operation == "history":
        try:
            entry = history.replay(args.work, args.event)
            if entry is not None:
                show(entry)
        except (OSError, ValueError) as exc:
            parser.error(explanation(exc) if isinstance(exc, OSError) else str(exc))
        return
    if args.event is not None:
        parser.error("--event requires history")
    if args.run_id and (args.operation != "verify" or args.update):
        parser.error("--run-id requires read-only verify")
    if args.phase == "before" and args.operation not in ("sign", "fulfillments"):
        parser.error("Use sign or evidence --phase before or verify --phase pre")
    if args.operation == "fulfillments" and args.phase == "pre":
        parser.error("Use evidence --phase before or --phase post")
    if args.commitments and args.operation != "sync":
        parser.error("Use sync --commitments")
    if args.reextract and args.operation != "sync":
        parser.error("--reextract requires sync")
    if args.operation == "sign" and not args.actor:
        parser.error("sign requires --actor")
    if args.operation == "request" and not args.accept:
        parser.error("request requires --accept")
    os.umask(0o077)
    try:
        args.work.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (args.work / ".lock").open("a") as lock, Google() as google:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            app = Workflow(args.work, google)
            if args.operation == "sync" and args.destination:
                if app.state and app.state["doc"] != args.destination:
                    parser.error("Use a fresh directory for this document")
                app.initialize(destination=args.destination, parent=args.parent, existing=True)
            if not app.state and args.operation not in ("demo", "practice"):
                parser.error("Initialize with demo --until 1 first")
            if app.state.get("people") and args.operation not in (
                "practice",
                "fulfillments",
                "sync",
                "sign",
                "verify",
                "run",
            ):
                parser.error("Resume with practice")
            if args.operation in ("sign", "run", "request", "report") or (
                args.operation == "verify" and args.update
            ):
                if not app.state["versions"]:
                    parser.error("Use sync to propose promises first")
            command(app, {k: v for k, v in vars(args).items() if k != "work"})
    except UploadRequired as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(3) from None
    except (AsexecError, ValueError, OSError, EOFError, SubprocessError) as exc:
        print(explanation(exc), file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
