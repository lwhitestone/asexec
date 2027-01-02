"""Offline tests inject only the Google boundary and model output."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from examples.google_docs_demo import policy, reviews  # noqa: E402
from examples.google_docs_demo.acceptance import replay  # noqa: E402
from examples.google_docs_demo.workflow import Workflow  # noqa: E402


class Memory:
    def __init__(self):
        self.text = ""
        self.revision = 1
        self.files = {}
        self.links = []

    def ensure(self, parent, title, mime=None):
        return {"id": title, "url": "https://example.org/" + title}

    def private(self, key):
        return {"id": key, "url": "https://example.org/" + key}

    def inventory(self, folder):
        return {k: self.private(k) for k in self.files}

    def upload(self, folder, files):
        assert not self.files.keys() & files.keys()
        self.files.update(files)

    def download(self, item, pdf=False):
        return b"pdf" if pdf else self.files[item["id"]]

    def download_all(self, items):
        return {key: self.download(item) for key, item in items.items()}

    def read(self, key):
        at = 0
        runs = []

        def append(s, url=None):
            if s:
                runs.append(
                    {"textRun": {"content": s, "textStyle": {"link": {"url": url}} if url else {}}}
                )

        for start, end, url in sorted(self.links):
            append(self.text[at:start])
            append(self.text[start:end], url)
            at = end
        append(self.text[at:] + "\n")
        return dict(
            documentId=key,
            revisionId=str(self.revision),
            tabs=[dict(tabId="tab", body={"content": [{"paragraph": {"elements": runs}}]})],
        )

    def batch(self, key, rev, requests):
        if rev != str(self.revision):
            raise ValueError("Stale revision")

        def offset(i):
            return len(self.text.encode("utf-16-le")[: (i - 1) * 2].decode("utf-16-le"))

        def bounds(op):
            r = op["range"]
            return offset(r["startIndex"]), offset(r["endIndex"])

        self.links = []
        # This text-only double retains the logical register. Native cell rendering
        # and named ranges are exercised separately and against the live adapter.
        for i, op in enumerate(requests):
            if "insertTable" in op:
                start = i - 1 if "deleteContentRange" in requests[i - 1] else i - 3
                assert "deleteContentRange" in requests[start]
                requests = requests[:start]
                break
        for r in requests:
            if "deleteContentRange" in r:
                a, b = bounds(r["deleteContentRange"])
                self.text = self.text[:a] + self.text[b:]
            elif "insertText" in r:
                op = r["insertText"]
                i = offset(op["location"]["index"])
                self.text = self.text[:i] + op["text"] + self.text[i:]
            elif "updateTextStyle" in r and r["updateTextStyle"]["textStyle"].get("link"):
                op = r["updateTextStyle"]
                self.links.append((*bounds(op), op["textStyle"]["link"]["url"]))
        self.revision += 1


def proposal(plan, previous=None, proposed=None):
    promises = [
        dict(
            id=k,
            clauses=c.split(),
            commitment="Review " + label,
            actors=actors.split(),
            applies=policy.CONDITIONS.get(k, "Before each launch"),
            evidence=policy.EVIDENCE[k],
        )
        for k, (label, c, actors) in policy.TOPICS.items()
    ]
    return dict(
        promises=promises,
        covered_edits=[],
        contact=policy.profile(plan),
        issues=[],
        affected=list(policy.TOPICS),
        summary="Reassess the target",
    )


@pytest.fixture
def app(tmp_path, monkeypatch):
    def clean(step, source, candidate):
        if step == "evidence":
            return reviews.EvidenceReview(missing=[])
        if step == "proposal":
            return reviews.Revision(
                unchanged=True,
                problem="",
                upsert=[],
                remove=[],
                issues=None,
                summary=None,
                contact=None,
                covered_edits=None,
                affected=None,
            )
        return reviews.Verdict(unchanged=True, problem="")

    monkeypatch.setattr(reviews, "inspect", clean)
    return Workflow(tmp_path / "demo", Memory(), proposal)


@pytest.fixture
def pending(app):
    replay(app, until=5)
    return app


@pytest.fixture
def ready(pending):
    replay(pending, until=6)
    return pending
