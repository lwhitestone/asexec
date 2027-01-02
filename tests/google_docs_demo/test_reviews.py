"""Review never doubles as publication, approval or execution."""

import json
from copy import deepcopy

import pytest

from examples.google_docs_demo import docs, policy, records, reviews
from examples.google_docs_demo.acceptance import replay


def receipts(work):
    return [json.loads(line) for line in (work / "reviews.jsonl").read_text().splitlines()]


def test_evidence_review_rejects_an_unknown_duty_or_unsettled_interpretation(app, monkeypatch):
    replies = iter([["P3"], *([["P1"], []] * 25)])
    monkeypatch.setattr(
        reviews, "inspect", lambda *_: reviews.EvidenceReview(missing=next(replies))
    )
    with pytest.raises(ValueError, match="Invalid evidence review"):
        reviews.missing_evidence(app.work, {"P1": {}})
    with pytest.raises(reviews.ReviewFailed, match="50 reviews"):
        reviews.missing_evidence(app.work, {"P1": {}})
    assert not (app.work / "reviews.jsonl").exists() and not app.google.files


@pytest.mark.parametrize("last,success", [(0, True), (3, True), (47, True), (48, False)])
def test_only_three_consecutive_unchanged_reviews_publish(app, monkeypatch, last, success):
    replay(app, until=1)
    original = app.read()
    clean = reviews.inspect
    passes = []

    def review(step, source, candidate):
        assert app.read().rev == original.rev
        passes.append(candidate)
        verdict = clean(step, source, candidate)
        if len(passes) <= last:
            # The actual output takes precedence over the reviewer's self-assessment.
            verdict.summary = f"Change {len(passes)}"
        return verdict

    monkeypatch.setattr(reviews, "inspect", review)
    if success:
        s = app.sync()
        assert len(passes) == last + 3
        assert app.google.revision == int(original.rev) + 1
        assert receipts(app.work)[-1]["passes"] == len(passes)
        assert s["proposal"] == passes[-1]
    else:
        state = app.file.read_bytes()
        with pytest.raises(reviews.ReviewFailed):
            app.sync()
        assert len(passes) == 50 and app.read().rev == original.rev
        assert state == app.file.read_bytes() and not app.state["versions"]


@pytest.mark.parametrize("step", ["draft", "existing", "clone", "fresh"])
def test_disagreement_never_changes_a_document(app, monkeypatch, step):
    if step == "existing":
        replay(app, until=1)
        app.google.text = policy.BASE
    elif step == "fresh":
        replay(app, until=1)
        app.sync()
    elif step == "clone":
        replay(app, until=4)
    before = (app.google.text, app.google.revision, deepcopy(app.state), dict(app.google.files))
    passes = []
    review = reviews.inspect

    def disagree(*args):
        passes.append(1)
        reply = review(*args)
        reply.unchanged = len(passes) % 3 != 0
        return reply

    monkeypatch.setattr(reviews, "inspect", disagree)
    with pytest.raises(reviews.ReviewFailed):
        if step == "draft":
            app.initialize()
        else:
            app.sync(reextract=step == "fresh", clone=step == "clone")
    assert len(passes) == 50
    assert before == (app.google.text, app.google.revision, app.state, app.google.files)


def test_reextract_uses_only_live_plan_and_does_not_reset_acceptance(app):
    replay(app, until=1)
    s = app.sync()
    app.read().edit(app.google, docs.REGISTER, s["text"].replace("Pat Example", "Jane Doe"))
    extract = app.agent

    def fresh(plan, previous, proposed):
        assert plan == s["plan"] and previous is None and proposed is None
        return extract(plan)

    app.agent = fresh
    proposal = app.sync(reextract=True)
    assert app.read().inputs() == (s["plan"], s["text"])
    assert not proposal["previous"] and not proposal["diff"]
    app.accept("john", policy.digest(proposal))
    with pytest.raises(ValueError, match="unaccepted"):
        app.sync(reextract=True)


def test_one_review_changes_a_row_then_streak_resets(app, monkeypatch):
    replay(app, until=1)
    clean = reviews.inspect
    calls = []

    def correct(*args):
        reply = clean(*args)
        calls.append(args[2])
        if len(calls) == 3:
            row = dict(calls[-1]["promises"][0], commitment="Approve the complete risk assessment")
            reply.upsert = [policy.Promise.model_validate(row)]
        return reply

    monkeypatch.setattr(reviews, "inspect", correct)
    s = app.sync()
    assert len(calls) == 6 and "Approve the complete risk assessment" in s["text"]
    assert not app.current["requests"]


def test_all_stages_reviewed_once_before_side_effects(app):
    replay(app)
    proof = receipts(app.work)
    assert all(p["passes"] == 3 for p in proof)
    steps = [p["step"] for p in proof]
    assert set(steps) >= {
        "draft",
        "proposal",
        "accept",
        "request",
        "preflight",
        "inspect pre",
        "respond",
        "publish",
        "verify pre",
        "launch",
        "report",
        "inspect post",
        "fulfill",
        "verify post",
        *(f"display {i}" for i in range(1, 8)),
    }
    assert steps.count("launch") == steps.count("report") == 1
    assert steps.count("respond") == 14 and steps.count("fulfill") == 7
    assert len(app.google.files) == 63
    assert len([e for e in app.state["events"] if e["event"] == "launch intent"]) == 1


def test_unstable_fixed_output_never_writes(tmp_path):
    calls = []

    def change():
        calls.append(1)
        return len(calls) % 2

    with pytest.raises(reviews.ReviewFailed):
        reviews.checked(tmp_path, "guard", change)
    assert len(calls) == 51 and not list(tmp_path.iterdir())


def test_blocked_signature_cannot_create_file(pending, monkeypatch):
    app = pending
    request = app.request(app.snapshot["version"])["jane"]
    original = records.body
    calls = []

    def change(*args, **kwargs):
        calls.append(1)
        return dict(original(*args, **kwargs), changing=len(calls))

    monkeypatch.setattr(records, "body", change)
    with pytest.raises(reviews.ReviewFailed):
        app.respond("jane", request)
    assert not (app.work / "files" / records.prefix(app.snapshot) / "jane-P3.json").exists()
