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
  --python-version 3.12 --implementation cp "pygame-ce==2.5.*" "numpy==2.*" comtypes "piper-tts==1.9.*" "onnxruntime==1.*"
for w in cache/wheels/*.whl; do unzip -qo "$w" -d "$D/python/Lib/site-packages"; done
# The voice engine needs Microsoft's C++ library, which not every Windows has. numpy ships a copy;
# put it next to Python, where Windows always looks.
cp "$D"/python/Lib/site-packages/numpy.libs/msvcp140-*.dll "$D/python/msvcp140.dll"

# The game, NVDA's speech library, the natural voices and the licenses
cp ../see_by_ear.py ../README.md "$D/app/"
HF=https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US
mkdir -p "$D/app/voices"
while read -r sum path; do
  f=$(basename "$path")
  [ -f "cache/$f" ] || { curl -fL --retry 3 -o "cache/$f.part" "$HF/$path"; mv "cache/$f.part" "cache/$f"; }
  echo "$sum  cache/$f" | sha256sum -c --quiet -
  cp "cache/$f" "$D/app/voices/"
done <<'VOICES'
6f52a751e2349abe7a76735eb09dc1875298c77ea2342ffd2fef79ff81b87f22 ljspeech/medium/en_US-ljspeech-medium.onnx
141d612cc0a95ed7efc1ca936b845c2364967f2e9217c5dbfcf69fc4d6c65860 ljspeech/medium/en_US-ljspeech-medium.onnx.json
10bb85e071d616fcf4071f369f1799d0491492ab3c5d552ec19fb548fac13195 libritts_r/medium/en_US-libritts_r-medium.onnx
b471dc60d2d8335e819c393d196d6fbf792817f40051257b269878505bc9afb3 libritts_r/medium/en_US-libritts_r-medium.onnx.json
VOICES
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
