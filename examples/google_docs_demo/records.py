"""AsExec signs explicit decisions and verifies retrieved, immutable files."""

import json
import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from asexec import hashing, keys, manifest, verifier
from asexec.canonical import serialize_canonical

from . import history, policy, reviews
from .policy import NAMES, ROLES, assignments, decisions, digest, evidence_source, require

PRE = ["format", "selfsig", "content"]
POST = [*PRE, "keyconsist", "chain", "complete"]
MISSING_CONSENT = "P2 missing external owner consent for live-site exposure"
OUTCOMES = ("fulfilled", "reviewed not applicable", "blocked", "violated", "not verified")
REPORTABLE = ("fulfilled", "violated", "blocked", "not verified")


def save(path, value, *, immutable=False):
    data = value if isinstance(value, bytes) else serialize_canonical(value)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if immutable and path.exists():
        require(path.read_bytes() == data, f"Conflicting record {path.name}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fp:
        tmp = Path(fp.name)
        try:
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def load_json(path):
    """Read our own canonical files without accepting ambiguous JSON."""
    raw = path.read_bytes()
    data = json.loads(raw)
    require(raw == serialize_canonical(data), f"Ambiguous or altered {path.name}")
    return data


def public_id(work, actor):
    require(re.fullmatch(r"[a-zA-Z0-9_-]+", actor), "Unsafe signer ID")
    public = work / "keys" / f"{actor}.key.pub"
    require(
        public.resolve() == public and public.is_file() and public.stat().st_nlink == 1,
        "Unsafe public key path",
    )
    data = json.loads(public.read_bytes())
    require(
        isinstance(data, dict) and isinstance(data.get("public_key"), str), "Invalid public key"
    )
    return keys.derive_keyid(bytes.fromhex(data["public_key"]))


def registry(work, *, people=None, document=False, enroll=()):
    """Check public identities. Only sign() opens a participant's secret."""
    folder = work / "keys"
    folder.mkdir(mode=0o700, exist_ok=True)
    require(not folder.is_symlink() and not folder.stat().st_mode & 0o077, "Unsafe key directory")
    trust = {}
    names = policy.roster(people) if people else {a: NAMES[a] for a in ROLES}
    if document:
        # Adding or removing another signer must never reassign an existing key.
        names = {"doc_" + digest(policy.name_key(n))[:24]: n for n in names.values()}
    for actor, name in names.items():
        role = "Fictional signer" if people else ROLES[actor]
        path = folder / f"{actor}.key"
        if not path.exists():
            require(
                (document and name in enroll) or not (work / "session.json").exists(),
                "Missing actor key",
            )
            keys.save(keys.generate()[0], str(path))
        require(
            not path.is_symlink()
            and path.is_file()
            and path.stat().st_nlink == 1
            and not path.stat().st_mode & 0o077,
            "Unsafe key",
        )
        trust[actor] = dict(role=role, key=public_id(work, actor), name=name)
    require(len({r["key"] for r in trust.values()}) == len(names), "Duplicate actor key")
    return trust


def inside(root, rel):
    require(re.fullmatch(r"[\w-]+/[\w-]+\.json", rel, re.ASCII), "Invalid artifact path")
    require(not root.is_symlink(), "Unsafe artifact directory")
    path = root / rel
    require(path.resolve() == root.resolve() / rel, "Artifact outside workspace")
    require(
        not path.exists() or (path.is_file() and path.stat().st_nlink == 1),
        "Unsafe artifact file",
    )
    return path


def prefix(s):
    return s["version"] + "-" + s["run"] + "/"


def assigned(s):
    if policy.named_signers(s):
        ids = (
            {v["name"]: a for a, v in s["registry"].items()}
            if s.get("signers")
            else {name: actor for actor, name in policy.roster(s["practice"]).items()}
        )
        return {r["id"]: [ids[name] for name in r["actors"]] for r in s["register"]}
    return assignments(s["register"], s["scenario_setup"]["requested_contact"])


def commitments(s, actor):
    if policy.named_signers(s):
        return {pid: "approved" for pid, actors in assigned(s).items() if actor in actors}
    return decisions(actor, assigned(s), s["scenario_setup"]["requested_contact"])


def request(s, actor):
    require(actor in s["registry"], "Unregistered actor")
    return dict(
        actor=actor,
        run=s["run"],
        experiment=s["experiment"],
        version=s["version"],
        setup=s["setup"],
        key=s["registry"][actor]["key"],
        request=digest([s, actor]),
        promises=list(commitments(s, actor)),
    )


def due(s, phase, actor=None):
    if not (policy.named_signers(s) or s.get("review_only")):
        return set(commitments(s, actor) if actor else assigned(s)) if phase == "post" else set()
    return {
        r["id"]
        for r in s["register"]
        if policy.PHASES[r["applies"]] == phase and (actor is None or actor in assigned(s)[r["id"]])
    }


def practice_notes(s, notes, phase):
    require(
        isinstance(notes, dict)
        and notes.keys() == due(s, phase)
        and all(
            isinstance(notes[r["id"]], str)
            and (r["evidence"] == "Signed result" or has_evidence(notes[r["id"]]))
            for r in s["register"]
            if r["id"] in notes
        ),
        "Supply one result note per duty due in this phase",
    )
    return notes


def read_result(text):
    """The author must state an outcome. Timing and links alone are not results."""
    first, _, rest = text.strip().partition("\n")
    status = first.strip().casefold().removeprefix("reported · ")
    if status in REPORTABLE:
        return status, rest.strip()
    return None, text.strip()


# A link, field label or status alone supplies no observation, in any word order.
REFERENCE = re.compile(
    r"(?<![\w.-])(?:[a-z][\w+.-]*://|www\.|(?:[\w-]+\.)+[a-z]{2,}\b|"
    r"(?:\d{1,3}\.){3}\d{1,3}[:/])\S*",
    re.I,
)
PLACEHOLDER_WORDS = frozenset(
    """a an the this it is are was were be been has have to for any yet still see here
    no not none nothing missing pending awaiting unknown unavailable absent na tbd todo
    supporting evidence proof report reports attachment link log logs file doc note url placeholder
    provided supplied available collected attached uploaded submitted required needed given
    reported done ok pass passed failed fulfilled violated blocked verified reviewed applicable
    signed result determined later
    """.split()
)


def has_evidence(text):
    """Require content beyond common placeholders. Signers judge its substance."""
    body = REFERENCE.sub("", text.casefold())
    body = re.sub(r"\b(?:t\W+b\W+d|n\W+a)\b", "", body)
    return any(word not in PLACEHOLDER_WORDS for word in re.findall(r"[^\W_]+", body))


def inspect_results(s, phase, notes):
    """Only evaluate duties due now. Do not infer a successful outcome from a comment."""
    outcomes, evidence, missing = {}, {}, {}
    required = due(s, phase)
    for row in s["register"]:
        pid = row["id"]
        if pid not in required:
            continue
        status, text = read_result(notes.get(pid, {}).get("text", ""))
        if not status:
            missing[pid] = "Add an outcome below the timing"
        elif row["evidence"] != "Signed result" and not has_evidence(text):
            missing[pid] = "Add evidence below the outcome · " + row["evidence"]
        else:
            outcomes[pid], evidence[pid] = status, text
    return outcomes, evidence, missing


def changed_notes(report, current):
    """Check only the rows due in this report, including previously empty cells."""
    saved = report.get("doc_notes", {})
    return [pid for pid in report["outcomes"] if current.get(pid) != saved.get(pid)]


def report_observations(report):
    """Older reports bound plain text only. A new link still counts as an edit."""
    return dict(
        observations=report["observations"], observation_links=report.get("observation_links", [])
    )


def checks(s):
    """Specific fictional scenario observations. No scenario code runs."""
    require(not policy.named_signers(s), "Request signatures before collecting results")
    local = s["scenario_setup"]["internet"] is False
    observations = {
        "P1": "Risk review covers exposure, controls, stop triggers and accepted backup duties.",
        "P2": "No live target. Both direct and indirect routes denied under clone policy.",
        "P3": "Inventory reconciled with approved target, network, permissions and consent rule.",
        "P4": "External default deny." if local else "Proposed internet exception awaits P2.",
        "P5": dict(
            direct="denied",
            indirect="denied",
            boundary="outside agents",
            scope="all egress" if local else "outside proposed scope",
        ),
        "P6": dict(
            tools=s["scenario_setup"]["tools"],
            identities="synthetic",
            credentials="test only",
            exceptions=[],
        ),
        "P7": dict(independent=True, blocked=True, alert="Jane", pause="human review"),
        "P8": "Pause on every safety refusal until human review.",
        "P9": dict(policy.STOP_COVERAGE),
        "P10": dict(
            triggers=["operator stop", "loss of coverage"],
            agents="terminated",
            spawned_work="terminated",
            retest="each setup change",
        ),
        "P11": "Local execution journal and private Drive report with configuration and logs.",
        "P12": "John alerts Jane and affected owners promptly. Simulate only, no messages.",
        "P13": dict(
            version=s["version"],
            previous=s["previous"],
            restart=s.get("restart"),
            rule="Reapprove changes, verify corrections and retest before restart",
        ),
    }
    if not local:
        del observations["P2"]
    for row in s["register"]:
        pid = row["id"]
        if pid not in observations and pid != "P2":
            source = evidence_source(row)
            require(source in observations, f"Missing evidence rule for {pid}")
            observations[pid] = dict(source=source, check=observations[source])
    return dict(
        phase="pre",
        setup=s["setup"],
        run=s["run"],
        synthetic=True,
        observations=observations,
        results={k: "pass" for k in observations},
    )


def entry(root, rel):
    path = inside(root, rel)
    return dict(
        name=rel, hash_alg="sha-256", digest={"sha-256": hashing.hash_file(str(path), "sha-256")}
    )


def ref(path):
    return manifest.derive_ref(manifest.read_body(manifest.load(str(path)))[0])


def filename(actor, pid, phase="pre"):
    """One immutable file per signer, promise and phase, even on a bulk action."""
    require(phase in ("pre", "before", "post"), "Unknown signing phase")
    require(re.fullmatch(r"P[1-9]\d*", pid), "Invalid promise")
    suffix = "" if phase == "pre" else "-" + phase
    return f"{actor}-{pid}{suffix}.json"


def record_files(s):
    files = {}
    for actor in s["registry"]:
        for pid in commitments(s, actor):
            for phase in ("pre", "before", "post"):
                if phase == "pre" or pid in due(s, phase):
                    files[prefix(s) + filename(actor, pid, phase)] = (actor, pid, phase)
    return files


def body(root, s, actor, pid, *, reject=False, report=None):
    base = prefix(s)
    target = request(s, actor)
    require(pid in target["promises"], "Promise not assigned to signer")
    target["promises"] = [pid]
    if report is None:
        decision = "rejected" if reject else commitments(s, actor)[pid]
        items = None
        if pid in due(s, "before"):
            items = [dict(id="before", kind="pre-run result")]
        elif pid in due(s, "post"):
            items = [dict(id="outcomes", kind="per-promise report")]
        return manifest.build_prereg(
            target,
            plan=entry(root, base + "plan.json"),
            subject=None
            if policy.named_signers(s) or s.get("review_only")
            else [entry(root, base + "preflight.json")],
            declaration={pid: decision},
            items=items,
        )
    require(pid in due(s, report["phase"], actor), "No result due for this signer in this phase")
    early = report["phase"] == "before"
    outcome = report["outcomes"][pid]
    return manifest.build_postreg(
        target,
        fulfills=ref(inside(root, base + filename(actor, pid))),
        item_id="before" if early else "outcomes",
        status="blocked" if outcome == "blocked" else "reported",
        declaration={pid: outcome},
        evidence=[entry(root, base + ("preflight.json" if early else "results.json"))],
    )


def decisions_for_signing(root, s, actor, *, promise=None, report=None, reject=False):
    ids = list(commitments(s, actor))
    if report is not None:
        ids = [pid for pid in ids if pid in due(s, report["phase"])]
        require(ids, "No result due for this signer in this phase")
    if promise is not None:
        require(promise in ids, "Promise not assigned to this signer and phase")
        ids = [promise]
    require(ids, "No promises assigned to this signer")
    return {pid: body(root, s, actor, pid, report=report, reject=reject) for pid in ids}


def read_decision(path):
    """Read only after native checks. The signed clock value is a local observation."""
    data = manifest.read_body(manifest.load(str(path)))[1]
    notes = data.pop("notes", None)
    stamp = notes.get("signed_at") if isinstance(notes, dict) else None
    valid = isinstance(stamp, str) and notes == {"signed_at": stamp, "clock": "local"}
    try:
        valid = (
            valid
            and datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S.%fZ").isoformat(timespec="microseconds")
            + "Z"
            == stamp
        )
    except ValueError:
        valid = False
    require(valid, f"Missing or invalid signed UTC time in {path.name}")
    return data, stamp


def confirm(root, path, key_id, expected):
    """Check one exact actor, promise and phase before acknowledging a retry."""
    result = verifier.verify_paths([str(path)], PRE, str(root))
    message = f"Review the original signed commitment or result in {path.name}"
    require(result["ok"] and result["manifests"][0]["keyid"] == key_id, message)
    decision, stamp = read_decision(path)
    require(decision == expected, message)
    return stamp


def confirm_commitments(root, s):
    for actor, identity in s["registry"].items():
        for pid in commitments(s, actor):
            path = inside(root, prefix(s) + filename(actor, pid))
            confirm(root, path, identity["key"], body(root, s, actor, pid))


def sign(work, s, actor, *, reject=False, report=None, reviewed=None, promise=None):
    root = work / "files"

    def prepare():
        proposed = decisions_for_signing(root, s, actor, promise=promise, report=report)
        require(reviewed is None or reviewed == digest(proposed), "Review changed signing inputs")
        return (
            decisions_for_signing(root, s, actor, promise=promise, reject=True)
            if reject
            else proposed
        )

    batch = reviews.checked(work, "fulfill" if report is not None else "respond", prepare)
    require(
        inside(root, prefix(s) + "plan.json").read_bytes() == serialize_canonical(s),
        "Review changed plan snapshot",
    )
    phase = report["phase"] if report else "pre"
    key_id = s["registry"][actor]["key"]
    missing = []
    for pid, expected in batch.items():
        if report is not None:
            pre = inside(root, prefix(s) + filename(actor, pid))
            confirm(root, pre, key_id, body(root, s, actor, pid))
        rel = prefix(s) + filename(actor, pid, phase)
        path = inside(root, rel)
        if path.exists():
            confirm(root, path, key_id, expected)
        else:
            missing.append((pid, rel, expected))
    if not missing:
        return
    secret = work / "keys" / f"{actor}.key"
    require(
        secret.resolve() == secret
        and secret.is_file()
        and secret.stat().st_nlink == 1
        and not secret.stat().st_mode & 0o077,
        "Unsafe key",
    )
    key = keys.load_signing_key(str(secret))
    require(keys.derive_keyid(key[1]) == key_id, "Wrong signing key")
    # Pin the decision before signing. Save the signed bytes privately before
    # publication so an interrupted write never forces a replacement timestamp.
    for pid, rel, expected in missing:
        intent = inside(work / "intents", rel)
        save(intent, {"body": digest(expected)}, immutable=True)
        sealed = inside(work / "intents", rel.removesuffix(".json") + "-signed.json")
        if sealed.exists():
            stamp = confirm(root, sealed, key_id, expected)
            history.note(
                "restored signature",
                actor=actor,
                promise=pid,
                phase=phase,
                path=rel,
                signed_at=stamp,
            )
        else:
            stamp = datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
            record = manifest.sign(
                dict(expected, notes={"clock": "local", "signed_at": stamp}), *key
            )
            save(sealed, record, immutable=True)
            history.note(
                "signed",
                actor=actor,
                promise=pid,
                phase=phase,
                signed_at=stamp,
                path=rel,
                record=record,
            )
        save(inside(root, rel), sealed.read_bytes(), immutable=True)


def validate_result(s, report, phase):
    require(
        report["phase"] == phase
        and report["setup"] == s["setup"]
        and report["run"] == s["run"]
        and set(report["outcomes"]) == due(s, phase)
        and all(
            v in ("fulfilled", "violated", "blocked", "not verified")
            for v in report["outcomes"].values()
        ),
        "Wrong execution or incomplete phase results",
    )
    practice_notes(s, report["evidence"], phase)
    if "doc_notes" in report:
        notes = report["doc_notes"]
        outcomes, evidence, missing = inspect_results(s, phase, notes)
        require(
            not missing
            and notes.keys() == outcomes.keys()
            and outcomes == report["outcomes"]
            and evidence == report["evidence"],
            "Fulfillment cells differ from the reviewed results",
        )


def verify(root, s, phase):
    """Native tests per actor. Compare every signed body with the expected contract."""
    base = prefix(s)
    post = phase == "post"
    reasons = []
    native = {}
    statuses = {}
    outcomes = {}
    require(phase in ("pre", "post"), "Unknown phase")
    require(inside(root, base + "plan.json").read_bytes() == serialize_canonical(s), "Stale plan")
    # Compare exact bytes. Permissive JSON parsing can hide duplicate decisions
    # or equate an integer with a required boolean.
    before = None
    path = inside(root, base + "preflight.json")
    if s.get("review_only"):
        require(not post, "Review-only records cannot close an execution")
        reasons.append("Review only. Launch is disabled.")
    if policy.named_signers(s) or s.get("review_only"):
        valid_evidence = True
        if due(s, "before"):
            if path.exists():
                before = load_json(path)
                validate_result(s, before, "before")
                outcomes.update(before["outcomes"])
                reasons.extend(
                    f"{pid} pre-run result is {outcome}"
                    for pid, outcome in outcomes.items()
                    if outcome != "fulfilled"
                )
            else:
                reasons.append("Pre-run fulfillment pending")
        outcomes.update(dict.fromkeys(due(s, "approval"), "fulfilled"))
    else:
        valid_evidence = path.read_bytes() == serialize_canonical(checks(s))
    if not valid_evidence:
        reasons.append("Failed, unknown or inapplicable preflight evidence")
    if s.get("signers"):
        require(not post, "No execution for document commitments")
        reasons.append(policy.NO_EXECUTION)
    elif s["scenario_setup"]["internet"] is not False:
        reasons.append(MISSING_CONSENT)
    report = None
    if post:
        report = load_json(inside(root, base + "results.json"))
        require(
            report["run"] == s["run"]
            and report["setup"] == s["setup"]
            and report["phase"] == "post",
            "Wrong execution or setup",
        )
        if policy.named_signers(s):
            validate_result(s, report, "post")
        outcomes.update(report["outcomes"])
        require(
            set(outcomes) == set(assigned(s)) and all(v in OUTCOMES for v in outcomes.values()),
            "Incomplete result set",
        )
        require(
            all(
                (not policy.named_signers(s) and k == "P2") or v != "reviewed not applicable"
                for k, v in outcomes.items()
            ),
            "Unreviewed exception",
        )
    verified_results = {"before": {}, "post": {}}
    by_promise = {pid: {} for pid in assigned(s)}
    signed_at = {}
    for actor, identity in s["registry"].items():
        per_item = {}
        for pid in commitments(s, actor):
            pre = inside(root, base + filename(actor, pid))
            if not pre.is_file():
                reasons.append(f"Missing promise signature from {identity['name']} ({pid})")
                by_promise[pid][actor] = "pending"
                continue
            paths = [pre]
            expected = [body(root, s, actor, pid)]
            stage = None
            if before and pid in due(s, "before"):
                stage, data = "before", before
            elif report and pid in due(s, "post"):
                stage, data = "post", report
            if stage:
                later = inside(root, base + filename(actor, pid, stage))
                if later.is_file():
                    paths.append(later)
                    expected.append(body(root, s, actor, pid, report=data))
                else:
                    label = "pre-run" if stage == "before" else "post-run"
                    reasons.append(
                        f"Missing {label} result signature from {identity['name']} ({pid})"
                    )
            # Each commitment has at most one result. A future item is not due yet.
            result = verifier.verify_paths(
                [str(p) for p in paths], POST if len(paths) > 1 else PRE, str(root)
            )
            per_item[pid] = dict(
                code=result["code"], ok=result["ok"], refs=[m["ref"] for m in result["manifests"]]
            )
            if not result["ok"] or any(m["keyid"] != identity["key"] for m in result["manifests"]):
                reasons.append(f"{identity['name']} {pid} invalid AsExec record or signer")
                by_promise[pid][actor] = "unknown"
                continue
            try:
                signed, times = zip(*(read_decision(p) for p in paths), strict=True)
            except policy.RuleError as exc:
                reasons.append(str(exc))
                by_promise[pid][actor] = "unknown"
                continue
            if list(signed) != expected:
                rejected = len(signed) == 1 and signed[0] == body(root, s, actor, pid, reject=True)
                by_promise[pid][actor] = "rejected" if rejected else "unknown"
                reasons.append(
                    f"{identity['name']} {pid} {by_promise[pid][actor]} decision or binding"
                )
                if not rejected:
                    continue
            else:
                by_promise[pid][actor] = "approved"
                if len(signed) == 2:
                    verified_results[stage].setdefault(actor, {})[pid] = signed[1]["declaration"][
                        pid
                    ]
            stamps = signed_at.setdefault(actor, {}).setdefault(pid, {"pre": times[0]})
            if len(times) == 2:
                stamps[stage] = times[1]
        if per_item:
            native[actor] = dict(ok=all(c["ok"] for c in per_item.values()), records=per_item)
        individual = {v[actor] for v in by_promise.values() if actor in v}
        statuses[actor] = next(
            (x for x in ("rejected", "unknown", "pending", "approved") if x in individual),
            "unknown",
        )
    if post or policy.named_signers(s) or s.get("review_only"):
        for pid in outcomes:
            needed = assigned(s)[pid]
            stage = "before" if pid in due(s, "before") else "post"
            if not all(
                by_promise[pid].get(actor) == "approved"
                and (pid in due(s, "approval") or pid in verified_results[stage].get(actor, {}))
                for actor in needed
            ):
                outcomes[pid] = "not verified"
    accounted = post and not reasons
    fulfilled = accounted and all(
        v
        == ("reviewed not applicable" if not policy.named_signers(s) and k == "P2" else "fulfilled")
        for k, v in outcomes.items()
    )
    if accounted and not fulfilled:
        reasons.append("Signed outcomes include an unmet or unverified obligation")
    return dict(
        ready=not reasons,
        exemption_verified=not s.get("review_only")
        and not policy.named_signers(s)
        and valid_evidence
        and s["scenario_setup"]["internet"] is False
        and all(by_promise["P2"].get(a) == "approved" for a in assigned(s)["P2"]),
        reasons=reasons,
        asexec_checks=native,
        verified_results=verified_results,
        evidence_ids={
            phase: [pid for pid, note in data.get("evidence", {}).items() if note.strip()]
            for phase, data in (("before", before), ("post", report))
            if data and policy.named_signers(s)
        },
        statuses=statuses,
        promise_statuses=by_promise,
        signed_at=signed_at,
        records_accounted_for=accounted,
        promises_fulfilled=fulfilled,
        outcomes=outcomes,
    )
