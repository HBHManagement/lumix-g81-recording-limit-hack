import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

from test_upd_container import fixture, upd
import g81_codec
import g81_decode
import local_outputs
import new_outputs


class DecodeIntegrityTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = directory / "fixture.bin"
        self.output = directory / "decoded.bin"
        self.meta = directory / "module.json"
        self.key = bytes(range(16))
        self.plaintext = b"synthetic module"
        image = bytearray(fixture())
        image[-16:] = g81_codec.cbc_encrypt(self.plaintext, self.key, bytes(16), 5)
        image[upd.TABLE_OFF + 28:upd.TABLE_OFF + 60] = hashlib.sha256(self.plaintext).digest()
        struct.pack_into("<I", image, 0x40, zlib.crc32(image[0x200:]))
        self.source.write_bytes(image)
        self.enterContext(patch.multiple(upd, G81_STOCK_SIZE=len(image), G81_MODULE_COUNT=1))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def invoke(self, key, output=None):
        return g81_decode.main([
            str(self.source), "--module", "fixture", "--key", key.hex(),
            "--out", str(output or self.output), "--meta", str(self.meta),
        ])

    def test_decodes_relative_module_and_verifies_digest(self):
        self.assertEqual(self.invoke(self.key), 0)
        self.assertEqual(self.output.read_bytes(), self.plaintext)
        self.assertEqual(json.loads(self.meta.read_text())["rel"], 0x200)

    def test_decoder_reports_a_stdout_write_without_progress(self):
        for stalled in (0, None):
            with self.subTest(stalled=stalled):
                output = io.BytesIO()
                write = output.write
                remaining_results = iter((stalled,))

                def limited_write(data):
                    if not output.tell():
                        return write(data[:1])
                    return next(remaining_results)

                with contextlib.redirect_stdout(SimpleNamespace(buffer=output)), \
                     contextlib.redirect_stderr(io.StringIO()) as stderr, \
                     patch.object(output, "write", side_effect=limited_write):
                    status = g81_decode.main([
                        str(self.source), "--module", "fixture", "--key", self.key.hex(),
                    ])

                self.assertEqual(output.getvalue(), self.plaintext[:1])
                self.assertEqual(status, 1)
                self.assertIn("Binary stdout write made no progress", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "renaming an output directory is tested on POSIX")
    def test_decoder_reports_an_unverified_pair_without_printing_success(self):
        parent = self.output.parent / "outputs"
        parent.mkdir()
        moved = parent.with_name("moved")
        self.output = parent / self.output.name
        self.output.write_bytes(b"previous result")
        self.meta.write_bytes(b"previous metadata")
        verify = local_outputs.verify_published_output
        checks = 0

        def verify_and_move(path, expected):
            nonlocal checks
            verify(path, expected)
            if path == self.output:
                checks += 1
                if checks == 2:
                    parent.rename(moved)
                    parent.mkdir()
                    self.output.write_bytes(b"unrelated result")

        with patch.object(local_outputs, "verify_published_output", side_effect=verify_and_move), \
             contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(self.invoke(self.key), 3)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Publication completed before the output path became unavailable", self.errors.getvalue())
        self.assertEqual(self.output.read_bytes(), b"unrelated result")
        self.assertEqual((moved / self.output.name).read_bytes(), self.plaintext)
        self.assertEqual(json.loads(self.meta.read_text())["name"], "fixture")

    def test_bad_key_leaves_no_outputs(self):
        self.assertEqual(self.invoke(bytes(16)), 1)
        self.assertIn("SHA-256 mismatch", self.errors.getvalue())
        self.assertFalse(self.output.exists())
        self.assertFalse(self.meta.exists())

    def test_decoder_preserves_input_when_output_is_an_alias(self):
        original = self.source.read_bytes()
        self.assertEqual(self.invoke(self.key, self.source), 1)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(self.meta.exists())

    @unittest.skipIf(os.name == "nt", "renaming an output directory is tested on POSIX")
    def test_decoder_preserves_both_destinations_when_the_directory_changes_during_read(self):
        parent = self.source.parent / "intended-output"
        moved = parent.with_name("moved")
        parent.mkdir()
        self.output = parent / self.output.name
        self.output.write_bytes(b"previous result")
        self.meta.write_bytes(b"previous metadata")
        before = self.source.read_bytes()
        read = g81_decode.read_g81_input

        def read_and_move(path):
            result = read(path)
            parent.rename(moved)
            parent.mkdir()
            self.output.write_bytes(b"unrelated result")
            return result

        with patch.object(g81_decode, "read_g81_input", side_effect=read_and_move):
            self.assertEqual(self.invoke(self.key), 1)
        self.assertIn("Requested output directory changed before publication", self.errors.getvalue())
        self.assertEqual(self.output.read_bytes(), b"unrelated result")
        self.assertEqual((moved / self.output.name).read_bytes(), b"previous result")
        self.assertEqual(self.meta.read_bytes(), b"previous metadata")
        self.assertEqual(self.source.read_bytes(), before)

    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows privileges")
    def test_decoder_rejects_output_directory_retargeted_to_input_during_processing(self):
        parent = self.source.parent / "intended-output"
        parent.mkdir()
        link = self.source.parent / "link"
        link.symlink_to(parent, target_is_directory=True)
        before = self.source.read_bytes()
        decode_module = g81_decode.decode_module

        def decode_and_retarget(*args):
            result = decode_module(*args)
            link.unlink()
            link.symlink_to(self.source.parent, target_is_directory=True)
            return result

        with patch.object(g81_decode, "decode_module", side_effect=decode_and_retarget):
            self.assertEqual(self.invoke(self.key, link / self.source.name), 1)
        self.assertIn("Requested output directory changed before publication", self.errors.getvalue())
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(self.meta.exists())
        self.assertEqual(list(parent.iterdir()), [])

    def test_invalid_module_output_path_leaves_no_metadata(self):
        self.output.mkdir()
        self.assertEqual(self.invoke(self.key), 1)
        self.assertFalse(self.meta.exists())

    def test_invalid_metadata_path_leaves_no_module_output(self):
        self.meta = self.meta.parent / "missing" / "module.json"
        self.assertEqual(self.invoke(self.key), 1)
        self.assertFalse(self.output.exists())

    def test_unknown_module_kind_fails_before_creating_outputs(self):
        image = bytearray(self.source.read_bytes())
        struct.pack_into("<I", image, upd.TABLE_OFF + 24, 2)
        struct.pack_into("<I", image, 0x40, zlib.crc32(image[0x200:]))
        self.source.write_bytes(image)
        self.assertEqual(self.invoke(self.key), 1)
        self.assertIn("not a supported encrypted module", self.errors.getvalue())
        self.assertFalse(self.output.exists())
        self.assertFalse(self.meta.exists())

    def test_decodes_one_named_module_and_rejects_duplicate_entries(self):
        plaintext = bytes(range(96))
        iv = bytes(reversed(range(16)))
        module_offset = 0x1000
        stored_offset = module_offset - upd.CRC_START
        image = bytearray(module_offset + len(plaintext))
        image[:upd.TABLE_OFF] = fixture()[:upd.TABLE_OFF]
        struct.pack_into("<III", image, upd.HDR2_OFF + 0x40, stored_offset, len(plaintext), 24)
        struct.pack_into("<I", image, 0x3C, stored_offset + len(plaintext))
        entry_offset = upd.TABLE_OFF + 3 * upd.ENTRY_SIZE
        struct.pack_into("<12s4I32s16s", image, entry_offset, b"program", stored_offset,
                         len(plaintext), 0, 3, hashlib.sha256(plaintext).digest(), iv)
        image[module_offset:] = g81_codec.cbc_encrypt(plaintext, self.key, iv, 5)
        struct.pack_into("<I", image, 0x40, zlib.crc32(image[upd.CRC_START:]))
        self.source.write_bytes(image)
        with patch.multiple(upd, G81_STOCK_SIZE=len(image), G81_MODULE_COUNT=24):
            self.assertEqual(g81_decode.main([
                str(self.source), "--module", "program", "--key", self.key.hex(),
                "--out", str(self.output), "--meta", str(self.meta),
            ]), 0)

        self.assertEqual(self.output.read_bytes(), plaintext)
        self.assertEqual(json.loads(self.meta.read_text())["rel"], stored_offset)

        image.extend(image[module_offset:])
        duplicate = entry_offset + upd.ENTRY_SIZE
        image[duplicate:duplicate + upd.ENTRY_SIZE] = image[entry_offset:duplicate]
        struct.pack_into("<I", image, duplicate + 12, stored_offset + len(plaintext))
        struct.pack_into("<I", image, upd.HDR2_OFF + 0x44, 2 * len(plaintext))
        struct.pack_into("<II", image, 0x3C, stored_offset + 2 * len(plaintext),
                         zlib.crc32(image[upd.CRC_START:]))
        self.source.write_bytes(image)
        with patch.multiple(upd, G81_STOCK_SIZE=len(image), G81_MODULE_COUNT=24):
            self.assertEqual(g81_decode.main([
                str(self.source), "--module", "program", "--key", self.key.hex(),
                "--out", str(self.output), "--meta", str(self.meta),
            ]), 1)
        self.assertIn("Expected one module named 'program', found 2", self.errors.getvalue())
        self.assertEqual(self.output.read_bytes(), plaintext)

    def test_metadata_requires_file_output_before_input_read(self):
        with patch.object(g81_decode, "read_g81_input") as read:
            with self.assertRaises(SystemExit) as exc:
                g81_decode.main([str(self.source), "--module", "fixture", "--meta", str(self.meta)])
        self.assertEqual(exc.exception.code, 2)
        self.assertIn("--meta requires --out", self.errors.getvalue())
        self.assertFalse(self.meta.exists())
        read.assert_not_called()

    def test_dangling_metadata_link_preserves_existing_output(self):
        target = self.meta.parent / "missing" / "module.json"
        self.meta.symlink_to(target)
        self.output.write_bytes(b"previous output")
        self.assertEqual(self.invoke(self.key), 1)
        self.assertEqual(self.output.read_bytes(), b"previous output")
        self.assertEqual(self.meta.readlink(), target)

    def test_metadata_publication_failure_restores_an_existing_binary(self):
        self.output.write_bytes(b"previous output")
        alias = self.output.with_name("alias.bin")
        alias.hardlink_to(self.output)
        self.meta.write_bytes(b"previous metadata")
        replace = local_outputs.os.replace

        def fail_metadata(temp, destination, **kwargs):
            if Path(destination).name == self.meta.name:
                raise OSError("test metadata I/O failure")
            return replace(temp, destination, **kwargs)

        with patch.object(local_outputs.os, "replace", side_effect=fail_metadata):
            self.assertEqual(self.invoke(self.key), 1)
        self.assertIn("test metadata I/O failure", self.errors.getvalue())
        self.assertEqual(self.output.read_bytes(), b"previous output")
        self.assertTrue(self.output.samefile(alias))
        self.assertEqual(self.meta.read_bytes(), b"previous metadata")
        self.assertEqual(list(self.output.parent.glob(".g81-output-*.tmp")), [])

    def test_metadata_publication_failure_removes_a_new_binary(self):
        publish = local_outputs.publish_new_output

        def fail_metadata(temp, destination, **kwargs):
            if destination == self.meta:
                raise OSError("test metadata I/O failure")
            return publish(temp, destination, **kwargs)

        with patch.object(local_outputs, "publish_new_output", side_effect=fail_metadata):
            self.assertEqual(self.invoke(self.key), 1)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.meta.exists())

    def test_rollback_leaves_a_concurrent_replacement_and_keeps_recovery_copy(self):
        self.output.write_bytes(b"previous output")
        replacement = self.output.with_name("replacement.bin")
        replacement.write_bytes(b"another process's output")

        def fail_metadata(temp, destination, **kwargs):
            local_outputs.os.replace(replacement, self.output)
            raise OSError("test metadata I/O failure")

        with patch.object(local_outputs, "publish_new_output", side_effect=fail_metadata):
            self.assertEqual(self.invoke(self.key), 1)
        self.assertEqual(self.output.read_bytes(), b"another process's output")
        recovery, = self.output.parent.glob(".g81-output-*.tmp/original")
        self.assertEqual(recovery.read_bytes(), b"previous output")
        self.assertIn(f"recovery copy at {recovery}", self.errors.getvalue())

    def test_interrupt_after_rename_restores_old_pair_with_lock_held(self):
        self.output.write_bytes(b"previous output")
        self.meta.write_bytes(b"previous metadata")
        replace = local_outputs.os.replace
        output_replacements = []

        def interrupt_first_publication(temp, destination, **kwargs):
            if Path(destination).name != self.output.name:
                return replace(temp, destination, **kwargs)
            with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                new_outputs.write_new_output(self.output, b"competing result")
            replace(temp, destination, **kwargs)
            output_replacements.append(self.output)
            if len(output_replacements) == 1:
                signal.raise_signal(signal.SIGINT)

        with patch.object(local_outputs.os, "replace", side_effect=interrupt_first_publication):
            self.assertEqual(self.invoke(self.key), 130)
        self.assertEqual(output_replacements, [self.output, self.output])
        self.assertEqual(self.output.read_bytes(), b"previous output")
        self.assertEqual(self.meta.read_bytes(), b"previous metadata")
        self.assertEqual(list(self.output.parent.glob(".g81-output-*.tmp")), [])
