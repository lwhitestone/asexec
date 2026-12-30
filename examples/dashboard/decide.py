"""Sign one specific deletion review using the assigned local AsExec key."""

import argparse
from pathlib import Path

from asexec import keys
from examples.google_docs_demo import records

from .__main__ import Portfolio
from .journal import decision_bytes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("promise")
    args = parser.parse_args()
    work = args.work.resolve()
    portfolio = Portfolio([work])
    run = portfolio.load()[-1]
    row = next(p for p in run["rows"] if p["id"] == args.promise)
    d = row["deletion"]
    print(run["title"], run["id"], row["id"], row["text"], d["actor"], d["reason"], sep="\n")
    decision = input(f"{d['role']}, type approve or decline to sign this decision. ")
    if decision not in ("approve", "decline"):
        return
    change = dict(
        kind=decision + "Delete",
        run=run["id"],
        revision=run["revision"],
        id=row["id"],
        requestId=d["id"],
    )
    s = records.load_json(work / "session.json")["versions"][-1]["snapshot"]
    actor = next(k for k, v in s["registry"].items() if v["name"] == d["role"])
    records.public_id(work, actor)
    secret = work / "keys" / (actor + ".key")
    if secret.is_symlink() or secret.stat().st_nlink != 1 or secret.stat().st_mode & 0o077:
        raise ValueError("Unsafe signer key")
    private, _ = keys.load_signing_key(str(secret))
    proof = keys.sign(private, decision_bytes(run, row, change)).hex()
    portfolio.load(change, proof=proof)
    print("Signed decision saved.")


if __name__ == "__main__":
    main()
