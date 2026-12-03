"""Symlink-safe preparation of repository-scoped scratch directories."""

from __future__ import annotations

import os
from pathlib import Path


def prepare_scratch_root(path: Path, *, allowed_root: Path) -> Path:
    """Create ``path`` without following symlinks outside ``allowed_root``."""

    root = allowed_root.resolve(strict=True)
    candidate = path if path.is_absolute() else root / path
    # Normalize dot segments without resolving symlinks.
    candidate = Path(os.path.abspath(candidate))
    if candidate == root or not candidate.is_relative_to(root):
        raise RuntimeError("scratch root must be a child of the repository")

    cursor = root
    for part in candidate.relative_to(root).parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise RuntimeError(f"scratch path component must not be a symlink: {cursor}")
        if cursor.exists():
            if not cursor.is_dir():
                raise RuntimeError(f"scratch path component is not a directory: {cursor}")
        else:
            cursor.mkdir(mode=0o700)

    if candidate.resolve(strict=True) != candidate:
        raise RuntimeError("scratch root resolved outside its lexical repository path")
    return candidate
