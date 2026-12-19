"""Prepare extraction directories without adopting a replacement at a new path."""

from contextlib import ExitStack
import os
from pathlib import Path
import stat
import sys

if __package__:
    from .new_outputs import print_diagnostic
    from .output_rename import rename_no_replace
    from .output_workspace import (open_search_directory, private_output_workspace,
                                   private_macos_acl, remove_owned_directory, stat_directory_entry)
else:
    from new_outputs import print_diagnostic
    from output_rename import rename_no_replace
    from output_workspace import (open_search_directory, private_output_workspace,
                                  private_macos_acl, remove_owned_directory, stat_directory_entry)


def select_extract_directory(path: Path) -> Path:
    """Cancel missing components without changing traversal through existing ones."""
    if ".." not in path.parts:
        return path

    selected = Path(path.anchor)
    components = path.parts[1:] if path.anchor else path.parts
    for component in components:
        if component == "..":
            try:
                previous = selected.stat()
            except FileNotFoundError:
                if selected.is_symlink():
                    raise
                selected = selected.parent
                continue
            if not stat.S_ISDIR(previous.st_mode):
                raise NotADirectoryError(f"Expected a directory for extraction: {selected}")
        selected /= component
    return selected


def capture_extract_anchor(outdir: Path) -> tuple[Path, os.stat_result]:
    for candidate in (outdir, *outdir.parents):
        try:
            identity = candidate.stat()
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(identity.st_mode):
            raise NotADirectoryError(f"Expected a directory for extraction: {candidate}")
        return candidate, identity
    raise FileNotFoundError(f"No existing parent for the extraction directory: {outdir}")


def verify_extract_parent(path: Path, identity: os.stat_result) -> None:
    if not os.path.samestat(path.stat(), identity):
        raise OSError(f"Requested extraction parent changed before directory creation: {path}")


def open_verified_child(child: Path, expected: os.stat_result,
                        parent_fd: int | None) -> tuple[os.stat_result, int | None]:
    descriptor = None if parent_fd is None else open_search_directory(child, parent_fd, follow_symlinks=False)
    try:
        identity = child.lstat() if descriptor is None else os.fstat(descriptor)
        if not os.path.samestat(identity, expected):
            raise OSError(f"Requested extraction directory changed before publication: {child}")
    except BaseException:
        if descriptor is not None:
            os.close(descriptor)
        raise
    return identity, descriptor


def remove_staged_child(staged: Path, identity: os.stat_result, workspace_fd: int | None,
                        staged_fd: int | None) -> None:
    if staged_fd is not None:
        try:
            if os.path.samestat(stat_directory_entry(staged, workspace_fd), identity):
                # The staged ACL may forbid removing the directory. Clear it only while still private.
                with private_macos_acl(staged_fd):
                    pass
        except FileNotFoundError:
            return
        except OSError as exc:
            print_diagnostic(f"Could not clear the ACL for temporary directory {staged.absolute()}: {exc}",
                             file=sys.stderr)
    remove_owned_directory(staged, identity, workspace_fd)


def publish_child(child: Path, parent_identity: os.stat_result, parent_fd: int | None):
    verify_extract_parent(child.parent, parent_identity)
    with private_output_workspace(child, parent_fd, purpose="extract") as (workspace, workspace_fd, inherit_acl), \
         ExitStack() as staged_handles:
        staged = workspace / child.name
        os.mkdir(staged if workspace_fd is None else staged.name, dir_fd=workspace_fd)
        identity = stat_directory_entry(staged, workspace_fd)
        staged_fd = None
        try:
            if inherit_acl is not None:
                # The kernel supplied this ACL when the workspace was created in the final parent.
                _, staged_fd = open_verified_child(staged, identity, workspace_fd)
                staged_handles.callback(os.close, staged_fd)
                inherit_acl(staged_fd)
            verify_extract_parent(child.parent, parent_identity)
            try:
                published = rename_no_replace(staged, child, src_dir_fd=workspace_fd, dst_dir_fd=parent_fd)
            except PermissionError as exc:
                if inherit_acl is not None:
                    raise PermissionError(f"Cannot rename the prepared extraction directory with its inherited ACL: {exc}") from exc
                raise
            if not published:
                raise OSError(f"Creating a new extraction directory requires exclusive rename support at {child.parent}.")
            return open_verified_child(child, identity, parent_fd)
        finally:
            remove_staged_child(staged, identity, workspace_fd, staged_fd)


def prepare_extract_directory(outdir: Path, anchor: Path, identity: os.stat_result) -> os.stat_result:
    if outdir == anchor:
        return identity

    with ExitStack() as descriptors:
        anchor_fd = None
        if os.name != "nt":
            anchor_fd = open_search_directory(anchor)
            descriptors.callback(os.close, anchor_fd)
            if not os.path.samestat(os.fstat(anchor_fd), identity):
                raise OSError(f"Requested extraction parent changed before directory creation: {anchor}")
        verify_extract_parent(anchor, identity)

        return prepare_children(outdir, anchor, identity, anchor_fd)


def prepare_children(outdir: Path, anchor: Path, identity: os.stat_result,
                     anchor_fd: int | None) -> os.stat_result:
    components = outdir.relative_to(anchor).parts
    if ".." in components:
        raise OSError(f"Requested extraction path changed before directory creation: {outdir}")
    parent, parent_fd = anchor, anchor_fd
    try:
        for component in components:
            child = parent / component
            previous_fd = parent_fd
            identity, parent_fd = publish_child(child, identity, previous_fd)
            if previous_fd is not None and previous_fd != anchor_fd:
                os.close(previous_fd)
            parent = child
        return identity
    finally:
        if parent_fd is not None and parent_fd != anchor_fd:
            os.close(parent_fd)
