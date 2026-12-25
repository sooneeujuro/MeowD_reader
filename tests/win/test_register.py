"""register.ps1 may only clear the .md default that points at the bare md_view.py
script; a default the user picked in Explorer must survive, and so must the other
programs that .md files can be opened with.

The whole script runs under PowerShell with the registry cmdlets replaced by
functions, so this checks which keys it would touch, not the registry itself.
"""
import shutil
import tempfile
import unittest
from pathlib import Path

from winlib import PWSH, ROOT, run_pwsh

HARNESS = r"""
Add-Type -Namespace Win32 -Name Shell -MemberDefinition 'public static void SHChangeNotify(int a, int b, System.IntPtr c, System.IntPtr d) {}'
function Add-Type {}
function New-Item($Path, [switch]$Force) { Write-Host "CREATED $Path" }     # with -Force an existing key is emptied
function Test-Path($Path) {
    if ($Path -like 'HKCU:*') { return [bool]'@KEYS@' }
    Microsoft.PowerShell.Management\Test-Path $Path
}
function Set-ItemProperty {}
function New-ItemProperty {}
function Get-ItemProperty {
    [CmdletBinding()] param($Path, $Name)
    if ($Path -like '*\FileExts\.md\UserChoice' -and '@PROGID@') { return [pscustomobject]@{ ProgId = '@PROGID@' } }
    Write-Error "no such value: $Path"
}
function Remove-Item {
    [CmdletBinding()] param($Path, [switch]$Recurse, [switch]$Force)
    "REMOVED $Path"
    if ('@LOCKED@' -and $Path -like '*UserChoice') { Write-Error 'access denied' }
}
@STRICT@
& "$PSScriptRoot/register.ps1"
"""


@unittest.skipUnless(PWSH, "pwsh not found")
class Register(unittest.TestCase):
    def register(self, progid: str, locked: str = "", strict: str = "", keys: str = "") -> str:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            shutil.copy(ROOT / "register.ps1", folder)
            for exe in ("md_view.exe", "md_edit.exe"):
                (folder / exe).touch()
            harness = folder / "harness.ps1"
            harness.write_text(
                HARNESS.replace("@PROGID@", progid).replace("@LOCKED@", locked)
                .replace("@STRICT@", strict).replace("@KEYS@", keys),
                encoding="utf-8")
            result = run_pwsh(harness, folder)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("등록 완료", result.stdout)
        self.assertIn(r"REMOVED HKCU:\Software\Classes\Applications\md_view.py", result.stdout)
        return result.stdout

    def test_keeps_the_users_default(self):
        for progid in ("VSCode.md", r"Applications\md_view.exe", "MarkdownViewer.md", ""):
            with self.subTest(progid=progid):
                self.assertNotIn("UserChoice", self.register(progid))

    def test_no_default_under_the_callers_strict_mode(self):
        self.assertNotIn("UserChoice", self.register("", strict="Set-StrictMode -Version Latest"))

    def test_keeps_the_other_programs_that_open_md(self):
        key = r"CREATED HKCU:\Software\Classes\.md\OpenWithProgids"
        self.assertNotIn(key, self.register("", keys="1"))
        self.assertIn(key, self.register(""))       # the first program for .md

    def test_clears_the_broken_script_default(self):
        out = self.register(r"Applications\md_view.py")
        self.assertIn(r"FileExts\.md\UserChoice", out)
        self.assertIn("제거됨", out)

    def test_locked_broken_default_does_not_stop_registration(self):
        self.assertIn("자동 삭제 불가", self.register(r"Applications\md_view.py", locked="1"))


if __name__ == "__main__":
    unittest.main()
