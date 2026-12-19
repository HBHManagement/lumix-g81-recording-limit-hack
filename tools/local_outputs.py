"""Safe publication of locally generated binary and text outputs."""

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import stat
import sys

if __package__:
    from .new_outputs import (cleanup_output, locked_outputs, open_staged_file, print_diagnostic,
                              publish_new_output, temporary_sibling, verify_output_directory, verify_published_output)
    from .output_workspace import private_output_workspace
else:
    from new_outputs import (cleanup_output, locked_outputs, open_staged_file, print_diagnostic,
                             publish_new_output, temporary_sibling, verify_output_directory, verify_published_output)
    from output_workspace import private_output_workspace


class PublicationUnverifiedError(OSError):
    """The write committed, but a requested output path could not be confirmed."""

    exit_status = 3


@dataclass(frozen=True)
class OutputDirectory:
    parent: Path
    fd: int | None

    def address(self, path: Path) -> Path:
        return path if self.fd is None else path.relative_to(self.parent)

    def link(self, source: Path, destination: Path, *, target: "OutputDirectory") -> None:
        os.link(self.address(source), target.address(destination), src_dir_fd=self.fd,
                dst_dir_fd=target.fd, follow_symlinks=False)

    def replace(self, source: Path, destination: Path, *, target: "OutputDirectory") -> None:
        os.replace(self.address(source), target.address(destination), src_dir_fd=self.fd,
                   dst_dir_fd=target.fd)

    def cleanup(self, path: Path, status: str) -> bool:
        return cleanup_output(path, status, dir_fd=self.fd, relative=self.address(path))


def read_input(path: Path, limit: int = -1) -> tuple[bytes, os.stat_result]:
    with path.open("rb") as stream:
        identity = os.fstat(stream.fileno())
        return stream.read(limit), identity


def validate_destinations(source: Path | None, *destinations: Path) -> dict[Path, os.stat_result]:
    seen = [] if source is None else [source]
    parents: dict[Path, os.stat_result] = {}
    for path in destinations:
        if path.parent not in parents:
            parents[path.parent] = path.parent.stat()
        if (path.is_symlink() or (path.exists() and not path.is_file())
                or not stat.S_ISDIR(parents[path.parent].st_mode)):
            raise ValueError(f"Expected a regular file destination in an existing directory: {path}")
        for earlier in seen:
            if path.resolve() == earlier.resolve() or (
                path.exists() and earlier.exists() and path.samefile(earlier)
            ):
                raise ValueError("Input and output destinations must be different files.")
        seen.append(path)
    return parents


def destination_version(path: Path, directory: OutputDirectory):
    try:
        info = os.stat(directory.address(path), dir_fd=directory.fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"Expected a regular file destination: {path}")
    return info


def same_version(left, right) -> bool:
    if left is None or right is None:
        return left is right
    # Linking or renaming an inode can change ctime without changing its data.
    return (os.path.samestat(left, right) and left.st_size == right.st_size
            and left.st_mtime_ns == right.st_mtime_ns)


def stage_output(path: Path, directory: OutputDirectory, temporary, data: bytes | memoryview) -> Path:
    result = temporary_sibling(path, "stage")
    with open_staged_file(result, directory.fd) as stream:
        temporary[result] = directory
        if stream.write(data) != len(data):
            raise OSError(f"Incomplete local write for {path}")
    return result


def describe_recovery_copy(recovery: OutputDirectory, original_version: os.stat_result) -> str:
    original = recovery.parent / "original"
    try:
        saved = destination_version(original, recovery)
    except (OSError, ValueError, KeyboardInterrupt):
        return "recovery copy could not be verified"
    if not same_version(saved, original_version):
        return "recovery copy could not be verified"

    try:
        if os.path.samestat(saved, original.lstat()):
            return f"recovery copy at {original}"
    except (OSError, KeyboardInterrupt):
        pass
    return "recovery copy retained in the opened directory. Its path could not be verified"


def cleanup_recovery_copy(path: Path, recovery: OutputDirectory, original_version: os.stat_result,
                          status: str) -> None:
    original = recovery.parent / "original"
    try:
        os.unlink(recovery.address(original), dir_fd=recovery.fd)
    except FileNotFoundError:
        pass
    except OSError as exc:
        detail = describe_recovery_copy(recovery, original_version)
        print_diagnostic(f"Warning: {status}. Could not remove the backup for {path} ({detail}). "
                         f"{exc.strerror or exc}", file=sys.stderr)


def restore_outputs(attempted, versions, backups, retain, directories):
    failures = []
    for path in reversed(attempted):
        recovery = backups.get(path)
        directory = directories[path.parent]
        try:
            current = destination_version(path, directory)
            if same_version(current, versions[path]):
                retain.discard(path)
                continue
            if not same_version(current, attempted[path]):
                if recovery is None:
                    continue
                raise OSError("Destination changed after publication")
            if recovery is None:
                os.unlink(directory.address(path), dir_fd=directory.fd)
            else:
                # Keep the original recovery link until restore has returned successfully.
                original = recovery.parent / "original"
                replacement = recovery.parent / "restore"
                try:
                    recovery.link(original, replacement, target=recovery)
                    recovery.replace(replacement, path, target=directory)
                finally:
                    recovery.cleanup(replacement, f"Restoration attempted for {path}")
            retain.discard(path)
        except (OSError, ValueError, KeyboardInterrupt):
            if recovery is not None:
                retain.add(path)
                failures.append(f"{path} ({describe_recovery_copy(recovery, versions[path])})")
            else:
                failures.append(f"{path} (new file could not be removed)")
    return failures


def publish_outputs(outputs: dict[Path, bytes | memoryview], *, replace_existing: bool = True,
                    source_identity: os.stat_result | None = None,
                    expected_parents: dict[Path, os.stat_result] | None = None,
                    verify_request: Callable[[], None] | None = None) -> None:
    """Stage and publish outputs under advisory directory locks.

    Keep recovery copies until the final validation of all requested paths.
    Independent names are replaced in sequence. A writer ignoring the locks
    can still race with validation, replacement, or rollback.
    verify_request checks the caller's original path under the lock at entry
    and on both sides of the commit boundary.
    """
    with locked_outputs(*outputs) as descriptors:
        directories = {parent: OutputDirectory(parent, fd) for parent, fd in descriptors.items()}
        publish_locked_outputs(outputs, directories, replace_existing=replace_existing,
                               source_identity=source_identity, expected_parents=expected_parents,
                               verify_request=verify_request)


def publish_locked_outputs(outputs: dict[Path, bytes | memoryview], directories, *,
                           replace_existing: bool = True, source_identity=None, expected_parents=None,
                           verify_request: Callable[[], None] | None = None) -> None:
    for path in outputs:
        directory = directories[path.parent]
        verify_output_directory(path, directory.fd)
        if expected_parents is not None:
            actual = os.fstat(directory.fd) if directory.fd is not None else path.parent.stat()
            if not os.path.samestat(actual, expected_parents[path.parent]):
                raise OSError(f"Requested output directory changed before publication: {path.parent}")
    if verify_request is not None:
        verify_request()
    validate_destinations(None, *outputs)
    versions = {path: destination_version(path, directories[path.parent]) for path in outputs}
    for path, version in versions.items():
        if version is not None:
            if source_identity is not None and os.path.samestat(source_identity, version):
                raise ValueError("Input and output destinations must be different files.")
            if not replace_existing:
                raise FileExistsError(f"Output destination already exists: {path}")
    temporary: dict[Path, OutputDirectory] = {}
    backups: dict[Path, OutputDirectory] = {}
    attempted = {}
    retain: set[Path] = set()
    committed = False
    workspaces = ExitStack()
    try:
        staged = {path: stage_output(path, directories[path.parent], temporary, data)
                  for path, data in outputs.items()}
        for path, version in versions.items():
            if version is not None:
                directory = directories[path.parent]
                workspace, fd, _ = workspaces.enter_context(
                    private_output_workspace(path, directory.fd, purpose="recovery", keep_nonempty=True)
                )
                recovery = backups[path] = OutputDirectory(workspace, fd)
                original = workspace / "original"
                directory.link(path, original, target=recovery)
                if not same_version(destination_version(original, recovery), version):
                    raise OSError(f"Output destination changed before recovery copy: {path}")
        for path, temp_path in staged.items():
            directory = directories[path.parent]
            if not same_version(destination_version(path, directory), versions[path]):
                raise OSError(f"Output destination changed before publication: {path}")
            # Register the attempt before the syscall can succeed and then raise SIGINT.
            attempted[path] = destination_version(temp_path, directory)
            if path in backups:
                retain.add(path)
                directory.replace(temp_path, path, target=directory)
            else:
                publish_new_output(temp_path, path, dir_fd=directory.fd)
        for path, expected in attempted.items():
            verify_published_output(path, expected)
        for path, directory in temporary.items():
            directory.cleanup(path, "Outputs written; checking publication")
        temporary.clear()
        # A name checked earlier can move while another name is verified or a
        # staged file is removed. Recheck with every recovery link still held.
        for path, expected in attempted.items():
            verify_published_output(path, expected)
        if verify_request is not None:
            verify_request()
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        failures = restore_outputs(attempted, versions, backups, retain, directories)
        if failures:
            raise OSError("Output rollback incomplete: " + ", ".join(failures)) from exc
        raise
    else:
        # All names are published. Interruptions during cleanup cannot start rollback.
        committed = True
    finally:
        status = "Outputs published" if committed else "Output publication was interrupted or failed"
        try:
            for path, directory in temporary.items():
                directory.cleanup(path, status)
            for path, recovery in backups.items():
                if committed or path not in retain:
                    cleanup_recovery_copy(path, recovery, versions[path], status)
        finally:
            workspaces.close()
    try:
        for path, expected in attempted.items():
            verify_published_output(path, expected)
        if verify_request is not None:
            verify_request()
    except OSError as exc:
        raise PublicationUnverifiedError(
            f"Publication completed before the output path became unavailable. {exc}"
        ) from exc
