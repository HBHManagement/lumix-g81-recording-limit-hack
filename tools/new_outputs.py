"""Coordinate cooperating publishers in local directories.

New destinations are published without replacing an existing entry. POSIX
destinations must support hard links. Windows uses an exclusive rename and
keeps a reusable lock file. The advisory lock only coordinates callers that
use it. Publication does not provide power-loss durability.
"""

from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory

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
    with locked_outputs(path):
        try:
            path.lstat()
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError(f"Output destination already exists: {path}")

        with TemporaryDirectory(dir=path.parent, prefix=".g81-output-", suffix=".tmp") as trial:
            directory = Path(trial)
            candidate = directory / path.name
            if staged:
                with NamedTemporaryFile(dir=directory, delete=False) as stream:
                    probe_file = Path(stream.name)
                publish_new_output(probe_file, candidate)
            else:
                with candidate.open("xb"):
                    pass


def publish_new_output(staged: Path, path: Path) -> None:
    """Make a complete staged file visible without replacing an existing path."""
    if os.name == "nt":
        os.rename(staged, path)
    else:
        os.link(staged, path)


def write_new_output(path: Path, data: bytes) -> None:
    temporary = None
    published = False
    with locked_outputs(path):
        try:
            with NamedTemporaryFile(dir=path.parent, prefix=".g81-output-", suffix=".tmp",
                                    delete=False) as stream:
                temporary = Path(stream.name)
                if stream.write(data) != len(data):
                    raise OSError(f"Incomplete local write: {path}")
            publish_new_output(temporary, path)
            published = True
        finally:
            if temporary is not None:
                try:
                    temporary.unlink()
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    status = f"Published {path}" if published else f"Publication failed for {path}"
                    print(f"Warning: {status}. Temporary file remains at {temporary}: {exc}",
                          file=sys.stderr)
