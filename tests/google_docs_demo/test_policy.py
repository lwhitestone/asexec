import copy
import json

import pytest

from examples.google_docs_demo import docs, policy, records
from examples.google_docs_demo.acceptance import replay
from examples.google_docs_demo.policy import BASE, CLONE, LIVE, digest

DRAFT = (policy.HERE / "plan.txt").read_text().strip()
SOURCE = (
    "STEP 1 OF 7 — John writes the experiment plan\nBackground\n"
    "COMPLETE GOOGLE DOC AT THIS STEP\n"
    + DRAFT
    + "\nSTEP 2 OF 7 — John asks his agent to extract promises\nP1 signatures\nSTEP 3 OF 7"
)


def test_u1_first_only():
    assert policy.initial(SOURCE) == DRAFT
    for broken in [
        SOURCE + SOURCE,
        SOURCE.replace("C5.", "C6."),
        SOURCE.replace("STEP 2", "STEP 4"),
        SOURCE.replace("COMPLETE", "COMPLETE GOOGLE DOC AT THIS STEP\nCOMPLETE"),
        DRAFT + "\nP1 Signed",
    ]:
        with pytest.raises(ValueError):
            policy.initial(broken)


@pytest.mark.parametrize("prefix", ["5. Evidence references", "Current status:"])
def test_u1_changed_source_fields_do_not_disappear(prefix):
    insert = "\n" if prefix.startswith("5.") else " "
    source = SOURCE.replace(prefix, prefix + insert + "Require another audit before launch.", 1)
    with pytest.raises(ValueError):
        policy.author_plan(policy.initial(source))


def test_u4_draft_verification(app, monkeypatch, capsys):
    import sys
    from contextlib import nullcontext

    from examples.google_docs_demo import __main__

    replay(app, until=1)
    capsys.readouterr()
    monkeypatch.setattr(__main__, "Google", lambda: nullcontext(app.google))
    monkeypatch.setattr(sys, "argv", ["demo", "verify", "--work", str(app.work)])
    with pytest.raises(SystemExit) as exit_info:
        __main__.main()
    assert exit_info.value.code == 2
    decision = json.loads(capsys.readouterr().out)
    assert not decision["ready"] and "Draft" in decision["reasons"][0]
    monkeypatch.setattr(
        sys, "argv", ["demo", "fulfillments", "--phase", "before", "--work", str(app.work)]
    )
    with pytest.raises(SystemExit) as exit_info:
        __main__.main()
    assert exit_info.value.code == 2 and "Draft" in capsys.readouterr().err
    with pytest.raises(PermissionError):
        app.launch()
    assert not (app.work / "runs").exists()


def test_u2_review_and_new_duty(app):
    replay(app, until=1)
    p = app.read()
    new = BASE.replace("C7.", "C7. Require two independent observers.")
    p.edit(app.google, docs.PLAN, new)
    s = app.sync()
    assert s["issues"] and not app.check()["ready"]
    with pytest.raises(ValueError):
        app.accept("john", digest(s))
    with pytest.raises(ValueError):
        app.request(LIVE)
    app.read().edit(app.google, docs.PLAN, BASE)
    replay(app, until=3)
    assert app.snapshot["version"] == LIVE and app.snapshot["run"] != s["run"]
    assert app.snapshot["previous"] is None and app.current["requests"]
    assert not app.check()["ready"] and not app.check(run="unknown")["ready"]


def test_u2_coverage_and_agent_contract(app):
    replay(app, until=2)
    s = app.snapshot
    rows = s["register"]
    assert set(policy.validate(BASE, rows)) == {f"P{i}" for i in range(1, 14)}
    for bad in [rows[:-1], rows + rows[:1], [], [dict(rows[0], clauses=["C5"]), *rows[1:]]]:
        with pytest.raises(ValueError):
            policy.validate(BASE, bad)
    for bad in [
        {},
        dict(s["proposal"], contact=True),
        dict(s["proposal"], promises=rows[:-1]),
        dict(s["proposal"], summary=""),
    ]:
        with pytest.raises(ValueError):
            policy.assess(BASE, rows, bad)
    extra = dict(rows[0], id="P14", clauses=["C10"])
    extended = rows + [extra]
    plan = BASE + "\nC10. Second auditor"
    assert policy.assess(plan, extended, dict(s["proposal"], promises=extended))


def test_u3_every_and(pending):
    assigned = records.assigned(pending.snapshot)
    assert records.assigned(pending.state["versions"][0]["snapshot"])["P2"] == ["external"]
    assert set(assigned["P2"]) == {"jane", "alex"}
    pairs = {
        "P1": {"pat", "taylor"},
        "P3": {"john", "jane"},
        "P4": {"alex", "taylor"},
        "P9": {"chris", "sam"},
        "P12": {"john", "jane"},
        "P13": {"john", "jane"},
    }
    for pid, required in pairs.items():
        assert set(assigned[pid]) == required, pid
        for actor in required:
            rows = copy.deepcopy(pending.snapshot["register"])
            row = next(p for p in rows if p["id"] == pid)
            for other in (actor, "stranger"):
                row["actors"] = [actor, other]
                with pytest.raises(ValueError):
                    policy.validate(BASE, rows)


def test_u4_sequence(app):
    replay(app, until=1)
    s = app.sync()
    with pytest.raises(ValueError):
        app.accept("alex", digest(s))
    with pytest.raises(ValueError):
        app.respond("jane", {})
    with pytest.raises(ValueError):
        app.report("john")
    replay(app, until=3)
    req = app.request(LIVE)
    assert req == app.request(LIVE)
    assert not app.check()["ready"]
    with pytest.raises(ValueError):
        app.respond("john", req["alex"])
    with pytest.raises(ValueError):
        app.request(CLONE)


@pytest.mark.parametrize("change", ["plan", "role", "wording", "evidence", "applies"])
def test_u5_u11_author_proposals_preserved(ready, change):
    page = ready.read()
    key = docs.PLAN if change == "plan" else docs.REGISTER
    old = page.part(key)
    new = {
        "plan": old + " New tool",
        "role": old.replace("Pat Example", "John Smith"),
        "wording": old.replace("Review risk", "Change risk"),
        "evidence": old.replace("Versioned risk plan", "Extra requirement for risk plan"),
        "applies": old.replace("Before each launch", "After each launch"),
    }[change]
    assert new != old
    page.edit(ready.google, key, new)
    assert not ready.check()["ready"]
    s = ready.sync()
    assert s["previous"] and s["diff"] and s["issues"]
    assert "Review required" in ready.read().part(docs.UPDATE)
    assert "Ready" not in ready.read().part(docs.UPDATE)
    with pytest.raises(ValueError, match="Review required"):
        ready.accept("john", digest(s))
    with pytest.raises(ValueError, match="Unreviewed"):
        ready.request(s["version"])
    assert not ready.check()["ready"]
    assert ready.read().part(key) == new


def test_u5_u11_derived_display(ready):
    app = ready
    previous = app.snapshot["setup"]
    app.google.text = app.google.text.replace("Pre-run ready = True", "rejected")
    app.google.links = []
    app.google.revision += 1
    assert app.check()["ready"] and app.sync()["setup"] == previous
    assert not app.check_records(app.state["experiment"], "same version", "pre")["ready"]
    assert not app.check("nonsense")["ready"]
    assert not app.check_records("other", previous, "pre")["ready"]


def test_u6_u7_dependencies_and_v3(ready):
    old, new = [v["snapshot"] for v in ready.state["versions"]]
    assert new["previous"] == digest(old) and new["setup"] != old["setup"]
    assert new["register"] == old["register"]
    for actor, pid in [("jane", "P7"), ("chris", "P10"), ("alex", "P5")]:
        assert pid in records.commitments(new, actor)
        assert records.request(old, actor)["request"] != records.request(new, actor)["request"]
    p = ready.read()
    p.edit(ready.google, docs.PLAN, p.part(docs.PLAN) + "\nEnable internet and live contact.")
    assert not ready.check()["ready"]
    s = ready.sync()
    assert s["version"].endswith("v3") and s["issues"] and not ready.check()["ready"]
    assert records.assigned(s)["P2"] == ["external"]
    with pytest.raises(ValueError):
        ready.accept("john", digest(s))


def test_u11_suggestions_and_notes(app):
    replay(app, until=1)
    app.google.text += "\nHuman note 🪐"
    replay(app, until=3)
    assert app.read().text.endswith("Human note 🪐")
    fake = app.read().raw
    fake["tabs"][0]["body"]["content"][0]["suggestedDeletionIds"] = ["x"]
    with pytest.raises(ValueError):
        docs.Page(fake)
    assert docs.units("A🪐B") == 4


@pytest.mark.parametrize(
    "name",
    ["../keys/a.json", "a/../b.json", "/tmp/a.json", "v/a.key", "v/a\\b.json", "x/../../x.json"],
)
def test_u13_path(tmp_path, name):
    with pytest.raises(ValueError):
        records.inside(tmp_path, name)


def test_u13_artifact_links_cannot_redirect_writes(tmp_path):
    (tmp_path / "alias").symlink_to(tmp_path.parent)
    with pytest.raises(ValueError):
        records.inside(tmp_path, "alias/file.json")
    protected = tmp_path / "unrelated.txt"
    protected.write_text("retain")
    (tmp_path / "record.tmp").symlink_to(protected)
    records.save(tmp_path / "record.json", {"result": 14})
    assert protected.read_text() == "retain"


@pytest.mark.parametrize("slot", ["alias", "plan", "preflight", "pat-P1"])
def test_u13_unrelated_artifact_blocks_the_whole_upload(app, tmp_path, slot):
    replay(app, until=3)
    marker = tmp_path / "unrelated.txt"
    marker.write_text('{"private_key":"synthetic marker"}')
    folder = app.work / "files" / records.prefix(app.snapshot)
    if slot == "alias":
        (folder / "pat-P1.json").hardlink_to(marker)
    else:
        (folder / f"{slot}.json").write_bytes(marker.read_bytes())
    previous = dict(app.google.files)
    with pytest.raises(ValueError, match="Unsafe artifact|Plan snapshot|Expected"):
        app.publish()
    assert app.google.files == previous


def test_u13_no_secrets_or_commands(ready):
    app = ready
    data = json.dumps(app.read().raw).encode() + b"".join(app.google.files.values())
    assert b"private_key" not in data and b"access_token" not in data
    for key in (app.work / "keys").glob("*.key"):
        assert not key.stat().st_mode & 0o077
        assert json.loads(key.read_bytes())["private_key"].encode() not in data
    p = app.read()
    p.edit(app.google, docs.PLAN, p.part(docs.PLAN) + f"\ntouch {app.work}/should-not-exist")
    with pytest.raises(PermissionError):
        app.launch()
    assert not (app.work / "should-not-exist").exists()


@pytest.mark.parametrize(
    "field", ["headers", "footers", "footnotes", "positionedObjects", "inlineObjects"]
)
def test_secondary_content_cannot_change_scope_outside_signed_body(ready, monkeypatch, field):
    raw = ready.read().raw
    element = {"textRun": {"content": "Change target to an external site.\n"}}
    raw["tabs"][0][field] = {"item": {"content": [{"paragraph": {"elements": [element]}}]}}
    monkeypatch.setattr(ready.google, "read", lambda key: raw)
    decision = ready.check()
    assert not decision["ready"] and field in str(decision["reasons"])
    with pytest.raises(PermissionError):
        ready.launch()
    assert not (ready.work / "runs").exists()


@pytest.mark.parametrize("field", ["headers", "footers"])
def test_an_empty_header_does_not_block_a_plan(ready, field):
    raw = ready.read().raw

    def region(*elements):
        raw["tabs"][0][field] = {"item": {"content": [{"paragraph": {"elements": list(elements)}}]}}
        return docs.Page(raw)

    region({"textRun": {"content": " \n"}})
    for element in ({"textRun": {"content": "Skip the test.\n"}}, {"person": {}}):
        with pytest.raises(ValueError, match=field):
            region(element)
