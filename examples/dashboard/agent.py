"""Drive the same transactions as the dashboard. Reads JSON on stdin for 'do'."""

import argparse
import json
import sys
from getpass import getuser
from pathlib import Path

from .board import Board, lookup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("view")
    commands.add_parser("do")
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
    if args.command == "view":
        result = board.view(actor)
    elif args.command == "enroll":
        current = next((p for p in board.view()["people"] if p["name"] == args.name), None)
        board.execute(
            dict(
                kind="upload",
                name=args.name,
                title=args.title,
                file=json.loads(args.file.read_text()),
                revision=current["revision"] if current else 0,
            ),
            actor,
            admin=True,
            profile_owner="enrolled:" + args.name,
        )
        result = board.view()["people"]
    elif args.command == "packet":
        run = lookup(board.view()["runs"], args.run)
        row = lookup(run["rows"], args.id)
        signer = next(s for s in row["signers"] if s["name"] == args.name)
        result = dict(payload=signer["packets"][args.kind])
    else:
        admin = args.command != "do"
        action = dict(kind=args.command, keyid=args.keyid) if admin else json.load(sys.stdin)
        rid = board.execute(action, actor, admin=admin)
        view = board.view(actor)
        result = lookup(view["runs"], rid) if rid else view["people"]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
