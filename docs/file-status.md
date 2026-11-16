# File-level status tokens

Use `scripts/forge-file-status.py` for portable status cues on ordinary files.
It never reads or writes project kanban state.

For the one-off legacy-tag migration, review the complete dry-run first:

```bash
python3 scripts/forge-file-status-migrate.py --config config.yaml --json
```

The configured `file_status` dictionary is an explicit allowlist. It scans the
configured project roots, skips `.forge`, reports filename collisions, and does
not rename anything unless `--apply` is supplied.

```bash
python3 scripts/forge-file-status.py add report.pdf sent merged
python3 scripts/forge-file-status.py remove report--sent--merged.pdf sent
python3 scripts/forge-file-status.py list report--merged.pdf
```

Tokens are distinct, lowercase, and canonically ordered immediately before the
final extension: `--urgent`, `--sent`, `--merged`, `--downloaded`, `--obsolete`,
and `--completed`. Extensionless files use the same suffix at the basename end.
Directories and paths under
`.forge` are refused.

Only recognised trailing tokens are interpreted: `report--draft--sent.pdf`
retains `--draft` as part of its name when `sent` is removed. Moves remain in the
same directory, preserve file metadata and fail if the destination exists.
Symlinks and `.forge` state are refused. Saved migration previews are validated
before any changes are applied; source changes or collisions require a new
preview. Applying these tools is separate from updating the repository.
