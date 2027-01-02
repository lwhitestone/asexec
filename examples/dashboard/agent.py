"""Drive the same transactions as the dashboard. Reads JSON on stdin for 'do'."""

import argparse
import json
import sys
import tempfile
from getpass import getuser
from pathlib import Path

from . import drafts
from .board import Board, digest, lookup, plans, read_plan, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--operator", help="Person directing this action (self-reported)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("view")
    commands.add_parser("do")
    commands.add_parser("upgrade")
    regenerate = commands.add_parser(
        "draft", help="Refresh titles and prepare unsigned simulated examples"
    )
    regenerate.add_argument("run")
    for name in ("approveKey", "revokeKey"):
        commands.add_parser(name).add_argument("keyid")
    enroll = commands.add_parser(
        "enroll", help="Stage a teammate's public file for administrator approval."
    )
    enroll.add_argument("name")
    enroll.add_argument("title")
    enroll.add_argument("file", type=Path)
    export = commands.add_parser("packet")
    for name in ("run", "id", "name", "kind"):
        export.add_argument(name)
    args = parser.parse_args()
    board = Board(args.workspace)
    actor = getuser()

    def execute(action, **kwargs):
        if args.operator:
            action["operator"] = args.operator
        return board.execute(action, actor, **kwargs)

    if args.command == "view":
        execute(dict(kind="activity", description="Viewed dashboard via CLI"))
        result = board.view(actor)
    elif args.command == "draft":
        with board.transaction(changed=False) as state:
            run = lookup(state["runs"], args.run)
            published = state.get("published", {}).get(run["doc"], [])
        require(
            digest(plans.original(read_plan(run["doc"]), published)) == run["plan"], "Plan changed."
        )
        with tempfile.TemporaryDirectory() as folder:
            proposal = drafts.generate(run, Path(folder))
        action = dict(
            kind="wording",
            run=run["id"],
            revision=run["revision"],
            original=digest(drafts.inputs(run)),
            **proposal,
        )
        execute(dict(action, operationId=digest(action)), admin=True)
        result = proposal
    elif args.command == "upgrade":
        execute(dict(kind="upgrade"), admin=True)
        result = [
            dict(
                id=r["id"],
                version=r["version"],
                promises=len(r["rows"]),
                pre=r["pre"],
                post=r["post"],
            )
            for r in board.view()["runs"]
        ]
    elif args.command == "enroll":
        current = next((p for p in board.view()["people"] if p["name"] == args.name), None)
        execute(
            dict(
                kind="upload",
                name=args.name,
                title=args.title,
                file=json.loads(args.file.read_text()),
                revision=current["revision"] if current else 0,
            ),
            admin=True,
            profile_owner="enrolled:" + args.name,
        )
        result = board.view()["people"]
    elif args.command == "packet":
        view = board.view()
        run = lookup(view["runs"], args.run)
        assigned = {args.name}
        assigned.update(p.get("originalName") for p in view["demoPeople"] if p["name"] == args.name)
        row = lookup(run["rows"], args.id)
        signer = next(s for s in row["signers"] if s["name"] in assigned)
        execute(
            dict(
                kind="activity",
                run=args.run,
                description=f"Exported {args.kind} request for {args.id} · {args.name}",
            )
        )
        result = dict(payload=signer["packets"][args.kind])
    else:
        admin = args.command != "do"
        action = dict(kind=args.command, keyid=args.keyid) if admin else json.load(sys.stdin)
        rid = execute(action, admin=admin)
        view = board.view(actor)
        result = lookup(view["runs"], rid) if rid else view["people"]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
