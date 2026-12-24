"""mac/setup_mac.command with stand-ins for python3's installer and the macOS
tools: which python the app ends up with, what the mdedit: handler lets through,
and that no temporary file is left behind."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

from winlib import ROOT

SETUP = ROOT / "mac" / "setup_mac.command"

# Fails to import the libraries, refuses "pip --user" when asked to, and creates
# a "venv" that is a copy of itself, where they import once pip has installed
# them (the "python.libs" file). Any other call goes to the real Python.
PYTHON3 = """#!/bin/bash
case "$*" in
  "-c import markdown, pygments") [ -n "$HAVE_LIBS" ] || [ -e "$0.libs" ] ;;
  "-m pip install --user"*) [ -z "$MANAGED" ] ;;
  "-m venv --clear "*) [ -z "$NO_VENV" ] && rm -rf "$4" && mkdir -p "$4/bin" && cp "$0" "$4/bin/python" ;;
  "-m pip install"*) [ -z "$OFFLINE" ] && [[ "$0" == */venv/bin/python ]] && touch "$0.libs" ;;
  *) exec "@REAL@" "$@" ;;
esac
"""
OSACOMPILE = '#!/bin/bash\nmkdir -p "$2/Contents" && cp "$3" "$2/script.txt"\n'
# macOS form "mktemp -t prefix" creates the file under $TMPDIR; so does -d TEMPLATE.
MKTEMP = """#!/bin/bash
if [ "$1" = -t ]; then exec "@REAL@" "$TMPDIR/$2.XXXXXXXX"; fi
exec "@REAL@" "$@"
"""


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "needs bash")
class SetupMac(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for name in ("bin", "home", "tmp"):
            (self.dir / name).mkdir()
        for name, body in (("python3", PYTHON3.replace("@REAL@", sys.executable)),
                           ("osacompile", OSACOMPILE),
                           ("mktemp", MKTEMP.replace("@REAL@", shutil.which("mktemp")))):
            path = self.dir / "bin" / name
            path.write_text(body, encoding="utf-8")
            path.chmod(0o755)

    def setup_app(self, **env):
        result = subprocess.run(
            ["bash", str(SETUP)], capture_output=True, text=True, encoding="utf-8",
            env={"PATH": f"{self.dir / 'bin'}:/usr/bin:/bin", "HOME": str(self.dir / "home"),
                 "TMPDIR": str(self.dir / "tmp"), "LC_ALL": "C.UTF-8", **env})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        script = self.dir / "home/Applications/MeowD reader.app/script.txt"
        return script.read_text(encoding="utf-8"), result.stdout

    def app_python(self, script):
        used = set(re.findall(r'quoted form of "([^"]*/python3?)"', script))
        self.assertEqual(len(used), 1, script)
        return used.pop()

    def test_plain_python_is_used_directly(self):
        for env in ({}, {"HAVE_LIBS": "1", "MANAGED": "1"}):
            with self.subTest(env=env):
                script, _ = self.setup_app(**env)
                self.assertEqual(self.app_python(script), str(self.dir / "bin/python3"))

    def test_externally_managed_python_gets_its_own_venv(self):
        script, out = self.setup_app(MANAGED="1")
        self.assertEqual(self.app_python(script), str(
            self.dir / "home/Library/Application Support/MeowD reader/venv/bin/python"))
        self.assertNotIn("실패", out.split("앱 생성")[0])

    def test_second_run_keeps_a_working_venv(self):
        first, _ = self.setup_app(MANAGED="1")
        second, out = self.setup_app(MANAGED="1", OFFLINE="1")
        self.assertEqual(self.app_python(second), self.app_python(first))
        self.assertNotIn("라이브러리 설치 실패", out)

    def test_second_run_rebuilds_a_broken_venv(self):
        first, _ = self.setup_app(MANAGED="1")
        python = Path(self.app_python(first))
        python.unlink()     # e.g. the Python it was made from has been removed
        second, _ = self.setup_app(MANAGED="1")
        self.assertEqual(self.app_python(second), str(python))
        self.assertTrue(python.exists())

    def test_install_failure_is_reported_and_setup_continues(self):
        script, out = self.setup_app(MANAGED="1", NO_VENV="1")
        self.assertIn("라이브러리 설치 실패", out)
        self.assertEqual(self.app_python(script), str(self.dir / "bin/python3"))

    def test_no_temporary_file_is_left(self):
        self.setup_app()
        self.assertEqual(list((self.dir / "tmp").iterdir()), [])

    def test_mdedit_handler_only_lets_existing_markdown_files_through(self):
        script, _ = self.setup_app()
        handler = script.split("on open location")[1]
        code = re.search(r'" -c " & quoted form of "([^"]*)"', handler).group(1)

        def decode(url):
            result = subprocess.run([sys.executable, "-c", code, url],
                                    capture_output=True, text=True, encoding="utf-8",
                                    cwd=self.dir, env={"LC_ALL": "C.UTF-8"})
            return result.returncode, result.stdout

        for name in ("메모 & 'x'.md", "100%25.MARKDOWN"):
            path = self.dir / name
            path.touch()
            with self.subTest(name=name):
                self.assertEqual(decode("mdedit:" + quote(str(path), safe="")), (0, f"{path}\n"))
        (self.dir / "-a.md").touch()
        (self.dir / "run.sh").touch()
        (self.dir / "a\nb.md").touch()
        for path in ("-a.md", "-e", str(self.dir), f"{self.dir}/run.sh", f"{self.dir}/none.md",
                     f"{self.dir}/a\nb.md", "https://example.invalid/a.md", ""):
            with self.subTest(path=path):
                self.assertEqual(decode("mdedit:" + quote(path, safe="")), (1, ""))


if __name__ == "__main__":
    unittest.main()
