#!/usr/bin/env bash
# Create the per-machine runtime outside the synchronised source tree.
set -euo pipefail
forge_source="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
forge_runtime="$HOME/.local/share/forge/venv"
if [[ -n "${FORGE_BOOTSTRAP_PYTHON:-}" ]]; then
  forge_bootstrap="$FORGE_BOOTSTRAP_PYTHON"
elif [[ -x /opt/homebrew/Caskroom/miniforge/base/bin/python ]]; then
  forge_bootstrap=/opt/homebrew/Caskroom/miniforge/base/bin/python
else
  forge_bootstrap="$(command -v python3)"
fi
if [[ ! -x "$forge_runtime/bin/python" ]]; then
  "$forge_bootstrap" -m venv --copies "$forge_runtime"
fi
"$forge_runtime/bin/python" -m pip install -r "$forge_source/scripts/requirements.txt"
"$forge_runtime/bin/python" -c 'import yaml, websocket; print("Forge Python runtime is ready.")'
