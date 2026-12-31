"""One private session per document, immutable snapshots per attempt."""

import difflib
import platform
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

import asexec

from . import activity, docs, fixture, history, policy, records, reviews, storage, table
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
        **fixture.configuration(),
        python=platform.python_version(),
        asexec=asexec.__version__,
        native_code=digest(
            {p.name: digest(p.read_bytes()) for p in Path(asexec.__file__).parent.glob("*.py")}
        ),
        implementation=digest(code),
        agent="Codex CLI via codex exec",
        tools="Google Drive and Docs via Codex app",
        orchestration="Google services, Codex, local AsExec, demo keys and run files",
    )


def content_fingerprint(s):
    inputs = [s["plan"], s["text"], s["setup"], s["registry"]]
    if s.get("author_links"):
        inputs.append(s["author_links"])
    return digest(inputs)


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


def verification_phase(work, s):
    attempt = observed(work, s)
    if attempt is None:
        return "pre"
    require(not attempt.get("unknown"), "Execution outcome unknown. Review before restart.")
    require(not attempt["finish"]["stop"], "Execution stopped. Review before restart.")
    return "post"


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
        self._evidence_reviews = {}
        self._preview_page = None
        self.checked_page = None

    def log(self, event, **info):
        self.state.setdefault("events", []).append(dict(event=event, at=fixture.now(), **info))
        # A saved proposal must always have its journal entry on resume.
        history.note("milestone", detail=self.state["events"][-1])
        save(self.file, self.state)

    @property
    def current(self):
        return self.select(None)

    @property
    def snapshot(self):
        return self.current["snapshot"]

    def select(self, run):
        require(self.state.get("versions"), "Draft. Register not proposed yet.")
        if run is None:
            return self.state["versions"][-1]
        matches = [v for v in self.state["versions"] if v["snapshot"]["run"] == run]
        require(len(matches) == 1, "Unknown execution")
        return matches[0]

    @history.operation
    def recover_review(self, packet):
        """Re-index a journaled, review-only request without changing any signed bytes."""
        s = packet["snapshot"]
        require(
            s.get("review_only") is True
            and not s.get("practice")
            and all(s[k] == self.state[k] for k in ("doc", "experiment", "folder"))
            and packet["review"] == digest(s)
            and any(
                event.get("run") == s["run"]
                and event.get("review") == digest(s)
                and event.get("requests") == digest(packet["requests"])
                for event in self.state["events"]
            ),
            "Request is not bound to this session's review",
        )
        require(
            load_json(inside(self.work / "files", prefix(s) + "plan.json")) == s
            and packet["requests"] == {a: records.request(s, a) for a in s["registry"]},
            "Inconsistent archived request",
        )
        if any(v["snapshot"]["run"] == s["run"] for v in self.state["versions"]):
            require(self.select(s["run"]) == packet, "Conflicting execution")
            return
        require(
            all(v["snapshot"]["number"] < s["number"] for v in self.state["versions"]),
            "Cannot replace a newer version",
        )
        self.state["versions"].append(packet)
        self.log("Recovered reviewed requests", run=s["run"], version=s["number"])

    @history.operation
    def read(self):
        # The destination can be outside the private record folder. Recheck on resume.
        self.google.private(self.state["doc"])
        raw = self.google.read(self.state["doc"])
        try:
            page = docs.Page(raw)
        except (ValueError, KeyError, TypeError, IndexError):
            history.note("rejected document", document=raw)
            raise
        require(page.doc == self.state["doc"], "Wrong destination document")
        return page

    def _folder(self):
        d = self.state
        if not d.get("folder"):
            parent = d["parent"] or self.google.ensure("root", "ChatGPT")["id"]
            self.google.private(parent)
            folder = self.google.ensure(parent, "AsExec demo " + d["experiment"])
            d.update(folder=folder["id"], folder_url=folder["url"])
            self.log("private folder")
        return d["folder"]

    @history.operation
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
            if not existing:
                reviews.stable(
                    self.work,
                    "draft",
                    dict(original=draft_input or draft),
                    draft_input or draft,
                )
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
                registry={}
                if existing and not people
                else records.registry(self.work, people=people),
            )
            self.log("initialized")
        d = self.state
        if not d.get("existing"):
            self._folder()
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

    @history.operation
    def sync(self, *, clone=False, reextract=False, commitments=False):
        """Stage the entire proposal against one revision, then publish once."""
        page = self.read()
        prior = self.snapshot if self.state["versions"] else None
        partial = set(page.anchors) in ({docs.PLAN}, {docs.UPDATE, docs.PLAN})
        if reextract:
            require(
                not clone
                and prior
                and prior["doc"] == page.doc
                and prior["tab"] == page.tab
                and not any(v.get("review") or v["requests"] for v in self.state["versions"]),
                "Fresh extraction requires an unaccepted proposal in this session",
            )
        unmarked = (reextract and partial) or (
            not page.anchors
            and not page.standalone
            and (reextract or not self.state.get("proposal_visible"))
            and (
                (self.state.get("existing") and not reextract)
                or page.text.splitlines()[:1] not in ([docs.UPDATE], ["Workflow demo"])
                or not all(line in page.text.splitlines() for line in (docs.PLAN, docs.NOTES))
                or not {docs.EVIDENCE, "5. Evidence references"}.intersection(
                    page.text.splitlines()
                )
            )
        )
        if unmarked:
            plan, text = page.unmarked_plan(rebuild=partial), ""
        else:
            plan, text = page.inputs()
        author_links = page.author_links(unmarked=unmarked)
        if commitments:
            require(
                self.state.get("existing") and not self.state.get("people"),
                "Use a private existing document for commitments",
            )
            require(
                not prior or prior.get("signers") is not None or reextract,
                "Review the unsigned draft with --reextract before switching",
            )
        commitments = commitments or bool(prior and "signers" in prior)
        require(not (commitments and clone), "Document commitments cannot switch execution scope")
        if clone:
            require(not author_links, "Review author links before replacing the live setup")
            require(policy.profile(plan) == "live" and text, "Expected the reviewed live setup")
            plan = policy.clone_edit(plan)
        people = self.state.get("people")
        review_only = self.state.get("existing") and not people
        if not review_only:
            require(
                records.registry(self.work, people=people) == self.state["registry"],
                "Review changed signer keys",
            )
        draft = unmarked or reextract or docs.REGISTER not in page.regions()
        require(
            draft or prior, "A register already exists. Resume with the original work directory."
        )
        if draft:
            require(
                self.state.get("stage", 0) < 2
                and (reextract or not self.state.get("proposal_visible"))
                and not any(v["requests"] for v in self.state["versions"]),
                "Review missing register",
            )
        if (
            prior
            and not reextract
            and page.tab == prior["tab"]
            and plan == prior["plan"]
            and author_links == prior.get("author_links", [])
            and (text == prior["text"] or draft)
            and runtime() == prior["demo_runtime"]
        ):
            if not self.current.get("review"):
                self._publish_proposal(page, prior, unmarked=unmarked, clone=clone)
            elif page.standalone:
                if not self.current["requests"]:
                    self._show_acceptance(page)
            elif docs.badge(prior) not in page.part(docs.UPDATE).splitlines():
                # Repair a removed display field without changing the signer snapshot.
                lines = page.part(docs.UPDATE).splitlines()
                rest = [line for line in lines if not line.startswith("Approval version ")]
                header = "\n".join([docs.badge(prior), *rest])
                reviews.checked(self.work, "repair version", lambda: docs.badge(prior))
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
        # A named register can be revised and accepted before the first request.
        # Keep that exact version as the reference for later edits.
        if initial and not people and not commitments:
            approved = None
        if not initial and not draft:
            require(approved, "Unexpected initial register")
        baseline = approved or (
            self.state["versions"][0]["snapshot"] if prior and not reextract else None
        )
        if commitments and not draft and not approved:
            # An unsigned review-only draft can have unrelated IDs. Start at
            # the first commitments extraction, or the last explicit reset.
            # Ordinary pending edits must never become their own baseline.
            proposals = [
                v["snapshot"] for v in self.state["versions"] if "signers" in v["snapshot"]
            ]
            baseline = next(
                (s for s in reversed(proposals) if s.get("fresh_extraction")), proposals[0]
            )
        previous = (
            dict(plan=baseline["plan"], register=baseline["register"])
            if baseline and not draft
            else None
        )
        # The agent reads visible text. Compare and bind destinations separately.
        comparison = docs.compare_inputs(baseline, plan, text, author_links) if previous else {}
        rows = None
        issues = []
        suggestions = []
        flexible = commitments or bool(people) or policy.profile(plan) == "unknown"
        literal_names = commitments or bool(people) or (flexible and not policy.example_cast(plan))
        if not draft:
            try:
                rows = docs.parse_register(text, custom=literal_names)
                if (people or commitments) and page.grid and previous and plan != previous["plan"]:
                    rows = table.moved_sources(page.native_grid, previous, plan, rows)
                    text = docs.register(rows, custom=True)
                    comparison = docs.compare_inputs(baseline, plan, text, author_links)
                if not flexible:
                    policy.validate(plan, rows)
            except ValueError as exc:
                issues.append(f"Review the two-line promise entries. {exc}")
        edited_review = (
            approved
            and approved.get("review_only")
            and plan == approved["plan"]
            and rows
            and not issues
            and text != approved["text"]
        )
        removed = []
        if (people or commitments) and previous and rows is not None and plan == previous["plan"]:
            kept = {r["id"] for r in rows}
            original = previous["register"]
            if rows == [r for r in original if r["id"] in kept]:
                removed = [r["id"] for r in original if r["id"] not in kept]
        if (
            people
            and approved is prior
            and prior
            and page.matches(prior)
            and not prior["issues"]
            and runtime() != prior["demo_runtime"]
            and fixture.configuration().items() <= prior["demo_runtime"].items()
        ):
            # A runtime-only change needs new signatures, not new author wording.
            response = reviews.checked(
                self.work,
                "runtime change",
                lambda: dict(
                    prior["proposal"],
                    summary="Runtime changed. Review and sign again.",
                    affected=[r["id"] for r in rows],
                    covered_edits=[],
                ),
            )
        elif removed:
            # A link disappears with its row. Neither change retires a duty.
            # This can only block. A revised plan still needs language review.
            response = reviews.checked(
                self.work,
                "deleted promises",
                lambda: dict(
                    baseline["proposal"],
                    affected=removed,
                    summary="Deleted " + ", ".join(removed) + ". The plan is unchanged.",
                ),
            )
        elif edited_review:
            changed_ids = docs.changed_promises(approved["text"], text)
            source = policy.change_task(plan, approved["text"], text, changed_ids)
            proposed = policy.ask(*source, policy.Proposal).model_dump()
            response = reviews.stable(self.work, "proposal", source, proposed)
            issues.extend(response["issues"])
            issues.append(
                "Resolve the edit before requesting fresh signatures. Launch remains blocked."
            )
        elif issues and not flexible:
            rows = rows or []
            response = {"summary": "Fix the register and sync again.", "affected": []}

            def diagnostics():
                try:
                    policy.validate(plan, docs.parse_register(text))
                except ValueError as error:
                    return [f"Review the two-line promise entries. {error}"]
                return []

            require(
                reviews.checked(self.work, "invalid register", diagnostics) == issues,
                "Review register",
            )
        else:
            args = {"people": people} if people else ({"commitments": True} if commitments else {})
            initial_output = self.agent(plan, previous, rows, **args)
            response = reviews.stable(
                self.work, "proposal", policy.task(plan, previous, rows, **args), initial_output
            )
        if people or commitments:
            if draft:
                rows = response["promises"]
                text = docs.register(rows, custom=True) or "No clear duties found. Review required."
            rows = rows or []
            issues.extend(
                policy.practice_issues(
                    plan, rows, response, people, previous, commitments=commitments
                )
            )
            if issues and not draft:
                suggestions = [
                    f"Review {row['id']}. {row['commitment']}"
                    for row in response["promises"]
                    if row not in rows
                ]
        elif not edited_review and (not issues or flexible):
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
                            f"Review {row['id']}. {row['commitment']}" for row in changes
                        ]
            if draft:
                rows = response["promises"]
                text = (
                    docs.register(rows, custom=literal_names)
                    or "No clear duties found. Review required."
                )
            if not flexible:
                issues = policy.assess(plan, rows, response, previous)
        if review_only and not commitments and not issues:
            issues.append("Review only. No signing authority is configured for this document.")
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
        diff.extend(f"Link changed in {field}" for field in comparison.get("link_fields", []))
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
            folder=self._folder(),
        )
        if commitments:
            snap["version"] = f"commitments-v{number}"
            snap["fresh_extraction"] = draft
            snap["review_notes"] = [*response["issues"], *policy.approval_notes(rows)]
            names = policy.document_signers(rows)
            snap["signers"] = names
            snap["registry"] = {}
            if names and not issues:
                known = {
                    policy.name_key(identity["name"]): identity["key"]
                    for v in self.state["versions"]
                    for identity in v["snapshot"]["registry"].values()
                }
                new = [n for n in names if policy.name_key(n) not in known]
                registry = records.registry(self.work, people=names, document=True, enroll=new)
                for identity in registry.values():
                    name = policy.name_key(identity["name"])
                    require(
                        name not in known or known[name] == identity["key"], "Changed signer key"
                    )
                snap["registry"] = registry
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
        if author_links:
            snap["author_links"] = author_links
        if comparison.get("links_changed"):
            snap["link_fields"] = comparison["link_fields"]
        snap["content"] = content_fingerprint(snap)
        snap["scenario_hash"] = digest(scenario)
        snap["runtime_hash"] = digest(snap["demo_runtime"])
        if approved:
            snap["changed_promises"] = comparison["changed_promises"]
            snap["prior_number"] = approved["number"]
            changed = set(response["affected"]) | {
                p["id"] for p in rows if p not in approved["register"]
            }
            snap["reassessment"] = {
                p["id"]: (
                    "Changed dependency, replace evidence"
                    if people
                    or commitments
                    or p["id"] in changed
                    or p["id"] in {"P1", "P2", "P3", "P4", "P5", "P6", "P7", "P10", "P13"}
                    else "Unchanged duty, reaccept on new setup"
                )
                for p in rows
            }
        self.state["versions"].append(dict(snapshot=snap, requests={}))
        self.log("proposed", run=snap["run"], issues=issues)
        self._publish_proposal(page, snap, unmarked=unmarked, clone=clone, reextract=reextract)
        return snap

    def _publish_proposal(self, page, snap, **options):
        self.google.private(page.doc)
        if page.standalone or options.get("unmarked"):
            options["activity_header"] = activity.register(self)[0]
        page.show_proposal(self.google, snap, **options)
        if not self.state.get("proposal_visible"):
            self.state["proposal_visible"] = True
            save(self.file, self.state)

    def _matches(self, s, *, page=None):
        page = page or self.read()
        require(
            page.matches(s),
            "Material Doc change. Sync for review.",
        )
        trust = self.trust(s)
        scenario = (
            policy.practice_setup(s["plan"]) if s.get("practice") else policy.scenario(s["plan"])
        )
        require(
            runtime() == s["demo_runtime"]
            and trust == s["registry"]
            and scenario == s["scenario_setup"]
            and digest([s["scenario_setup"], runtime()]) == s["setup"]
            and content_fingerprint(s) == s["content"],
            "Runtime, setup or keys changed",
        )
        return page

    def trust(self, s):
        people = self.state.get("people")
        require(people == s.get("practice"), "Wrong signing policy")
        if "signers" in s:
            require(
                self.state["existing"]
                and not people
                and s["signers"]
                and s["signers"] == policy.document_signers(s["register"])
                and docs.parse_register(s["text"], custom=True) == s["register"]
                and not policy.practice_issues(
                    s["plan"], s["register"], s["proposal"], None, None, commitments=True
                ),
                "Review document signers and duties",
            )
            return records.registry(self.work, people=s["signers"], document=True)
        trust = records.registry(self.work, people=people)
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

    @history.operation
    def accept(self, actor, token):
        s = self.snapshot
        author = "author" if "signers" in s else "john"
        require(actor == author and token == digest(s) and not s["issues"], "Review required")
        require(
            reviews.checked(self.work, "accept", lambda: digest(s)) == token, "Changed proposal"
        )
        page = self._matches(s)
        if not self.current.get("review"):
            self.current["review"] = token
            self.log(
                "Author accepted register" if policy.named_signers(s) else "John accepted register",
                review=token,
            )

        if page.standalone and not self.current["requests"]:
            self._show_acceptance(page)

    def _show_acceptance(self, page):
        header, _ = activity.register(self, detail="Register accepted. No signatures requested.")
        page.update_status(self.google, header, proofs={})

    @history.operation
    def request(self, version, *, preflight=None):
        s = self.snapshot
        require(
            version == s["version"] and self.current.get("review") == digest(s),
            "Unreviewed version",
        )

        def prepare():
            return {a: records.request(s, a) for a in s["registry"]}

        packet = reviews.checked(self.work, "request", prepare)
        files = [("plan", s)]
        if policy.named_signers(s):
            require(preflight is None, "Evidence is due only at fulfillment")
        else:
            files.append(
                (
                    "preflight",
                    reviews.checked(
                        self.work,
                        "preflight",
                        lambda: preflight if preflight is not None else records.checks(s),
                    ),
                )
            )
        self._matches(s)
        for name, data in files:
            save(inside(self.work / "files", prefix(s) + name + ".json"), data, immutable=True)
        if not self.current["requests"]:
            self.current["requests"] = packet
            self.log("requested", run=s["run"])
        return self.current["requests"]

    @history.operation
    def review(self, actor, phase="pre", *, run=None, promise=None, batch=False):
        """Show one actor what their own key would sign, including the actual evidence."""
        version = self.select(run)
        s = version["snapshot"]
        require(phase in ("pre", "before", "post"), "Unknown phase")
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
            # Only the preview can reuse a page. Every decision re-reads after the prompt.
            page = self._matches(s, page=self._preview_page if batch else None)
            if batch:
                self._preview_page = page
            if phase == "before":
                report = self._before(s, page)
        batch = reviews.checked(
            self.work,
            f"inspect {phase}",
            lambda: records.decisions_for_signing(root, s, actor, report=report, promise=promise),
        )
        evidence = report or (
            {} if policy.named_signers(s) else load_json(inside(root, base + "preflight.json"))
        )
        return dict(
            name=s["registry"][actor]["name"],
            role=s["registry"][actor]["role"],
            phase=phase,
            request=request,
            doc=self.state["doc_url"],
            plan=s["plan"],
            author_links=s.get("author_links", []),
            scenario=s["scenario_setup"],
            runtime=s["demo_runtime"],
            duties=[
                dict(r, reviewers=records.assigned(s)[r["id"]])
                for r in s["register"]
                if r["id"] in batch
            ],
            evidence=evidence,
            declaration={pid: item["declaration"][pid] for pid, item in batch.items()},
            fulfills={pid: item["fulfills"] for pid, item in batch.items() if "fulfills" in item},
            review=digest(batch),
        )

    @history.operation
    def respond(self, actor, request, *, approve=True, reviewed=None, promise=None):
        s = self.snapshot
        require(
            request == self.current["requests"].get(actor) == records.request(s, actor),
            "Missing or stale request",
        )
        require(type(approve) is bool, "Expected explicit approval or refusal")
        self._matches(s)
        records.sign(self.work, s, actor, reject=not approve, reviewed=reviewed, promise=promise)

    @history.operation
    def publish(self, *, run=None):
        s = self.select(run)["snapshot"]
        paths = [prefix(s) + name + ".json" for name in ("plan", "preflight", "results")]
        paths.extend(records.record_files(s))

        def inventory():
            return {
                rel: digest(path.read_bytes())
                for rel in paths
                if (path := inside(self.work / "files", rel)).is_file()
            }

        files = reviews.checked(self.work, "publish", inventory)
        return storage.publish(self.google, self.state["folder"], self.work, s, files)

    def check_records(self, experiment_id, expected_setup, phase=None, run=None):
        return self.check(phase, run=run, expected=(experiment_id, expected_setup))

    @history.operation
    def check(self, phase="pre", *, run=None, expected=None):
        self.checked_page = None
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
            out.update(version=s["version"], run=s["run"], setup=s["setup"])
            if phase is None:
                phase = out["phase"] = verification_phase(self.work, s)
            archive = s.get("review_only") is True
            require(phase == "post" or version is self.current or archive, "Stale execution")
            out["commitment_current"] = dict.fromkeys(s["registry"], False)
            require(
                phase in ("pre", "post")
                and s["experiment"] == self.state["experiment"]
                and (expected is None or expected == (s["experiment"], s["setup"]))
                and (run is None or s["run"] == run),
                "Wrong experiment, setup, phase or execution",
            )
            if version.get("review") != digest(s) or (not archive and s["issues"]):
                return dict(
                    out,
                    reasons=["Unreviewed register", *s.get("issues", [])],
                    changed_promises=s.get("changed_promises", []),
                )
            if archive:
                require(
                    phase == "pre"
                    and s["folder"] == self.state["folder"]
                    and all(
                        records.public_id(self.work, a) == v["key"]
                        for a, v in s["registry"].items()
                    ),
                    "Review only. Check phase, folder and registered keys.",
                )
            else:
                require(self.trust(s) == s["registry"], "Changed signer keys")
                if not policy.named_signers(s):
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
                # A practice run can finish before the participants submit their report.
                # Verify only the records due before launch. Never infer closeout from them.
                pending = (
                    phase == "post"
                    and policy.named_signers(s)
                    and prefix(s) + "results.json" not in paths
                )
                if pending:
                    completed(self.work, s)
                check_phase = "pre" if pending else phase
                required = (
                    ["plan"] if policy.named_signers(s) or archive else ["plan", "preflight"]
                ) + (["results"] if check_phase == "post" else [])
                for item in required:
                    require(
                        prefix(s) + item + ".json" in paths, f"Awaiting published {item} evidence"
                    )
                result = reviews.checked(
                    self.work, f"verify {check_phase}", lambda: records.verify(root, s, check_phase)
                )
                if pending:
                    result["report_pending"] = True
                    result["ready"] = False
                    result["reasons"].append("Post-run report pending.")
                elif phase == "post":
                    report = load_json(inside(root, prefix(s) + "results.json"))
                    require(
                        digest(report["observed"]) == digest(completed(self.work, s)),
                        "Unconfirmed local execution",
                    )
                try:
                    page = self.read()
                    out.update(page.compare(s))
                    if policy.named_signers(s):
                        self._compare_results(root, s, result, page, out)
                    elif phase == "post":
                        observations = page.observations()
                        out["observations_hash"] = digest(observations)
                        if observations != records.report_observations(report):
                            # Every postregistration in the fixed example covers this shared report.
                            out["changed_fulfillments"] = list(records.assigned(s))
                            result["ready"] = False
                            result["reasons"].append(
                                "Observations changed. Restore the signed text and links or review."
                            )
                except Exception as exc:
                    if phase != "post":
                        raise
                    # Preserve the frozen execution's accounting even when the live Doc is lost.
                    out["document_matches"] = None
                    result["ready"] = False
                    result["reasons"].append("Current Doc unavailable. " + policy.explanation(exc))
                current = out["document_matches"] is True and version is self.current
                if phase == "pre":
                    if not current:
                        details = ", ".join(out["changed_promises"]) or (
                            "author links" if out["links_changed"] else "plan or version"
                        )
                        result["prior_reasons"] = result["reasons"]
                        result["reasons"] = [
                            f"Material Doc change ({details}). Earlier signatures are stale."
                            " Sync for review."
                        ]
                        result["statuses"] = {
                            a: "stale" if status == "approved" else status
                            for a, status in result["statuses"].items()
                        }
                        for decisions in result["promise_statuses"].values():
                            for actor, status in decisions.items():
                                if status == "approved":
                                    decisions[actor] = "stale"
                        result.update(ready=False, exemption_verified=False, outcomes={})
                    elif not archive:
                        self._matches(s, page=page)
                        require(
                            observed(self.work, s) is None,
                            "Already attempted. Review before restart.",
                        )
                out["commitment_current"] = {
                    a: current and status == "approved" for a, status in result["statuses"].items()
                }
                if s.get("signers"):
                    result["commitments_verified"] = bool(
                        current
                        and result["statuses"]
                        and all(v == "approved" for v in result["statuses"].values())
                    )
                    result["ready"] = False
                out.update(result, restored=paths)
                if current and s.get("signers") and phase == "pre":
                    self.checked_page = page
        except reviews.ReviewFailed:
            raise
        except Exception as exc:
            out.update(reasons=[policy.explanation(exc)])
        return out

    @history.operation
    def launch(self, *, stop=False):
        require(type(stop) is bool, "Expected a controlled stop flag")
        if not self.state.get("versions"):
            raise policy.Refusal("Draft. Register not proposed yet.")
        s = self.snapshot
        if "signers" in s:
            raise policy.Refusal(policy.NO_EXECUTION)
        previous = observed(self.work, s)
        if previous:
            if previous.get("unknown") or previous["finish"]["stop"]:
                raise policy.Refusal("Stopped or unknown attempt. Review before restart.")
            return previous
        decision = self.check()
        if not decision["ready"]:
            self.log("refused", decision=decision)
            raise policy.Refusal(str(decision["reasons"]))
        directory = execution(self.work, s)

        def prepare_launch():
            require(
                decision["run"] == s["run"]
                and decision["setup"] == s["setup"]
                and s["demo_runtime"] == runtime()
                and not observed(self.work, s),
                "Launch inputs changed",
            )
            return dict(run=s["run"], snapshot=digest(s), setup=s["setup"])

        intent = reviews.checked(self.work, "launch", prepare_launch)
        save(directory / "input.json", fixture.INPUT, immutable=True)
        save(directory / "intent.json", intent, immutable=True)
        self.log("launch intent", **intent)
        fixture.execute(directory, intent, stop)
        self.log("fixture finished", run=s["run"], stop=stop)
        return observed(self.work, s)

    @history.operation
    def restart_review(self, actor, correction):
        old = self.snapshot
        require(
            not policy.named_signers(old) and not old.get("review_only"),
            "Restart review requires the fixed example policy",
        )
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
            "restart": reviews.checked(
                self.work,
                "restart",
                lambda: dict(
                    prior=observed(self.work, old),
                    correction=correction,
                    reviewers=["john", "jane"],
                ),
            ),
        }
        self.state["versions"].append(dict(snapshot=s, requests={}))
        self.log("restart proposed", run=s["run"])
        return s

    @staticmethod
    def _compare_results(root, s, result, page, out):
        """Keep authentic historical signatures separate from the current fulfillment cells."""
        unsigned = page.result_notes.copy()
        changed = []
        for stage, name in (("before", "preflight"), ("post", "results")):
            path = inside(root, prefix(s) + name + ".json")
            if not path.exists():
                continue
            report = load_json(path)
            changed.extend(records.changed_notes(report, page.result_notes))
            for pid in report["outcomes"]:
                if pid not in changed and any(
                    pid in signed for signed in result["verified_results"][stage].values()
                ):
                    unsigned.pop(pid, None)
        if unsigned:
            out["unsigned_doc_notes"] = unsigned
        out["changed_fulfillments"] = changed
        out["notes_digest"] = digest(page.result_notes)
        if changed:
            result["ready"] = False
            result["reasons"].append(
                "Fulfillment changed for "
                + ", ".join(changed)
                + ". Restore the reviewed result or review a new version."
            )

    def _before(self, s, page):
        require(policy.named_signers(s) and not observed(self.work, s), "Wrong phase")
        report = load_json(inside(self.work / "files", prefix(s) + "preflight.json"))
        records.validate_result(s, report, "before")
        require(
            not records.changed_notes(report, page.result_notes),
            "Fulfillment changed. Review again.",
        )
        return report

    def evidence_gaps(self, s, phase, outcomes, evidence):
        """Review one due batch before writing it or requesting any signatures."""
        records.practice_notes(s, evidence, phase)
        claims = {
            pid: dict(
                promise=row["commitment"],
                timing=row["applies"],
                required=row["evidence"],
                outcome=outcomes.get(pid, "fulfilled"),
                note=evidence[pid],
            )
            for row in s["register"]
            if evidence.get(pid := row["id"], "").strip()
        }
        if not claims:
            return ()
        # Only successful advisory language reviews survive a CLI restart.
        # Never cache decisions, eligibility checks or signatures.
        key = digest([reviews.EVIDENCE, s, phase, claims])
        if key not in self._evidence_reviews:
            receipt = self.work / f"evidence-review-{key}.json"
            expected = {"review": key, "missing": []}
            if s.get("signers") and receipt.is_file() and load_json(receipt) == expected:
                history.note("reused evidence review", phase=phase, review=key)
                self._evidence_reviews[key] = ()
            else:
                gaps = tuple(reviews.missing_evidence(self.work, claims))
                if s.get("signers") and not gaps:
                    save(receipt, expected)
                self._evidence_reviews[key] = gaps
        return self._evidence_reviews[key]

    @history.operation
    def report(
        self,
        actor,
        *,
        exceptions=None,
        run=None,
        reviewed=None,
        evidence=None,
        phase="post",
        doc_notes=None,
    ):
        s = self.select(run)["snapshot"]
        require(
            actor == ("author" if "signers" in s else "john"),
            "Only the author may submit the report",
        )
        require(phase in ("before", "post"), "Wrong report phase")
        outcomes = {
            k: "reviewed not applicable"
            if not policy.named_signers(s) and k == "P2"
            else "fulfilled"
            for k in records.due(s, phase)
        }
        for k, v in (exceptions or {}).items():
            require(k in outcomes and v in ("blocked", "violated", "not verified"), "Bad outcome")
            outcomes[k] = v
        if policy.named_signers(s):
            gaps = self.evidence_gaps(s, phase, outcomes, evidence)
            require(not gaps, "Add the missing evidence for " + ", ".join(gaps))
        page = self.read()
        fields = {}
        if policy.named_signers(s) and (page.grid or doc_notes is not None):
            live = {pid: n for pid, n in page.result_notes.items() if pid in outcomes}
            require(
                doc_notes == live, "Review the live Fulfillment cells before requesting signatures"
            )
            fields["doc_notes"] = live
        if phase == "before":
            require(
                s is self.snapshot and outcomes and not observed(self.work, s),
                "No pre-run checks due",
            )
            self._matches(s, page=page)
            root = self.work / "files"

            def prepare():
                records.confirm_commitments(root, s)
                report = dict(
                    run=s["run"],
                    setup=s["setup"],
                    phase="before",
                    outcomes=outcomes,
                    evidence=evidence,
                    **fields,
                )
                records.validate_result(s, report, "before")
                return report

            report = reviews.checked(self.work, "before launch", prepare)
            save(inside(root, prefix(s) + "preflight.json"), report, immutable=True)
            return report
        observations = page.observations()
        if isinstance(reviewed, str):
            reviewed = dict(observations=reviewed, observation_links=[])
        require(reviewed is None or reviewed == observations, "Review changed observations")
        require(
            observations == dict(observations="—", observation_links=[]) or exceptions is not None,
            "Review proposed observations and explicitly supply outcome exceptions",
        )

        def build():
            report = dict(
                run=s["run"],
                setup=s["setup"],
                phase="post",
                observed=completed(self.work, s),
                outcomes=outcomes,
                **observations,
            )
            if policy.named_signers(s):
                report["evidence"] = records.practice_notes(s, evidence, phase)
                report.update(fields)
                records.validate_result(s, report, phase)
            return report

        report = reviews.checked(self.work, "report", build)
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
        page = self.read()
        require(
            page.observations() == records.report_observations(report),
            "Review changed observations",
        )
        if policy.named_signers(s):
            records.validate_result(s, report, "post")
            require(
                not records.changed_notes(report, page.result_notes),
                "Fulfillment changed. Review again.",
            )
        return report

    @history.operation
    def fulfill(self, actor, *, run=None, reviewed=None, phase="post", promise=None):
        s = self.select(run)["snapshot"]
        require(phase in ("before", "post"), "Wrong fulfillment phase")
        if phase == "before":
            require(s is self.snapshot, "Stale pre-run record")
            page = self._matches(s)
            report = self._before(s, page)
        else:
            report = self._report_for_signing(s)
        records.sign(self.work, s, actor, report=report, reviewed=reviewed, promise=promise)
