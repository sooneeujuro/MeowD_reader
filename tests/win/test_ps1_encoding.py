"""Windows PowerShell 5.1 reads a .ps1 without a byte-order mark in the ANSI
code page, so every script with non-ASCII text must start with the UTF-8 mark."""
import tempfile
import unittest
from pathlib import Path

from winlib import PWSH, ROOT, run_pwsh

BOM = b"\xef\xbb\xbf"

# Opens each script the way 5.1 does (mark first, ANSI code page otherwise).
PARSE = r"""
[Text.Encoding]::RegisterProvider([Text.CodePagesEncodingProvider]::Instance)
$bad = 0
foreach ($f in Get-ChildItem '@ROOT@' -Filter *.ps1) {
  foreach ($cp in 1252, 949) {
    $r = [IO.StreamReader]::new($f.FullName, [Text.Encoding]::GetEncoding($cp), $true)
    $text = $r.ReadToEnd(); $r.Close()
    $errs = $null
    [void][Management.Automation.Language.Parser]::ParseInput($text, [ref]$null, [ref]$errs)
    if ($errs.Count) { $bad++; "$($f.Name) cp${cp}: $($errs.Count) parse errors" }
  }
}
exit $bad
"""


class Ps1Encoding(unittest.TestCase):
    def test_byte_order_mark(self):
        scripts = sorted(ROOT.glob("*.ps1"))
        self.assertTrue(scripts)
        for script in scripts:
            data = script.read_bytes()
            with self.subTest(script=script.name):
                self.assertEqual(data[:3], BOM)
                self.assertNotIn(BOM, data[3:])
                data.decode("utf-8")

    @unittest.skipUnless(PWSH, "pwsh not found")
    def test_parses_under_ansi_code_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "parse.ps1"
            script.write_text(PARSE.replace("@ROOT@", str(ROOT)), encoding="utf-8")
            result = run_pwsh(script, Path(tmp))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
