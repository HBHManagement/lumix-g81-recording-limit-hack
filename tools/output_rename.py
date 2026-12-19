"""Rename an output without replacing an existing filesystem entry."""

import errno
import os
from pathlib import Path
import sys


def rename_no_replace(source: Path, destination: Path, *,
                      src_dir_fd: int | None = None, dst_dir_fd: int | None = None) -> bool:
    """Return False when no exclusive rename is available on this filesystem."""
    if os.name == "nt":
        os.rename(source, destination)
        return True

    if sys.platform == "darwin":
        name, flag, cwd = "renameatx_np", 0x4, -2  # RENAME_EXCL, AT_FDCWD
    elif sys.platform == "linux":
        name, flag, cwd = "renameat2", 0x1, -100  # RENAME_NOREPLACE, AT_FDCWD
    else:
        return False

    import ctypes

    rename = getattr(ctypes.CDLL(None, use_errno=True), name, None)
    if rename is None:
        return False
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    old_dir, old_name = (cwd, source) if src_dir_fd is None else (src_dir_fd, source.name)
    new_dir, new_name = (cwd, destination) if dst_dir_fd is None else (dst_dir_fd, destination.name)
    if rename(old_dir, os.fsencode(old_name), new_dir, os.fsencode(new_name), flag) == 0:
        return True
    error = ctypes.get_errno()
    if error in (errno.ENOSYS, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EINVAL):
        return False
    raise OSError(error, os.strerror(error), destination)
