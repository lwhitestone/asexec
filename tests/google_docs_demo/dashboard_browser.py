"""End-to-end dashboard checks. Run from the repository root with Python and Playwright."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def fixture(base):
    """The actual HTTP API with temporary fictional keys and a deterministic plan."""
    from test_board import model_response

    from examples.dashboard import __main__ as server
    from examples.dashboard import board
    from examples.google_docs_demo import policy

    def read(doc):
        name = "Morgan Tester" if doc.startswith("team") else "Fake CEO"
        update = base / (doc + ".txt")
        return (
            "C1 "
            + name
            + " signs.\nC2 Check the alarm.\nC3 Report anomalies."
            + (update.read_text() if update.exists() else "")
        )

    board.read_plan = read
    board._live_plans.prepare = lambda doc: None
    board.plans.publish = lambda run, published: None
    policy.ask = model_response
    sys.argv = [sys.argv[0], "--workspace", str(base / "register"), "--port", "0"]
    server.main()


def check(base, url):
    from playwright.sync_api import sync_playwright

    cli = [
        ".venv/bin/python",
        "-m",
        "examples.dashboard.agent",
        "--workspace",
        str(base / "register"),
    ]

    def run(args, **kw):
        return subprocess.check_output(args, text=True, **kw)

    def agent(*args):
        return json.loads(run([*cli, *args]))

    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--no-sandbox"])
        p = b.new_page(
            viewport={"width": 1280, "height": 720},
            permissions=["clipboard-write", "clipboard-read"],
        )
        errors = []
        clicked = set()
        p.on("pageerror", lambda e: (print(e), errors.append(str(e))))
        p.on(
            "request",
            lambda r: (
                errors.append("private key") if "private_key" in (r.post_data or "") else None
            ),
        )
        p.set_default_timeout(9000)
        p.add_init_script(
            """addEventListener('click', () => {window.clickedAt=performance.now()},true)"""
        )
        timings = []
        p.goto(url)
        w = p.wait_for_selector
        fill = p.fill
        key = p.keyboard.press
        opt = p.select_option

        def status_colors():
            actual = p.locator(".completion").evaluate_all("""items=>items.map(e=>[
                e.innerText.trim(),getComputedStyle(e).backgroundColor])""")
            assert actual
            for label, color in actual:
                assert (
                    color
                    == {
                        "No": "rgb(255, 191, 71)",
                        "Later": "rgb(80, 96, 120)",
                        "✓ Yes": "rgb(8, 116, 80)",
                    }[label]
                ), (label, color)

        def shortcuts():
            problems = p.evaluate("""() => {
                const scope = drawer.open ? drawer : document;
                const bindings = drawer.open ? keyMaps.panel : keyMaps.page;
                const seen=new Set();
                const failures=[];
                const sel="button,a[href],summary,input[type=file],input[type=checkbox]";
                for (const el of scope.querySelectorAll(sel)){
                    if(el.getAttribute("aria-disabled")==="true" ||
                       el.disabled || !el.getClientRects().length) continue;
                    // These two use the arrow keys, so they have no letter.
                    if(el.closest(".walk")) continue;
                    const label=el.labels?.[0]||el;
                    const key=el.dataset.mnemonic;
                    if(!key || bindings.get(key)!==el || seen.has(key) ||
                       !(label.querySelector("u.hot,kbd") || label.dataset.hint ||
                         el.id==="shortcuts"))
                       failures.push([el.id,el.textContent.slice(0,40),key]);
                    seen.add(key);
                }
                return failures;
            }""")
            assert not problems, problems

        def next_action(label, act=True):
            assert p.inner_text("#nextTask span:first-child").startswith(label)
            # Blue only when this person has something to do.
            assert p.locator(".workflow button.primary").count() == act
            assert p.locator(".workflow.act").count() == act
            assert p.get_attribute("#nextTask", "data-hint") == "W"
            assert p.evaluate("""() => {
                const status = document.querySelector('.status').getBoundingClientRect();
                const action = document.querySelector('#nextTask').getBoundingClientRect();
                return status.right <= action.left || status.bottom <= action.top;
            }""")

        def c(s):
            shortcuts()
            p.click(s)
            # Time the click through completion of the UI action, including managed
            # saves and the following render. Never count a spinner as success.
            ms = p.evaluate("""async () => {
              const start=window.clickedAt;
              do {await new Promise(requestAnimationFrame);}
              while ((busy || document.querySelector('[aria-busy=true]'))
                     && performance.now()-start<9000);
              await new Promise(requestAnimationFrame);
              return Math.ceil(performance.now()-start);
            }""")
            assert ms is not None and ms < 500, (s, ms)
            timings.append((s, ms))
            clicked.add(s)

        def close():
            c("#close")

        def hidden():
            p.locator("dialog").wait_for(state="hidden")

        def step(i):
            if i in (0, 2, 6, 9):
                c("#checks")
                c(f'[data-step="{i}"]')
            else:
                key(str(i))

        def row(i):
            c(f"tr[data-id=P{i}]")

        def decide(choice="approve"):
            w("#approveOne")
            assert not p.locator("#allPending select,#signAll,#kit,#demoSigner").count()
            c("#approveOne" if choice == "approve" else "#declineOne")
            if choice == "decline":
                w("#reviewSummary")
                close()
            hidden()

        def review_each(n, forward=None):
            for i in range(n):
                w("#approveOne")
                title = p.inner_text("#panelTitle")
                # A promise opened from the list shows its place there beside the arrows.
                listed = p.locator(".walk").count()
                assert listed or f"{i + 1} of {n}" in title
                c("#approveOne")
                if i + 1 < n and listed:
                    p.wait_for_function(
                        "(t) => $('panelTitle')?.innerText !== t && $('approveOne')", arg=title
                    )
                elif i + 1 < n:
                    w(f'#panelTitle:has-text("{i + 2} of {n}")')
            if forward:
                w("#noteP2")
                assert not p.locator("#reviewSummary,#continueTask,#doneReview").count()
            else:
                hidden()

        def doc(mode):
            c("#newDoc")
            fill("#docName", mode + " Test")
            fill(
                "#docURL",
                "https://docs.google.com/document/d/" + mode + "-document-1234567890/edit?tab=t.0",
            )
            assert not p.locator("#environment").count()
            c("#save")
            # The import requests the signatures. Nobody has to ask for them.
            w("#openSigning")
            close()
            next_action("Sign ")
            assert not p.locator("[data-stage]").count()
            step(2)
            w("#openSigning")
            assert not p.locator("#requestBatch").count()
            close()
            step(0)
            c("#newDoc")
            c("#cancel")
            c("#nextTask")
            w("#approveOne" if mode == "demo" else "#chooseKey")
            close()

        def download(selector, path):
            with p.expect_download() as info:
                c(selector)
            info.value.save_as(path)

        def team_sign(n):
            files = []
            if p.is_visible("#reviewDetails > summary"):
                c("#reviewDetails > summary")
            if not p.is_visible("[data-download]"):
                c("#allPending > summary")
            c("#offline summary")
            for i in range(n):
                path = base / ("request" + str(i) + ".json")
                download('[data-download="' + str(i) + '"]', path)
                f = base / ("receipt-" + str(len(list(base.glob("receipt*")))) + ".json")
                run(
                    [
                        ".venv/bin/python",
                        "-m",
                        "examples.dashboard.sign",
                        str(path),
                        "--key",
                        str(base / "second"),
                        "--out",
                        str(f),
                    ],
                    input="approve\n",
                )
                files.append(f)
            p.set_input_files("#receipt", files)
            c("#submitDecisions")
            hidden()

        def sort():
            w("[data-sort]")
            for name in p.locator("[data-sort]").evaluate_all("xs=>xs.map(x=>x.dataset.sort)"):
                c('[data-sort="' + name + '"]')
                c('[data-sort="' + name + '"]')

        def person(name):
            path = base / name
            run([".venv/bin/asexec", "keygen", "--out", str(path)])
            if p.is_editable("#personName"):
                fill("#personName", "Morgan Tester")
                fill("#personTitle", "Lab Director, Safety")
                key("Enter")
                assert p.input_value("#personTitle").startswith("Lab Director, Safety")
            else:
                assert p.input_value("#personName") == "Morgan Tester"
            p.set_input_files("#publicFile", path)
            assert p.is_disabled("#save")
            p.set_input_files("#publicFile", str(path) + ".pub")
            c("#save")
            hidden()
            return json.loads(Path(str(path) + ".pub").read_text())["keyid"]

        try:
            w("#operator")
            assert not p.locator("#adminMode").count()
            c("#operator-toggle")
            w("#operator-option-0")
            key("ArrowDown")
            key("Enter")
            assert p.input_value("#operator") == "Fake CEO" and p.is_visible("#identify")
            c("#operator-toggle")
            c('[id^="operator-option-"]:has-text("Fake Safety Reviewer")')
            assert p.input_value("#operator") == "Fake Safety Reviewer"
            key("ArrowDown")
            w("#operator-list")
            key("Escape")
            assert not p.is_visible("#operator-list") and p.is_visible("#identify")
            fill("#operator", "Jordan Organizer")
            c("#identify")
            hidden()
            w(".portfolio")
            c("#shortcuts")
            close()
            assert p.locator("#refresh").inner_text() == "Auto-sync on"
            p.reload()
            w(".portfolio")
            c("#newDoc")
            fill("#docName", "Invalid")
            fill("#docURL", "https://example.com/")
            c("#save")
            w("text=Paste the edit link", strict=False)
            c("#cancel")
            assert p.inner_text("#home u") == "x" and p.inner_text("#people u") == "P"
            key("p")
            w("#newPair")
            assert "Fake CEO" in p.inner_text("#body")
            key("x")
            w(".portfolio")
            c("#people")
            w("#newPair")
            c("#brand")
            w(".portfolio")
            c("#who")
            fill("#operator", "Fake CEO")
            c("#identify")
            hidden()
            doc("demo")
            original = p.evaluate("active.id")
            doc_name = "demo-document-1234567890"
            update = base / (doc_name + ".txt")
            update.write_text("\nC4 Check revised plan.")
            step(0)
            c("#updateSource")
            w("#openSigning")
            close()
            assert p.evaluate("active.sources.C4") == "C4 Check revised plan."
            update.write_text("\nC4 Review once more.")
            step(0)
            c("#newDoc")
            fill("#docURL", "https://docs.google.com/document/d/" + doc_name + "/view#heading=h.a")
            assert not p.is_visible("#save") and not p.is_visible("#docName")
            c("#updateSource")
            w("#openSigning")
            close()
            assert p.evaluate("active.id") == original
            assert p.evaluate("active.sources.C4") == "C4 Review once more."
            assert p.evaluate("active.version") == 3
            # Exercise edge states on a copy, without fabricating any decisions on disk.
            assert p.evaluate("""() => {
                const run = structuredClone(active);
                const actions = [];
                const add = () => actions.push(nextTask(run).label);
                run.rows = [];
                add();
                run.rows = structuredClone(active.rows);
                const row = run.rows.find(p=>p.phase==="before");
                row.signers = [];
                add();
                row.signers = [{name:"No public key"}];
                add();
                row.signers = [{name:operator,resultAt:"now",result:""}];
                run.promisesSigned=true;
                add();
                row.signers[0].result="violated";
                row.note="Failed test";
                row.outcome="violated";
                add();
                run.sourceChanged=true;
                add();
                return actions;
            }""") == [
                "Add promise",
                "Assign signer",
                "Resolve missing key",
                "Review declined evidence",
                "Correct evidence",
                "Review changed plan",
            ]
            assert p.locator(".register [data-sort]").count() == 7
            for column in [
                "promise",
                "due",
                "promiseSignatures",
                "outcome",
                "evidence",
                "evidenceSignatures",
                "id",
            ]:
                for order in ["ascending", "descending"]:
                    c(f'[data-sort="{column}"]')
                    assert p.get_attribute(".register [aria-sort]", "aria-sort") == order
                    if column == "id":
                        assert p.locator("tr[data-id]").first.get_attribute("data-id") == (
                            "P1" if order == "ascending" else "P3"
                        )
            p.reload()
            w(".status.incomplete")
            assert "Don’t run yet" in p.inner_text(".status")
            assert "Still missing" in p.inner_text(".status")
            assert "3 seconds" in p.get_attribute("#refresh", "title")
            row(2)
            assert "Check the alarm." in p.inner_text("blockquote")
            close()
            for shortcut in ("Shift+Equal", "NumpadAdd", "n"):
                key(shortcut)
                w("#names")
                assert p.inner_text("#panelTitle") == "Add promise"
                c("#back")
            p.focus("#search")
            key("Shift+Equal")
            assert p.input_value("#search") == "+"
            fill("#search", "")
            key("Escape")
            key("Control+Shift+Equal")
            assert not p.locator("dialog").is_visible()
            c("#add")
            fill("#names", "chief executive")
            key("Enter")
            key(",")
            p.keyboard.type("safety")
            key("Enter")
            assert p.input_value("#names") == "Fake CEO, Fake Safety Reviewer"
            fill("#clauses", "C2")
            assert "Check the alarm." in p.inner_text("blockquote")
            c("#back")
            step(7)
            c("#goChecks")
            close()
            for i in ("before", "post", "missing", "all"):
                c('[data-filter="' + i + '"]')
            fill("#search", "alarm")
            assert p.locator("tr[data-id]").count() == 1
            fill("#search", "")
            key("Escape")
            key("ArrowDown")
            key("ArrowUp")
            key("End")
            key("Home")
            key("Enter")
            w("#edit")
            key("e")
            w("#text")
            c("#back")
            c("#reviewDetails > summary")
            c("#comment")
            fill("#note", "Please check the pressure reading")
            c("#save")
            w("text=Please check the pressure reading")
            c("#rowHistory")
            c("#allEvents")
            fill("#eventSearch", "pressure")
            c("#seeChanges")
            c("#seeHistory")
            download("#download", base / "audit.json")
            close()
            c("#history")
            close()
            c("#changes")
            close()
            c("#checks")
            close()
            c(".status")
            close()
            assert not p.locator("#queue").count()
            c("#add")
            fill("#text", "Test added duty")
            fill("#names", "Fake CEO")
            opt("#phase", "approval")
            c("#save")
            hidden()
            row(4)
            c("#edit")
            fill("#text", "Check the pump.")
            opt("#phase", "before")
            fill("#need", "Pump log")
            fill("#reason", "Testing")
            c("#save")
            hidden()
            row(4)
            w("#remove")

            def remove():
                c("#remove")
                fill("#reason", "Duplicate")
                c("#save")
                w("#decideDelete")

            remove()
            c("#withdrawDelete")
            w("#remove")
            remove()
            close()
            next_action("Review deletion")
            c("#nextTask")
            decide("decline")
            row(4)
            remove()
            c("#decideDelete")
            decide()
            assert p.locator(".removed").count() == 1
            next_action("Sign ")
            # Nobody reviewed the automatic requests, so history must not claim an approval.
            assert not p.evaluate("active.events.some(e=>e.kind==='approval')")
            step(2)
            c("#openSigning")
            close()
            assert not p.locator("#queue").count()
            key("q")
            code = p.get_attribute('[data-pick="P1"]', "data-mnemonic")
            assert code.startswith("j")
            for letter in code:
                key(letter)
            w("#approveOne")
            c("#reviewDetails > summary")
            w("#rowHistory")
            close()
            # Someone with nothing to sign can turn on Administrator mode right where it helps.
            c("#who")
            fill("#operator", "Fake CTO")
            c("#identify")
            hidden()
            c("#nextTask")
            assert not p.locator("[data-cover]").count()
            c("#turnOnAdmin")
            w("[data-cover]")
            assert "Administrator" in p.inner_text("#who")
            assert not p.locator("#turnOnAdmin").count()
            p.locator("[data-cover]").first.click()
            w('#panelTitle:has-text("Sign for")', timeout=3000)
            assert p.is_visible("#approveOne")
            close()
            c("#who")
            fill("#operator", "Fake CEO")
            c("#identify")
            hidden()
            assert "Administrator" not in p.inner_text("#who")
            next_action("Sign ")
            key("w")
            w("#approveOne")
            assert p.is_visible(".panelend #edit")
            assert p.inner_text("#edit u.hot").lower() == "e"
            c("#skipOne")
            title = p.inner_text("#panelTitle")
            assert "2 of 3" in title
            key("e")
            w("#text")
            assert p.inner_text("#panelTitle") == "Edit P2"
            c("#back")
            assert p.inner_text("#panelTitle") == title
            for _ in range(2):
                c("#skipOne")
            c("#reviewRemaining")
            key("s")
            assert "2 of 3" in p.inner_text("#panelTitle")
            jump = p.get_attribute('[data-review="0"]', "data-mnemonic")
            for letter in jump:
                key(letter)
            assert "2 of 3" in p.inner_text("#panelTitle")
            assert not p.is_visible(".review-list summary")
            assert p.is_visible(".review-card .source summary")
            labels = p.locator(".review-card .promise-fields dt").all_inner_texts()
            assert labels[-2:] == ["Proof", "When"] or labels == ["Do", "Proof", "When", "Why"]
            c("#reviewDetails > summary")
            c(".review-list summary")
            for letter in jump:
                key(letter)
            assert "1 of 3" in p.inner_text("#panelTitle")
            c("#approveOne")
            w('#panelTitle:has-text("2 of 3")')
            assert p.evaluate("active.rows[0].signers[0].status") == "approved"
            c("#edit")
            fill("#text", "Check the alarm before opening the venue.")
            fill("#reason", "Specify when the check is due")
            c("#save")
            hidden()
            assert p.evaluate("!active.pre && !active.promisesSigned")
            # Editing P2 leaves the signature on P1 in place.
            assert p.evaluate("active.rows[0].signers[0].status") == "approved"
            assert p.evaluate("active.rows[1].signers[0].status") != "approved"
            assert p.evaluate("active.events.some(e=>e.kind==='decision' && e.id==='P1')")
            c("#nextTask")
            w("#approveOne")
            c("#declineOne")
            w('#panelTitle:has-text("2 of 2")')
            close()
            next_action("Review declined promise")
            c("#nextTask")
            assert "Promise declined" in p.inner_text("dialog")
            c("#request")
            c("#requestBatch")
            w("#approveOne")
            close()
            row(2)
            for width, height in [(1280, 720), (390, 680), (320, 560), (740, 360)]:
                p.set_viewport_size(dict(width=width, height=height))
                assert p.evaluate("""() => {
                    const row = drawer.querySelector('.panelend');
                    const action = row.querySelector('#approveOne');
                    if (!action || !row.querySelector('#edit') ||
                        !row.querySelector('#remove')) return false;
                    const body=drawer.querySelector('.panelbody');
                    const extra=document.createElement('p');
                    extra.textContent='Long promise and evidence '.repeat(500);
                    body.append(extra);
                    const y=action.getBoundingClientRect().top;
                    body.scrollTop=body.scrollHeight;
                    const rect=action.getBoundingClientRect();
                    const ok=body.scrollTop>0 && rect.top===y && y>0 && rect.bottom<=innerHeight &&
                       rect.right<=innerWidth && rect.left>=0 &&
                       action.classList.contains('primary');
                    extra.remove();
                    body.scrollTop=0;
                    return ok;
                }"""), (width, height)
            p.set_viewport_size(dict(width=1280, height=720))
            assert p.is_visible("#approveOne")
            review_each(2, True)
            c('[data-open="P2"]')
            fill("#note", "Alarm.log raised in two seconds")
            c("#save")
            w("#approveOne")
            assert p.is_visible(".panelend #result")
            c("#result")
            fill("#note", "Alarm.log raised in 3 seconds")
            fill("#reason", "Correct measurement")
            c("#save")
            w("#approveOne")
            close()
            p.hover(".snippet")
            p.mouse.move(1, 1)
            step(5)
            review_each(1)
            assert p.evaluate("active.pre")
            next_action("Record completed run")
            step(6)
            assert p.is_hidden("#toast")
            c("#verify")
            w("text=Check details", strict=False)
            w("#drawer h3")
            assert "1 of 1 evidence signatures" in p.inner_text("#drawer")
            assert "0 of 1 evidence signatures" in p.inner_text("#drawer")
            assert "Ready to run" in p.inner_text(".agent-complete")
            close()
            c("#nextTask")
            assert "You do not need one" in p.inner_text("#drawer")
            fill("#reference", "Alarm test 80")
            c("#finishNow")
            c("#beginPost")
            w("#noteP3")
            c("#requestBatch")
            assert "P3" in p.inner_text("#error")
            assert not p.locator("#fill").count()
            fill("#noteP3", "Alarm test log, zero incidents.")
            opt("#outcomeP3", "fulfilled")
            c("#requestBatch")
            w("#approveOne")
            close()
            step(8)
            review_each(1)
            step(9)
            c("#verify")
            w("#drawer h3")
            assert "1 of 1 evidence signatures" in p.inner_text("#drawer")
            close()
            assert p.evaluate("active.post && active.rows[2].record.simulated")
            assert "All done" in p.inner_text(".status")
            next_action("View final report", act=False)
            c("#nextTask")
            assert p.inner_text("#panelTitle") == "Final report"
            c("#reportHistory")
            w("#download")
            close()
            c("#home")
            w(".portfolio .completion.good")
            status_colors()
            print("demo buttons OK", flush=True)
            sort()
            for i in ["review", "pre", "open", "closed", "all"]:
                opt("#scope", i)
            c("#people")
            sort()
            c("#newPair")
            c("#generate")
            download("#privateDownload", base / "secret")
            download("#publicDownload", base / "pair.pub")
            c("#done")
            run(
                [
                    ".venv/bin/python",
                    "-c",
                    "import json,sys;from asexec import keys;"
                    "secret,pub=keys.load_signing_key(sys.argv[1]);"
                    "assert pub.hex()==json.load(open(sys.argv[2]))['public_key'] "
                    "and keys.verify(pub,b'test',keys.sign(secret,b'test'))",
                    str(base / "secret"),
                    str(base / "pair.pub"),
                ]
            )
            c("#uploadKey")
            c("#cancelKey")
            c("#uploadKey")
            person("first")
            fill("#search", "Morgan")
            c("tr[data-id]")
            c("#copyPublic")
            download("#downloadPublic", base / "saved.pub")
            c("#replaceKey")
            kid = person("second")
            agent("approveKey", kid)
            w("text=Approved", timeout=9500)
            print("directory controls and CLI refresh OK", flush=True)
            c("#home")
            c("#who")
            fill("#operator", "Morgan Tester")
            c("#identify")
            hidden()
            doc("team")
            step(2)
            c("#openSigning")
            w("#receipt", state="attached")
            assert p.is_visible("#chooseKey.primary") and not p.is_visible("#approveOne")
            with p.expect_file_chooser() as choose:
                c("#chooseKey")
            choose.value.set_files(base / "first")
            w("text=This key does not match")
            p.set_input_files("#localKey", base / "second")
            w("text=Key ready for this tab")
            assert not p.locator("#signAll,#demoTools,#demoSigner").count()
            assert p.locator("#allPending select").count() == 0
            review_each(3, True)
            close()
            assert p.evaluate("active.promisesSigned")
            assert p.evaluate(
                "active.events.filter(e=>e.verifiedSigner==='Morgan Tester').length===3"
            )
            c("#who")
            fill("#operator", "Jordan Organizer")
            c("#identify")
            hidden()
            assert p.evaluate("!teamKey")
            for i, note in [
                (2, "Alarm log 433 measured 1s delay."),
                (3, "No anomalies in run 234."),
            ]:
                row(i)
                c("#result")
                fill("#note", note)
                c("#save")
                hidden()
                next_action("See what’s unsigned", act=False)
                assert not p.locator("#queue").count()
                for selector in (".next-label", ".guidance strong", ".guidance span"):
                    box = p.locator(selector).bounding_box()
                    p.mouse.click(box["x"] + 3, box["y"] + 4)
                    w("[data-copy]")
                    close()
                key("q")
                w("#receipt", state="attached")
                p.context.grant_permissions(["clipboard-read", "clipboard-write"])
                c("[data-copy]")
                w("text=Copied ✓", strict=False)
                message = p.evaluate("navigator.clipboard.readText()")
                assert message.startswith("Hi Morgan Tester, please sign 1 evidence item")
                close()
                c("#nextTask")
                w("#receipt", state="attached")
                assert "Morgan Tester" in p.inner_text("#pendingPeople")
                assert p.locator(".pending-person").count() == 1
                assert not p.locator("#approveOne").count()
                team_sign(1)
                if i == 2:
                    step(6)
                    c("#verify")
                    w("#drawer h3")
                    close()
                    step(7)
                    fill("#reference", "Run 234 completed 11:00 UTC. Report 3.")
                    c("#finishNow")
                    c("#beginPost")
                    w("[data-open]")
                    close()
            step(9)
            c("#verify")
            w("#drawer h3")
            close()
            assert p.evaluate("active.pre && active.post && !active.demo")
            assert agent("view")["runs"][-1]["post"]
            c("#activity")
            w("#auditSearch")
            fill("#auditSearch", "Morgan Tester")
            assert "self-reported" in p.inner_text("#auditEntries")
            download("#auditDownload", base / "activity.json")
            log = json.loads((base / "activity.json").read_text())["activity"]
            assert any(e.get("failed") for e in log)
            assert all(e["actor"] and e["at"] and e["action"] for e in log)
            close()
            agent("revokeKey", kid)
            w("text=Re-sign", strict=False, timeout=10000)
            assert not p.evaluate("active.pre || active.post")
            c("#people")
            fill("#search", "Morgan")
            c("tr[data-id]")
            c("#editPerson")
            fill("#personName", "Morgan Updated")
            fill("#personTitle", "Senior lead")
            c("#save")
            hidden()
            fill("#search", "Morgan Updated")
            c("tr[data-id]")
            c("#replaceKey")
            p.set_input_files("#publicFile", base / "pair.pub")
            c("#save")
            hidden()
            fill("#search", "Morgan Updated")
            c("tr[data-id]")
            c("#removeKey")
            c("#save")
            hidden()
            assert agent("view")["people"][0]["status"] == "Revoked"
            fill("#search", "Morgan")
            c("tr[data-id]")
            c("#deletePerson")
            c("#cancel")
            c("#deletePerson")
            c("#save")
            hidden()
            assert not agent("view")["people"]
            c("#keyHistory")
            assert "Morgan Updated" in p.inner_text("#drawer")
            close()
            assert not p.locator("#enroll").count()
            c("#who")
            assert "Use your own key" in p.inner_text("#roleGuide")
            c("#adminMode")
            c("#identify")
            hidden()
            assert "Administrator" in p.inner_text("#who")
            c("#enroll")
            admin_kid = person("third")
            fill("#search", "Morgan Tester")
            c("tr[data-id]")
            c("#approveKey")
            c("#cancelKey")
            c("#approveKey")
            fill("#confirmedId", "Wrong ID")
            c("#confirmKey")
            w("text=Confirm the current key ID", strict=False)
            fill("#confirmedId", admin_kid)
            c("#confirmKey")
            hidden()
            log = agent("view")
            assert log["people"][0]["status"] == "Approved"
            assert log["directoryHistory"][-1]["administrator"]
            assert any(
                e.get("administrator") and e["action"] == "approveKey" for e in log["activity"]
            )
            c("#who")
            fill("#operator", "Sam Operator")
            assert not p.is_checked("#adminMode")
            c("#identify")
            hidden()
            assert not p.locator("#enroll").count()
            print(
                "button timings",
                len(timings),
                "slowest",
                max(timings, key=lambda t: t[1]),
                flush=True,
            )
            if path := os.environ.get("ASEXEC_BUTTON_TIMINGS"):
                import csv

                with open(path, "w", newline="") as f:
                    out = csv.writer(f)
                    out.writerow(["control", "milliseconds"])
                    out.writerows(timings)
            print("team controls OK", len(clicked), sorted(clicked), flush=True)
            assert not errors
        except:
            print("Browser errors", errors, flush=True)
            raise


if __name__ == "__main__":
    if sys.argv[1:2] == ["fixture"]:
        fixture(Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            proc = subprocess.Popen(
                [".venv/bin/python", __file__, "fixture", temp],
                env={**os.environ, "PYTHONPATH": str(Path.cwd())},
                stdout=subprocess.PIPE,
                text=True,
            )
            try:
                check(base, proc.stdout.readline().strip())
            finally:
                proc.terminate()
                proc.wait()
