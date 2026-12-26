import json

import pytest

from examples.google_docs_demo import docs, fixture, records
from examples.google_docs_demo.acceptance import collect, replay
from examples.google_docs_demo.workflow import Workflow, execution


def reopen(app):
    return Workflow(app.work, app.google, app.agent)


def test_u12_revision_and_uncertain_batch(app, monkeypatch):
    replay(app, until=1)
    old = app.read()
    app.google.text += "\nNotes to retain"
    app.google.revision += 1
    with pytest.raises(ValueError, match="revision"):
        old.edit(app.google, docs.PLAN, "wrong")
    batch = app.google.batch
    calls = []

    def timed_out(*args):
        calls.append(1)
        batch(*args)
        raise TimeoutError

    monkeypatch.setattr(app.google, "batch", timed_out)
    replay(app, until=2)
    assert len(calls) == 1 and app.read().text.endswith("Notes to retain")
    assert app.state["stage"] == 2 and app.read().text.count(docs.REGISTER) == 1


@pytest.mark.parametrize("fault", ["sign", "upload"])
def test_u12_partial_delivery(pending, monkeypatch, fault):
    app = pending
    original = records.sign
    upload = app.google.upload

    def pause_sign(work, s, actor, **kwargs):
        original(work, s, actor, **kwargs)
        if actor == "alex":
            raise KeyboardInterrupt

    def pause_upload(folder, files):
        upload(folder, dict(list(files.items())[:3]))
        raise TimeoutError

    with monkeypatch.context() as m:
        if fault == "sign":
            m.setattr(records, "sign", pause_sign)
        else:
            m.setattr(app.google, "upload", pause_upload)
        with pytest.raises((KeyboardInterrupt, TimeoutError)):
            collect(app)
    assert not app.check()["ready"]
    resumed = reopen(app)
    replay(resumed, until=6)
    before = dict(resumed.google.files)
    collect(resumed)
    assert before == resumed.google.files and len(before) == 18
    assert resumed.check()["ready"]


@pytest.mark.parametrize("finished", [False, True])
def test_u12_crash_at_launch(ready, monkeypatch, finished):
    app = ready
    execute = fixture.execute
    calls = []

    def crash(directory, intent, stop):
        calls.append(intent)
        if finished:
            execute(directory, intent, stop)
        else:
            records.save(directory / "started.json", {"start": fixture.now(), "run": intent["run"]})
        raise KeyboardInterrupt

    monkeypatch.setattr(fixture, "execute", crash)
    with pytest.raises(KeyboardInterrupt):
        app.launch()
    app = reopen(app)
    directory = execution(app.work, app.snapshot)
    assert (directory / "intent.json").exists()
    if finished:
        assert app.launch()["output"] == 14
    else:
        with pytest.raises(PermissionError, match="unknown"):
            app.launch()
        with pytest.raises(ValueError):
            app.report("john")
        assert not (directory / "output.json").exists()
    assert len(calls) == 1 and not app.check()["ready"]


def test_u12_resume_and_frozen_setup(ready):
    app = ready
    result = app.launch()
    page = app.read()
    frozen = app.snapshot
    run = frozen["run"]
    page.edit(app.google, docs.PLAN, frozen["plan"] + "\nProposed new scope after launch")
    assert app.sync()["run"] != run
    app.report("john", run=run)
    for actor in frozen["registry"]:
        app.fulfill(actor, run=run)
    app.publish(run=run)
    assert app.check("post", run=run)["records_accounted_for"]
    assert not app.check("post")["records_accounted_for"]
    assert result["snapshot"] == records.digest(frozen)
    assert len(json.loads(app.file.read_bytes())["versions"]) == 3


@pytest.mark.parametrize("field", ["log", "incident", "handover", "refusal"])
def test_incomplete_fixture_is_unknown(ready, field):
    ready.launch()
    result = execution(ready.work, ready.snapshot) / "finished.json"
    data = json.loads(result.read_bytes())
    del data[field]
    records.save(result, data)
    with pytest.raises(ValueError):
        ready.report("john")
    with pytest.raises(PermissionError):
        ready.launch()


def test_sync_does_not_clear_stop(ready):
    ready.launch(stop=True)
    p = ready.read()
    p.edit(ready.google, docs.REGISTER, p.part(docs.REGISTER).replace("Review", "Inspect"))
    with pytest.raises(ValueError, match="stop"):
        ready.sync()
    with pytest.raises(PermissionError):
        ready.launch()


def test_draft_sync_idempotent_and_version(app):
    from examples.google_docs_demo.policy import CLONE, clone_edit

    replay(app, until=1)
    p = app.read()
    p.edit(app.google, docs.PLAN, clone_edit(p.part(docs.PLAN)))
    s = app.sync()
    assert s["version"] == CLONE and s == app.sync()
