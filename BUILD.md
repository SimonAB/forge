# Building Forge

## If the build seems to stall

A full `swift build` builds the **forge** CLI, which depends on **swift-argument-parser**. That package compiles and can run plugins (`GenerateManual`, `GenerateDoccReference`), which sometimes **stall or run slowly**, especially in Xcode.

**Workarounds:**

- **Build only the apps** (fast, no plugins):
  ```bash
  swift build --target forge-board --target forge-menubar
  ```
  Use this when you’re working on the board or menubar UI. The **forge** CLI won’t be built.

- **Build from Terminal** instead of Xcode; plugin execution is often more reliable there.

- **Full build:** run `swift build` and wait; the first run can take a minute or two while the argument-parser plugins compile and run.

The **build.sh** script performs one full build for the CLI, menubar and board apps.

Developer flags: `zsh build.sh --no-clean` (skip `swift package clean`) and
`zsh build.sh --no-launch-agent` (skip login agent install).

To compile and verify the binaries without replacing Forge.app or loading a
Launch Agent:

```bash
zsh build.sh --no-clean --no-install
```

The script passes `--scratch-path` to every SwiftPM operation. Build products
live under `~/.forge-build`; `FORGE_BUILD_DIR` can select another local cache.
An existing `.build` directory or symlink is left untouched. Failed cleaning
stops the script before compilation.

## Targets

| Target         | Description                    |
|----------------|--------------------------------|
| `forge`        | CLI (board, next, sync, etc.)  |
| `forge-menubar`| Menu bar app (quick capture, sync) |
| `forge-board`  | Standalone board app (Dock, window) |

## Run after building

```bash
# Board app (standalone)
~/.forge-build/debug/forge-board

# Menubar app
~/.forge-build/debug/forge-menubar

# CLI
~/.forge-build/debug/forge board
```

## Tests

```bash
swift test
```

Installer helpers live in **ForgeCore** so the suite does not link Sparkle.
CI runs `swift build`, `swift test`, and `python3 -m py_compile scripts/forge-brief.py`
on pull requests and pushes to `main` (see `.github/workflows/ci.yml`).

## Per-machine Python runtime

Run `bash scripts/setup-python.sh` before using the SP helpers. The CLI and app
prefer `~/.local/share/forge/venv`, outside Synology. Setup uses Miniforge when
available on macOS. Do not transfer virtual environments between machines.

If SwiftPM reports an artifact under an old `.build` path after a move, preserve
the old cache and rebuild with a fresh local scratch directory. For example:

```sh
FORGE_BUILD_DIR="$HOME/.forge-build-fresh" zsh build.sh --no-clean --no-install
swift test --scratch-path "$HOME/.forge-build-fresh"
```

Successful GitHub CI applies to committed source only. Verify unpublished local
changes before installing a rebuilt app.
