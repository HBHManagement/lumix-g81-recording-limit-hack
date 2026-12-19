import contextlib
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import extract_outputs
import local_outputs
import lumix_upd as upd
from new_outputs import LOCK_NAME


def fixture(*, model=b"MC361", name=b"fixture", length=16, count=1):
    image = bytearray(0x410)
    image[0:4] = image[0x2A0:0x2A4] = upd.MAGIC
    image[0x0C:0x0C + len(model)] = model
    image[0x1C:0x20] = image[0x2BC:0x2C0] = bytes.fromhex("60016001")
    offset = 0x200 if model == b"MC361" else 0x400
    struct.pack_into("<III", image, 0x2E0, offset, length, count)
    struct.pack_into("<I", image, 0x3C, offset + length)
    struct.pack_into("<12s4I", image, upd.TABLE_OFF, name, offset, length, 0, 3)
    image[-16:] = bytes(range(16))
    struct.pack_into("<I", image, 0x40, zlib.crc32(image[0x200:]))
    return bytes(image)


def macos_acl_entries(path):
    listing = subprocess.check_output(["/bin/ls", "-lde", str(path)], text=True, timeout=5)
    return listing.splitlines()[1:]


class UpdContainerTests(unittest.TestCase):
    def test_extract_accepts_the_same_destination_when_a_canceled_directory_appears(self):
        for existing in (True, False):
            with self.subTest(existing_output=existing), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, optional = root / "fixture.bin", root / "optional"
                out = root / "out" if existing else root / "new-parent" / "out"
                source.write_bytes(fixture())
                if existing:
                    out.mkdir()
                requested = optional / ".." / out.relative_to(root)
                load = upd.load

                def load_and_create_directory(*args, **kwargs):
                    result = load(*args, **kwargs)
                    optional.mkdir()
                    return result

                with patch.object(upd, "load", side_effect=load_and_create_directory), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(upd.main(["extract", str(source), str(requested)]), 0)
                self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
                self.assertTrue((out / "manifest.json").is_file())
                self.assertEqual(list(optional.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows privileges")
    def test_extract_detects_a_changed_parent_for_a_missing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, optional, out = root / "fixture.bin", root / "optional", root / "out"
            source.write_bytes(fixture())
            alternate = root / "alternate"
            nested = alternate / "nested"
            nested.mkdir(parents=True)
            load = upd.load

            def load_and_retarget(*args, **kwargs):
                result = load(*args, **kwargs)
                optional.symlink_to(nested, target_is_directory=True)
                return result

            with patch.object(upd, "load", side_effect=load_and_retarget), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(upd.main(["extract", str(source), str(optional / ".." / out.name)]), 1)
            self.assertIn("changed before directory creation", stderr.getvalue())
            self.assertFalse(out.exists())
            self.assertFalse((alternate / "out").exists())

    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows privileges")
    def test_extract_rechecks_the_user_path_before_and_after_commit(self):
        for phase, status in (("locking", 1), ("precommit", 1), ("postcommit", 3)):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, out, optional = root / "fixture.bin", root / "out", root / "optional"
                source.write_bytes(fixture())
                out.mkdir()
                alternate = root / "alternate" / "out"
                alternate.mkdir(parents=True)
                nested = alternate.parent / "nested"
                nested.mkdir()
                keep = alternate / "unrelated.txt"
                keep.write_bytes(b"unrelated")
                lock = local_outputs.locked_outputs
                verify = local_outputs.verify_published_output
                manifest_checks = 0

                def retarget():
                    optional.symlink_to(nested, target_is_directory=True)

                def lock_after_retarget(*paths):
                    if phase == "locking":
                        retarget()
                    return lock(*paths)

                def verify_and_retarget(path, expected):
                    nonlocal manifest_checks
                    verify(path, expected)
                    if path.name == "manifest.json":
                        manifest_checks += 1
                        if (phase, manifest_checks) in {("precommit", 1), ("postcommit", 3)}:
                            retarget()

                requested = optional / ".." / out.name
                with patch.object(local_outputs, "locked_outputs", side_effect=lock_after_retarget), \
                     patch.object(local_outputs, "verify_published_output", side_effect=verify_and_retarget), \
                     contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(upd.main(["extract", str(source), str(requested)]), status)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn(f"Requested extraction path {requested} no longer refers to {out}.", stderr.getvalue())
                self.assertEqual(requested.resolve(), alternate.resolve())
                self.assertEqual(list(alternate.iterdir()), [keep])
                self.assertEqual(keep.read_bytes(), b"unrelated")
                if phase == "postcommit":
                    self.assertTrue((out / "manifest.json").is_file())
                    self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
                    self.assertIn("Publication completed", stderr.getvalue())
                else:
                    self.assertEqual(list(out.iterdir()), [])

    def test_extract_skips_missing_components_canceled_by_parent_traversal(self):
        for existing in (True, False):
            with self.subTest(existing_output=existing), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, out = root / "fixture.bin", root / "out"
                source.write_bytes(fixture())
                if existing:
                    out.mkdir()
                requested = root / "new" / "nested" / ".." / ".." / "out"
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(upd.main(["extract", str(source), str(requested)]), 0)
                self.assertFalse((root / "new").exists())
                self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
                self.assertTrue((out / "manifest.json").is_file())
                self.assertIn(f"manifest.json to {out}\n", stdout.getvalue())

    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows privileges")
    def test_extract_resolves_parent_traversal_through_an_existing_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, link, out = root / "fixture.bin", root / "link", root / "actual" / "out"
            source.write_bytes(fixture())
            target = out.parent / "nested"
            target.mkdir(parents=True)
            link.symlink_to(target, target_is_directory=True)
            requested = link / "missing" / ".." / ".." / "out"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(requested)]), 0)
            self.assertTrue((out / "manifest.json").is_file())
            self.assertFalse((root / "out").exists())
            self.assertFalse((target / "missing").exists())

    @unittest.skipIf(os.name == "nt", "symlink creation may require Windows privileges")
    def test_extract_refuses_symlink_retargeting_during_input_read_with_parent_traversal(self):
        for initial_link in (False, True):
            with self.subTest(initial_link=initial_link), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, link = root / "fixture.bin", root / "link"
                source.write_bytes(fixture())
                out = (root / "first" if initial_link else root) / "out"
                other = root / "second" / "out"
                out.mkdir(parents=True)
                other.mkdir(parents=True)
                if initial_link:
                    first_nested = out.parent / "nested"
                    first_nested.mkdir()
                    link.symlink_to(first_nested, target_is_directory=True)
                second_nested = other.parent / "nested"
                second_nested.mkdir()
                load = upd.load

                def load_and_retarget(*args, **kwargs):
                    result = load(*args, **kwargs)
                    if initial_link:
                        link.unlink()
                    link.symlink_to(second_nested, target_is_directory=True)
                    return result

                with patch.object(upd, "load", side_effect=load_and_retarget), \
                     contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(upd.main(["extract", str(source), str(link / ".." / "out")]), 1)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn("changed before", stderr.getvalue())
                self.assertFalse((out / "manifest.json").exists())
                self.assertFalse((other / "manifest.json").exists())

    def test_extract_can_create_nested_output_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "fixture.bin"
            out = source.parent / "new-parent" / "new-output"
            source.write_bytes(fixture())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)
            self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
            self.assertTrue((out / "manifest.json").is_file())

    @unittest.skipIf(os.name == "nt", "renaming a directory is tested on POSIX")
    def test_extract_rejects_replaced_output_or_parent_after_reading(self):
        for existing in (True, False):
            with self.subTest(existing_output=existing), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source, anchor, moved = root / "fixture.bin", root / "destination", root / "moved"
                source.write_bytes(fixture())
                anchor.mkdir()
                out = anchor if existing else anchor / "new-parent" / "new-output"
                load = upd.load

                def load_and_move(*args, **kwargs):
                    result = load(*args, **kwargs)
                    anchor.rename(moved)
                    anchor.mkdir()
                    (anchor / "unrelated.txt").write_bytes(b"unrelated")
                    return result

                with patch.object(upd, "load", side_effect=load_and_move), \
                     contextlib.redirect_stdout(io.StringIO()) as stdout, \
                     contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn("changed before", stderr.getvalue())
                self.assertEqual(list(moved.iterdir()), [])
                self.assertEqual(list(anchor.iterdir()), [anchor / "unrelated.txt"])
                self.assertEqual((anchor / "unrelated.txt").read_bytes(), b"unrelated")

    @unittest.skipIf(os.name == "nt", "descriptor-relative directory creation is tested on POSIX")
    def test_extract_anchors_missing_directory_creation_to_the_opened_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, parent, moved = root / "fixture.bin", root / "destination", root / "moved"
            source.write_bytes(fixture())
            parent.mkdir()
            out = parent / "extracted"
            mkdir = os.mkdir

            def mkdir_after_move(path, *args, **kwargs):
                if path == out.name and kwargs.get("dir_fd") is not None:
                    parent.rename(moved)
                    mkdir(parent)
                return mkdir(path, *args, **kwargs)

            with patch.object(os, "mkdir", side_effect=mkdir_after_move), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertEqual(list(parent.iterdir()), [])
            self.assertEqual(list(moved.iterdir()), [])

    @unittest.skipIf(os.name == "nt", "renaming a directory is tested on POSIX")
    def test_extract_never_adopts_a_replacement_for_a_newly_published_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out, moved = root / "fixture.bin", root / "out", root / "moved"
            source.write_bytes(fixture())
            publish = extract_outputs.rename_no_replace

            def publish_and_replace(staged, child, **kwargs):
                result = publish(staged, child, **kwargs)
                if child == out and result:
                    out.rename(moved)
                    out.mkdir()
                    (out / "unrelated.txt").write_bytes(b"unrelated")
                return result

            with patch.object(extract_outputs, "rename_no_replace", side_effect=publish_and_replace), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("Requested extraction directory changed", stderr.getvalue())
            self.assertEqual(list(moved.iterdir()), [])
            self.assertEqual(list(out.iterdir()), [out / "unrelated.txt"])
            self.assertEqual((out / "unrelated.txt").read_bytes(), b"unrelated")
            self.assertEqual(list(root.glob(".g81-output-*.tmp")), [])

    @unittest.skipUnless(sys.platform == "darwin", "macOS inherited ACLs")
    def test_extract_clears_the_workspace_acl_and_preserves_child_inheritance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out, control = root / "fixture.bin", root / "out", root / "control"
            source.write_bytes(fixture())
            subprocess.run(["/bin/chmod", "+a", "everyone allow list,search,add_file,add_subdirectory,"
                            "delete_child,directory_inherit,limit_inherit", str(root)], check=True, timeout=5)
            control.mkdir()
            expected = macos_acl_entries(control)
            self.assertTrue(expected)
            publish = extract_outputs.rename_no_replace

            def verify_private_before_publish(staged, child, **kwargs):
                self.assertEqual(macos_acl_entries(staged.parent), [])
                self.assertEqual(stat.S_IMODE(staged.parent.stat().st_mode), 0o700)
                self.assertEqual(macos_acl_entries(staged), expected)
                return publish(staged, child, **kwargs)

            with patch.object(extract_outputs, "rename_no_replace", side_effect=verify_private_before_publish) as call, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)
            call.assert_called_once()
            self.assertEqual(macos_acl_entries(out), expected)
            self.assertTrue((out / "manifest.json").is_file())

    @unittest.skipUnless(sys.platform == "darwin", "macOS inherited ACLs")
    def test_extract_retries_cleanly_after_an_acl_write_error(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out = root / "fixture.bin", root / "out"
            source.write_bytes(fixture())
            subprocess.run(["/bin/chmod", "+a", "everyone allow list,search,directory_inherit", str(root)],
                           check=True, timeout=5)
            make_workspace = extract_outputs.private_output_workspace

            @contextlib.contextmanager
            def failing_workspace(*args, **kwargs):
                with make_workspace(*args, **kwargs) as (workspace, descriptor, inherit):
                    self.assertIsNotNone(inherit)

                    def fail_acl_write(child_fd):
                        inherit(child_fd)
                        raise OSError(errno.EIO, "test ACL write failure")

                    yield workspace, descriptor, fail_acl_write

            args = ["extract", str(source), str(out)]
            with patch.object(extract_outputs, "private_output_workspace", failing_workspace), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(upd.main(args), 1)
            self.assertIn("test ACL write failure", stderr.getvalue())
            self.assertFalse(out.exists())
            self.assertEqual(list(root.glob(".g81-output-*.tmp")), [])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(args), 0)
            self.assertTrue(macos_acl_entries(out))
            self.assertTrue((out / "manifest.json").is_file())

    @unittest.skipUnless(sys.platform == "darwin", "macOS inherited ACLs")
    def test_extract_keeps_the_target_absent_when_its_inherited_acl_blocks_rename(self):
        if os.geteuid() == 0:
            self.skipTest("rename permission checks require an unprivileged user")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out = root / "fixture.bin", root / "out"
            source.write_bytes(fixture())
            subprocess.run(["/bin/chmod", "+a", "everyone deny delete,directory_inherit,limit_inherit",
                            str(root)], check=True, timeout=5)
            try:
                args = ["extract", str(source), str(out)]
                with contextlib.redirect_stderr(io.StringIO()) as stderr:
                    self.assertEqual(upd.main(args), 1)
                self.assertIn("Cannot rename the prepared extraction directory with its inherited ACL", stderr.getvalue())
                self.assertFalse(out.exists())
                self.assertEqual(list(root.glob(".g81-output-*.tmp")), [])
                out.mkdir()
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(upd.main(args), 0)
                self.assertTrue((out / "manifest.json").is_file())
            finally:
                subprocess.run(["/bin/chmod", "-RN", str(root)], check=True, timeout=5)

    @unittest.skipUnless(sys.platform == "darwin", "macOS inherited ACLs")
    def test_concurrent_extracts_publish_only_a_directory_with_inherited_acl(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out, control = root / "fixture.bin", root / "out", root / "control"
            source.write_bytes(fixture())
            subprocess.run(["/bin/chmod", "+a", "everyone allow read,list,search,file_inherit,directory_inherit",
                            str(root)], check=True, timeout=5)
            control.mkdir()
            control_file = control / "control.bin"
            fd = os.open(control_file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
            expected = macos_acl_entries(control_file)
            self.assertTrue(any("inherited allow read" in entry for entry in expected), expected)
            make_workspace = extract_outputs.private_output_workspace
            competitors = []
            visibility = []
            args = ["extract", str(source), str(out)]

            @contextlib.contextmanager
            def concurrent_workspace(*workspace_args, **kwargs):
                with make_workspace(*workspace_args, **kwargs) as (workspace, descriptor, inherit):
                    self.assertIsNotNone(inherit)

                    def let_competitor_extract(child_fd):
                        visibility.append(out.exists())
                        competitors.append(subprocess.run([sys.executable, "-B", upd.__file__, *args],
                                                          capture_output=True, text=True, timeout=5))
                        inherit(child_fd)

                    yield workspace, descriptor, let_competitor_extract

            with patch.object(extract_outputs, "private_output_workspace", concurrent_workspace), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(upd.main(args), 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertEqual(visibility, [False])
            competitor, = competitors
            self.assertEqual(competitor.returncode, 0, competitor.stderr)
            self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
            self.assertTrue((out / "manifest.json").is_file())
            for name in ("00_fixture.bin", "manifest.json"):
                output = out / name
                self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
                self.assertEqual(macos_acl_entries(output), expected)

    def test_extract_reports_the_absolute_path_of_an_unverified_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out = root / "fixture.bin", root / "out"
            source.write_bytes(fixture())
            native_stat = os.stat

            def fail_workspace_stat(path, *args, **kwargs):
                if isinstance(path, (str, Path)) and Path(path).name.startswith(".g81-output-extract-"):
                    raise OSError(errno.EIO, "test workspace identity failure")
                return native_stat(path, *args, **kwargs)

            with patch.object(os, "stat", side_effect=fail_workspace_stat), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            workspace, = root.glob(".g81-output-extract-*.tmp")
            self.assertFalse(out.exists())
            self.assertEqual(list(workspace.iterdir()), [])
            self.assertIn(f"was left at {workspace.absolute()}", stderr.getvalue())

    def test_extract_preserves_an_empty_directory_that_appears_before_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out = root / "fixture.bin", root / "out"
            source.write_bytes(fixture())
            publish = extract_outputs.rename_no_replace
            competitor = None

            def publish_after_competitor(staged, child, **kwargs):
                nonlocal competitor
                if child == out:
                    out.mkdir()
                    competitor = out.stat()
                return publish(staged, child, **kwargs)

            with patch.object(extract_outputs, "rename_no_replace", side_effect=publish_after_competitor), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIsNotNone(competitor)
            self.assertTrue(os.path.samestat(out.stat(), competitor))
            self.assertEqual(set(out.iterdir()), set())
            self.assertEqual(list(root.glob(".g81-output-*.tmp")), [])

    def test_extract_stops_cleanly_when_exclusive_directory_rename_is_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, out = root / "fixture.bin", root / "out" / "nested"
            source.write_bytes(fixture())
            with patch.object(extract_outputs, "rename_no_replace", return_value=False), \
                 contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("requires exclusive rename support", stderr.getvalue())
            self.assertEqual(list(root.iterdir()), [source])

    @unittest.skipUnless(sys.platform == "darwin" or hasattr(os, "O_PATH") or hasattr(os, "O_SEARCH"),
                         "requires search-only directory handles")
    def test_extract_creates_nested_output_under_a_parent_without_read_access(self):
        if os.geteuid() == 0:
            self.skipTest("directory permission checks require an unprivileged user")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, parent = root / "fixture.bin", root / "destination"
            source.write_bytes(fixture())
            parent.mkdir()
            out = parent / "nested" / "out"
            parent.chmod(0o300)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)
                self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
                self.assertTrue((out / "manifest.json").is_file())
            finally:
                parent.chmod(0o700)

    @unittest.skipIf(os.name == "nt", "POSIX process descriptor limit")
    def test_extract_handles_deep_output_with_a_low_descriptor_limit(self):
        script = """
import resource
import runpy
import sys

_, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
resource.setrlimit(resource.RLIMIT_NOFILE, (32, hard))
tool = sys.argv[1]
sys.path.insert(0, tool.rsplit('/', 1)[0])
sys.argv = sys.argv[1:]
runpy.run_path(tool, run_name='__main__')
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "fixture.bin"
            out = root.joinpath(*(["d"] * 44))
            source.write_bytes(fixture())
            result = subprocess.run([sys.executable, "-B", "-c", script, upd.__file__, "extract", str(source), str(out)],
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
            self.assertEqual(list(root.glob(".g81-output-*.tmp")), [])

    def test_closed_stdout_keeps_successful_extraction_status(self):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            source.write_bytes(fixture())
            receive, send = os.pipe()
            os.close(receive)
            try:
                result = subprocess.run([sys.executable, "-B", upd.__file__, "extract", str(source), str(out)],
                                        stdout=send, stderr=subprocess.PIPE, text=True, timeout=5)
            finally:
                os.close(send)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])
            manifest = json.loads((out / "manifest.json").read_text())
            self.assertEqual(manifest["modules"][0]["name"], "fixture")

    def test_documented_relative_and_existing_absolute_layouts(self):
        for model in (b"MC361", b"legacy"):
            with self.subTest(model=model):
                header, modules = upd.parse(fixture(model=model))
                self.assertEqual(modules[0]["offset"], 0x400)
                self.assertTrue(header["layout_ok"])

    def test_truncated_table_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "table"):
            upd.parse(fixture()[:upd.TABLE_OFF])

    def test_empty_legacy_table_needs_only_the_fixed_headers(self):
        image = bytearray(fixture(model=b"legacy", count=0)[:upd.TABLE_OFF])
        end = len(image)
        struct.pack_into("<III", image, upd.HDR2_OFF + 0x40, end, 0, 0)
        struct.pack_into("<II", image, 0x3C, end, zlib.crc32(image[upd.CRC_START:]))
        header, modules = upd.parse(image)
        self.assertEqual(modules, [])
        self.assertTrue(header["layout_ok"])
        self.assertTrue(header["crc32_ok"])
        with self.assertRaisesRegex(ValueError, "fixed headers"):
            upd.parse(image[:-1])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "empty.bin"
            path.write_bytes(image)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["compare", str(path), str(path)]), 0)

    def test_unknown_g81_version_is_not_parsed_as_a_legacy_layout(self):
        image = bytearray(fixture())
        image[0x1C] = 0x40
        with self.assertRaisesRegex(ValueError, "Unsupported MC361"):
            upd.parse(image)

    def test_relative_data_start_uses_the_absolute_offset_for_overlap_check(self):
        header, _ = upd.parse(fixture())
        self.assertFalse(header["table_overlaps_data"])
        self.assertEqual(header["table_overlap_bytes"], 0)

    def test_comparison_detects_a_changed_short_g81_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            left, right = Path(directory) / "left.bin", Path(directory) / "right.bin"
            left.write_bytes(fixture())
            image = bytearray(fixture())
            image[-1] ^= 1
            right.write_bytes(image)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                rc = upd.main(["compare", str(left), str(right)])
        self.assertEqual(rc, 0)
        row = next(line for line in output.getvalue().splitlines() if line.startswith("fixture"))
        self.assertIn("differs", row)

    def test_g81_reader_bounds_oversized_input(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(upd, "G81_STOCK_SIZE", 4):
            path = Path(directory) / "oversized.bin"
            path.write_bytes(bytes(1024))
            data = upd.read_g81_image(path)
            self.assertEqual(len(data), 5)
            with self.assertRaisesRegex(ValueError, "firmware size"):
                upd.validate_g81_image(data)

    def test_strict_g81_checks_layout_header_and_crc(self):
        with patch.multiple(upd, G81_STOCK_SIZE=0x410, G81_MODULE_COUNT=1):
            self.assertEqual(upd.validate_g81_image(fixture(), stock=True)[0]["name"], "fixture")
            with self.assertRaisesRegex(ValueError, "range"):
                upd.validate_g81_image(fixture(length=64), stock=True)
            image = bytearray(fixture())
            image[-1] ^= 1
            with self.assertRaisesRegex(ValueError, "CRC32"):
                upd.validate_g81_image(image, stock=True)
            image = bytearray(fixture())
            image[0x2BC] = 0x61
            with self.assertRaisesRegex(ValueError, "version"):
                upd.validate_g81_image(image, stock=True)

    def test_extraction_rejects_bad_names_and_ranges_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "fixture.bin"
            output = Path(directory) / "out"
            for image in (fixture(name=b"invalid/name"), fixture(length=64)):
                with self.subTest(image=image[:4]):
                    source.write_bytes(image)
                    with contextlib.redirect_stderr(io.StringIO()):
                        rc = upd.main(["extract", str(source), str(output)])
                    self.assertEqual(rc, 1)
                    self.assertFalse(output.exists())

    def test_extraction_preserves_existing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "fixture.bin"
            source.write_bytes(fixture())
            output = Path(directory) / "out"
            output.mkdir()
            existing = output / "00_fixture.bin"
            existing.write_bytes(b"existing")
            with contextlib.redirect_stderr(io.StringIO()):
                rc = upd.main(["extract", str(source), str(output)])
            self.assertEqual(rc, 1)
            self.assertEqual(existing.read_bytes(), b"existing")

    @unittest.skipIf(os.name == "nt", "POSIX permission bits")
    def test_extraction_sets_module_and_manifest_mode_to_0600(self):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            source.write_bytes(fixture())
            previous_umask = os.umask(0o022)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)
            finally:
                os.umask(previous_umask)
            for name in ("00_fixture.bin", "manifest.json"):
                self.assertEqual(stat.S_IMODE((out / name).stat().st_mode), 0o600)

    def test_strict_g81_rejects_declared_data_bounds_with_valid_crc(self):
        for location in (0x2E0, 0x2E4, 0x3C):
            with self.subTest(location=location):
                image = bytearray(fixture())
                struct.pack_into("<I", image, location, 0)
                struct.pack_into("<I", image, 0x40, zlib.crc32(image[0x200:]))
                with patch.multiple(upd, G81_STOCK_SIZE=len(image), G81_MODULE_COUNT=1):
                    with self.assertRaisesRegex(ValueError, "declared data bounds"):
                        upd.validate_g81_image(image)
        with patch.multiple(upd, G81_STOCK_SIZE=0x410, G81_MODULE_COUNT=1):
            with self.assertRaisesRegex(ValueError, "module count"):
                upd.validate_g81_image(fixture(count=4))

    def test_absolute_header_boundaries_are_consistent_with_relative_module_entries(self):
        image = bytearray(fixture())
        struct.pack_into("<I", image, 0x2E0, 0x400)
        struct.pack_into("<I", image, 0x3C, 0x410)
        struct.pack_into("<I", image, 0x40, zlib.crc32(image[0x200:]))
        with patch.multiple(upd, G81_STOCK_SIZE=len(image), G81_MODULE_COUNT=1):
            modules = upd.validate_g81_image(image)
        self.assertEqual(modules[0]["offset"], 0x400)

    def test_strict_g81_preserves_module_table_order_for_disjoint_ranges(self):
        image = bytearray(fixture(count=2))
        image.extend(bytes(16))
        struct.pack_into("<I", image, upd.TABLE_OFF + 12, 0x210)
        struct.pack_into("<12s4I", image, upd.TABLE_OFF + upd.ENTRY_SIZE,
                         b"earlier", 0x200, 16, 0, 3)
        struct.pack_into("<I", image, upd.HDR2_OFF + 0x44, 32)
        struct.pack_into("<II", image, 0x3C, 0x220, zlib.crc32(image[upd.CRC_START:]))
        header, _ = upd.parse(image)
        self.assertTrue(header["layout_ok"])
        self.assertFalse(header["table_order_contiguous"])
        with patch.multiple(upd, G81_STOCK_SIZE=len(image), G81_MODULE_COUNT=2):
            modules = upd.validate_g81_image(image)
        self.assertEqual([module["offset"] for module in modules], [0x410, 0x400])

    def test_encrypted_module_validation_rejects_unsupported_kinds(self):
        image = bytearray(fixture())
        struct.pack_into("<I", image, upd.TABLE_OFF + 24, 2)
        struct.pack_into("<I", image, 0x40, zlib.crc32(image[0x200:]))
        with patch.multiple(upd, G81_STOCK_SIZE=len(image), G81_MODULE_COUNT=1):
            with self.assertRaisesRegex(ValueError, "not a supported encrypted module"):
                upd.validate_encrypted_module(upd.validate_g81_image(image, stock=True)[0])

    def test_extraction_rejects_overlapping_g81_modules(self):
        image = bytearray(fixture(count=2))
        struct.pack_into("<12s4I", image, upd.TABLE_OFF + upd.ENTRY_SIZE,
                         b"other", 0x208, 8, 0, 3)
        struct.pack_into("<I", image, 0x40, zlib.crc32(image[0x200:]))
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            source.write_bytes(image)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertFalse(out.exists())

    def test_extraction_checks_legacy_module_overlap_separately_from_reserved_head(self):
        image = bytearray(fixture(model=b"legacy", count=4, length=0x200))
        image.extend(bytes(0x230))
        image[upd.TABLE_OFF + 2 * upd.ENTRY_SIZE:upd.TABLE_OFF + 4 * upd.ENTRY_SIZE] = bytes(2 * upd.ENTRY_SIZE)
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            entry = upd.TABLE_OFF + upd.ENTRY_SIZE
            struct.pack_into("<12s4I", image, entry, b"other", 0x500, 16, 0, 3)
            source.write_bytes(image)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertFalse(out.exists())
            struct.pack_into("<I", image, entry + 12, 0x600)
            source.write_bytes(image)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)
            self.assertTrue((out / "00_fixture.bin").exists())

    def test_legacy_data_end_mismatch_is_reported_without_blocking_extraction(self):
        image = bytearray(fixture(model=b"legacy"))
        struct.pack_into("<I", image, 0x3C, 0)
        struct.pack_into("<I", image, upd.HDR2_OFF + 0x44, 0)
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            source.write_bytes(image)
            with contextlib.redirect_stdout(io.StringIO()) as stdout:
                self.assertEqual(upd.main(["info", str(source), "--json"]), 0)
            header = json.loads(stdout.getvalue())["header"]
            self.assertFalse(header["legacy_data_end_matches"])
            self.assertFalse(header["layout_ok"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)

    def test_comparison_reports_bounds_errors_for_both_inputs(self):
        legacy = bytearray(fixture(model=b"legacy"))
        struct.pack_into("<II", legacy, upd.HDR2_OFF + 0x40, upd.TABLE_OFF, 1)
        header, _ = upd.parse(legacy)
        self.assertTrue(header["table_overlaps_data"])
        self.assertFalse(header["layout_ok"])
        self.assertNotIn("layout_error", header)
        self.assertEqual(len(header["declared_bounds_errors"]), 2)

        current = bytearray(fixture())
        struct.pack_into("<I", current, upd.HDR2_OFF + 0x44, 1)
        struct.pack_into("<I", current, 0x40, zlib.crc32(current[upd.CRC_START:]))
        self.assertTrue(upd.parse(current)[0]["crc32_ok"])
        with tempfile.TemporaryDirectory() as directory:
            left, right = Path(directory) / "legacy.bin", Path(directory) / "current.bin"
            left.write_bytes(legacy)
            right.write_bytes(current)
            with contextlib.redirect_stdout(io.StringIO()) as stdout, \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(upd.main(["compare", str(left), str(right)]), 1)
            self.assertIn(f"A: {left}: Legacy header data_start", stderr.getvalue())
            self.assertIn(f"A: {left}: Legacy header data_len", stderr.getvalue())
            self.assertIn(f"B: {right}: G81 declared data bounds", stderr.getvalue())
            self.assertNotIn("identical", stdout.getvalue())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(left), str(left.parent / "out")]), 0)

    def test_empty_legacy_table_requires_an_empty_interval(self):
        def image(start, length, end):
            data = bytearray(fixture(model=b"legacy", count=0))
            struct.pack_into("<II", data, upd.HDR2_OFF + 0x40, start, length)
            struct.pack_into("<II", data, 0x3C, end, zlib.crc32(data[upd.CRC_START:]))
            return data

        for offset in (0, upd.TABLE_OFF, 0x410):
            with self.subTest(offset=offset):
                header, modules = upd.parse(image(offset, 0, offset))
                self.assertEqual(modules, [])
                self.assertTrue(header["layout_ok"])
                self.assertFalse(header["table_overlaps_data"])

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.bin"
            for bounds in ((0x400, 16, 0xFFFFFFFF), (0xFFFFFFFF, 0, 0xFFFFFFFF), (0, 0, 0x400)):
                with self.subTest(bounds=bounds):
                    invalid = image(*bounds)
                    header, _ = upd.parse(invalid)
                    self.assertTrue(header["crc32_ok"])
                    self.assertFalse(header["layout_ok"])
                    self.assertIn("empty module table", header["declared_bounds_errors"][0])
                    path.write_bytes(invalid)
                    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as stderr:
                        self.assertEqual(upd.main(["compare", str(path), str(path)]), 1)
                    self.assertIn(f"A: {path}:", stderr.getvalue())
                    self.assertIn(f"B: {path}:", stderr.getvalue())

    @unittest.skipIf(os.name == "nt", "renaming a locked directory is tested on POSIX")
    def test_extraction_after_directory_move_rolls_back_the_original_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            source.write_bytes(fixture())
            moved = out.with_name("moved")
            stage = local_outputs.stage_output

            def stage_and_move(path, *args):
                staged = stage(path, *args)
                if not moved.exists():
                    out.rename(moved)
                    out.mkdir()
                    (out / path.name).write_bytes(b"unrelated output")
                return staged

            with patch.object(local_outputs, "stage_output", side_effect=stage_and_move), \
                 contextlib.redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertEqual((out / "00_fixture.bin").read_bytes(), b"unrelated output")
            self.assertEqual(list(moved.iterdir()), [])
            self.assertIn("Could not confirm the published file", stderr.getvalue())

    def test_extraction_locks_destination_through_manifest_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            source.write_bytes(fixture())
            module = out / "00_fixture.bin"
            publish = local_outputs.publish_new_output

            def publish_and_try_replacement(staged, destination, **kwargs):
                if destination.name == "manifest.json":
                    with self.assertRaisesRegex(OSError, "Could not lock output directory"):
                        local_outputs.publish_outputs({module: b"competing result"})
                publish(staged, destination, **kwargs)

            with patch.object(local_outputs, "publish_new_output", side_effect=publish_and_try_replacement), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)
            self.assertEqual(module.read_bytes(), fixture()[-16:])

    def test_extraction_can_be_retried_after_a_midway_io_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            source, out = Path(directory) / "fixture.bin", Path(directory) / "out"
            source.write_bytes(fixture())
            out.mkdir()
            existing = out / "unrelated.txt"
            existing.write_text("unchanged", encoding="utf-8")
            publish = local_outputs.publish_new_output

            def fail_manifest(staged, destination, **kwargs):
                if destination.name == "manifest.json":
                    raise OSError("simulated publication failure")
                publish(staged, destination, **kwargs)

            with patch.object(local_outputs, "publish_new_output", side_effect=fail_manifest):
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(upd.main(["extract", str(source), str(out)]), 1)
            self.assertEqual({path for path in out.iterdir() if path.name != LOCK_NAME}, {existing})
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(upd.main(["extract", str(source), str(out)]), 0)
            self.assertTrue((out / "manifest.json").is_file())
            self.assertEqual(existing.read_text(encoding="utf-8"), "unchanged")

    def test_extraction_can_retry_after_staged_file_identity_is_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "fixture.bin"
            source.write_bytes(fixture())
            destination_version = local_outputs.destination_version
            for interrupted in (False, True):
                with self.subTest(interrupted=interrupted):
                    out = source.parent / f"extract-{interrupted}"

                    def fail_staged_identity(path, directory):
                        if path.name.startswith(".g81-output-"):
                            self.assertTrue(path.is_file())
                            self.assertFalse((out / "00_fixture.bin").exists())
                            if interrupted:
                                signal.raise_signal(signal.SIGINT)
                            raise OSError("test identity error")
                        return destination_version(path, directory)

                    args = ["extract", str(source), str(out)]
                    with patch.object(local_outputs, "destination_version", side_effect=fail_staged_identity):
                        if interrupted:
                            with self.assertRaises(KeyboardInterrupt):
                                upd.main(args)
                        else:
                            with contextlib.redirect_stderr(io.StringIO()):
                                self.assertEqual(upd.main(args), 1)
                    self.assertEqual({path.name for path in out.iterdir()} - {LOCK_NAME}, set())
                    with contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(upd.main(args), 0)
                    self.assertEqual((out / "00_fixture.bin").read_bytes(), fixture()[-16:])

    def test_comparison_distinguishes_payload_match_from_attribute_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            left, right = Path(directory) / "left.bin", Path(directory) / "right.bin"
            original = fixture()
            left.write_bytes(original)
            changed = bytearray(original)
            changed.extend(original[-16:])
            struct.pack_into("<4I", changed, upd.TABLE_OFF + 12, 0x210, 16, 0x5550, 2)
            struct.pack_into("<I", changed, upd.HDR2_OFF + 0x40, 0x210)
            struct.pack_into("<II", changed, 0x3C, 0x220, zlib.crc32(changed[upd.CRC_START:]))
            right.write_bytes(changed)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(upd.main(["compare", str(left), str(right)]), 0)
            row = next(line for line in output.getvalue().splitlines() if line.startswith("fixture"))
            for phrase in ("identical", "flags 0x3 -> 0x2", "offset 0x400 -> 0x410",
                           "load address 0x0 -> 0x5550"):
                self.assertIn(phrase, row)

    def test_info_help_explains_exit_status_and_digest_results(self):
        with contextlib.redirect_stdout(io.StringIO()) as stdout, self.assertRaises(SystemExit) as exc:
            upd.main(["info", "--help"])
        self.assertEqual(exc.exception.code, 0)
        help_text = " ".join(stdout.getvalue().split())
        self.assertIn("Exit status 0 means the report was produced successfully", help_text)
        self.assertIn("digest mismatches appear in the text output or in modules[].digest_rule with --json", help_text)

    def test_info_checks_actual_legacy_payload_before_considering_derived_fill(self):
        for flags, corrupt, head_fill, expected in (
            (2, False, 0x00, "00*0x200 + stored payload"),
            (2, False, 0xFF, "ff*0x200 + stored payload"),
            (2, True, 0x00, "SHA-256 mismatch for the stored payload"),
            (3, True, 0x00, "matches a derived fill pattern (head 00, fill 00)"),
        ):
            with self.subTest(flags=flags, corrupt=corrupt, head_fill=head_fill), \
                 tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "fixture.bin"
                offset, payload = 0x400, bytes(16)
                length = upd.MODULE_HEAD + len(payload)
                image = bytearray(fixture(model=b"legacy", length=length))
                image[offset:] = b"\xA5" * upd.MODULE_HEAD + payload
                struct.pack_into("<I", image, upd.TABLE_OFF + 24, flags)
                digest = hashlib.sha256(bytes([head_fill]) * upd.MODULE_HEAD + payload).digest()
                image[upd.TABLE_OFF + 28:upd.TABLE_OFF + 60] = digest
                if corrupt:
                    image[offset + upd.MODULE_HEAD] = 1
                struct.pack_into("<I", image, 0x40, zlib.crc32(image[upd.CRC_START:]))
                source.write_bytes(image)
                args = ["info", str(source), "--check-hash"]
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(upd.main([*args, "--json"]), 0)
                info = json.loads(stdout.getvalue())
                self.assertTrue(info["header"]["crc32_ok"])
                self.assertIn(expected, info["modules"][0]["digest_rule"])
                with contextlib.redirect_stdout(io.StringIO()) as stdout:
                    self.assertEqual(upd.main(args), 0)
                self.assertIn(expected, stdout.getvalue())
                if flags == 2 and corrupt:
                    self.assertNotIn("derived fill pattern", stdout.getvalue())

    def test_short_legacy_module_cannot_match_a_longer_synthetic_digest(self):
        image = fixture(model=b"legacy", length=1)
        _, modules = upd.parse(image)
        module = modules[0]
        module["digest"] = hashlib.sha256(bytes(upd.MODULE_HEAD)).hexdigest()
        self.assertEqual(upd.digest_rule(image, module), "")
