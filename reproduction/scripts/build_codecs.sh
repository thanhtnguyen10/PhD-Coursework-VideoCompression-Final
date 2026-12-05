#!/usr/bin/env bash
# Build the two anchor encoders used by the TA reference data:
#   HM-18.0  (commit fb4486d5ab5d0cd3b6a71659c7d5eb4509f2a4ce)  -> codecs/bin/TAppEncoder, TAppDecoder
#   VTM-24.0 (commit ca331de230f27e0489df9d2fa6c006e2dcd2ed89)  -> codecs/bin/EncoderApp, DecoderApp
#
#   bash scripts/build_codecs.sh                  # clone + build both (Release)
#   CODEC_DIR=/somewhere bash scripts/build_codecs.sh
#
# Same procedure as the TA's build_hm.sh: official tags, CMake Release, and only the
# "warnings-as-errors" flag is removed (newer GCC gives false-positive warnings).
# No codec source file is changed, so encoder output is identical.
# GCC 13 is preferred (the TA built HM with g++ 13.3) when it is installed.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CODEC_DIR=${CODEC_DIR:-$ROOT/codecs}
JOBS=${JOBS:-$(nproc 2>/dev/null || echo 4)}
if [ -z "${CXX:-}" ]; then
  if command -v g++-13 >/dev/null; then export CC=gcc-13 CXX=g++-13; else export CC=gcc CXX=g++; fi
fi
echo "[build] compiler: $($CXX --version | head -n 1)"
mkdir -p "$CODEC_DIR/bin"
cd "$CODEC_DIR"

clone() {  # clone <dir> <tag> <url>
  [ -d "$1/.git" ] || git -c advice.detachedHead=false clone -q --depth 1 --branch "$2" "$3" "$1"
  echo "[build] $1 at $(git -C "$1" rev-parse HEAD)"
}
drop_werror() {  # build plumbing only: keep warnings, do not turn them into errors
  sed -E -i 's/bb_enable_warnings\( *(gcc|clang) warnings-as-errors/bb_enable_warnings( \1/' "$1/CMakeLists.txt"
}
build() {  # build <srcdir> <targets...>
  local src=$1; shift
  cmake -S "$src" -B "$src/build" -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_C_COMPILER="$CC" -DCMAKE_CXX_COMPILER="$CXX" > "$src/cmake.log" 2>&1 \
    || { tail -n 30 "$src/cmake.log"; exit 1; }
  for t in "$@"; do
    cmake --build "$src/build" --target "$t" -- -j "$JOBS" >> "$src/build.log" 2>&1 \
      || { tail -n 30 "$src/build.log"; exit 1; }
  done
}

clone HM-18.0  HM-18.0  https://vcgit.hhi.fraunhofer.de/jvet/HM.git
clone VTM-24.0 VTM-24.0 https://vcgit.hhi.fraunhofer.de/jvet/VVCSoftware_VTM.git
drop_werror HM-18.0
drop_werror VTM-24.0

build HM-18.0 TAppEncoder TAppDecoder & p_hm=$!
build VTM-24.0 EncoderApp DecoderApp & p_vtm=$!
wait $p_hm
wait $p_vtm

for exe in TAppEncoder TAppDecoder; do
  cp "$(find HM-18.0/bin -type f -name "$exe" -perm -u+x | head -n 1)" bin/
done
cp VTM-24.0/bin/EncoderAppStatic bin/EncoderApp
cp VTM-24.0/bin/DecoderAppStatic bin/DecoderApp
./bin/TAppEncoder --help 2>/dev/null | sed -n 2p || true
./bin/EncoderApp --help 2>/dev/null | sed -n 2p || true
echo "[build] done: $CODEC_DIR/bin"
