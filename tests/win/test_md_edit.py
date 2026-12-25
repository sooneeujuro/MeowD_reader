"""mdedit: links are untrusted (any web page can open one): md_edit.exe must hand
the editor exactly one argument, an existing local Markdown file, or nothing.

Under mono on Linux ``C:\\notes\\a.md`` is an ordinary file name in the current
folder, which is enough to run the real program end to end.
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

from winlib import MCS, MONO, ROOT, compile_cs, fake_program, read_log


class NoShell(unittest.TestCase):
    def test_programs_are_started_without_the_shell(self):
        # mono behaves the same either way, so this can only look at the source.
        for source in ("md_edit.cs", "launcher.cs"):
            with self.subTest(source=source):
                code = (ROOT / source).read_text(encoding="utf-8")
                starts = code.count("new ProcessStartInfo")
                self.assertEqual(re.findall(r"UseShellExecute = (\w+)", code), ["false"] * starts)
                self.assertEqual(code.count("Process.Start("), starts)


@unittest.skipUnless(MCS and MONO and os.name == "posix", "needs mcs and mono")
class MdEdit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._build = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._build.cleanup)
        cls.exe = Path(cls._build.name) / "md_edit.exe"
        compile_cs("md_edit.cs", cls.exe)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "md_edit.exe").write_bytes(self.exe.read_bytes())
        (self.dir / "bin").mkdir()
        self.log = self.dir / "log"
        fake_program(self.dir / "bin" / "notepad.exe", self.log)

    def edit(self, *args, opens: bool, env=None, cwd=None):
        self.log.unlink(missing_ok=True)
        result = subprocess.run(
            [MONO, str(self.dir / "md_edit.exe"), *args], cwd=cwd or self.dir,
            env={**os.environ, "LC_ALL": "C.UTF-8",
                 "PATH": f"{self.dir / 'bin'}:{os.environ['PATH']}", **(env or {})},
            capture_output=True, text=True, encoding="utf-8")
        return result, read_log(self.log, expect_line=opens)

    def test_opens_existing_markdown_as_one_argument(self):
        for name in ("C:\\notes\\a.md", "d:\\내 문서\\메모 & 100%25 🐱.MarkDown",
                     "C:\\notes\\-r.md", "C:\\console\\nul-model.md"):
            with self.subTest(name=name):
                (self.dir / name).touch()
                result, log = self.edit("mdedit:" + quote(name, safe=""), opens=True)
                self.assertEqual((result.returncode, log), (0, ["notepad.exe|" + name]))

    def test_tolerates_slashes(self):
        (self.dir / "C:\\notes\\a.md").touch()
        result, log = self.edit("MDEDIT:///C:/notes/a.md", opens=True)
        self.assertEqual((result.returncode, log), (0, ["notepad.exe|C:\\notes\\a.md"]))

    def test_rejects(self):
        # Each target exists where Linux allows it, so the text alone is refused.
        for name in (
                'C:\\a.md" /p "x.md', "\\\\host\\share\\a.md", "//host/share/a.md",
                "\\\\?\\C:\\a.md", "\\\\.\\C:\\a.md", "-p.md", "/p.md", "a.md", "C:a.md",
                "C:\\run.exe", "C:\\run.exe:x.md", "C:\\a.md\n", "C:\\a\tb.md",
                "C:\\a.md ", "C:\\a.md.", "C:\\*.md", "C:\\NUL.md", "C:\\com1 .x.md",
                "C:\\con\\a.md", "C:\\", "", " "):
            with self.subTest(name=name):
                if name.strip() and "/" not in name:
                    (self.dir / name).touch()
                result, log = self.edit("mdedit:" + quote(name, safe=""), opens=False)
                self.assertEqual((result.returncode, log), (1, []))
                self.assertIn("열지 않았습니다", result.stderr)

    def test_empty_link_is_not_reported_as_a_bad_path(self):
        # What md_view.py puts on the edit button of its message page.
        result, log = self.edit("mdedit:", opens=False)
        self.assertEqual((result.returncode, log), (1, []))
        self.assertIn("편집할 파일이 없습니다", result.stderr)

    def test_rejects_missing_file_double_encoding_and_extra_arguments(self):
        (self.dir / "C:\\a.md").touch()
        for args in (["mdedit:C%3A%5Cmissing.md"], ["mdedit:C%253A%255Ca.md"],
                     ["mdedit:C%3A%5Ca.md", "/p"], ["file:C%3A%5Ca.md"], []):
            with self.subTest(args=args):
                result, log = self.edit(*args, opens=False)
                self.assertEqual((result.returncode, log), (1, []))

    def test_ignores_programs_in_the_starting_folder(self):
        start = self.dir / "start"
        start.mkdir()
        (start / "C:\\a.md").touch()
        for name in ("notepad.exe", "ed.exe"):
            fake_program(start / name, self.dir / "planted")
        fake_program(self.dir / "bin" / "ed.exe", self.log)
        for editor in ("notepad.exe", "ed.exe"):
            with self.subTest(editor=editor):
                (self.dir / "editor.txt").write_text(editor, encoding="utf-8")
                _, log = self.edit("mdedit:C%3A%5Ca.md", opens=True, cwd=start)
                self.assertEqual(log, [editor + "|C:\\a.md"])
        self.assertFalse((self.dir / "planted").exists())

    def edit_with(self, editor_txt, env=None):
        """Open a valid file with this editor.txt; return stderr and the log."""
        (self.dir / "editor.txt").write_text(editor_txt, encoding="utf-8")
        (self.dir / "C:\\a.md").touch()
        result, log = self.edit("mdedit:C%3A%5Ca.md", opens=True, env=env)
        self.assertEqual(result.returncode, 0)
        return result.stderr, log

    def test_editor_txt_example_expands_environment_variables(self):
        # The %LOCALAPPDATA% example shipped in editor.example.txt, uncommented.
        example = next(line.lstrip("# ") for line in
                       (ROOT / "editor.example.txt").read_text(encoding="utf-8").splitlines()
                       if "%LOCALAPPDATA%\\" in line)
        # mono turns the backslashes of a program name into slashes.
        code = self.dir / example.replace("%LOCALAPPDATA%", "local").replace("\\", "/")
        code.parent.mkdir(parents=True)
        fake_program(code, self.log)
        for line in (example, f'"{example}"'):
            with self.subTest(line=line):
                stderr, log = self.edit_with("# note\n" + line + "\n", env={"LOCALAPPDATA": str(self.dir / "local")})
                self.assertEqual((stderr, log), ("", ["Code.exe|C:\\a.md"]))

    def test_says_when_falling_back_to_notepad(self):
        fake_program(self.dir / "bin" / "code.cmd", self.log)
        for editor in ("missing-editor.exe", "%NOT_SET_HERE%\\x.exe", "code.cmd"):
            with self.subTest(editor=editor):
                stderr, log = self.edit_with(editor)
                self.assertEqual(log, ["notepad.exe|C:\\a.md"])
                self.assertIn(editor, stderr)
                self.assertIn("메모장으로 열었습니다", stderr)

    def test_default_notepad_is_silent(self):
        (self.dir / "C:\\a.md").touch()
        result, log = self.edit("mdedit:C%3A%5Ca.md", opens=True)      # a new installation: no editor.txt
        self.assertEqual((result.stderr, log), ("", ["notepad.exe|C:\\a.md"]))
        for text in ("# only comments\n", (ROOT / "editor.example.txt").read_text(encoding="utf-8")):
            stderr, log = self.edit_with(text)
            self.assertEqual((stderr, log), ("", ["notepad.exe|C:\\a.md"]))


if __name__ == "__main__":
    unittest.main()
