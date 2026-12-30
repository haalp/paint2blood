#!/bin/sh
# run.sh NAME REPOSITORY COMMIT FOLDER [OPTION...] : how much of a project scan, prime and draft get, as one line of JSON.
# With SPLIT=1, each folder is a port of its own. Logs stay in out/NAME.
set -eu
name=$1 repository=$2 commit=$3 folder=$4
shift 4
tool=$(cd "$(dirname "$0")/../.." && pwd)/paint2blood
out=$(pwd)/out/$name
rm -rf "$out"
mkdir -p "$out"
git init -q "$out/source"
git -C "$out/source" fetch -q --depth 1 "https://github.com/$repository" "$commit"
git -C "$out/source" checkout -q FETCH_HEAD
# The standard library of Go can only be read as a module of its own.
[ "$repository" != golang/go ] || python3 "$(dirname "$tool")/bench/coverage/gostd.py" "$out/source/src" "$out/source/$folder"
cd "$out/source/$folder"
# Types from the crates that a Rust project uses can be read when Cargo has them. The versions stay with the results.
case $name in rust-*)
  cargo fetch -q > "$out/fetch.txt" 2>&1 || true
  lock=$(cargo locate-project --workspace --message-format plain 2>/dev/null || true)
  [ ! -f "${lock%.toml}.lock" ] || cp "${lock%.toml}.lock" "$out/lock.txt" ;;
esac
"$tool" scan . > "$out/scan.txt"
parts=.
[ -z "${SPLIT:-}" ] || parts=$(find . -mindepth 1 -maxdepth 1 -type d ! -name '.*' | sort)
for part in $parts; do
  log=$out/$(basename "$(cd "$part" && pwd)")
  types=
  # Many Python functions have no types, but doctests that show them.
  if [ -n "${DOCTESTS:-}" ] && "$tool" types "$part" --doctests --out "$log.types.json" > "$log.types.txt" 2>&1 && [ -f "$log.types.json" ]; then types="--types $log.types.json"; fi
  # shellcheck disable=SC2086
  "$tool" prime "$part" "$log.port" $types > "$log.prime.txt" 2>&1 || continue
  "$tool" draft "$log.port" "$@" > "$log.draft.txt" 2>&1 || true
  # A second look, with other and more inputs than the ones that draft accepted them with.
  "$tool" check "$log.port" --seed 101 --cases 300 --timeout 5 > "$log.check.txt" 2>&1 || true
done
python3 - "$name" "$repository" "$commit" "$out" <<'P'
import json, pathlib, re, sys
name, repository, commit, out = sys.argv[1:]
out = pathlib.Path(out)
found = re.search(r"(\d+) of (\d+) functions can be painted", (out / "scan.txt").read_text())
drafts = [re.search(r"(\d+) of (\d+) unwritten .*?, (\d+) drafted but not checked", f.read_text()) for f in sorted(out.glob("*.draft.txt"))]
differ = sum(int(n) for f in sorted(out.glob("*.check.txt")) for n in re.findall(r" painted, (\d+) differ", f.read_text()))
partial = sum(int(n) for f in sorted(out.glob("*.draft.txt")) for n in re.findall(r"(\d+) matching only for calls without some optional arguments", f.read_text()))
total = [sum(int(d[i]) for d in drafts if d) for i in (1, 2, 3)]
line = {"name": name, "repository": repository, "commit": commit[:7], "functions": int(found[2]), "stubs": total[1], "matching": total[0], "partial": partial, "unchecked": total[2], "differ": differ}
(out / "result.json").write_text(json.dumps(line) + "\n")
print(json.dumps(line))
P
