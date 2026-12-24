"""Shared helpers for the Windows-side tests (stdlib only).

Run everything with:  python -m unittest discover -s tests/win

The launchers are compiled with mcs and run under mono, the .ps1 files run under
PowerShell 7, with fake programs on PATH and no registry. Tools are looked up on
PATH or in the MCS / MONO / PWSH environment variables; tests whose tool is
missing are reported as skipped, or stop the run when MEOWD_REQUIRE_TOOLS is set
(for CI, where a mostly skipped run must not count as a pass).
"""
import os
import shutil
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MCS = os.environ.get("MCS") or shutil.which("mcs")
MONO = os.environ.get("MONO") or shutil.which("mono")
PWSH = os.environ.get("PWSH") or shutil.which("pwsh")
if os.environ.get("MEOWD_REQUIRE_TOOLS") and not (MCS and MONO and PWSH):
    raise RuntimeError(f"missing test tools: mcs={MCS} mono={MONO} pwsh={PWSH}")


def compile_cs(source: str, out: Path) -> None:
    # C# 5 is what the csc.exe bundled with Windows understands.
    subprocess.run(
        [MCS, "-langversion:5", "-codepage:65001", "-target:winexe",
         f"-out:{out}", str(ROOT / source)],
        check=True, capture_output=True, text=True)


def fake_program(path: Path, log: Path) -> None:
    """An executable that appends its name and each argument to ``log``."""
    path.write_text(
        '#!/bin/sh\n{ printf "%s" "$(basename "$0")"; '
        'for a in "$@"; do printf "|%s" "$a"; done; echo; } >> "' + str(log) + '"\n',
        encoding="utf-8")
    path.chmod(0o755)


def read_log(log: Path, expect_line: bool) -> list:
    """Launched programs are detached, so wait a moment for their log line."""
    deadline = time.time() + (10 if expect_line else 0.5)
    while time.time() < deadline:
        if log.exists() and log.read_text(encoding="utf-8").endswith("\n"):
            break
        time.sleep(0.05)
    return log.read_text(encoding="utf-8").splitlines() if log.exists() else []


def run_pwsh(script: Path, cwd: Path, env=None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PWSH, "-NoProfile", "-NonInteractive", "-File", str(script)],
        cwd=cwd, env={**os.environ, "NO_COLOR": "1", **(env or {})},
        capture_output=True, text=True, encoding="utf-8")
