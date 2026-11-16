# Forge relocation repair

Historical repair record, 2 October 2026. The November maintenance update below
distinguishes the current installation from that earlier verification.

Forge home is `/Users/s_a_b/SynologyDrive/Software/Forge`; the portfolio base is
`/Users/s_a_b/SynologyDrive`. The repair preserves existing files and uncommitted
changes. The installation manifest and overwritten files are backed up under
`~/.forge-relocation-backups/`, together with the previous installed app.

## Changes

- Recover GitHub history for `SimonAB/forge` through `97b09a0` (main), plus absent
  tracked files, including `.gitignore`, `.github`, `.cursor` and `.hermes`.
  Existing source files are not replaced with their upstream versions. Remote
  history cannot recover unpublished local commits or the former staging index.
- Restore recorded executable permissions on tracked scripts.
- Move configured project roots and SP portfolio-colour root from Documents to
  SynologyDrive. Omit the old Home root because no corresponding directory exists.
  Preserve SP project IDs and task data. Keep routine OmniFocus hooks disabled
  while Super Productivity is primary, as required by workspace policy.
- Discover the SynologyDrive home in CLI, app and capture, retaining legacy
  candidates. Honour `FORGE_HOME` / `FORGE_DIR`; daily shell helpers derive their
  default home from their own location. SP menu-tree reads the configured base.
- Use canonical sidecar fields before moves and metadata edits; an empty portable
  field clears stale native state. Save portable state before local paint and
  describe paint failure separately. Route archive meta edits through the nexus.
- Block competing sidecars on writes, migration and Refresh painting. Reject
  unsupported schemas, malformed fields and unknown IDs instead of dropping them.
  Invalid sidecars are reported during project discovery.
- Preserve Forge's existing Coding column in its previously missing sidecar.
  No project workflow transition or task change is made.

## Verification

- `swift test`: 214 tests passed, including missing-tag moves, empty canonical
  fields, metadata edits, conflicts, malformed sidecars and relocated discovery.
- `swift build`: app and CLI built successfully; application bundle assembled.
- Python root suite with `PYTHONPATH=scripts`: 58 tests passed.
- Portable tag suite: 10 tests, 5 passed and 5 skipped because native Linux/xattr
  APIs are unavailable in this macOS Python. Native Linux projection remains
  unverified on Linux; portable mutation tests use injected native I/O.
- Python compilation, changed shell syntax and `git diff --check` passed.
- The repaired CLI read 50 live projects under SynologyDrive before applying
  source changes. Existing sidecars were present for 49; Forge's missing sidecar
  is bootstrapped from its existing native Coding tag.

The installed CLI loads the repaired build immediately. An already-running
Forge process must be reopened to load the new executable. NAS propagation,
two-machine conflict handling and recovery of arbitrary lost Finder metadata
remain separate verification work. Portable project IDs and lifecycle dates
remain the next schema proposal in [synology-portability-plan.md](synology-portability-plan.md).

## Maintenance update — 16 November 2026

- Move the Python runtime to `~/.local/share/forge/venv`, bootstrapped from the
  local Miniforge interpreter. Keep the transferred `.venv` files untouched.
- Preserve the old SwiftPM cache and rebuild in a fresh `~/.forge-build`.
- Build and install the repaired Forge.app; preserve the previous installation
  under `~/.forge-install-backups/` and reopen the app.
- Read SP 20 planned dates and actual deadlines separately. The installed
  dashboard and column-mirror helper were checked against live SP.
- Disable the stale Reminders project-list integration locally. The independent
  Inbox capture mechanism remains available while SP is enabled.
- Preserve unrelated generated/state files; archive Synology conflict copies
  under `~/.forge-cleanup-backups/` rather than deleting them.

The two missing SP project mappings and other unmatched folder mappings need
separate portfolio decisions. No task merge or project deletion was inferred.
See [BUILD.md](../BUILD.md) for repeatable runtime and build instructions.
