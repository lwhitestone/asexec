"""Immutable, version-separated files. Drive is checked again on every decision."""

import json
import re

from .policy import digest, require
from .records import commitments, inside, prefix, save


def remote_name(rel):
    return rel.replace("/", "--")


def publish(google, folder, work, s, paths):
    index = work / "manifest.json"
    files = json.loads(index.read_bytes()) if index.exists() else {}
    current = google.inventory(folder)
    missing = {}
    for rel in paths:
        name = remote_name(rel)
        path = inside(work / "files", rel)
        if rel in files:
            require(
                current.get(name, {}).get("id") == files[rel]["id"],
                f"Missing or replaced record {rel}",
            )
        elif name not in current:
            missing[name] = path.read_bytes()
    if missing:
        try:
            google.upload(folder, missing)
        except Exception:
            # A timeout may have completed. Never replay an uncertain batch.
            current = google.inventory(folder)
            if not missing.keys() <= current.keys():
                raise
        else:
            current = google.inventory(folder)
    for rel in paths:
        path = inside(work / "files", rel)
        meta = current.get(remote_name(rel))
        require(meta, f"Upload incomplete {rel}. Resume to reconcile.")
        data = path.read_bytes()
        actor = path.stem.removesuffix("-post")
        info = {**meta, "sha256": digest(data), "version": s["version"], "run": s["run"]}
        if actor in s["registry"]:
            info.update(actor=actor, promises=list(commitments(s, actor)))
        else:
            info.update(promises=[p["id"] for p in s["register"]])
        require(files.setdefault(rel, info) == info, "Drive index conflict")
    save(index, files)
    return files


def restore(google, folder, work, s, phase, root):
    files = json.loads((work / "manifest.json").read_bytes())
    current = google.inventory(folder)
    restored = []
    for rel, info in files.items():
        if not rel.startswith(prefix(s)):
            continue
        if phase == "pre" and re.search(r"(-post|/results)\.json$", rel):
            continue
        meta = current.get(remote_name(rel))
        require(
            meta and meta["id"] == info["id"] and meta["url"] == info["url"],
            f"Missing or moved Drive evidence {rel}",
        )
        data = google.download(meta)
        require(
            digest(data) == info["sha256"] and data == inside(work / "files", rel).read_bytes(),
            f"Evidence changed {rel}",
        )
        save(inside(root, rel), data, immutable=True)
        restored.append(rel)
    return restored
