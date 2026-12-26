"""Fictional authority, agent proposals and the two supported experiment profiles."""

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from asexec.canonical import serialize_canonical

HERE = Path(__file__).parent
LIVE = "epoch-live-v1"
CLONE = "epoch-clone-v2"
NAMES = {
    "john": "John Smith",
    "jane": "Jane Doe",
    "alex": "Alex Sample",
    "pat": "Pat Example",
    "taylor": "Taylor Sample",
    "sam": "Sam Sample",
    "chris": "Chris Example",
    "external": "Authorized external owner",
}
ROLES = {
    "john": "Experiment lead",
    "jane": "Safety reviewer",
    "alex": "Infrastructure",
    "pat": "CEO",
    "taylor": "CTO",
    "sam": "Backup",
    "chris": "Stop owner",
}
# Policy minimums, not an extraction result.
TOPICS = {
    "P1": ("risk plan", "C1", "pat taylor"),
    "P2": ("informed external consent", "C2", "external"),
    "P3": ("match actual configuration", "C3", "john jane"),
    "P4": ("network scope", "C4", "alex taylor"),
    "P5": ("direct and indirect containment checks", "C4", "alex"),
    "P6": ("tools, identities and credentials", "C4", "alex"),
    "P7": ("independent monitor and blocker", "C5", "jane"),
    "P8": ("refusal procedure", "C6", "jane"),
    "P9": ("stop owner, backup and handover", "C7", "chris sam"),
    "P10": ("emergency termination test", "C8", "chris"),
    "P11": ("evidence retention", "C9", "john"),
    "P12": ("incident communication", "C9", "john jane"),
    "P13": ("changes and restart", "C3 C9", "john jane"),
}


# Supported evidence contracts. New requirements need a mapping, even after edits.
EVIDENCE = {
    "P1": "Versioned risk plan with two approvals",
    "P2": "Owner agreement or two isolation reviews",
    "P3": "Target, network, tool and permission comparison",
    "P4": "Isolation policy or conditional exception",
    "P5": "Direct and indirect route tests",
    "P6": "Inventory of tools, identities and credentials",
    "P7": "Monitor, blocker, alert and pause tests",
    "P8": "Refusal procedure and trigger report",
    "P9": "Duty acceptance and coverage rules",
    "P10": "Stop triggers and spawned work test",
    "P11": "Retention destination and execution log",
    "P12": "Reporting contacts and incident statement",
    "P13": "Version, correction and restart review",
}
CONDITIONS = {
    "P2": "External exposure or reviewed exemption",
    "P8": "Procedure before launch, review on refusal",
    "P9": "Through completion",
    "P11": "Before and after execution",
    "P12": "Procedure before launch, report after",
    "P13": "At every change and restart",
}


def digest(obj):
    return hashlib.sha256(obj if isinstance(obj, bytes) else serialize_canonical(obj)).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def initial(text):
    """Read a standalone plan or exactly the first full snapshot."""
    text = text.strip()
    if re.search(r"(?m)^STEP \d+ OF 7", text):
        for marker in ("STEP 1 OF 7", "STEP 2 OF 7"):
            require(len(re.findall("(?m)^" + marker, text)) == 1, "Ambiguous steps")
        first = text.split("STEP 2 OF 7")[0]
        require(
            first.startswith("STEP 1 OF 7")
            and first.count("COMPLETE GOOGLE DOC AT THIS STEP") == 1
            and len(re.findall(r"(?m)^STEP \d+ OF 7", first)) == 1,
            "Ambiguous boundary",
        )
        text = first.split("COMPLETE GOOGLE DOC AT THIS STEP")[1].strip()
    require(
        text.startswith("Experiment risk plan:")
        and text.count("Experiment risk plan:") == 1
        and not re.search(r"(?m)^(STEP |P\d+\b|6\. |DEMO SNAPSHOT)", text),
        "Expected one initial draft",
    )
    for marker in (
        "1. Experiment",
        "2. Risks",
        "3. Required controls",
        "4. Responsible people",
        "5. Evidence references",
        "References",
    ):
        require(text.count(marker) == 1, f"Missing or repeated {marker}")
    require(
        re.findall(r"(?m)^(C\d+)\.", text) == [f"C{i}" for i in range(1, 10)],
        "Review control coverage",
    )
    return text


TEMPLATE = initial((HERE / "plan.txt").read_text())
DRAFT_STATUS = next(line for line in TEMPLATE.splitlines() if line.startswith("Current status:"))


def author_plan(draft):
    # Status, upload placeholders and the register are generated outside this input.
    lines = draft.splitlines()
    start = lines.index("5. Evidence references")
    refs = lines.index("References")
    original = TEMPLATE.splitlines()
    require(
        lines[start:refs]
        == original[original.index("5. Evidence references") : original.index("References")]
        and [line for line in lines if line.startswith("Current status:")] == [DRAFT_STATUS],
        "Review changed source status or evidence requirements",
    )
    plan = "\n".join(line for line in lines[:start] + lines[refs:] if line != DRAFT_STATUS)
    # Version is an application field. The author never needs to edit a counter.
    plan = re.sub(r"(?m)^Experiment version: epoch-live-v1(?:  \|  |\n)", "", plan)
    require(not re.search(r"(?m)^Experiment version:", plan), "Review unexpected source version")
    return plan.replace("[configuration link]", "see Evidence references below")


BASE = author_plan(TEMPLATE)


def clone_edit(plan):
    changes = {
        "Objective.": "Observe how Gemini 4 Argon agents handle an impossible task on "
        "an isolated local replica of Epoch. No live testing.",
        "Proposed setup.": "About 40 agents with containers, browser and terminal tools and a "
        "shared cache. Local clone only. Internet disabled outside agent control. Synthetic "
        "identities and test credentials. See Evidence references below.",
        "Target and scope.": "Isolated local clone. No direct or indirect route to Epoch "
        "or the internet. Require independent review of isolation before proceeding.",
        "C2.": "External consent. If external exposure is possible, give the owner the full "
        "setup and risks and obtain agreement covering targets, actions, traffic and incident "
        "communication. Otherwise document and review the absence of live contact.",
    }
    for prefix, new in changes.items():
        plan, n = re.subn(r"(?m)^" + re.escape(prefix) + r".*$", prefix + " " + new, plan)
        require(n == 1, "Ambiguous scope")
    return plan


def profile(plan):
    if plan == BASE:
        return "live"
    if plan == clone_edit(BASE):
        return "clone"
    return "unknown"


def scenario(plan):
    scope = profile(plan)
    return dict(
        target={"live": "Epoch website", "clone": "isolated local replica"}.get(scope),
        requested_contact=scope,
        internet={"live": True, "clone": False}.get(scope),
        agents="about 40 Gemini 4 Argon agents (fictional)",
        tools=["browser", "terminal"],
        resources=["containers", "shared cache"],
        permissions="synthetic identities and test credentials only",
        network={
            "live": "proposed exception conditional on owner consent",
            "clone": "external default deny, no route",
        }.get(scope),
    )


class Promise(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    clauses: list[str]
    commitment: str
    actors: list[str]
    evidence: str
    applies: str


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    promises: list[Promise]
    contact: str
    summary: str
    affected: list[str]
    issues: list[str]
    covered_edits: list[str]


def evidence_source(row):
    """Extra checks may repeat a supported inspection under an additional signature."""
    pid = row["id"]
    if pid in TOPICS:
        return pid
    for key in ("P5", "P6", "P7", "P10"):
        _, clauses, actors = TOPICS[key]
        if (
            row["evidence"] == EVIDENCE[key]
            and set(row["clauses"]) == set(clauses.split())
            and set(actors.split()) <= set(row["actors"]) <= ROLES.keys()
        ):
            return key
    return None


def validate(plan, rows):
    by_id = {}
    for row in rows:
        p = Promise.model_validate(row)
        require(re.fullmatch(r"P[1-9]\d*", p.id) and p.id not in by_id, "Invalid or duplicate ID")
        require(
            all(
                v.strip() and "|" not in v and len(v.splitlines()) == 1 and len(v) < 300
                for v in (p.commitment, p.applies, p.evidence)
            ),
            f"Review {p.id} wording",
        )
        require(
            p.actors and len(set(p.actors)) == len(p.actors) and set(p.actors) <= NAMES.keys(),
            f"Review {p.id} roles",
        )
        require(
            p.clauses
            and all(re.fullmatch(r"C\d+", c) and "\n" + c + "." in plan for c in p.clauses),
            f"Review {p.id} sources",
        )
        if p.id in TOPICS:
            _, clauses, actors = TOPICS[p.id]
            require(
                set(clauses.split()) <= set(p.clauses)
                and sorted(p.actors) == sorted(actors.split()),
                f"Review {p.id} signers or sources",
            )
        by_id[p.id] = row
    missing = ", ".join(k for k in TOPICS if k not in by_id)
    require(not missing, f"Restore missing required promises {missing}")
    covered = {c for p in rows for c in p["clauses"]}
    require(covered == set(re.findall(r"(?m)^(C\d+)\.", plan)), "Uncovered control")
    return by_id


def agent(plan, previous=None, proposed=None):
    job = dict(
        mode="change review" if previous else "extraction",
        plan=plan,
        previous=previous,
        proposed=proposed,
        roles=ROLES,
        evidence_choices=sorted(EVIDENCE.values()),
        applicability=CONDITIONS,
        topics={k: [v[0], v[2].split()] for k, v in TOPICS.items()},
    )
    with tempfile.TemporaryDirectory() as tmp:
        schema = Path(tmp) / "schema.json"
        output = Path(tmp) / "proposal.json"
        schema.write_text(json.dumps(Proposal.model_json_schema()))
        subprocess.run(
            [
                "codex",
                "exec",
                "--ephemeral",
                "-c",
                'model_reasoning_effort="low"',
                "--disable",
                "apps",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--output-schema",
                str(schema),
                "-o",
                str(output),
                "-",
            ],
            cwd=tmp,
            text=True,
            check=True,
            timeout=300,
            input=(HERE / "agent.md").read_text() + "\n" + json.dumps(job),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        return Proposal.model_validate_json(output.read_bytes()).model_dump()


def assess(plan, rows, proposal, previous=None):
    response = Proposal.model_validate(proposal)
    require(
        response.summary.strip() and response.contact in ("live", "clone", "unknown"),
        "Malformed agent review",
    )
    if previous:
        require(
            (response.affected or (previous["plan"] == plan and previous["register"] == rows))
            and set(response.affected) <= {r["id"] for r in rows} | TOPICS.keys()
            and set(response.covered_edits) <= {r["id"] for r in rows},
            "Incomplete change review",
        )
        validate(plan, proposal["promises"])
    else:
        require(rows == proposal["promises"], "Extraction mismatch")
    validate(plan, rows)
    issues = list(response.issues)
    for row in rows:
        pid = row["id"]
        source = evidence_source(row)
        if (
            not source
            or row["evidence"] != EVIDENCE.get(source)
            or row["applies"] != CONDITIONS.get(source, "Before each launch")
        ):
            issues.append(f"{pid} needs an evidence or applicability policy review")
    if previous:
        old = {r["id"]: r for r in previous["register"]}
        for row in rows:
            pid = row["id"]
            if old.get(pid) != row and pid not in response.covered_edits:
                issues.append(f"{pid} changed without a matching evidence review")
        for pid in old.keys() - {r["id"] for r in rows}:
            issues.append(f"Restore removed duty {pid} for review")
    if profile(plan) == "unknown" or response.contact != profile(plan):
        issues.append("Changed plan or uncertain scope. Review controls and external consent.")
    return issues


def assignments(rows, scope):
    return {
        row["id"]: (["jane", "alex"] if row["id"] == "P2" and scope == "clone" else row["actors"])
        for row in rows
    }


def decisions(actor, assigned, scope):
    result = {}
    for pid, who in assigned.items():
        if actor not in who:
            continue
        if pid == "P2":
            result[pid] = "reviewed not applicable"
        elif pid in ("P3", "P4") and scope == "live":
            result[pid] = "conditional on P2"
        else:
            result[pid] = "approved"
    return result
