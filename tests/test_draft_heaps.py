"""Drafts with heapq, bisect, orders of tuples and floats, values taken out of a list, and loops without an end: python3 -m unittest discover tests. They need blood on PATH."""
import pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted, and match where the inputs tell anything.
FINE = '''import bisect
import heapq
import math
from collections import defaultdict
from itertools import count, product
from heapq import heapify, heappop, heappush

def merged(xs: list[int]) -> int:
    heap = list(xs)
    heapify(heap)
    total = 0
    while len(heap) > 1:
        both = heappop(heap) + heappop(heap)
        total += both
        heappush(heap, both)
    return total

def paths(edges: list[tuple[str, str, float]], start: str) -> dict[str, float]:
    graph = defaultdict(list)
    for a, b, w in edges:
        graph[a].append((b, abs(w)))
    done: dict[str, float] = {}
    todo = [(0.0, start)]
    while todo:
        far, at = heapq.heappop(todo)
        if at in done:
            continue
        done[at] = far
        for to, w in graph[at]:
            heapq.heappush(todo, (far + w, to))
    return done

def left_over(xs: list[int], k: int) -> list[int]:
    heap: list[int] = []
    for x in xs:
        if len(heap) < k:
            heapq.heappush(heap, x)
        else:
            heapq.heappushpop(heap, x)
    return heap

def replaced(xs: list[int], x: int) -> list[int]:
    heapq.heapreplace(xs, x)
    return xs

def biggest(xs: list[int], k: int) -> list[int]:
    return heapq.nlargest(k, xs) + heapq.nsmallest(2, xs)

def sorted_floats(xs: list[float]) -> list[float]:
    xs = sorted(xs)
    xs.sort()
    return xs

def by_size(xs: list[tuple[str, float]]) -> list[tuple[str, float]]:
    return sorted(xs, key=lambda p: p[1], reverse=True)

def top(xs: list[tuple[float, str]]) -> str:
    return max(xs)[1] + min(xs, key=lambda p: p[0])[1]

def place(xs: list[int], x: int) -> list[int]:
    xs = sorted(xs)
    at = bisect.bisect_left(xs, x)
    bisect.insort(xs, x)
    return [at, bisect.bisect(xs, x), *xs]

def balanced(text: str) -> bool:
    stack = []
    pairs = {")": "(", "]": "["}
    for c in text:
        if c in "([":
            stack.append(c)
        elif c in ")]":
            if not stack or stack.pop() != pairs[c]:
                return False
    return not stack

def rpn(xs: list[int]) -> int:
    xs = list(xs)
    return xs.pop() - xs.pop() * len(xs)

def twice(xs: list[int]) -> int:
    xs = list(xs)
    return xs.pop() ** 2

def counts(words: list[str]) -> list[int]:
    seen: dict[str, int] = defaultdict(int)
    out = []
    for w in words:
        out.append(seen[w])
        seen[w] += 1
    return out + [len(seen)]

def anagram(a: str, b: str) -> bool:
    x, y = {}, {}
    for c in a:
        x[c] = x.get(c, 0) + 1
    for c in b:
        y[c] = y.get(c, 0) + 1
    return x == y and set(a) == set(b)

def among(xs: list[int] | None, x: int) -> bool:
    return x in xs

def backwards(text: str) -> str:
    return "".join(reversed(text))

def whole(x: float) -> bool:
    return (x / 2).is_integer()

def first_over(n: int) -> int:
    for i in count(1):
        if i % 7 == 3:
            continue
        if i * i > n:
            return i

def rows_of_bits(n: int) -> int:
    best = 0
    for row in product(range(2), repeat=abs(n) % 21):
        best = max(best, sum(row))
        if best > 2:
            break
    return best

def pairs(xs: list[int], ys: list[int]) -> list[int]:
    out = []
    for x, y in product(xs, ys):
        if x == 0:
            continue
        xs = [y]
        out.append(x * 3 - y)
    return out + xs

def turned(rows: list[list[int]]) -> list[list[int]]:
    rows[:] = [list(x) for x in zip(*rows)]
    return rows

def flipped(rows: list[list[int]]) -> list[list[int]]:
    rows[:] = rows[::-1]
    return rows

def rotated(rows: list[list[int]]) -> list[list[int]]:
    return flipped(turned(rows))

def walk(graph: list[list[int]], at: int, seen: list[bool]) -> list[int]:
    out = [at]
    seen[at] = True
    for to in graph[at]:
        if not seen[to]:
            out += walk(graph, to, seen)
    return out

def spread(graph: list[list[int]]) -> list[int]:
    graph = [[x % len(graph) for x in row] for row in graph]
    seen = len(graph) * [False]
    out = []
    for i in range(len(graph)):
        if not seen[i]:
            out += walk(graph, i, seen)
    return out

def widest(xs: list[tuple[int, float]]) -> tuple[int, float]:
    fine = [x for x in xs if math.isfinite(x[1]) and x[1] > 0]
    return max(fine, key=lambda p: (p[1], -p[0]), default=(-1, float("inf")))

def colours(xs: list[int]) -> dict[int, int]:
    seen = defaultdict(lambda: -1)
    for x in xs:
        if seen[x % 5] == -1:
            seen[x % 5] = x
    return dict(seen)
'''


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class DraftHeaps(unittest.TestCase):
    def test_heaps_and_orders(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "m.py").write_text(FINE)
            run("prime", root / "m.py", root / "port")
            out = run("draft", root / "port", "--seed", 5).stdout
            for name in re.findall(r"^def (\w+)", FINE, re.M):
                with self.subTest(name):
                    self.assertRegex(out, rf"[█▒] m\.{name} +drafted, ")
            self.assertIn(", 0 left as stubs", out)
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 6).stdout)


if __name__ == "__main__":
    unittest.main()
