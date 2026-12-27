"""End-to-end tests of `draft` on Python's tuples, dicts and sets: python3 -m unittest discover tests. They need blood on PATH."""
import pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted and match, whatever Blood would do by itself.
FINE = r'''
from collections import Counter, defaultdict
import collections

DIRS = [(0, 1), (1, 0), (0, -1), (-1, 0)]
PRICES = {"a": 1.5, "b": 2.25}
ROMAN = (("M", 1000), ("CM", 900), ("D", 500), ("X", 10), ("IX", 9), ("I", 1))

def halves(n: int) -> tuple[int, int]:
    return n // 2, n - n // 2

def both(a: int, b: str) -> tuple[str, int, bool]:
    c = (b, a)
    x, y = c
    return x + c[0], y + c[-1], c == (b, 0)

def egcd(a: int, b: int) -> tuple[int, int, int]:
    if b == 0:
        return a, 1, 0
    d, x, y = egcd(b, a % b)
    return d, y, x - (a // b) * y

def counts(text: str) -> dict[str, int]:
    out = {}
    for c in text:
        out[c] = out.get(c, 0) + 1
    return out

def firsts(words: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i, w in enumerate(words):
        if w not in out:
            out[w] = i
    return out

def groups(words: list[str]) -> dict[int, list[str]]:
    out = {}
    for w in words:
        if len(w) not in out:
            out[len(w)] = []
        out[len(w)].append(w)
    return out

def grouped(words: list[str]) -> dict[str, list[str]]:
    out = {}
    for w in words:
        out.setdefault(w[:1], []).append(w)
    return out

def price(d: dict[str, int], k: str) -> int:
    return d[k] * 2

def total(d: dict[str, int]) -> int:
    t = 0
    for k, v in d.items():
        t += v * len(k)
    return t + sum(d.values()) + len(d)

def keys(d: dict[str, int]) -> list[str]:
    return sorted(d) + [k for k in d] + list(d.keys())

def inverted(d: dict[str, int]) -> dict[int, str]:
    return {v: k for k, v in d.items() if v % 3 != 0}

def unique(xs: list[int]) -> int:
    seen = set()
    n = 0
    for x in xs:
        if x in seen:
            n += 1
        seen.add(x)
    return n * 100 + len(seen)

def twice(xs: list[str]) -> list[str]:
    return sorted({x.lower() for x in xs} - {"a", "b"})

def pairs(xs: list[int]) -> list[tuple[int, int]]:
    out = []
    for i, x in enumerate(xs):
        out.append((x, i))
    return out

def ordered(xs: list[int]) -> list[tuple[int, int]]:
    return sorted([(abs(x), x) for x in xs])

def steps(x: int, y: int) -> list[int]:
    out = []
    for dx, dy in DIRS:
        out.append((x + dx) * 3 + y + dy)
    return out

def split(xs: list[int]) -> tuple[list[int], list[int]]:
    low, high = [], []
    for x in xs:
        if x < 0:
            low.append(x)
        else:
            high.append(x)
    return low, high

def cost(name: str) -> float:
    return PRICES[name] * 2

def roman(n: int) -> str:
    out = ""
    n = abs(n) % 30
    for name, value in ROMAN:
        while n >= value:
            out += name
            n -= value
    return out

def longest(text: str) -> int:
    last, best, start = {}, 0, 0
    for i, c in enumerate(text):
        if c in last and last[c] >= start:
            start = last[c] + 1
        last[c] = i
        best = max(best, i - start + 1)
    return best

def digits(n: int) -> tuple[int, int]:
    return divmod(n, 7)

def two_sum(xs: list[int], target: int) -> tuple[int, int] | None:
    seen = {}
    for i, x in enumerate(xs):
        if target - x in seen:
            return seen[target - x], i
        seen[x] = i
    return None

def middle(ps: list[tuple[float, float]]) -> tuple[float, float]:
    x = y = 0.0
    for a, b in ps:
        x += a
        y += b
    return x / len(ps), y / len(ps)

def same(xs: list[tuple[int, str]], x: tuple[int, str]) -> bool:
    return x in xs or xs[0] == x

def nested(xs: list[str]) -> dict[str, dict[str, int]]:
    out = {}
    for x in xs:
        key = x[:1]
        if key not in out:
            out[key] = {}
        out[key][x] = len(x)
    return out

def setsum(xs: list[int], ys: list[int]) -> int:
    a, b = set(xs), set(ys)
    return sum(a & b) + len(a | b) * 1000 + max(a, default=0)

def tally(text: str) -> dict[str, int]:
    c = Counter(text)
    c["z"] += 2
    return c

def missing(text: str) -> int:
    c = collections.Counter(text.lower())
    return c["a"] * 100 + c["?"] + len(c)

def index(words: list[str]) -> dict[str, list[int]]:
    out = defaultdict(list)
    for i, w in enumerate(words):
        out[w].append(i)
    return out

def added(words: list[str]) -> dict[int, int]:
    out = defaultdict(int)
    for w in words:
        out[len(w)] += len(w) + 1
    return out

def common(text: str) -> list[tuple[str, int]]:
    return sorted(Counter(text).items(), key=lambda kv: (-kv[1], kv[0]))[:3]

def by_size(words: list[str]) -> list[str]:
    out = list(words)
    out.sort(key=lambda w: len(w), reverse=True)
    return out

def top(d: dict[str, int]) -> str:
    return max(d, key=d.get)

def near(xs: list[int], x: int) -> int:
    return min(xs, key=lambda y: abs(x - y))

NAMES = {"one": 1, "two": 2}

def word(n: int) -> str:
    match n:
        case 0:
            return "none"
        case 1 | 2:
            return "few"
        case _ if n < 0:
            return "less"
        case _:
            pass
    return "many"

def looked(s: str) -> int:
    return NAMES.get(s, -1) + len(s)

def flagged(a: bool, xs: list[int]) -> bool:
    if a is True:
        return all(xs)
    return a is not False or any(xs)

def around(xs: list[int], n: int) -> list[int]:
    return [n, *xs, 0, *xs[:2]]

def small(xs: list[int]) -> list[int]:
    return sorted(xs, key=abs)

def zeros(a: int, b: int) -> int:
    return int((a, b).count(0) == 0)

def frequent(text: str) -> int:
    d = {}
    for c in text:
        d[c] = d.get(c, 0) + 1
    odd = 0
    for v in d.values():
        if v % 2:
            odd += 1
    return odd

SCALE = {"a": 1, "b": 2.5, "c": 3_600_000}

def scaled(k: str, x: float) -> float:
    if k not in SCALE:
        raise ValueError("no")
    return x * SCALE[k] / SCALE["b"]

def dropped(d: dict[str, int], k: str) -> dict[str, int]:
    out = dict(d)
    if k in out:
        del out[k]
    for x in sorted(out)[:1]:
        out.pop(x)
    out["z"] = out.pop("z", 5) + 1
    return out

def parent(d: dict[str, int | None], k: str) -> int:
    for k in list(d)[:1]:
        pass
    found = d.get(k)
    if found is None:
        raise ValueError(k)
    gone = d.copy()
    if gone.pop(k, None) is None or gone.get(k, None) is not None:
        return -1
    return found + len(gone)

def odd_read(words: list[str]) -> int:
    out = defaultdict(int)
    for w in words:
        out[w[:1]] += 3
    n = out["a"] + out[words[-1]] * 10
    return n * 100 + len(out)
'''

# Name, source and reason of functions that must be left alone.
REFUSED = {
    'two names for the value row, which changes': r"""
def shared(xs: list[int]) -> dict[str, list[int]]:
    row = [0]
    out = {"a": row}
    row.append(len(xs))
    return out
""",
    'going over a set, whose order varies': r"""
def over(xs: list[int]) -> int:
    n = 0
    for x in set(xs):
        n = n // 2 + x
    return n
""",
}


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class DraftPython(unittest.TestCase):
    def draft(self, source):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / "kit.py").write_text(source)
        done = run("prime", root / "kit.py", root / "port")
        self.assertEqual(done.returncode, 0, done.stderr)
        done = run("draft", root / "port", "--seed", 5)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return root / "port", done.stdout

    def test_what_python_does_is_kept(self):
        port, out = self.draft(FINE)
        names = re.findall(r"^def (\w+)", FINE, re.M)
        for name in names:
            with self.subTest(name):
                self.assertRegex(out, rf"█ kit\.{name} +drafted, \d+ inputs")
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted", out)
        done = run("check", port, "--seed", 6)
        self.assertIn(" 0 differ", done.stdout)

    def test_what_is_not_sure_is_refused(self):
        _, out = self.draft("from collections import defaultdict\n" + "".join(REFUSED.values()))
        for why, source in REFUSED.items():
            name = re.search(r"def (\w+)", source)[1]
            with self.subTest(name):
                self.assertRegex(out, rf"░ kit\.{name} +can't translate {re.escape(why)}")


if __name__ == "__main__":
    unittest.main()
