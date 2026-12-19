import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import lumix_upd
import new_outputs


class RomBackupTests(unittest.TestCase):
    def test_closed_stdout_keeps_successful_conversion_status(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "rom.txt", Path(directory) / "result.bin"
            source.write_text("H000 0001\n", encoding="utf-8")
            receive, send = os.pipe()
            os.close(receive)
            try:
                tool = Path(__file__).resolve().parents[1] / "tools/lumix_upd.py"
                result = subprocess.run([sys.executable, "-B", str(tool), "romtxt2bin", str(source), str(output)],
                                        stdout=send, stderr=subprocess.PIPE, text=True, timeout=5)
            finally:
                os.close(send)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_bytes(), bytes.fromhex("0001"))
            self.assertIn("serial number", result.stderr)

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

    def test_partial_disk_write_keeps_final_name_available_for_retry(self):
        temporary_file = new_outputs.open_staged_file

        @contextlib.contextmanager
        def partial_writer(*args, **kwargs):
            with temporary_file(*args, **kwargs) as stream:
                original_write = stream.write
                with patch.object(stream, "write", side_effect=lambda data: original_write(data[:1])):
                    yield stream

        contents = "#@4:4 : DATA SIZE\nH000 0001,\nH001 0203,\n"
        with patch.object(new_outputs, "open_staged_file", side_effect=partial_writer):
            self.assertEqual(self.invoke(contents), 1)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.output.parent.glob(".g81-output-*.tmp")), [])
        self.assertEqual(self.invoke(contents), 0)
        self.assertEqual(self.output.read_bytes(), bytes(range(4)))
