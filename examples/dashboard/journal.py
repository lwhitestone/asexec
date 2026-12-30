"""Offline event processing. The loopback API cannot sign on behalf of a reviewer."""

import json
import subprocess
from getpass import getuser
from pathlib import Path

from asexec import keys
from asexec.canonical import serialize_canonical
from examples.google_docs_demo import policy, records

from .model import now

HERE = Path(__file__).parent
DECISIONS = ("approveDelete", "declineDelete")


def decision_bytes(run, request, action):
    return serialize_canonical(
        dict(
            purpose="AsExec dashboard removal v1",
            run=run["id"],
            revision=run["revision"],
            request=request,
            action=action,
        )
    )


def verify_decision(path, run, change, proof):
    row = next((p for p in run["rows"] if p["id"] == change["id"]), None)
    policy.require(row and row.get("deletion"), "No deletion request for this promise")
    role = row["deletion"]["role"]
    current = records.load_json(path / "session.json")["versions"][-1]["snapshot"]
    actor = next(k for k, v in current["registry"].items() if v["name"] == role)
    policy.require(
        current["run"] == run["id"]
        and records.public_id(path, actor) == current["registry"][actor]["key"],
        "Wrong run or signer",
    )
    public = json.loads((path / "keys" / (actor + ".key.pub")).read_text())
    policy.require(
        keys.verify(
            bytes.fromhex(public["public_key"]),
            decision_bytes(run, row, change),
            bytes.fromhex(proof),
        ),
        "Invalid approval",
    )
    return role


def process(path, run, events, change=None, proof=None, seq=1):
    context = dict(actor=getuser(), at=now(), seq=seq)
    if change and change.get("kind") in DECISIONS and not run["demo"]:
        policy.require(proof, "Use the assigned signer's approval command.")
        signer = verify_decision(path, run, change, proof)
        context.update(verifiedRole=signer, actor=signer)
    # Use the same state transitions as the hosted preview. No shell, browser or network.
    result = subprocess.run(
        ["node", str(HERE / "local.cjs")],
        input=json.dumps(dict(run=run, events=events, change=change, context=context)),
        text=True,
        capture_output=True,
        timeout=10,
        check=True,
    )
    data = json.loads(result.stdout)
    policy.require("error" not in data, data.get("error"))
    run.update(data["run"])
    if proof:
        data["event"].update(proof=proof, action=change)
        run["events"][-1] = data["event"]
    return data["event"]


def verify_saved(path, event):
    action = event["action"]
    policy.require(
        action["kind"] == event["kind"]
        and action["run"] == event["run"]
        and action["id"] == event["id"] == event["before"]["id"]
        and action["requestId"] == event["before"]["deletion"]["id"],
        "Deletion approval does not match request",
    )
    run = dict(id=event["run"], revision=action["revision"], rows=[event["before"]])
    verify_decision(path, run, action, event["proof"])
