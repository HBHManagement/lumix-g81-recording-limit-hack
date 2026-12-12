import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "g81_reencode.py"


class DisabledRepackerTests(unittest.TestCase):
    def test_legacy_invocation_preserves_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "existing.bin"
            output.write_bytes(b"existing")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "input.bin", "program", "patched.bin",
                 "--out", str(output), "--verify"],
                capture_output=True, text=True, timeout=5,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("REDACTED FOR LEGAL REASONS", result.stderr)
            self.assertEqual(output.read_bytes(), b"existing")
