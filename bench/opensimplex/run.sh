#!/bin/sh
# Checks the port, then draws frames with both versions. usage: ./run.sh [--numba] [FRAMES]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=${XDG_CACHE_HOME:-$HOME/.cache}/paint2blood/opensimplex
commit=ba5cf7faca5f1bde8e322c90d9c1244458551ce1
mkdir -p "$work/package/src"
[ -d "$work/original/.git" ] || git clone -q https://github.com/lmas/opensimplex "$work/original"
git -C "$work/original" checkout -q "$commit"
"$here/../../paint2blood" check "$here/port" --all --cases 2000 --timeout 60
for f in simplex py paint libm; do cp "$here/port/src/$f.blood" "$work/package/src/"; done
cp "$here/render/src/app.blood" "$work/package/src/"
cp "$here/render/package.blood" "$work/package/"
(cd "$work/package" && BLOOD_TOOLCHAIN=${BLOOD_TOOLCHAIN:-local} blood build --release -o "$work/render")
numba=
if [ "${1:-}" = --numba ]; then numba=$1; shift; fi
exec python3 "$here/compare.py" ${numba:-plain} "${1:-9}" "$work"
