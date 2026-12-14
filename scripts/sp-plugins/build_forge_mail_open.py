#!/usr/bin/env python3
"""Build the Forge mail-open Super Productivity plugin zip."""

from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

PLUGIN_DIR = Path(__file__).resolve().parent / "forge-mail-open"
ZIP_PATH = Path(__file__).resolve().parent / "forge-mail-open.zip"
ICON_SRC = Path(__file__).resolve().parent / "forge-bulk-projects" / "icon.svg"
PLUGIN_VERSION = "2.1.1"


def write_plugin() -> Path:
    """Write manifest/icon if needed, zip on-disk sources; return the zip path."""
    PLUGIN_DIR.mkdir(parents=True, exist_ok=True)
    plugin_js = PLUGIN_DIR / "plugin.js"
    if not plugin_js.is_file():
        raise FileNotFoundError(f"missing plugin source: {plugin_js}")

    manifest = {
        "id": "forge-mail-open",
        "name": "Forge Mail Open",
        "version": PLUGIN_VERSION,
        "manifestVersion": 1,
        "minSupVersion": "18.0.0",
        "description": (
            "Permanent Links & Files “Open in Mail” icon on mail-linked tasks "
            "(mid: LINK, no browser), plus header button that opens Apple Mail "
            "by Message-Id (Node)."
        ),
        "author": "Forge",
        "icon": "icon.svg",
        "permissions": [
            "getSelectedTask",
            "getTasks",
            "updateTask",
            "showSnack",
            "registerHeaderButton",
            "nodeExecution",
        ],
        "hooks": ["taskUpdate", "currentTaskChange"],
    }
    (PLUGIN_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    if ICON_SRC.is_file():
        shutil.copy2(ICON_SRC, PLUGIN_DIR / "icon.svg")
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(PLUGIN_DIR / "manifest.json", "manifest.json")
        archive.write(plugin_js, "plugin.js")
        icon = PLUGIN_DIR / "icon.svg"
        if icon.is_file():
            archive.write(icon, "icon.svg")
    return ZIP_PATH


def main() -> int:
    """Build the plugin zip and print its path."""
    path = write_plugin()
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
