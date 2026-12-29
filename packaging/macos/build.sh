#!/bin/sh
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
root=$(CDPATH= cd -- "$here/../.." && pwd -P)
: "${ORION_BUILD_PYTHON:=python3}"
: "${ORION_BUILD_ROOT:=$root/build/macos}"
: "${ORION_DIST_DIR:=$root/dist}"
export ORION_BUILD_ROOT PYTHONHASHSEED=0 PYTHONNOUSERSITE=1 PYGAME_HIDE_SUPPORT_PROMPT=1
unset PYTHONPATH PYTHONHOME
if [ "$(uname -s):$(uname -m)" != Darwin:arm64 ]; then
    echo 'Use an Apple Silicon Mac with native arm64 Python.' >&2
    exit 1
fi
"$ORION_BUILD_PYTHON" -c 'import platform, pygame, PIL, numpy, scipy.ndimage, PyInstaller; assert platform.machine() == "arm64", "arm64 Python required"'
"$ORION_BUILD_PYTHON" -m PyInstaller --clean --noconfirm \
    --workpath "$ORION_BUILD_ROOT/work" --distpath "$ORION_DIST_DIR" "$here/OrionLayer.spec"
app=$ORION_DIST_DIR/OrionLayer.app
/usr/bin/lipo "$app/Contents/MacOS/OrionLayer" -verify_arch arm64
/usr/bin/codesign --verify --deep --strict "$app"
"$app/Contents/MacOS/OrionLayer" -c 'import pygame, PIL.Image, numpy, scipy.ndimage'
archive=$ORION_DIST_DIR/OrionLayer-macOS-arm64.zip
/usr/bin/ditto -c -k --sequesterRsrc --keepParent "$app" "$archive"
printf '%s\n' "$archive"
