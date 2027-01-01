"""AsExec practice replay. Run in the AsExec checkout with the team extra and Playwright."""

import argparse
import asyncio
import csv
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from playwright.async_api import async_playwright


def check(ok, message):
    if not ok:
        raise AssertionError(message)


def same(actual, expected, field):
    if actual != expected:
        raise AssertionError(
            f"{field} mismatch. Expected {str(expected)[:150]!r}, got {str(actual)[:150]!r}"
        )


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def write(name, value):
    (out / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


@asynccontextmanager
async def practice():
    # Only infrastructure setup uses the team CLI. No board edits or reads through the CLI.
    def team(*args):
        return [
            sys.executable,
            "-m",
            "examples.dashboard.team",
            "--workspace",
            str(out / "register"),
            *args,
        ]

    subprocess.run(team("init", "--practice"), check=True)
    for name in set(roles + [observer]):
        subprocess.run(
            team("grant", name, "--out", str(code(name)), "--days", "1"),
            check=True,
            stdout=subprocess.DEVNULL,
        )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with (out / "server.log").open("w") as log:
        proc = subprocess.Popen(team("serve", "--port", str(port)), stdout=log, stderr=log)
        try:
            for _ in range(200):
                check(proc.poll() is None, "Gateway stopped. See server.log.")
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                        break
                except OSError:
                    await asyncio.sleep(0.1)
            else:
                raise TimeoutError("Practice gateway did not start")
            yield f"http://127.0.0.1:{port}"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def code(name):
    return out / (name.replace(" ", "-") + ".code")


@asynccontextmanager
async def client(name):
    async with (
        httpx.AsyncClient(
            headers={"Authorization": "Bearer " + code(name).read_text().strip()},
            trust_env=False,
            timeout=45,
        ) as h,
        streamable_http_client(url + "/mcp", http_client=h) as (r, w, _),
        ClientSession(r, w) as c,
    ):
        await c.initialize()

        async def call(tool, **kw):
            if MODE == "UI" or name == observer:
                check(
                    tool
                    in {
                        "get_history",
                        "list_experiments",
                        "list_people",
                        "get_experiment",
                        "get_screen",
                        "get_promise",
                    },
                    "Observer cannot edit",
                )
            response = await c.call_tool(tool, kw)
            check(not response.isError, f"{tool} failed: " + str(response.content)[:350])
            return response.structuredContent

        yield call


async def login(name):
    ctx = await browser.new_context(viewport={"width": 1540, "height": 980})
    page = await ctx.new_page()
    page.set_default_timeout(12000)
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    await page.goto(url)
    await page.fill("input[name=token]", code(name).read_text().strip())
    await page.click("button")
    await page.wait_for_selector("#newDoc")
    check(name in await page.inner_text("#who"), "Wrong browser account")
    return page


def assignments(stage):
    return {
        (pid, name)
        for pid, x in rows.items()
        if stage == "promise" or stage == x["phase"]
        for name in x["names"]
    }


def validate_packet(d, pid, name, kind):
    for key, expected in dict(
        run=rid, title=title, signer=name, kind=kind, fakeSigner=True, plan=plan_hash
    ).items():
        same(d[key], expected, f"{pid} packet {key}")
    same(d["promise"], dict(rows[pid], id=pid), f"{pid} packet")
    check("administratorFor" not in d, "Administrator coverage is forbidden")
    if kind == "evidence":
        same(d["outcome"], "fulfilled", pid + " outcome")
        same(d["note"], "SIMULATED · " + notes[pid], pid + " signed note")
        if rows[pid]["phase"] == "post":
            same(d["runRecord"]["reference"], reference, "run reference")


async def history():
    result = []
    while True:
        part = await read("get_history", run=rid, offset=len(result), limit=100)
        result.extend(part["events"])
        if len(result) == part["total"]:
            return result
        check(part["events"], "Truncated history")


async def screen(name, **kwargs):
    return await read("get_screen", screen=name, run=rid, limit=100, **kwargs)


async def click(page, selector):
    """Observe the save the application sends when this control is clicked."""
    return await saved(page, lambda: page.click(selector))


async def saved(page, act):
    async with page.expect_response(
        lambda r: (
            r.url == url + "/board"
            and r.request.method == "POST"
            and (r.request.post_data_json or {}).get("kind") != "activity"
        )
    ) as response:
        await act()
    resp = await response.value
    check(resp.ok, "Dashboard rejected edit: " + str((await resp.json()).get("error")))
    data = await resp.json()
    await page.locator(".agent-progress").first.wait_for(state="hidden")
    return data["view"]["runs"][0]


# Read only rendered HTML. Check both the pill text and the pass styling.
DOM = """() => ({
  title:document.querySelector('.heading h1')?.textContent,
  status:[document.querySelector('.status strong')?.textContent,
      document.querySelector('.status')?.classList.contains('passed')],
  rows:[...document.querySelectorAll('#body tr[data-id]')].map(r=>({
    id:r.dataset.id, text:r.cells[1].title, note:r.querySelector('.snippet')?.textContent || '',
    names:[3,6].map(i=>[...r.cells[i].querySelectorAll('.signature-name')]
       .map(e=>e.textContent).join(', ')),
    times:[3,6].map(i=>[...r.cells[i].querySelectorAll('.receipt time')].map(e=>
      [e.parentElement.querySelector('.signature-name').textContent,e.getAttribute('datetime')]).sort()),
    pending:[3,6].map(i=>r.cells[i].innerText.includes('Pending'))
  }))
})"""


async def rendered(page, run):
    deadline = time.monotonic() + 5
    while True:
        ui = await page.evaluate(DOM)
        try:
            same(ui["title"], title, "visible title")
            same(
                ui["status"],
                ["All done", True]
                if run["post"]
                else ["Run ended. Not finished yet", False]
                if run.get("finished")
                else ["OK to run now", True]
                if run["pre"] and run.get("readyCheck")
                else ["Almost ready", False]
                if run["pre"]
                else ["Don’t run yet", False],
                "visible status",
            )
            same(len(ui["rows"]), len(run["rows"]), "visible row count")
            byid = {p["id"]: p for p in ui["rows"]}
            for p in run["rows"]:
                q = byid[p["id"]]
                same(q["text"], p["text"], p["id"] + " visible text")
                same(q["note"], p["note"], p["id"] + " visible evidence")
                for i, k in enumerate(("at", "resultAt")):
                    if i and p["phase"] == "approval":
                        continue
                    same(
                        q["names"][i],
                        ", ".join(s["name"] for s in p["signers"]),
                        p["id"] + " displayed signers",
                    )
                    same(
                        q["times"][i],
                        sorted([s["name"], s[k]] for s in p["signers"] if s.get(k)),
                        p["id"] + " displayed receipt times",
                    )
                    kind = "evidence" if i else "promise"
                    same(
                        q["pending"][i],
                        any(kind in s["packets"] for s in p["signers"]),
                        p["id"] + " pending " + kind,
                    )
            return
        except (AssertionError, KeyError):
            if time.monotonic() > deadline:
                raise
            await asyncio.sleep(0.08)


async def checkpoint(label, page, view, revision=None):
    global plan_hash, rev, current

    # Read the independent MCP projections and compare them to the dashboard's normal load/save.
    run = await read("get_experiment", run=rid)
    check(run["revision"] > rev, "No new revision")
    if revision is not None:
        same(run["revision"], revision, "save acknowledgement")
    same(view["id"], rid, "experiment ID")
    for field in run:
        same(view.get(field), run[field], f"UI/MCP {field}")
    same(run["title"], title, "title")
    same(run["sourceText"], source, "original source")
    if plan_hash is None:
        plan_hash = run["plan"]
    same(run["plan"], plan_hash, "source hash")
    check(not run.get("sourceChanged"), "Source changed")
    same([x["id"] for x in run["rows"]], list(rows)[:created], "stored promise IDs")
    expected_pending = set()
    for p in run["rows"]:
        pid = p["id"]
        spec = rows[pid]
        for field in ("text", "clauses", "phase", "need"):
            same(p[field], spec[field], pid + " " + field)
        same([s["name"] for s in p["signers"]], spec["names"], pid + " roles")
        has_note = spec["phase"] in reports
        same(p["note"], "SIMULATED · " + notes[pid] if has_note else "", pid + " note")
        same(p["outcome"], "fulfilled" if has_note else "", pid + " outcome")
        if has_note:
            check(p["record"]["simulated"], "Expected practice evidence")
        for s in p["signers"]:
            name = s["name"]
            for kind in ["promise", "evidence"]:
                chosen = (pid, name, kind) in signed
                receipt = s.get(kind + "Receipt")
                same(bool(receipt), chosen, f"{pid} {name} {kind} receipt")
                if chosen:
                    same(receipt["submittedBy"], name, "signer identity")
                    same(receipt["decision"], "approve", "decision")
                    check(not receipt.get("administrator"), "Unexpected proxy signature")
                    validate_packet(json.loads(receipt["payload"]), pid, name, kind)
                    same(
                        s["at" if kind == "promise" else "resultAt"],
                        receipt["at"],
                        "signature time",
                    )
                elif requested if kind == "promise" else has_note:
                    expected_pending.add((pid, name, kind))
            same(
                s["status"],
                "approved" if (pid, name, "promise") in signed else "pending",
                pid + " promise state",
            )
            same(
                s["result"],
                "fulfilled" if (pid, name, "evidence") in signed else "",
                pid + " evidence state",
            )
    todo = await screen("pending")
    same(
        {(x["id"], x["signer"], x["kind"]) for x in todo["items"]},
        expected_pending,
        "pending requests",
    )
    same(todo["total"], len(expected_pending), "pending count")
    checks = await screen("checks")
    same(checks["revision"], run["revision"], "checks revision")
    promises_done = all((p, n, "promise") in signed for p, n in assignments("promise"))
    before = promises_done and all((p, n, "evidence") in signed for p, n in assignments("before"))
    after = (
        finished and before and all((p, n, "evidence") in signed for p, n in assignments("post"))
    )
    if not created:
        before = False
    same((run["pre"], run["post"]), (before, after), "expected gates")
    same((checks["pre"], checks["post"]), (before, after), "MCP check gates")
    same(bool(run.get("finished")), finished, "finish time present")
    if finished:
        same(run["runRecord"]["reference"], reference, "run reference")
        check(
            datetime.fromisoformat(run["finished"]) >= datetime.fromisoformat(run["readyCheck"]),
            "Finish before readiness",
        )
    events = await history()
    same(view["events"], events, "full event log")
    decisions = [e for e in events if e["kind"] == "decision"]
    same(len(decisions), len(signed), "audit decision count")
    channel = "MCP" if MODE == "MCP" else "team browser"
    check(all(e.get("channel") == channel for e in events), "Unexpected edit channel")
    for e in decisions:
        same(
            e["actor"],
            json.loads(e["receipt"]["payload"])["signer"],
            "account vs signer",
        )
    same(
        len({e["account"] for e in decisions}),
        len({name for _, name, _ in signed}),
        "separate accounts",
    )
    await rendered(page, run)
    check(not errors, "Browser errors: " + str(errors))
    rev = run["revision"]
    current = run
    result = dict(
        step=label,
        revision=rev,
        rows=created,
        signatures=len(signed),
        pending=todo["total"],
        ready=before,
        complete=after,
        events=len(events),
        result="PASS",
    )
    with (out / "sync.jsonl").open("a") as f:
        print(json.dumps(result), file=f)
    print(
        f"PASS {rev:3} {label}  pending={todo['total']} ready={before} complete={after}",
        flush=True,
    )


async def mcp_change(name, tool, kind, label, **kw):
    global rid, step
    step = label
    action = dict(kind=kind, operationId=uuid.uuid4().hex, **kw)
    if rid:
        action.update(run=rid, revision=rev)
    # An already open browser must receive the change through its own polling.
    deadline = time.monotonic() + 12
    result = await clients[name](tool, action=action)
    check(result["saved"], "Save not confirmed")
    if not rid:
        rid = result["run"]
    same(result["run"], rid, "MCP run")
    while True:
        resp = await asyncio.wait_for(updates.get(), max(0.01, deadline - time.monotonic()))
        data = await resp.json()
        view = next((x for x in data["runs"] if x["id"] == rid), None)
        if view and view["revision"] >= result["revision"]:
            break
    if not rev:
        await watcher.click('tr[data-id="' + rid + '"]')
    same(await watcher.evaluate("performance.timeOrigin"), origin, "Observer reloaded")
    await checkpoint(label, watcher, view, result["revision"])


async def ui_change(page, selector, label):
    global rid, step
    step = label
    view = await click(page, selector)
    if not rid:
        rid = view["id"]
    await checkpoint(label, page, view)


async def open_as(name):
    p = await login(name)
    await p.click('tr[data-id="' + rid + '"]')
    await rendered(p, current)
    # This person's promises stay on top with a label, signed or not, also after sorting.
    mine = {i for i, x in rows.items() if name in x["names"]} & {x["id"] for x in current["rows"]}
    for sort in ("", "promise", "promiseSignatures", "promiseSignatures"):
        if sort:
            await p.click(f'[data-sort="{sort}"]')
        shown = await p.evaluate(
            "[...document.querySelectorAll('#body tr[data-id]')]"
            ".map((r) => [r.dataset.id, r.cells[3].innerText.includes('Yours')])"
        )
        same({i for i, label in shown if label}, mine, "promises labeled as yours")
        if sort != "promise":
            same({i for i, _ in shown[: len(mine)]}, mine, "yours on top")
    return p


async def import_plan():
    global created, requested, rid, step
    step = "Save source plan"
    # Each save requests the promise signatures itself. There is no separate step.
    requested = True
    if MODE == "MCP":
        created = len(rows)
        await mcp_change(
            LEAD,
            "create_experiment",
            "snapshot",
            step,
            title=title,
            source=source,
            promises=list(rows.values()),
        )
    else:
        p = await login(LEAD)
        # Add plan always drafts the promises, so this fixed plan is saved through the page's
        # own save function. IMPORT tests the form. Every later change is a real click.
        view = await saved(
            p,
            lambda: p.evaluate(
                """async ([title, source]) => {
                  const { run, view } = await sendBoard({ kind: "snapshot", title, source });
                  await loadBoard(view);
                  openRun(run);
                }""",
                [title, source],
            ),
        )
        rid = view["id"]
        await checkpoint(step, p, view)
        for pid, spec in rows.items():
            step = "Add " + pid
            await p.click("#add")
            await p.fill("#text", spec["text"])
            await p.select_option("#phase", spec["phase"])
            await p.fill("#names", ", ".join(spec["names"]))
            if spec["phase"] != "approval":
                await p.fill("#need", spec["need"])
            await p.fill("#clauses", " ".join(spec["clauses"]))
            await p.locator("#clauses").press("Tab")
            created += 1
            await ui_change(p, "#save", step)
            await p.locator("dialog[open]").wait_for(state="hidden")
        await p.context.close()


async def request(stage):
    global step
    step = "Save " + stage + " evidence"
    reports.add(stage)
    if MODE == "MCP":
        entries = [
            dict(id=pid, note=notes[pid], outcome="fulfilled", simulated=True)
            for pid, x in rows.items()
            if x["phase"] == stage
        ]
        await mcp_change(
            LEAD,
            "submit_evidence",
            "report",
            step,
            entries=entries,
            phase=stage,
            accept=True,
            simulated=True,
        )
    else:
        p = await open_as(LEAD)
        await p.click("#nextTask")
        for pid, x in rows.items():
            if x["phase"] == stage:
                await p.select_option("#outcome" + pid, "fulfilled")
                await p.fill("#note" + pid, notes[pid])
        await ui_change(p, "#requestBatch", step)
        await p.context.close()


async def handoff(name, pid, kind, label, packet):
    """Pause for a separate practice agent. Only the requesting role may sign this item."""
    global step
    step = label
    role = name.replace(" ", "-")
    wrapper = out / ("start-" + role)
    if not wrapper.exists():
        if args.harness == "codex":
            launch = (
                f"""exec codex -c 'mcp_servers.asexec_practice.url="{url}/mcp"' """
                """-c 'mcp_servers.asexec_practice.bearer_token_env_var="ASEXEC_PRACTICE_ACCESS"'"""
            )
        elif args.harness == "claude":
            config = {
                "mcpServers": {
                    "asexec_practice": {
                        "type": "http",
                        "url": url + "/mcp",
                        "headers": {"Authorization": "Bearer ${ASEXEC_PRACTICE_ACCESS}"},
                    }
                }
            }
            launch = f"exec claude --strict-mcp-config --mcp-config '{json.dumps(config)}'"
        else:
            raise ValueError("Select a signing harness explicitly")
        wrapper.write_text(
            '#!/bin/bash\nset -eu\ncd "$(dirname "$0")"\n'
            f'export ASEXEC_PRACTICE_ACCESS="$(<{role}.code)"\n'
            f'{launch} "$@"\n'
        )
        wrapper.chmod(0o700)
    target = dict(
        role=name,
        run=rid,
        promise=pid,
        kind=kind,
        revision=rev,
        endpoint=url + "/mcp",
        expected=json.loads(packet["payload"]),
    )
    write("next.tmp", target)
    (out / "next.tmp").replace(out / "next.json")
    print(
        f"WAIT for {name}. Open {wrapper} in another terminal or reuse that session.",
        flush=True,
    )
    print(
        f"Review next.json and sign only {kind} {pid} in {rid} at revision {rev}.",
        flush=True,
    )
    try:
        async with asyncio.timeout(1800):
            while True:
                data = await (await updates.get()).json()
                view = next((x for x in data["runs"] if x["id"] == rid), None)
                if view and view["revision"] > rev:
                    break
        same(
            await watcher.evaluate("performance.timeOrigin"),
            origin,
            "Observer reloaded",
        )
        await checkpoint(label, watcher, view, rev + 1)
    finally:
        (out / "next.json").unlink(missing_ok=True)


async def sign_stage(stage):
    global step
    kind = "promise" if stage == "promise" else "evidence"
    for name in roles:
        due = {pid for pid, n in assignments(stage) if n == name}
        if not due:
            continue
        step = "Open " + stage + " queue for " + name
        if MODE == "MCP":
            mine = await clients[name](
                "get_screen", screen="pending", run=rid, mine=True, limit=100
            )
            same(
                {(x["id"], x["signer"], x["kind"]) for x in mine["items"]},
                {(pid, name, kind) for pid in due},
                "personal inbox",
            )
        else:
            p = await open_as(name)
            await p.click("#nextTask")
        while due:
            if MODE == "MCP":
                pid = min(due, key=lambda s: int(s[1:]))
                packet = await clients[name]("get_signing_packet", run=rid, promise=pid, kind=kind)
                same(packet["revision"], rev, "current packet revision")
                d = json.loads(packet["payload"])
            else:
                await p.locator("#approveOne").wait_for()
                same(
                    await p.inner_text("#approveOne"),
                    "Approve & sign",
                    "direct signing",
                )
                await p.locator("#reviewDetails > summary").click()
                await p.locator(
                    "#reviewDetails > details > summary", has_text="Exact request"
                ).first.click()
                d = json.loads(await p.locator("#reviewDetails pre").first.inner_text())
                pid = d["promise"]["id"]
                check(pid in due, "Incorrect UI request")
            step = f"{stage} {pid} signed by {name}"
            validate_packet(d, pid, name, kind)
            signed.add((pid, name, kind))
            if MODE == "MCP" and args.handoffs:
                await handoff(name, pid, kind, step, packet)
            elif MODE == "MCP":
                await mcp_change(
                    name,
                    "submit_signature",
                    "decide",
                    step,
                    fakeChoice=dict(
                        id=pid, kind=kind, decision="approve", payload=packet["payload"]
                    ),
                )
            else:
                await ui_change(p, "#approveOne", step)
            due.remove(pid)
        if MODE == "UI":
            await p.context.close()


async def verify(phase):
    global step
    step = "Verify " + phase
    if MODE == "MCP":
        await mcp_change(LEAD, "verify_experiment", "verify" + phase, step)
    else:
        p = await open_as(LEAD)
        await p.click("#checks")
        await p.click('[data-step="' + ("6" if phase == "Pre" else "9") + '"]')
        await ui_change(p, "#verify", step)
        await p.context.close()
    check(current["pre"] and current.get("readyCheck"), "Pre-run verification failed")
    same(current["post"], phase == "Post", "verified completion")


async def record():
    global finished, step
    step = "Record fictional finish"
    check(
        current["pre"] and current["readyCheck"] and not current["post"],
        "Not cleared for practice",
    )
    finished = True
    if MODE == "MCP":
        await mcp_change(LEAD, "record_run", "beginPost", step, reference=reference, finished=now())
    else:
        p = await open_as(LEAD)
        await p.click("#nextTask")
        await p.fill("#reference", reference)
        await p.click("#finishNow")
        await ui_change(p, "#beginPost", step)
        await p.context.close()


async def finish():
    global step
    step = "Final report and exported audit"
    check(
        current["pre"] and current["post"] and not current["blockers"],
        "Unresolved gates",
    )
    same((await screen("promises", open_only=True))["total"], 0, "open promises")
    same((await screen("pending"))["total"], 0, "pending signatures")
    p = watcher if MODE == "MCP" else await open_as(LEAD)
    await p.locator(".status[data-post=true]").wait_for()
    await p.screenshot(path=out / "green.png", full_page=True)
    await p.click("#nextTask")
    await p.locator("#panelTitle", has_text="Final report").wait_for()
    await p.screenshot(path=out / "report.png")
    await p.click("#reportHistory")
    async with p.expect_download() as info:
        await p.click("#download")
    await (await info.value).save_as(out / "audit.json")
    audit = json.loads((out / "audit.json").read_text())
    same(audit["events"], await history(), "exported audit vs MCP")
    same(audit["rows"], current["rows"], "exported rows vs MCP")
    with (out / "signatures.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Promise", "Signer", "Type", "UTC", "Account", "Channel"])
        for e in audit["events"]:
            if e["kind"] == "decision":
                w.writerow(
                    [
                        e["id"],
                        e["actor"],
                        json.loads(e["receipt"]["payload"])["kind"],
                        e["receipt"]["at"],
                        e["account"],
                        e["channel"],
                    ]
                )
    write(
        "result.json",
        dict(
            status="PASS",
            experiment=rid,
            title=title,
            source=DOCUMENT,
            mode=MODE,
            promises=len(rows),
            signatures=len(signed),
            ready=True,
            complete=True,
            cross_checks=len((out / "sync.jsonl").read_text().splitlines()),
            simulation=True,
        ),
    )
    print("PASS — Ready to run: Yes. Fully complete: Yes. Practice only.", flush=True)


async def run():
    global browser, url, clients, read, watcher, origin, updates
    async with practice() as url, AsyncExitStack() as stack:
        pw = await stack.enter_async_context(async_playwright())
        browser = await pw.chromium.launch(headless=not args.headed)
        stack.push_async_callback(browser.close)
        read = await stack.enter_async_context(client(observer))
        same((await read("list_experiments"))["experiments"], [], "new practice register")
        people = (await read("list_people"))["people"]
        demo = {x["name"]: x["keyid"] for x in people if x.get("demo") and x.get("automatic")}
        check(
            set(roles) <= demo.keys() and len({demo[n] for n in roles}) == len(roles),
            "Missing unique practice keys",
        )
        if MODE == "MCP":
            clients = {n: await stack.enter_async_context(client(n)) for n in roles}
            watcher = await login(observer)
            origin = await watcher.evaluate("performance.timeOrigin")
            updates = asyncio.Queue()
            watcher.on(
                "response",
                lambda r: (
                    updates.put_nowait(r)
                    if r.url == url + "/board" and r.request.method == "GET"
                    else None
                ),
            )
        await import_plan()
        for stage in ("promise", "before", "post"):
            if stage == "post":
                await verify("Pre")
                await record()
            if stage != "promise":
                await request(stage)
            await sign_stage(stage)
        await verify("Post")
        await finish()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--short", action="store_true", help="Use the two-line exercise from page one"
    )
    parser.add_argument("--headed", action="store_true", help="Display Chromium on a desktop")
    parser.add_argument("--out", type=Path, help="New private directory outside the checkout")
    parser.add_argument("mode", choices=["MCP", "UI"])
    parser.add_argument(
        "--handoffs",
        action="store_true",
        help="Wait for a separate MCP agent to sign each practice packet",
    )
    parser.add_argument("--harness", choices=["codex", "claude"])
    args = parser.parse_args()
    if args.handoffs != bool(args.harness):
        parser.error("Use --handoffs and --harness codex|claude together")
    MODE = args.mode
    if args.handoffs and MODE != "MCP":
        parser.error("--handoffs requires MCP")
    os.umask(0o077)
    check(Path("examples/dashboard/team.py").is_file(), "Run from the AsExec checkout")
    out = (
        args.out or Path.home() / ".asexec" / "tests" / (MODE + "-" + uuid.uuid4().hex[:10])
    ).resolve()
    check(not out.is_relative_to(Path.cwd()), "Keep output outside the checkout")
    out.mkdir(parents=True, mode=0o700, exist_ok=False)
    print("Private test directory", out, flush=True)
    DOCUMENT = "short.json" if args.short else "full.json"
    fixture = json.loads(Path(__file__).with_name(DOCUMENT).read_text(encoding="utf-8"))
    source = "\n".join(fixture["source"])
    LEAD = "Fake Experiment Lead"
    roles = list(dict.fromkeys(n for p in fixture["promises"] for n in p["names"]))
    check(
        all(
            name.startswith("Fake ") and name.isascii() and name.replace(" ", "").isalpha()
            for name in roles
        ),
        "Use fictional role names only",
    )
    observer = "Practice Observer"
    title = "AI Evaluator " + MODE + ("" if args.short else " · C1–C10")
    reference = (
        "Practice only"
        if args.short
        else "Practice only · SIM-01 · mock catalog · no live experiment"
    )
    rows, notes = {}, {}
    for i, promise in enumerate(fixture["promises"], 1):
        pid = f"P{i}"
        notes[pid] = promise.pop("observation")
        rows[pid] = promise
    write(
        "fixture.json",
        dict(document=DOCUMENT, title=title, source=source, rows=rows, observations=notes),
    )
    rid = plan_hash = current = None
    rev = created = 0
    signed, reports, errors = set(), set(), []
    requested = finished = False
    step = "Start private practice test"
    try:
        asyncio.run(run())
    except BaseException:
        write(
            "result.json",
            dict(status="FAIL", step=step, last_verified_revision=rev, experiment=rid),
        )
        print("FAILED at", step, flush=True)
        raise
