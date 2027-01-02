"""Edits in the Doc and individual signer handoffs, with real AsExec and offline I/O."""

import json

import pytest

from asexec import manifest
from examples.google_docs_demo import __main__ as cli
from examples.google_docs_demo import docs, policy, records
from examples.google_docs_demo.acceptance import replay
from examples.google_docs_demo.workflow import Workflow, execution


def reviewed_agent(app, changed):
    # A deterministic response for a change backed by an existing rule.
    original = app.agent

    def agent(*args):
        return dict(original(*args), covered_edits=changed)

    app.agent = agent


def edit(app, rows):
    app.read().edit(app.google, docs.REGISTER, docs.register(rows))
    assert not app.check()["ready"]
    return app.sync()


def test_version_repair_keeps_approvals_and_notes(ready):
    app = ready
    s = app.snapshot
    assert "Experiment version:" not in app.read().part(docs.PLAN)
    page = app.read()
    start = page.text.index(docs.badge(s))
    end = len(page.text)
    page.replace(
        app.google,
        [
            (start, start + len(docs.badge(s)), "Approval version wrong"),
            (end, end, "\nResearcher's personal note 🧪"),
        ],
    )
    assert app.sync() == s and app.check()["ready"]
    page = app.read()
    assert docs.badge(s) in page.part(docs.UPDATE) and "version wrong" not in page.text
    assert page.text.endswith("personal note 🧪")
    assert app.sync()["run"] == s["run"] and app.read().rev == page.rev


@pytest.mark.parametrize("pid", policy.TOPICS)
def test_delete_and_restore_requires_new_reviews(ready, pid):
    app = ready
    old = app.snapshot
    old_requests = app.current["requests"]
    deleted = edit(app, [r for r in old["register"] if r["id"] != pid])
    page = app.read()
    with pytest.raises(ValueError, match="Unreviewed"):
        app.request(deleted["version"])
    assert deleted["diff"] and deleted["previous"] and "Review required" in page.part(docs.UPDATE)
    assert deleted["number"] == 3 and deleted["content"] != old["content"]
    assert f"Restore missing required promises {pid}" in page.part(docs.RECORDS)
    assert not any(r["id"] == pid for r in docs.parse_register(page.part(docs.REGISTER)))
    with pytest.raises(ValueError, match="Review required"):
        app.accept("john", policy.digest(deleted))
    with pytest.raises(PermissionError):
        app.launch()
    restored = edit(app, old["register"])
    assert restored["number"] == 4 and restored["content"] == old["content"]
    assert restored["run"] != old["run"] and not app.check()["ready"]
    assert app.sync() == restored
    app.accept("john", policy.digest(restored))
    new_requests = app.request(restored["version"])
    assert all(new_requests[a] != old_requests[a] for a in old_requests)
    with pytest.raises(ValueError, match="stale"):
        app.respond("sam", old_requests["sam"])


@pytest.mark.parametrize("bad", ["\nOne more duty", "\nP9  C7  |  Remove backup", "\n\n"])
def test_incomplete_author_edit_is_preserved(ready, bad):
    page = ready.read()
    edited = page.part(docs.REGISTER) + bad
    page.edit(ready.google, docs.REGISTER, edited)
    s = ready.sync()
    assert s["issues"] and not ready.check()["ready"]
    assert ready.read().part(docs.REGISTER) == edited
    assert "Review required" in ready.read().part(docs.UPDATE)


def test_short_cli_id_in_signer_cell_requires_full_name(ready):
    page = ready.read()
    edited = page.part(docs.REGISTER).replace("Alex Sample", "alex", 1)
    page.edit(ready.google, docs.REGISTER, edited)
    proposed = ready.sync()
    assert "full signer name Alex Sample" in str(proposed["issues"])
    assert ready.read().part(docs.REGISTER) == edited
    assert not ready.check()["ready"] and not ready.current["requests"]


def test_sync_preserves_unresolved_role_review(ready):
    rows = docs.parse_register(ready.snapshot["text"])
    duty = next(r for r in rows if r["id"] == "P9")
    duty["commitment"] = (
        "Chris and Sam both accept stop authority. Require explicit handovers "
        "or pause if coverage lapses."
    )
    original = ready.agent
    issue = "P9 needs explicit acceptance of the run owner and backup duties."
    ready.agent = lambda *args: dict(original(*args), issues=[issue])
    proposal = edit(ready, rows)
    assert issue in ready.read().part(docs.RECORDS)
    assert duty["commitment"] in ready.read().part(docs.REGISTER)

    # Merely retrying the identical proposal cannot replace the previous review.
    ready.agent = original
    reviewed_agent(ready, ["P9"])
    assert ready.sync() == proposal
    with pytest.raises(ValueError, match="Review required"):
        ready.accept("john", policy.digest(proposal))
    with pytest.raises(PermissionError):
        ready.launch()
    assert not execution(ready.work, proposal).exists()


def test_change_recheck_and_new_check_signed_by_both(ready):
    app = ready
    old = app.snapshot
    _, fixed = policy.task(old["plan"])
    assert fixed["stop_coverage"] == records.checks(old)["observations"]["P9"]
    assert "stop_coverage" not in policy.task("A new plan", people=["Chris"])[1]
    reviewed_agent(app, ["P9", "P14"])
    rows = docs.parse_register(old["text"])
    next(r for r in rows if r["id"] == "P9")["commitment"] = (
        "Chris accepts responsibility as run owner and Sam accepts backup duty. "
        "Both have stop authority. Require explicit handovers or pause if coverage lapses."
    )
    inventory = next(r for r in rows if r["id"] == "P6")
    rows.append(
        dict(
            inventory,
            id="P14",
            actors=["alex", "jane"],
            commitment="Check the inventory together for synthetic identities.",
        )
    )
    changed = edit(app, rows)
    assert changed["content"] != old["content"] and changed["setup"] == old["setup"]
    assert changed["version"] == "evaluator-clone-v3" and not changed["issues"]
    assert changed["previous"] == policy.digest(old)
    assert docs.badge(changed) in app.read().part(docs.UPDATE)
    with pytest.raises(ValueError):
        app.accept("john", policy.digest(old))
    app.accept("john", policy.digest(changed))
    requests = app.request(changed["version"])
    for actor, req in requests.items():
        if actor != "jane":
            app.respond(actor, req)
    app.publish()
    before = app.check()
    assert not before["ready"] and "Jane Doe" in str(before["reasons"])
    packet = app.review("jane")
    assert "P14" in packet["declaration"]
    assert packet["evidence"]["observations"]["P14"]["source"] == "P6"
    app.respond("jane", requests["jane"], reviewed=packet["review"])
    app.publish()
    assert app.check()["ready"]
    app.launch()
    app.report("john")
    for actor in policy.ROLES:
        if actor != "alex":
            app.fulfill(actor)
    app.publish()
    assert app.check("post")["outcomes"]["P14"] == "not verified"
    app.fulfill("alex")
    app.publish()
    close = app.check("post")
    assert close["promises_fulfilled"] and close["outcomes"]["P14"] == "fulfilled"
    for actor in ["jane", "alex"]:
        path = app.work / "files" / records.prefix(changed) / f"{actor}-P14-post.json"
        assert manifest.read_body(manifest.load(str(path)))[1]["declaration"]["P14"] == "fulfilled"


@pytest.mark.parametrize("field", ["evidence", "actors", "applies", "clauses"])
def test_unsupported_new_duty_cannot_be_approved_by_agent(ready, field):
    reviewed_agent(ready, ["P15"])
    rows = ready.snapshot["register"]
    extra = dict(next(r for r in rows if r["id"] == "P5"), id="P15")
    extra[field] = dict(
        evidence="External audit", actors=["jane"], applies="Never", clauses=["C7"]
    )[field]
    s = edit(ready, [*rows, extra])
    assert s["issues"] and "P15" in ready.read().part(docs.RECORDS)
    with pytest.raises(ValueError):
        ready.accept("john", policy.digest(s))


def test_edit_between_review_and_signature(pending):
    app = pending
    s = app.snapshot
    req = app.request(s["version"])["jane"]
    packet = app.review("jane")
    assert packet["declaration"]["P2"] == "reviewed not applicable"
    assert packet["request"] == req
    page = app.read()
    page.edit(app.google, docs.PLAN, s["plan"] + "\nRequire an extra audit")
    with pytest.raises(ValueError, match="Material Doc change"):
        app.respond("jane", req, reviewed=packet["review"])
    assert not (app.work / "files" / records.prefix(s) / "jane-P3.json").exists()
    app.read().edit(app.google, docs.PLAN, s["plan"])
    path = app.work / "files" / records.prefix(s) / "preflight.json"
    data = json.loads(path.read_bytes())
    data["results"]["P7"] = "fail"
    records.save(path, data)
    with pytest.raises(ValueError, match="changed signing inputs"):
        app.respond("jane", req, reviewed=packet["review"])
    assert not (path.parent / "jane-P3.json").exists()


def test_signer_cannot_confirm_superseded_observations(ready):
    app = ready
    app.launch()
    app.report("john")
    packet = app.review("john", "post")
    app.read().edit(app.google, docs.OBS, "Review a proposed exception")
    with pytest.raises(ValueError, match="changed observations"):
        app.fulfill("john", reviewed=packet["review"])
    assert not list((app.work / "files").glob("*/*-post.json"))


def test_observation_link_belongs_to_the_result_only(ready):
    app = ready
    app.launch()
    page = app.read().edit(app.google, docs.OBS, "Read the inspection record.")
    pos = page.regions()[docs.OBS][0] + len("Read the ")
    app.google.links = [(pos, pos + 17, "https://example.org/first")]
    original = app.read().observations()
    app.report("john", exceptions={}, reviewed=original)
    packet = app.review("john", "post")
    assert packet["evidence"]["observation_links"] == original["observation_links"]
    app.google.links = [(pos, pos + 17, "https://example.org/second")]
    assert app.read().matches(app.snapshot)
    with pytest.raises(ValueError, match="changed observations"):
        app.fulfill("john", reviewed=packet["review"])


def test_cli_damaged_key_warns_without_a_private_path(pending, monkeypatch, capsys):
    import sys
    from contextlib import nullcontext

    pending.request(pending.snapshot["version"])
    (pending.work / "keys" / "alex.key").write_bytes(b"{")
    monkeypatch.setattr(cli, "Google", lambda: nullcontext(pending.google))
    monkeypatch.setattr(
        sys, "argv", ["demo", "sign", "--work", str(pending.work), "--actor", "alex"]
    )
    monkeypatch.setattr("builtins.input", lambda _: "approve")
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    message = capsys.readouterr().err
    assert stopped.value.code == 2 and "key" in message and str(pending.work) not in message
    assert not list((pending.work / "files" / records.prefix(pending.snapshot)).glob("alex-*.json"))


def test_each_actor_sees_own_request_and_can_cancel_or_decline(app, monkeypatch, capsys):
    replay(app, until=3)
    capsys.readouterr()
    for actor, expected in [("pat", {"P1"}), ("taylor", {"P1", "P4"}), ("sam", {"P9"})]:
        reopened = Workflow(app.work, app.google, app.agent)
        packet = reopened.review(actor)
        assert {r["id"] for r in packet["duties"]} == set(packet["declaration"]) == expected
        assert packet["request"]["key"] == app.state["registry"][actor]["key"]
    with pytest.raises(ValueError, match="Unregistered"):
        app.review("external")
    monkeypatch.setattr("builtins.input", lambda _: "")
    cli.sign(app, "pat", "pre")
    assert "Cancelled" in capsys.readouterr().out
    assert not (app.work / "files" / records.prefix(app.snapshot) / "pat-P1.json").exists()
    monkeypatch.setattr("builtins.input", lambda _: "decline")
    cli.sign(app, "taylor", "pre")
    assert "conditional on P2" in capsys.readouterr().out
    app.publish()
    result = app.check()
    assert result["statuses"]["taylor"] == "rejected"
    assert result["asexec_checks"]["taylor"]["ok"] and not result["ready"]
    assert not execution(app.work, app.snapshot).exists()


def test_actor_handler_loads_only_its_own_private_key(pending, monkeypatch):
    from argparse import Namespace
    from pathlib import Path

    from asexec import keys

    opened = []
    load = keys.load_signing_key

    def trace(path):
        opened.append(Path(path).stem)
        return load(path)

    monkeypatch.setattr(keys, "load_signing_key", trace)
    monkeypatch.setattr("builtins.input", lambda _: "approve")
    pending.request(pending.snapshot["version"])
    for actor in policy.ROLES:
        assert not opened
        args = Namespace(operation="sign", actor=actor, phase="pre", accept=None, update=True)
        if actor == next(reversed(policy.ROLES)):
            cli.operate(pending, args)
        else:
            with pytest.raises(SystemExit) as paused:
                cli.operate(pending, args)
            assert paused.value.code == 2
        assert opened == [actor]
        opened.clear()
    assert pending.check()["ready"] and not opened


def test_verify_follows_execution_even_before_results_are_signed(ready, monkeypatch, capsys):
    import sys
    from contextlib import nullcontext

    monkeypatch.setattr(cli, "Google", lambda: nullcontext(ready.google))

    def verify(*args, success=False):
        capsys.readouterr()
        monkeypatch.setattr(sys, "argv", ["demo", "verify", "--work", str(ready.work), *args])
        if success:
            cli.main()
        else:
            with pytest.raises(SystemExit) as error:
                cli.main()
            assert error.value.code == 2
        result = json.loads(capsys.readouterr().out)
        assert result["ready"] is success
        return result

    assert verify(success=True)["phase"] == "pre"
    ready.launch()
    pending = verify()
    assert pending["phase"] == "post" and not pending["records_accounted_for"]
    replay(ready)
    final = ready.read()
    result = verify(success=True)
    assert result["phase"] == "post" and result["records_accounted_for"]
    assert verify("--phase", "pre")["phase"] == "pre"
    assert "Unknown execution" in verify("--run-id", "missing")["reasons"]
    assert ready.read().rev == final.rev
    cli.verify(ready, None, True)
    refreshed, _ = json.JSONDecoder().raw_decode(capsys.readouterr().out)
    assert refreshed["phase"] == "post" and refreshed["records_accounted_for"]


def test_wrong_phase_update_cannot_rewind_doc(ready):
    before = ready.read()
    with pytest.raises(ValueError, match="completed execution"):
        cli.verify(ready, "post", True)
    assert ready.read().rev == before.rev
    ready.launch()
    with pytest.raises(ValueError, match="submit a report"):
        cli.verify(ready, "post", True)
    replay(ready)
    final = ready.read()
    with pytest.raises(ValueError, match="Execution already attempted"):
        cli.verify(ready, "pre", True)
    assert ready.read().rev == final.rev and ready.check("post")["records_accounted_for"]


def test_requested_again_does_not_erase_signed_decisions(ready):
    app = ready
    page = app.read()
    cli.request(app, policy.digest(app.snapshot))
    assert app.read().rev == page.rev
    assert app.check()["ready"]


def test_waiting_for_publication_has_no_local_path(pending):
    pending.request(pending.snapshot["version"])
    result = pending.check()
    assert not result["ready"] and "plan" in result["reasons"][0]
    assert "/tmp/" not in result["reasons"][0]


def test_observation_can_quote_a_generated_link(ready):
    app = ready
    app.launch()
    note = "John checked the Plan and exact setup and the Synthetic checks."
    app.read().edit(app.google, docs.OBS, note)
    app.report("john", exceptions={}, reviewed=note)
    for actor in policy.ROLES:
        app.fulfill(actor)
    cli.verify(app, "post", True)
    actual = app.read()
    assert actual.part(docs.OBS) == note
    start, end = actual.regions()[docs.OBS]
    assert all(b <= start or a >= end for a, b, _ in actual.links)
    assert len(actual.links) == 44


def test_refuse_to_fulfill_a_coworkers_record(ready):
    app = ready
    app.launch()
    app.report("john")
    folder = app.work / "files" / records.prefix(app.snapshot)
    (folder / "john-P3.json").write_bytes((folder / "jane-P3.json").read_bytes())
    with pytest.raises(ValueError, match="original signed commitment"):
        app.fulfill("john")
    assert not (folder / "john-P3-post.json").exists()


def test_runtime_ignores_readme_but_binds_agent_and_template(tmp_path, monkeypatch):
    from examples.google_docs_demo import workflow

    monkeypatch.setattr(workflow, "HERE", tmp_path)
    before = workflow.runtime()
    (tmp_path / "README.md").write_text("Operator notes")
    assert workflow.runtime() == before
    for name in ("agent.md", "extract.md", "plan.txt", "fixture.py"):
        (tmp_path / name).write_text("Updated implementation input")
        current = workflow.runtime()
        assert current["implementation"] != before["implementation"]
        before = current


def test_resume_after_saving_requests_before_display(pending, monkeypatch):
    app = pending
    token = policy.digest(app.snapshot)
    display = cli.display

    def interrupt(app, *args, **kwargs):
        if app.current["requests"]:
            raise KeyboardInterrupt
        return display(app, *args, **kwargs)

    with monkeypatch.context() as changes:
        changes.setattr(cli, "display", interrupt)
        with pytest.raises(KeyboardInterrupt):
            cli.request(app, token)
    requests = app.current["requests"]
    assert requests and "requested" not in app.read().part(docs.RECORDS)
    resumed = Workflow(app.work, app.google, app.agent)
    cli.request(resumed, token)
    assert "Jane Doe · requested" in resumed.read().part(docs.RECORDS)
    assert resumed.current["requests"] == requests
    assert not resumed.check()["ready"]


def test_another_document_cannot_receive_a_write(ready, monkeypatch):
    app = ready
    original = app.google.read
    before = app.read()
    monkeypatch.setattr(app.google, "read", lambda _: original("other-document"))
    with pytest.raises(ValueError, match="Wrong destination"):
        app.sync()
    assert not app.check()["ready"]
    assert original(before.doc)["revisionId"] == before.rev


def test_replaced_tab_requires_new_review(ready, monkeypatch):
    app = ready
    old = app.snapshot
    read = app.google.read

    def another_tab(key):
        raw = read(key)
        raw["tabs"][0]["tabId"] = "replacement"
        return raw

    monkeypatch.setattr(app.google, "read", another_tab)
    assert not app.check()["ready"]
    revised = app.sync()
    assert revised["previous"] == policy.digest(old)
    assert revised["tab"] != old["tab"] and revised["run"] != old["run"]
    assert not app.check()["ready"]
