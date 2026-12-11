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

LOCK_NAME = ".g81-output.lock"


def validate_output_name(path: Path) -> None:
    if path.name.casefold() == LOCK_NAME:
        raise ValueError(f"{LOCK_NAME} is reserved for output coordination.")


@contextmanager
def locked_outputs(*paths: Path):
    """Hold an advisory lock in each destination directory until publication ends."""
    for path in paths:
        validate_output_name(path)
    directories = sorted({path.parent.resolve() for path in paths})
    seen = set()
    with ExitStack() as locks:
        for directory in directories:
            try:
                if os.name == "nt":
                    stream = locks.enter_context((directory / LOCK_NAME).open("a+b"))
                    info = directory.stat()
                else:
                    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
                    locks.callback(os.close, descriptor)
                    info = os.fstat(descriptor)
                identity = (info.st_dev, info.st_ino)
                if identity in seen:
                    continue
                if os.name == "nt":
                    import msvcrt

                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                seen.add(identity)
            except OSError as exc:
                raise OSError(f"Could not lock output directory {directory}: {exc}") from exc
        yield


def probe_new_destination(path: Path, *, staged: bool = True) -> None:
    """Check the requested path and try its publication method in the same directory."""
    with locked_outputs(path), open_output_directory(path) as dir_fd:
        probe_locked_destination(path, staged=staged, dir_fd=dir_fd)


@contextmanager
def open_output_directory(path: Path):
    if os.name == "nt":
        yield None
        return
    descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def temporary_sibling(path: Path, purpose: str) -> Path:
    while True:
        temporary = path.with_name(f".g81-output-{purpose}-{token_hex(8)}.tmp")
        if temporary.name.casefold() != path.name.casefold():
            return temporary


def open_staged_file(path: Path, dir_fd: int | None):
    def open_private(name, flags):
        return os.open(name, flags, 0o600, dir_fd=dir_fd)

    return open(path if dir_fd is None else path.name, "xb", opener=open_private)


def probe_locked_destination(path: Path, *, staged: bool, dir_fd: int | None) -> None:
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError(f"Output destination already exists: {path}")

    probe_file = temporary_sibling(path, "probe")
    created = False
    try:
        with open_staged_file(probe_file, dir_fd):
            created = True
        if staged:
            candidate = temporary_sibling(path, "check")
            publish_new_output(probe_file, candidate, dir_fd=dir_fd)
            cleanup_output(candidate, "Output preflight succeeded", dir_fd=dir_fd)
    finally:
        if created:
            cleanup_output(probe_file, "Output preflight finished", dir_fd=dir_fd)


@contextmanager
def reserve_new_output(path: Path):
    """Verify a new destination and keep its directory locked through publication."""
    with locked_outputs(path), open_output_directory(path) as dir_fd:
        probe_locked_destination(path, staged=True, dir_fd=dir_fd)
        yield partial(write_locked_output, path, dir_fd=dir_fd)


def publish_new_output(staged: Path, path: Path, *, dir_fd: int | None = None) -> None:
    """Make a complete staged file visible without replacing an existing path."""
    if os.name == "nt":
        os.rename(staged, path)
    elif dir_fd is None:
        os.link(staged, path)
    else:
        os.link(staged.name, path.name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)


def write_new_output(path: Path, data: bytes) -> None:
    with locked_outputs(path), open_output_directory(path) as dir_fd:
        write_locked_output(path, data, dir_fd=dir_fd)


def print_diagnostic(message: str, *, file=None) -> None:
    """Report progress or cleanup without letting a closed stream change the result."""
    if file is None:
        file = sys.stdout
    if file is None:
        return
    try:
        if os.name != "nt" and (file is sys.__stdout__ or file is sys.__stderr__):
            # Keep failed writes out of Python's standard-stream shutdown flush.
            data = (message + "\n").encode(file.encoding or "utf-8", errors="backslashreplace")
            os.write(file.fileno(), data)
        else:
            print(message, file=file, flush=True)
    except (OSError, ValueError):
        pass


def cleanup_output(path: Path, status: str, *, directory: bool = False,
                   dir_fd: int | None = None) -> bool:
    try:
        if directory:
            path.rmdir()
        elif dir_fd is not None:
            os.unlink(path.name, dir_fd=dir_fd)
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
    published = False
    try:
        with open_staged_file(temporary, dir_fd) as stream:
            created = True
            if stream.write(data) != len(data):
                raise OSError(f"Incomplete local write: {path}")
        publish_new_output(temporary, path, dir_fd=dir_fd)
        published = True
    finally:
        if created:
            status = f"Published {path}" if published else f"Publication failed for {path}"
            cleanup_output(temporary, status, dir_fd=dir_fd)
