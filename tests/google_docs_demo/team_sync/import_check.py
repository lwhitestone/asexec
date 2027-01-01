"""Import a plan through the dashboard with the real model, as a new user would.

Unlike replay.py this supplies no promises. Pass --doc to import a real Google Doc as well.
"""

import argparse
import asyncio
import json
import os
import re
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from playwright.async_api import async_playwright

LEAD = "Fake Experiment Lead"


def check(ok, message):
    if not ok:
        raise AssertionError(message)


async def run(url, out, doc):
    fixture = json.loads(Path(__file__).with_name("full.json").read_text(encoding="utf-8"))
    plan = "\n".join(fixture["source"])
    token = (out / "lead.code").read_text().strip()
    async with (
        async_playwright() as pw,
        httpx.AsyncClient(headers={"Authorization": "Bearer " + token}, trust_env=False) as http,
        streamable_http_client(url + "/mcp", http_client=http) as (r, w, _),
        ClientSession(r, w) as mcp,
    ):
        await mcp.initialize()

        async def read(tool, **kw):
            result = await mcp.call_tool(tool, kw)
            check(not result.isError, f"{tool} failed: {result.content}")
            return result.structuredContent

        browser = await pw.chromium.launch()
        page = await browser.new_page(viewport={"width": 1540, "height": 980})
        await page.goto(url)
        await page.fill("input[name=token]", token)
        await page.click("button")
        await page.click("#newDoc")
        check(await page.is_visible("#docURL"), "Add plan has no Google Doc link field")
        await page.fill("#docURL" if doc else "#sourcePlan", doc or plan)
        await page.fill("#docName", "Import check")
        started = time.monotonic()
        await page.click("#extractPlan")
        ready, error = page.locator("#requestBatch"), page.locator("#error:not(:empty)")
        await ready.or_(error).first.wait_for(timeout=600_000)
        check(await ready.count(), "Import failed: " + " ".join(await error.all_inner_texts()))
        seconds = round(time.monotonic() - started)
        await page.screenshot(path=out / "import.png", full_page=True)
        rid = await page.evaluate("active.id")
        shown = await page.evaluate("active.rows.map(p => p.text)")
        await browser.close()

        saved = await read("get_experiment", run=rid)
        rows = saved["rows"]
        check(rows, "No promises were drafted")
        check([p["text"] for p in rows] == shown, "Dashboard and MCP show different promises")
        text = saved["sourceText"]
        check(doc or text == plan, "The saved plan differs from the pasted text")
        check(not re.fullmatch(r"https?://\S+", text.strip()), "Saved the link, not the plan")
        known = set(saved["sources"])
        cited = {c for p in rows for c in p["clauses"]}
        check(cited and cited <= known, "A promise cites an unknown source passage")
        numbered = {c for c in known if re.fullmatch(r"C\d+", c)}
        check(numbered <= cited, f"No promise covers {sorted(numbered - cited)}")
        people = {p["name"] for p in (await read("list_people"))["people"]}
        unmatched = sorted({s["name"] for p in rows for s in p["signers"]} - people)
        check(doc or not unmatched, f"Unknown signers {unmatched}")
        return dict(
            status="PASS",
            input="Google Doc" if doc else "pasted text",
            agent=os.environ["ASEXEC_REVIEWER"],
            promises=len(rows),
            clauses=len(numbered),
            source_characters=len(text),
            unmatched_signers=unmatched,
            seconds=seconds,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--doc", help="a Google Doc link the gateway computer can open")
    parser.add_argument("--out", type=Path, help="New private directory outside the checkout")
    args = parser.parse_args()
    os.environ.setdefault("ASEXEC_REVIEWER", "claude")
    os.umask(0o077)
    out = args.out or Path.home() / ".asexec/tests" / ("IMPORT-" + uuid.uuid4().hex[:10])
    out = out.resolve()
    check(not out.is_relative_to(Path.cwd()), "Keep output outside the checkout")
    out.mkdir(parents=True, mode=0o700)
    print("Private test directory", out, flush=True)
    team = [sys.executable, "-m", "examples.dashboard.team", "--workspace", str(out / "register")]
    subprocess.run([*team, "init", "--practice"], check=True)
    grant = ["grant", LEAD, "--out", str(out / "lead.code"), "--days", "1"]
    subprocess.run([*team, *grant], check=True, stdout=subprocess.DEVNULL)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with (out / "server.log").open("w") as log:
        serve = [*team, "serve", "--port", str(port), "--allow-any-doc"]
        server = subprocess.Popen(serve, stdout=log, stderr=log)
        try:
            for _ in range(200):
                check(server.poll() is None, "Gateway stopped. See server.log.")
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                    break
                except OSError:
                    time.sleep(0.1)
            result = asyncio.run(run(url, out, args.doc))
        except BaseException as exc:
            failure = dict(status="FAIL", error=str(exc)[:500])
            (out / "result.json").write_text(json.dumps(failure, indent=2) + "\n")
            raise
        finally:
            server.terminate()
            server.wait(timeout=15)
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
