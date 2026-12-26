#!/usr/bin/env bash
# Build the Windows version of See by Ear on Linux:
#   nix-shell windows/shell.nix --run windows/build.sh
# Makes windows/build/SeeByEar-Setup.exe and windows/build/SeeByEar-Windows.zip.
# The game is Python, so it ships with its own small copy of Python for Windows,
# pygame-ce, numpy, comtypes (for the Windows voice) and NVDA's controller library.
set -euo pipefail
cd "$(dirname "$0")"
PY=3.12.10
PYZIP=python-$PY-embed-amd64.zip
NVDA=2025.3.2
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' ../see_by_ear.py)
D=build/SeeByEar

mkdir -p cache/wheels
rm -rf build && mkdir -p "$D/python/Lib/site-packages" "$D/app"
[ -f cache/$PYZIP ] || { curl -fL --retry 3 -o cache/$PYZIP.part https://www.python.org/ftp/python/$PY/$PYZIP; mv cache/$PYZIP.part cache/$PYZIP; }
if [ -f cache/$PYZIP.sha256 ]; then (cd cache && sha256sum -c $PYZIP.sha256); else (cd cache && sha256sum $PYZIP > $PYZIP.sha256); fi
NV=nvda_${NVDA}_controllerClient.zip
[ -f cache/$NV ] || { curl -fL --retry 3 -o cache/$NV.part https://download.nvaccess.org/releases/$NVDA/$NV; mv cache/$NV.part cache/$NV; }

# Python for Windows, told where to find the game's libraries
unzip -q cache/$PYZIP -d "$D/python"
printf 'python312.zip\r\n.\r\nLib\\site-packages\r\nimport site\r\n' > "$D/python/python312._pth"

# Libraries, as ready-made Windows wheels
python3 -m pip download --quiet --dest cache/wheels --only-binary=:all: --platform win_amd64 \
  --python-version 3.12 --implementation cp "pygame-ce==2.5.*" "numpy==2.*" comtypes
for w in cache/wheels/*.whl; do unzip -qo "$w" -d "$D/python/Lib/site-packages"; done

# The game, NVDA's speech library and the licenses
cp ../see_by_ear.py ../README.md "$D/app/"
cp ../LICENSE "$D/LICENSE.txt"
unzip -qj cache/$NV x64/nvdaControllerClient.dll -d "$D/app"
unzip -qp cache/$NV license.txt > "$D/app/nvdaControllerClient-license.txt"

# The program you double-click, with the game's icon
magick ../android/res/mipmap-xxxhdpi/ic_launcher.png -define icon:auto-resize=256,64,48,32,16 build/icon.ico
cp build/icon.ico "$D/icon.ico"
x86_64-w64-mingw32-windres launcher.rc -O coff -o build/launcher.res
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -o "$D/SeeByEar.exe" launcher.c build/launcher.res

(cd build && zip -qr9 SeeByEar-Windows.zip SeeByEar)
makensis -V2 -DSRC=build/SeeByEar -DOUT=build/SeeByEar-Setup.exe -DVERSION="$VERSION" -NOCD installer.nsi
ls -l build
