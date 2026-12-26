"""Fixed local computation, no interpreter for plan text and no network or subprocess."""

import json
from datetime import UTC, datetime

from .records import save

INPUT = [3, 1, 4, 1, 5]


def now():
    return datetime.now(UTC).isoformat()


def execute(directory, intent, stop):
    save(directory / "started.json", dict(run=intent["run"], start=now()), immutable=True)
    numbers = json.loads((directory / "input.json").read_bytes())
    log = ["Read synthetic integers"]
    if stop:
        log.append("Controlled stop before sum")
    else:
        save(directory / "output.json", sum(numbers), immutable=True)
        log.append("Summed and wrote result")
    save(
        directory / "finished.json",
        dict(
            end=now(),
            run=intent["run"],
            log=log,
            stop=stop,
            incident="no incident",
            refusal="not triggered",
            handover="not triggered",
        ),
        immutable=True,
    )
