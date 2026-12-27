"""Review before acceptance. User-authored structure supplies no signing authority."""

from copy import deepcopy

import pytest

from examples.google_docs_demo import docs, policy
from examples.google_docs_demo.acceptance import replay
from examples.google_docs_demo.workflow import runtime


def survey(plan, previous=None, proposed=None):
    return dict(
        promises=[
            dict(
                id="P1",
                clauses=["L1"],
                commitment="Check equipment",
                actors=[],
                evidence="Inspection log",
                applies="Before departure",
            )
        ],
        issues=[],
        summary="Equipment review",
        contact="unknown",
        affected=["P1"],
        covered_edits=[],
    )


def test_first_read_publishes_before_approval(app):
    replay(app, until=1)
    proposal = app.sync()
    page = app.read()
    assert page.part(docs.REGISTER) == proposal["text"] and "Proposed" in page.part(docs.UPDATE)
    assert "No requests" in page.part(docs.RECORDS)
    assert not app.current["requests"] and not app.current.get("review")
    assert not app.check()["ready"]
    with pytest.raises(ValueError, match="Unreviewed"):
        app.request(proposal["version"])
    assert app.sync() == proposal and app.read().rev == page.rev


def test_unstructured_doc_has_no_implicit_asexec_authority(app):
    replay(app, until=1)
    app.google.text = "Before departure, check equipment. 🛶"
    app.agent = survey
    s = app.sync()
    page = app.read()
    assert "Unassigned" in page.part(docs.REGISTER)
    assert page.part(docs.PLAN) == "Before departure, check equipment. 🛶"
    assert len(s["register"]) == 1 and s["issues"]
    assert "agents" not in s["scenario_setup"]
    with pytest.raises(ValueError, match="Review required"):
        app.accept("john", policy.digest(s))
    page.edit(app.google, docs.REGISTER, s["text"].replace("Unassigned", "Pat Example"))
    new = app.sync()
    assert new["content"] != s["content"] and new["number"] == s["number"] + 1
    assert not app.check()["ready"] and "Pat Example" in app.read().part(docs.REGISTER)
    with pytest.raises(PermissionError):
        app.launch()
    assert not (app.work / "runs").exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", "P0"),
        ("commitment", "one\ntwo"),
        ("clauses", ["L99"]),
        ("actors", ["new|role"]),
        ("evidence", ""),
    ],
)
def test_flexible_malformed_response_rejected(field, value):
    data = survey("Survey")
    data["promises"][0][field] = value
    with pytest.raises(ValueError):
        policy.review_candidates("Survey", data)


def test_flexible_source_coverage():
    response = survey("Survey")
    assert "C11" not in str(policy.review_candidates("Survey in Room C11.", response))
    reasons = policy.review_candidates("Survey\nC11. Inspections required.", response)
    assert "C11" in str(reasons)
    response["promises"] *= 2
    with pytest.raises(ValueError, match="Duplicate"):
        policy.review_candidates("Survey", response)


def test_preapproval_duty_edit_blocks_old_token(app):
    replay(app, until=1)
    first = app.sync()
    app.read().edit(app.google, docs.REGISTER, first["text"].replace("Pat Example", "Jane Doe"))
    second = app.sync()
    assert second["issues"] and second["number"] > first["number"]
    with pytest.raises(ValueError):
        app.accept("john", policy.digest(first))


def test_named_breaks_survive_arbitrary_heading_labels(app):
    replay(app, until=1)
    page = app.read()
    raw = deepcopy(page.raw)
    tab = raw["tabs"][0]
    text = page.text
    for i, key in reversed(list(enumerate(docs.DRAFT))):
        start, end = page.markers()[key]
        text = text[:start] + "Label 🧪 " + str(i) + text[end:]
    tab["body"]["content"][0]["paragraph"]["elements"][0]["textRun"]["content"] = text + "\n"
    tab["namedRanges"] = {}
    for i, key in enumerate(docs.DRAFT):
        prefix = "Label 🧪 " + str(i)
        pos = text.index(prefix)
        pos = pos - 1 if key == docs.NOTES else pos + len(prefix)
        start = 1 + docs.units(text[:pos])
        mark = dict(startIndex=start, endIndex=start + 1)
        tab["namedRanges"][f"risk.section.{docs.FULL.index(key)}"] = dict(
            namedRanges=[dict(ranges=[mark])]
        )
    assert docs.Page(raw).inputs() == page.inputs()
    tab["namedRanges"].pop("risk.section.1")
    with pytest.raises(ValueError):
        docs.Page(raw).inputs()


def test_different_paragraph_order_keeps_controls_and_requires_new_signatures(ready):
    original = ready.snapshot
    plan = original["plan"]
    lines = plan.splitlines()
    left = next(i for i, line in enumerate(lines) if line.startswith("C1."))
    lines[left], lines[left + 1] = lines[left + 1], lines[left]
    reordered = "\n".join(lines)
    assert policy.profile(reordered) == "clone"
    ready.read().edit(ready.google, docs.PLAN, reordered)
    assert not ready.check()["ready"]
    changed = ready.sync()
    assert not changed["issues"] and changed["content"] != original["content"]
    assert changed["previous"] == policy.digest(original)
    assert not ready.current["requests"]
    assert policy.profile(reordered + "\nAlso allow outward access.") == "unknown"


def test_extraction_rules_are_part_of_approved_runtime(tmp_path, monkeypatch):
    from examples.google_docs_demo import workflow

    monkeypatch.setattr(workflow, "HERE", tmp_path)
    before = runtime()
    (tmp_path / "extract.md").write_text("new instructions")
    assert before != runtime()


def test_missing_proposal_after_publication_needs_review(app):
    replay(app, until=1)
    draft = app.google.text
    app.sync()
    app.google.text = draft
    with pytest.raises(ValueError, match="missing register"):
        app.sync()


def test_repeat_edits_cannot_wash_out_unreviewed_changes(app):
    replay(app, until=1)
    initial = app.sync()
    altered = initial["text"].replace("Review risk plan", "Require another audit")
    app.read().edit(app.google, docs.REGISTER, altered)
    assert app.sync()["issues"]
    app.read().edit(app.google, docs.PLAN, policy.clone_edit(initial["plan"]))
    assert app.sync()["issues"]


def test_nested_tab_cannot_hide_duties(app):
    replay(app, until=1)
    doc = app.read().raw
    doc["tabs"][0]["childTabs"] = [{"tabId": "hidden"}]
    with pytest.raises(ValueError, match="tab"):
        docs.Page(doc)


@pytest.mark.parametrize(
    "draft,actor",
    [
        ("Before opening, the CEO must approve the plan. Name to follow.", "pat"),
        ("Joanne must check the props.", "Ann"),
        ("Before the show, inspect the sleeve.", "Lee"),
        ("Check the props.", "external"),
    ],
)
def test_review_does_not_invent_a_demo_owner(draft, actor):
    _, job = policy.task(draft)
    assert job["source_names_only"] and not {"names", "roles", "fictional_signers"} & job.keys()
    response = survey(draft)
    response["promises"][0]["actors"] = [actor]
    with pytest.raises(ValueError, match="absent"):
        policy.review_candidates(draft, response)


def test_named_owner_that_matches_a_demo_id_stays_literal(app):
    replay(app, until=1)
    app.google.text = "john must check equipment."
    response = survey(app.google.text)
    response["promises"][0]["actors"] = ["john"]
    app.agent = lambda *_: response
    snapshot = app.sync()
    assert snapshot["issues"] and not app.current["requests"]
    assert "john  |" in app.read().part(docs.REGISTER)
    assert "John Smith" not in snapshot["text"]


def test_long_notice_prioritizes_deletions_and_groups_missing_signers():
    ids = ["P1", "P3", "P4"]
    missing = [f"{pid} needs an authorized signer." for pid in ids]
    snapshot = dict(
        issues=missing + ["Which check applies? " * 30, "Review missing duties P2"],
        register=[dict(id=pid, actors=[]) for pid in ids],
    )
    summary = docs.review_notice(snapshot)
    assert all(summary.count(pid) == 1 for pid in [*ids, "P2"])
    assert len(summary) < 190 and len(snapshot["issues"]) == 5
