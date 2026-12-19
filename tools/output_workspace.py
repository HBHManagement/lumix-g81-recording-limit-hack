"""Private same-filesystem staging directories for output publication."""

from contextlib import contextmanager, ExitStack
from ctypes import CDLL, c_int, c_void_p, get_errno
import errno
import os
from pathlib import Path
import stat
import sys

if __package__:
    from .new_outputs import print_diagnostic, temporary_sibling
else:
    from new_outputs import print_diagnostic, temporary_sibling

ACL_TYPE_EXTENDED = 0x100


def open_search_directory(path: Path, dir_fd: int | None = None, *, follow_symlinks: bool = True) -> int:
    # Darwin's O_SEARCH is O_EXEC | O_DIRECTORY, even when Python omits it.
    search = getattr(os, "O_SEARCH", 0x40000000 if sys.platform == "darwin" else os.O_RDONLY)
    access = getattr(os, "O_PATH", search)
    flags = access | os.O_DIRECTORY
    if not follow_symlinks:
        flags |= os.O_NOFOLLOW
    try:
        return os.open(path if dir_fd is None else path.name, flags, dir_fd=dir_fd)
    except PermissionError as exc:
        requirement = "search" if access != os.O_RDONLY else "read and search"
        raise PermissionError(f"Cannot open directory {path}. {requirement.capitalize()} access is required.") from exc


def stat_directory_entry(path: Path, dir_fd: int | None) -> os.stat_result:
    return os.stat(path if dir_fd is None else path.name, dir_fd=dir_fd, follow_symlinks=False)


def remove_owned_directory(path: Path, identity: os.stat_result, dir_fd: int | None, *,
                           keep_nonempty: bool = False) -> None:
    try:
        if os.path.samestat(stat_directory_entry(path, dir_fd), identity):
            os.rmdir(path if dir_fd is None else path.name, dir_fd=dir_fd)
    except FileNotFoundError:
        pass
    except OSError as exc:
        if keep_nonempty and exc.errno in {errno.ENOTEMPTY, errno.EEXIST}:
            return
        print_diagnostic(f"Temporary output directory remains at {path.absolute()}: {exc}", file=sys.stderr)


@contextmanager
def private_macos_acl(fd: int):
    """Clear the workspace ACL and provide a way to restore inheritance on a child."""
    libc = CDLL(None, use_errno=True)
    libc.acl_get_fd_np.argtypes = (c_int, c_int)
    libc.acl_get_fd_np.restype = c_void_p
    libc.acl_set_fd_np.argtypes = (c_int, c_void_p, c_int)
    libc.acl_set_fd_np.restype = c_int
    libc.acl_init.argtypes = (c_int,)
    libc.acl_init.restype = c_void_p
    libc.acl_free.argtypes = (c_void_p,)
    libc.acl_free.restype = c_int

    def read_acl(descriptor):
        acl = libc.acl_get_fd_np(descriptor, ACL_TYPE_EXTENDED)
        if acl is not None:
            return acl
        error = get_errno()
        if error not in {errno.ENOENT, errno.ENOTSUP, errno.EOPNOTSUPP}:
            raise OSError(error, os.strerror(error))
        return None

    def set_acl(descriptor, acl):
        if libc.acl_set_fd_np(descriptor, acl, ACL_TYPE_EXTENDED) != 0:
            error = get_errno()
            raise OSError(error, os.strerror(error))

    with ExitStack() as memory:
        inherited = read_acl(fd)
        if inherited is None:
            yield None
            return
        memory.callback(libc.acl_free, inherited)
        empty = libc.acl_init(0)
        if empty is None:
            error = get_errno()
            raise OSError(error, os.strerror(error))
        memory.callback(libc.acl_free, empty)
        set_acl(fd, empty)
        remaining = read_acl(fd)
        if remaining is not None:
            memory.callback(libc.acl_free, remaining)
            raise OSError("Could not clear the macOS output workspace ACL.")
        yield lambda child_fd: set_acl(child_fd, inherited)


@contextmanager
def private_output_workspace(path: Path, parent_fd: int | None, *, purpose: str, keep_nonempty: bool = False):
    workspace = temporary_sibling(path, purpose)
    try:
        os.mkdir(workspace if parent_fd is None else workspace.name, 0o700, dir_fd=parent_fd)
    except KeyboardInterrupt:
        print_diagnostic(f"Workspace creation was interrupted. Check {workspace.absolute()} for the temporary directory.",
                         file=sys.stderr)
        raise
    identity = None
    try:
        info = stat_directory_entry(workspace, parent_fd)
        if (not stat.S_ISDIR(info.st_mode) or (parent_fd is not None
                and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077))):
            raise OSError(f"Could not verify the private output workspace: {workspace}")
        identity = info
        with ExitStack() as opened:
            descriptor = None
            inherit_acl = None
            if parent_fd is not None:
                descriptor = open_search_directory(workspace, parent_fd, follow_symlinks=False)
                opened.callback(os.close, descriptor)
                if not os.path.samestat(os.fstat(descriptor), identity):
                    raise OSError(f"Could not verify the private output workspace: {workspace}")
                if sys.platform == "darwin":
                    inherit_acl = opened.enter_context(private_macos_acl(descriptor))
                current = os.fstat(descriptor)
                if current.st_uid != os.geteuid() or stat.S_IMODE(current.st_mode) & 0o077:
                    raise OSError(f"Could not verify the private output workspace: {workspace}")
            yield workspace, descriptor, inherit_acl
    finally:
        if identity is None:
            print_diagnostic(f"The output workspace could not be verified and was left at {workspace.absolute()}.",
                             file=sys.stderr)
        else:
            remove_owned_directory(workspace, identity, parent_fd, keep_nonempty=keep_nonempty)
