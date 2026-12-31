"""End-to-end dashboard checks. Run from the repository root with Python and Playwright."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def fixture(base):
    """The actual HTTP API with temporary fictional keys and a deterministic plan."""
    from test_board import model_response, proposal

    from asexec import keys
    from examples.dashboard import __main__ as server
    from examples.dashboard import board
    from examples.google_docs_demo import policy

    # Exercise both the supplied preview keys and a clean checkout with no demo secrets.
    if not (base / "kit.json").exists():
        generated = {}
        replacements = {}
        for person in board.DEMO:
            private, public = keys.generate()
            replacements[person["public_key"].encode()] = public.hex().encode()
            person["public_key"] = public.hex()
            generated[person["name"]] = dict(private_key=private.hex(), public_key=public.hex())
        (base / "kit.json").write_text(json.dumps(dict(demoOnly=True, keys=generated)))
        original = server.page

        def page(*args, **kwargs):
            result = original(*args, **kwargs)
            for old, new in replacements.items():
                result = result.replace(old, new)
            return result

        server.page = page

    def read(doc):
        name = "Morgan Tester" if doc.startswith("team") else "Pat Example"
        return "C1 " + name + " signs.\nC2 Check the alarm.\nC3 Report anomalies."

    board.read_plan = read
    board.plans.publish = lambda run, published: None
    policy.agent = lambda plan, commitments: proposal(
        "Pat Example" if "Pat Example" in plan else "Morgan Tester"
    )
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
        p.goto(url)
        w = p.wait_for_selector
        fill = p.fill
        key = p.keyboard.press
        opt = p.select_option

        def c(s):
            p.click(s)
            clicked.add(s)

        def close():
            c("#close")

        def hidden():
            p.locator("dialog").wait_for(state="hidden")

        def step(i):
            c("#allTools")
            c(f'[data-step="{i}"]')

        def row(i):
            c(f"tr[data-id=P{i}]")

        def load():
            p.set_input_files("#kit", base / "kit.json")
            w("text=Demo keys loaded")

        def choose_demo():
            w("#demoSigner")
            assert not p.locator("#choice0").count()
            opt("#demoSigner", "Pat Example")
            w("#choice0")
            assert p.input_value("#choice0") == ""
            assert p.locator("#allPending select").count() == 0

        def decide(choice="approve"):
            choose_demo()
            if not p.evaluate("!!demoKit"):
                load()
            opt("#choice0", choice)
            c("#submitDecisions")
            hidden()

        def signall():
            choose_demo()
            if p.locator("#signAll").count():
                assert not p.is_visible("#signAll")
                c("#demoTools summary")
                c("#signAll")
                assert "confirm" in p.inner_text("#error")
                c("#confirmDemo")
                c("#signAll")
            else:
                opt("#choice0", "approve")
                c("#submitDecisions")
            hidden()

        def doc(mode):
            c("#newDoc")
            fill("#docName", mode + " Test")
            fill(
                "#docURL",
                "https://docs.google.com/document/d/" + mode + "-document-1234567890/edit?tab=t.0",
            )
            opt("#environment", mode)
            c("#save")
            w("#requestBatch")
            close()
            assert p.locator("[data-stage]").count() == 3
            for stage in range(3):
                c(f'[data-stage="{stage}"]')
                w("#goChecks" if stage == 2 else "#requestBatch")
                close()
            step(0)
            c("#newDoc")
            c("#cancel")
            c("#nextTask")
            w("#requestBatch")
            close()

        def download(selector, path):
            with p.expect_download() as info:
                c(selector)
            info.value.save_as(path)

        def team_sign(n):
            files = []
            c("#allPending > summary")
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
                fill("#personTitle", "Lab Director")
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
            doc("demo")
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
            w(".gate.incomplete .completion.wait")
            assert p.locator(".gate.later .completion.neutral").count() == 1
            assert p.locator(".gate.later").count() == 1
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
            fill("#names", "Pat")
            key("Enter")
            key(",")
            p.keyboard.type("safety")
            key("Enter")
            assert p.input_value("#names") == "Pat Example, Jane Example"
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
            for i in (0, 1):
                c('[data-check="' + str(i) + '"]')
                close()
            c("#queue")
            close()
            row(1)
            c("#request")
            w("#requestBatch")
            close()
            c("#add")
            fill("#text", "Test added duty")
            fill("#names", "Pat Example")
            opt("#phase", "approval")
            c("#save")
            w("#remove")
            c("#edit")
            fill("#text", "Check the pump.")
            opt("#phase", "before")
            fill("#need", "Pump log")
            fill("#reason", "Testing")
            c("#save")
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
            c("#decideDelete")
            decide("decline")
            row(4)
            remove()
            c("#decideDelete")
            decide()
            assert p.locator(".removed").count() == 1
            step(2)
            c("#requestBatch")
            w("#demoSigner")
            close()
            assert p.evaluate(
                "active.events.some(e=>e.kind==='approval'&&e.actor==='Jordan Organizer')"
            )
            step(2)
            c("#openSigning")
            close()
            c("#queue")
            c('[data-pick="P1"]')
            close()
            step(3)
            choose_demo()
            opt("#choice0", "decline")
            c("#submitDecisions")
            hidden()
            step(2)
            c("#requestBatch")
            w("#demoSigner")
            close()
            row(1)
            c("#reviewDecision")
            decide()
            step(3)
            signall()
            step(4)
            c('[data-open="P2"]')
            fill("#note", "Alarm.log raised in two seconds")
            c("#save")
            w("#result")
            c("#result")
            fill("#note", "Alarm.log raised in 3 seconds")
            fill("#reason", "Correct measurement")
            c("#save")
            w("#result")
            close()
            p.hover(".snippet")
            p.mouse.move(1, 1)
            step(4)
            c("#requestBatch")
            w("#demoSigner")
            close()
            step(5)
            signall()
            assert p.evaluate("active.pre")
            step(6)
            assert p.is_hidden("#toast")
            c("#verify")
            w("text=Check details", strict=False)
            w("#drawer h3")
            assert "1 of 1 pre-run evidence signatures" in p.inner_text("#drawer")
            assert "0 of 1 post-run evidence signatures" in p.inner_text("#drawer")
            assert "Pre-run checks passed" in p.inner_text(".agent-complete")
            close()
            step(7)
            c("#beginPost")
            w("#noteP3")
            c("#requestBatch")
            assert "P3" in p.inner_text("#error")
            fill("#noteP3", "Unsaved evidence")
            c("#fill")
            assert p.input_value("#noteP3") == "Unsaved evidence"
            fill("#noteP3", "")
            c("#fill")
            c("#requestBatch")
            w("#demoSigner")
            close()
            step(8)
            signall()
            step(9)
            c("#verify")
            w("#drawer h3")
            assert "1 of 1 post-run evidence signatures" in p.inner_text("#drawer")
            close()
            assert p.evaluate("active.simulationComplete && !active.post")
            print("demo buttons OK", flush=True)
            c("#home")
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
            c("#requestBatch")
            w("#receipt")
            p.set_input_files("#localKey", base / "first")
            w("text=This key does not match")
            p.set_input_files("#localKey", base / "second")
            w("text=Key ready for this tab")
            assert not p.locator("#signAll,#demoTools,#demoSigner").count()
            assert p.locator("#allPending select").count() == 0
            c("#submitDecisions")
            assert "at least one" in p.inner_text("#error")
            for i in range(3):
                assert p.input_value("#choice" + str(i)) == ""
                opt("#choice" + str(i), "approve")
            c("#submitDecisions")
            hidden()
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
                w("#result")
                close()
                step(4 if i == 2 else 7)
                c("#requestBatch")
                w("#receipt")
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
            if sys.argv[1:]:
                (base / "kit.json").write_bytes(Path(sys.argv[1]).read_bytes())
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
