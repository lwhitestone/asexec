"""Exercise first-time practice setup offline with a stand-in for uv."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not shutil.which("bash"), reason="setup requires Bash")

UV = """#!/bin/sh
while [ "$1" != python ]; do shift; done
shift
[ "$1" = -c ] && exec "$PYTHON" "$@"
workspace=$4
case "$5" in
    init) mkdir "$workspace" ;;
    grant)
        echo code > "$8"
        # Simulate another setup finishing first.
        [ -z "$RACE" ] || { mkdir -p "$BASE" && touch "$BASE/other"; }
        ;;
    serve) echo "serving $workspace" ;;
    *) exit 99 ;;
esac
"""


def start(tmp_path, race=""):
    uv = tmp_path / "uv"
    uv.write_text(UV)
    uv.chmod(0o700)
    base = tmp_path / ".asexec/stop-practice"
    result = subprocess.run(
        ["bash", Path(__file__).parents[1] / "scripts/practice.sh", "start"],
        env={
            "HOME": str(tmp_path),
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
            "PYTHON": sys.executable,
            "BASE": str(base),
            "RACE": race,
        },
        capture_output=True,
        text=True,
    )
    return base, result


def test_first_start_and_restart(tmp_path):
    for _ in range(2):
        base, result = start(tmp_path)
        assert result.returncode == 0, result.stderr
        assert f"serving {base}/register" in result.stdout
        assert {p.name for p in base.iterdir()} == {
            ".practice",
            "agent.code",
            "browser.code",
            "people",
            "register",
        }
        assert [p.name for p in base.parent.iterdir()] == ["stop-practice"]


def test_concurrent_setup_is_not_replaced(tmp_path):
    base, result = start(tmp_path, race="1")
    assert result.returncode == 1
    assert "Another setup may have started" in result.stderr
    assert [p.name for p in base.iterdir()] == ["other"]
