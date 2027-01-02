"""Live smoke test. Run as a script with the team extra and Playwright Chromium."""

import asyncio
import json
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from playwright.async_api import async_playwright

from asexec import keys
from examples.dashboard import board, team

LINK = "https://docs.google.com/document/d/test-document-1234567890/edit"


def serve_fixture():
    """Use the normal authenticated gateway with isolated document and model reads."""
    from test_board import model_response

    from examples.google_docs_demo import policy

    source = Path(sys.argv.pop(1))
    board.read_plan = lambda doc: source.read_text()

    def ask(*args, **kw):
        # The test holds or fails one draft by creating a file.
        while source.with_name("hold").exists():
            time.sleep(0.05)
        policy.require(not source.with_name("fail").exists(), "The agent is not signed in.")
        return model_response(*args, **kw)

    policy.ask = ask
    team.main()


async def arrows(page):
    """Left and right follow the list as it is sorted and filtered, and stop at its ends."""
    listed = "[...main.querySelectorAll('tr[data-id]')].map((tr) => tr.dataset.id)"
    seen = set()
    for setup in (None, '[data-sort="promise"]', '[data-sort="promise"]', '[data-filter="before"]'):
        if setup:
            await page.click(setup)
        order = await page.evaluate(listed)
        seen.add(tuple(order))
        await page.click(f'tr[data-id="{order[0]}"]')
        if len(order) == 1:
            assert not await page.locator(".walk").count()
            await page.click("#close")
            continue
        path = [*range(len(order)), len(order) - 1, *reversed(range(len(order) - 1)), 0]
        for n, at in enumerate(path):
            if n:
                forward = n <= len(order)
                await page.keyboard.press("ArrowRight" if forward else "ArrowLeft")
            title = await page.inner_text("#panelTitle")
            assert title.endswith(order[at]), (setup, order, n, title)
            assert await page.inner_text(".walk small") == f"{at + 1} of {len(order)}"
            assert await page.locator("tr.picked").get_attribute("data-id") == order[at]
        assert await page.is_disabled("#previousPromise")
        await page.click("#nextPromise")
        assert (await page.inner_text("#panelTitle")).endswith(order[1])
        await page.click("#close")
    assert len(seen) > 2, seen


async def own_key(root, browser, url, command, call):
    """Add a real person by name. They sign with one click, also after their key is replaced."""
    subprocess.run([*command, "grant", "Sky", "--out", root / "sky"], check=True)
    context = await browser.new_context()
    page = await context.new_page()
    page.set_default_timeout(9000)
    await page.goto(url)
    await page.fill("input", (root / "sky").read_text().strip())
    await page.click("button")
    await page.click("#people")
    await page.click("#enroll")
    await page.fill("#personName", "Sky")
    await page.fill("#personTitle", "Lead")
    assert not await page.locator("input[type=file], #uploadKey, #newPair").count()
    await page.click("#save")
    await page.locator("dialog[open]").wait_for(state="hidden")
    promise = dict(phase="approval", names=["Sky"], clauses=["C1"])
    action = dict(
        kind="snapshot",
        operationId=uuid.uuid4().hex,
        title="Own key",
        source="C1 Sky signs.",
        promises=[dict(promise, text=text) for text in ("First", "Second")],
    )
    run = (await call("create_experiment", action=action))["run"]

    async def signed():
        rows = (await call("get_experiment", run=run))["rows"]
        return [s["status"] for p in rows for s in p["signers"]]

    async def sign():
        await page.click("#nextTask")
        assert not await page.locator("#chooseKey, #localKey").count()
        async with page.expect_response(
            lambda r: (r.request.post_data_json or {}).get("kind") == "decide"
        ) as reply:
            await page.click("#approveOne")
        assert (await reply.value).ok

    await page.goto(url + "/?run=" + run)
    await sign()
    assert await signed() == ["approved", "pending"]
    # The key file is lost. The page offers a new key and never asks for a file.
    for file in (root / "people").glob("sky*"):
        file.rename(root / file.name)
    await page.reload()
    await page.click("#nextTask")
    await page.click("#makeKey")
    await page.locator("dialog[open]").wait_for(state="hidden")
    await sign()
    assert (await signed()).count("approved") == 1
    await context.close()


async def placeholder(root, page, call):
    """A slow import shows at once, survives leaving and reloading, and never blocks the page."""
    hold, fail = root / "hold", root / "fail"

    async def add(title):
        await page.click("#home")
        await page.click("#newDoc")
        await page.fill("#docName", title)
        await page.fill("#docURL", "C1 Fake CEO signs.\nC2 Check the alarm.\nC3 Report.")
        await page.click("#extractPlan")
        # It imports in the main list, beside the other experiments.
        await page.locator(".import-row", has_text=title).wait_for()
        assert await page.locator("tr[data-id]:not(.import-row)").count()
        assert not await page.locator("dialog[open]").count()

    hold.touch()
    await add("Slow plan")
    await page.click(".import-row")
    await page.locator(".status.importing").wait_for()
    assert "up to 10 for longer plans" in await page.inner_text("main")
    await page.reload()
    await page.locator(".status.importing").wait_for()
    # Other work continues, and the list counts the plan under its stage.
    await page.click("#home")
    row = page.locator(".import-row", has_text="Slow plan")
    assert "Work needed before run" in await row.inner_text()
    await page.select_option("#scope", "pre")
    assert not await row.count()
    await page.select_option("#scope", "review")
    await row.click()
    await page.locator(".status.importing").wait_for()
    assert (await call("list_experiments"))["importing"] == ["Slow plan"]
    hold.unlink()
    # The same page turns into the experiment.
    await page.wait_for_selector("#openSigning")
    assert await page.evaluate("active.title + active.rows.length") == "Slow plan3"
    await page.click("#close")
    await arrows(page)
    assert (await call("list_experiments"))["importing"] == []
    # Someone who moved on gets a message and keeps their page.
    hold.touch()
    await add("Second plan")
    await page.click("#home")
    hold.unlink()
    await page.locator("#toast", has_text="Second plan is ready").wait_for()
    await page.locator("tr[data-id]:not(.import-row)", has_text="Second plan").wait_for()
    assert not await page.locator("dialog[open], .import-row").count()
    # A failure says why and keeps the plan for another try.
    hold.touch()
    await add("Third plan")
    fail.touch()
    hold.unlink()
    await page.locator(".import-row", has_text="Import failed").click()
    await page.locator(".status.failed", has_text="Import failed").wait_for()
    fail.unlink()
    await page.click("#retryImport")
    assert "Check the alarm" in await page.input_value("#docURL")
    await page.click("#extractPlan")
    await page.wait_for_selector("#openSigning")
    await page.click("#close")
    await page.click("#home")
    await page.locator(".import-row", has_text="Third plan").click()
    await page.click("#removeImport")
    await page.locator("h1", has_text="Experiments (").wait_for()
    assert not await page.locator(".import-row").count()


async def check(root, command, url, account):
    errors = []
    seen = set()
    elapsed = []
    token = (root / "agent").read_text().strip()
    async with (
        async_playwright() as pw,
        httpx.AsyncClient(headers={"Authorization": "Bearer " + token}, trust_env=False) as client,
        streamable_http_client(url + "/mcp", http_client=client) as (reader, writer, _),
        ClientSession(reader, writer) as session,
    ):
        await session.initialize()
        expected = {x.name for x in (await session.list_tools()).tools}
        assert expected == team.READS | set(team.TOOLS)

        async def call(tool, **kw):
            start = time.monotonic()
            result = await session.call_tool(tool, kw)
            assert not result.isError, (tool, result.content)
            seen.add(tool)
            elapsed.append(time.monotonic() - start)
            return result.structuredContent

        state = {}

        async def act(tool, kind, **kw):
            data = dict(kind=kind, operationId=uuid.uuid4().hex, **state, **kw)
            response = await call(tool, action=data)
            assert response["saved"]
            if response["run"]:
                state.update(run=response["run"], revision=response["revision"])

        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_default_timeout(9000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(url)
        await page.fill("input", (root / "browser").read_text().strip())
        await page.click("button")
        await page.wait_for_selector("#newDoc")
        assert "Fake CEO" in await page.inner_text("#who")
        keys.save(keys.generate()[0], str(root / "user"))
        await act(
            "manage_people",
            "upload",
            name="River",
            title="Reviewer",
            revision=0,
            file=json.loads((root / "user.pub").read_text()),
        )
        assert any(p["name"] == "River" for p in (await call("list_people"))["people"])
        await act(
            "create_experiment",
            "snapshot",
            title="QA safety check",
            source="C1 Test one replica.\nC2 Log its shutdown.",
            promises=[
                dict(
                    text="Approve one replica.",
                    phase="approval",
                    names=["Fake CEO"],
                    clauses=["C1"],
                )
            ],
        )
        rid = state["run"]
        await page.wait_for_selector("tr[data-id]")
        assert "QA safety check" in await page.inner_text("body")
        row = dict(text="Log shutdown", phase="post", names="Fake CEO", clauses="C2", need="Log")
        await act("manage_experiment", "updatePlan", title="QA review", reason="Correct title")
        await act("add_promise", "add", **row)
        # Watch one row in the open experiment. Neither side gets a reload or a new session.
        await page.click("tr[data-id]")
        live_row = page.locator('tr[data-id="P2"]')
        await live_row.filter(has_text="Log shutdown").wait_for()
        document_time = await page.evaluate("performance.timeOrigin")
        row.update(text="Record the shutdown time")
        await act("edit_promise", "edit", id="P2", reason="Clarify", **row)
        await live_row.filter(has_text=row["text"]).wait_for()
        await live_row.click()
        await page.click("#edit")
        assert await page.input_value("#text") == row["text"]
        browser_text = "Record the shutdown time in UTC"
        await page.fill("#text", browser_text)
        await page.fill("#reason", "Specify the time zone")
        await page.click("#save")
        await page.locator("dialog[open]").wait_for(state="hidden")
        from_browser = await call("get_promise", run=rid, promise="P2")
        assert from_browser["promise"]["text"] == browser_text
        # The edit and its automatic signature request are one save with two history entries.
        assert from_browser["revision"] == state["revision"] + 2
        assert from_browser["promise"]["signers"][0]["packets"]["promise"]
        state["revision"] = from_browser["revision"]
        history = await call("get_history", run=rid)
        edits = [e for e in history["events"] if e["kind"] == "edit"]
        assert [e["channel"] for e in edits] == ["MCP", "team browser"]
        assert edits[0]["account"] != edits[1]["account"]
        assert edits[0]["after"]["P2"]["text"] == edits[1]["before"]["P2"]["text"] == row["text"]
        assert edits[1]["after"]["P2"]["text"] == browser_text

        # An MCP edit during typing must not overwrite the draft or accept a stale save.
        await live_row.click()
        await page.click("#edit")
        await page.fill("#text", "Unsaved local draft")
        await page.fill("#reason", "Review still open")
        row["text"] = "Record the shutdown time in UTC and the log ID"
        await act("edit_promise", "edit", id="P2", reason="Cite log", **row)
        await page.wait_for_selector("#workspaceChanged")
        assert await page.input_value("#text") == "Unsaved local draft"
        await page.click("#save")
        await page.locator("#error", has_text="changed register").wait_for()
        await page.click("#close")
        await live_row.filter(has_text=row["text"]).wait_for()
        assert (await call("get_promise", run=rid, promise="P2"))["promise"]["text"] == row["text"]
        assert await page.evaluate("performance.timeOrigin") == document_time
        print(
            "P2 synchronized both ways without reload. Concurrent draft protected. Audit matches."
        )
        await act("delete_promise", "delete", id="P2", role="Fake CEO", reason="Check scope")
        await act("delete_promise", "withdrawDelete", id="P2")
        await act("comment", "comment", id="P2", note="Keep this check")
        seq = (await call("get_screen", screen="comments", run=rid))["items"][0]["seq"]
        await act(
            "comment", "editComment", commentSeq=seq, note="Keep shutdown check", reason="Clarify"
        )
        await act("comment", "deleteComment", commentSeq=seq, reason="Resolved")
        assert not (await call("get_screen", screen="comments", run=rid))["items"]
        # Saving already requested the signatures. Asking twice must not reset them.
        again = dict(
            kind="request",
            run=rid,
            revision=state["revision"],
            operationId=uuid.uuid4().hex,
            phase="promise",
            accept=True,
        )
        seen.add("request_signatures")
        reply = await session.call_tool("request_signatures", dict(action=again))
        assert reply.isError and "already requested" in reply.content[0].text
        assert (await call("get_screen", screen="pending", mine=True, run=rid))["total"] == 2
        packet = await call("get_signing_packet", run=rid, promise="P1", kind="promise")
        assert json.loads(packet["payload"])["title"] == "QA review"
        # Sign only once the open page shows the latest revision. Older ones are refused.
        await page.wait_for_function("(n) => active.revision === n", arg=state["revision"])
        await page.locator("#nextTask", has_text="Sign 2 promises").wait_for()
        view = await page.evaluate("active.messages['Fake CEO']")
        assert "the blue “Sign 2 promises” button" in view and f"{url}/?run={rid}" in view
        guest = await browser.new_page()
        await guest.goto(f"{url}/?run={rid}")
        await guest.fill("input", (root / "browser").read_text().strip())
        await guest.click("button")
        await guest.locator("#nextTask", has_text="Sign 2 promises").wait_for()
        await guest.close()
        await page.click("#nextTask")
        for _ in range(2):
            await page.click("#approveOne")
        await page.wait_for_selector(".status[data-pre=true]")
        run = await call("get_experiment", run=rid)
        assert run["pre"] and not run["post"]
        state["revision"] = run["revision"]
        await act("verify_experiment", "verifyPre")
        await act(
            "record_run",
            "beginPost",
            finished=board.timestamp(),
            reference="Isolated practice only",
        )
        await act(
            "submit_evidence",
            "report",
            phase="post",
            accept=True,
            entries=[
                dict(
                    id="P2",
                    outcome="fulfilled",
                    note="Replica shut down at 15:05 UTC according to the monitor log.",
                )
            ],
        )
        p = (await call("get_promise", run=rid, promise="P2"))["promise"]
        await act(
            "submit_signature",
            "decide",
            fakeChoice=dict(
                id="P2",
                kind="evidence",
                decision="approve",
                payload=p["signers"][0]["packets"]["evidence"],
            ),
        )
        await act("verify_experiment", "verifyPost")
        assert (await call("list_experiments"))["experiments"][0]["post"]
        events = (await call("get_history", run=rid, limit=100))["events"]
        assert len([e for e in events if e["kind"] == "decision"]) == 3
        assert {"team browser", "MCP"} <= {e["channel"] for e in events}
        assert (await call("get_activity", offset=0))["total"] >= len(events)
        await page.locator(".status[data-post=true]").wait_for()
        await page.click('tr[data-id="P2"]')
        await page.click("#deleteEvidence")
        await page.fill("#reason", "Withdraw inaccurate time")
        await page.click("#save")
        await page.locator("#panelTitle", has_text="Promise P2").wait_for()
        await page.click("#close")
        corrected = await call("get_experiment", run=rid)
        assert not corrected["post"] and not corrected["rows"][1]["note"]
        state["revision"] = corrected["revision"]
        await act(
            "submit_evidence",
            "result",
            id="P2",
            note="The new shutdown log shows 15:06 UTC.",
            outcome="fulfilled",
        )
        await act(
            "submit_evidence",
            "result",
            id="P2",
            note="The shutdown log records 15:07 UTC.",
            outcome="fulfilled",
            reason="Correct the minute",
        )
        await act("delete_evidence", "deleteEvidence", id="P2", reason="Log was withdrawn")
        assert not (await call("get_experiment", run=rid))["post"]
        await act("manage_experiment", "archive", reason="Practice done")
        await page.locator("#nextTask", has_text="Restore").wait_for()
        await act("manage_experiment", "restore", reason="Review")
        audit = await call("export_audit")
        assert any(
            e["kind"] == "deleteEvidence" and e["before"]["P2"]["note"]
            for e in audit["runs"][0]["events"]
        )
        await page.reload()
        await page.click("#planInfo")
        await page.click("#archivePlan")
        await page.fill("#reason", "Review later")
        await page.click("#save")
        await page.locator("#nextTask", has_text="Restore").wait_for()
        # A deleted experiment leaves the list but stays under Deleted.
        await page.click("#home")
        listed = page.locator(f'tr[data-id="{rid}"]')
        assert await listed.count() == 0
        await page.select_option("#scope", "deleted")
        await listed.click()
        await page.click("#nextTask")
        await page.fill("#reason", "Continue review")
        await page.click("#save")
        await page.locator("#nextTask", has_text="Record evidence").wait_for()
        await page.click("#home")
        made = await call(
            "create_experiment",
            action=dict(
                kind="snapshot",
                operationId=uuid.uuid4().hex,
                title="Browser plan",
                source="C1 Test a disconnected replica.",
            ),
        )
        await page.click(f'tr[data-id="{made["run"]}"]')
        await page.click("#planInfo")
        await page.click("#editPlan")
        await page.fill("#docName", "Browser revision")
        await page.fill("#reason", "Clarify")
        await page.click("#save")
        await page.locator("#crumb", has_text="Browser revision").wait_for()
        assert (await call("get_screen", screen="experiments", query="Browser revision"))[
            "total"
        ] == 1
        # Pasted text drafts promises at once, or later if an agent saved the plan without them.
        text = "C1 Fake CEO signs.\nC2 Check the alarm.\nC3 Report anomalies."
        for later in (False, True):
            await page.click("#home")
            if later:
                made = await call(
                    "create_experiment",
                    action=dict(
                        kind="snapshot",
                        operationId=uuid.uuid4().hex,
                        title="Saved plan",
                        source=text,
                    ),
                )
                await page.click(f'tr[data-id="{made["run"]}"]')
                await page.click("#planInfo")
                await page.click("#extract")
            else:
                await page.click("#newDoc")
                await page.fill("#docName", "Pasted plan")
                await page.fill("#docURL", text)
                await page.click("#extractPlan")
            # The import itself requests the signatures. Nothing is left to approve first.
            await page.wait_for_selector("#openSigning")
            assert not await page.is_visible("#requestBatch")
            assert await page.evaluate("active.rows.length") == 3
            assert await page.evaluate("active.rows.every((p) => p.promiseRequest)")
            await page.click("#close")
        await placeholder(root, page, call)
        # Exercise the URL-only action through real MCP and watch the open browser.
        source = root / "source.txt"
        text = "C1 Fake CEO signs.\nC2 Check the alarm.\nC3 Report anomalies."
        source.write_text(text)
        await page.click("#home")
        await page.click("#newDoc")
        # The name comes first, then one box for a link or the plan text, and one way to add it.
        fields = "[...drawer.querySelectorAll('input, textarea')].map((e) => e.id)"
        assert await page.evaluate(fields) == ["docName", "docURL"]
        assert await page.locator("#save").count() == 0
        await page.fill("#docURL", LINK)
        await page.fill("#docName", "Linked plan")
        await page.click("#extractPlan")
        await page.wait_for_selector("#openSigning")
        await page.click("#close")
        linked = await page.evaluate("active.id")
        source.write_text(text + "\nC4 Changed in the document.")
        updated = await call(
            "manage_experiment",
            action=dict(kind="updateSource", url=LINK, operationId=uuid.uuid4().hex),
        )
        assert updated["run"] == linked
        await page.locator(".heading .title", has_text="Register v2").wait_for()
        assert await page.evaluate("active.sources.C4") == "C4 Changed in the document."
        source.write_text(text + "\nC4 Updated from the browser.")
        await page.click("#home")
        await page.click("#newDoc")
        await page.fill("#docURL", LINK + "?tab=t.0")
        assert not await page.is_visible("#docName")
        await page.keyboard.press("Control+Enter")
        await page.wait_for_selector("#openSigning")
        await page.click("#close")
        assert await page.evaluate("active.id") == linked
        saved = await call("get_experiment", run=linked)
        assert saved["sources"]["C4"] == "C4 Updated from the browser."
        assert saved["version"] == 3
        await own_key(root, browser, url, command, call)
        # Switch to a fake person and back without a code, then sign out.
        me = (await page.inner_text("#who")).split(" · ")[0]
        for name in ("Fake CTO", me):
            await page.click("#who")
            async with page.expect_navigation():
                await page.click(f'[data-person="{name}"]')
            await page.wait_for_selector("#nextTask, #home")
            await page.wait_for_function("(n) => operator === n", arg=name)
        await page.click("#who")
        await page.click("#signOut")
        await page.wait_for_selector("input[name=token]")
        assert (await page.request.get(url + "/board")).status == 401
        subprocess.run([*command, "revoke", account], check=True)
        assert (await client.post(url + "/mcp", json={})).status_code == 401
        assert not errors, errors
        assert seen == expected
        await browser.close()
        print(
            len(seen),
            "tools. Browser sync, two signatures, evidence, logout and revocation passed.",
            "Slowest local tool (ms)",
            round(1000 * max(elapsed)),
        )


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        command = [
            sys.executable,
            "-m",
            "examples.dashboard.team",
            "--workspace",
            str(root / "board"),
        ]

        def cli(*args):
            return subprocess.check_output([*command, *args], text=True).strip()

        cli("init", "--practice")
        cli("grant", "Fake CEO", "--out", root / "browser")
        account = cli("grant", "Fake CEO", "--out", root / "agent")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        fixture = [
            sys.executable,
            __file__,
            str(root / "source.txt"),
            *command[3:],
            "serve",
            "--port",
            str(port),
            "--allow-doc",
            board.doc_id(LINK),
            "--keys",
            str(root / "people"),
        ]
        (root / "people").mkdir(mode=0o700)
        with subprocess.Popen(fixture) as server:
            try:
                for _ in range(160):
                    try:
                        if httpx.get(url, trust_env=False).status_code == 200:
                            break
                    except httpx.ConnectError:
                        time.sleep(0.05)
                asyncio.run(check(root, command, url, account))
            finally:
                server.terminate()


if __name__ == "__main__":
    if len(sys.argv) > 1:
        serve_fixture()
    else:
        main()
