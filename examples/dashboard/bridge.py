"""Outbound relay for an owner-private Site. Credentials arrive only via stdin."""

import argparse
import base64
import gzip
import json
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path
from urllib import request
from urllib.parse import urlsplit

from asexec import keys
from examples.google_docs_demo.policy import RuleError, digest, require

from .board import Board, event, timestamp
from .plans import passages


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Relay:
    def __init__(self, site, token, key):
        url = urlsplit(site)
        require(
            url.scheme == "https"
            and url.hostname.endswith(".chatgpt.site")
            and not url.username
            and not url.port
            and not url.query
            and not url.fragment
            and url.path in ("", "/"),
            "Use the exact private Site origin.",
        )
        self.url = site.rstrip("/") + "/sync"
        self.secret = token
        self.key = keys.load_signing_key(str(key))[0]

    def call(self, **fields):
        body = json.dumps(dict(fields, at=int(time.time() * 1000))).encode()
        headers = {
            "OAI-Sites-Authorization": "Bearer " + self.secret,
            "X-Board-Signature": keys.sign(self.key, body).hex(),
            "Content-Type": "application/json",
        }
        req = request.Request(self.url, data=body, headers=headers)
        with request.build_opener(NoRedirect).open(req, timeout=25) as response:
            return json.load(response)


def bootstrap(board, data, draft, plan):
    """Import the existing audited demo once. Preserve historical snapshots verbatim."""
    require(not board.file.exists(), "Workspace already initialized.")
    with board.transaction() as state:
        owners = {e["identityId"] for r in data["runs"] for e in r["events"] if e.get("identityId")}
        require(len(owners) == 1, "Confirm one original owner before connecting.")
        state["owner"] = owners.pop()
        for entry in data["keys"]:
            entry.update(
                keyid=keys.derive_keyid(bytes.fromhex(entry["public_key"])),
                status="Pending",
                reviews=[],
            )
            state["keys"].append(entry)
        state["runs"] = data["runs"]
        for r in state["runs"]:
            r.update(editable=False, canReport=False, managed=False)
            if r["id"] != draft:
                r.update(notice="Archived · " + r["notice"], draft=False)
                continue
            require(
                r["demo"]
                and not r.get("finished")
                and not any(p.get("deletion") for p in r["rows"]),
                "Review unresolved legacy records first.",
            )
            r.update(
                managed=True,
                editable=True,
                plan=digest(plan),
                sources=passages(plan),
                review=[
                    "Check previous edits against the linked plan before requesting signatures."
                ],
                nextId=max(int(p["id"][1:]) for p in [*r["rows"], *r["history"]]) + 1,
            )
            event(
                r,
                "Workspace migration",
                timestamp(),
                "import",
                "Require verified signatures for this version",
                before=r["rows"],
            )
            for p in r["rows"]:
                for k in ("edited", "request", "promiseRequest", "fulfillmentRequest", "record"):
                    p.pop(k, None)
                p.update(note="", outcome="")
        require(any(r["managed"] for r in state["runs"]), "Unknown demo draft.")


def perform(board, job, owner):
    try:
        require(job["actor"] == owner, "This workspace is owner-private.")
        action = json.loads(job["action"])
        rid = board.execute(
            action, job["actor"], job=job["id"], channel="private site", owner_session=True
        )
        return dict(done=True, run=rid)
    except RuleError as exc:
        return dict(done=True, error=str(exc))
    except Exception as exc:
        print("Action failed", type(exc).__name__, flush=True)
        return dict(
            done=True,
            error="Agent failed. Check the fields, document access and connection.",
        )


def serve(board, relay, owner):
    board.prepare_reviews()
    previous = None
    pending = {}
    active_until = 0.0
    with ThreadPoolExecutor(max_workers=1) as pool:
        while True:
            try:
                ack = {k: f.result() for k, f in pending.items() if f.done()}
                receipt = board.file.with_name("drive.json")
                changed = (
                    board.file.stat().st_mtime_ns,
                    receipt.stat().st_mtime_ns if receipt.exists() else None,
                )
                update = {}
                if previous != changed:
                    view = board.view()
                    data = gzip.compress(
                        json.dumps(view, separators=(",", ":")).encode(), compresslevel=2
                    )
                    update = dict(revision=view["revision"], view=base64.b64encode(data).decode())
                response = relay.call(
                    ack=ack,
                    owner=owner,
                    listen=not pending,
                    active=time.monotonic() < active_until,
                    **update,
                )
                previous = changed
                for k in ack:
                    pending.pop(k)
                for job in response["jobs"]:
                    if job["id"] not in pending:
                        pending[job["id"]] = pool.submit(perform, board, job, owner)
                # Wake immediately after verification. Keep the outbound relay
                # responsive between reviews, back off when the workspace is idle.
                if pending:
                    active_until = time.monotonic() + 60
                    wait(pending.values(), timeout=3, return_when=FIRST_COMPLETED)

            except Exception as exc:
                print("Relay unavailable", type(exc).__name__, getattr(exc, "code", ""), flush=True)
                time.sleep(12)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--site", required=True)
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--draft")
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--owner")
    args = parser.parse_args()
    board = Board(args.workspace)
    require(not board.storage, "Use the authenticated gateway for a team workspace.")
    token = sys.stdin.readline().strip()
    require(token, "Missing private Site service access.")
    relay = Relay(args.site, token, args.key)
    if args.draft:
        bootstrap(board, relay.call(bootstrap=True), args.draft, args.plan.read_text())
    if args.owner and not board.file.exists():
        with board.transaction() as state:
            state["owner"] = args.owner
    owner = json.loads(board.file.read_text())["owner"]
    serve(board, relay, owner)


if __name__ == "__main__":
    main()
