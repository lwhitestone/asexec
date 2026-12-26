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
from .policy import BASE, HERE, digest, require
from .records import inside, load_json, prefix, save


def runtime():
    code = {
        p.name: digest(p.read_bytes())
        for p in HERE.iterdir()
        if p.suffix == ".py" or p.name in ("agent.md", "extract.md", "plan.txt")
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
        # The destination can be outside the private record folder. Recheck on resume.
        self.google.private(self.state["doc"])
        page = docs.Page(self.google.read(self.state["doc"]))
        require(page.doc == self.state["doc"], "Wrong destination document")
        return page

    def initialize(
        self,
        source=None,
        parent=None,
        destination=None,
        *,
        existing=False,
        people=None,
        draft_input=None,
    ):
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
                draft_input=draft_input,
                parent=parent,
                doc=destination,
                existing=existing,
                people=people,
                registry=records.registry(self.work, people=people),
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
                require(doc["mime_type"] == DOC, "Expected a native Google Doc")
                if d.get("existing"):
                    initial = self.read()
                    require(initial.text.strip(), "Expected a nonempty risk plan")
                    d["source"] = dict(id=initial.doc, tab=initial.tab, revision=initial.rev)
                    d["draft"] = initial.text
                    save(self.work / "step-01.json", initial.raw, immutable=True)
                    d["stage"] = 1
                else:
                    require(not self.read().text, "Use a blank destination")
            else:
                doc = self.google.ensure(
                    d["folder"], "Risk Plan Signing " + d["experiment"][:8], DOC
                )
            d.update(doc=doc["id"], doc_url=doc["url"])
            self.log("document")
        return d["doc_url"]

    def sync(self):
        """Propose from a live read. Return a review token, never a decision."""
        page = self.read()
        if not self.state["versions"] and not page.anchors:
            if (
                self.state.get("existing")
                or page.text.splitlines()[:1] not in ([docs.UPDATE], ["Workflow demo"])
                or not all(line in page.text.splitlines() for line in (docs.PLAN, docs.NOTES))
                or not {docs.EVIDENCE, "5. Evidence references"}.intersection(
                    page.text.splitlines()
                )
            ):
                page = page.wrap(self.google)
        plan, text = page.inputs()
        people = self.state.get("people")
        require(
            records.registry(self.work, people=people) == self.state["registry"],
            "Review changed signer keys",
        )
        prior = self.snapshot if self.state["versions"] else None
        draft = docs.REGISTER not in page.regions()
        require(
            draft or prior, "A register already exists. Resume with the original work directory."
        )
        if draft:
            require(
                self.state.get("stage", 0) < 2
                and not self.state.get("proposal_visible")
                and not any(v["requests"] for v in self.state["versions"]),
                "Review missing register",
            )
        if (
            prior
            and page.tab == prior["tab"]
            and plan == prior["plan"]
            and (text == prior["text"] or draft)
            and runtime() == prior["demo_runtime"]
        ):
            if not self.current.get("review"):
                self._publish_proposal(page, prior)
            elif docs.badge(prior) not in page.part(docs.UPDATE).splitlines():
                # Repair a removed display field without changing the signer snapshot.
                lines = page.part(docs.UPDATE).splitlines()
                rest = [line for line in lines if not line.startswith("Approval version ")]
                header = "\n".join([docs.badge(prior), *rest])
                page.replace(self.google, [(*page.regions()[docs.UPDATE], header)])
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
        initial = self.state["stage"] == 1 and not any(
            v["requests"] for v in self.state["versions"]
        )
        if initial:
            approved = None
        elif not draft:
            require(approved, "Unexpected initial register")
        baseline = approved or (self.state["versions"][0]["snapshot"] if prior else None)
        previous = (
            dict(plan=baseline["plan"], register=baseline["register"])
            if baseline and not draft
            else None
        )
        rows = None
        issues = []
        suggestions = []
        flexible = bool(people) or policy.profile(plan) == "unknown"
        if not draft:
            try:
                rows = docs.parse_register(text, custom=bool(people))
                if not flexible:
                    policy.validate(plan, rows)
            except ValueError as exc:
                issues.append(f"Review the two-line promise entries. {exc}")
        if people:
            response = self.agent(plan, previous, rows, people=people)
            if draft:
                rows = response["promises"]
                text = docs.register(rows, custom=True) or "No clear duties found. Review required."
            rows = rows or []
            issues.extend(policy.practice_issues(plan, rows, response, people, previous))
            if issues and not draft:
                suggestions = [
                    "Compare with this proposed register.",
                    docs.register(response["promises"], custom=True),
                ]
        elif issues and not flexible:
            rows = rows or []
            response = {"summary": "Fix the register and sync again.", "affected": []}
        else:
            response = self.agent(plan, previous, rows)
            if flexible:
                issues.extend(policy.review_candidates(plan, response))
                if not draft:
                    rows = rows or []
                    missing = {r["id"] for r in baseline["register"]} - {r["id"] for r in rows}
                    if missing:
                        issues.append("Review removed promises " + ", ".join(sorted(missing)))
                    changes = [p for p in response["promises"] if p not in rows]
                    if changes:
                        suggestions = [
                            "Proposed from the revised plan. Compare with your entries.",
                            docs.register(changes),
                        ]
            if draft:
                rows = response["promises"]
                text = docs.register(rows) or "No clear duties found. Review required."
            if not flexible:
                issues = policy.assess(plan, rows, response, previous)
        scenario = policy.practice_setup(plan) if people else policy.scenario(plan)
        scope = scenario["requested_contact"]
        # Draft corrections precede the first register. A restart changes the run,
        # while each subsequent change of signed inputs advances the version.
        number = (
            prior["number"] + 1
            if prior and (approved or flexible or (not prior["issues"] and prior["plan"] == plan))
            else (2 if scope == "clone" else 1)
        )
        label = scope if scope in ("live", "clone") else "review"
        version = f"plan-review-v{number}" if flexible else f"epoch-{label}-v{number}"
        if people:
            version = f"practice-v{number}"
        old = baseline["plan"] + "\n" + baseline["text"] if baseline else ""
        diff = list(difflib.unified_diff(old.splitlines(), (plan + "\n" + text).splitlines(), n=0))
        snap = dict(
            experiment=self.state["experiment"],
            source=self.state["source"],
            version=version,
            number=number,
            doc=page.doc,
            tab=page.tab,
            revision=page.rev,
            plan=plan,
            plan_hash=digest(plan),
            register=rows,
            text=text,
            proposal=response,
            issues=issues,
            suggestions=suggestions,
            registry=self.state["registry"],
            scenario_setup=scenario,
            demo_runtime=runtime(),
            previous=digest(approved) if approved else None,
            diff=diff if baseline else [],
            run=uuid.uuid4().hex,
            folder=self.state["folder"],
        )
        if people:
            snap["practice"] = people
            active = (
                {
                    a
                    for actors in records.assigned(snap).values()
                    for a in actors
                    if a in self.state["registry"]
                }
                if not issues
                else set()
            )
            snap["registry"] = {a: v for a, v in self.state["registry"].items() if a in active}
        if restart:
            snap["restart"] = restart
        snap["setup"] = digest([scenario, snap["demo_runtime"]])
        snap["content"] = digest([plan, text, snap["setup"], snap["registry"]])
        snap["scenario_hash"] = digest(scenario)
        snap["runtime_hash"] = digest(snap["demo_runtime"])
        if approved:
            changed = set(response["affected"]) | {
                p["id"] for p in rows if p not in approved["register"]
            }
            snap["reassessment"] = {
                p["id"]: (
                    "Changed dependency, replace evidence"
                    if people
                    or p["id"] in changed
                    or p["id"] in {"P1", "P2", "P3", "P4", "P5", "P6", "P7", "P10", "P13"}
                    else "Unchanged duty, reaccept on new setup"
                )
                for p in rows
            }
        self.state["versions"].append(dict(snapshot=snap, requests={}))
        self.log("proposed", run=snap["run"], issues=issues)
        self._publish_proposal(page, snap)
        return snap

    def _publish_proposal(self, page, snap):
        page.show_proposal(self.google, snap)
        if not self.state.get("proposal_visible"):
            self.state["proposal_visible"] = True
            save(self.file, self.state)

    def _matches(self, s, *, public_only=False):
        page = self.read()
        require(
            page.doc == s["doc"]
            and page.tab == s["tab"]
            and page.inputs() == (s["plan"], s["text"]),
            "Material Doc change. Sync for review.",
        )
        trust = self.trust(s, public_only)
        scenario = (
            policy.practice_setup(s["plan"]) if s.get("practice") else policy.scenario(s["plan"])
        )
        require(
            runtime() == s["demo_runtime"]
            and trust == s["registry"]
            and scenario == s["scenario_setup"]
            and digest([s["scenario_setup"], runtime()]) == s["setup"]
            and digest([s["plan"], s["text"], s["setup"], s["registry"]]) == s["content"],
            "Runtime, setup or keys changed",
        )
        return page

    def trust(self, s, public_only=False):
        people = self.state.get("people")
        require(people == s.get("practice"), "Wrong signing policy")
        trust = records.registry(self.work, people=people, public_only=public_only)
        require(trust == self.state["registry"], "Review changed signer keys")
        if people:
            require(
                not policy.practice_issues(s["plan"], s["register"], s["proposal"], people, None)
                and docs.parse_register(s["text"], custom=True) == s["register"]
                and s["scenario_setup"] == policy.practice_setup(s["plan"]),
                "Review practice scope and duties",
            )
            active = {a for actors in records.assigned(s).values() for a in actors}
            trust = {a: v for a, v in trust.items() if a in active}
        return trust

    def accept(self, actor, token):
        s = self.snapshot
        require(actor == "john" and token == digest(s) and not s["issues"], "Review required")
        self._matches(s)
        if not self.current.get("review"):
            self.current["review"] = token
            self.log(
                "Author accepted register" if s.get("practice") else "John accepted register",
                review=token,
            )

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
            self.current["requests"] = {a: records.request(s, a) for a in s["registry"]}
            self.log("requested", run=s["run"])
        return self.current["requests"]

    def review(self, actor, phase="pre", *, run=None):
        """Show one actor what their own key would sign, including the actual evidence."""
        version = self.select(run)
        s = version["snapshot"]
        require(phase in ("pre", "post"), "Unknown phase")
        request = records.request(s, actor)
        require(version["requests"].get(actor) == request, "No request for this actor")
        root = self.work / "files"
        base = prefix(s)
        require(load_json(inside(root, base + "plan.json")) == s, "Stale signed inputs")
        report = None
        if phase == "post":
            report = self._report_for_signing(s)
        else:
            require(version is self.current, "Stale request")
            self._matches(s, public_only=True)
        body = records.body(root, s, actor, report=report)
        evidence = report or load_json(inside(root, base + "preflight.json"))
        return dict(
            name=s["registry"][actor]["name"],
            role=s["registry"][actor]["role"],
            phase=phase,
            request=request,
            doc=self.state["doc_url"],
            plan=s["plan"],
            scenario=s["scenario_setup"],
            runtime=s["demo_runtime"],
            duties=[
                dict(r, reviewers=records.assigned(s)[r["id"]])
                for r in s["register"]
                if r["id"] in request["promises"]
            ],
            evidence=evidence,
            declaration=body["declaration"],
            fulfills=body.get("fulfills"),
            review=digest(body),
        )

    def respond(self, actor, request, *, approve=True, reviewed=None):
        s = self.snapshot
        require(
            request == self.current["requests"].get(actor) == records.request(s, actor),
            "Missing or stale request",
        )
        require(type(approve) is bool, "Expected explicit approval or refusal")
        self._matches(s, public_only=True)
        records.sign(self.work, s, actor, reject=not approve, reviewed=reviewed)

    def publish(self, *, run=None):
        s = self.select(run)["snapshot"]
        names = [
            "plan",
            "preflight",
            *s["registry"],
            "results",
            *(a + "-post" for a in s["registry"]),
        ]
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
            if s.get("practice"):
                require(self.trust(s, True) == s["registry"], "Changed signer keys")
            else:
                policy.validate(s["plan"], s["register"])
            require(
                version["requests"] == {a: records.request(s, a) for a in s["registry"]},
                "Awaiting current approvals and evidence",
            )
            require(
                (self.work / "manifest.json").exists(), "Awaiting publication of signed records"
            )
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                paths = storage.restore(self.google, s["folder"], self.work, s, phase, root)
                required = ["plan", "preflight"] + (["results"] if phase == "post" else [])
                for item in required:
                    require(
                        prefix(s) + item + ".json" in paths, f"Awaiting published {item} evidence"
                    )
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

    def report(self, actor, *, exceptions=None, run=None, reviewed=None, evidence=None):
        s = self.select(run)["snapshot"]
        require(actor == "john", "Only John may submit the demo report")
        actual = completed(self.work, s)
        outcomes = {
            k: "reviewed not applicable" if not s.get("practice") and k == "P2" else "fulfilled"
            for k in records.assigned(s)
        }
        for k, v in (exceptions or {}).items():
            require(k in outcomes and v in ("blocked", "violated", "not verified"), "Bad outcome")
            outcomes[k] = v
        observations = self.read().part(docs.OBS)
        require(reviewed is None or reviewed == observations, "Review changed observations")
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
        if s.get("practice"):
            report["evidence"] = records.practice_notes(s, evidence)
        save(inside(self.work / "files", prefix(s) + "results.json"), report, immutable=True)
        return report

    def _report_for_signing(self, s):
        report = load_json(inside(self.work / "files", prefix(s) + "results.json"))
        require(
            digest(report["observed"]) == digest(completed(self.work, s))
            and report["run"] == s["run"]
            and report["setup"] == s["setup"]
            and report["phase"] == "post",
            "Review actual results",
        )
        require(self.read().part(docs.OBS) == report["observations"], "Review changed observations")
        return report

    def fulfill(self, actor, *, run=None, reviewed=None):
        s = self.select(run)["snapshot"]
        report = self._report_for_signing(s)
        records.sign(self.work, s, actor, report=report, reviewed=reviewed)
