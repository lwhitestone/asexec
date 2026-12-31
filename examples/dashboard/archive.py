"""Owner-only, read-back verified Google Drive checkpoints for a managed board."""

import argparse
import base64
import fcntl
import gzip
import json
import re
import time
from pathlib import Path

from asexec.canonical import serialize_canonical
from examples.google_docs_demo import google, records
from examples.google_docs_demo.policy import digest, require

from . import plans
from .board import Board, demo_profiles, timestamp

LIMIT = 200000
MARKER = "\n\nAsExec recovery data v1 (gzip, base64)\n"


def line(value):
    return " ".join(re.sub(r"[\ue000-\uf8ff]", "", str(value or "")).split())


def overview(state):
    """Include legacy experiment records even when there was no global activity feed."""
    lines = [
        "AsExec   /   Experiment audit",
        "Times in UTC. A missing historical name is shown as Unknown.",
        "Self-reported names identify the operator. Verified keys identify signed decisions.",
        "The recovery data includes every stored field and public key. Keep this file private.",
    ]
    for run in state["runs"]:
        lines.extend(
            [
                "",
                line(run["title"]) + "   /   " + run["id"],
                f"{len(run['rows'])} promises   ·   {len(run['events'])} experiment events",
            ]
        )
        lines.append(
            "Source   https://docs.google.com/document/d/" + line(run.get("doc")) + "/edit"
        )
        for p in run["rows"]:
            lines.append(f"{p['id']}   {line(p['text'])}")
            for signer in p.get("signers", []):
                lines.append(
                    "    "
                    + "   ·   ".join(
                        line(value)
                        for value in [
                            signer["name"],
                            signer.get("title"),
                            signer.get("status"),
                            signer.get("at"),
                            signer.get("result"),
                            signer.get("resultAt"),
                        ]
                        if value
                    )
                )
            if p.get("note"):
                lines.append(f"    {line(p.get('outcome'))}   {line(p['note'])}")
    for title, events in [
        ("Activity", state.get("activity", [])),
        ("People and keys", state.get("directoryHistory", [])),
        *((r["title"], r["events"]) for r in state["runs"]),
    ]:
        lines.extend(["", line(title) + "   /   newest first"])
        for e in reversed(events):
            who = line(e.get("actor")) or "Unknown"
            if e.get("administrator"):
                who += " · Administrator"
            if e.get("identitySource"):
                who += " (" + line(e["identitySource"]) + ")"
            if e.get("verifiedSigner"):
                who += " · verified key for " + line(e["verifiedSigner"])
            action = e.get("message") or e.get("action") or e.get("kind") or "Historical record"
            lines.append(
                "   ·   ".join(
                    [line(e.get("at")) or "Unknown time", who, line(action), line(e.get("name"))]
                ).rstrip(" ·")
            )
    return "\n".join(lines)


def bundle(raw):
    state = json.loads(raw)
    # The static directory is outside board.json until it is first edited.
    payload = serialize_canonical(dict(board=state, publicDemoDirectory=demo_profiles(state)))
    require(
        not re.search(rb'"(?:private_key|access_token|refresh_token)"\s*:', payload, re.I),
        "Secret field in register.",
    )
    encoded = base64.b64encode(gzip.compress(payload, mtime=0)).decode("ascii")
    body = (
        overview(state).replace(
            "AsExec   /   Experiment audit",
            "AsExec   /   Experiment audit\nBoard SHA-256  " + digest(raw),
            1,
        )
        + MARKER
        + encoded
    )
    return [body[i : i + LIMIT] for i in range(0, len(body), LIMIT)]


def restore(parts, expected):
    encoded = "".join(parts).rsplit(MARKER, 1)[1]
    payload = json.loads(gzip.decompress(base64.b64decode(encoded, validate=True)))
    raw = serialize_canonical(payload["board"])
    require(digest(raw) == expected, "Archive checksum mismatch.")
    return raw


def write_part(client, folder, title, text):
    item = client.ensure(folder, title, google.DOC)
    require(item.get("parent_ids") == [folder], "Unexpected Drive location.")
    page = plans.page(client, item["id"])
    if not page.text:
        client.batch(
            item["id"],
            page.rev,
            [dict(insertText=dict(location=dict(tabId=page.tab, index=1), text=text))],
        )
        page = plans.page(client, item["id"])
    require(page.text == text, "Archive contents differ. Inspect the file in Drive.")
    client.private(item["id"])
    return item["id"], page.text


def checkpoint(board, folder, force=False):
    """Read an atomic local snapshot. Never hold the board writer lock during Drive calls."""
    root = board.file.parent
    receipt = root / "drive.json"
    with (root / "drive.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        raw = board.file.read_bytes()
        state = json.loads(raw)
        sha = digest(raw)
        old = records.load_json(receipt) if receipt.exists() else {}
        require(old.get("folder", folder) == folder, "Archive folder changed.")
        if not force and old.get("sha256") == sha and not old.get("error"):
            return old
        try:
            latest = max(
                [e["at"] for e in state.get("activity", [])]
                + [r.get("checked") or "" for r in state["runs"]]
                + [""]
            )
            stamp = re.sub("[^0-9]", "", latest)[:14] or "00000000000000"
            pieces = bundle(raw)
            ids = []
            confirmed = []
            with google.Google() as client:
                require(
                    client.private(folder)["mime_type"] == google.FOLDER, "Choose a private folder."
                )
                for i, piece in enumerate(pieces, 1):
                    # The same snapshot always has the same name, even after a lost acknowledgement.
                    title = f"AsExec {stamp} UTC {sha[:16]} part {i:04} of {len(pieces):04}"
                    doc, text = write_part(client, folder, title, piece)
                    ids.append(doc)
                    confirmed.append(text)
                client.private(folder)
            require(restore(confirmed, sha) == raw, "Recovery check failed.")
            status = dict(
                folder=folder,
                documents=ids,
                at=timestamp(),
                sha256=sha,
                revision=state["revision"],
            )
        except Exception as exc:
            records.save(receipt, dict(old, folder=folder, error=type(exc).__name__))
            raise
        records.save(receipt, status)
        return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--folder", required=True)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--restore", nargs="+", metavar="DOC_ID")
    parser.add_argument("--sha256")
    args = parser.parse_args()
    folder = google.identifier(args.folder)
    if args.restore:
        require(
            args.sha256 and not args.workspace.exists(),
            "Use a new workspace and supply the expected checksum.",
        )
        with google.Google() as client:
            client.private(folder)
            parts = []
            for doc in args.restore:
                require(client.private(doc)["parent_ids"] == [folder], "Wrong folder.")
                parts.append(plans.page(client, doc).text)
        raw = restore(parts, args.sha256)
        records.save(Board(args.workspace).file, raw, immutable=True)
        return
    board = Board(args.workspace)
    while True:
        try:
            result = checkpoint(board, folder, force=not args.watch)
            if not args.watch:
                print(json.dumps(result))
                return
        except Exception as exc:
            if not args.watch:
                raise
            print("Archive pending", type(exc).__name__, flush=True)
        time.sleep(60)


if __name__ == "__main__":
    main()
