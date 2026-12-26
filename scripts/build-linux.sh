#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# See by Ear for Linux: install it for your user, with a menu entry under Games.
# Daily Updater runs this from its copy of the source after every update.
#
#   bash scripts/build-linux.sh
#
# Works on the main Linux families: NixOS and Sona (and any Linux with Nix),
# Arch, Debian and Ubuntu, and Fedora. With Nix it builds the game with Nix
# (install.sh). Otherwise it installs what the game needs from the system's
# own packages (pacman, apt or dnf), asking for your password with sudo only
# when something is missing, then sets up Python and the natural voices in
# ~/.local/share/see-by-ear and starts the game from this folder.
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
if command -v nix >/dev/null 2>&1 && [ -z "${SEE_BY_EAR_NO_NIX:-}" ]; then
  exec bash "$HERE/install.sh"
fi

# What the game needs from the system: Python 3 with venv, the Speech
# Dispatcher library for Python (for the screen reader voice), and curl.
have() {
  command -v python3 >/dev/null 2>&1 && command -v curl >/dev/null 2>&1 \
    && python3 -c 'import venv, ensurepip' >/dev/null 2>&1 \
    && python3 -c 'import speechd' >/dev/null 2>&1
}
if ! have; then
  id=""; like=""
  [ -r /etc/os-release ] && . /etc/os-release && id=${ID:-} && like=${ID_LIKE:-}
  case " $id $like " in
    *" arch "*)   pm="pacman -Sy --needed --noconfirm"; pkgs="python speech-dispatcher curl" ;;
    *" debian "*|*" ubuntu "*) pm="apt-get install -y"; pkgs="python3 python3-venv python3-speechd speech-dispatcher curl ca-certificates" ;;
    *" fedora "*|*" rhel "*) pm="dnf install -y"; pkgs="python3 python3-speechd speech-dispatcher curl" ;;
    *) echo "See by Ear needs Python 3 with venv, the Speech Dispatcher Python library (speechd), and curl."
       echo "This Linux (${PRETTY_NAME:-unknown}) is not one I know how to set up. Please install those, then run this again."
       exit 1 ;;
  esac
  echo "See by Ear needs some system packages: $pkgs"
  sudo=""
  if [ "$(id -u)" != 0 ]; then
    if [ -t 0 ]; then echo "Installing them needs your password."; sudo=sudo
    else sudo="sudo -n"; fi   # no terminal (Daily Updater): only if no password is needed
  fi
  case $pm in apt-get*) $sudo apt-get update -qq || true ;; esac
  # shellcheck disable=SC2086
  if ! $sudo $pm $pkgs; then
    echo "Could not install them. Please install these with your package manager, then run this again: $pkgs"
    exit 1
  fi
fi

bash "$HERE/see-by-ear" --setup
apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
mkdir -p "$apps" "$HOME/.local/bin"
sed "s|^Exec=.*|Exec=$HERE/see-by-ear|" "$HERE/see-by-ear.desktop" > "$apps/see-by-ear.desktop"
ln -sfn "$HERE/see-by-ear" "$HOME/.local/bin/see-by-ear"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps" 2>/dev/null || true
echo "See by Ear is installed. Find it in your applications menu under Games."
