#!/usr/bin/env python3
"""Manage portable file-level pipeline tokens without touching kanban state."""

from __future__ import annotations

import argparse
from pathlib import Path

from forge_tasks_world.file_status import TOKENS, split, renamed, ordinary_file, move_without_overwrite


def target(value: str) -> Path:
    return ordinary_file(value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("list", "add", "remove"))
    parser.add_argument("path")
    parser.add_argument("tokens", nargs="*")
    args = parser.parse_args()
    path = target(args.path)
    if not path.exists():
        raise SystemExit(f"not a file: {path}")
    base, present, suffix = split(path)
    if args.operation == "list":
        print(" ".join(present))
        return 0
    selected = set(present)
    for token in args.tokens:
        if token not in TOKENS:
            raise SystemExit(f"unknown token {token!r}; use: {', '.join(TOKENS)}")
        if args.operation == "add": selected.add(token)
        else: selected.discard(token)
    destination = renamed(path, list(selected))
    if destination != path:
        move_without_overwrite(path, destination)
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
