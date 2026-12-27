"""Fixed local computation, no interpreter for plan text and no network or subprocess."""

import json
from datetime import UTC, datetime

INPUT = [3, 1, 4, 1, 5]


def configuration():
    """Use the same concrete inputs for plan review, signature and launch."""
    return dict(
        fixture="integer sum v1",
        input=list(INPUT),
        fixture_permissions="local file I/O only by construction, no OS sandbox",
    )


def now():
    return datetime.now(UTC).isoformat()


def execute(directory, intent, stop):
    from .records import save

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
