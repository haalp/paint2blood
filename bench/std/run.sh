#!/bin/sh
# Compares Blood's own std.f64 with 113-bit results, and its text and number functions with Python's.
# Needs blood, gcc with libquadmath, and python3. ./run.sh [SEED] [INPUTS PER FUNCTION]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$here/package.blood" "$here/src" "$here/text.py" "$work/"
cd "$work"
gcc -O2 -o inputs "$here/inputs.c" -lm
gcc -O2 -o compare "$here/compare.c" -lquadmath -lm
for name in math text; do BLOOD_TOOLCHAIN=${BLOOD_TOOLCHAIN:-local} blood build --release $name.main -o $name >/dev/null; done
./inputs "${1:-1}" "${2:-100000}" > in.txt
./math
./compare < out.txt
python3 text.py "${1:-1}" 20000
