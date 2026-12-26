"""Run explicitly with a fresh ASEXEC_LIVE_DIR and signed-in Codex."""

import json
import os
from pathlib import Path

import pytest

from examples.google_docs_demo import docs, policy, records
from examples.google_docs_demo.acceptance import replay
from examples.google_docs_demo.google import Google
from examples.google_docs_demo.workflow import Workflow

pytestmark = pytest.mark.skipif(
    not os.getenv("ASEXEC_LIVE_DIR"), reason="Local Google account needed"
)


def test_i3_i4_i5_live():
    work = Path(os.environ["ASEXEC_LIVE_DIR"]).resolve()
    assert not (work / "session.json").exists(), "Choose a fresh integration directory"
    with Google() as g:
        app = Workflow(work, g)
        replay(app, until=1, source=os.getenv("ASEXEC_SOURCE"))
        d = app.state
        g.call(
            "update_file",
            fileId=d["doc"],
            name="AsExec disposable integration " + d["experiment"][:8],
        )
        original = app.read()
        concurrent = app.read()
        note = "\n🧪 Nørth • unrelated notes"
        pos = len(original.text)
        first = original.replace(g, [(pos, pos, note)])
        assert first.rev != concurrent.rev
        with pytest.raises(ValueError, match="revision changed"):
            concurrent.edit(g, docs.PLAN, "This stale write must be refused")
        assert app.read().text.endswith(note)

        # The target's characters are unchanged, but a link in author text needs review.
        pos = first.text.index("Epoch", first.regions()[docs.PLAN][0])
        start = 1 + docs.units(first.text[:pos])
        span = dict(tabId=first.tab, startIndex=start, endIndex=start + len("Epoch"))
        change = dict(range=span, fields="link", textStyle={"link": {"url": d["doc_url"]}})
        g.batch(d["doc"], first.rev, [{"updateTextStyle": change}])
        with pytest.raises(ValueError, match="linked inputs"):
            app.sync()
        linked_draft = app.read()
        assert linked_draft.text == first.text and linked_draft.links
        g.batch(d["doc"], linked_draft.rev, [{"updateTextStyle": dict(change, textStyle={})}])
        replay(app, until=3)
        s = app.snapshot
        assert s["proposal"]["contact"] == "live" and len(s["register"]) >= 13
        req = app.request(policy.LIVE)
        for actor in ("pat", "taylor"):
            app.respond(actor, req[actor], approve=actor == "pat")
        files = app.publish()
        assert files == app.publish() and len(files) == 4
        result = app.check()
        records.save(work / "check.json", result)
        assert not result["ready"] and result["statuses"]["taylor"] == "rejected"
        assert result["statuses"]["pat"] == "approved" and len(result["restored"]) == 4
        assert all(r["ok"] for r in result["asexec_checks"].values())
        assert len(g.private(d["folder"])["permissions"]) == 1
        page = app.read()
        parts = {key: page.part(key) for key in page.regions()}
        parts[docs.EVIDENCE] = "Signed refusal 🧪  •  Taylor record"
        url = files[records.prefix(s) + "taylor.json"]["url"]
        linked = page.render(g, parts, {"Taylor record": url})
        assert linked.text.endswith(note) and linked.links[-1][2] == url
        edited = linked.edit(g, docs.PLAN, policy.clone_edit(linked.part(docs.PLAN)))
        assert edited.text.endswith(note) and edited.part(docs.REGISTER) == s["text"]
        candidate = app.sync()
        assert candidate["proposal"]["contact"] == "clone" and candidate["diff"]
        assert not app.check()["ready"] and candidate["version"] == policy.CLONE
        records.save(work / "integration-readback.json", app.read().raw)
        assert json.loads((work / "manifest.json").read_bytes()) == files

        # Separate negative branch. The main acceptance document ends at step seven.
        app.accept("john", policy.digest(candidate))
        text = (
            candidate["plan"]
            + "\nProposed change. Enable live internet access. "
            + ("Require a second independent auditor to review every action.")
        )
        app.read().edit(g, docs.PLAN, text)
        changed = app.sync()
        assert changed["version"].endswith("v3") and changed["issues"]
        assert records.assigned(changed)["P2"] == ["external"]
        with pytest.raises(ValueError, match="Review required"):
            app.accept("john", policy.digest(changed))
        assert not app.check()["ready"]
        records.save(work / "integration-exposure.json", app.read().raw)
