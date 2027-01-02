"""Work that outlives one request: drafting promises and following linked Google Docs.

Browsers, agents and proxies drop slow requests at different times. Drafting a long plan can
take ten minutes, so no caller ever holds one connection open for it.
"""

import json
import sys
import threading
import time
from concurrent.futures import Future
from datetime import UTC, datetime

from examples.google_docs_demo.policy import RuleError, digest, require

from . import board as boards
from . import plans

SLOW = ("addPlan", "extract", "updateSource")
# Answer an agent well before the shortest client limit, which is 60 seconds.
ANSWER_SECONDS = 40
CHECK_SECONDS = 30
RETRY_SECONDS = 600
ACTOR = "AsExec"


class Jobs:
    """Run each slow action once, however often its caller asks."""

    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}

    def start(self, account, action, work, owner=None):
        key = digest([account, action["operationId"]])
        with self.lock:
            # Forget old results. The register still recognises their operation IDs.
            for old in [k for k, j in self.jobs.items() if j["future"].done()][:-50]:
                del self.jobs[old]
            job = self.jobs.get(key)
            if job:
                require(job["action"] == action, "Operation ID already used for different data.")
                return key, job["future"]
            future = Future()
            self.jobs[key] = dict(
                action=action, future=future, account=account, owner=owner, began=time.time()
            )

        def run():
            try:
                future.set_result(work())
            except BaseException as exc:
                future.set_exception(exc)

        # A daemon thread lets the gateway stop during a draft. Nothing is saved until the end.
        threading.Thread(target=run, daemon=True).start()
        return key, future

    def find(self, account, key):
        with self.lock:
            job = self.jobs.get(key)
        require(
            job and job["account"] == account,
            "The gateway restarted before the promises were saved. Try again.",
        )
        return job["future"]

    def imports(self, owner):
        """New plans being drafted, so every dashboard can show them before they are saved.

        The whole team sees a running or finished import. Only its owner sees a failure.
        """
        with self.lock:
            jobs = [(k, j) for k, j in self.jobs.items() if j["action"].get("kind") == "addPlan"]
        found = []
        for key, job in jobs:
            item = dict(
                id=key,
                title=str(job["action"].get("title", "")).strip()[:160] or "New plan",
                seconds=int(time.time() - job["began"]),
            )
            if job["future"].done():
                failure = job["future"].exception()
                if failure and job["owner"] != owner:
                    continue
                item.update(
                    dict(run=job["future"].result())
                    if not failure
                    else dict(
                        error=str(failure)
                        if isinstance(failure, RuleError)
                        else "Could not confirm. Reload and check history."
                    )
                )
            found.append(item)
        return found


class DocWatcher:
    """Keep promises in step with each linked Google Doc until its run is recorded.

    A change pauses the signatures at once. The promises update after the text has stayed the
    same for a full interval, so half-typed edits are never drafted and an undo loses nothing.
    """

    def __init__(self, board):
        self.board = board
        self.status = {}

    def start(self):
        def loop():
            while True:
                time.sleep(CHECK_SECONDS)
                try:
                    self.check()
                except Exception as exc:  # A failed pass must not end all later checks.
                    print("Google Doc check failed:", repr(exc), file=sys.stderr, flush=True)

        threading.Thread(target=loop, daemon=True).start()

    def describe(self, run):
        known = self.status.get(run["id"], {})
        return {k: known[k] for k in ("error", "updating") if known.get(k)}

    def check(self):
        state = json.loads(self.board.raw())
        allowed = self.board.allowed_docs
        runs = [
            r
            for r in state["runs"]
            if boards.follows_doc(r) and (allowed is None or r["doc"] in allowed)
        ]
        for gone in self.status.keys() - {r["id"] for r in runs}:
            del self.status[gone]
        for run in runs:
            known = self.status.setdefault(run["id"], {})
            try:
                raw = boards.read_plan(run["doc"])
                text = plans.original(raw, state.get("published", {}).get(run["doc"], []))
            except Exception as exc:
                self.fail(known, "Could not read the Google Doc.", exc)
                continue
            if known.get("unread"):
                known.update(error=None, unread=False)
            self.follow(run, known, digest(text))

    def follow(self, run, known, current):
        if current == run["plan"] and not run.get("sourceChanged"):
            known.clear()
            return
        if current != run["plan"]:
            if not run.get("sourceChanged"):
                self.act(run, "checkSource")
            if known.get("seen") != current:
                known.clear()
                known["seen"] = current
                return
            if time.monotonic() < known.get("retry", 0):
                return
        known.update(updating=True, error=None)
        try:
            self.act(run, "updateSource")
            known.clear()
        except Exception as exc:
            known.update(updating=False, retry=time.monotonic() + RETRY_SECONDS)
            self.fail(known, "Could not update the promises.", exc, unread=False)

    def fail(self, known, message, exc, unread=True):
        reason = str(exc) if isinstance(exc, RuleError) else ""
        at = datetime.now(UTC).strftime("%H:%M UTC")
        known.update(unread=unread, error=" ".join(filter(None, (message, reason, f"({at})"))))
        print(message, repr(exc), file=sys.stderr, flush=True)

    def act(self, run, kind):
        action = dict(kind=kind, run=run["id"], operator=ACTOR)
        self.board.execute(action, ACTOR, channel="automatic")
