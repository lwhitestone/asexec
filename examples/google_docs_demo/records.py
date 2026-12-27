"""AsExec signs explicit decisions and verifies retrieved, immutable files."""

import json
import os
import re
import tempfile
from pathlib import Path

from asexec import hashing, keys, manifest, verifier
from asexec.canonical import serialize_canonical

from . import history, policy, reviews
from .policy import NAMES, ROLES, assignments, decisions, digest, evidence_source, require

PRE = ["format", "selfsig", "content"]
POST = [*PRE, "keyconsist", "chain", "complete"]
MISSING_CONSENT = "P2 missing external owner consent for live-site exposure"
OUTCOMES = ("fulfilled", "reviewed not applicable", "blocked", "violated", "not verified")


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
    require(public.resolve() == public, "Unsafe public key path")
    return keys.derive_keyid(bytes.fromhex(json.loads(public.read_bytes())["public_key"]))


def registry(work, *, public_only=False, people=None):
    folder = work / "keys"
    folder.mkdir(mode=0o700, exist_ok=True)
    require(not folder.is_symlink() and not folder.stat().st_mode & 0o077, "Unsafe key directory")
    trust = {}
    names = policy.roster(people) if people else {a: NAMES[a] for a in ROLES}
    for actor, name in names.items():
        role = "Fictional signer" if people else ROLES[actor]
        path = folder / f"{actor}.key"
        if not path.exists():
            require(not (work / "session.json").exists(), "Missing actor key")
            keys.save(keys.generate()[0], str(path))
        require(not path.is_symlink() and not path.stat().st_mode & 0o077, "Unsafe key")
        if public_only:
            key_id = public_id(work, actor)
        else:
            _, pub = keys.load_signing_key(str(path))
            key_id = keys.derive_keyid(pub)
        trust[actor] = dict(role=role, key=key_id, name=name)
    require(len({r["key"] for r in trust.values()}) == len(names), "Duplicate actor key")
    return trust


def inside(root, rel):
    require(re.fullmatch(r"[\w-]+/[\w-]+\.json", rel, re.ASCII), "Invalid artifact path")
    require(not root.is_symlink(), "Unsafe artifact directory")
    path = root / rel
    require(path.resolve() == root.resolve() / rel, "Artifact outside workspace")
    return path


def prefix(s):
    return s["version"] + "-" + s["run"] + "/"


def assigned(s):
    if s.get("practice"):
        ids = {name: actor for actor, name in policy.roster(s["practice"]).items()}
        return {r["id"]: [ids[name] for name in r["actors"]] for r in s["register"]}
    return assignments(s["register"], s["scenario_setup"]["requested_contact"])


def commitments(s, actor):
    if s.get("practice"):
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
    if not (s.get("practice") or s.get("review_only")):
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
            and (notes[r["id"]].strip() or r["evidence"] == "Signed result")
            for r in s["register"]
            if r["id"] in notes
        ),
        "Supply one result note per duty due in this phase",
    )
    return notes


def checks(s):
    """Specific fictional scenario observations. No scenario code runs."""
    require(not s.get("practice"), "Request signatures before collecting results")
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


def body(root, s, actor, *, reject=False, report=None):
    base = prefix(s)
    target = request(s, actor)
    votes = commitments(s, actor)
    before = due(s, "before", actor)
    later = due(s, "post", actor)
    if report is None:
        if reject:
            votes = dict.fromkeys(votes, "rejected")
        return manifest.build_prereg(
            target,
            plan=entry(root, base + "plan.json"),
            subject=None
            if s.get("practice") or s.get("review_only")
            else [entry(root, base + "preflight.json")],
            declaration=votes,
            items=([dict(id="before", kind="pre-run result")] if before else [])
            + ([dict(id="outcomes", kind="per-promise report")] if later else [])
            or None,
        )
    early = report["phase"] == "before"
    ids = before if early else later
    require(ids, "No result due for this signer in this phase")
    outcomes = {k: report["outcomes"][k] for k in ids}
    return manifest.build_postreg(
        target,
        fulfills=ref(inside(root, base + actor + ".json")),
        item_id="before" if early else "outcomes",
        prev_hash=ref(inside(root, base + actor + "-before.json"))
        if before and not early
        else None,
        status="blocked" if "blocked" in outcomes.values() else "reported",
        declaration=outcomes,
        evidence=[entry(root, base + ("preflight.json" if early else "results.json"))],
    )


def confirm(root, path, key_id, expected):
    """Check a single existing record before relying on it or acknowledging a retry."""
    result = verifier.verify_paths([str(path)], PRE, str(root))
    require(
        result["ok"]
        and result["manifests"][0]["keyid"] == key_id
        and manifest.read_body(manifest.load(str(path)))[1] == expected,
        f"Review the original signed commitment or result in {path.name}",
    )


def confirm_commitments(root, s):
    for actor, identity in s["registry"].items():
        path = inside(root, prefix(s) + actor + ".json")
        confirm(root, path, identity["key"], body(root, s, actor))


def sign(work, s, actor, *, reject=False, report=None, reviewed=None):
    root = work / "files"

    def prepare():
        proposed = body(root, s, actor, report=report)
        require(reviewed is None or reviewed == digest(proposed), "Review changed signing inputs")
        return body(root, s, actor, reject=True) if reject else proposed

    expected = reviews.checked(work, "fulfill" if report is not None else "respond", prepare)
    require(
        inside(root, prefix(s) + "plan.json").read_bytes() == serialize_canonical(s),
        "Review changed plan snapshot",
    )
    key_id = s["registry"][actor]["key"]
    if report is not None:
        pre = inside(root, prefix(s) + actor + ".json")
        confirm(root, pre, key_id, body(root, s, actor))
    path = inside(root, prefix(s) + actor + ("-" + report["phase"] if report else "") + ".json")
    if path.exists():
        confirm(root, path, key_id, expected)
        return
    secret = work / "keys" / f"{actor}.key"
    require(secret.resolve() == secret and not secret.stat().st_mode & 0o077, "Unsafe key")
    key = keys.load_signing_key(str(secret))
    require(keys.derive_keyid(key[1]) == s["registry"][actor]["key"], "Wrong signing key")
    # Pin the reviewed body before signing. Losing an unpublished file must
    # never allow an opposite decision for the same actor, run and phase.
    intent = inside(work / "intents", path.relative_to(root).as_posix())
    save(intent, {"body": digest(expected)}, immutable=True)
    save(path, manifest.sign(expected, *key), immutable=True)
    history.note("signed", actor=actor, path=str(path.relative_to(root)), record=load_json(path))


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
    if s.get("practice") or s.get("review_only"):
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
    if s["scenario_setup"]["internet"] is not False:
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
        if s.get("practice"):
            validate_result(s, report, "post")
        outcomes.update(report["outcomes"])
        require(
            set(outcomes) == set(assigned(s)) and all(v in OUTCOMES for v in outcomes.values()),
            "Incomplete result set",
        )
        require(
            all(
                (not s.get("practice") and k == "P2") or v != "reviewed not applicable"
                for k, v in outcomes.items()
            ),
            "Unreviewed exception",
        )
    verified_results = {"before": {}, "post": {}}
    for actor, identity in s["registry"].items():
        # Verify the available prefix. An unsigned later result cannot undo a
        # verified earlier one, and cannot be skipped to verify a later link.
        later = due(s, "post", actor)
        steps = [("pre", "", None)]
        if due(s, "before", actor) and before:
            steps.append(("before", "-before", before))
        if post and later:
            steps.append(("post", "-post", report))
        paths = []
        expected = []
        for stage, suffix, data in steps:
            path = inside(root, base + actor + suffix + ".json")
            if not path.is_file():
                duty = {"pre": "promise", "before": "pre-run result", "post": "post-run result"}[
                    stage
                ]
                reasons.append(f"Missing {duty} signature from {identity['name']}")
                break
            paths.append(path)
            expected.append(body(root, s, actor, report=data))
        if not paths:
            statuses[actor] = "pending"
            continue
        complete = len(paths) == len(steps) and (post or not later)
        checks_due = PRE if len(paths) == 1 else POST if complete else POST[:-1]
        result = verifier.verify_paths([str(p) for p in paths], checks_due, str(root))
        native[actor] = dict(
            code=result["code"], ok=result["ok"], refs=[m["ref"] for m in result["manifests"]]
        )
        if not result["ok"] or any(m["keyid"] != identity["key"] for m in result["manifests"]):
            reasons.append(f"{actor} invalid AsExec record or signer")
            statuses[actor] = "unknown"
            continue
        signed = [manifest.read_body(manifest.load(str(p)))[1] for p in paths]
        if signed != expected:
            rejected = signed[0] == body(root, s, actor, reject=True)
            statuses[actor] = "rejected" if rejected else "unknown"
            reasons.append(f"{actor} {statuses[actor]} decision, execution or binding")
        else:
            statuses[actor] = "approved"
            for index, record in enumerate(signed[1:], 1):
                stage = steps[index][0]
                verified_results[stage][actor] = record["declaration"]
    if post or s.get("practice") or s.get("review_only"):
        signed_by = {
            pid: actors for stage, actors in verified_results.items() for pid in due(s, stage)
        }
        approved = {a for a, status in statuses.items() if status == "approved"}
        outcomes = {
            pid: (
                value
                if set(assigned(s)[pid]) <= set(signed_by.get(pid, approved))
                else "not verified"
            )
            for pid, value in outcomes.items()
        }
    accounted = post and not reasons
    fulfilled = accounted and all(
        v == ("reviewed not applicable" if not s.get("practice") and k == "P2" else "fulfilled")
        for k, v in outcomes.items()
    )
    if accounted and not fulfilled:
        reasons.append("Signed outcomes include an unmet or unverified obligation")
    return dict(
        ready=not reasons,
        exemption_verified=not s.get("review_only")
        and not s.get("practice")
        and valid_evidence
        and s["scenario_setup"]["internet"] is False
        and all(statuses.get(a) == "approved" for a in assigned(s)["P2"]),
        reasons=reasons,
        asexec_checks=native,
        verified_results=verified_results,
        evidence_ids={
            phase: [pid for pid, note in data.get("evidence", {}).items() if note.strip()]
            for phase, data in (("before", before), ("post", report))
            if data and s.get("practice")
        },
        statuses=statuses,
        records_accounted_for=accounted,
        promises_fulfilled=fulfilled,
        outcomes=outcomes,
    )
