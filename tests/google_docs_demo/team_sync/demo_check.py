"""Rehearse DEMO.md: a real browser and a real agent take turns on one practice register.

The plan and the agent's messages are read from the page, so the page cannot drift from the test.
"""

import argparse
import re
import socket
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from practice_gateway import PRACTICE, environment, gateway

from examples.dashboard.board import Board

GUIDE = Path("examples/google_docs_demo/DEMO.md").read_text()
PLAN = re.search(r"```text\n(.+?)```", GUIDE, re.S)[1].strip()
SAY = re.findall(r"^> (.+)$", GUIDE, re.M)
RUN, LOG, REPORT = (
    re.search(pattern, GUIDE)[1]
    for pattern in (
        r"Enter \*\*(.+?)\*\*",
        r"Shutdown log: \*\*(.+?)\*\*",
        r"Run report: \*\*(.+?)\*\*",
    )
)
LEAD = "Fake Experiment Lead"


def rehearse(page, out, port):
    session, asked = str(uuid.uuid4()), []

    def run():
        return Board(out / "home/register").view()["runs"][0]

    def signed(kind):
        rows = run()["rows"]
        return sum(bool(s.get(kind + "Receipt")) for p in rows for s in p["signers"])

    def claude(step):
        message = SAY[len(asked)]
        resume = ["--resume", session] if asked else ["--session-id", session]
        asked.append(message)
        reply = subprocess.run(
            [*PRACTICE, "claude", "-p", *resume, message],
            env=environment(out, port, "claude"),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=900,
        )
        with (out / "agent.txt").open("a") as log:
            log.write(f"## {step}\n{reply.stdout}{reply.stderr}\n")
        assert reply.returncode == 0, f"{step}: Claude stopped. See private agent.txt"
        return reply.stdout

    def status(text, timeout=20_000):
        expect(page.locator(".status").first).to_contain_text(text, timeout=timeout)

    def click(name, scope=page):
        scope.get_by_role("button", name=name).first.click()

    def sign(count):
        for _ in range(count):
            before = signed("promise") + signed("evidence")
            page.locator("#approveOne").click()
            until(lambda before=before: signed("promise") + signed("evidence") == before + 1)

    def close():
        if page.locator("dialog[open]").count():
            page.keyboard.press("Escape")
        expect(page.locator("dialog[open]")).to_have_count(0)

    def until(ready):
        deadline = time.monotonic() + 20
        while not ready():
            assert time.monotonic() < deadline, "The register did not change"
            page.wait_for_timeout(100)

    def passed(step):
        page.screenshot(path=out / f"{step.split()[0]}.png")
        print("PASS", step, flush=True)

    click("Add plan")
    page.fill("#docName", "Stop test demo")
    page.fill("#docURL", PLAN)
    page.click("#extractPlan")
    expect(page.locator("#nextTask")).to_contain_text("Sign 2 promises", timeout=600_000)
    rows = run()["rows"]
    assert len(rows) == 4 and sum(len(p["signers"]) for p in rows) == 5, [
        (p["text"], [s["name"] for s in p["signers"]]) for p in rows
    ]
    close()
    status("Don’t run yet")
    passed("1 plan added, four promises drafted")

    page.click("#nextTask")
    sign(2)
    close()
    click("See what’s unsigned")
    expect(page.get_by_role("button", name="Copy Slack message").first).to_be_visible()
    close()
    passed("2 own promises signed, Slack message offered")

    click("See what’s unsigned")
    if page.locator("#allPending:not([open])").count():
        page.click("#allPending > summary")
    click("Sign for Fake Run Owner")
    sign(1)
    close()
    passed("3 signed for the Run Owner")

    claude("4")
    assert run()["promisesSigned"] and not any(p["note"] for p in run()["rows"])
    expect(page.locator("#nextTask")).to_contain_text("Record evidence for 2 promises")
    passed("4 Claude signed the rest, the dashboard followed")

    claude("5")
    before = [p for p in run()["rows"] if p["phase"] == "before"]
    assert len(before) == 2 and all(p["note"].startswith("SIMULATED") for p in before)
    assert not signed("evidence"), "Claude signed evidence it was told not to sign"
    passed("5 Claude recorded the evidence without signing it")

    expect(page.locator("#nextTask")).to_contain_text("Sign 1 evidence item")
    page.click("#nextTask")
    sign(1)
    close()
    claude("6")
    status("OK to run now")
    passed("6 evidence signed in both places, OK to run now")

    earlier = run()["events"]
    claude("7")
    now = run()
    assert now["events"][: len(earlier)] == earlier, "Earlier history changed"
    stop = next(
        p for p in now["rows"] if p["phase"] == "before" and p["signers"][0]["name"] == LEAD
    )
    assert re.search(r"\b8\b", stop["note"]), stop["note"]
    assert now["pre"] and now["readyCheck"] and signed("evidence") == 2
    status("OK to run now")
    passed("7 evidence corrected and signed again, earlier history identical")

    click("Record completed run")
    page.fill("#reference", RUN)
    page.click("#finishNow")
    page.click("#beginPost")
    until(lambda: run().get("runRecord"))
    passed("8 run recorded")

    after = [p for p in run()["rows"] if p["phase"] == "post"]
    if not page.locator("#note" + after[0]["id"]).count():
        page.click("#nextTask")
    for p in after:
        page.select_option("#outcome" + p["id"], "fulfilled")
        page.fill("#note" + p["id"], REPORT if len(p["signers"]) == 2 else LOG)
    click("Save & request signatures")
    until(lambda: all(p["note"] for p in run()["rows"]))
    if not page.locator("#approveOne").count():
        page.wait_for_timeout(1500)
    if not page.locator("#approveOne").count():
        page.click("#nextTask")
    sign(1)
    close()
    passed("9 results recorded and own item signed")

    answer = claude("10")
    done = run()
    assert done["pre"] and done["post"], done["blockers"]
    assert "Fake Safety Reviewer" in answer, "Claude did not list the signers"
    decisions = [e for e in done["events"] if e["kind"] == "decision"]
    assert len(decisions) == 11, f"{len(decisions)} signatures, not 11"
    status("All done")
    passed("10 all done, 11 signatures in the history")

    click("View final report")
    click("Experiment history", page.locator("dialog[open]"))
    expect(page.locator("body")).to_contain_text("as Administrator, signed for")
    passed("11 final report and history shown")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", required=True, choices=["claude"])
    parser.parse_args()
    assert len(SAY) == 6 and SAY[-1] == "Save an AsExec checkpoint."
    root = Path.home() / ".asexec/tests"
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="DEMO-", dir=root))
    print("Private test directory", out, flush=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with gateway(out, port, "claude"), sync_playwright() as web:
        browser = web.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(20_000)
        page.goto(f"http://127.0.0.1:{port}")
        page.fill("input[name=token]", (out / "home/browser.code").read_text().strip())
        page.click("button")
        page.wait_for_selector("#newDoc")
        try:
            rehearse(page, out, port)
        except BaseException:
            page.screenshot(path=out / "failed.png")
            raise
        browser.close()
    print("PASS the whole demo. Step 12 needs an interactive Claude session.")


if __name__ == "__main__":
    main()
