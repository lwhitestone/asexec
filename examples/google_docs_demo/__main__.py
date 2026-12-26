import argparse
import fcntl
import json
import os
from pathlib import Path

from .acceptance import replay
from .google import Google
from .workflow import Workflow


def main():
    parser = argparse.ArgumentParser(description="Seven steps in a private Google Doc")
    parser.add_argument("operation", choices=["demo", "verify", "sync"])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--source")
    parser.add_argument("--parent")
    parser.add_argument("--destination")
    parser.add_argument("--pause", action="store_true")
    parser.add_argument("--until", type=int, choices=range(1, 8), default=7)
    parser.add_argument("--phase", choices=["pre", "post"], default="pre")
    args = parser.parse_args()
    os.umask(0o077)
    args.work.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (args.work / ".lock").open("a") as lock, Google() as google:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        app = Workflow(args.work, google)
        if args.operation == "demo":
            replay(
                app,
                until=args.until,
                pause=args.pause,
                source=args.source,
                parent=args.parent,
                destination=args.destination,
            )
        elif args.operation == "sync":
            print(json.dumps(app.sync(), indent=2))
        else:
            result = app.check(args.phase)
            print(json.dumps(result, indent=2))
            if not result["ready"]:
                raise SystemExit(2)


if __name__ == "__main__":
    main()
