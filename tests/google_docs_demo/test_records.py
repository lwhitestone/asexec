"""Real AsExec writer/reader, independent of Google and model credentials."""

import base64
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from asexec import keys, manifest, verifier
from examples.google_docs_demo import docs, records, storage
from examples.google_docs_demo.acceptance import collect, replay, row_links, view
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
    verified = app.check("post")["signed_at"]
    for pid, actors in records.assigned(s).items():
        for actor in actors:
            pre, post = [
                directory / (actor + "-" + pid + suffix) for suffix in (".json", "-post.json")
            ]
            signers.add(manifest.load(str(pre))["pubkey"])
            report = verifier.verify_paths([str(pre)], records.PRE, str(root))
            assert report["ok"] and report["commitments"][0]["state"] != "fulfilled"
            assert not verifier.verify_paths([str(pre)], [*records.PRE, "complete"], str(root))[
                "ok"
            ]
            assert manifest.read_body(manifest.load(str(post)))[1]["fulfills"] == records.ref(pre)
            for phase, path in (("pre", pre), ("post", post)):
                notes = manifest.read_body(manifest.load(str(path)))[1]["notes"]
                stamp = verified[actor][pid][phase]
                assert notes == {"clock": "local", "signed_at": stamp}
                assert stamp.endswith("Z") and datetime.fromisoformat(stamp).tzinfo == UTC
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
    if actor in ("jane", "alex"):
        _, links = view(app, 6, d, app.read())
        signed, reviews = row_links(app.snapshot, d, links)["P2"]
        present, missing = (
            ("Jane Doe", "Alex Sample") if actor == "alex" else ("Alex Sample", "Jane Doe")
        )
        assert not signed and not d["exemption_verified"]
        assert reviews == {
            f"Review · {present}": links[f"P2 · {present} decision"],
            f"Review · {missing} · Pending": None,
        }
    assert not d["ready"] and records.NAMES[actor] in str(d["reasons"])
    assert len(d["asexec_checks"]) == 6


def test_i2_signed_decline(pending):
    respond(pending, reject="alex")
    result = pending.check()
    assert result["asexec_checks"]["alex"]["ok"]
    assert result["statuses"]["alex"] == "rejected" and not result["ready"]
    assert result["signed_at"]["alex"]["P5"]["pre"].endswith("Z")
    parts, _ = view(pending, 6, result, pending.read())
    assert "Ready" not in parts[docs.UPDATE] and "Alex Sample · rejected" in parts[docs.RECORDS]


@pytest.mark.parametrize(
    "failure", ["fail", "unknown", "wrong phase", "stale", "incomplete", "duplicate", "integer"]
)
def test_u8_signed_bad_evidence(pending, failure):
    evidence = records.checks(pending.snapshot)
    if failure == "duplicate":
        evidence = records.serialize_canonical(evidence).replace(
            b'"P7":"pass"', b'"P7":"failed","P7":"pass"'
        )
    elif failure == "integer":
        evidence["synthetic"] = 1
    elif failure == "wrong phase":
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
    assert len(result["asexec_checks"]) == 7 and all(
        v["ok"] for v in result["asexec_checks"].values()
    )
    parts, _ = view(pending, 6, result, pending.read())
    assert "Ready" not in parts[docs.UPDATE] and "Blocked" in parts[docs.UPDATE]
    assert "P2 does not apply" not in parts[docs.RECORDS]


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
    assert (
        not native["ready"]
        and "content=FAIL" in native["asexec_checks"]["john"]["records"]["P3"]["code"]
    )
    path.unlink()
    assert not app.check()["ready"]


def test_i2_wrong_actor_and_misassociation(ready):
    app = ready
    assert close(app)["ready"]
    root = app.work / "files"
    s = app.snapshot
    directory = root / records.prefix(s)
    shutil.copy(directory / "alex-P5-post.json", directory / "john-P3-post.json")
    r = records.verify(root, s, "post")
    assert not r["records_accounted_for"] and r["statuses"]["john"] == "unknown"
    shutil.copy(directory / "alex-P5.json", directory / "john-P3.json")
    r = records.verify(root, s, "pre")
    assert not r["ready"] and r["asexec_checks"]["john"]["ok"]


@pytest.mark.parametrize("outcome", ["violated", "blocked", "not verified"])
def test_u9_complete_separate_from_fulfilled(ready, outcome):
    result = close(ready, exceptions={"P7": outcome})
    assert result["records_accounted_for"] and not result["promises_fulfilled"]
    assert result["outcomes"]["P7"] == outcome
    if outcome == "blocked":
        f = ready.work / "files" / records.prefix(ready.snapshot) / "jane-P7-post.json"
        assert manifest.read_body(manifest.load(str(f)))[1]["status"] == "blocked"
    assert result["outcomes"]["P2"] == "reviewed not applicable"
    assert "complete=PASS" in result["asexec_checks"]["jane"]["records"]["P7"]["code"]


def test_u9_missing_result(ready):
    assert not ready.check("post")["records_accounted_for"]
    r = close(ready, omit="john")
    assert not r["records_accounted_for"] and r["outcomes"]["P11"] == "not verified"
    assert r["outcomes"]["P12"] == "not verified" and "John Smith" in str(r["reasons"])
    parts, _ = view(ready, 7, r, ready.read())
    assert "Incomplete" in parts[docs.UPDATE] and "Each signer reported" not in parts[docs.UPDATE]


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
    stopped = app.check_records(old["experiment"], old["setup"], run=old["run"])
    assert not stopped["ready"] and "stopped" in stopped["reasons"][0]
    assert app.check_records(s["experiment"], s["setup"])["records_accounted_for"]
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
    # Only P3 should be in doubt. Every other required result belongs to this run.
    for pid in records.due(s, "post", "john") - {"P3"}:
        other.fulfill("john", promise=pid)
    # Supply a valid, same-key fulfillment of the old prereg in the new slot.
    path = records.prefix(s) + "john-P3-post.json"
    oldfile = app.work / "files" / records.prefix(old) / "john-P3-post.json"
    shutil.copy(oldfile, work / "files" / path)
    other.publish()
    result = other.check("post")
    assert not result["records_accounted_for"]
    assert result["outcomes"]["P3"] == "not verified"
    assert all(result["outcomes"][pid] == "fulfilled" for pid in ("P11", "P12", "P13"))
    assert len(result["reasons"]) == 1 and "John Smith P3" in result["reasons"][0]


@pytest.mark.parametrize("phase", ["pre", "post"])
def test_u13_key_replacement(ready, phase):
    if phase == "post":
        assert close(ready)["ready"]
    path = ready.work / "keys" / "alex.key"
    path.unlink()
    Path(str(path) + ".pub").unlink()
    keys.save(keys.generate()[0], str(path))
    result = ready.check(phase)
    assert not result["ready"] and not result["commitment_current"]["alex"]
    assert "signer keys" in result["reasons"][0]
    with pytest.raises(ValueError, match="signer keys"):
        ready.sync()


def test_public_key_cannot_redirect_verification_to_a_private_key(ready):
    folder = ready.work / "keys"
    path = folder / "jane.key.pub"
    path.unlink()
    # Both key files contain the valid public key. Never read the secret via its alias.
    path.hardlink_to(folder / "jane.key")
    assert not ready.check()["ready"]


@pytest.mark.parametrize("change", ["plan", "runtime_change"])
def test_u10_reread_immediately_before_launch(ready, monkeypatch, change):
    assert ready.check()["ready"]
    if change == "plan":
        ready.read().edit(ready.google, docs.PLAN, "Altered permission")
    else:
        monkeypatch.setattr("examples.google_docs_demo.fixture.INPUT", [8])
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
    parts, links = view(app, 7, decision, app.read())
    page = app.read().render(app.google, parts, links)
    assert "Promises fulfilled = False" in page.text and "→   violated" in page.text
    assert page.part(docs.OBS) == "P7 failed (synthetic)"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (PermissionError, "Access denied"),
        (FileNotFoundError, "Missing file"),
        (OSError, "Cannot access"),
        (ValueError, "Unable to verify"),
    ],
)
def test_unreadable_document_or_evidence(ready, monkeypatch, error, reason):
    def denied(*args):
        raise error("private-provider-data")

    monkeypatch.setattr(ready.google, "download", denied)
    d = ready.check()
    assert not d["ready"] and reason in str(d["reasons"])
    with pytest.raises(PermissionError):
        ready.launch()
    parts, _ = view(ready, 6, d, ready.read())
    assert "private-provider-data" not in str(parts)
    assert "private-provider-data" not in (ready.work / "history.jsonl").read_text()


def test_u9_stopped_report_cannot_be_signed_or_close_the_run(ready):
    app = ready
    s = app.snapshot
    stop = app.launch(stop=True)
    with pytest.raises(ValueError, match="completed execution"):
        app.report("john")
    # Even a locally supplied report with the actual stop log cannot claim success.
    report = dict(
        run=s["run"],
        setup=s["setup"],
        phase="post",
        observed=stop,
        observations="—",
        outcomes={
            k: "reviewed not applicable" if k == "P2" else "fulfilled" for k in records.assigned(s)
        },
    )
    records.save(app.work / "files" / records.prefix(s) / "results.json", report)
    with pytest.raises(ValueError, match="completed execution"):
        app.fulfill("john")
    # Independent check even when all operators sign outside the actor handlers.
    for actor in ROLES:
        records.sign(app.work, s, actor, report=report)
    app.publish()
    checked = app.check("post")
    assert not checked["ready"] and not checked["promises_fulfilled"]


def test_recover_review_only_request_from_journal(app):
    from examples.google_docs_demo import docs, policy, records
    from examples.google_docs_demo.acceptance import replay
    from examples.google_docs_demo.workflow import Workflow

    replay(app, until=1)
    source = app.sync()
    row = dict(source["register"][0], applies="Approval")
    consent = dict(source["register"][1], applies="Approval", actors=["external"])
    s = dict(
        source,
        review_only=True,
        register=[row, consent],
        text=docs.register([row, consent]),
        number=5,
        run="1" * 32,
        version="review-5",
        registry={a: source["registry"][a] for a in row["actors"]},
    )
    del s["issues"]
    packet = dict(
        snapshot=s,
        review=policy.digest(s),
        requests={a: records.request(s, a) for a in s["registry"]},
    )
    records.save(app.work / "files" / records.prefix(s) / "plan.json", s)
    with pytest.raises(ValueError, match="not bound"):
        app.recover_review(packet)
    app.log(
        "accepted local requests",
        run=s["run"],
        review=packet["review"],
        requests=policy.digest(packet["requests"]),
    )
    app.recover_review(packet)
    app.recover_review(packet)
    assert len(app.state["versions"]) == 2
    app.read().edit(app.google, docs.REGISTER, s["text"])
    records.sign(app.work, s, "pat")
    app.publish()
    partial = app.check(run=s["run"])
    assert partial["outcomes"] == {"P1": "not verified", "P2": "not verified"}
    records.sign(app.work, s, "taylor")
    app.publish()
    reopened = Workflow(app.work, app.google)
    result = reopened.check(run=s["run"])
    assert not result["ready"] and result["commitment_current"]["pat"]
    assert "Review only" in str(result["reasons"])
    assert result["outcomes"] == {"P1": "fulfilled", "P2": "not verified"}
    assert records.MISSING_CONSENT in result["reasons"]
    app.read().edit(
        app.google, docs.REGISTER, s["text"].replace(row["commitment"], "Changed approval")
    )
    stale = reopened.check(run=s["run"])
    assert stale["statuses"]["pat"] == "stale" and stale["changed_promises"] == ["P1"]
    assert records.MISSING_CONSENT in stale["prior_reasons"]
    assert records.MISSING_CONSENT not in stale["reasons"]


def test_retry_does_not_acknowledge_another_signers_record(pending):
    req = pending.request(CLONE)["pat"]
    pending.respond("pat", req)
    path = pending.work / "files" / records.prefix(pending.snapshot) / "pat-P1.json"
    data = manifest.read_body(manifest.load(str(path)))[1]
    wrong = keys.load_signing_key(str(pending.work / "keys" / "jane.key"))
    records.save(path, manifest.sign(data, *wrong))
    with pytest.raises(ValueError, match=r"original signed commitment .*pat-P1\.json"):
        pending.respond("pat", req)


def test_lost_unpublished_refusal_cannot_be_changed_on_retry(pending):
    request = pending.request(CLONE)["alex"]
    pending.respond("alex", request, approve=False, promise="P5")
    path = pending.work / "files" / records.prefix(pending.snapshot) / "alex-P5.json"
    original = path.read_bytes()
    path.unlink()
    resumed = Workflow(pending.work, pending.google, pending.agent)
    with pytest.raises(ValueError, match="Conflicting record"):
        resumed.respond("alex", request, promise="P5")
    assert not path.exists()
    resumed.respond("alex", request, approve=False, promise="P5")
    assert path.read_bytes() == original
    resumed.publish()
    result = resumed.check()
    assert result["statuses"]["alex"] == "rejected" and not result["ready"]


@pytest.mark.parametrize("change", ["edit", "missing", "invalid"])
def test_signed_time_is_bound_and_required(ready, change):
    root = ready.work / "files"
    s = ready.snapshot
    path = root / records.prefix(s) / "alex-P5.json"
    envelope = manifest.load(str(path))
    signed = manifest.read_body(envelope)[1]
    if change == "edit":
        signed["notes"]["signed_at"] = "2001-01-01T00:00:00.000000Z"
        envelope["dsse"]["payload"] = base64.b64encode(records.serialize_canonical(signed)).decode()
    else:
        if change == "missing":
            del signed["notes"]
        else:
            signed["notes"]["signed_at"] = "2026-02-30T12:00:00.000000Z"
        key = keys.load_signing_key(str(ready.work / "keys" / "alex.key"))
        envelope = manifest.sign(signed, *key)
    records.save(path, envelope)
    check = records.verify(root, s, "pre")
    assert not check["ready"] and "P5" not in check["signed_at"]["alex"]
    assert check["asexec_checks"]["alex"]["ok"] == (change != "edit")
