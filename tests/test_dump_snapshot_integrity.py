import contextlib
import errno
import io
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import g81_service_read as reader
import g81_vollsnap as snapshot
import new_outputs


class DumpSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.output = self.directory / "result.bin"
        self.block = bytes(reader.BLOCK_BYTES)
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def test_existing_dump_is_not_appended_to(self):
        transport = Mock()
        transport.read_block.return_value = self.block
        self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 0)
        self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 1)
        transport.read_block.assert_called_once()
        self.assertEqual(self.output.read_bytes(), self.block)

    @unittest.skipIf(os.name == "nt", "POSIX streamed publication preflight")
    def test_unsupported_publication_is_detected_before_opening_usb(self):
        transport = Mock()
        unsupported = OSError(errno.ENOTSUP, "test filesystem does not support hard links")
        with patch("ctypes.CDLL", return_value=object()), \
             patch.object(new_outputs.os, "link", side_effect=unsupported), \
             patch.object(reader.Transport, "open", return_value=transport) as connect, \
             patch.object(sys, "argv", ["read", "--check", "--dump", "0x400", "--outfile", str(self.output)]), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            with self.assertRaises(SystemExit) as exc:
                reader.main()
        self.assertEqual(exc.exception.code, 2)
        self.assertIn("Could not publish a dump", stderr.getvalue())
        connect.assert_not_called()
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.directory.glob(".g81-output-*.tmp")), [])

    @unittest.skipIf(os.name == "nt", "POSIX streamed publication")
    def test_interrupt_after_publishing_reports_the_complete_first_block(self):
        transport = Mock()
        publish = reader.publish_open_output

        def read_first_block(*args):
            self.assertFalse(self.output.exists())
            return self.block

        def publish_and_interrupt(*args, **kwargs):
            publish(*args, **kwargs)
            raise KeyboardInterrupt

        transport.read_block.side_effect = read_first_block
        with patch.object(reader, "publish_open_output", side_effect=publish_and_interrupt), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(reader.dump_blocks(transport, 0x400, 2, 0, self.output), 130)
        transport.read_block.assert_called_once()
        self.assertEqual(self.output.read_bytes(), self.block)
        self.assertIn(f"Dump incomplete (1/2 blocks): interrupted. Partial file: {self.output}", stderr.getvalue())
        self.assertEqual(list(self.directory.glob(".g81-output-*.tmp")), [])

    @unittest.skipIf(os.name == "nt", "POSIX streamed publication")
    def test_dump_reports_recovery_name_when_staged_identity_cannot_be_checked(self):
        transport = Mock()
        transport.read_block.return_value = self.block
        file_stat = os.stat

        def fail_staged_lookup(path, *args, **kwargs):
            if kwargs.get("dir_fd") is not None and Path(path).name.startswith(".g81-output-dump-"):
                raise OSError(errno.EIO, "test recovery lookup failure")
            return file_stat(path, *args, **kwargs)

        with patch.object(reader, "publish_open_output", side_effect=OSError(errno.EIO, "test publication failure")), \
             patch.object(os, "stat", side_effect=fail_staged_lookup), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 1)
        recovery, = (path for path in self.directory.rglob(".g81-output-dump-*.tmp") if path.is_file())
        self.assertEqual(recovery.read_bytes(), self.block)
        self.assertFalse(self.output.exists())
        self.assertIn(str(self.output), stderr.getvalue())
        self.assertIn(f"Partial file: {recovery}", stderr.getvalue())
        self.assertIn("test recovery lookup failure", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX streamed publication")
    def test_dump_checks_and_recovers_the_staged_block_after_destination_lookup_fails(self):
        for lose_stage in (False, True):
            with self.subTest(lose_stage=lose_stage), tempfile.TemporaryDirectory(dir=self.directory) as directory:
                root = Path(directory)
                output = root / "result.bin"
                transport = Mock()
                transport.read_block.return_value = b"r" * reader.BLOCK_BYTES
                native_stat = os.stat

                def fail_publication(staged, *args, **kwargs):
                    if lose_stage:
                        staged.unlink()
                    raise OSError(errno.EIO, "test publication failure")

                def fail_destination_lookup(path, *args, **kwargs):
                    if kwargs.get("dir_fd") is not None and path == output.name:
                        raise OSError(errno.EIO, "test destination lookup failure")
                    return native_stat(path, *args, **kwargs)

                with patch.object(reader, "publish_open_output", side_effect=fail_publication), \
                     patch.object(os, "stat", side_effect=fail_destination_lookup), \
                     contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, output), 1)
                self.assertFalse(output.exists())
                retained, = root.rglob(".g81-output-dump-*.tmp")
                self.assertEqual(retained.name.startswith(".g81-output-dump-recovery-"), lose_stage)
                self.assertEqual(retained.read_bytes(), b"r" * reader.BLOCK_BYTES)
                self.assertIn("test destination lookup failure", stderr.getvalue())
                self.assertIn("Dump incomplete (1/1 blocks)", stderr.getvalue())
                self.assertIn(f"Partial file: {retained}", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX streamed publication")
    def test_dump_refuses_to_publish_a_replaced_staging_file_and_recovers_the_block(self):
        transport = Mock()
        replacement = b"unrelated data"

        def replace_before_publication(*args):
            staged, = (path for path in self.directory.rglob(".g81-output-dump-*.tmp") if path.is_file())
            staged.unlink()
            staged.write_bytes(replacement)
            return self.block

        transport.read_block.side_effect = replace_before_publication
        with patch.object(new_outputs, "rename_no_replace", wraps=new_outputs.rename_no_replace) as publish, \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 1)
        publish.assert_not_called()
        self.assertFalse(self.output.exists())
        recovery, = self.directory.rglob(".g81-output-dump-recovery-*.tmp")
        unrelated, = (path for path in self.directory.rglob(".g81-output-dump-*.tmp")
                      if path.is_file() and path != recovery)
        self.assertEqual(unrelated.read_bytes(), replacement)
        self.assertEqual(recovery.read_bytes(), self.block)
        self.assertIn(f"Partial file: {recovery}", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX streamed publication")
    def test_short_or_failed_recovery_reports_the_actual_remainder_and_no_complete_blocks(self):
        for write_error in (None, OSError(errno.EIO, "test recovery write error"), KeyboardInterrupt()):
            with self.subTest(write_error=write_error), tempfile.TemporaryDirectory(dir=self.directory) as directory:
                root = Path(directory)
                output = root / "result.bin"
                transport = Mock()
                native_open = reader.open_output_file

                def lose_staged_name(*args):
                    staged, = (path for path in root.rglob(".g81-output-dump-*.tmp") if path.is_file())
                    staged.unlink()
                    return self.block

                @contextlib.contextmanager
                def open_with_partial_recovery(path, *args, **kwargs):
                    with native_open(path, *args, **kwargs) as stream:
                        if not path.name.startswith(".g81-output-dump-recovery-"):
                            yield stream
                            return
                        handle = Mock(wraps=stream)

                        def write(data):
                            count = stream.write(data[:64])
                            if write_error is not None:
                                raise write_error
                            return count

                        handle.write.side_effect = write
                        yield handle

                transport.read_block.side_effect = lose_staged_name
                with patch.object(reader, "open_output_file", open_with_partial_recovery), \
                     contextlib.redirect_stderr(io.StringIO()) as stderr:
                    expected_status = 130 if isinstance(write_error, KeyboardInterrupt) else 1
                    self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, output), expected_status)
                recovery, = root.rglob(".g81-output-dump-recovery-*.tmp")
                self.assertEqual(recovery.read_bytes(), self.block[:64])
                self.assertFalse(output.exists())
                self.assertIn("Dump incomplete (0/1 blocks)", stderr.getvalue())
                self.assertIn(f"Partial file: {recovery} (64/1024 bytes of the first block)", stderr.getvalue())

    def test_interrupt_after_complete_write_keeps_and_counts_the_block(self):
        for interrupted_index in (0, 1):
            with self.subTest(interrupted_index=interrupted_index):
                transport = Mock()
                transport.read_block.side_effect = [self.block, b"x" * reader.BLOCK_BYTES]
                output = self.output.with_name(f"interrupted-{interrupted_index}.bin")
                open_output = reader.open_output_file

                @contextlib.contextmanager
                def open_and_interrupt_after_write(*args, **kwargs):
                    with open_output(*args, **kwargs) as stream:
                        handle = Mock(wraps=stream)

                        def write(data):
                            result = stream.write(data)
                            if handle.write.call_count == interrupted_index + 1:
                                signal.raise_signal(signal.SIGINT)
                            return result

                        handle.write.side_effect = write
                        yield handle

                with patch.object(reader, "open_output_file", open_and_interrupt_after_write), \
                     contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(reader.dump_blocks(transport, 0x400, 2, 0, output), 130)
                if interrupted_index == 0 and os.name != "nt":
                    self.assertFalse(output.exists())
                    saved, = (path for path in self.directory.rglob(".g81-output-dump-*.tmp") if path.is_file())
                    saved_bytes = saved.read_bytes()
                    saved.unlink()
                else:
                    saved = output
                    saved_bytes = output.read_bytes()
                self.assertIn(f"Dump incomplete ({interrupted_index + 1}/2 blocks): interrupted.", stderr.getvalue())
                self.assertIn(f"Partial file: {saved}", stderr.getvalue())
                self.assertEqual(saved_bytes, self.block if interrupted_index == 0 else self.block + b"x" * reader.BLOCK_BYTES)

    @unittest.skipIf(os.name == "nt", "POSIX streamed publication")
    def test_failed_first_read_leaves_no_dump_and_can_be_retried(self):
        transport = Mock()
        transport.read_block.side_effect = [TimeoutError("test timeout"), self.block]
        self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 1)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.directory.glob(".g81-output-*.tmp")), [])
        self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 0)
        self.assertEqual(self.output.read_bytes(), self.block)

    @unittest.skipIf(os.name == "nt", "descriptor-based cleanup is tested on POSIX")
    def test_dump_can_retry_when_both_descriptor_identity_calls_fail(self):
        transport = Mock()
        transport.read_block.return_value = self.block
        fstat = os.fstat
        file_stat = os.stat

        def fail_file_identity(descriptor):
            info = fstat(descriptor)
            if stat.S_ISREG(info.st_mode):
                raise OSError(errno.EIO, "test identity check failed")
            return info

        def fail_descriptor_stat(path, *args, **kwargs):
            if isinstance(path, int):
                return fail_file_identity(path)
            return file_stat(path, *args, **kwargs)

        with patch.object(os, "fstat", side_effect=fail_file_identity), \
             patch.object(os, "stat", side_effect=fail_descriptor_stat):
            self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 1)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.directory.glob(".g81-output-*.tmp")), [])
        transport.read_block.assert_not_called()
        self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 0)
        self.assertEqual(self.output.read_bytes(), self.block)

    @unittest.skipIf(os.name == "nt", "descriptor-based cleanup is tested on POSIX")
    def test_dump_initialization_preserves_a_competing_destination(self):
        transport = Mock()
        fstat = os.fstat

        def add_destination_before_publication(descriptor):
            info = fstat(descriptor)
            if stat.S_ISREG(info.st_mode):
                self.output.write_bytes(b"competing result")
            return info

        with patch.object(os, "fstat", side_effect=add_destination_before_publication):
            self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 1)
        self.assertEqual(self.output.read_bytes(), b"competing result")
        self.assertEqual(list(self.directory.glob(".g81-output-*.tmp")), [])
        transport.read_block.assert_not_called()

    def test_failed_or_short_block_is_not_counted(self):
        transport = Mock()
        transport.read_block.side_effect = [self.block, b"short"]
        self.assertEqual(reader.dump_blocks(transport, 0x400, 2, 0, self.output), 1)
        self.assertEqual(self.output.read_bytes(), self.block)

    def test_write_failures_restore_the_last_complete_block_while_locked(self):
        open_path = reader.open_output_file
        for interrupted, fail_truncate in ((False, False), (True, False), (True, True)):
            with self.subTest(interrupted=interrupted, fail_truncate=fail_truncate):
                output = self.output.with_name(f"dump-{interrupted}-{fail_truncate}.bin")
                transport = Mock()
                transport.read_block.side_effect = [self.block, b"x" * reader.BLOCK_BYTES]

                @contextlib.contextmanager
                def open_with_partial_second_write(path, *args, **kwargs):
                    with open_path(path, *args, **kwargs) as stream:
                        if path != output and not path.name.startswith(".g81-output-dump-"):
                            yield stream
                            return
                        handle = Mock(wraps=stream)

                        def write(data):
                            if data == self.block:
                                return stream.write(data)
                            stream.write(data[:7])
                            if interrupted:
                                signal.raise_signal(signal.SIGINT)
                            raise OSError("test write exception")

                        def truncate(length):
                            with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                                with new_outputs.locked_outputs(output):
                                    self.fail("Truncation ran outside the dump lock")
                            if fail_truncate:
                                raise OSError("test truncate exception")
                            return stream.truncate(length)

                        handle.write.side_effect = write
                        handle.truncate.side_effect = truncate
                        yield handle

                with patch.object(reader, "open_output_file", open_with_partial_second_write), \
                     contextlib.redirect_stderr(io.StringIO()) as stderr:
                    rc = reader.dump_blocks(transport, 0x400, 2, 0, output)
                self.assertEqual(rc, 130 if interrupted else 1)
                self.assertIn("Dump incomplete (1/2 blocks)", stderr.getvalue())
                if fail_truncate:
                    self.assertIn("test truncate exception", stderr.getvalue())
                    self.assertIn("may contain a partial block", stderr.getvalue())
                    self.assertEqual(output.read_bytes(), self.block + b"x" * 7)
                else:
                    self.assertEqual(output.read_bytes(), self.block)

    def test_dump_holds_the_publisher_lock_during_streamed_reads(self):
        transport = Mock()

        def read_block(address, pause_ms):
            with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                with new_outputs.locked_outputs(self.output):
                    self.output.write_bytes(b"competing result")
            return self.block

        transport.read_block.side_effect = read_block
        self.assertEqual(reader.dump_blocks(transport, 0x400, 2, 0, self.output), 0)
        self.assertEqual(self.output.read_bytes(), self.block * 2)

    @unittest.skipUnless(sys.platform in {"darwin", "linux", "win32"}, "requires native exclusive publication")
    def test_streamed_dump_can_publish_without_a_hard_link(self):
        transport = Mock()
        transport.read_block.return_value = self.block
        unsupported = OSError(errno.ENOTSUP, "test filesystem does not support hard links")
        with patch.object(new_outputs.os, "link", side_effect=unsupported) as link, \
             patch.object(reader.Transport, "open", return_value=transport), \
             patch.object(sys, "argv", ["read", "--dump", "0x400", "--outfile", str(self.output)]):
            self.assertEqual(reader.main(), 0)
        link.assert_not_called()
        self.assertEqual(self.output.read_bytes(), self.block)

    @unittest.skipUnless(sys.platform in {"darwin", "linux"}, "POSIX native rename fallback")
    def test_dump_falls_back_to_no_replace_link_when_native_rename_is_unavailable(self):
        transport = Mock()
        transport.read_block.return_value = self.block
        with patch("ctypes.CDLL", return_value=object()):
            self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, self.output), 0)
        self.assertEqual(self.output.read_bytes(), self.block)
        self.assertEqual(list(self.directory.glob(".g81-output-*.tmp")), [])

    def test_check_is_printed_before_dump_progress_with_captured_stdout(self):
        command = """
from unittest.mock import Mock, patch
from tools import g81_service_read as reader
transport = Mock()
transport.read_half.return_value = 0x0012
transport.read_block.return_value = bytes(reader.BLOCK_BYTES)
with patch.object(reader.Transport, 'open', return_value=transport):
    raise SystemExit(reader.main())
"""
        result = subprocess.run([sys.executable, "-B", "-c", command, "--check", "--dump", "0x400",
                                 "--outfile", str(self.output)], cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertTrue(lines[0].startswith("Read test "), lines)
        self.assertTrue(lines[1].startswith("  1/1 blocks"), lines)
        self.assertTrue(lines[2].startswith("Written: "), lines)

    @unittest.skipIf(os.name == "nt", "renaming an open directory is tested on POSIX")
    def test_dump_reports_when_a_completed_file_is_in_a_renamed_directory(self):
        parent = self.directory / "outputs"
        parent.mkdir()
        renamed = parent.with_name("moved")
        path = parent / "data.bin"
        transport = Mock()

        def read_block(address, pause_ms):
            parent.rename(renamed)
            parent.mkdir()
            return self.block

        transport.read_block.side_effect = read_block
        with contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(reader.dump_blocks(transport, 0x400, 1, 0, path), 1)
        self.assertFalse(path.exists())
        self.assertEqual((renamed / path.name).read_bytes(), self.block)
        self.assertIn("Could not confirm the published file", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "renaming an open directory is tested on POSIX")
    def test_dump_does_not_write_to_a_replacement_created_during_usb_open(self):
        parent = self.directory / "outputs"
        parent.mkdir()
        moved = parent.with_name("moved")
        path = parent / "data.bin"
        transport = Mock()

        def connect():
            parent.rename(moved)
            parent.mkdir()
            return transport

        with patch.object(reader.Transport, "open", side_effect=connect), \
             patch.object(sys, "argv", ["read", "--dump", "0x400", "--outfile", str(path)]), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(reader.main(), 1)
        transport.read_block.assert_not_called()
        self.assertFalse(path.exists())
        self.assertFalse((moved / path.name).exists())
        self.assertIn("Requested output directory changed", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "POSIX permission bits and directory rename")
    def test_partial_dump_reports_moved_path_and_retains_private_file(self):
        parent = self.directory / "outputs"
        parent.mkdir()
        moved = parent.with_name("moved")
        path = parent / "data.bin"
        transport = Mock()

        def read_block(address, pause_ms):
            if address == 0x400:
                return self.block
            parent.rename(moved)
            parent.mkdir()
            raise TimeoutError("test timeout")

        transport.read_block.side_effect = read_block
        previous_umask = os.umask(0o022)
        try:
            with contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(reader.dump_blocks(transport, 0x400, 2, 0, path), 1)
        finally:
            os.umask(previous_umask)
        self.assertFalse(path.exists())
        actual = moved / path.name
        self.assertEqual(actual.read_bytes(), self.block)
        self.assertEqual(stat.S_IMODE(actual.stat().st_mode), 0o600)
        self.assertIn("Could not confirm the published file", stderr.getvalue())
        self.assertIn("test timeout", stderr.getvalue())

    def test_zero_blocks_fails_before_usb_connection(self):
        with patch.object(reader.Transport, "open") as connect, patch.object(
            sys, "argv", ["read", "--dump", "0x400", "--blocks", "0"]
        ):
            with self.assertRaises(SystemExit) as failure:
                reader.main()
        self.assertEqual(failure.exception.code, 2)
        connect.assert_not_called()

    def test_existing_cli_dump_fails_before_usb_connection(self):
        self.output.write_bytes(b"previous")
        with patch.object(reader.Transport, "open") as connect, patch.object(
            sys, "argv", ["read", "--dump", "0x400", "--outfile", str(self.output)]
        ):
            with self.assertRaises(SystemExit) as failure:
                reader.main()
        self.assertEqual(failure.exception.code, 2)
        connect.assert_not_called()
        self.assertEqual(self.output.read_bytes(), b"previous")

    def test_snapshot_rejects_empty_and_duplicate_plans(self):
        plan = self.directory / "plan.json"
        for contents in ([], [1024, "0x400"], [True], [1025]):
            with self.subTest(contents=contents):
                plan.write_text(json.dumps(contents))
                with self.assertRaises(ValueError):
                    snapshot.load_plan(plan)

    def test_snapshot_preserves_partial_result_and_fails(self):
        plan = self.directory / "plan.json"
        plan.write_text("[1024, 2048, 3072]")
        transport = Mock()
        transport.read_block.side_effect = [self.block, TimeoutError("test timeout"), bytes([42]) * reader.BLOCK_BYTES]
        with patch.object(snapshot.Transport, "open", return_value=transport), patch.object(
            sys, "argv", ["snapshot", "--plan", str(plan), "--out", str(self.output)]
        ):
            self.assertEqual(snapshot.main(), 1)
        result = json.loads(self.output.read_text())
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["error_details"], {"0x00000800": "test timeout"})
        self.assertEqual(result["requested_addresses"], ["0x00000400", "0x00000800", "0x00000c00"])
        self.assertEqual(result["blocks"], {"0x00000400": self.block.hex()})
        self.assertEqual([call.args[0] for call in transport.read_block.call_args_list], [1024, 2048])

    def test_snapshot_never_overwrites_its_plan(self):
        plan = self.directory / "plan.json"
        plan.write_text("[1024]")
        with patch.object(snapshot.Transport, "open") as connect, patch.object(
            sys, "argv", ["snapshot", "--plan", str(plan), "--out", str(plan)]
        ):
            with self.assertRaises(SystemExit) as exc:
                snapshot.main()
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(plan.read_text(), "[1024]")
        connect.assert_not_called()

    def test_interrupt_saves_partial_snapshot_and_reports_address(self):
        plan = self.directory / "plan.json"
        plan.write_text("[1024, 2048, 3072]")
        transport = Mock()
        transport.read_block.side_effect = [self.block, KeyboardInterrupt]
        with patch.object(snapshot.Transport, "open", return_value=transport), patch.object(
            sys, "argv", ["snapshot", "--plan", str(plan), "--out", str(self.output)]
        ):
            self.assertEqual(snapshot.main(), 130)
        result = json.loads(self.output.read_text())
        self.assertTrue(result["interrupted"])
        self.assertEqual(result["error_details"], {"0x00000800": "Read interrupted"})
        self.assertEqual(result["requested_addresses"], ["0x00000400", "0x00000800", "0x00000c00"])
        self.assertEqual(result["blocks"], {"0x00000400": self.block.hex()})
        self.assertEqual(transport.read_block.call_count, 2)

    def test_missing_dump_or_snapshot_parent_fails_before_usb(self):
        output = self.directory / "missing" / "output"
        commands = (
            (reader, ["--dump", "0x400", "--outfile", str(output)]),
            (snapshot, ["--out", str(output)]),
        )
        for module, args in commands:
            with self.subTest(module=module.__name__), patch.object(module.Transport, "open") as connect:
                with patch.object(sys, "argv", ["test", *args]), self.assertRaises(SystemExit) as exc:
                    module.main()
                self.assertEqual(exc.exception.code, 2)
                connect.assert_not_called()

    def test_interruption_in_progress_output_saves_all_completed_blocks(self):
        plan = self.directory / "plan.json"
        plan.write_text(json.dumps(list(range(1024, 28 * 1024, 1024))))
        transport = Mock()
        transport.read_block.return_value = self.block

        def interrupt_progress(message, **kwargs):
            if message.startswith("  26/27"):
                raise KeyboardInterrupt

        with patch.object(snapshot.Transport, "open", return_value=transport), \
             patch.object(snapshot, "print_diagnostic", side_effect=interrupt_progress), \
             patch.object(sys, "argv", ["snapshot", "--plan", str(plan), "--out", str(self.output)]):
            self.assertEqual(snapshot.main(), 130)
        result = json.loads(self.output.read_text())
        self.assertTrue(result["interrupted"])
        self.assertEqual(result["error_details"], {})
        self.assertEqual(len(result["blocks"]), 26)
        self.assertEqual(transport.read_block.call_count, 26)

    def test_closed_stdout_keeps_full_snapshot_and_dump(self):
        plan = self.directory / "plan.json"
        plan.write_text(json.dumps(list(range(1024, 28 * 1024, 1024))))
        transport = Mock()
        transport.read_block.return_value = self.block
        dump = self.directory / "dump.bin"
        with patch.object(snapshot.Transport, "open", return_value=transport), \
             patch.object(sys, "argv", ["snapshot", "--plan", str(plan), "--out", str(self.output)]), \
             patch.object(sys.stdout, "write", side_effect=BrokenPipeError("test pipe")):
            self.assertEqual(snapshot.main(), 0)
            self.assertEqual(reader.dump_blocks(transport, 0x400, 2, 0, dump), 0)
        result = json.loads(self.output.read_text())
        self.assertFalse(result["interrupted"])
        self.assertEqual(len(result["blocks"]), 27)
        self.assertEqual(dump.read_bytes(), self.block * 2)

    def test_unwritable_snapshot_destination_fails_before_usb_connection(self):
        with patch.object(new_outputs, "open_staged_file", side_effect=PermissionError("test")), \
             patch.object(snapshot.Transport, "open") as connect, \
             patch.object(sys, "argv", ["snapshot", "--out", str(self.output)]):
            with self.assertRaises(SystemExit) as exc:
                snapshot.main()
        self.assertEqual(exc.exception.code, 2)
        connect.assert_not_called()

    def test_snapshot_publication_failure_allows_retry(self):
        transport = Mock()
        transport.read_block.return_value = self.block
        publish = new_outputs.publish_new_output

        def fail_final_publication(staged, destination, **kwargs):
            if destination == self.output:
                raise OSError("test")
            publish(staged, destination, **kwargs)

        with patch.object(snapshot.Transport, "open", return_value=transport), \
             patch.object(sys, "argv", ["snapshot", "--out", str(self.output)]):
            with patch.object(new_outputs, "publish_new_output", side_effect=fail_final_publication):
                self.assertEqual(snapshot.main(), 1)
            self.assertFalse(self.output.exists())
            self.assertEqual(snapshot.main(), 0)
        self.assertEqual(len(json.loads(self.output.read_text())["blocks"]), len(snapshot.DEFAULT_BLOCKS))

    def test_snapshot_reserves_destination_from_preflight_through_publication(self):
        transport = Mock()
        transport.read_block.return_value = self.block

        def connect():
            with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                new_outputs.write_new_output(self.output, b"other capture")
            return transport

        with patch.object(snapshot.Transport, "open", side_effect=connect), \
             patch.object(sys, "argv", ["snapshot", "--out", str(self.output)]):
            self.assertEqual(snapshot.main(), 0)
        self.assertEqual(len(json.loads(self.output.read_text())["blocks"]), len(snapshot.DEFAULT_BLOCKS))

    @unittest.skipIf(os.name == "nt", "renaming an open directory is tested on POSIX")
    def test_snapshot_refuses_a_replacement_directory_before_opening_usb(self):
        import fcntl

        parent = self.directory / "outputs"
        parent.mkdir()
        output = parent / "snapshot.json"
        flock = fcntl.flock

        def lock_and_replace_parent(descriptor, operation):
            flock(descriptor, operation)
            parent.rename(parent.with_name("moved"))
            parent.mkdir()

        with patch.object(fcntl, "flock", side_effect=lock_and_replace_parent), \
             patch.object(snapshot.Transport, "open") as connect, \
             patch.object(sys, "argv", ["snapshot", "--out", str(output)]), \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            with self.assertRaises(SystemExit) as exc:
                snapshot.main()
        self.assertEqual(exc.exception.code, 2)
        connect.assert_not_called()
        self.assertIn("Requested output directory changed", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "renaming an open directory is tested on POSIX")
    def test_snapshot_keeps_its_data_and_rejects_a_replacement_path_after_reading(self):
        parent = self.directory / "outputs"
        parent.mkdir()
        renamed = parent.with_name("moved")
        output = parent / "snapshot.json"
        plan = self.directory / "plan.json"
        plan.write_text("[1024]")
        transport = Mock()

        def read_block(address, pause_ms):
            parent.rename(renamed)
            parent.mkdir()
            new_outputs.write_new_output(output, b"other capture")
            return self.block

        transport.read_block.side_effect = read_block
        with patch.object(snapshot.Transport, "open", return_value=transport), \
             patch.object(sys, "argv", ["snapshot", "--plan", str(plan), "--out", str(output)]), \
             contextlib.redirect_stdout(io.StringIO()) as stdout, \
             contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(snapshot.main(), 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(output.read_bytes(), b"other capture")
        result = json.loads((renamed / output.name).read_text())
        self.assertEqual(result["blocks"], {"0x00000400": self.block.hex()})
        self.assertIn("Could not confirm the published file", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "uses POSIX links and the POSIX name length limit")
    def test_unpublishable_snapshot_destination_fails_before_usb_connection(self):
        invalid_name = "x" * (os.pathconf(self.directory, "PC_NAME_MAX") + 1)
        unsupported = OSError(errno.ENOTSUP, "test filesystem does not support hard links")
        cases = (
            (self.directory / invalid_name, contextlib.nullcontext()),
            (self.output, patch.object(new_outputs.os, "link", side_effect=unsupported)),
        )
        for path, filesystem in cases:
            with self.subTest(path=path), filesystem, \
                 patch.object(snapshot.Transport, "open") as connect, \
                 patch.object(sys, "argv", ["snapshot", "--out", str(path)]):
                with self.assertRaises(SystemExit) as exc:
                    snapshot.main()
                self.assertEqual(exc.exception.code, 2)
                connect.assert_not_called()
