# Forge as nexus

Forge is the **project kanban nexus**: one column (and meta/assignee tags) per
project folder. Portable state travels with the folder; each OS paints native
attributes locally. OmniFocus and Super Productivity are **subordinate** joins,
not competing boards of record.

## Authority

| Layer | Role |
|-------|------|
| `<project>/.forge/kanban.toml` | Portable canonical column + meta + assignees (git / Dropbox / LocalSend) |
| Finder tags (macOS) | Local projection |
| `user.xdg.tags` (Linux) | Local projection (same tag strings as `config.yaml`) |
| OmniFocus | macOS column mirror on linked tasks (`sync_on_move` / Refresh pull) |
| Super Productivity | Sole task store when enabled; optional Finder-style column tag mirror |

## Sidecar schema (v2)

```toml
schema = 2
column = "coding"
meta = ["urgent"]
assignees = ["alice"]
updated_at = "2026-09-06T10:00:00Z"
source = "forge-move"
```

`source` is one of: `forge-move`, `project-tag`, `fs-import`, `of-refresh`, `migrate`, `fs-sync`.

Schema 2 is the sole portable authority. Its ASCII IDs are resolved through
`board.columns[].id` and `board.meta_tags[].id` in `config.yaml`; Finder and
`user.xdg.tags` retain the configured emoji display tags as replaceable local
paint. Schema-1 sidecars remain readable for compatibility, but must be fully
resolvable before they are upgraded: unknown display values are reported rather
than discarded. `workflow_tag` is schema-1-only and is never written in schema 2.

## Write path

`forge move` and board drag go through **KanbanNexus**: when `nexus.sidecar_enabled`
is true, Forge writes the sidecar before local tag paint, then runs OF / Reminders /
optional SP column mirror hooks.

## After sharing folders

Dropbox, git, and LocalSend do **not** translate Finder tags ↔ Linux xattrs.
After sync settles:

```bash
forge fs doctor          # sidecar ↔ tags drift
forge fs sync --apply    # paint local tags from sidecar (default)
forge fs sync --prefer finder --apply   # promote local tags into sidecar
forge fs migrate         # bootstrap sidecars from current tags (dry-run default)
```

Do not use timestamps as a conflict resolver. If Drive/Dropbox produces a
conflicted sidecar copy or portable values disagree, retain both files and make
an explicit state decision before applying a repair.

`forge tags scrub` is a dry-run allowlist audit. It reports the path, tag, and
reason for each removable local tag; `--apply` is an explicit destructive
follow-up and never rewrites the portable TOML.

## File-level pipeline cues

For ordinary files (never project directories or `.forge` state), use filename
tokens immediately before the extension: `--sent`, `--merged`, `--downloaded`,
and `--obsolete`. These cues are independent of the project kanban and do not
enter `kanban.toml`.

## Refresh order (when sidecar sync on refresh is on)

1. Sidecar → local tags (`forge fs` paint)
2. OmniFocus → Finder (existing)
3. Reminders (existing; skips folders OF already updated)

## Dual OS

- **macOS:** Forge.app + CLI; Finder tags; optional OF / Reminders.
- **Omarchy / Linux:** CLI (`forge board`, `forge move`, `forge fs`, dashboard script);
  `user.xdg.tags`; SP via local REST. No OmniFocus/Reminders.

Enable in `config.yaml`:

```yaml
nexus:
  sidecar_enabled: true
  prefer_sidecar: true
  sync_sidecar_on_refresh: true
  sp_column_mirror: false
```

## Task backends

With `superproductivity.enabled`, **Super Productivity is the sole task store**
(inbox, dues, capture, briefs). Forge stays the **kanban nexus**. Map folder
names to SP project ids in `config.yaml`. Local REST cannot create projects
(`POST /projects` → 404); create them in the app or via Plugin API
`addProject` (see [superproductivity.md](superproductivity.md) and
`scripts/sp-plugins/`). Optional `nexus.sp_column_mirror` paints Finder-style
column tags onto SP tasks on `forge move` / board drag. Morning review can drain
Apple Reminders **Inbox** into SP via `scripts/reminders-capture-drain.sh`
(independent of the project-list `forge reminders` bridge).

Forge.app **Open TASKS** (board tick icon / context menu) opens the preferred
task manager and, for SP, focuses the mapped project
([app.md](app.md), [superproductivity.md](superproductivity.md)).

Legacy `TASKS.toml` / `.forge/tasks.db` remain on disk when SP is enabled but are
not authoritative. OmniFocus task import skips mapped SP projects. Full cutover
notes and planned retirement of the TOML path: [superproductivity.md](superproductivity.md).

## Visual board

macOS keeps Forge.app. On Linux use `forge board` / `python3 scripts/forge-dashboard.py`.
Do not treat SP’s task kanban as the portfolio board of record.
