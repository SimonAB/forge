#!/usr/bin/env bash
# Install Forge Mid Open — maps SP-allowlisted mid: links to Apple Mail.
set -euo pipefail

forge_source="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
app_dir="${HOME}/Applications"
app_path="${app_dir}/Forge Mid Open.app"
src_script="${forge_source}/scripts/ForgeMidOpen/open-location.applescript"

mkdir -p "${app_dir}"
rm -rf "${app_path}"
osacompile -o "${app_path}" "${src_script}"

plutil -replace CFBundleIdentifier -string "uk.ac.glasgow.forge.mid-open" "${app_path}/Contents/Info.plist"
plutil -replace CFBundleName -string "Forge Mid Open" "${app_path}/Contents/Info.plist"
plutil -replace CFBundleDisplayName -string "Forge Mid Open" "${app_path}/Contents/Info.plist"
plutil -replace LSUIElement -bool true "${app_path}/Contents/Info.plist"
plutil -replace CFBundleURLTypes -json '[
  {
    "CFBundleURLName": "RFC 2392 Message-ID",
    "CFBundleURLSchemes": ["mid"]
  }
]' "${app_path}/Contents/Info.plist"

# Register with Launch Services so mid: reaches this applet.
lsregister="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
"${lsregister}" -f "${app_path}"

echo "Installed: ${app_path}"
echo "mid: links in Super Productivity notes now open Apple Mail directly."
