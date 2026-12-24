#!/bin/sh
# Compare three pure parts of mergeone in Go, Rust and Blood. Needs go, cargo, python3, git and blood 0.0.22.
# usage: ./run.sh [WORK_DIR]
set -eu
here=$(cd "$(dirname "$0")" && pwd)
work=${1:-$(mktemp -d)}
mkdir -p "$work"
# Blood targets x86-64-v3 by default, so Rust gets the same instructions.
case $(uname -m) in x86_64) cpu=x86-64-v3 ;; *) cpu=native ;; esac
[ -d "$work/mergeone" ] || git clone -q https://github.com/haalp/mergeone "$work/mergeone"
git -C "$work/mergeone" checkout -q 2bdb26b
python3 "$here/prepare.py" "$work/mergeone" "$work/corpus"
(cd "$here/go" && go build -o "$work/go-bench" .)
(cd "$here/rust" && RUSTFLAGS="-C target-cpu=$cpu" cargo build -q --release --target-dir "$work/target")
(cd "$here/blood" && blood build --release -o "$work/blood-bench")
"$work/go-bench" dump "$work/corpus" > "$work/go.txt"
"$work/go-bench" dump-tuned "$work/corpus" > "$work/tuned.txt"
"$work/target/release/paint2blood-bench" dump "$work/corpus" > "$work/rust.txt"
"$work/blood-bench" dump "$work/corpus" > "$work/blood.txt"
cmp "$work/go.txt" "$work/tuned.txt"
cmp "$work/go.txt" "$work/rust.txt"
cmp "$work/go.txt" "$work/blood.txt"
echo "All four programs give the same $(wc -l < "$work/go.txt" | tr -d ' ') results."
: > "$work/times.txt"
for run in 1 2 3 4 5; do # interleaved, so a slow spell on the machine hits them all
  "$work/go-bench" bench "$work/corpus" 2>/dev/null | sed 's/^/go /' >> "$work/times.txt"
  "$work/go-bench" bench-tuned "$work/corpus" 2>/dev/null | sed 's/^/tuned /' >> "$work/times.txt"
  "$work/target/release/paint2blood-bench" bench "$work/corpus" | sed 's/^/rust /' >> "$work/times.txt"
  "$work/blood-bench" bench "$work/corpus" 2>/dev/null | sed 's/^/blood /' >> "$work/times.txt"
done
python3 - "$work/times.txt" <<'PY'
import collections, statistics, sys
t = collections.defaultdict(list)
for line in open(sys.argv[1]):
    who, name, median, _, items = line.split()
    t[name, who].append(int(median) / int(items) / 1000)
print("| Part | Go, as shipped | Go, tuned | Rust | Blood |\n|---|---|---|---|---|")
for name in ("patchid", "isotonic", "glob"):
    print(f"| {name} | " + " | ".join(f"{statistics.median(t[name, w]):.2f} µs" for w in ("go", "tuned", "rust", "blood")) + " |")
PY
