"""Verify fictional outcomes separately from live promises."""

import pytest

from examples import simulated_closeout as sim
from examples.google_docs_demo import policy, records
from examples.google_docs_demo.__main__ import request, sign
from examples.google_docs_demo.google import DOC


def test_simulation(app, monkeypatch):
    app.google.text = "Ari and Jo archive the log after the run."
    monkeypatch.setattr(
        app.google, "private", lambda k: dict(id=k, url="https://example.org/" + k, mime_type=DOC)
    )
    app.initialize(existing=True, destination="source")
    app.agent = lambda *args, **kwargs: dict(
        promises=[
            dict(
                id="P1",
                clauses=["L1"],
                commitment="Archive the log",
                actors=["Ari", "Jo"],
                applies="After run",
                evidence="Archive entry",
            )
        ],
        contact="live",
        issues=[],
        summary="Archive",
        affected=[],
        covered_edits=[],
    )
    s = app.sync(commitments=True)
    request(app, policy.digest(s))
    monkeypatch.setattr("builtins.input", lambda *args: "approve")
    for name in s["signers"]:
        sign(app, name, "pre", "P1")
    app.publish()
    sim.check_scope(app)
    with pytest.raises(ValueError):
        sim.make_report(s, {}, "plan")
    examples = {"P1": "Log archived as mock entry 12."}
    monkeypatch.setattr(sim, "read_page", lambda *args, **kwargs: None)
    prepared = sim.simulate(app, "prepare", examples)
    report = prepared["report"]
    assert prepared["signers"] == {"P1": ["Ari", "Jo"]}
    assert report["simulation"] and not report["executed"]
    root = app.work / "files"
    path = records.inside(root, records.prefix(s) + sim.REPORT)
    with pytest.raises(ValueError):
        sim.simulate(app, "sign", {"P1": "Changed report"}, prepared["review"])
    assert not path.exists()
    result = sim.simulate(app, "sign", examples, prepared["review"])
    assert result["signatures"] == 2 and not result["ready"]
    assert sim.simulate(app, "sign", examples, prepared["review"]) == result
    paths = {k: records.inside(root, k) for k in result["files"]}
    previous = set(app.google.files)
    assert sim.simulate(app, "sign", examples, prepared["review"], publish=True) == result
    assert len(set(app.google.files) - previous) == 1
    links = sim.remote(app, paths)
    assert len(links) == 3 and len(set(links.values())) == 1
    assert not sim.check_scope(app)["ready"]
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError):
        sim.verify_pair(root, s, *next(sim.pairs(s, report)))
    with pytest.raises(ValueError):
        sim.remote(app, paths)
