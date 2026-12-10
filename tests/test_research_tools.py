from pathlib import Path
import subprocess
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from xref_region2 import REGION_SEQUENCE, sequence_offsets


class ResearchToolsTests(unittest.TestCase):
    def test_sequence_search_uses_correct_even_byte_offsets(self):
        self.assertEqual(list(sequence_offsets(REGION_SEQUENCE)), [0])
        self.assertEqual(
            list(sequence_offsets(b"\x00" + REGION_SEQUENCE + b"\x00" + REGION_SEQUENCE)),
            [12],
        )

    def test_cli_exposes_path_without_importing_optional_packages(self):
        for name in ("time_constants.py", "xref_region.py", "xref_region2.py"):
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, "-S", str(TOOLS / name), "--help"],
                    capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 0)
                self.assertIn("path to a local binary dump", result.stdout)
