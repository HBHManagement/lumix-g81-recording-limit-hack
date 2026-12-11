from pathlib import Path
import subprocess
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from limit_hunt import CANDIDATES, find_all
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

    def test_constant_searches_require_an_input_file(self):
        for name in ("const_scan.py", "limit_hunt.py"):
            with self.subTest(name=name):
                result = subprocess.run(
                    [sys.executable, "-S", str(TOOLS / name)],
                    capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 2)
                self.assertIn("files", result.stderr)

    def test_duplicate_candidate_values_are_counted_once(self):
        self.assertEqual(find_all(bytes.fromhex("3012"), [0x1230, 0x1230], "<H", 2),
                         [(0x1230, 0, "<H", 2)])
        candidates = [value for values in CANDIDATES.values() for value in values]
        self.assertEqual(len(candidates), len(set(candidates)))
