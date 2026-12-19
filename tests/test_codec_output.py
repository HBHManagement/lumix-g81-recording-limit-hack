import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import g81_codec as codec
import local_outputs
from new_outputs import LOCK_NAME


class CodecOutputTests(unittest.TestCase):
    def test_codec_can_be_imported_from_the_repository_root(self):
        result = subprocess.run([sys.executable, "-B", "-c", "import tools.g81_codec"],
                                cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)

    def invoke(self, source, output):
        return codec.main([
            "e", "0" * 32, "10", "--key", "0" * 32, str(source), str(output)
        ])

    def stdin_command(self, *python_flags, launcher=()):
        optimization = ("-O",) if sys.flags.optimize else ()
        return [
            sys.executable, "-B", "-E", *optimization, *python_flags, *launcher, codec.__file__,
            "e", "0" * 32, "10", "--key", "0" * 32,
        ]

    def test_codec_writes_binary_stdout(self):
        result = subprocess.run(self.stdin_command(), input=bytes(16),
                                capture_output=True, timeout=5)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, bytes.fromhex("66e94bd4ef8a2c3b884cfa59ca342b2e"))
        self.assertEqual(result.stderr, b"")

    def test_codec_retries_short_stdout_writes(self):
        source = SimpleNamespace(buffer=io.BytesIO(bytes(16)))
        output = io.BytesIO()
        write = output.write
        with patch.object(sys, "stdin", source), \
             patch.object(sys, "stdout", SimpleNamespace(buffer=output)), \
             patch.object(output, "write", side_effect=lambda data: write(data[:3])):
            status = codec.main(["e", "0" * 32, "10", "--key", "0" * 32])

        self.assertEqual(status, 0)
        self.assertEqual(output.getvalue(), bytes.fromhex("66e94bd4ef8a2c3b884cfa59ca342b2e"))

    @unittest.skipIf(os.name == "nt", "file-size resource limits are tested on POSIX")
    def test_codec_reports_stdout_file_size_limit_in_both_buffering_modes(self):
        limit_stdout = (
            "import os, resource, runpy, signal, sys\n"
            "signal.signal(signal.SIGXFSZ, signal.SIG_IGN)\n"
            "resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))\n"
            "sys.argv.pop(0)\n"
            "sys.path.insert(0, os.path.dirname(sys.argv[0]))\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')\n"
        )
        for flags in ((), ("-u",)):
            with self.subTest(flags=flags), tempfile.TemporaryFile() as output:
                cmd = self.stdin_command(*flags, launcher=("-c", limit_stdout))
                result = subprocess.run(cmd, input=bytes(16), stdout=output,
                                        stderr=subprocess.PIPE, timeout=5)

                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertTrue(result.stderr.startswith(b"ERROR: "), result.stderr)
                self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)
                output.seek(0)
                self.assertEqual(output.read(), b"\x66")

    @unittest.skipIf(os.name == "nt", "closed subprocess stdout pipe is tested on POSIX")
    def test_codec_reports_closed_stdout_pipe_in_both_buffering_modes(self):
        for flags in ((), ("-u",)):
            with self.subTest(flags=flags):
                read_fd, write_fd = os.pipe()
                os.close(read_fd)
                try:
                    result = subprocess.run(self.stdin_command(*flags), input=bytes(16),
                                            stdout=write_fd, stderr=subprocess.PIPE, timeout=5)
                finally:
                    os.close(write_fd)

                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertTrue(result.stderr.startswith(b"ERROR: "), result.stderr)
                self.assertIn(b"Broken pipe", result.stderr)
                self.assertEqual(len(result.stderr.splitlines()), 1, result.stderr)

    @unittest.skipIf(os.name == "nt", "renaming a locked directory is tested on POSIX")
    def test_codec_distinguishes_rollback_from_unverified_commit(self):
        for move_after_commit in (False, True):
            with self.subTest(move_after_commit=move_after_commit), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / "input.bin"
                source.write_bytes(bytes(16))
                parent = root / "out"
                parent.mkdir()
                moved = parent.with_name("moved")
                output = parent / "result.bin"
                output.write_bytes(b"original output")
                replace, unlink = os.replace, os.unlink

                def move_output_directory():
                    parent.rename(moved)
                    parent.mkdir()
                    output.write_bytes(b"unrelated output")

                def replace_and_move(source, target, **kwargs):
                    replace(source, target, **kwargs)
                    if not move_after_commit and not moved.exists():
                        move_output_directory()

                def cleanup_and_move(path, *args, **kwargs):
                    unlink(path, *args, **kwargs)
                    if move_after_commit and Path(path).name == "original":
                        move_output_directory()

                with patch.object(os, "replace", side_effect=replace_and_move), \
                     patch.object(os, "unlink", side_effect=cleanup_and_move), \
                     contextlib.redirect_stderr(io.StringIO()) as stderr:
                    status = self.invoke(source, output)

                self.assertEqual(output.read_bytes(), b"unrelated output")
                published = (moved / output.name).read_bytes()
                if move_after_commit:
                    self.assertEqual(published, bytes.fromhex("66e94bd4ef8a2c3b884cfa59ca342b2e"))
                    self.assertIn("Publication completed before", stderr.getvalue())
                    self.assertEqual(status, 3)
                else:
                    self.assertEqual(published, b"original output")
                    self.assertIn("Could not confirm the published file", stderr.getvalue())
                    self.assertEqual(status, 1)

    def test_codec_checks_input_inode_even_if_only_the_output_entry_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "input.bin", root / "output.bin"
            before = bytes(range(16))
            source.write_bytes(before)
            encrypt = codec.cbc_encrypt

            def encrypt_and_alias(*args):
                output.hardlink_to(source)
                return encrypt(*args)

            with patch.object(codec, "cbc_encrypt", side_effect=encrypt_and_alias), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(self.invoke(source, output), 1)
            self.assertEqual(source.read_bytes(), before)
            self.assertTrue(output.samefile(source))
            self.assertIn("Input and output destinations must be different files", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "renaming a locked directory is tested on POSIX")
    def test_codec_refuses_to_replace_a_file_in_a_new_directory(self):
        import fcntl

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.bin"
            source.write_bytes(bytes(16))
            parent = root / "out"
            parent.mkdir()
            moved = parent.with_name("moved")
            output = parent / "result.bin"
            output.write_bytes(b"original output")
            flock = fcntl.flock

            def lock_and_replace_parent(fd, operation):
                flock(fd, operation)
                parent.rename(moved)
                parent.mkdir()
                output.write_bytes(b"unrelated output")

            with patch.object(fcntl, "flock", side_effect=lock_and_replace_parent), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(self.invoke(source, output), 1)
            self.assertIn("Requested output directory changed", stderr.getvalue())
            self.assertEqual(output.read_bytes(), b"unrelated output")
            self.assertEqual((moved / output.name).read_bytes(), b"original output")

    def test_codec_rejects_an_input_alias(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.bin"
            source.write_bytes(bytes(range(16)))
            alias = source.with_name("alias.bin")
            alias.hardlink_to(source)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.invoke(source, source), 1)
                self.assertEqual(self.invoke(source, alias), 1)
            self.assertEqual(source.read_bytes(), bytes(range(16)))

    def test_codec_preserves_output_on_publication_error(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.bin"
            source.write_bytes(bytes(16))
            output = source.with_name("output.bin")
            output.write_bytes(b"existing")
            with contextlib.redirect_stderr(io.StringIO()), patch.object(
                local_outputs.os, "replace", side_effect=OSError("test I/O failure")
            ):
                self.assertEqual(self.invoke(source, output), 1)
            self.assertEqual(output.read_bytes(), b"existing")
            self.assertEqual({path for path in source.parent.iterdir() if path.name != LOCK_NAME},
                             {source, output})

if __name__ == "__main__":
    unittest.main()
