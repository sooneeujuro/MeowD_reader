"""update.ps1 must never call a failed update "up to date", and must not apply or
run anything it could not check against the repository's own hashes.

The whole script runs under PowerShell with the two download cmdlets replaced by
functions that serve a folder; nothing goes over the network.
"""
import hashlib
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from winlib import PWSH, ROOT, run_pwsh

HARNESS = r"""
Add-Type -Namespace Win32 -Name Shell -MemberDefinition 'public static void SHChangeNotify(int a, int b, System.IntPtr c, System.IntPtr d) {}'
function Add-Type {}
function Start-Process {}
function Invoke-RestMethod($Uri, [switch]$UseBasicParsing) {
    if ($env:OFFLINE) { throw $env:OFFLINE }
    if ($Uri -like '*/commits/main') { return '{"sha":"c0ffee","commit":{"tree":{"sha":"7ree"}}}' | ConvertFrom-Json }
    if ($Uri -like '*/git/trees/7ree`?*') { return Get-Content "$PSScriptRoot/tree.json" -Raw | ConvertFrom-Json }
    throw "unexpected $Uri"
}
function Invoke-WebRequest($Uri, $OutFile, [switch]$UseBasicParsing) {
    if ($env:OFFLINE) { throw 'no network' }
    if ($Uri -notmatch '/MeowD_reader/(?:c0ffee|main)/(.+)$') { throw "unexpected $Uri" }
    Add-Content "$PSScriptRoot/requested" $Uri
    if ($Matches[1] -eq $env:FAILS) { throw "404 $Uri" }
    Copy-Item "$PSScriptRoot/remote/$($Matches[1])" $OutFile
}
& "$PSScriptRoot/app/update.ps1"
"""
BUILD = """
if ($env:BUILD_FAILS) { throw 'compile error' }
'BUILD RAN'
Set-Content "$PSScriptRoot/md_view.exe" x; Set-Content "$PSScriptRoot/md_edit.exe" x
"""
NAMES = ("md_view.py", "launcher.cs", "md_edit.cs", "build.ps1", "register.ps1",
         "unregister.ps1", "update.ps1", "editor.txt", "icon.ico", "vendor/tex-svg.js",
         "vendor/LICENSE-MathJax.txt", "vendor/README.md")


@unittest.skipUnless(PWSH, "pwsh not found")
class Update(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.app = self.dir / "app"
        for folder in ("app", "remote"):
            (self.dir / folder / "vendor").mkdir(parents=True)
            for name in NAMES:
                self.put(f"{folder}/{name}", "old " + name)
            self.put(f"{folder}/update.ps1", (ROOT / "update.ps1").read_text(encoding="utf-8"))
            self.put(f"{folder}/build.ps1", BUILD)
        for path in self.app.iterdir():     # sources from before the last build
            os.utime(path, (1, 1))
        for exe in ("md_view.exe", "md_edit.exe"):
            self.put(f"app/{exe}", "built")
            os.utime(self.app / exe, (1000, 1000))  # older than anything a test writes
        self.put("harness.ps1", HARNESS)
        self.publish()

    def put(self, name, text):
        (self.dir / name).write_text(text, encoding="utf-8", newline="")

    def publish(self):
        """List the current remote files the way GitHub's tree API does."""
        tree = []
        for name in NAMES:
            if not (self.dir / "remote" / name).exists():
                continue
            data = (self.dir / "remote" / name).read_bytes()
            sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
            tree.append({"path": name, "type": "blob", "sha": sha})
        self.put("tree.json", json.dumps({"tree": tree}))

    def update(self, **env):
        result = run_pwsh(self.dir / "harness.ps1", self.dir, env)
        return result.returncode, result.stdout + result.stderr

    def snapshot(self):
        return {p: p.read_bytes() for p in self.app.rglob("*") if p.is_file()}

    def assert_refused(self, **env):
        before = self.snapshot()
        code, out = self.update(**env)
        self.assertEqual(code, 1, out)
        self.assertIn("업데이트 실패", out)
        for word in ("최신입니다", "완료", "BUILD RAN"):
            self.assertNotIn(word, out)
        self.assertEqual(self.snapshot(), before)
        return out

    def test_up_to_date(self):
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn("이미 최신입니다", out)
        self.assertNotIn("BUILD RAN", out)

    def test_offline_is_a_failure(self):
        self.assertNotIn("요청 한도", self.assert_refused(OFFLINE="no network"))

    def test_rate_limit_is_explained(self):
        for message in ("The remote server returned an error: (403) Forbidden.",
                        "Response status code does not indicate success: 429 (Too Many Requests)."):
            with self.subTest(message=message):
                self.assertIn("요청 한도", self.assert_refused(OFFLINE=message))

    def test_one_failed_download_changes_nothing(self):
        self.put("remote/md_view.py", "new engine")
        self.publish()
        self.assert_refused(FAILS="icon.ico")

    def test_content_that_does_not_match_the_repository_is_not_run(self):
        self.put("remote/launcher.cs", "new launcher")
        self.publish()
        self.put("remote/build.ps1", "'BUILD RAN'  # altered on the way")
        self.assert_refused()

    def test_engine_change_needs_no_build(self):
        self.put("remote/md_view.py", "new engine")
        self.publish()
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn("갱신됨: md_view.py", out)
        self.assertNotIn("BUILD RAN", out)
        self.assertEqual((self.app / "md_view.py").read_text(), "new engine")

    def test_updates_itself(self):
        new = (ROOT / "update.ps1").read_text(encoding="utf-8") + "# newer\n"
        self.put("remote/update.ps1", new)
        self.publish()
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertEqual((self.app / "update.ps1").read_bytes(), new.encode("utf-8"))

    def test_downloads_everything_from_the_resolved_commit(self):
        self.update()
        urls = (self.dir / "requested").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(urls), len(NAMES) - 2)     # not the math bundle and the editor setting: both are there
        for url in urls:
            self.assertIn("/c0ffee/", url)

    def test_failed_build_is_retried_not_reported_as_up_to_date(self):
        self.put("remote/launcher.cs", "new launcher")
        self.publish()
        code, out = self.update(BUILD_FAILS="1")
        self.assertEqual(code, 1, out)
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn("BUILD RAN", out)
        self.assertNotIn("최신입니다", out)
        self.assertIn("이미 최신입니다", self.update()[1])

    def test_changed_source_is_built_even_if_the_exe_is_dated_ahead(self):
        ahead = time.time() + 86400
        for name in ("launcher.cs", "md_edit.cs", "icon.ico"):
            with self.subTest(name=name):
                for exe in ("md_view.exe", "md_edit.exe"):
                    os.utime(self.app / exe, (ahead, ahead))
                self.put(f"remote/{name}", "new " + name)
                self.publish()
                code, out = self.update()
                self.assertEqual(code, 0, out)
                self.assertIn("BUILD RAN", out)

    def test_missing_icon_does_not_stop_the_update(self):
        (self.app / "icon.ico").unlink()
        (self.dir / "remote" / "icon.ico").unlink()
        self.publish()
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn("이미 최신입니다", out)

    def test_the_chosen_editor_is_kept(self):
        self.put("app/editor.txt", "mine.exe")
        self.put("remote/editor.txt", "new comments")
        self.put("remote/md_view.py", "new engine")
        self.publish()
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertIn("갱신됨: md_view.py", out)
        self.assertEqual((self.app / "editor.txt").read_text(), "mine.exe")
        (self.app / "editor.txt").unlink()
        self.update()
        self.assertEqual((self.app / "editor.txt").read_text(), "new comments")

    def test_fetches_missing_math_bundle(self):
        shutil.rmtree(self.app / "vendor")
        code, out = self.update()
        self.assertEqual(code, 0, out)
        for name in ("tex-svg.js", "LICENSE-MathJax.txt", "README.md"):
            self.assertEqual((self.app / "vendor" / name).read_text(), "old vendor/" + name)

    def test_replaced_math_bundle_and_its_notice_are_fetched(self):
        for name in ("tex-svg.js", "LICENSE-MathJax.txt", "README.md"):
            self.put(f"remote/vendor/{name}", "new " + name)
        self.publish()
        code, out = self.update()
        self.assertEqual(code, 0, out)
        self.assertNotIn("BUILD RAN", out)
        for name in ("tex-svg.js", "LICENSE-MathJax.txt", "README.md"):
            self.assertIn("vendor/" + name, out)
            self.assertEqual((self.app / "vendor" / name).read_text(), "new " + name)
        self.assertIn("이미 최신입니다", self.update()[1])
        urls = (self.dir / "requested").read_text(encoding="utf-8")
        self.assertEqual(urls.count("vendor/tex-svg.js"), 1)    # 2 MB, only when it differs


if __name__ == "__main__":
    unittest.main()
