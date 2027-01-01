"""Single-register stores. Remote records contain authenticated ciphertext only."""

import base64
import gzip
import hashlib
import json
import lzma
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from nacl.secret import SecretBox
from nacl.utils import random

from examples.google_docs_demo import records
from examples.google_docs_demo.policy import require


class Conflict(RuntimeError):
    """A different writer committed first. Never retry an edit on a different version."""


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("Invalid storage identifier")
    return value


def secret(path):
    path = Path(path)
    if path.is_symlink() or path.stat().st_mode & 0o077:
        raise PermissionError("Use a private credential file.")
    value = path.read_text().strip()
    if not value:
        raise ValueError("Empty credential file.")
    return value


class SQLite:
    def __init__(self, root):
        self.path = root / "register.sqlite"
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS head (id INTEGER PRIMARY KEY CHECK(id=1),"
                " version INTEGER NOT NULL, payload BLOB NOT NULL)"
            )

    def read(self):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT version,payload FROM head WHERE id=1").fetchone() or (
                None,
                None,
            )

    def write(self, version, raw):
        with closing(sqlite3.connect(self.path)) as db, db:
            if version is None:
                cursor = db.execute("INSERT OR IGNORE INTO head VALUES(1,1,?)", (raw,))
            else:
                cursor = db.execute(
                    "UPDATE head SET version=version+1,payload=? WHERE id=1 AND version=?",
                    (raw, version),
                )
            if cursor.rowcount != 1:
                raise Conflict("Register changed. Reload before editing.")


class Site:
    def __init__(self, config):
        from .bridge import Relay

        self.name = identifier(config["database"])
        secret(config["machine"])
        self.relay = Relay(config["site"], secret(config["access"]), config["machine"])

    def read(self):
        result = self.relay.call(storage=self.name)
        return result["version"], result["value"]

    def write(self, version, value):
        result = self.relay.call(storage=self.name, expected=version, value=value)
        if result.get("saved") is not True:
            raise Conflict("Site register changed. Reload before editing.")


class Anthropic:
    """A private, unmounted Managed Agents memory. One conditional update per commit."""

    def __init__(self, config):
        import httpx

        self.config = config
        self.client = httpx.Client(
            base_url="https://api.anthropic.com/v1/memory_stores/",
            headers={
                "x-api-key": secret(config["access"]),
                "anthropic-version": "2026-10-21",
                "anthropic-beta": "agent-memory-2026-07-22",
            },
            timeout=30,
            trust_env=False,
        )

    def call(self, path, data=None):
        response = self.client.request(
            "GET" if data is None else "POST",
            path or "https://api.anthropic.com/v1/memory_stores",
            json=data,
        )
        if response.status_code in (409, 412):
            raise Conflict("Anthropic register changed. Reload before editing.")
        response.raise_for_status()
        return response.json()

    def path(self):
        return identifier(self.config["store"]) + "/memories/" + identifier(self.config["memory"])

    def read(self):
        obj = self.call(self.path())
        version, content = obj["content_sha256"], obj["content"]
        if hashlib.sha256(content.encode()).hexdigest() != version:
            raise ValueError("Unexpected memory digest")
        return version, content

    def write(self, version, value):
        if version is None:
            store = self.call(
                "",
                {
                    "name": "AsExec " + self.config["database"],
                    "description": "Private encrypted register. Do not mount in agent sessions.",
                },
            )
            self.config["store"] = identifier(store["id"])
            result = self.call(
                store["id"] + "/memories", {"path": "/register.txt", "content": value}
            )
            self.config["memory"] = identifier(result["id"])
        else:
            result = self.call(
                self.path(),
                {
                    "content": value,
                    "precondition": {"type": "content_sha256", "content_sha256": version},
                },
            )
        if result["content_sha256"] != hashlib.sha256(value.encode()).hexdigest():
            raise ValueError("Memory commit not confirmed")


class Encrypted:
    """Each register has its own local key, independent of all participant signing keys."""

    def __init__(self, backend, key):
        self.backend = backend
        self.box = SecretBox(key)

    def read(self):
        version, data = self.backend.read()
        if version is None and data is None:
            return None, None
        compressed = self.box.decrypt(base64.b64decode(data, validate=True))
        return version, gzip.decompress(compressed)

    def write(self, version, raw):
        content = base64.b64encode(self.box.encrypt(gzip.compress(raw, compresslevel=3))).decode()
        require(len(content) <= 1_800_000, "Remote register exceeds the single-record limit.")
        self.backend.write(version, content)


def connect(root, config):
    # "claude" is live SQLite plus encrypted checkpoints kept by a signed-in Claude Code session.
    if config["provider"] in ("sqlite", "claude"):
        return SQLite(root)
    backend = {"openai": Site, "anthropic": Anthropic}[config["provider"]](config)
    return Encrypted(backend, bytes.fromhex(secret(root / "storage.key")))


def initialize(root, config, raw):
    path = root / "storage.json"
    require(not path.exists(), "A register is already configured.")
    if config["provider"] != "sqlite":
        config["database"] = random(16).hex()
        key = root / "storage.key"
        if not key.exists():
            records.save(key, random(SecretBox.KEY_SIZE).hex().encode())
    store = connect(root, config)
    store.write(None, raw)
    records.save(path, config)
    if store.read()[1] != raw:
        raise ValueError("Storage readback mismatch")


# An Artifact database document is capped at 256 KiB, including its other fields.
CHECKPOINT_LIMIT = 250_000
CHECKPOINT_FORMAT = "asexec-checkpoint-v1"


def checkpoint(root, config):
    """Return the register as one encrypted document. It is safe to store remotely."""
    require(config["provider"] == "claude", "Checkpoints need a Claude subscription workspace.")
    raw = SQLite(root).read()[1]
    require(raw is not None, "Missing team register.")
    box = SecretBox(bytes.fromhex(secret(root / "storage.key")))
    # History repeats whole promises. LZMA finds that, gzip's 32 KB window does not.
    value = base64.b64encode(box.encrypt(lzma.compress(raw))).decode()
    require(
        len(value) <= CHECKPOINT_LIMIT,
        "The register is too large for one Artifact document. Nothing was exported.",
    )
    return dict(
        format=CHECKPOINT_FORMAT,
        database=config["database"],
        revision=json.loads(raw)["revision"],
        value=value,
    )


def open_checkpoint(document, key):
    """Decrypt a document read back from the Artifact. Any damage is an error."""
    if isinstance(document, dict) and "data" in document:
        document = document["data"]  # the file saved by the Artifact database tool
    require(
        isinstance(document, dict)
        and document.get("format") == CHECKPOINT_FORMAT
        and isinstance(document.get("value"), str),
        "This file is not an AsExec checkpoint.",
    )
    data = base64.b64decode(document["value"], validate=True)
    data = SecretBox(bytes.fromhex(secret(key))).decrypt(data)
    # Older checkpoints used gzip.
    raw = (gzip if data[:2] == b"\x1f\x8b" else lzma).decompress(data)
    require(
        json.loads(raw)["revision"] == document.get("revision"), "Checkpoint revision mismatch."
    )
    return raw


def restore(root, document, key):
    """Recreate a register in a fresh workspace from a checkpoint and its separate key."""
    raw = open_checkpoint(document, key)
    document = document.get("data", document)
    records.save(root / "storage.key", secret(key).encode())
    config = dict(provider="claude", database=identifier(document["database"]))
    store = SQLite(root)
    store.write(None, raw)
    records.save(root / "storage.json", config)
    require(store.read()[1] == raw, "Storage readback mismatch")
