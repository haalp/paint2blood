#!/bin/sh
# Compare three pure parts of mergeone in Go and Blood. Needs go, python3, git and blood 0.0.22.
# usage: ./run.sh [WORK_DIR]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=${1:-$(mktemp -d)}
mkdir -p "$work"
[ -d "$work/mergeone" ] || git clone -q https://github.com/haalp/mergeone "$work/mergeone"
git -C "$work/mergeone" checkout -q 2bdb26b
python3 "$here/prepare.py" "$work/mergeone" "$work/corpus"
(cd "$here/go" && go build -o "$work/go-bench" .)
(cd "$here/blood" && blood build --release -o "$work/blood-bench")
"$work/go-bench" dump "$work/corpus" > "$work/go.txt"
"$work/go-bench" dump-tuned "$work/corpus" > "$work/tuned.txt"
"$work/blood-bench" dump "$work/corpus" > "$work/blood.txt"
cmp "$work/go.txt" "$work/tuned.txt"
cmp "$work/go.txt" "$work/blood.txt"
echo "All three programs give the same $(wc -l < "$work/go.txt" | tr -d ' ') results."
: > "$work/times.txt"
for run in 1 2 3 4 5; do # interleaved, so a slow spell on the machine hits all three
  "$work/go-bench" bench "$work/corpus" 2>/dev/null | sed 's/^/go /' >> "$work/times.txt"
  "$work/go-bench" bench-tuned "$work/corpus" 2>/dev/null | sed 's/^/tuned /' >> "$work/times.txt"
  "$work/blood-bench" bench "$work/corpus" 2>/dev/null | sed 's/^/blood /' >> "$work/times.txt"
done
python3 - "$work/times.txt" <<'PY'
import collections, statistics, sys
t = collections.defaultdict(list)
for line in open(sys.argv[1]):
    who, name, median, _, items = line.split()
    t[name, who].append(int(median) / int(items) / 1000)
print("| Part | Go, as shipped | Go, tuned | Blood | Blood vs shipped | Blood vs tuned |\n|---|---|---|---|---|---|")
for name in ("patchid", "isotonic", "glob"):
    g, u, b = (statistics.median(t[name, w]) for w in ("go", "tuned", "blood"))
    print(f"| {name} | {g:.2f} µs | {u:.2f} µs | {b:.2f} µs | {g / b:.1f}x | {u / b:.1f}x |")
PY
