"""md_view.exe must find whichever windowless Python is installed, and say so
when there is none."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from winlib import MCS, MONO, compile_cs, fake_program, read_log


@unittest.skipUnless(MCS and MONO and os.name == "posix", "needs mcs and mono")
class Launcher(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.exe = self.dir / "md_view.exe"
        compile_cs("launcher.cs", self.exe)
        (self.dir / "bin").mkdir()
        self.log = self.dir / "log"

    def launch(self, *args, opens: bool, cwd=None):
        result = subprocess.run(
            [MONO, str(self.exe), *args], cwd=cwd or self.dir,
            env={**os.environ, "LC_ALL": "C.UTF-8",
                 "PATH": f"{self.dir / 'bin'}:{os.environ['PATH']}"},
            capture_output=True, text=True, encoding="utf-8")
        return result, read_log(self.log, expect_line=opens)

    def install(self, name):
        fake_program(self.dir / "bin" / name, self.log)

    def test_falls_through_to_pyw_on_path(self):
        self.install("pyw.exe")
        result, log = self.launch("C:\\내 문서\\a.md", opens=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(log, [f"pyw.exe|{self.dir / 'md_view.py'}|C:\\내 문서\\a.md"])

    def test_prefers_pythonw(self):
        self.install("pyw.exe")
        self.install("pythonw.exe")
        _, log = self.launch("a.md", opens=True)
        self.assertEqual([line.split("|")[0] for line in log], ["pythonw.exe"])

    def test_trailing_backslash_and_quote_stay_in_their_argument(self):
        self.install("pythonw.exe")
        _, log = self.launch("C:\\dir\\", 'a\\"b', "c.md", opens=True)
        self.assertEqual([line.split("|")[2:] for line in log],
                         [["C:\\dir\\", 'a\\"b', "c.md"]])

    def test_ignores_programs_next_to_the_document(self):
        documents = self.dir / "documents"
        documents.mkdir()
        for name in ("pythonw.exe", "pyw.exe"):
            fake_program(documents / name, self.dir / "planted")
        result, log = self.launch("a.md", opens=False, cwd=documents)
        self.assertEqual((result.returncode, log), (1, []))
        self.install("pyw.exe")
        result, log = self.launch("a.md", opens=True, cwd=documents)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(log, [f"pyw.exe|{self.dir / 'md_view.py'}|a.md"])
        self.assertFalse((self.dir / "planted").exists())

    def test_reports_missing_python(self):
        result, log = self.launch("a.md", opens=False)
        self.assertEqual((result.returncode, log), (1, []))
        self.assertIn("Python 을 찾지 못해", result.stderr)


if __name__ == "__main__":
    unittest.main()
