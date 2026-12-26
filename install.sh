#!/usr/bin/env bash
# Builds See by Ear and adds it to the applications menu.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dest="$HOME/.local/share/see-by-ear"
apps="$HOME/.local/share/applications"
mkdir -p "$dest" "$apps"
echo "Building See by Ear. This can take a minute the first time."
nix --extra-experimental-features "nix-command flakes" build "path:$here" -o "$dest/app"
sed "s|^Exec=.*|Exec=$dest/app/bin/see-by-ear|" "$here/see-by-ear.desktop" > "$apps/see-by-ear.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps" 2>/dev/null || true
echo "See by Ear is installed. Find it in your applications menu under Games."
