# Synology Drive portability plan

Reviewed 16 November 2026. Relocation and canonical-state safeguards are implemented; see [relocation-repair-report.md](relocation-repair-report.md). Remaining migration proposals require review.

## Confirmed locations and transfer gaps

Workspace root: `/Users/s_a_b/SynologyDrive`.
Forge home: `/Users/s_a_b/SynologyDrive/Software/Forge`.
Top-level portfolios include Work, Sanctum, Software, OnchoMIRS, VectorGrid and etc.

The initial relocated copy lacked `.git`, tracked hidden files and the earlier
plan. GitHub history and absent tracked files have been recovered while preserving
existing source changes. Unpublished commits and the former staging index cannot
be recovered from GitHub; seek an original backup if these are needed. Check hidden `.forge` state independently: project sidecars were
observed under Work and Sanctum, but that does not prove NAS propagation.

## Durable architecture

Follow [nexus.md](nexus.md): `.forge/kanban.toml` is the portable authority for
columns, meta and assignees. Native tags, labels and colours are replaceable
local projections. Shared semantic IDs and palettes travel as ordinary files;
machine roots, credentials and caches remain local. Follow
[file-status.md](file-status.md) for ordinary-file filename tokens. Do not repeat
the bulk rename migration without evidence of remaining unmigrated files.

Super Productivity remains the task store. Verify its backup and sync separately
from the project-folder transfer. Inventory essential Finder comments, custom
tags, icons, aliases and bookmarks before choosing explicit portable formats;
missing attributes require a surviving source or backup to recover.

## Implementation sequence

1. Recover and compare the repository and unfinished changes. Produce a
   read-only manifest of roots, sidecar contents and schemas, duplicate names,
   missing state and conflicts. Compare an independently received NAS or
   second-machine copy, including hidden files and sync exclusions.
2. Complete canonical-state safety in `KanbanNexus.swift`,
   `WorkspaceScanner.swift`, `KanbanFsSync.swift`, `KanbanSidecarStore.swift`,
   `scripts/linux/forge` and `scripts/linux/forge_sidecar.py`. Moves must preserve
   sidecar meta and assignees when native tags are absent. Empty canonical fields
   must clear stale local classifications. Reject conflicts, invalid IDs and
   unsupported schemas on every write and paint path. Report canonical-save
   success separately from projection failure; permit board reads without xattrs.
3. Replace old location assumptions through explicit local root bindings in
   `Config.swift`, `ForgePaths.swift`, CLI/app/capture config discovery and
   `scripts/morning-review-pull.sh`. `config.yaml` now points at the verified SynologyDrive roots.
   Propose exact existing-root mappings under SynologyDrive; do not invent a Home
   root. Use logical portfolio aliases in `scripts/forge-sp-menu-tree.py`,
   `scripts/forge-sp-project-colours.py` and
   `scripts/forge_tasks_world/sp_project_colours.py` instead of one Documents prefix.
4. Design a versioned project identity and portable lifecycle-date migration.
   `ShippedArchiveStore.swift` currently keys local ship dates by folder name.
   Renames and duplicate names must retain distinct joins and lifecycle dates.
   Keep machine-specific paths out of shared sidecars; review SP mapping/link
   changes through an exact migration manifest.
5. Test a disposable project transfer with native metadata stripped, then a
   move, repeated reconciliation and concurrent edits on two machines. Atomic
   local replacement does not solve cloud concurrency: retain conflict copies
   and require explicit resolution. Begin with one writer per project.
6. Review `forge fs doctor` and dry-run `forge fs sync` before approving local
   paint. Preserve rollback copies, verify board equivalence before/after paint,
   and test recovery from backups separately from synchronisation.

## Verification

Extend `Tests/ForgeCoreTests/KanbanNexusTests.swift`,
`WorkspaceScannerTests.swift` and `Tests/linux/test_forge_tags.py` with missing
native tags, empty fields, malformed/unsupported sidecars, invalid IDs,
conflicts and failed paint. Run:

```sh
swift test --filter 'KanbanNexusTests|WorkspaceScannerTests'
PYTHONPATH=scripts ~/.local/share/forge/venv/bin/python -m unittest discover -s Tests/linux
```

Use temporary roots at unrelated paths; include a rename and duplicate folder
names. Assert equivalent logical boards and portfolio classification, distinct
joins and retained lifecycle dates. Conflicts must block mutations on CLI and
Refresh alike. Painting must be idempotent and preserve unrelated native tags.

## Remaining migration boundary

Canonical-state safeguards, relocated discovery and machine-local runtime/build
repairs are implemented and locally tested. The remaining proposals are the
portable project identity/lifecycle migration and independent two-machine
transfer/conflict trials. These have not been applied to the live portfolio.
Do not infer verified NAS propagation from a successful local test.
