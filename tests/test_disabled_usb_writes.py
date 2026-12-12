import subprocess
import sys
import unittest
from pathlib import Path


TOOLS = Path(__file__).resolve().parents[1] / "tools"


class DisabledUsbWriteTests(unittest.TestCase):
    def test_legacy_write_requests_fail_before_usb_is_needed(self):
        requests = {
            "g81_write_probe.py": ["--addr", "2", "--flip", "--yes-write"],
            "g81_ram_unlock.py": ["--noop", "--yes-write"],
        }
        for script, args in requests.items():
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, "-S", str(TOOLS / script), *args],
                    capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn("USB writes disabled", result.stderr)
