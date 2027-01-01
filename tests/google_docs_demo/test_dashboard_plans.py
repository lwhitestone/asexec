"""Guard document writes and the distinction between source and generated text."""

from copy import deepcopy

import pytest

from examples.dashboard import board, plans
from examples.google_docs_demo import docs, policy

PLAN = "Risk plan 🌍\n\nC1 Approve the drill\nPat must sign.\nEvidence • Approval\nC2 Test alarm"


class Client:
    def __init__(self):
        self.text = {"source": PLAN}
        self.calls = []
        self.editable = True
        self.fail = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self, doc):
        if self.fail == "read":
            raise OSError
        content = self.text[doc] + "\n"
        tab = dict(
            tabId="t.0",
            body=dict(
                content=[dict(paragraph=dict(elements=[dict(textRun=dict(content=content))]))]
            ),
        )
        raw = dict(documentId=doc, tabs=[tab])
        if self.editable or doc != "source":
            raw["revisionId"] = "rev"
        return raw

    def call(self, method, **args):
        self.calls.append(method)
        if method == "search":
            return dict(results=[dict(id="copy")] if "copy" in self.text else [])
        assert method == "copy_file" and args["parent_folder"] == "root"
        self.text["copy"] = self.text["source"]
        return dict(success=True, id="copy")

    def private(self, doc):
        assert doc == "copy"
        self.calls.append("private")
        if self.fail == "shared":
            raise PermissionError

    def batch(self, doc, rev, requests):
        self.calls.append("write")
        if self.fail == "conflict":
            raise OSError
        assert rev == "rev" and len(requests) == 1
        insert = requests[0]["insertText"]
        assert insert["location"] == dict(tabId="t.0", index=docs.units(self.text[doc]) + 1)
        self.text[doc] += insert["text"]
        if self.fail == "lost":
            raise OSError


@pytest.fixture
def setup(monkeypatch):
    client = Client()
    monkeypatch.setattr(plans.google, "Google", lambda: client)
    run = dict(
        id="run",
        title="Drill",
        demo=True,
        doc="source",
        version=1,
        plan=policy.digest(PLAN),
        rows=[board.make_row("P1", "Pat must sign.", "approval", ["Pat"], "", ["C1"])],
    )
    return client, run, {}


def test_passages():
    found = plans.passages(PLAN)
    assert found["C1"] == "C1 Approve the drill\nPat must sign.\nEvidence • Approval"
    assert found["L4"] == "Pat must sign." and "L2" not in found
    assert "C2" not in found["C1"]


def test_repeated_label_shows_the_complete_clause():
    """A guide that quotes C1 and C2 first must not pour its text into the real clauses."""
    guide = "C1 Short.\nC2 Shorter.\n2. Open the guide\nC2 Shorter.\nMany more steps\n"
    clause = "C2 Obtain consent\nPat must ask.\nEvidence • Signed consent"
    found = plans.passages(guide + PLAN + "\n" + clause + "\nAnything else")
    assert found["C1"] == plans.passages(PLAN)["C1"]
    assert found["C2"] == clause
    assert found["L2"] == "C2 Shorter."
    assert "Many more steps" in plans.passages(guide)["C2"]


@pytest.mark.parametrize("editable", [False, True])
def test_publication(setup, editable):
    client, run, history = setup
    client.editable = editable
    target = "source" if editable else "copy"
    plans.publish(run, history)
    assert run["publication"]["document"] == target
    assert "Accepted promises" in client.text[target]
    plans.publish(run, history)
    run["version"] += 1
    plans.publish(run, history)
    assert client.calls.count("write") == 2
    assert client.calls.count("copy_file") == int(not editable)
    if not editable:
        assert client.text["source"] == PLAN
        assert client.calls.count("private") == 2
    assert plans.original(client.text[target], history[target]) == PLAN
    extra = "\nC3 Check the exits.\n\nAsExec · authored note"
    assert plans.original(client.text[target] + extra, history[target]) == PLAN + extra
    changed = client.text[target].replace("Pat must sign.", "Pat may sign.")
    assert plans.original(changed, history[target]) != PLAN


@pytest.mark.parametrize("failure", ["conflict", "read", "shared", "lost"])
def test_no_fallback_on_error(setup, failure):
    client, run, history = setup
    client.fail = failure
    client.editable = failure != "shared"
    with pytest.raises(policy.RuleError):
        plans.publish(deepcopy(run), deepcopy(history))
    assert client.calls.count("copy_file") == int(not client.editable)
    assert "publication" not in run
    if failure == "lost":
        client.fail = None
        plans.publish(run, history)
        assert client.calls.count("write") == 1
    else:
        assert client.text["source"] == PLAN
