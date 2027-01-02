"""Exercise the real foreground practice launcher in an isolated workspace."""

import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

PRACTICE = ["bash", "scripts/practice.sh"]


def environment(out, port, harness):
    return dict(
        os.environ,
        ASEXEC_HOME=str(out / "home"),
        ASEXEC_PORT=str(port),
        ASEXEC_REVIEWER=harness,
    )


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(1)
        return sock.connect_ex(("127.0.0.1", port)) == 0


@contextmanager
def gateway(out, port, harness):
    if harness not in ("codex", "claude"):
        raise ValueError("Select a practice harness explicitly")
    if listening(port):
        raise RuntimeError("Practice port is busy.")
    with (out / "gateway.log").open("ab") as log:
        process = subprocess.Popen(
            [*PRACTICE, "start"],
            env=environment(out, port, harness),
            start_new_session=True,
            stdout=log,
            stderr=log,
            stdin=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 120
            while not listening(port):
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("Practice gateway failed to start. Check gateway.log.")
                time.sleep(0.2)
            yield process
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                process.wait(timeout=20)
            deadline = time.monotonic() + 10
            while listening(port):
                if time.monotonic() >= deadline:
                    raise RuntimeError("Practice gateway did not stop.")
                time.sleep(0.1)


def check_access(out, port):
    home = out / "home"
    url = f"http://127.0.0.1:{port}"
    cmd = ["curl", "-sS", "-o", os.devnull, "-w", "%{http_code}", "--max-time", "10"]

    def login(code):
        return subprocess.check_output(
            [*cmd, "-H", f"Origin: {url}", "--data-urlencode", "token@-", url + "/login"],
            input=code,
        )

    def mcp(code):
        return subprocess.check_output(
            [
                *cmd,
                "-K",
                "-",
                "-H",
                "Content-Type: application/json",
                "-H",
                "Accept: application/json, text/event-stream",
                "-d",
                '{"jsonrpc":"2.0","id":1,"method":"tools/list"}',
                url + "/mcp",
            ],
            input=b'header = "Authorization: Bearer ' + code + b'"\n',
        )

    if login((home / "browser.code").read_bytes().strip()) != b"303" or login(b"invalid") == b"303":
        raise RuntimeError("Dashboard sign-in check failed.")
    if mcp((home / "agent.code").read_bytes().strip()) != b"200" or mcp(b"invalid") != b"401":
        raise RuntimeError("MCP authentication check failed.")
    config = subprocess.check_output(
        [*PRACTICE, "codex", "mcp", "get", "asexec", "--json"],
        env=environment(out, port, "codex"),
    )
    if (url + "/mcp").encode() not in config:
        raise RuntimeError("Codex received the wrong MCP endpoint.")


def codex_setup(out):
    port = int(os.environ["ASEXEC_PORT"])
    with gateway(out, port, "codex") as process:
        check_access(out, port)
        print("PASS Fresh Codex setup, dashboard and MCP access, invalid codes refused")
        files = [out / "home" / n for n in ("browser.code", "agent.code", "register/storage.json")]
        before = [f.read_bytes() for f in files]
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=15)
    with gateway(out, port, "codex"):
        check_access(out, port)
        if before != [f.read_bytes() for f in files]:
            raise RuntimeError("Restart replaced the register or credentials.")
        print("PASS Crash recovery preserves the register and both access codes")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        new_port = sock.getsockname()[1]
        sock.listen()
        result = subprocess.run(
            [*PRACTICE, "start"],
            env=environment(out, new_port, "codex"),
            capture_output=True,
            timeout=30,
        )
        if result.returncode == 0 or not listening(new_port):
            raise RuntimeError("Busy port was not respected.")
    with gateway(out, new_port, "codex"):
        check_access(out, new_port)
    print("PASS Busy port refused, new Codex MCP endpoint verified, gateway stopped")


if __name__ == "__main__":
    codex_setup(Path(sys.argv[1]))
