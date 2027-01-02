"""Check what the Claude launcher really starts. Gateway tests alone cannot see its flags."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not shutil.which("bash"), reason="setup requires Bash")


def test_launcher_enables_links_and_claude(tmp_path):
    repo, home, bin_ = (tmp_path / n for n in ("repo", "home", "bin"))
    (repo / "scripts").mkdir(parents=True)
    for name in ("claude.sh", "practice_tools.sh"):
        shutil.copy(Path(__file__).parents[1] / "scripts" / name, repo / "scripts")
    (home / "register").mkdir(parents=True)
    (home / "register/storage.json").write_text("{}")
    (repo / ".venv/bin").mkdir(parents=True)
    bin_.mkdir()
    started = tmp_path / "started"
    scripts = {
        repo / ".venv/bin/python": f'#!/bin/sh\necho "$ASEXEC_REVIEWER $*" > "{started}"\n'
        "while :; do sleep 0.2; done\n",
        bin_ / "uv": f'#!/bin/sh\necho "$*" > "{tmp_path / "synced"}"\n',
        bin_ / "curl": f'#!/bin/sh\n[ -s "{started}" ]\n',
    }
    for path, text in scripts.items():
        path.write_text(text)
        path.chmod(0o700)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ASEXEC_")}
    env.update(PATH=f"{bin_}{os.pathsep}{env['PATH']}", ASEXEC_HOME=str(home))

    def run(command):
        return subprocess.run(
            ["bash", repo / "scripts/claude.sh", command], env=env, capture_output=True, text=True
        )

    try:
        result = run("start")
        assert result.returncode == 0, result.stderr
        reviewer, *args = started.read_text().split()
        assert reviewer == "claude"
        assert "--locked" in (tmp_path / "synced").read_text()
        assert "--allow-any-doc" in args and "--origin" not in args
    finally:
        run("stop")


@pytest.mark.parametrize("practice", [True, False])
def test_open_preapproves_signing_only_in_practice(tmp_path, practice):
    home, claude = tmp_path / "home", tmp_path / "claude"
    (home / "register").mkdir(parents=True)
    (home / "register/storage.json").write_text("{}")
    if practice:
        (home / "register/fake-signers").mkdir()
    claude.write_text('#!/bin/sh\necho "$*"\n')
    claude.chmod(0o700)
    env = dict(os.environ, PATH=f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    script = Path(__file__).parents[1] / "scripts/claude.sh"
    result = subprocess.run(
        ["bash", script, "open"],
        env=env | {"ASEXEC_HOME": str(home)},
        capture_output=True,
        text=True,
        check=True,
    )
    assert ("mcp__asexec__submit_signature" in result.stdout) == practice
    assert ("--allowedTools" in result.stdout) == practice
    for asks in ("manage_people", "manage_experiment", "delete_promise", "delete_evidence"):
        assert asks not in result.stdout
