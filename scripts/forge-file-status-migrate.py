#!/usr/bin/env python3
"""One-off dry-run migration from legacy file tags to filename status tokens."""

from __future__ import annotations

import argparse
import json
import plistlib
import subprocess
import sys
from pathlib import Path

import yaml

from forge_tasks_world.file_status import TOKENS, split, renamed, ordinary_file, move_without_overwrite
XATTRS = ("com.apple.metadata:_kMDItemUserTags", "user.com.apple.metadata:_kMDItemUserTags")


def tags(path: Path) -> list[str]:
    for name in XATTRS:
        try:
            result = subprocess.run(["xattr", "-p", name, str(path)], capture_output=True, check=True)
            raw = result.stdout
            try:
                value = plistlib.loads(raw)
                return [item.split("\n", 1)[0] for item in value if isinstance(item, str)]
            except plistlib.InvalidFileException:
                # Some sync providers preserve a malformed tag plist. Recover
                # recognizable UTF-16 tag text without treating other bytes as tags.
                text = raw.decode("utf-16-be", "ignore")
                return [candidate for candidate in ("URGENT ⚠️", "sent ↗", "merged ☍", "downloaded ⤓", "obsolete ✕", "Completed ✔️") if candidate in text]
        except (OSError, subprocess.CalledProcessError):
            continue
    return []


def destination(path: Path, selected: list[str]) -> Path:
    _, current, _ = split(path)
    return renamed(path, list(set(current) | set(selected)))


def load_config(path: Path) -> tuple[list[Path], dict[str, set[str]]]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    roots = raw.get("project_roots") or []
    resolved = [(Path(value).expanduser() if Path(value).expanduser().is_absolute() else path.parent / value).resolve() for value in roots]
    mapping = {token: set(values or []) for token, values in (raw.get("file_status") or {}).items() if token in TOKENS}
    return resolved, mapping


def candidates(roots: list[Path], reverse: dict[str, str]) -> dict[Path, set[str]]:
    """Find tagged files efficiently on macOS; walk+xattr elsewhere."""
    found: dict[Path, set[str]] = {}
    if sys.platform == "darwin" and not any("CloudStorage" in str(root) for root in roots):
        for root in roots:
            if not root.is_dir():
                continue
            for legacy, token in reverse.items():
                query = f"kMDItemUserTags == '{legacy}'cd"
                try:
                    result = subprocess.run(["mdfind", "-onlyin", str(root), query], capture_output=True, text=True, check=True)
                except (OSError, subprocess.CalledProcessError):
                    continue
                for value in result.stdout.splitlines():
                    path = Path(value)
                    if path.is_file() and not path.is_symlink() and ".forge" not in path.parts:
                        found.setdefault(path, set()).add(token)
        return found
    for root in roots:
        if not root.is_dir():
            continue
        if sys.platform == "darwin" and "CloudStorage" in str(root):
            try:
                result = subprocess.run(["find", str(root), "-type", "f", "-xattrname", XATTRS[0]], capture_output=True, text=True, check=True)
                paths = (Path(value) for value in result.stdout.splitlines())
            except (OSError, subprocess.CalledProcessError):
                paths = ()
        else:
            paths = root.rglob("*")
        for path in paths:
            if path.is_file() and not path.is_symlink() and ".forge" not in path.parts:
                selected = {reverse[tag] for tag in tags(path) if tag in reverse}
                if selected:
                    found[path] = selected
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--root", action="append", type=Path, help="Restrict migration to this root (repeatable)")
    parser.add_argument("--apply", action="store_true", help="Perform exactly the reviewed renames")
    parser.add_argument("--apply-preview", type=Path, help="Apply exactly the rows from a saved JSON preview")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.apply_preview:
        preview = json.loads(args.apply_preview.read_text(encoding="utf-8"))
        rows = preview.get("changes") or []
        ready = []
        destinations = set()
        for row in rows:
            if row.get("status") != "ready":
                continue
            source = ordinary_file(row["path"])
            target = Path(row["destination"]).expanduser().absolute()
            _, tokens, _ = split(target)
            if target.parent != source.parent or target != destination(source, tokens):
                raise ValueError('preview destination must only add recognised filename tokens')
            if target in destinations or (target != source and target.exists()):
                raise FileExistsError('duplicate or existing preview destination: ' + str(target))
            destinations.add(target)
            ready.append((source, target))
        for source, target in ready:
            move_without_overwrite(source, target)
        result = {"applied": True, "changes": rows}
        print(json.dumps(result, indent=2, sort_keys=True) if args.json else f"file-status migrate (applied): {len(rows)} candidate(s)")
        return 0

    roots, mapping = load_config(args.config.resolve())
    if args.root:
        roots = [root.expanduser().resolve() for root in args.root]
    reverse: dict[str, str] = {}
    for token, values in mapping.items():
        for legacy in values:
            previous = reverse.get(legacy)
            if previous is not None and previous != token:
                raise SystemExit(f"legacy file tag {legacy!r} maps to both {previous!r} and {token!r}")
            reverse[legacy] = token
    rows: list[dict[str, str]] = []
    for path, selected_values in candidates(roots, reverse).items():
        target = destination(path, sorted(selected_values))
        collision = target.exists() and target != path
        rows.append({"path": str(path), "destination": str(target), "status": "collision" if collision else "ready"})
        if args.apply and not collision and target != path:
            move_without_overwrite(path, target)
    payload = {"applied": args.apply, "changes": rows}
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(f"file-status migrate ({'applied' if args.apply else 'dry-run'}): {len(rows)} candidate(s)")
        for row in rows:
            print(f"{row['status']}: {row['path']} → {row['destination']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
