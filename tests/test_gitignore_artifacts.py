from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / ".gitignore"


class IgnoreCameraArtifactsTests(unittest.TestCase):
    def setUp(self):
        self.repository = Path(self.enterContext(tempfile.TemporaryDirectory()))
        subprocess.run(["git", "init", "--quiet", str(self.repository)], check=True)
        shutil.copyfile(SOURCE, self.repository / ".gitignore")

    def ignored(self, filename, ignore_case):
        result = subprocess.run(
            ["git", "-c", f"core.ignoreCase={ignore_case}", "check-ignore", "--no-index",
             "--quiet", "--", filename],
            cwd=self.repository, capture_output=True, text=True, timeout=5,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr)
        return result.returncode == 0

    def test_artifacts_are_ignored_even_in_a_case_sensitive_repository(self):
        filenames = (
            "sample.bin", "sample.BIN", "sample.uPd", "sample.FW", "sample.ZIP",
            "sample.HeX", "sample.IMG", "sample.RAW", "sample.DUMP", "DUMPS/export.txt",
            "Firmware/notes.txt", "g81_fw_key", ".ENV", ".env.local", "nested/.ENV.local",
            "Guard-probe.JSONL", "G81-snapshot.JSON",
            "G81F.TXT", "G81U.TXT", "g80u.txt", "nested/G85f.Txt", ".g81-output-sample.tmp",
        )
        for ignore_case in ("true", "false"):
            for name in filenames:
                with self.subTest(ignore_case=ignore_case, name=name):
                    self.assertTrue(self.ignored(name, ignore_case))

    def test_documentation_and_environment_templates_can_be_tracked(self):
        for ignore_case in ("true", "false"):
            for name in (".env.example", ".env.sample", ".env.template", "docs/manual.md"):
                with self.subTest(ignore_case=ignore_case, name=name):
                    self.assertFalse(self.ignored(name, ignore_case))
