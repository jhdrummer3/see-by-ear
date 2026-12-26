#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# See by Ear: the Linux installer. Download SeeByEar-Linux-Installer.sh from
# the release page on GitHub, then run:
#
#   bash SeeByEar-Linux-Installer.sh
#
# It downloads the newest Linux download (SeeByEar-Linux.tar.gz), puts it in
# ~/.local/share/see-by-ear/program, and installs See by Ear for you with a
# menu entry under Games (scripts/build-linux.sh). No root needed. Run it
# again at any time to update.
set -euo pipefail
REPO=jhdrummer3/see-by-ear
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
DEST=$DATA/see-by-ear/program
case "$(uname -s)" in Linux) ;; *) echo "This installer is for Linux. Windows has SeeByEar-Setup.exe on the same page."; exit 1 ;; esac
for c in curl tar; do command -v $c >/dev/null || { echo "Please install $c first."; exit 1; }; done
work=$(mktemp -d "${TMPDIR:-/tmp}/see-by-ear-install.XXXXXX")
trap 'rm -rf "$work"' EXIT
echo "Downloading See by Ear."
curl -fsSL --retry 3 -o "$work/see-by-ear.tar.gz" "https://github.com/$REPO/releases/latest/download/SeeByEar-Linux.tar.gz"
tar xzf "$work/see-by-ear.tar.gz" -C "$work"
[ -f "$work/see-by-ear/scripts/build-linux.sh" ] || { echo "The download looks wrong. Please try again later."; exit 1; }
mkdir -p "$DATA/see-by-ear"
rm -rf "$DEST"
mv "$work/see-by-ear" "$DEST"
echo "Installing See by Ear. The first time can take a few minutes."
bash "$DEST/scripts/build-linux.sh"
