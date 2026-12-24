"""prepare.py MERGEONE_CLONE OUT: extract mergeone's code unchanged and write the corpus."""
import pathlib, random, re, subprocess, sys

repo, out = map(pathlib.Path, sys.argv[1:])
here = pathlib.Path(__file__).parent


def source(path):
    return (repo / "gate/internal" / path).read_text()


def cut(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]


engine = next(t for f in (repo / "gate/internal/engine").glob("*.go")
              if "\nfunc interp(" in (t := f.read_text()))
patchid, isotonic, paths = source("patchid/patchid.go"), source("engine/isotonic.go"), source("engine/pathrules.go")
parts = [cut(patchid, "// Diff returns", "// stateDiffMarker"), cut(isotonic, "// IsotonicFit is", "// QuestionMap is"),
         cut(paths, "type pathGlob", "// pathsOK evaluates"), re.search(r"^func interp\(.*?^}\n", engine, re.M | re.S)[0]]
imports = "\n".join(f'\t"{x}"' for x in ("crypto/sha256", "encoding/hex", "fmt", "math", "path", "regexp",
                                          "sort", "strings", "unicode"))
(here / "go/original.go").write_text(
    "// Code extracted from github.com/haalp/mergeone by prepare.py. DO NOT EDIT.\n\n"
    f"package main\n\nimport (\n{imports}\n)\n\n" + "\n".join(parts))

out.mkdir(parents=True, exist_ok=True)
commits = subprocess.run(["git", "rev-list", "HEAD"], cwd=repo, capture_output=True, text=True, check=True).stdout.split()
diffs, skipped = [], 0
for c in commits:
    raw = subprocess.run(["git", "show", "--format=", "--no-color", "--no-ext-diff", c, "--", ".", ":!data", ":!results"],
                         cwd=repo, capture_output=True, check=True).stdout
    try:
        text = raw.decode()
    except UnicodeDecodeError:
        skipped += 1
        continue
    if text:
        diffs.append(text)
(out / "diffs.txt").write_bytes("\n@@@@RECORD@@@@\n".join(diffs).encode())
files = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files"], cwd=repo, capture_output=True, text=True, check=True).stdout.split("\n")
(out / "paths.txt").write_text("\n".join(f for f in files if f))
(out / "patterns.txt").write_text("\n".join(
    ["migrations/", "**/*.sql", "infra/**", "**/auth/**", "docs/**/*.md", ".github/workflows/", "*.tf", "gate/cmd/*/main.go", "results/run?/*.json"]))
rng, lines = random.Random(1), []
for _ in range(200):
    row = []
    for _ in range(500):
        p = round(rng.random(), 3)
        row += [repr(p), "1.0" if rng.random() < p * p else "0.0"]
    lines.append(" ".join(row))
(out / "points.txt").write_text("\n".join(lines))
print(f"{len(diffs)} diffs ({sum(map(len, diffs)) / 1e6:.1f} MB, {skipped} not UTF-8), {len(files) - 1} paths, 200 point sets")
