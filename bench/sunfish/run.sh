#!/bin/sh
# Builds the engine, compares it with sunfish.py step by step, then lets the two play. usage: ./run.sh [GAMES] [MILLISECONDS]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=${XDG_CACHE_HOME:-$HOME/.cache}/paint2blood/sunfish
commit=e396948acbd80cdcbad3dccfb07e878fba9df8f4
mkdir -p "$work"
[ -d "$work/original/.git" ] || git clone -q https://github.com/thomasahle/sunfish "$work/original"
git -C "$work/original" checkout -q "$commit"
rm -rf "$work/engine"
cp -R "$here/engine" "$work/engine"
(cd "$work/engine" && BLOOD_TOOLCHAIN=${BLOOD_TOOLCHAIN:-local} blood build --release -o "$work/sunfish")
python3 "$here/compare.py" "$work/original" "$work/sunfish" "${1:-5}" 4
python3 "$here/match.py" "$work/original" "$work/sunfish" "${2:-500}" 10
