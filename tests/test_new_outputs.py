from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
from tools import new_outputs


class NewOutputTests(unittest.TestCase):
    def test_existing_destination_at_publication_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            publish = new_outputs.publish_new_output

            def competing_file(staged, destination):
                destination.write_bytes(b"competing result")
                publish(staged, destination)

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
