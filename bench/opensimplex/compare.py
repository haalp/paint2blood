"""Draws the same frames with opensimplex as pip installs it and with its Blood port, times both and compares every bit.

usage: ./run.sh [FRAMES]        --numba FRAMES also lets Python use numba, which has to be installed
"""
import json, pathlib, statistics, subprocess, sys, time

numba, frames, work = sys.argv[1] == "--numba", int(sys.argv[-2]), pathlib.Path(sys.argv[-1])
if not numba: sys.modules["numba"] = None  # as when it isn't installed
sys.path.insert(0, str(work / "original"))
import numpy as np
import opensimplex, opensimplex.internals

W, H, SEED = 320, 180, 7
opensimplex.seed(SEED)


def frame(n):
    out, f, a = np.zeros((H, W)), 0.011, 1.0
    for o in range(4):
        out += a * opensimplex.noise3array(np.arange(W) * f, np.arange(H) * f, np.array([n * 0.012 * (1 + o)]))[0]
        f, a = f * 2, a * 0.5
    return out


perm, grad = opensimplex.internals._init(SEED)
(work / "perm.json").write_text(json.dumps({"perm": [int(v) for v in perm], "grad": [int(v) for v in grad]}))
blood = subprocess.run([work / "render", str(frames), "."], cwd=work, check=True, capture_output=True, text=True).stdout.split()
frame(0)
took, different = [], 0
for n in range(frames):
    began = time.perf_counter()
    mine = frame(n)
    took.append((time.perf_counter() - began) * 1000)
    different += int((mine.astype("<f8").ravel().view("<u8") != np.fromfile(work / f"b{n}.f64", "<u8")).sum())
ours = statistics.median(int(x) / 1000 for x in blood)
print(f"Python{' with numba' if numba else ''}: {statistics.median(took):.1f} ms per frame. Blood: {ours:.1f} ms. {statistics.median(took) / ours:.1f}x")
print(f"{frames * W * H:,} pixels, {different} different")
sys.exit(different > 0)
