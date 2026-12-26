"""Interactive rehearsal for an operator's own fictional plan and signer roster."""

from . import docs, records
from .acceptance import display
from .policy import digest, require, roster
from .workflow import completed, observed


def start(app, args):
    state = app.state
    names = [s.strip() for s in args.people.split(",")] if args.people else state.get("people")
    roster(names)
    if state:
        require(names == state.get("people"), "Use the original signer roster or a fresh directory")
        require(not args.destination or state["doc"] == args.destination, "Wrong document")
        require(not args.draft or args.draft == state.get("draft_input"), "Wrong draft")
    else:
        require(bool(args.draft) != bool(args.destination), "Choose --draft or --destination")
        require(args.draft is None or args.draft.strip(), "Empty draft")
    url = app.initialize(
        destination=args.destination,
        parent=args.parent,
        existing=bool(args.destination),
        people=names,
        draft_input=args.draft,
    )
    print(url, flush=True)
    if not app.state.get("stage"):
        page = app.read()
        draft = app.state["draft_input"]
        if not page.text:
            page = page.replace(app.google, [(0, 0, draft)])
        require(page.text == draft, "Review changes to the new draft")
        records.save(app.work / "step-01.json", page.raw, immutable=True)
        app.state.update(stage=1, draft=draft)
        app.log("draft")


def collect(app, phase, sign):
    base = app.work / "files" / records.prefix(app.snapshot)
    for actor in app.current["requests"]:
        suffix = "-post.json" if phase == "post" else ".json"
        if not (base / (actor + suffix)).exists():
            sign(app, actor, phase)


def evidence(rows, *, post=False):
    notes, exceptions = {}, {}
    for row in rows:
        pid = row["id"]
        print(pid, row["commitment"], row["applies"], row["evidence"], sep=" / ")
        if post:
            outcome = input("Outcome (fulfilled, violated, blocked, not verified): ").strip()
            require(
                outcome in ("fulfilled", "violated", "blocked", "not verified"), "Invalid outcome"
            )
            if outcome != "fulfilled":
                exceptions[pid] = outcome
        note = input(
            "Fictional result evidence: "
            if post
            else "Fictional evidence or preparation for a future duty: "
        ).strip()
        require(note, "Missing evidence")
        notes[pid] = note
    return notes, exceptions


def guide(app, args, sign, verify):
    start(app, args)
    print(docs.PRACTICE)
    s = app.sync()
    print(docs.badge(s), s["plan"], s["text"], sep="\n")
    require(not s["issues"], "\n".join(s["issues"]))
    base = app.work / "files" / records.prefix(s)
    if not app.current["requests"]:
        require(
            input(
                "Check coverage, names and scope. Type accept for fictional local practice only: "
            ).strip()
            == "accept",
            "Paused. Edit and repeat practice.",
        )
        app.accept("john", digest(s))
        if (base / "preflight.json").exists():
            checks = records.load_json(base / "preflight.json")
        else:
            notes, _ = evidence(s["register"])
            require(
                input("Type pass only if all fictional prerequisites are met: ").strip() == "pass",
                "Preflight incomplete",
            )
            checks = records.checks(s, notes)
        app.request(s["version"], preflight=checks)
    if not observed(app.work, s):
        if not any((base / f"{a}.json").exists() for a in s["registry"]):
            display(app, 3, checkpoint=False)
        collect(app, "pre", sign)
        verify(app, "pre", True)
        require(
            input("Type run to start the local sum fixture: ").strip() == "run",
            "Paused before launch",
        )
        app.launch()
    print(completed(app.work, s))
    if not (base / "results.json").exists():
        observations = app.read().part(docs.OBS)
        print("Proposed observations", observations)
        notes, exceptions = evidence(s["register"], post=True)
        app.report("john", exceptions=exceptions, reviewed=observations, evidence=notes)
    collect(app, "post", sign)
    verify(app, "post", True)
    print(app.state["doc_url"])
