"""Immutable, version-separated files. Drive is checked again on every decision."""

import json
import os
import re
from subprocess import SubprocessError

from asexec import verifier
from asexec.canonical import serialize_canonical

from .google import Google, UploadRequired
from .policy import digest, named_signers, require
from .records import due, inside, load_json, prefix, record_files, save


def remote_name(rel):
    return rel.replace("/", "--")


def check_upload(path, data, s, signed):
    """Reject unrelated local files before staging any bytes for Drive."""
    if path.name == "plan.json":
        require(digest(data) == digest(s), "Plan snapshot changed")
    elif signed:
        check = verifier.verify_paths([str(path)], ["format", "selfsig"], None)
        require(check["ok"], "Expected a signed AsExec record")
    else:
        report = json.loads(data)
        require(
            isinstance(report, dict)
            and report.get("run") == s["run"]
            and {"setup", "phase"} <= report.keys(),
            "Expected this execution's evidence",
        )


def deliver(google, folder, work, s, missing, current):
    """Reconcile uncertain writes and never retry a file already visible in Drive."""
    for attempt in range(2):
        if not missing:
            break
        if isinstance(google, Google) and s.get("signers") and os.getenv("CODEX_THREAD_ID"):
            google.request_upload(work, folder, missing)
        try:
            google.upload(folder, missing)
        except UploadRequired:
            current = google.inventory(folder)
            remaining = {k: v for k, v in missing.items() if k not in current}
            if remaining:
                google.request_upload(work, folder, remaining)
            break
        except (OSError, SubprocessError):
            current = google.inventory(folder)
            if attempt and not missing.keys() <= current.keys():
                raise
        else:
            current = google.inventory(folder)
        missing = {name: data for name, data in missing.items() if name not in current}
    return current


def bundle(entries):
    """A readable JSON map. Require lossless reconstruction of every signed byte."""
    members = {}
    for rel, raw in entries.items():
        member = json.loads(raw)
        require(serialize_canonical(member) == raw, f"Noncanonical record {rel}")
        members[rel] = member
    return serialize_canonical({"format": "asexec-demo-v1", "records": members})


def publish(google, folder, work, s, paths):
    index = work / "manifest.json"
    files = load_json(index) if index.exists() else {}
    signed = record_files(s)
    current = google.inventory(folder)
    fresh = {}
    names = {}
    for rel in paths:
        path = inside(work / "files", rel)
        data = path.read_bytes()
        require(digest(data) == paths[rel], "Changed publication inputs")
        if rel in files:
            name = files[rel].get("bundle", remote_name(rel))
            require(
                current.get(name, {}).get("id") == files[rel]["id"],
                f"Missing or replaced record {rel}",
            )
            names[rel] = name
        else:
            check_upload(path, data, s, rel in signed)
            fresh[rel] = data
    if s.get("signers") and fresh:
        # Retry the same publication by membership. A later partial signing adds
        # a new object, never overwriting previously linked decisions.
        name = remote_name(prefix(s)) + "batch-" + digest(sorted(fresh)) + ".json"
        names.update(dict.fromkeys(fresh, name))
        uploads = {name: bundle(fresh)}
    else:
        names.update({rel: remote_name(rel) for rel in fresh})
        uploads = {names[rel]: data for rel, data in fresh.items()}
    missing = {name: data for name, data in uploads.items() if name not in current}
    current = deliver(google, folder, work, s, missing, current)
    for rel, name in names.items():
        path = inside(work / "files", rel)
        meta = current.get(name)
        require(meta, f"Upload incomplete {rel}. Resume to reconcile.")
        data = path.read_bytes()
        require(digest(data) == paths[rel], "Changed publication inputs")
        info = {**meta, "sha256": digest(data), "version": s["version"], "run": s["run"]}
        if name != remote_name(rel):
            info["bundle"] = name
        if rel in signed:
            actor, pid, phase = signed[rel]
            info.update(actor=actor, promises=[pid], phase=phase)
        elif named_signers(s) and path.stem in {"preflight", "results"}:
            phase = "before" if path.stem == "preflight" else "post"
            info.update(promises=sorted(due(s, phase)))
        else:
            info.update(promises=[p["id"] for p in s["register"]])
        require(files.setdefault(rel, info) == info, "Drive index conflict")
    save(index, files)
    return files


def restore(google, folder, work, s, phase, root):
    files = load_json(work / "manifest.json")
    current = google.inventory(folder)
    selected = {}
    members = {}
    for rel, info in files.items():
        if not rel.startswith(prefix(s)):
            continue
        if phase == "pre" and re.search(r"(-post|/results)\.json$", rel):
            continue
        name = info.get("bundle", remote_name(rel))
        meta = current.get(name)
        require(
            meta and meta["id"] == info["id"] and meta["url"] == info["url"],
            f"Missing or moved Drive evidence {rel}",
        )
        selected[name] = meta
        members.setdefault(name, {})[rel] = inside(work / "files", rel).read_bytes()
    expected = {}
    for name, group in members.items():
        if "bundle" in files[next(iter(group))]:
            require(
                name == remote_name(prefix(s)) + "batch-" + digest(sorted(group)) + ".json",
                "Changed bundle membership",
            )
            expected[name] = bundle(group)
        else:
            expected[name] = next(iter(group.values()))
    # A receipt never replaces a live checksum or the individual signature checks.
    receipt = work / "downloaded.json"
    reuse = s.get("signers") and isinstance(google, Google)
    if reuse:
        prior = load_json(receipt) if receipt.is_file() else {}
        identities = {k: [meta["id"], digest(expected[k])] for k, meta in selected.items()}
        previous = {k: expected[k] for k, ident in identities.items() if prior.get(k) == ident}
        downloaded = google.download_all(selected, previous=previous)
    else:
        downloaded = google.download_all(selected)
    restored = []
    for name, group in members.items():
        require(downloaded[name] == expected[name], f"Evidence changed {name}")
        for rel, data in group.items():
            require(
                digest(data) == files[rel]["sha256"]
                and data == inside(work / "files", rel).read_bytes(),
                f"Evidence changed {rel}",
            )
            save(inside(root, rel), data, immutable=True)
            restored.append(rel)
    if reuse:
        save(receipt, identities)
    return restored
