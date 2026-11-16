"""Portable filename cues, with no-clobber moves for ordinary files."""
from __future__ import annotations

import os
from pathlib import Path

TOKENS = ('urgent', 'sent', 'merged', 'downloaded', 'obsolete', 'completed')


def split(path: Path) -> tuple[str, list[str], str]:
    suffix = path.suffix
    stem = path.name[:-len(suffix)] if suffix else path.name
    parts = stem.split('--')
    tokens = []
    while len(parts) > 1 and parts[-1] in TOKENS:
        tokens.append(parts.pop())
    return '--'.join(parts), tokens, suffix


def renamed(path: Path, tokens: list[str]) -> Path:
    base, _, suffix = split(path)
    return path.with_name(base + ''.join('--' + token for token in TOKENS if token in tokens) + suffix)


def ordinary_file(value: str | Path) -> Path:
    path = Path(value).expanduser().absolute()
    if path.is_symlink() or not path.is_file() or '.forge' in path.parts or '.forge' in path.resolve().parts:
        raise ValueError('only ordinary files outside .forge are accepted; directories and symlinks are refused')
    return path


def move_without_overwrite(source: Path, destination: Path) -> None:
    """Preserve metadata and fail atomically if the destination already exists."""
    source = ordinary_file(source)
    destination = destination.absolute()
    if source == destination:
        return
    if destination.parent != source.parent:
        raise ValueError('file-status moves must stay in the same directory')
    os.link(source, destination)
    # Only unlink the original name if it still refers to the linked file.
    if not os.path.samestat(source.stat(), destination.stat()):
        raise ValueError('source changed during rename; both files retained for inspection')
    source.unlink()
