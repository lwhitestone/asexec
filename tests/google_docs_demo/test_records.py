"""Real AsExec writer/reader, independent of Google and model credentials."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from asexec import keys, manifest, verifier
from examples.google_docs_demo import docs, records, storage
from examples.google_docs_demo.acceptance import collect, replay
from examples.google_docs_demo.policy import CLONE, ROLES, digest
from examples.google_docs_demo.workflow import Workflow, execution


def respond(app, *, omit=None, reject=None, checks=None):
    req = app.request(CLONE, preflight=checks)
    for actor in req:
        if actor != omit:
            app.respond(actor, req[actor], approve=actor != reject)
    app.publish()


def close(app, *, omit=None, exceptions=None):
    app.launch()
    app.report("john", exceptions=exceptions)
    for a in ROLES:
        if a != omit:
            app.fulfill(a)
    app.publish()
    return app.check("post")


def test_i1_real_round_trip_fresh_process(ready):
    app = ready
    replay(app)
    assert app.check("post")["promises_fulfilled"]
    s = app.snapshot
    root = app.work / "files"
    directory = root / records.prefix(s)
    signers = set()
    for actor in ROLES:
        pre, post = [directory / (actor + suffix) for suffix in (".json", "-post.json")]
        signers.add(manifest.load(str(pre))["pubkey"])
        report = verifier.verify_paths([str(pre)], records.PRE, str(root))
        assert report["ok"] and report["commitments"][0]["state"] != "fulfilled"
        assert not verifier.verify_paths([str(pre)], [*records.PRE, "complete"], str(root))["ok"]
        assert manifest.read_body(manifest.load(str(post)))[1]["fulfills"] == records.ref(pre)
    assert len(signers) == 7
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "asexec",
            "verify",
            *(str(p.resolve()) for p in directory.glob("*.json") if p.stem.split("-")[0] in ROLES),
            "--artifacts",
            str(root),
            "--tests",
            ",".join(records.POST),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "asexec-verify/1 chain=PASS complete=PASS content=PASS" in result.stdout
    assert len(list(app.work.glob("step-*.json"))) == 7


@pytest.mark.parametrize("actor", list(ROLES))
def test_u3_i2_missing_actor_or_duplicate(pending, actor):
    app = pending
    respond(app, omit=actor)
    other = "pat" if actor != "pat" else "john"
    app.respond(other, app.current["requests"][other])
    app.publish()
    d = app.check()
    assert not d["ready"] and records.NAMES[actor] in str(d["reasons"])
    assert len(d["asexec_checks"]) == 6


def test_i2_signed_decline(pending):
    respond(pending, reject="alex")
    result = pending.check()
    assert result["asexec_checks"]["alex"]["ok"]
    assert result["statuses"]["alex"] == "rejected" and not result["ready"]


@pytest.mark.parametrize("failure", ["fail", "unknown", "wrong phase", "stale", "incomplete"])
def test_u8_signed_bad_evidence(pending, failure):
    evidence = records.checks(pending.snapshot)
    if failure == "wrong phase":
        evidence["phase"] = "post"
    elif failure == "stale":
        evidence["setup"] = pending.state["versions"][0]["snapshot"]["setup"]
    elif failure == "incomplete":
        del evidence["observations"]["P2"]
    else:
        evidence["results"]["P7"] = failure
    respond(pending, checks=evidence)
    result = pending.check()
    assert not result["ready"] and "preflight" in str(result["reasons"])
    assert all(v["ok"] for v in result["asexec_checks"].values())


def test_i2_u8_altered_or_missing_evidence(ready):
    app = ready
    s = app.snapshot
    rel = records.prefix(s) + "preflight.json"
    name = storage.remote_name(rel)
    payload = app.google.files.pop(name)
    assert "Missing" in str(app.check()["reasons"])
    app.google.files[name] = payload + b" "
    assert not app.check()["ready"]
    path = app.work / "files" / rel
    path.write_bytes(payload + b" ")
    native = records.verify(app.work / "files", s, "pre")
    assert not native["ready"] and "content=FAIL" in native["asexec_checks"]["john"]["code"]
    path.unlink()
    assert not app.check()["ready"]


def test_i2_wrong_actor_and_misassociation(ready):
    app = ready
    assert close(app)["ready"]
    root = app.work / "files"
    s = app.snapshot
    directory = root / records.prefix(s)
    shutil.copy(directory / "alex-post.json", directory / "john-post.json")
    r = records.verify(root, s, "post")
    assert not r["records_accounted_for"] and r["statuses"]["john"] == "unknown"
    shutil.copy(directory / "alex.json", directory / "john.json")
    r = records.verify(root, s, "pre")
    assert not r["ready"] and r["asexec_checks"]["john"]["ok"]


@pytest.mark.parametrize("outcome", ["violated", "blocked", "not verified"])
def test_u9_complete_separate_from_fulfilled(ready, outcome):
    result = close(ready, exceptions={"P7": outcome})
    assert result["records_accounted_for"] and not result["promises_fulfilled"]
    assert result["outcomes"]["P7"] == outcome
    if outcome == "blocked":
        f = ready.work / "files" / records.prefix(ready.snapshot) / "jane-post.json"
        assert manifest.read_body(manifest.load(str(f)))[1]["status"] == "blocked"
    assert result["outcomes"]["P2"] == "reviewed not applicable"
    assert "complete=PASS" in result["asexec_checks"]["jane"]["code"]


def test_u9_missing_result(ready):
    assert not ready.check("post")["records_accounted_for"]
    r = close(ready, omit="john")
    assert not r["records_accounted_for"] and r["outcomes"]["P11"] == "not verified"
    assert r["outcomes"]["P12"] == "not verified" and "John Smith" in str(r["reasons"])


def test_u10_restart(ready):
    app = ready
    old = app.snapshot
    result = app.launch(stop=True)
    assert result["finish"]["stop"] and not (execution(app.work, old) / "output.json").exists()
    with pytest.raises(PermissionError):
        app.launch()
    s = app.restart_review("john", "Reviewed controlled stop and cleared test hold. Recheck setup.")
    assert s["run"] != old["run"] and s["setup"] == old["setup"]
    with pytest.raises(PermissionError):
        app.launch()
    app.accept("john", digest(s))
    respond(app, omit="jane")
    assert not app.check()["ready"]
    app.respond("jane", app.current["requests"]["jane"])
    app.publish()
    result = close(app)
    assert result["ready"]
    from examples.google_docs_demo.acceptance import view

    parts, _ = view(app, 7, result, app.read())
    text = parts[docs.RECORDS]
    assert old["run"] in text and s["run"] in text and old["version"] in text
    assert s["restart"]["correction"] in text


def test_i2_other_execution(ready, tmp_path):
    # Branch before launch, keeping the same approved setup, registry and experiment.
    app = ready
    work = tmp_path / "branch"
    shutil.copytree(app.work, work)
    other = Workflow(work, app.google, app.agent)
    assert close(app)["ready"]
    old = app.snapshot
    other.launch(stop=True)
    s = other.restart_review("john", "Verified intentional stop, retest before restart")
    other.accept("john", digest(s))
    collect(other)
    assert not close(other, omit="john")["records_accounted_for"]
    assert s["setup"] == old["setup"] and s["run"] != old["run"]
    assert not other.check_records(s["experiment"], s["setup"], "post", old["run"])["ready"]
    # Supply a valid, same-key fulfillment of the old prereg in the new slot.
    path = records.prefix(s) + "john-post.json"
    oldfile = app.work / "files" / records.prefix(old) / "john-post.json"
    shutil.copy(oldfile, work / "files" / path)
    other.publish()
    assert not other.check("post")["records_accounted_for"]


def test_u13_key_replacement(ready):
    path = ready.work / "keys" / "alex.key"
    path.unlink()
    Path(str(path) + ".pub").unlink()
    keys.save(keys.generate()[0], str(path))
    assert not ready.check()["ready"]


def test_u10_reread_immediately_before_launch(ready):
    assert ready.check()["ready"]
    ready.read().edit(ready.google, docs.PLAN, "Altered permission")
    with pytest.raises(PermissionError):
        ready.launch()
    assert not (ready.work / "runs").exists()


def test_observations_need_outcome_review(ready):
    app = ready
    app.launch()
    app.read().edit(app.google, docs.OBS, "P7 failed (synthetic)")
    with pytest.raises(ValueError, match="Review proposed"):
        app.report("john")
    report = app.report("john", exceptions={"P7": "violated"})
    assert report["outcomes"]["P7"] == "violated"
    assert "P7 failed" in report["observations"]
    for actor in ROLES:
        app.fulfill(actor)
    app.publish()
    decision = app.check("post")
    from examples.google_docs_demo.acceptance import view

    parts, links = view(app, 7, decision, app.read())
    page = app.read().render(app.google, parts, links)
    assert "Promises fulfilled = False" in page.text and "→   violated" in page.text
    assert page.part(docs.OBS) == "P7 failed (synthetic)"


def test_unreadable_document_or_evidence(ready, monkeypatch):
    def denied(*args):
        raise PermissionError("Access denied")

    monkeypatch.setattr(ready.google, "download", denied)
    d = ready.check()
    assert not d["ready"] and "Access denied" in str(d["reasons"])
    with pytest.raises(PermissionError):
        ready.launch()
