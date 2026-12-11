import contextlib
from importlib.util import find_spec
import io
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from limit_hunt import CANDIDATES, find_all, summarize_hits
from xref_region import main as scan_xrefs
from xref_region2 import REGION_SEQUENCE, sequence_offsets


class ResearchToolsTests(unittest.TestCase):
    @unittest.skipUnless(find_spec("numpy") and find_spec("capstone"), "optional scan dependencies")
    def test_arm_ldr_with_zero_displacement_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.bin"
            for prefix in (b"", b"\xff" * 4):
                with self.subTest(prefix=prefix):
                    path.write_bytes(prefix + struct.pack("<III", 0xE59F0000, 0, 0x80532000))
                    with contextlib.redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(scan_xrefs([str(path)]), 0)
                    address = 0x80507000 + len(prefix)
                    self.assertIn(f"ARM {address:#010x}: ldr r0, [pc]  -> {address + 8:#010x}",
                                  output.getvalue())

    def test_sequence_search_uses_correct_even_byte_offsets(self):
        self.assertEqual(list(sequence_offsets(REGION_SEQUENCE)), [0])
        self.assertEqual(
            list(sequence_offsets(b"\x00" + REGION_SEQUENCE + b"\x00" + REGION_SEQUENCE)),
            [12],
        )

    @unittest.skipUnless(find_spec("numpy") and find_spec("capstone"), "optional scan dependencies")
    def test_thumb_reference_is_reported_after_undecodable_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.bin"
            for prefix in (bytes(4), b"\xff" * 4):
                with self.subTest(prefix=prefix):
                    path.write_bytes(prefix + struct.pack("<HHI", 0x4800, 0xBF00, 0x80532000))
                    with contextlib.redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(scan_xrefs([str(path)]), 0)
                    self.assertIn("THUMB 0x80507004: ldr r0, [pc, #0]  -> 0x80507008", output.getvalue())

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
        self.assertEqual(list(find_all(bytes.fromhex("3012"), [0x1230, 0x1230], "<H", 2)),
                         [(0x1230, 0, "<H", 2)])
        candidates = [value for values in CANDIDATES.values() for value in values]
        self.assertEqual(len(candidates), len(set(candidates)))

    def test_dense_matches_keep_only_the_first_six_examples(self):
        value = 0x1230
        count, examples = summarize_hits(struct.pack("<H", value) * 50_000, [value])
        self.assertEqual(count, 99_999)
        self.assertEqual(len(examples), 6)
        self.assertEqual([match[1] for match in examples], list(range(6)))
