"""Coordinate cooperating publishers in local directories.

New destinations are published without replacing an existing entry. POSIX
destinations must support hard links. Windows uses an exclusive rename and
keeps a reusable lock file. The advisory lock only coordinates callers that
use it. Publication does not provide power-loss durability.
"""

from contextlib import ExitStack, contextmanager
from functools import partial
import os
from pathlib import Path
from secrets import token_hex
import sys

if __package__:
    from .output_rename import rename_no_replace
else:
    from output_rename import rename_no_replace

LOCK_NAME = ".g81-output.lock"


def validate_output_name(path: Path) -> None:
    if path.name.casefold() == LOCK_NAME:
        raise ValueError(f"{LOCK_NAME} is reserved for output coordination.")


@contextmanager
def locked_outputs(*paths: Path):
    """Hold advisory locks and yield the POSIX descriptors by requested parent."""
    for path in paths:
        validate_output_name(path)
    parents = {path.parent: path.parent.resolve() for path in paths}
    by_identity = {}
    by_directory = {}
    with ExitStack() as locks:
        for directory in sorted(set(parents.values())):
            try:
                if os.name == "nt":
                    descriptor = None
                    info = directory.stat()
                else:
                    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
                    locks.callback(os.close, descriptor)
                    info = os.fstat(descriptor)
                identity = (info.st_dev, info.st_ino)
                if identity in by_identity:
                    by_directory[directory] = by_identity[identity]
                    continue
                if os.name == "nt":
                    import msvcrt

                    stream = locks.enter_context((directory / LOCK_NAME).open("a+b"))
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                by_identity[identity] = by_directory[directory] = descriptor
            except OSError as exc:
                raise OSError(f"Could not lock output directory {directory}: {exc}") from exc
        yield {parent: by_directory[directory] for parent, directory in parents.items()}


def probe_new_destination(path: Path, *, staged: bool = True) -> None:
    """Check the requested path and try its publication method in the same directory."""
    with reserve_output_directory(path, staged=staged):
        pass


@contextmanager
def reserve_output_directory(path: Path, *, staged: bool, streamed: bool = False):
    """Keep the directory lock from preflight through the caller's write."""
    with locked_outputs(path) as directories:
        probe_locked_destination(path, staged=staged, dir_fd=directories[path.parent], streamed=streamed)
        yield directories


def verify_output_directory(path: Path, dir_fd: int | None) -> None:
    if dir_fd is None:
        return
    try:
        current = path.parent.stat()
    except OSError as exc:
        raise OSError(f"Requested output directory is unavailable: {path.parent}: {exc}") from exc
    if not os.path.samestat(current, os.fstat(dir_fd)):
        raise OSError(f"Requested output directory changed: {path.parent}")


def verify_published_output(path: Path, expected) -> None:
    message = (f"Could not confirm the published file at {path}. "
               "The output may remain in the original directory.")
    try:
        current = path.lstat()
    except OSError as exc:
        raise OSError(message) from exc
    if not os.path.samestat(current, expected):
        raise OSError(message)


def temporary_sibling(path: Path, purpose: str) -> Path:
    while True:
        temporary = path.with_name(f".g81-output-{purpose}-{token_hex(8)}.tmp")
        if temporary.name.casefold() != path.name.casefold():
            return temporary


def open_output_file(path: Path, dir_fd: int | None, *, permissions: int, buffering: int = -1):
    def open_exclusively(name, flags):
        return os.open(name, flags, permissions, dir_fd=dir_fd)

    return open(path if dir_fd is None else path.name, "xb", buffering=buffering, opener=open_exclusively)


def open_staged_file(path: Path, dir_fd: int | None):
    return open_output_file(path, dir_fd, permissions=0o600)


def verify_new_destination(path: Path, dir_fd: int | None) -> None:
    verify_output_directory(path, dir_fd)
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError(f"Output destination already exists: {path}")


def matches_open_output(path: Path, expected: os.stat_result, dir_fd: int) -> bool:
    """Check a name relative to the locked directory, propagating lookup errors."""
    try:
        current = os.stat(path.name, dir_fd=dir_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return os.path.samestat(current, expected)


def probe_locked_destination(path: Path, *, staged: bool, dir_fd: int | None, streamed: bool = False) -> None:
    verify_new_destination(path, dir_fd)
    if streamed and dir_fd is not None:
        probe_streamed_destination(path, dir_fd)
        verify_output_directory(path, dir_fd)
        return
    probe_file = temporary_sibling(path, "probe")
    created = False
    try:
        with open_staged_file(probe_file, dir_fd):
            created = True
        if staged and not streamed:
            candidate = temporary_sibling(path, "check")
            publish_new_output(probe_file, candidate, dir_fd=dir_fd)
            cleanup_output(candidate, "Output preflight succeeded", dir_fd=dir_fd)
    finally:
        if created:
            cleanup_output(probe_file, "Output preflight finished", dir_fd=dir_fd)
    verify_output_directory(path, dir_fd)


def probe_streamed_destination(path: Path, dir_fd: int) -> None:
    if __package__:
        from .output_workspace import private_output_workspace
    else:
        from output_workspace import private_output_workspace

    with private_output_workspace(path, dir_fd, purpose="dump-probe") as (workspace, source_fd, _):
        probe = temporary_sibling(workspace / path.name, "probe")
        candidate = temporary_sibling(path, "check")
        with open_staged_file(probe, source_fd) as stream:
            try:
                expected = os.fstat(stream.fileno())
                try:
                    publish_open_output(probe, candidate, dir_fd=dir_fd, src_dir_fd=source_fd, expected=expected)
                except OSError as exc:
                    raise OSError(f"Could not publish a dump in {path.parent}: {exc}") from exc
                finally:
                    try:
                        if matches_open_output(candidate, expected, dir_fd):
                            cleanup_output(candidate, "Dump preflight finished", dir_fd=dir_fd)
                    except OSError as exc:
                        print_diagnostic(f"Could not confirm cleanup of the dump probe at {candidate}: {exc}",
                                         file=sys.stderr)
            finally:
                cleanup_output(probe, "Dump preflight finished", dir_fd=source_fd)


@contextmanager
def reserve_new_output(path: Path):
    """Verify a new destination and keep its directory locked through publication."""
    with reserve_output_directory(path, staged=True) as directories:
        yield partial(write_locked_output, path, dir_fd=directories[path.parent])


def publish_new_output(staged: Path, path: Path, *, dir_fd: int | None = None) -> None:
    """Make a complete staged file visible without replacing an existing path."""
    if os.name == "nt":
        os.rename(staged, path)
    elif dir_fd is None:
        os.link(staged, path)
    else:
        os.link(staged.name, path.name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)


def publish_open_output(staged: Path, path: Path, *, dir_fd: int, src_dir_fd: int,
                        expected: os.stat_result) -> bool:
    """Publish an open POSIX stream and report whether its staged name was moved."""
    if not matches_open_output(staged, expected, src_dir_fd):
        raise OSError(f"Staged dump no longer refers to the open file: {staged}")
    if rename_no_replace(staged, path, src_dir_fd=src_dir_fd, dst_dir_fd=dir_fd):
        return True
    os.link(staged.name, path.name, src_dir_fd=src_dir_fd, dst_dir_fd=dir_fd, follow_symlinks=False)
    return False


def write_new_output(path: Path, data: bytes) -> None:
    with locked_outputs(path) as directories:
        dir_fd = directories[path.parent]
        verify_output_directory(path, dir_fd)
        write_locked_output(path, data, dir_fd=dir_fd)


def print_diagnostic(message: str, *, file=None) -> None:
    """Report progress or cleanup without letting a closed stream change the result."""
    if file is None:
        file = sys.stdout
    if file is None:
        return
    try:
        if file is sys.__stdout__ or file is sys.__stderr__:
            buffer = getattr(file, "buffer", None)
            if buffer is not None:
                # Use the native unbuffered stream, including Windows console I/O.
                raw = getattr(buffer, "raw", buffer)
                data = (message + "\n").encode(file.encoding or "utf-8", errors="backslashreplace")
                raw.write(data)
                return
        print(message, file=file, flush=True)
    except (OSError, ValueError):
        pass


def cleanup_output(path: Path, status: str, *, directory: bool = False,
                   dir_fd: int | None = None, relative: Path | None = None) -> bool:
    try:
        if dir_fd is not None:
            remove = os.rmdir if directory else os.unlink
            remove(relative if relative is not None else path.name, dir_fd=dir_fd)
        elif directory:
            path.rmdir()
        else:
            path.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        kind = "directory" if directory else "file"
        print_diagnostic(f"Warning: {status}. Temporary {kind} remains at {path}: {exc}",
                         file=sys.stderr)
        return False
    return True


def write_locked_output(path: Path, data: bytes, *, dir_fd: int | None = None) -> None:
    temporary = temporary_sibling(path, "stage")
    created = False
    status = f"Publication failed for {path}"
    try:
        with open_staged_file(temporary, dir_fd) as stream:
            created = True
            if stream.write(data) != len(data):
                raise OSError(f"Incomplete local write: {path}")
            expected = os.fstat(stream.fileno()) if dir_fd is not None else temporary.lstat()
        publish_new_output(temporary, path, dir_fd=dir_fd)
        status = f"File published in the opened directory for {path}"
        verify_published_output(path, expected)
        status = f"Published {path}"
    finally:
        if created:
            cleanup_output(temporary, status, dir_fd=dir_fd)
