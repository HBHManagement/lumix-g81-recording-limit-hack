import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import lumix_upd


class RomBackupTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = directory / "fixture.txt"
        self.output = directory / "converted.bin"
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def invoke(self, contents):
        self.source.write_text(contents)
        return lumix_upd.main(["romtxt2bin", str(self.source), str(self.output)])

    def test_converts_contiguous_hex_words_in_existing_byte_order(self):
        self.assertEqual(self.invoke("#@4:4 : DATA SIZE\nH000 0001,\nH001 0203,\n"), 0)
        self.assertEqual(self.output.read_bytes(), bytes(range(4)))

    def test_rejects_missing_duplicate_invalid_and_partial_records(self):
        for text in ("H000 AA\nH002 BB\n", "H000 AA\nH000 BB\n", "H000 AA,,BB\n",
                     "#@4:2 : DATA SIZE\nH000 AA,\n", "# empty export\n"):
            with self.subTest(text=text):
                self.assertEqual(self.invoke(text), 1)
                self.assertFalse(self.output.exists())

    def test_does_not_overwrite_existing_file(self):
        self.output.write_bytes(b"existing")
        self.assertEqual(self.invoke("H000 AA\n"), 1)
        self.assertEqual(self.output.read_bytes(), b"existing")

    def test_headerless_export_warns_that_completeness_is_unknown(self):
        self.assertEqual(self.invoke("H000 AA\n"), 0)
        self.assertEqual(self.output.read_bytes(), bytes.fromhex("AA"))
        self.assertIn("Completeness is unknown", self.errors.getvalue())
