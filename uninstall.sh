#!/usr/bin/env bash
# Removes See by Ear from the applications menu. Your settings stay in ~/.config/see-by-ear.
set -euo pipefail
rm -f "$HOME/.local/share/applications/see-by-ear.desktop"
rm -f "$HOME/.local/share/see-by-ear/app"
echo "Your cash, vehicles and achievements are kept in ~/.local/share/see-by-ear/progress.json."
echo "See by Ear is removed."
