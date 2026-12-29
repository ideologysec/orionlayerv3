#!/bin/sh
# Called by build.sh. Only the staged files are passed to PyInstaller.
set -eu
pin=b9f825d174f27e3eeff1dea7b4dca9e1aec8a47d
url=https://github.com/Data-crea/orion2re.git
src=${ORION_ENGINE_SOURCE:-$ORION_BUILD_ROOT/engine-source}
cache=${ORION_ENGINE_BUILD:-$ORION_BUILD_ROOT/engine-build}
stage=$1
if [ ! -d "$src" ] && [ -z "${ORION_ENGINE_SOURCE:-}" ]; then
    git init -q "$src"
    git -C "$src" remote add origin "$url"
    git -C "$src" fetch --depth=1 origin "$pin"
    git -C "$src" checkout -q --detach FETCH_HEAD
fi
cd "$src"
[ "$(git rev-parse HEAD)" = "$pin" ] || { echo "Expected engine revision $pin in $src" >&2; exit 1; }
deps=$(git submodule status --recursive)
if printf '%s\n' "$deps" | grep -q '^-'; then
    git submodule update --init --recursive
fi
case "$(git submodule status --recursive | cut -c1 | sort -u)" in
    ' ') ;;
    *) echo 'Engine submodules must match the pinned revisions.' >&2; exit 1 ;;
esac
git diff --quiet HEAD --ignore-submodules=untracked || { echo 'Engine source contains local changes.' >&2; exit 1; }
[ ! -e cmake/local-user.cmake ] || { echo 'Remove the local engine CMake override before packaging.' >&2; exit 1; }
cmake -S . -B "$cache" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DORION2RE_EXT=ON -DORION2RE_GAME_DIR= -DORION2RE_BUILD_TESTS=OFF -DORION2RE_BUILD_GAME=ON \
    -DORION2RE_ENABLE_ASAN=OFF -DORION2RE_BUILD_CONFIG_TOOL=ON -DORION2RE_BUILD_DOCUMENTATION=OFF \
    '-UORION2RE_USE_SYSTEM_*' -DORION2RE_USE_FFMPEG_SMACKER=OFF
cmake --build "$cache" --target orion2re --parallel "${ORION_ENGINE_JOBS:-$(sysctl -n hw.ncpu)}"
bin=$cache/orion2re
/usr/bin/lipo "$bin" -verify_arch arm64
links=$(/usr/bin/otool -L "$bin")
if printf '%s\n' "$links" | awk 'NR > 1 && $1 !~ /^\/(System\/Library|usr\/lib)\// {print; bad=1} END {exit !bad}'; then
    echo 'Engine depends on a non-system library.' >&2; exit 1
fi
mkdir -p "$stage/engine/data/mods" "$stage/licenses/orion2re"
install -m 755 "$bin" "$stage/engine/orion2re"
# Generate archives from Git objects, not a cache or a developer game folder.
git archive --format=zip "$pin:data/base" > "$stage/engine/data/base.zip"
git show "$pin:data/orion2re.cfg" > "$stage/engine/data/orion2re.cfg"
mods=$(git ls-tree -d --name-only "$pin:data/mods")
for mod in $mods; do
    git archive --format=zip "$pin:data/mods/$mod" > "$stage/engine/data/mods/$mod.zip"
done
notices=$stage/licenses/orion2re
for file in LICENSE vendors/SDL/LICENSE.txt vendors/imgui/LICENSE.txt vendors/imgui/docs/FONTS.md \
    vendors/libsmacker/COPYING vendors/libsmacker/README vendors/libuv/LICENSE vendors/libuv/LICENSE-extra \
    vendors/lua/lua.h vendors/lz4/lib/LICENSE vendors/miniz/LICENSE vendors/yyjson/LICENSE; do
    mkdir -p "$notices/$(dirname "$file")"
    cp "$file" "$notices/$file"
done
for scaler in hqx mmpx; do
    sed -n '/^\/\*/,/^ \*\//p; /^ \*\//q' "src/game/scalers/$scaler.cpp" > "$notices/$scaler.txt"
done
grep -i '^// MIT License / Copyright' vendors/imgui/imgui_draw.cpp > "$notices/font-copyrights.txt"
cat > "$notices/SOURCE.txt" <<EOF
OrionLayer includes orion2re (GPL-3.0-or-later) with its Extension API.
The original Master of Orion II game is not included or covered by this license.
Complete corresponding engine source, build files and pinned library revisions:
https://github.com/Data-crea/orion2re/tree/$pin

Download without charge and build on Apple Silicon with Xcode tools, CMake and Ninja:
  git clone $url
  cd orion2re
  git checkout --detach $pin
  git submodule update --init --recursive
  cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 -DORION2RE_EXT=ON -DORION2RE_BUILD_CONFIG_TOOL=ON
  cmake --build build --target orion2re
EOF
