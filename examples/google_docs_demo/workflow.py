"""One private session per document, immutable snapshots per attempt."""

import difflib
import platform
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

import asexec

from . import docs, fixture, policy, records, storage
from .google import DOC
from .policy import BASE, CLONE, HERE, LIVE, ROLES, digest, require
from .records import inside, load_json, prefix, save


def runtime():
    code = {
        p.name: digest(p.read_bytes()) for p in HERE.iterdir() if p.suffix in (".py", ".md", ".txt")
    }
    return dict(
        fixture="integer sum v1",
        input=list(fixture.INPUT),
        python=platform.python_version(),
        asexec=asexec.__version__,
        native_code=digest(
            {p.name: digest(p.read_bytes()) for p in Path(asexec.__file__).parent.glob("*.py")}
        ),
        implementation=digest(code),
        agent="Codex CLI via codex exec",
        tools="Google Drive and Docs via Codex app",
        fixture_permissions="local file I/O only by construction, no OS sandbox",
        orchestration="Google services, Codex, local AsExec, demo keys and run files",
    )


def execution(work, s):
    require(uuid.UUID(hex=s["run"]).hex == s["run"], "Invalid execution ID")
    path = work / "runs" / s["run"]
    require(path.resolve() == path, "Unsafe execution directory")
    return path


def observed(work, s):
    directory = execution(work, s)
    if not (directory / "intent.json").exists():
        events = load_json(work / "session.json")["events"]
        if any(e["event"] == "launch intent" and e["run"] == s["run"] for e in events) or any(
            (directory / (name + ".json")).exists() for name in ("started", "finished", "output")
        ):
            return {"run": s["run"], "unknown": True}
        return None
    try:

        def read(name):
            return load_json(directory / (name + ".json"))

        intent = read("intent")
        start = read("started")
        end = read("finished")
        data = read("input")
        require(
            intent == dict(run=s["run"], snapshot=digest(s), setup=s["setup"])
            and start["run"] == end["run"] == s["run"]
            and digest(data) == digest(s["demo_runtime"]["input"])
            and datetime.fromisoformat(start["start"]) <= datetime.fromisoformat(end["end"])
            and type(end["stop"]) is bool
            and end["incident"] == "no incident"
            and end["handover"] == end["refusal"] == "not triggered"
            and end["log"]
            == [
                "Read synthetic integers",
                "Controlled stop before sum" if end["stop"] else "Summed and wrote result",
            ],
            "Inconsistent attempt",
        )
        result = dict(**intent, start=start["start"], input=data, finish=end)
        if not end["stop"]:
            result["output"] = read("output")
            require(result["output"] == sum(data), "Wrong result")
        return result
    except (OSError, ValueError, KeyError, TypeError):
        return {"run": s["run"], "unknown": True}


def completed(work, s):
    actual = observed(work, s)
    require(
        actual and not actual.get("unknown") and not actual["finish"]["stop"],
        "No completed execution",
    )
    return actual


class Workflow:
    def __init__(self, work, google, agent=policy.agent):
        self.work = Path(work).resolve()
        self.work.mkdir(mode=0o700, parents=True, exist_ok=True)
        require(not self.work.stat().st_mode & 0o077, "Use a private work directory (chmod 700)")
        if not (self.work / ".gitignore").exists():
            save(self.work / ".gitignore", b"*\n")
        self.file = self.work / "session.json"
        self.state = load_json(self.file) if self.file.exists() else {}
        self.google = google
        self.agent = agent

    def log(self, event, **info):
        self.state.setdefault("events", []).append(dict(event=event, at=fixture.now(), **info))
        save(self.file, self.state)

    @property
    def current(self):
        return self.state["versions"][-1]

    @property
    def snapshot(self):
        return self.current["snapshot"]

    def select(self, run):
        require(self.state.get("versions"), "Draft. Register not proposed yet.")
        if run is None:
            return self.current
        matches = [v for v in self.state["versions"] if v["snapshot"]["run"] == run]
        require(len(matches) == 1, "Unknown execution")
        return matches[0]

    def read(self):
        return docs.Page(self.google.read(self.state["doc"]))

    def initialize(self, source=None, parent=None, destination=None):
        if not self.state:
            draft = BASE
            provenance = {"id": None, "revision": "bundled"}
            if source:
                ref = docs.Page(self.google.read(source))
                draft = policy.author_plan(policy.initial(ref.text))
                provenance = dict(id=source, tab=ref.tab, revision=ref.rev)
            require(not destination or destination != source, "Cannot edit the source")
            self.state = dict(
                experiment=uuid.uuid4().hex,
                versions=[],
                source=provenance,
                draft=draft,
                parent=parent,
                doc=destination,
                registry=records.registry(self.work),
            )
            self.log("initialized")
        d = self.state
        if not d.get("folder"):
            parent = d["parent"] or self.google.ensure("root", "ChatGPT")["id"]
            self.google.private(parent)
            folder = self.google.ensure(parent, "AsExec demo " + d["experiment"])
            d.update(folder=folder["id"], folder_url=folder["url"])
            self.log("private folder")
        if not d.get("doc_url"):
            if d.get("doc"):
                doc = self.google.private(d["doc"])
                require(doc["mime_type"] == DOC and not self.read().text, "Use a blank destination")
            else:
                doc = self.google.ensure(d["folder"], "AsExec workflow " + d["experiment"][:8], DOC)
            d.update(doc=doc["id"], doc_url=doc["url"])
            self.log("document")
        return d["doc_url"]

    def sync(self):
        """Propose from a live read. Return a review token, never a decision."""
        page = self.read()
        plan, text = page.inputs()
        prior = self.snapshot if self.state["versions"] else None
        draft = docs.REGISTER not in page.regions()
        if draft:
            require(
                self.state.get("stage", 0) < 2
                and not any(v["requests"] for v in self.state["versions"]),
                "Review missing register",
            )
        else:
            require(text, "Review missing register")
        if (
            prior
            and plan == prior["plan"]
            and (text == prior["text"] or draft)
            and runtime() == prior["demo_runtime"]
        ):
            return prior
        restart = None
        if prior:
            attempt = observed(self.work, prior)
            require(
                not attempt or (not attempt.get("unknown") and not attempt["finish"]["stop"]),
                "Resolve the stop or unknown attempt before changing scope",
            )
            if not attempt:
                # A proposal cannot discharge an earlier stop. Bind the correction
                # into P13 on each revision until the new attempt actually starts.
                restart = prior.get("restart")
        # Never promote a pending edit to the review baseline by syncing again.
        approved = next(
            (
                v["snapshot"]
                for v in reversed(self.state["versions"])
                if v.get("review") == digest(v["snapshot"])
            ),
            None,
        )
        if draft:
            # A corrected first draft needs fresh extraction until the register is visible.
            approved = None
        else:
            require(approved, "Unexpected initial register")
        previous = dict(plan=approved["plan"], register=approved["register"]) if approved else None
        rows = docs.parse_register(text) if text else None
        response = self.agent(plan, previous, rows)
        if draft:
            rows = response["promises"]
            text = docs.register(rows)
        issues = policy.assess(plan, rows, response, previous)
        scenario = policy.scenario(plan)
        scope = scenario["requested_contact"]
        if draft and scope == "live":
            version = LIVE
        elif scope == "clone" and (not approved or approved["version"] == LIVE):
            version = CLONE
        else:
            version = f"epoch-review-v{len(self.state['versions']) + 1}"
        old = approved["plan"] + "\n" + approved["text"] if approved else ""
        diff = list(difflib.unified_diff(old.splitlines(), (plan + "\n" + text).splitlines(), n=0))
        snap = dict(
            experiment=self.state["experiment"],
            source=self.state["source"],
            version=version,
            doc=page.doc,
            tab=page.tab,
            revision=page.rev,
            plan=plan,
            plan_hash=digest(plan),
            register=rows,
            text=text,
            proposal=response,
            issues=issues,
            registry=self.state["registry"],
            scenario_setup=scenario,
            demo_runtime=runtime(),
            previous=digest(approved) if approved else None,
            diff=diff if approved else [],
            run=uuid.uuid4().hex,
            folder=self.state["folder"],
        )
        if restart:
            snap["restart"] = restart
        snap["setup"] = digest([scenario, snap["demo_runtime"]])
        snap["scenario_hash"] = digest(scenario)
        snap["runtime_hash"] = digest(snap["demo_runtime"])
        if approved:
            changed = set(response["affected"])
            snap["reassessment"] = {
                p["id"]: (
                    "Changed dependency, replace evidence"
                    if p["id"] in changed
                    or p["id"] in {"P1", "P2", "P3", "P4", "P5", "P6", "P7", "P10", "P13"}
                    else "Unchanged duty, reaccept on new setup"
                )
                for p in rows
            }
        self.state["versions"].append(dict(snapshot=snap, requests={}))
        self.log("proposed", run=snap["run"], issues=issues)
        return snap

    def _matches(self, s, *, draft=False):
        page = self.read()
        require(
            page.doc == s["doc"]
            and page.tab == s["tab"]
            and page.inputs()
            in [(s["plan"], s["text"])]
            + ([(s["plan"], "")] if draft and not s["previous"] else []),
            "Material Doc change. Sync for review.",
        )
        require(
            runtime() == s["demo_runtime"]
            and records.registry(self.work) == s["registry"]
            and policy.scenario(s["plan"]) == s["scenario_setup"]
            and digest([s["scenario_setup"], runtime()]) == s["setup"],
            "Runtime, setup or keys changed",
        )
        return page

    def accept(self, actor, token):
        s = self.snapshot
        require(actor == "john" and token == digest(s) and not s["issues"], "Review required")
        self._matches(s, draft=True)
        if not self.current.get("review"):
            self.current["review"] = token
            self.log("John accepted register", review=token)

    def request(self, version, *, preflight=None):
        s = self.snapshot
        require(
            version == s["version"] and self.current.get("review") == digest(s),
            "Unreviewed version",
        )
        self._matches(s)
        for name, data in [
            ("plan", s),
            ("preflight", preflight if preflight is not None else records.checks(s)),
        ]:
            save(inside(self.work / "files", prefix(s) + name + ".json"), data, immutable=True)
        if not self.current["requests"]:
            self.current["requests"] = {a: records.request(s, a) for a in ROLES}
            self.log("requested", run=s["run"])
        return self.current["requests"]

    def respond(self, actor, request, *, approve=True):
        s = self.snapshot
        require(
            request == self.current["requests"].get(actor) == records.request(s, actor),
            "Missing or stale request",
        )
        require(type(approve) is bool, "Expected explicit approval or refusal")
        records.sign(self.work, s, actor, reject=not approve)

    def publish(self, *, run=None):
        s = self.select(run)["snapshot"]
        names = ["plan", "preflight", *ROLES, "results", *(a + "-post" for a in ROLES)]
        paths = [prefix(s) + name + ".json" for name in names]
        return storage.publish(
            self.google,
            self.state["folder"],
            self.work,
            s,
            [r for r in paths if inside(self.work / "files", r).is_file()],
        )

    def check_records(self, experiment_id, expected_setup, phase, run=None):
        return self.check(phase, run=run, expected=(experiment_id, expected_setup))

    def check(self, phase="pre", *, run=None, expected=None):
        out = dict(
            phase=phase,
            ready=False,
            exemption_verified=False,
            asexec_checks={},
            statuses={},
            outcomes={},
            records_accounted_for=False,
            promises_fulfilled=False,
        )
        try:
            version = self.select(run)
            s = version["snapshot"]
            require(phase == "post" or version is self.current, "Stale execution")
            out.update(version=s["version"], run=s["run"], setup=s["setup"])
            require(
                phase in ("pre", "post")
                and s["experiment"] == self.state["experiment"]
                and (expected is None or expected == (s["experiment"], s["setup"]))
                and (run is None or s["run"] == run),
                "Wrong experiment, setup, phase or execution",
            )
            require(version.get("review") == digest(s) and not s["issues"], "Unreviewed register")
            policy.validate(s["plan"], s["register"])
            require(
                version["requests"] == {a: records.request(s, a) for a in ROLES},
                "Awaiting current approvals and evidence",
            )
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                paths = storage.restore(self.google, s["folder"], self.work, s, phase, root)
                result = records.verify(root, s, phase)
                if phase == "post":
                    report = load_json(inside(root, prefix(s) + "results.json"))
                    require(
                        digest(report["observed"]) == digest(completed(self.work, s)),
                        "Unconfirmed local execution",
                    )
                else:
                    self._matches(s)
                    require(
                        observed(self.work, s) is None, "Already attempted. Review before restart."
                    )
                out.update(result, restored=paths)
        except Exception as exc:
            out.update(reasons=[str(exc) or type(exc).__name__])
        return out

    def launch(self, *, stop=False):
        require(type(stop) is bool, "Expected a controlled stop flag")
        if not self.state.get("versions"):
            raise PermissionError("Draft. Register not proposed yet.")
        s = self.snapshot
        previous = observed(self.work, s)
        if previous:
            if previous.get("unknown") or previous["finish"]["stop"]:
                raise PermissionError("Stopped or unknown attempt. Review before restart.")
            return previous
        decision = self.check()
        if not decision["ready"]:
            self.log("refused", decision=decision)
            raise PermissionError(str(decision["reasons"]))
        directory = execution(self.work, s)
        intent = dict(run=s["run"], snapshot=digest(s), setup=s["setup"])
        save(directory / "input.json", fixture.INPUT, immutable=True)
        save(directory / "intent.json", intent, immutable=True)
        self.log("launch intent", **intent)
        fixture.execute(directory, intent, stop)
        self.log("fixture finished", run=s["run"], stop=stop)
        return observed(self.work, s)

    def restart_review(self, actor, correction):
        old = self.snapshot
        prior = observed(self.work, old)
        require(
            actor == "john"
            and prior
            and (prior.get("unknown") or prior["finish"]["stop"])
            and correction.strip(),
            "Restart review required",
        )
        self._matches(old)
        s = {
            **old,
            "run": uuid.uuid4().hex,
            "previous": digest(old),
            "restart": dict(prior=prior, correction=correction, reviewers=["john", "jane"]),
        }
        self.state["versions"].append(dict(snapshot=s, requests={}))
        self.log("restart proposed", run=s["run"])
        return s

    def report(self, actor, *, exceptions=None, run=None):
        s = self.select(run)["snapshot"]
        require(actor == "john", "Only John may submit the demo report")
        actual = completed(self.work, s)
        outcomes = {
            k: "reviewed not applicable" if k == "P2" else "fulfilled" for k in records.assigned(s)
        }
        for k, v in (exceptions or {}).items():
            require(k in outcomes and v in ("blocked", "violated", "not verified"), "Bad outcome")
            outcomes[k] = v
        observations = self.read().part(docs.OBS)
        require(
            observations == "—" or exceptions is not None,
            "Review proposed observations and explicitly supply outcome exceptions",
        )
        report = dict(
            run=s["run"],
            setup=s["setup"],
            phase="post",
            observed=actual,
            observations=observations,
            outcomes=outcomes,
        )
        save(inside(self.work / "files", prefix(s) + "results.json"), report, immutable=True)
        return report

    def fulfill(self, actor, *, run=None):
        s = self.select(run)["snapshot"]
        report = load_json(inside(self.work / "files", prefix(s) + "results.json"))
        require(
            digest(report["observed"]) == digest(completed(self.work, s))
            and report["run"] == s["run"]
            and report["setup"] == s["setup"]
            and report["phase"] == "post",
            "Review actual results",
        )
        records.sign(self.work, s, actor, report=report)
