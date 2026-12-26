#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# See by Ear for Linux: install it for your user, with a menu entry under Games.
# No root needed. Daily Updater runs this from its copy of the source after
# every update.
#
#   bash scripts/build-linux.sh
#
# With Nix (Sona, NixOS) it builds the game with Nix (install.sh). Without
# Nix it sets up Python and the natural voices in ~/.local/share/see-by-ear,
# and starts the game from this folder with the see-by-ear starter.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
if command -v nix >/dev/null 2>&1 && [ -z "${SEE_BY_EAR_NO_NIX:-}" ]; then
  exec bash "$HERE/install.sh"
fi
bash "$HERE/see-by-ear" --setup
apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
mkdir -p "$apps" "$HOME/.local/bin"
sed "s|^Exec=.*|Exec=$HERE/see-by-ear|" "$HERE/see-by-ear.desktop" > "$apps/see-by-ear.desktop"
ln -sfn "$HERE/see-by-ear" "$HOME/.local/bin/see-by-ear"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps" 2>/dev/null || true
echo "See by Ear is installed. Find it in your applications menu under Games."
