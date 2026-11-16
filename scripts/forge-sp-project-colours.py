#!/usr/bin/env python3
"""Semantic Super Productivity project colours from path-prefix families.

Reads ``superproductivity.project_colour_families`` in ``config.yaml``, joins
``forge board --json`` paths to SP project titles, and reports proposed
``theme.primary`` values. Local REST cannot PATCH themes; ``--apply`` writes
``SUP_OPS`` IndexedDB ``state_cache`` via CDP (same class of tool as
``forge-sp-menu-tree.py``), then reloads the app.

Usage::

    python3 scripts/forge-sp-project-colours.py --forge-home . --dry-run
    python3 scripts/forge-sp-project-colours.py --forge-home . --dry-run --json
    python3 scripts/forge-sp-project-colours.py --forge-home . --apply
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from forge_tasks_world.sp_cdp import SP_BIN, ensure_cdp  # noqa: E402
from forge_tasks_world.sp_project_colours import (  # noqa: E402
    ColourAssignment,
    ProjectColourConfig,
    assign_colour,
    assignment_status,
    normalise_primary,
    project_colour_config_from_mapping,
)
from forge_tasks_world.superproductivity import (  # noqa: E402
    SuperProductivityError,
    _yaml_mapping,
    config_from_file,
)


def _forge_home(arg: str | None) -> Path:
    """Resolve Forge home from ``--forge-home`` or the script's parent."""
    if arg:
        return Path(arg).expanduser().resolve()
    return SCRIPT_DIR.parent


def _load_colour_config(forge_home: Path) -> ProjectColourConfig:
    """Load ``project_colour_families`` from ``config.yaml``."""
    path = forge_home / "config.yaml"
    if not path.exists():
        raise SystemExit(f"missing config: {path}")
    root = _yaml_mapping(path.read_text(encoding="utf-8"))
    sp = root.get("superproductivity") or {}
    if not isinstance(sp, dict):
        raise SystemExit("superproductivity must be a mapping")
    families = sp.get("project_colour_families")
    if families is None:
        raise SystemExit(
            "config.yaml has no superproductivity.project_colour_families; "
            "add families before running this dry-run."
        )
    try:
        return project_colour_config_from_mapping(families)
    except ValueError as exc:
        raise SystemExit(f"invalid project_colour_families: {exc}") from exc


def _board_projects(forge_home: Path) -> list[dict[str, Any]]:
    """Return project dicts from ``forge board --json``."""
    try:
        raw = subprocess.check_output(
            ["forge", "board", "--json"],
            cwd=str(forge_home),
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"forge board --json failed: {exc}") from exc
    try:
        board = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"forge board --json was not JSON: {exc}") from exc
    return list(board.get("projects") or [])


def _sp_projects(forge_home: Path) -> list[dict[str, Any]]:
    """List Super Productivity projects via the Forge SP adapter."""
    try:
        raw = subprocess.check_output(
            [
                sys.executable,
                str(SCRIPT_DIR / "forge-superproductivity.py"),
                "--forge-home",
                str(forge_home),
                "--json",
                "list",
            ],
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"SP list failed: {exc}") from exc
    return json.loads(raw)


def _row(
    *,
    title: str,
    path: Path | None,
    assignment: ColourAssignment,
    current_primary: str | None,
    on_board: bool,
    sp_id: str | None,
) -> dict[str, Any]:
    """Build one dry-run result row."""
    status = assignment_status(assignment, current_primary)
    return {
        "title": title,
        "path": str(path) if path else None,
        "on_board": on_board,
        "sp_id": sp_id,
        "status": status,
        "source": assignment.source,
        "family_id": assignment.family_id,
        "family_label": assignment.family_label,
        "matched_prefix": assignment.matched_prefix,
        "current_primary": normalise_primary(current_primary),
        "proposed_primary": assignment.primary,
    }


def build_report(forge_home: Path) -> dict[str, Any]:
    """Join board paths, SP themes, and colour families into a dry-run report."""
    colour_cfg = _load_colour_config(forge_home)
    sp_cfg = config_from_file(forge_home / "config.yaml")
    if not sp_cfg.enabled:
        raise SystemExit("superproductivity.enabled is false")

    board = _board_projects(forge_home)
    board_by_name = {
        str(p["name"]): Path(p["path"])
        for p in board
        if p.get("name") and p.get("path")
    }

    sp_projects = _sp_projects(forge_home)
    sp_by_title = {
        str(p["title"]): p
        for p in sp_projects
        if p.get("title")
    }

    rows: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    # Board projects first (authoritative paths).
    for name, path in sorted(board_by_name.items(), key=lambda item: item[0].lower()):
        seen_titles.add(name)
        sp = sp_by_title.get(name)
        theme = (sp or {}).get("theme") or {}
        assignment = assign_colour(title=name, path=path, config=colour_cfg)
        rows.append(
            _row(
                title=name,
                path=path,
                assignment=assignment,
                current_primary=theme.get("primary"),
                on_board=True,
                sp_id=(sp or {}).get("id"),
            )
        )

    # Mapped config titles not currently on the board (still have SP ids).
    for name, sp_id in sorted((sp_cfg.project_ids or {}).items()):
        if name in seen_titles:
            continue
        seen_titles.add(name)
        sp = sp_by_title.get(name)
        theme = (sp or {}).get("theme") or {}
        assignment = assign_colour(title=name, path=None, config=colour_cfg)
        # Prefer override-only when path unknown.
        rows.append(
            _row(
                title=name,
                path=None,
                assignment=assignment,
                current_primary=theme.get("primary"),
                on_board=False,
                sp_id=sp_id if sp is None else (sp or {}).get("id") or sp_id,
            )
        )

    # Inbox and other SP-only titles of interest.
    for title, sp in sorted(sp_by_title.items(), key=lambda item: item[0].lower()):
        if title in seen_titles:
            continue
        if title not in colour_cfg.skip_titles:
            continue
        seen_titles.add(title)
        theme = sp.get("theme") or {}
        assignment = assign_colour(title=title, path=None, config=colour_cfg)
        rows.append(
            _row(
                title=title,
                path=None,
                assignment=assignment,
                current_primary=theme.get("primary"),
                on_board=False,
                sp_id=sp.get("id"),
            )
        )

    counts = Counter(row["status"] for row in rows)
    by_family = Counter(
        row["family_id"] or "(none)"
        for row in rows
        if row["status"] != "skipped"
    )

    return {
        "dry_run": True,
        "docs_root": str(colour_cfg.docs_root),
        "family_count": len(colour_cfg.families),
        "rows": rows,
        "counts": dict(sorted(counts.items())),
        "by_family": dict(sorted(by_family.items(), key=lambda item: (-item[1], item[0]))),
    }


def paint_updates(report: dict[str, Any]) -> list[dict[str, str]]:
    """Return ``{id, title, primary}`` rows that ``--apply`` should write."""
    updates: list[dict[str, str]] = []
    for row in report["rows"]:
        if row.get("status") != "would-change":
            continue
        sp_id = row.get("sp_id")
        primary = row.get("proposed_primary")
        if not sp_id or not primary:
            continue
        updates.append(
            {
                "id": str(sp_id),
                "title": str(row["title"]),
                "primary": str(primary),
            }
        )
    return updates


def apply_via_indexeddb(
    updates: list[dict[str, str]],
    *,
    sp_bin: str = SP_BIN,
) -> dict[str, Any]:
    """Set ``theme.primary`` on SP projects in ``SUP_OPS`` state_cache via CDP."""
    try:
        import websocket
    except ImportError as exc:
        raise SystemExit(
            "websocket-client required. Example:\n"
            "  python3 -m venv .venv && "
            ".venv/bin/python -m pip install -r scripts/requirements.txt\n"
            "  .venv/bin/python scripts/forge-sp-project-colours.py --forge-home . --apply"
        ) from exc

    if not updates:
        return {"ok": True, "updated": 0, "missing": [], "titles": []}

    ws_url = ensure_cdp(sp_bin=sp_bin)
    ws = websocket.create_connection(ws_url, timeout=60, suppress_origin=True)
    n = 0

    def call(method: str, params: dict | None = None) -> dict:
        nonlocal n
        n += 1
        msg_id = n
        ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
        while True:
            data = json.loads(ws.recv())
            if data.get("id") == msg_id:
                return data

    call("Runtime.enable")
    call(
        "Runtime.evaluate",
        {
            "expression": """(async () => {
              for (let i = 0; i < 40; i++) {
                if (document.querySelector('app-root') && document.body.innerText.length > 50)
                  return true;
                await new Promise((r) => setTimeout(r, 250));
              }
              return false;
            })()""",
            "awaitPromise": True,
            "returnByValue": True,
        },
    )
    call(
        "Runtime.evaluate",
        {
            "expression": "window.__FORGE_COLOURS__ = " + json.dumps(updates),
            "returnByValue": True,
        },
    )
    write = call(
        "Runtime.evaluate",
        {
            "expression": """(async () => {
              const updates = window.__FORGE_COLOURS__ || [];
              const db = await new Promise((res, rej) => {
                const r = indexedDB.open('SUP_OPS');
                r.onsuccess = () => res(r.result);
                r.onerror = () => rej(r.error);
              });
              const tx = db.transaction('state_cache', 'readwrite');
              const store = tx.objectStore('state_cache');
              const current = await new Promise((res, rej) => {
                const r = store.get('current');
                r.onsuccess = () => res(r.result);
                r.onerror = () => rej(r.error);
              });
              if (!current || !current.state) throw new Error('no current state');
              const projectState = current.state.project;
              if (!projectState || !projectState.entities) {
                throw new Error('no project.entities in state_cache');
              }
              const missing = [];
              const titles = [];
              for (const item of updates) {
                const ent = projectState.entities[item.id];
                if (!ent) {
                  missing.push(item.id);
                  continue;
                }
                ent.theme = ent.theme || {};
                ent.theme.primary = item.primary;
                titles.push(item.title);
              }
              await new Promise((res, rej) => {
                const r = store.put(current);
                r.onsuccess = () => res();
                r.onerror = () => rej(r.error);
              });
              await new Promise((res, rej) => {
                tx.oncomplete = () => res();
                tx.onerror = () => rej(tx.error);
              });
              db.close();
              return {
                ok: true,
                updated: titles.length,
                missing,
                titles: titles.slice(0, 40),
              };
            })()""",
            "returnByValue": True,
            "awaitPromise": True,
        },
    )
    if write.get("result", {}).get("exceptionDetails"):
        ws.close()
        raise SystemExit(write["result"]["exceptionDetails"])
    result = write.get("result", {}).get("result", {})
    value = result.get("value") if isinstance(result, dict) and "value" in result else result
    call("Page.enable")
    call("Page.reload", {})
    ws.close()
    return value if isinstance(value, dict) else {"ok": True, "raw": value}


def _print_text(report: dict[str, Any], *, heading: str = "dry-run") -> None:
    """Print a compact human-readable table."""
    rows: list[dict[str, Any]] = report["rows"]
    print(
        f"SP project colours ({heading}) — {len(rows)} row(s), "
        f"docs_root={report['docs_root']}"
    )
    print("Counts:", ", ".join(f"{k}={v}" for k, v in report["counts"].items()) or "(none)")
    print("By family:")
    for family_id, count in report["by_family"].items():
        print(f"  {family_id}: {count}")
    print()
    header = (
        f"{'status':<12} {'family':<16} {'title':<42} "
        f"{'current':<10} {'proposed':<10} prefix"
    )
    print(header)
    print("-" * len(header))
    for row in rows:
        family = row.get("family_id") or "—"
        title = row["title"]
        if len(title) > 40:
            title = title[:39] + "…"
        current = row.get("current_primary") or "—"
        proposed = row.get("proposed_primary") or "—"
        prefix = row.get("matched_prefix") or row.get("source") or ""
        board_mark = "" if row.get("on_board") else " [off-board]"
        print(
            f"{row['status']:<12} {family:<16} {title:<42} "
            f"{current:<10} {proposed:<10} {prefix}{board_mark}"
        )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Semantic SP project colours from path-prefix families."
    )
    parser.add_argument(
        "--forge-home",
        default=None,
        help="Forge home containing config.yaml (default: repo root).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report proposed colours only (default when --apply is omitted).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write theme.primary via CDP IndexedDB and reload SP.",
    )
    parser.add_argument(
        "--sp-bin",
        default=SP_BIN,
        help="Super Productivity binary path",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report.")
    parser.add_argument(
        "--changes-only",
        action="store_true",
        help="In text mode, list only would-change and unresolved rows.",
    )
    args = parser.parse_args(argv)

    if args.apply and args.dry_run:
        print("Choose either --dry-run or --apply, not both.", file=sys.stderr)
        return 2

    forge_home = _forge_home(args.forge_home)
    try:
        report = build_report(forge_home)
    except SuperProductivityError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    display = report
    if args.changes_only and not args.apply:
        display = {
            **report,
            "rows": [
                row
                for row in report["rows"]
                if row["status"] in {"would-change", "unresolved"}
            ],
        }

    if not args.apply:
        if args.json:
            print(json.dumps(display, indent=2, sort_keys=True))
        else:
            _print_text(display)
        return 0

    updates = paint_updates(report)
    skipped_unresolved = sum(1 for row in report["rows"] if row["status"] == "unresolved")
    if not args.json:
        _print_text(
            {
                **report,
                "rows": [row for row in report["rows"] if row["status"] == "would-change"],
            },
            heading="apply plan",
        )
        print(f"\nPainting {len(updates)} project(s); unresolved left alone: {skipped_unresolved}")

    applied = apply_via_indexeddb(updates, sp_bin=args.sp_bin)
    out = {
        "dry_run": False,
        "planned": len(updates),
        "unresolved": skipped_unresolved,
        "applied": applied,
    }
    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
    else:
        print(json.dumps(out, indent=2, sort_keys=True))
        print(
            "Applied. Quit Super Productivity and reopen normally "
            "(without --remote-debugging-port) for daily use."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
