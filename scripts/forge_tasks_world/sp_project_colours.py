"""Semantic Super Productivity project colours from path-prefix families.

SP ``theme.primary`` encodes portfolio identity (Sanctum, Students, Apodemus, …).
Kanban column colour stays on Finder / Reminders and optional SP task tags.
This module is read-only matching for dry-run / future paint tools.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_HEX_RE = re.compile(r"^#?[0-9A-Fa-f]{6}$")
_RGB_RE = re.compile(
    r"^rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ColourFamily:
    """One semantic colour family with path prefixes relative to docs root."""

    id: str
    label: str
    primary: str
    path_prefixes: tuple[str, ...] = ()


@dataclass
class ProjectColourConfig:
    """Decoded ``superproductivity.project_colour_families`` settings."""

    docs_root: Path
    families: list[ColourFamily] = field(default_factory=list)
    overrides: dict[str, str] = field(default_factory=dict)
    skip_titles: set[str] = field(default_factory=lambda: {"Inbox"})


@dataclass(frozen=True)
class ColourAssignment:
    """Resolved colour for one Forge folder / SP project."""

    title: str
    path: Path | None
    family_id: str | None
    family_label: str | None
    primary: str | None
    matched_prefix: str | None
    source: str
    """How the family was chosen: override | prefix | none | skipped."""


def normalise_primary(value: str | None) -> str | None:
    """Return lowercase ``#rrggbb`` for hex or ``rgb(r,g,b)``, else None."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    rgb = _RGB_RE.match(text)
    if rgb:
        r, g, b = (int(rgb.group(i)) for i in range(1, 4))
        if max(r, g, b) > 255:
            return None
        return f"#{r:02x}{g:02x}{b:02x}"
    if _HEX_RE.match(text):
        hex_body = text[1:] if text.startswith("#") else text
        return f"#{hex_body.lower()}"
    return text.lower()


def _normalise_prefix(prefix: str) -> str:
    """Normalise a docs-relative prefix to use ``/`` and a trailing slash."""
    text = prefix.strip().replace("\\", "/")
    while "//" in text:
        text = text.replace("//", "/")
    text = text.lstrip("/")
    if text and not text.endswith("/"):
        text += "/"
    return text


def project_colour_config_from_mapping(
    value: dict[str, Any] | None,
    *,
    default_docs_root: Path | None = None,
) -> ProjectColourConfig:
    """Parse ``project_colour_families`` from a mapping."""
    root = default_docs_root or (Path.home() / "Documents")
    if not value:
        return ProjectColourConfig(docs_root=root.expanduser())
    if not isinstance(value, dict):
        raise ValueError("project_colour_families must be a mapping")

    docs_root_raw = value.get("docs_root")
    if docs_root_raw:
        root = Path(str(docs_root_raw)).expanduser()

    families_raw = value.get("families") or []
    if not isinstance(families_raw, list):
        raise ValueError("project_colour_families.families must be a list")

    families: list[ColourFamily] = []
    seen_ids: set[str] = set()
    for item in families_raw:
        if not isinstance(item, dict):
            raise ValueError("each colour family must be a mapping")
        family_id = str(item.get("id") or "").strip()
        if not family_id:
            raise ValueError("colour family missing id")
        if family_id in seen_ids:
            raise ValueError(f"duplicate colour family id: {family_id}")
        seen_ids.add(family_id)
        label = str(item.get("label") or family_id).strip()
        primary = normalise_primary(str(item.get("primary") or ""))
        if not primary or not primary.startswith("#"):
            raise ValueError(f"colour family {family_id!r} needs a hex primary")
        prefixes_raw = item.get("path_prefixes") or []
        if not isinstance(prefixes_raw, list):
            raise ValueError(f"colour family {family_id!r} path_prefixes must be a list")
        prefixes = tuple(_normalise_prefix(str(p)) for p in prefixes_raw if str(p).strip())
        families.append(
            ColourFamily(
                id=family_id,
                label=label,
                primary=primary,
                path_prefixes=prefixes,
            )
        )

    overrides_raw = value.get("overrides") or {}
    if not isinstance(overrides_raw, dict):
        raise ValueError("project_colour_families.overrides must be a mapping")
    overrides = {str(k): str(v) for k, v in overrides_raw.items()}

    skip_raw = value.get("skip_titles")
    if skip_raw is None:
        skip_titles = {"Inbox"}
    elif isinstance(skip_raw, list):
        skip_titles = {str(t) for t in skip_raw}
    else:
        raise ValueError("project_colour_families.skip_titles must be a list")

    return ProjectColourConfig(
        docs_root=root,
        families=families,
        overrides=overrides,
        skip_titles=skip_titles,
    )


def family_by_id(config: ProjectColourConfig) -> dict[str, ColourFamily]:
    """Index families by id."""
    return {family.id: family for family in config.families}


def relative_docs_path(path: Path, docs_root: Path) -> str | None:
    """Return a docs-relative path using ``/``, or None when outside the root."""
    try:
        rel = path.expanduser().resolve().relative_to(docs_root.expanduser().resolve())
    except (ValueError, OSError):
        try:
            rel = path.expanduser().relative_to(docs_root.expanduser())
        except ValueError:
            return None
    return rel.as_posix()


def match_path_prefix(
    rel_path: str,
    config: ProjectColourConfig,
) -> tuple[ColourFamily, str] | None:
    """Return the family with the longest matching path prefix, if any."""
    # Match against the folder path with a trailing slash so prefixes are exact.
    candidates = rel_path if rel_path.endswith("/") else rel_path + "/"
    best: tuple[ColourFamily, str] | None = None
    best_len = -1
    for family in config.families:
        for prefix in family.path_prefixes:
            if candidates.startswith(prefix) and len(prefix) > best_len:
                best = (family, prefix)
                best_len = len(prefix)
    return best


def assign_colour(
    *,
    title: str,
    path: Path | None,
    config: ProjectColourConfig,
) -> ColourAssignment:
    """Resolve the semantic colour for one project title and on-disk path."""
    if title in config.skip_titles:
        return ColourAssignment(
            title=title,
            path=path,
            family_id=None,
            family_label=None,
            primary=None,
            matched_prefix=None,
            source="skipped",
        )

    by_id = family_by_id(config)
    override_id = config.overrides.get(title)
    if override_id:
        family = by_id.get(override_id)
        if family is None:
            return ColourAssignment(
                title=title,
                path=path,
                family_id=override_id,
                family_label=None,
                primary=None,
                matched_prefix=None,
                source="override-missing",
            )
        return ColourAssignment(
            title=title,
            path=path,
            family_id=family.id,
            family_label=family.label,
            primary=family.primary,
            matched_prefix=None,
            source="override",
        )

    if path is None:
        return ColourAssignment(
            title=title,
            path=None,
            family_id=None,
            family_label=None,
            primary=None,
            matched_prefix=None,
            source="no-path",
        )

    rel = relative_docs_path(path, config.docs_root)
    if rel is None:
        return ColourAssignment(
            title=title,
            path=path,
            family_id=None,
            family_label=None,
            primary=None,
            matched_prefix=None,
            source="outside-docs-root",
        )

    matched = match_path_prefix(rel, config)
    if matched is None:
        return ColourAssignment(
            title=title,
            path=path,
            family_id=None,
            family_label=None,
            primary=None,
            matched_prefix=None,
            source="none",
        )

    family, prefix = matched
    return ColourAssignment(
        title=title,
        path=path,
        family_id=family.id,
        family_label=family.label,
        primary=family.primary,
        matched_prefix=prefix,
        source="prefix",
    )


def assignment_status(
    assignment: ColourAssignment,
    current_primary: str | None,
) -> str:
    """Classify dry-run row: skipped, unchanged, would-change, unresolved, …"""
    if assignment.source == "skipped":
        return "skipped"
    if assignment.source in {"none", "no-path", "outside-docs-root", "override-missing"}:
        return "unresolved"
    if assignment.primary is None:
        return "unresolved"
    current = normalise_primary(current_primary)
    proposed = normalise_primary(assignment.primary)
    if current == proposed:
        return "unchanged"
    return "would-change"
