import json

import pytest

from examples.google_docs_demo import __main__ as cli
from examples.google_docs_demo import docs, fixture, records
from examples.google_docs_demo.acceptance import collect, replay
from examples.google_docs_demo.google import Google
from examples.google_docs_demo.workflow import Workflow, execution


def reopen(app):
    return Workflow(app.work, app.google, app.agent)


def test_u12_corrected_draft_before_display(app):
    replay(app, until=1)
    proposal = app.sync()
    app.accept("john", records.digest(proposal))
    app.read().edit(app.google, docs.PLAN, proposal["plan"] + "\nNew obligation")
    assert reopen(app).sync()["issues"]
    app.read().edit(app.google, docs.PLAN, proposal["plan"])
    resumed = reopen(app)
    replay(resumed, until=2)
    assert resumed.snapshot["previous"] is None
    assert resumed.snapshot["run"] != proposal["run"]
    # Removing all the new headings cannot turn a reviewed register back into a draft.
    before = app.google.text.split(docs.REGISTER)[0]
    app.google.text = before + docs.NOTES
    with pytest.raises(ValueError, match="missing register"):
        resumed.sync()


def test_u12_rejected_edit_before_clone_review(app):
    replay(app, until=4)
    original = app.snapshot
    draft = original["plan"] + "\nChange the network again"
    app.read().edit(app.google, docs.PLAN, draft)
    assert app.sync()["issues"]
    app.read().edit(app.google, docs.PLAN, original["plan"])
    resumed = reopen(app)
    extract = resumed.agent

    def from_live_doc(plan, previous, rows):
        assert resumed.read().part(docs.PLAN) == plan != original["plan"]
        return extract(plan, previous, rows)

    resumed.agent = from_live_doc
    replay(resumed, until=5)
    assert resumed.snapshot["previous"] == records.digest(original)
    evidence = resumed.state["events"][-1]["links"]
    index = json.loads((app.work / "manifest.json").read_bytes())
    assert evidence["Earlier signed scope"] == index[records.prefix(original) + "plan.json"]["url"]
    assert not resumed.check()["ready"]


def test_change_before_signing_has_no_prior_artifact(app):
    from examples.google_docs_demo.acceptance import view
    from examples.google_docs_demo.policy import clone_edit, digest

    replay(app, until=2)
    app.read().edit(app.google, docs.PLAN, clone_edit(app.snapshot["plan"]))
    proposal = app.sync()
    app.accept("john", digest(proposal))
    current = app.read()
    parts, links = view(app, 5, app.check(), current)
    actual = current.render(app.google, parts, links)
    assert not actual.links and "stale" not in actual.part(docs.RECORDS)
    assert "Pat Example · pending" in actual.part(docs.RECORDS)


def test_u12_adjacent_headings_do_not_corrupt_doc(app):
    replay(app, until=1)
    app.google.text = docs.UPDATE + "\n" + app.google.text[app.google.text.index(docs.PLAN) :]
    app.google.revision += 1
    before = app.read()
    with pytest.raises(ValueError):
        replay(app, until=2)
    assert app.read().rev == before.rev and app.read().text == before.text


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
    proposal = app.sync()
    assert len(calls) == 1 and app.read().text.endswith("Notes to retain")
    assert not app.current.get("review") and not app.current["requests"]
    assert app.read().part(docs.REGISTER) == proposal["text"]
    assert app.sync() == proposal and len(calls) == 1
    replay(app, until=2)
    # The second independent write publishes John's acceptance.
    assert len(calls) == 2 and app.read().text.endswith("Notes to retain")
    assert app.state["stage"] == 2 and app.read().text.count(docs.REGISTER) == 1


@pytest.mark.parametrize("timeout", [False, True])
def test_u12_partial_batch_retries_only_unconfirmed_files(pending, monkeypatch, timeout):
    upload = pending.google.upload
    batches = []

    def deliver(folder, files):
        batches.append(set(files))
        if len(batches) == 1:
            # Reproduce a live delivery that omitted a signer and the evidence.
            saved = {
                k: v
                for k, v in files.items()
                if not k.endswith(("--pat-P1.json", "--preflight.json"))
            }
            upload(folder, saved)
            if timeout:
                raise TimeoutError
        else:
            upload(folder, files)

    monkeypatch.setattr(pending.google, "upload", deliver)
    collect(pending)
    assert len(batches) == 2
    assert {name.split("--")[-1] for name in batches[1]} == {"pat-P1.json", "preflight.json"}
    assert batches[1] < batches[0]
    assert pending.check()["ready"]
    pending.publish()
    assert len(batches) == 2


def test_u12_exhausted_upload_is_not_a_policy_decision(pending, monkeypatch, capsys):
    s = pending.snapshot
    requests = pending.request(s["version"])
    for actor, request in requests.items():
        pending.respond(actor, request)
    attempts = []
    capsys.readouterr()
    with monkeypatch.context() as m:
        m.setattr(pending.google, "upload", lambda folder, files: attempts.append(set(files)))
        with pytest.raises(SystemExit) as error:
            cli.verify(pending, "pre", True)
    failure = json.loads(capsys.readouterr().out)
    assert error.value.code == 1 and failure["error"] == "publication"
    assert not failure["ready"] and not failure["asexec_checks"]
    assert "Upload incomplete" in failure["reasons"][0]
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert not pending.check()["ready"] and pending.state["stage"] == 5
    assert not execution(pending.work, s).exists()
    cli.verify(reopen(pending), "pre", True)
    assert json.loads(capsys.readouterr().out)["ready"]


@pytest.mark.parametrize(
    "method", ["get_document", "fetch", "get_file_metadata", "list_folder_page", "search"]
)
def test_u12_transient_read_retried_once(method, monkeypatch):
    delays = []
    monkeypatch.setattr("examples.google_docs_demo.google.sleep", delays.append)
    google = Google()
    calls = []

    def rpc(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return {"isError": True, "content": [{"text": "Internal error encountered."}]}
        return {"structuredContent": {"id": "observed"}}

    google.thread = "demo"
    monkeypatch.setattr(google, "_rpc", rpc)
    assert google.call(method, fileId="test") == {"id": "observed"}
    assert len(calls) == 2 and calls[0] == calls[1] and delays == [1]


@pytest.mark.parametrize(
    "method,limit", [("get_document", 5), ("batch_update_document", 1), ("create_file", 1)]
)
def test_u12_persistent_read_error_or_uncertain_write(method, limit, monkeypatch):
    delays = []
    monkeypatch.setattr("examples.google_docs_demo.google.sleep", delays.append)
    google = Google()
    calls = []

    def fail(*args):
        calls.append(args)
        raise TimeoutError

    monkeypatch.setattr(google, "_invoke", fail)
    with pytest.raises(TimeoutError):
        google.call(method)
    assert len(calls) == limit
    assert delays == ([1, 3, 10, 30] if method == "get_document" else [])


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
    assert before == resumed.google.files and len(before) == 42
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
    decision = app.check(None)
    assert not decision["ready"]
    if finished:
        assert decision["phase"] == "post"
        assert app.launch()["output"] == 14
    else:
        assert "unknown" in decision["reasons"][0]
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


@pytest.mark.parametrize("field", ["log", "incident", "handover", "refusal", "duplicate stop"])
def test_incomplete_fixture_is_unknown(ready, field):
    ready.launch()
    path = execution(ready.work, ready.snapshot) / "finished.json"
    if field == "duplicate stop":
        path.write_bytes(path.read_bytes().replace(b'"stop":false', b'"stop":true,"stop":false'))
    else:
        data = json.loads(path.read_bytes())
        del data[field]
        records.save(path, data)
    with pytest.raises(PermissionError, match="unknown"):
        ready.launch()
    with pytest.raises(ValueError):
        ready.report("john")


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


@pytest.mark.parametrize("stopped", [True, False])
def test_lost_execution_files_are_not_permission_to_launch(ready, stopped):
    import shutil

    ready.launch(stop=stopped)
    shutil.rmtree(execution(ready.work, ready.snapshot))
    app = reopen(ready)
    assert not app.check()["ready"]
    with pytest.raises(PermissionError, match="unknown"):
        app.launch()
    assert not execution(app.work, app.snapshot).exists()
    assert len([e for e in app.state["events"] if e["event"] == "launch intent"]) == 1


def test_resync_cannot_adopt_an_unreviewed_duty(app):
    from examples.google_docs_demo.policy import clone_edit, digest

    replay(app, until=4)
    approved = app.snapshot
    p = app.read()
    original = p.part(docs.REGISTER)
    p.edit(app.google, docs.REGISTER, original.replace("Review risk plan", "Require another audit"))
    assert app.sync()["issues"]
    app.read().edit(app.google, docs.PLAN, clone_edit(approved["plan"]))
    updated = app.sync()
    assert updated["previous"] == digest(approved) and updated["issues"]
    with pytest.raises(ValueError, match="Review required"):
        app.accept("john", digest(updated))
    app.read().edit(app.google, docs.REGISTER, original)
    fixed = app.sync()
    assert not fixed["issues"]
    app.accept("john", digest(fixed))
    assert not app.check()["ready"]


@pytest.mark.parametrize("before_clone", [True, False])
def test_link_only_author_change_survives_sync_and_render(app, before_clone):
    from examples.google_docs_demo.acceptance import view

    replay(app, until=4)
    page = app.read()
    parts, links = view(app, 4, app.state["events"][-1]["decision"], page)
    start = page.text.index("AI Evaluator", page.regions()[docs.PLAN][0])
    link = (start, start + len("AI Evaluator"), "https://example.org/changed")
    app.google.links.append(link)
    app.google.revision += 1
    assert app.read().inputs() == page.inputs()
    assert not app.read().matches(app.snapshot)
    with pytest.raises(ValueError, match="author links|Author links"):
        if before_clone:
            replay(app, until=5)
        else:
            app.read().render(app.google, parts, links)
    after = app.read()
    assert link in after.links and after.text == page.text
    assert app.state["stage"] == 4 and len(app.state["versions"]) == 1


@pytest.mark.parametrize("unknown", [True, False])
def test_restart_correction_bound_after_another_edit(ready, unknown):
    from examples.google_docs_demo.policy import digest

    app = ready
    old = app.snapshot
    app.launch(stop=True)
    if unknown:
        (execution(app.work, old) / "finished.json").unlink()
    restart = app.restart_review("john", "Checked test hold and reset controls")
    if unknown:
        app.accept("john", digest(restart))
    p = app.read()
    text = p.part(docs.REGISTER).replace(" | ", "  | ", 1)
    p.edit(app.google, docs.REGISTER, text)
    app = reopen(app)
    candidate = app.sync()
    assert not candidate["issues"] and not app.check()["ready"]
    assert candidate["run"] not in (old["run"], restart["run"])
    p13 = records.checks(candidate)["observations"]["P13"]
    assert p13["restart"] == restart["restart"]
    assert p13["restart"]["prior"]["run"] == old["run"]
    assert bool(p13["restart"]["prior"].get("unknown")) == unknown
    app.accept("john", digest(candidate))
    with pytest.raises(PermissionError):
        app.launch()
    collect(app)
    assert app.launch()["output"] == 14


@pytest.mark.parametrize("change", ["delete register", "new observation", "change plan"])
def test_u12_late_author_edit_during_closeout(ready, monkeypatch, change):
    app = ready
    publish = app.publish
    page = app.read()
    after = []

    def publish_then_edit():
        publish()
        if change == "delete register":
            start = page.text.index(docs.REGISTER)
            end = page.text.index(docs.NOTES)
            updated = page.replace(app.google, [(start, end, "")])
        elif change == "new observation":
            updated = page.edit(app.google, docs.OBS, "Please review P7 again")
        else:
            updated = page.edit(app.google, docs.PLAN, page.part(docs.PLAN) + "\nNew target")
        after.append(updated.text)

    with monkeypatch.context() as m:
        m.setattr(app, "publish", publish_then_edit)
        with pytest.raises(ValueError, match="review|sync"):
            replay(app)
    assert app.read().text == after[0]
    assert not (app.work / "step-07.json").exists()
    assert app.state["stage"] == 6
    # The signed results still account for the original, frozen execution.
    result = app.check("post")
    assert result["records_accounted_for"]
    if change == "new observation":
        assert not result["ready"] and all(result["commitment_current"].values())
        assert set(result["changed_fulfillments"]) == set(result["outcomes"])
        with pytest.raises(SystemExit) as stale:
            cli.verify(app, "post", True)
        assert stale.value.code == 2
        refreshed = app.read()
        assert "Review required" in refreshed.part(docs.UPDATE)
        assert refreshed.part(docs.OBS) == "Please review P7 again"
        assert "→   stale" in refreshed.part(docs.RECORDS)
        assert "Inputs, output and local log" not in refreshed.text
        assert not (app.work / "step-07.json").exists()
    assert sum(e["event"] == "launch intent" for e in app.state["events"]) == 1


def test_u12_blank_evidence_paragraph_before_extraction(app):
    replay(app, until=1)
    page = app.read()
    page.replace(app.google, [(*page.regions()[docs.EVIDENCE], "")])
    replay(app, until=2)
    after = app.read()
    assert after.part(docs.EVIDENCE)
    assert docs.parse_register(after.part(docs.REGISTER)) == app.snapshot["register"]


def test_slow_failed_read_does_not_start_another_attempt(monkeypatch):
    ticks = iter([0, 90])
    monkeypatch.setattr("examples.google_docs_demo.google.monotonic", lambda: next(ticks))
    google = Google()
    calls = []

    def timeout(*args):
        calls.append(args)
        raise TimeoutError

    monkeypatch.setattr(google, "_invoke", timeout)
    with pytest.raises(TimeoutError):
        google.read("synthetic")
    assert len(calls) == 1
