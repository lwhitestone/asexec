"""Local projection, draft audit and private dashboard access."""

import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest
from test_practice import approve, custom  # noqa: F401

from asexec import keys
from examples.dashboard.__main__ import Handler, Portfolio, page
from examples.dashboard.apply import apply, proposed
from examples.dashboard.journal import decision_bytes
from examples.google_docs_demo import docs, practice, records


def change(run, text):
    return dict(
        run=run["id"],
        id="P1",
        revision=run["revision"],
        kind="edit" if text else "delete",
        text=text,
        role="Ari",
        reason="Change scope",
    )


def test_two_gates_and_frozen_history(custom):  # noqa: F811
    app = custom
    portfolio = Portfolio([app.work])
    (initial,) = portfolio.load()
    assert not initial["pre"] and not initial["post"]
    approve(app)
    (pre,) = portfolio.load()
    assert pre["pre"] and not pre["post"]
    assert pre["rows"][0]["note"] == "Pump ready"
    assert len(pre["rows"][0]["signers"]) == 2
    practice.run(app)
    app.report("john", evidence={"P2": "Count was seven"})
    (waiting,) = portfolio.load()
    assert waiting["pre"] and not waiting["post"] and waiting["finished"]
    app.fulfill("signer2")
    (closed,) = portfolio.load()
    assert closed["pre"] and closed["post"]
    assert closed["events"] and closed["rows"][1]["signers"][0]["resultAt"]
    with pytest.raises(ValueError, match="frozen"):
        portfolio.load(change(closed, None))
    results = app.work / "files" / records.prefix(app.snapshot) / "results.json"
    original = results.read_bytes()
    results.write_bytes(b"{}")
    (corrupt,) = portfolio.load()
    assert corrupt["pre"] and not corrupt["post"] and corrupt["post_issue"]
    results.write_bytes(original)
    # A recorded completion no longer suffices when the saved evidence disappears.
    (app.work / "files" / records.prefix(app.snapshot) / "preflight.json").unlink()
    (broken,) = portfolio.load()
    assert not broken["pre"] and not broken["post"]


def test_local_edit_delete_and_review(custom):  # noqa: F811
    app = custom
    approve(app)
    portfolio = Portfolio([app.work])
    (old,) = portfolio.load()
    text = "Inspect the backup pump"
    edited = portfolio.load(change(old, text))
    assert edited["rows"][0]["text"] == text
    assert not edited["pre"] and not edited["post"]
    assert all(s["status"] == "stale" for s in edited["rows"][0]["signers"])
    assert app.read().matches(app.snapshot)
    with pytest.raises(ValueError, match="Register changed"):
        portfolio.load(change(old, None))
    pending = portfolio.load(change(edited, None))
    assert len(pending["rows"]) == 2 and not pending["pre"]
    row = pending["rows"][0]
    action = dict(
        kind="approveDelete",
        id=row["id"],
        requestId=row["deletion"]["id"],
        run=pending["id"],
        revision=pending["revision"],
    )
    with pytest.raises(ValueError, match="assigned signer"):
        portfolio.load(action)
    with pytest.raises(ValueError, match="pending deletions"):
        proposed(app)

    def decide(actor):
        key, _ = keys.load_signing_key(str(app.work / "keys" / (actor + ".key")))
        proof = keys.sign(key, decision_bytes(pending, row, action)).hex()
        return portfolio.load(action, proof=proof)

    with pytest.raises(ValueError, match="Invalid approval"):
        decide("signer2")
    decide("signer1")
    (reopened,) = Portfolio([app.work]).load()
    assert len(reopened["rows"]) == 1 and not reopened["pre"]
    assert reopened["history"][-1]["text"] == text
    assert reopened["history"][0]["original"]["signers"][0]["at"]
    assert "Approved deletion" in reopened["events"][-1]["message"]
    draft, token = proposed(app)
    assert "P1 " not in draft
    with pytest.raises(ValueError, match="latest draft"):
        apply(app, "wrong")
    apply(app, token)
    assert app.read().part(docs.REGISTER) == draft
    assert not app.check()["ready"]


def test_snapshot_cannot_close(tmp_path):
    path = tmp_path / "example.json"
    data = dict(
        id="demo",
        finished="forged",
        verified_closeout=True,
        rows=[
            dict(
                id="P1",
                phase="post",
                text="</script>",
                note="Example",
                need="Count",
                signers=[dict(name="Ada", status="approved", result="fulfilled")],
                outcome="fulfilled",
            )
        ],
    )
    path.write_text(json.dumps(data))
    (run,) = Portfolio([path]).load()
    assert run["pre"] and not run["post"] and run["rows"][0]["outcome"] == "simulated"
    assert b"</script>" not in page([run]).split(b"const preview=")[1].split(b";\n")[0]


def test_unsigned_snapshot_keeps_post_run_results_pending(tmp_path):
    path = tmp_path / "draft.json"
    row = dict(
        id="P1",
        phase="post",
        text="Report outcome",
        note="",
        need="Report",
        signers=[dict(name="Ada", status="pending", result="")],
        outcome="",
    )
    path.write_text(json.dumps(dict(id="draft", rows=[row])))
    (run,) = Portfolio([path]).load()
    assert not run["pre"] and not run["post"]
    assert run["rows"] == [row] and run["events"][0]["after"] == row


def test_private_api(tmp_path):
    path = tmp_path / "example.json"
    path.write_text(json.dumps(dict(id="demo", rows=[])))
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.token = "demo"
        server.portfolio = Portfolio([path])
        Thread(target=server.serve_forever, daemon=True).start()

        def status(method, **headers):
            conn = HTTPConnection(*server.server_address)
            conn.request(method, "/runs", b"{}", headers)
            response = conn.getresponse()
            response.read()
            conn.close()
            return response.status

        auth = dict(Authorization="Bearer demo")
        assert status("GET") == 403
        assert status("GET", Host="external.example", **auth) == 403
        assert status("GET", **auth) == 200
        assert status("POST", Origin="https://external.example", **auth) == 403
        server.shutdown()


def test_snapshot_result_history_and_approvals(tmp_path):
    path = tmp_path / "review.json"
    path.write_text(json.dumps(dict(id="demo", rows=[])))
    dashboard = Portfolio([path])

    def change(kind, **details):
        (current,) = dashboard.load()
        return dashboard.load(
            dict(kind=kind, id="P1", run="demo", revision=current["revision"], **details)
        )

    added = change("add", text="Review pump", names="Ari, Jo", phase="before", need="Inspection")
    assert not added["pre"]
    change("comment", note="Use the backup gauge")

    def sign_both():
        requested = change("request")
        req = requested["rows"][0]["request"]
        with pytest.raises(ValueError, match="Wrong reviewer"):
            change("sign", role="Not listed", requestId=req["id"])
        for name in ("Ari", "Jo"):
            signed = change("sign", role=name, requestId=req["id"])
        return signed

    assert not sign_both()["pre"]
    change("result", outcome="fulfilled", note="Gauge 1 reads 10")
    verified = sign_both()
    assert verified["pre"] and not verified["post"]
    result = verified["rows"][0]
    assert result["fulfillmentRequest"]["actor"] and result["fulfillmentRequest"]["at"]
    assert all(s["resultAt"] for s in result["signers"])
    corrected = change("result", outcome="violated", note="Gauge 2 reads 15", reason="Wrong gauge")
    assert not corrected["pre"]
    assert corrected["events"][-1]["before"] == result
    assert all(not s["result"] for s in corrected["rows"][0]["signers"])
    assert not sign_both()["pre"]
    pending = change("delete", role="Ari", reason="Retire")
    request = pending["rows"][0]["deletion"]["id"]
    with pytest.raises(ValueError, match="Resolve"):
        change("edit", text="Replace", reason="New")
    declined = change("declineDelete", requestId=request)
    assert len(declined["rows"]) == 1
    assert [e["seq"] for e in declined["events"]] == list(range(1, len(declined["events"]) + 1))
    assert declined["events"][1]["reason"] == "Use the backup gauge"


def test_missing_imported_signature_details_are_preserved(custom):  # noqa: F811
    approve(custom)
    (run,) = Portfolio([custom.work]).load()
    assert run["rows"][0]["fulfillmentRequest"]["actor"] == "john"
    assert run["rows"][0]["record"]["at"]
    assert any(e.get("kind") == "signed" and e["actor"] == "Ari" for e in run["events"])
    assert any(e.get("kind") == "revision" for e in run["events"])


def test_public_key_directory(tmp_path):
    dashboard = Portfolio([tmp_path])
    assert dashboard.directory() == []

    def public_file():
        public = keys.generate()[1]
        return dict(
            version=1, alg="ed25519", public_key=public.hex(), keyid=keys.derive_keyid(public)
        )

    first = public_file()
    change = dict(name="Ari", title="Director", file=first, revision=0)
    with pytest.raises(ValueError, match="private key"):
        dashboard.directory(dict(change, file=dict(first, private_key="not a key")))
    with pytest.raises(ValueError, match="key ID"):
        dashboard.directory(dict(change, file=dict(first, keyid="wrong")))
    assert dashboard.directory() == []
    (person,) = dashboard.directory(change)
    assert person["mine"] and person["public_key"] == first["public_key"]
    with pytest.raises(ValueError, match="profile changed"):
        dashboard.directory(change)
    with pytest.raises(ValueError, match="already"):
        dashboard.directory(dict(change, revision=1))
    second = public_file()
    dashboard.directory(dict(change, file=second, revision=1))
    (person,) = Portfolio([tmp_path]).directory()
    assert person["public_key"] == second["public_key"]
    assert person["history"][0]["public_key"] == first["public_key"]
    assert "private_key" not in (tmp_path / "dashboard-directory.json").read_text()


def test_role_from_saved_plan():
    from examples.dashboard.model import plan_roles

    assert plan_roles("Tech Controls Lead\n / Primary: Alex Sample\nBackup: Dana Example") == {
        "Alex Sample": "Tech Controls Lead"
    }
