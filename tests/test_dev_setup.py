"""Exercise setup offline without touching the developer's environment."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("bash"), reason="setup requires Bash")
@pytest.mark.parametrize(
    "version,audit_status,expected",
    [("0.13.70", 0, 1), ("0.13.7", 7, 7), ("0.13.7", 0, 0)],
)
def test_setup(tmp_path, version, audit_status, expected):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    setup = shutil.copy(Path(__file__).parents[1] / "scripts/dev-setup.sh", scripts)
    uv = tmp_path / "uv"
    uv.write_text(
        """#!/bin/sh
echo "$UV_PYTHON $*" >> calls
case "$1" in
    --version) echo "uv $VERSION (test)" ;;
    audit) exit "$AUDIT_STATUS" ;;
    sync) exit 0 ;;
    *) exit 99 ;;
esac
"""
    )
    uv.chmod(0o700)
    result = subprocess.run(
        ["bash", setup],
        cwd=scripts,
        env={
            "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}",
            "VERSION": version,
            "AUDIT_STATUS": str(audit_status),
        },
    )
    assert result.returncode == expected
    calls = ["3.12.16 --version"]
    if version == "0.13.7":
        calls.append("3.12.16 audit --locked")
    if expected == 0:
        calls.append("3.12.16 sync --locked --all-extras --dev")
    assert (tmp_path / "calls").read_text().splitlines() == calls
