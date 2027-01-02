"""A single-user, loopback-only experiment dashboard."""

import argparse
import fcntl
import json
import os
import secrets
import subprocess
from contextlib import contextmanager
from getpass import getuser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from examples.google_docs_demo import policy, records

from .journal import DECISIONS, process, verify_saved
from .model import snapshot, summarize, workspace

HERE = Path(__file__).parent


def page(preview=None, *, hosted=False, managed=False, team=False):
    html = (HERE / "index.html").read_text()
    data = json.dumps(preview).replace("<", r"\u003c")
    return (
        html.replace("/* STYLE */", (HERE / "style.css").read_text())
        .replace("/* HOSTED */", json.dumps(hosted))
        .replace("/* TEAM */", json.dumps(team))
        .replace("/* ACTIONS */", (HERE / "actions.js").read_text())
        .replace("/* DIRECTORY */", (HERE / "directory.js").read_text())
        .replace("/* PEOPLE */", (HERE / "people.js").read_text())
        .replace("/* MANAGED */", json.dumps(managed or hosted))
        .replace("/* WORKFLOW */", (HERE / "workflow.js").read_text())
        .replace("/* APP */", (HERE / "app.js").read_text())
        .replace("/* DATA */", data)
    ).encode()


@contextmanager
def locked(path):
    work = path if path.is_dir() else path.parent
    policy.require(not work.stat().st_mode & 0o077, "Use a private directory (chmod 700)")
    with os.fdopen(
        os.open(work / ".lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "a"
    ) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Portfolio:
    def __init__(self, paths):
        self.paths = paths
        self.lock = Lock()

    def directory(self, change=None):
        base = self.paths[0]
        path = (base if base.is_dir() else base.parent) / "dashboard-directory.json"
        with self.lock, locked(base):
            entries = records.load_json(path) if path.exists() else []
            payload = dict(records=entries, actor=getuser(), change=change)
            response = subprocess.run(
                ["node", str(HERE / "directory.cjs")],
                input=json.dumps(payload),
                text=True,
                capture_output=True,
                check=True,
                timeout=10,
            )
            result = json.loads(response.stdout)
            policy.require("error" not in result, result.get("error"))
            if result["added"]:
                records.save(path, [*entries, result["added"]])
            return result["people"]

    def load(self, change=None, *, proof=None):
        runs = []
        with self.lock:
            for path in self.paths:
                with locked(path):
                    if path.is_dir():
                        source = workspace(path)
                        journal = path / "dashboard-changes.json"
                    else:
                        source = [snapshot(path)]
                        journal = path.with_suffix(".changes.json")
                    changes = records.load_json(journal) if journal.exists() else []
                    for run in source:
                        replay = []
                        for event in changes:
                            if event["run"] != run["id"] and event["run"] not in run.get(
                                "prior_runs", []
                            ):
                                continue
                            if not event.get("kind"):
                                # Existing v1 drafts keep their original wording and audit entries.
                                from .model import revise

                                if event["run"] == run["id"] and run["editable"]:
                                    revise(run, event)
                                else:
                                    run["history"].append(event["history"])
                                continue
                            if event["run"] == run["id"] and (
                                run["editable"]
                                or (
                                    run.get("canReport")
                                    and (event.get("after") or {}).get("phase") == "post"
                                    and event["kind"] in ("result", "request")
                                )
                            ):
                                if not run["demo"] and event["kind"] in DECISIONS:
                                    verify_saved(path, event)
                                replay.append(event)
                            else:
                                run["events"].append(event)
                        if replay:
                            process(path, run, replay)
                        run["history"].sort(key=lambda c: c["at"] or "")
                        run["events"].sort(key=lambda c: c["at"] or "")
                        summarize(run)
                        if change and change["run"] == run["id"]:
                            policy.require(
                                change["revision"] == run["revision"],
                                "Register changed. Refresh before editing.",
                            )
                            event = process(path, run, [], change, proof, len(changes) + 1)
                            records.save(journal, [*changes, event])
                            return summarize(run)
                        runs.append(run)
        policy.require(not change, "Unknown run")
        policy.require(len({r["id"] for r in runs}) == len(runs), "Duplicate run")
        return runs


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, data, mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline';"
            " connect-src 'self'; frame-ancestors 'none'; base-uri 'none';"
            " form-action 'none'",
        )
        try:
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            # A navigation can close the socket after the transaction committed.
            self.close_connection = True

    def handle_request(self, write=False):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != host:
            return self.reply(403, b"{}")
        if not write and self.path.partition("?")[0] == "/":
            return self.reply(
                200, page(managed=getattr(self.server, "managed", False)), "text/html"
            )
        if self.path not in (
            ("/board", "/status")
            if getattr(self.server, "managed", False)
            else ("/runs", "/people")
        ):
            return self.reply(404, b"{}")
        if not secrets.compare_digest(
            self.headers.get("Authorization", "").encode(), b"Bearer " + self.server.token.encode()
        ):
            return self.reply(403, b"{}")
        try:
            edit = None
            if write:
                if (
                    self.headers.get("Origin") != "http://" + host
                    or self.headers.get("Content-Type") != "application/json"
                ):
                    return self.reply(403, b"{}")
                length = int(self.headers["Content-Length"])
                policy.require(
                    0 < length <= (180000 if getattr(self.server, "managed", False) else 49152),
                    "Invalid request size",
                )
                edit = json.loads(self.rfile.read(length))
                policy.require(isinstance(edit, dict) and bool(edit), "Invalid edit")
            app = self.server.portfolio
            if getattr(self.server, "managed", False):
                if edit:
                    rid = app.execute(edit, getuser(), channel="local browser", owner_session=True)
                    result = dict(run=rid)
                    if edit["kind"] != "activity":
                        result["view"] = app.view(getuser())
                        result["view"].pop("activity")
                    return self.reply(200, json.dumps(result).encode())
                view = app.view(getuser())
                if self.path == "/status":
                    view = dict(revision=view["revision"])
                return self.reply(200, json.dumps(view).encode())
            data = app.directory(edit) if self.path == "/people" else app.load(edit)
            self.reply(200, json.dumps(data).encode())
        except policy.RuleError as exc:
            self.reply(409, json.dumps(dict(error=str(exc))).encode())
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            subprocess.SubprocessError,
            RuntimeError,
            AttributeError,
        ):
            self.reply(409, b'{"error":"Check the workspace or wait for sync, then refresh."}')

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request(True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", action="append", type=Path, default=[])
    parser.add_argument("--snapshot", action="append", type=Path, default=[])
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.workspace:
        from .board import Board

        if args.work or args.snapshot:
            parser.error("Choose the shared workspace or legacy snapshots")
        app = Board(args.workspace)
        if app.storage:
            parser.error("Use examples.dashboard.team serve for authenticated workspaces.")
        app.prepare_reviews()
    else:
        paths = [p.resolve(strict=True) for p in args.snapshot + args.work]
        if not paths or any(not (p / "session.json").is_file() for p in args.work):
            parser.error("Supply saved --work directories or --snapshot JSON")
        app = Portfolio(paths)
        if not app.load():
            parser.error("Sync a register before opening it")
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.managed = bool(args.workspace)
        server.portfolio = app
        server.token = secrets.token_urlsafe(32)
        print(f"http://127.0.0.1:{server.server_port}/#{server.token}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
