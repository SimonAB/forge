#!/usr/bin/env python3
"""Portable Forge kanban sidecar used to exchange state between OSes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import os
import tempfile
import tomllib


SIDECAR_REL = Path(".forge") / "kanban.toml"


@dataclass(frozen=True)
class KanbanSidecar:
    column: str | None
    workflow_tag: str | None
    meta: tuple[str, ...]
    assignees: tuple[str, ...]
    updated_at: str
    source: str
    schema: int = 1


def path_for(folder: Path) -> Path:
    return folder / SIDECAR_REL


def conflict_copies(folder: Path) -> list[Path]:
    """Return Drive/Dropbox-style competing sidecars without choosing one."""

    directory = path_for(folder).parent
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.glob("kanban*.toml") if path.name != "kanban.toml")


def load(folder: Path) -> KanbanSidecar | None:
    path = path_for(folder)
    if not path.is_file():
        return None
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    schema = raw.get("schema", 1)
    if type(schema) is not int or schema not in (1, 2):
        raise ValueError(f"unsupported sidecar schema at {path}: {schema!r}")
    for key in ("meta", "assignees"):
        value = raw.get(key, [])
        if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
            raise ValueError(f"invalid sidecar {key} at {path}")
    for key in ("column", "workflow_tag", "source", "updated_at"):
        if key in raw and not isinstance(raw[key], str):
            raise ValueError(f"invalid sidecar {key} at {path}")
    raw_assignees = tuple(_as_strings(raw.get("assignees")))
    return KanbanSidecar(
        column=_as_text(raw.get("column")),
        workflow_tag=_as_text(raw.get("workflow_tag")),
        meta=tuple(_as_strings(raw.get("meta"))),
        assignees=tuple(_normalise_assignee(value) for value in raw_assignees) if schema < 2 else raw_assignees,
        updated_at=_as_text(raw.get("updated_at")) or "",
        source=_as_text(raw.get("source")) or "migrate",
        schema=schema,
    )


def save(folder: Path, sidecar: KanbanSidecar) -> Path:
    if conflict_copies(folder):
        raise ValueError(f"portable-conflict: resolve competing sidecars at {folder}")
    if sidecar.schema not in (1, 2):
        raise ValueError(f"unsupported sidecar schema: {sidecar.schema}")
    path = path_for(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"schema = {sidecar.schema}"]
    if sidecar.column:
        lines.append(f"column = {_quote(sidecar.column)}")
    # `workflow_tag` was a schema-1 presentation field.  Schema 2 stores only
    # portable IDs; callers derive local paint from config.
    if sidecar.schema < 2 and sidecar.workflow_tag:
        lines.append(f"workflow_tag = {_quote(sidecar.workflow_tag)}")
    lines.extend([
        f"meta = {_array(sidecar.meta)}",
        f"assignees = {_array(sidecar.assignees)}",
        f"updated_at = {_quote(sidecar.updated_at or now())}",
        f"source = {_quote(sidecar.source)}",
        "",
    ])
    payload = "\n".join(lines).encode("utf-8")
    # Same-directory replacement guarantees readers see either complete old or
    # complete new TOML, never a truncated Drive-synchronised file.
    fd, temporary = tempfile.mkstemp(prefix=".kanban.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        try:
            directory_fd = os.open(path.parent, os.O_RDONLY)
        except OSError:
            directory_fd = None
        if directory_fd is not None:
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _as_text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _as_strings(value: object) -> list[str]:
    return [item.strip() for item in value if isinstance(item, str) and item.strip()] if isinstance(value, list) else []


def _normalise_assignee(value: str) -> str:
    return value if value.startswith("#") else f"#{value}"


def _quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _array(values: tuple[str, ...]) -> str:
    return "[" + ", ".join(_quote(value) for value in values) + "]"
