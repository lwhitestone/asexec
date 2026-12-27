"""Private, ordered replay of workflow interactions. Never used for authorization."""

import inspect
import json
import os
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import wraps

_active = ContextVar("risk_plan_call", default=None)


def _binary(value):
    # A supplied artifact can be malformed JSON. Keep its original bytes.
    if isinstance(value, bytes):
        return {"bytes_hex": value.hex()}
    raise TypeError(f"Unsupported history value {type(value).__name__}")


def append(work, event, **data):
    """The CLI holds the workspace lock. Reject redirects and incomplete tails."""
    if work.stat().st_mode & 0o077:
        raise ValueError("History requires a private workspace")
    path = work / "history.jsonl"
    line = (
        json.dumps(
            dict(at=datetime.now(UTC).isoformat(), event=event, **data),
            ensure_ascii=False,
            allow_nan=False,
            default=_binary,
        ).encode()
        + b"\n"
    )
    flags = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
    with os.fdopen(os.open(path, flags, 0o600), "a+b") as stream:
        stat = os.fstat(stream.fileno())
        if stat.st_mode & 0o077 or stat.st_nlink != 1:
            raise ValueError("Unsafe history file")
        if stat.st_size:
            stream.seek(-1, os.SEEK_END)
            if stream.read(1) != b"\n":
                raise ValueError("Incomplete history entry. Preserve the file for recovery.")
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())


def note(event, **data):
    current = _active.get()
    if current:
        app, call, selected = current
        versions = app.state.get("versions", [])
        if selected is None:
            snap = app.snapshot if versions else {}
        else:
            snap = next(
                (v["snapshot"] for v in versions if v["snapshot"]["run"] == selected),
                {"run": selected},
            )
        append(app.work, event, call=call, run=snap.get("run"), version=snap.get("version"), **data)


def operation(fn):
    """Record public calls and returns, including failed and interrupted attempts."""
    signature = inspect.signature(fn)

    @wraps(fn)
    def recorded(app, *args, **kwargs):
        bound = signature.bind(app, *args, **kwargs)
        bound.apply_defaults()
        inputs = dict(list(bound.arguments.items())[1:])
        parent = _active.get()
        selected = inputs.get("run") or inputs.get("options", {}).get("run_id")
        if selected is None and parent and parent[0] is app:
            selected = parent[2]
        token = _active.set((app, uuid.uuid4().hex, selected))
        try:
            note(
                "start", operation=fn.__name__, parent=parent[1] if parent else None, inputs=inputs
            )
            try:
                result = fn(app, *args, **kwargs)
            except BaseException as exc:
                # Provider exceptions can carry credentials or raw subprocess output.
                note("error", operation=fn.__name__, error=type(exc).__name__)
                raise
            note("finish", operation=fn.__name__, result=getattr(result, "raw", result))
            return result
        finally:
            _active.reset(token)

    return recorded


def answer(prompt):
    note("prompt", text=prompt)
    value = input(prompt)
    note("answer", text=value)
    return value


def replay(work, number=None):
    """Only read the journal. Never call a provider, load keys or repeat a side effect."""
    path = work / "history.jsonl"
    if (
        work.stat().st_mode & 0o077
        or not path.is_file()
        or path.is_symlink()
        or path.stat().st_nlink != 1
        or path.stat().st_mode & 0o077
    ):
        raise ValueError("Missing or unsafe private history")
    with path.open("rb") as stream:
        for index, line in enumerate(stream, 1):
            if not line.endswith(b"\n"):
                raise ValueError(f"Incomplete history entry {index}")
            item = json.loads(line)
            if number == index:
                return dict(number=index, **item)
            if number is None:
                result = item.get("result")
                fields = {
                    k: item[k]
                    for k in (
                        "at",
                        "event",
                        "operation",
                        "call",
                        "parent",
                        "version",
                        "run",
                        "error",
                        "step",
                    )
                    if item.get(k)
                }
                if isinstance(result, dict):
                    fields.update(
                        {
                            k: result[k]
                            for k in (
                                "ready",
                                "reasons",
                                "records_accounted_for",
                                "promises_fulfilled",
                            )
                            if k in result
                        }
                    )
                if item.get("operation") == "command" and "inputs" in item:
                    fields["command"] = item["inputs"]["options"]["operation"]
                if "detail" in item:
                    for key in ("event", "phase", "promise"):
                        if key in item["detail"]:
                            fields["action" if key == "event" else key] = item["detail"][key]
                if item["event"] == "signed":
                    fields.update(
                        {
                            k: item[k]
                            for k in ("actor", "path", "phase", "promise", "signed_at")
                            if k in item
                        }
                    )
                for k in ("actor", "phase", "approve"):
                    if k in item.get("inputs", {}):
                        fields[k] = item["inputs"][k]
                print(json.dumps(dict(number=index, **fields), ensure_ascii=False))
    if number is not None:
        raise ValueError("Unknown history entry")
