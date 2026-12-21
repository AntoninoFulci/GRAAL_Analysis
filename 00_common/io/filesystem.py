"""Filesystem publication helpers shared by pipeline stages."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
from pathlib import Path
import shutil
import tempfile
from typing import Iterable, Iterator


def sha256_file(path: Path | str) -> str:
    """Hash a local artifact in bounded memory, including on Python 3.10."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def ensure_output_preserves_inputs(destination: Path, inputs: Iterable[Path]) -> None:
    """Reject replacement that would remove an existing input or its symlink."""
    destination = Path(destination)
    if not destination.is_dir():
        return
    checked: set[Path] = set()
    for source in inputs:
        # Check both the supplied path and its target. Comparing directories by
        # identity also handles aliases on case-insensitive filesystems.
        for path in (Path(source).absolute(), Path(source).resolve()):
            for candidate in (path, *path.parents):
                if candidate in checked:
                    break
                if destination.samefile(candidate):
                    raise ValueError(f"output directory {destination} would remove input {source}")
                checked.add(candidate)


@contextmanager
def atomic_output_directory(destination: Path, *, overwrite: bool = True) -> Iterator[Path]:
    """Build beside the destination and publish atomically.

    With overwrite=False, reserve the destination exclusively before building.
    Competing writers using this mode cannot replace each other's results.
    """
    destination = Path(destination)
    if destination.exists() and not destination.is_dir():
        raise NotADirectoryError(f"destination is not a directory: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not overwrite:
        destination.mkdir()  # Atomic reservation; fails even for an existing empty directory.
    staging: Path | None = None
    backup: Path | None = None
    try:
        staging = Path(
            tempfile.mkdtemp(prefix=f".{destination.name}.", dir=destination.parent)
        )
        yield staging
        if overwrite and destination.exists():
            backup = Path(
                tempfile.mkdtemp(
                    prefix=f".{destination.name}.previous.",
                    dir=destination.parent,
                )
            )
            backup.rmdir()
            destination.replace(backup)
        try:
            staging.replace(destination)
        except BaseException:
            if backup is not None and backup.exists() and not destination.exists():
                backup.replace(destination)
            raise
    except BaseException:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
        if not overwrite:
            try:
                destination.rmdir()  # Never remove files deposited by another writer.
            except OSError:
                pass
        raise
    if backup is not None:
        try:
            shutil.rmtree(backup)
        except OSError:
            pass
