import contextlib
import errno
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
from tools import new_outputs


class NewOutputTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows privileges")
    def test_one_directory_is_locked_once_when_named_through_aliases(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory) / "outputs"
            parent.mkdir()
            alias = parent.with_name("OUTPUTS")
            if not alias.exists():
                alias.symlink_to(parent, target_is_directory=True)
            self.assertTrue(alias.samefile(parent))
            # Simulate each spelling surviving path canonicalization.
            with patch.object(Path, "resolve", lambda path: path):
                with new_outputs.locked_outputs(parent / "a.bin", alias / "b.json"):
                    with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                        new_outputs.write_new_output(parent / "other.bin", b"busy")

    @unittest.skipIf(os.name == "nt", "exclusive rename is used on Windows")
    def test_staged_preflight_requires_links_and_stream_preflight_does_not(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            unsupported = OSError(errno.ENOTSUP, "test filesystem does not support hard links")
            with patch.object(new_outputs.os, "link", side_effect=unsupported) as link:
                with self.assertRaises(OSError) as exc:
                    new_outputs.probe_new_destination(path)
                self.assertEqual(exc.exception.errno, errno.ENOTSUP)
                new_outputs.probe_new_destination(path, staged=False)
                link.assert_called_once()
            self.assertFalse(path.exists())
            self.assertEqual(list(path.parent.glob(".g81-output-*.tmp")), [])

    @unittest.skipIf(os.name == "nt", "uses the POSIX name length limit")
    def test_preflight_validates_the_requested_name(self):
        with tempfile.TemporaryDirectory() as directory:
            too_long = "x" * (os.pathconf(directory, "PC_NAME_MAX") + 1)
            with self.assertRaises(OSError) as exc:
                new_outputs.probe_new_destination(Path(directory) / too_long)
            self.assertEqual(exc.exception.errno, errno.ENAMETOOLONG)

    @unittest.skipIf(os.name == "nt", "uses the POSIX path length limit")
    def test_preflight_keeps_trial_names_short_on_near_limit_paths(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory).resolve()
            limit = os.pathconf(parent, "PC_PATH_MAX")
            while limit - len(os.fsencode(parent)) > 130:
                parent = parent / ("p" * 100)
                parent.mkdir()
            name_length = limit - len(os.fsencode(parent)) - 10
            path = parent / ("f" * name_length)
            for staged in (False, True):
                with self.subTest(staged=staged):
                    new_outputs.probe_new_destination(path, staged=staged)
                    self.assertEqual(list(parent.iterdir()), [])
            path.write_bytes(b"complete")
            self.assertEqual(path.read_bytes(), b"complete")

            parent /= "q" * (limit - len(os.fsencode(parent)) - 16)
            parent.mkdir()
            short_name = parent / "x.json"
            with new_outputs.reserve_new_output(short_name) as publish:
                publish(b"complete")
            self.assertEqual(short_name.read_bytes(), b"complete")
            self.assertEqual(list(parent.iterdir()), [short_name])

    def test_reservation_survives_preflight_until_the_output_is_published(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            with new_outputs.reserve_new_output(path) as publish:
                self.assertFalse(path.exists())
                with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                    new_outputs.write_new_output(path, b"competing result")
                publish(b"ours")
            self.assertEqual(path.read_bytes(), b"ours")

    @unittest.skipIf(os.name == "nt", "POSIX directory descriptors")
    def test_reservation_uses_the_locked_directory_descriptor_for_staging(self):
        import fcntl

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            flock = fcntl.flock
            descriptors = []
            stage = new_outputs.open_staged_file

            def lock(descriptor, operation):
                flock(descriptor, operation)
                descriptors.append(descriptor)

            def open_staged_file(temporary, dir_fd):
                self.assertEqual(descriptors, [dir_fd])
                return stage(temporary, dir_fd)

            with patch.object(fcntl, "flock", side_effect=lock), \
                 patch.object(new_outputs, "open_staged_file", side_effect=open_staged_file):
                with new_outputs.reserve_new_output(path) as publish:
                    publish(b"ours")
            self.assertEqual(path.read_bytes(), b"ours")

    @unittest.skipIf(os.name == "nt", "renaming an open directory is tested on POSIX")
    def test_publisher_reports_when_the_final_path_refers_to_another_file(self):
        with tempfile.TemporaryDirectory() as directory:
            parent = Path(directory) / "outputs"
            parent.mkdir()
            renamed = parent.with_name("moved")
            path = parent / "result.txt"
            publish = new_outputs.publish_new_output

            def replace_parent_after_publication(staged, destination, **kwargs):
                publish(staged, destination, **kwargs)
                parent.rename(renamed)
                parent.mkdir()
                path.write_bytes(b"competing result")

            with patch.object(new_outputs, "publish_new_output", side_effect=replace_parent_after_publication):
                with self.assertRaisesRegex(OSError, "Could not confirm the published file"):
                    new_outputs.write_new_output(path, b"complete")
            self.assertEqual(path.read_bytes(), b"competing result")
            self.assertEqual((renamed / path.name).read_bytes(), b"complete")
            self.assertEqual(list(renamed.glob(".g81-output-*.tmp")), [])

    def test_closed_stdout_does_not_change_subprocess_exit_status(self):
        command = (
            "from tools.new_outputs import print_diagnostic; "
            "print_diagnostic('optional message'); raise SystemExit(130)"
        )
        receiver, sender = os.pipe()
        os.close(receiver)
        try:
            result = subprocess.run([sys.executable, "-B", "-c", command], cwd=ROOT, stdout=sender,
                                    stderr=subprocess.PIPE, timeout=5)
        finally:
            os.close(sender)
        self.assertEqual(result.returncode, 130, result.stderr.decode(errors="replace"))

    @unittest.skipIf(os.name == "nt", "exclusive rename consumes the temporary name on Windows")
    def test_cleanup_warning_leaves_successful_publication_intact(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            with patch.object(os, "unlink", side_effect=PermissionError("test cleanup error")), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                new_outputs.write_new_output(path, b"complete")
            leftover, = path.parent.glob(".g81-output-*.tmp")
            self.assertEqual(path.read_bytes(), b"complete")
            self.assertTrue(leftover.samefile(path))
            self.assertIn(f"Published {path}. Temporary file remains at {leftover}", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "exclusive rename consumes the temporary name on Windows")
    def test_cleanup_warning_can_fail_without_changing_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            with patch.object(os, "unlink", side_effect=PermissionError("test cleanup error")), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr, \
                 patch.object(stderr, "write", side_effect=BrokenPipeError("test diagnostic failure")):
                new_outputs.write_new_output(path, b"complete")
            self.assertEqual(path.read_bytes(), b"complete")

    def test_existing_destination_at_publication_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            publish = new_outputs.publish_new_output

            def competing_file(staged, destination, **kwargs):
                destination.write_bytes(b"competing result")
                publish(staged, destination, **kwargs)

            with patch.object(new_outputs, "publish_new_output", side_effect=competing_file):
                with self.assertRaises(FileExistsError):
                    new_outputs.write_new_output(path, b"new result")
            self.assertEqual(path.read_bytes(), b"competing result")
            self.assertEqual(list(path.parent.glob(".g81-output-*.tmp")), [])

    def test_write_failure_leaves_the_name_available_for_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            with patch.object(new_outputs, "publish_new_output", side_effect=OSError("failed")):
                with self.assertRaisesRegex(OSError, "failed"):
                    new_outputs.write_new_output(path, b"content")
            self.assertFalse(path.exists())
            new_outputs.write_new_output(path, b"content")
            self.assertEqual(path.read_bytes(), b"content")

    def test_second_process_cannot_publish_while_the_directory_is_locked(self):
        command = (
            "import sys; from pathlib import Path; from tools.new_outputs import write_new_output; "
            "write_new_output(Path(sys.argv[1]), b'competing result')"
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            with new_outputs.locked_outputs(path):
                child = subprocess.run([sys.executable, "-B", "-c", command, str(path)],
                                       cwd=ROOT, capture_output=True, text=True, timeout=5)
                self.assertNotEqual(child.returncode, 0)
                self.assertIn("Could not lock output directory", child.stderr)
                self.assertFalse(path.exists())
            new_outputs.write_new_output(path, b"content")
            self.assertEqual(path.read_bytes(), b"content")
