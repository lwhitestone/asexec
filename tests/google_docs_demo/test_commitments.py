"""Signing custom promises is independent of approving an execution."""

import pytest

from examples.google_docs_demo import docs, policy
from examples.google_docs_demo.__main__ import request, sign, verify
from examples.google_docs_demo.google import DOC


def proposal(plan, previous, proposed, *, commitments):
    assert commitments
    return dict(
        promises=[
            dict(
                id="P1",
                clauses=["L1"],
                commitment="Approve the design",
                actors=["Ari"],
                applies="Approval",
                evidence="By approval",
            ),
            dict(
                id="P2",
                clauses=["L1"],
                commitment="Check the pump",
                actors=["Ari", "Jo"],
                applies="Before launch",
                evidence="Inspection log",
            ),
        ],
        contact="live",
        issues=["External consent still needed."],
        summary="Equipment",
        affected=[],
        covered_edits=[],
    )


@pytest.fixture
def document(app, monkeypatch):
    app.google.text = "Ari approves the design. Ari and Jo check the pump before launch."
    monkeypatch.setattr(
        app.google, "private", lambda k: dict(id=k, url="https://example.org/" + k, mime_type=DOC)
    )
    app.initialize(existing=True, destination="source")
    app.agent = proposal
    return app


def test_custom_sign_and_verify(document, monkeypatch):
    app = document
    s = app.sync(commitments=True)
    assert not s["issues"] and s["review_notes"]
    assert s["signers"] == ["Ari", "Jo"]
    assert not app.current["requests"]
    with pytest.raises(ValueError):
        request(app, "wrong")
    request(app, policy.digest(s))
    monkeypatch.setattr("builtins.input", lambda *args: "approve")
    sign(app, "Ari", "pre", "P1")
    app.publish()
    result = app.check()
    assert not result["commitments_verified"]
    assert result["outcomes"]["P1"] == "fulfilled"
    assert len(list((app.work / "files").glob("*/*-P*.json"))) == 1
    for name in s["signers"]:
        sign(app, name, "pre", "P2")
    with pytest.raises(SystemExit):
        verify(app, "pre", True)
    result = app.check()
    assert result["commitments_verified"] and not result["ready"]
    assert "Pre-run fulfillment pending" in result["reasons"]
    app.report("author", phase="before", evidence={"P2": "Test log 34"})
    for actor in app.current["requests"]:
        app.fulfill(actor, phase="before", reviewed=app.review(actor, "before")["review"])
    app.publish()
    result = app.check()
    assert result["reasons"] == [policy.NO_EXECUTION]
    assert result["outcomes"]["P2"] == "fulfilled"
    with pytest.raises(PermissionError):
        app.launch()
    assert not (app.work / "runs").exists()
    page = app.read()
    page.edit(app.google, docs.PLAN, s["plan"] + " Scope changed.")
    assert not app.check()["commitments_verified"]
    with pytest.raises(ValueError):
        app.accept("author", policy.digest(s))


@pytest.mark.parametrize("actors", [[], ["Missing"], ["Jo", "Jo"]])
def test_invalid_signers(document, actors):
    def invalid(*args, **kwargs):
        data = proposal(*args, **kwargs)
        data["promises"][0]["actors"] = actors
        return data

    document.agent = invalid
    with pytest.raises(ValueError):
        s = document.sync(commitments=True)
        document.accept("author", policy.digest(s))
    assert not (document.work / "files").exists()


def test_upgrade_unsigned_review_and_decline(document, monkeypatch):
    app = document
    app.agent = lambda *args: proposal(*args, commitments=True)
    old = app.sync()
    assert old["issues"] and not old["registry"]
    app.agent = proposal
    with pytest.raises(ValueError, match="reextract"):
        app.sync(commitments=True)
    s = app.sync(commitments=True, reextract=True)
    assert app.sync() == s
    with pytest.raises(ValueError):
        request(app, policy.digest(old))
    request(app, policy.digest(s))
    monkeypatch.setattr("builtins.input", lambda *args: "decline")
    sign(app, "Ari", "pre", "P1")
    app.publish()
    result = app.check()
    assert "rejected" in result["statuses"].values()
    assert not result["commitments_verified"] and not result["ready"]
    with pytest.raises(ValueError):
        app.sync(reextract=True)


def test_document_roles_and_key_continuity(document):
    app = document
    s = app.sync(commitments=True)
    app.accept("author", policy.digest(s))
    page = app.read()
    page.edit(app.google, docs.PLAN, s["plan"] + " Confirm the serial number.")
    revised = app.sync()
    assert revised["registry"] == s["registry"]
    assert not app.current.get("review")
    with pytest.raises(ValueError):
        request(app, policy.digest(s))
    actor = next(iter(s["registry"]))
    (app.work / "keys" / (actor + ".key")).unlink()
    with pytest.raises(ValueError, match="Missing actor key"):
        request(app, policy.digest(revised))


def test_unsigned_refresh_uses_commitment_ids_after_upgrade(document):
    app = document

    def old_draft(*args):
        data = proposal(*args, commitments=True)
        data["promises"][0]["id"] = "P7"
        return data

    app.agent = old_draft
    app.sync()
    app.agent = proposal
    current = app.sync(commitments=True, reextract=True)
    assert not current["issues"]

    def compare(plan, previous, proposed, **kwargs):
        assert previous["register"] == current["register"]
        return proposal(plan, previous, proposed, **kwargs)

    app.agent = compare
    page = app.read()
    page.edit(app.google, docs.PLAN, current["plan"] + " Record the date.")
    assert not app.sync()["issues"]


def test_multi_actor_sign(document, monkeypatch):
    from argparse import Namespace

    from examples.google_docs_demo import __main__ as cli

    s = document.sync(commitments=True)
    request(document, policy.digest(s))
    args = Namespace(
        operation="sign", actor=["Ari", "ARI"], phase="pre", accept=policy.digest(s), update=True
    )
    with pytest.raises(ValueError, match="distinct"):
        cli.operate(document, args)
    args.actor = ["Ari", "Jo"]
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        return "approve"

    monkeypatch.setattr("builtins.input", answer)
    updates = []
    monkeypatch.setattr(cli, "verify", lambda *args: updates.append(args))
    cli.operate(document, args)
    assert [p.split(",")[0] for p in prompts] == args.actor
    assert updates == [(document, "pre", True)]
    document.publish()
    assert document.check()["commitments_verified"]


def test_multi_actor_edit_during_prompt(document, monkeypatch):
    from argparse import Namespace

    from examples.google_docs_demo import __main__ as cli

    s = document.sync(commitments=True)
    request(document, policy.digest(s))

    def answer(prompt):
        if prompt.startswith("Jo,"):
            document.read().edit(document.google, docs.PLAN, s["plan"] + " Scope changed.")
        return "approve"

    monkeypatch.setattr("builtins.input", answer)
    args = Namespace(
        operation="sign", actor=["Ari", "Jo"], phase="pre", accept=policy.digest(s), update=False
    )
    with pytest.raises(ValueError, match="Material Doc change"):
        cli.operate(document, args)
    assert len(list((document.work / "files").glob("*/*-P*.json"))) == 2


def test_incremental_bundles_and_remote_changes(document, monkeypatch):
    from examples.google_docs_demo import records

    app = document
    s = app.sync(commitments=True)
    request(app, policy.digest(s))
    monkeypatch.setattr("builtins.input", lambda *args: "approve")
    sign(app, "Ari", "pre")
    first = app.publish()
    assert len(first) == 3 and len(app.google.files) == 1
    name, raw = next(iter(app.google.files.items()))
    assert app.publish() == first
    sign(app, "Jo", "pre")
    second = app.publish()
    assert len(second) == 4 and len(app.google.files) == 2
    assert app.google.files[name] == raw and app.check()["commitments_verified"]
    app.google.files[name] = raw + b" "
    assert not app.check().get("commitments_verified")
    app.google.files[name] = raw
    assert app.check()["commitments_verified"]
    index = app.work / "manifest.json"
    second.pop(next(iter(first)))
    records.save(index, second)
    assert not app.check().get("commitments_verified")


def test_evidence_review_reuse_scoped_to_input(document, monkeypatch):
    from examples.google_docs_demo import reviews
    from examples.google_docs_demo.workflow import Workflow

    s = document.sync(commitments=True)
    calls = []

    def inspect(work, claims):
        calls.append(claims)
        return []

    monkeypatch.setattr(reviews, "missing_evidence", inspect)
    for note in ("Tested pump 3", "Tested pump 3", "Tested pump 4"):
        app = Workflow(document.work, document.google)
        assert not app.evidence_gaps(s, "before", {"P2": "fulfilled"}, {"P2": note})
    assert len(calls) == 2


def test_joint_approval_clarity(document):
    def vague(*args, **kwargs):
        result = proposal(*args, **kwargs)
        result["promises"][0].update(
            actors=["Ari", "Jo"], commitment="Approve the same plan version before launch."
        )
        return result

    document.agent = vague
    document.google.text = "Ari and Jo approve the risk plan. Ari and Jo check the pump."
    snap = document.sync(commitments=True)
    assert any("P1" in note and "which version" in note for note in snap["review_notes"])
    assert not document.current["requests"]
    clear = dict(
        snap["register"][0],
        commitment="Before launch, Ari and Jo must both approve the current risk plan.",
    )
    assert not policy.approval_notes([clear])
