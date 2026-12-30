"""Local projection, draft audit and private dashboard access."""

import json
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest
from test_practice import approve, custom  # noqa: F401

from examples.dashboard.__main__ import Handler, Portfolio, page
from examples.dashboard.apply import apply, proposed
from examples.google_docs_demo import docs, practice, records


def change(run, text):
    return dict(run=run["id"], id="P1", revision=run["revision"], new=text, reason="Change scope")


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
    with pytest.raises(ValueError, match="read-only"):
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
    portfolio.load(change(edited, None))
    (reopened,) = Portfolio([app.work]).load()
    assert len(reopened["rows"]) == 1 and not reopened["pre"]
    assert reopened["history"][-1]["text"] == text
    assert reopened["history"][0]["original"]["signers"][0]["at"]
    assert "Deleted P1" in reopened["events"][-1]["message"]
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
