"""File access for the dictionary tools: the only module that reads or writes files."""

import os
import shutil
import tempfile
from collections.abc import Container, Iterable
from pathlib import Path

from . import config

REPO_ROOT = Path(__file__).resolve().parent.parent
"""Root of the Huli repository (the package lives directly inside it)."""


def display(path: Path) -> str:
    """Short form of a path for messages: relative to the working directory when possible."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def read_text(path: Path) -> str:
    """Read a UTF-8 file exactly, keeping its line ends."""
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write_text(path: Path, text: str) -> bool:
    """Write a UTF-8 file exactly as given, atomically; return False if it already had this text."""
    if path.exists() and read_text(path) == text:
        return False
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(temp, path)
    except BaseException:
        os.unlink(temp)
        raise
    return True


def reset_build_dir(path: Path, protected: Iterable[Path], sealed: Iterable[Path] = ()) -> None:
    """Make `path` an empty directory for a build, marked with config.BUILD_MARKER.

    A directory that exists is emptied only if it is empty or holds an
    earlier build (it has the marker). `protected` directories and their
    parents are never emptied; nor is anything inside a `sealed` directory.
    Raises ValueError otherwise.
    """
    target = path.resolve()
    for keep in protected:
        kept = keep.resolve()
        if target == kept or target in kept.parents:
            raise ValueError(f"{display(path)} contains {display(keep)}, choose another directory")
    for source in sealed:
        if source.resolve() in target.parents:
            message = f"{display(path)} is inside {display(source)}, choose another directory"
            raise ValueError(message)
    if target.exists():
        if not target.is_dir():
            raise ValueError(f"{display(path)} is not a directory")
        if any(target.iterdir()) and not (target / config.BUILD_MARKER).is_file():
            raise ValueError(f"{display(path)} is not empty and holds no earlier build")
        shutil.rmtree(target)
    target.mkdir(parents=True)
    (target / config.BUILD_MARKER).write_bytes(b"Written by huli.py build.\n")


def copy_tree(source: Path, target: Path, skip: Container[str]) -> list[Path]:
    """Copy the files of `source` into `target`, except those named in `skip`; return them."""
    copied = []
    for file in sorted(source.rglob("*")):
        if not file.is_file() or file.name in skip:
            continue
        destination = target / file.relative_to(source)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, destination)
        copied.append(destination)
    return copied
