"""Immutable, version-separated files. Drive is checked again on every decision."""

import re
from subprocess import SubprocessError

from .policy import digest, require
from .records import commitments, due, inside, load_json, prefix, save


def remote_name(rel):
    return rel.replace("/", "--")


def publish(google, folder, work, s, paths):
    index = work / "manifest.json"
    files = load_json(index) if index.exists() else {}
    current = google.inventory(folder)
    missing = {}
    for rel in paths:
        name = remote_name(rel)
        path = inside(work / "files", rel)
        data = path.read_bytes()
        require(digest(data) == paths[rel], "Changed publication inputs")
        if rel in files:
            require(
                current.get(name, {}).get("id") == files[rel]["id"],
                f"Missing or replaced record {rel}",
            )
        elif name not in current:
            missing[name] = data
    # The uploader can return normally after delivering only part of a batch.
    # Reconcile even a timeout. Never send an observed file a second time.
    for attempt in range(2):
        if not missing:
            break
        try:
            google.upload(folder, missing)
        except (OSError, SubprocessError):
            current = google.inventory(folder)
            if attempt and not missing.keys() <= current.keys():
                raise
        else:
            current = google.inventory(folder)
        missing = {name: data for name, data in missing.items() if name not in current}
    for rel in paths:
        path = inside(work / "files", rel)
        meta = current.get(remote_name(rel))
        require(meta, f"Upload incomplete {rel}. Resume to reconcile.")
        data = path.read_bytes()
        require(digest(data) == paths[rel], "Changed publication inputs")
        actor = path.stem.removesuffix("-post").removesuffix("-before")
        info = {**meta, "sha256": digest(data), "version": s["version"], "run": s["run"]}
        if actor in s["registry"]:
            phase = path.stem.removeprefix(actor + "-")
            info.update(
                actor=actor,
                promises=sorted(due(s, phase, actor))
                if phase in ("before", "post")
                else list(commitments(s, actor)),
            )
        elif s.get("practice") and path.stem in {"preflight", "results"}:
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
