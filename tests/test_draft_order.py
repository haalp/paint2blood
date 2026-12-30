"""Drafts do as much work as Python and no more: python3 -m unittest discover tests. They need blood on PATH."""
import json, pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted and match, also in which of its inputs fail.
FINE = '''
def loopg(xs: list[int]) -> int:
    for y in (10 // x for x in xs):
        if y > 1:
            return y
    return 0

def loopif(xs: list[int]) -> int:
    t = 0
    for y in (10 // x for x in xs if x != 0 if x < 900):
        if y == 5:
            continue
        t += y
        if t > 60:
            break
    return t

def tried(n: int, s: str) -> int:
    try:
        n = n + 1
    except ValueError:
        return 0
    try:
        return int(s)
    except ValueError:
        return n

def length(i: int) -> int:
    return i if 0 <= i < len([(0.5, 1), (1.5, 2)]) else 7

def any1(xs: list[int], n: int) -> bool:
    return any((xs[i] == n for i in range(len(xs) + 1)))

def all1(xs: list[int], n: int) -> bool:
    return all((xs[i] != n for i in range(len(xs) + 1) if i != 1))

def next1(xs: list[int], n: int) -> int:
    return next((i for i, x in enumerate(xs) if x == n), -1)

def next2(xs: list[int]) -> int:
    return next((x for x in xs if x > 5))

def next3(xs: list[int]) -> int | None:
    return next((x * 2 for x in xs if x > 5), None)

def next4(xs: list[int | None]) -> int | None:
    return next((x for x in xs if x is None or x > 900), 3)

def in1(xs: list[int], n: int) -> bool:
    return n in (100 // x for x in xs)

def notin(xs: list[int], n: int) -> bool:
    return n not in (100 // x for x in xs)

def nested(g: list[list[int]]) -> bool:
    return any((all((10 // x > 0 for x in r)) for r in g))

def two(g: list[list[int]], n: int) -> bool:
    return any((100 // x == n for r in g for x in r))

def flat(g: list[list[int]]) -> list[int]:
    return [x + 1 for r in g if len(r) > 1 for x in r if x % 2 == 0]

def flat2(n: int) -> list[tuple[int, int]]:
    return [(i, j) for i in range(n % 5) for j in range(i)]

def setc(g: list[list[int]]) -> set[int]:
    return {x for r in g for x in r}

def chain(xs: list[int], n: int) -> bool:
    return len(xs) > 2 and any((x > n for x in xs)) or (n < 0 and xs[0] == 1)

def isa1(xs: list[int]) -> bool:
    return isinstance(xs[0], int)

def isa2(xs: list[int]) -> int:
    if isinstance(xs[0], int):
        return 1
    return 2

def isa3(xs: list[int]) -> int:
    if not isinstance(xs[1], int):
        raise TypeError
    return len(xs)

def isa4(xs: list[int], n: int) -> int:
    if n > 3 and (not isinstance(xs[0], int)):
        raise TypeError
    return len(xs)

def lent(ps: list[tuple[int, int]]) -> int:
    return len(ps[0])

def none(xs: list[int]) -> bool:
    return xs[0] is None

def getd(d: dict[int, int], xs: list[int]) -> int:
    return d.get(1, xs[0])

def setd(d: dict[int, int], xs: list[int]) -> int:
    e = dict(d)
    e.setdefault(1, xs[0])
    return e[1]

def msg(xs: list[int], n: int) -> int:
    if n > 5:
        raise ValueError(f'bad {xs[0]} {n}')
    return n

def msg2(xs: list[int], n: int) -> int:
    if n > 5:
        m = f'bad {xs[0]} {n}'
        raise ValueError(m)
    return n

def inorder(xs: list[int], d: dict[str, list[int]]) -> bool:
    return xs[0] in d['a']

def maxd(xs: list[int]) -> int:
    return max((x for x in xs if x > 3), default=0)

def sumg(xs: list[int]) -> int:
    return sum((x * x for x in xs if x))

def joing(xs: list[int]) -> str:
    return ''.join((str(x) for x in xs))

def loopg2(xs: list[int]) -> int:
    t = 0
    for y in (x + 1 for x in xs):
        t += y
    return t

def wh(xs: list[int]) -> int:
    n = 0
    while any((x > n for x in xs)) and n < 50:
        n += 1
    return n

def shadow(xs: list[int], x: int) -> int:
    y = x
    return sum([x for x in xs]) + x + y

def rows(n: int) -> list[list[int]]:
    g = [[0] * 3] * (n % 4)
    return g

def rows4(n: int) -> list[list[int]]:
    g = [[0] * 3] * 3
    g[0] = [n]
    return g

def rows8(xs: list[int], n: int) -> list[list[int]]:
    g = []
    for i in range(3):
        g.append(xs[:])
    if xs:
        g[0][0] = n
    return g

def rows12(n: int) -> list[list[int]]:
    g = [[0] * (n % 4) for _ in range(3)]
    for i in range(3):
        for j in range(n % 4):
            g[i][j] = i + j + n
    return g

def rows13(n: int) -> list[list[int]]:
    row = [n]
    g = []
    for i in range(3):
        g.append(row + [i])
    g[0][0] = 7
    return g

def notind(xs: list[int], d: dict[int, list[int]]) -> int:
    t = 0
    for k in d:
        if k not in d[k] and xs[0] > 1:
            t += 1
    return t
'''

# Each one with why it is refused: a list that has two places would change in both, or more would be worked out than in Python.
REFUSED = {
    "rows2": "a list inside g that other names may share",
    "rows3": "two names for the value r, which changes",
    "rows5": "a second list with the lists in h, which change",
    "rows7": "a list inside g that other names may share",
    "rows9": "a list inside g that other names may share",
    "rows10": "a list inside k that other names may share",
    "rows11": "a list inside g that other names may share",
    "loopg3": "a loop over a generator that can fail",
}
SHARED = '''
def loopg3(xs: list[int]) -> int:
    for y in (10 // x for x in xs):
        if y > 1:
            return y
    x = 0
    return x

def rows2(n: int) -> list[list[int]]:
    g = [[0] * 3] * 3
    g[0][1] = n
    return g

def rows3(n: int) -> list[list[int]]:
    r = [0] * 3
    g = [r] * 3
    r[0] = n
    return g

def rows5(g: list[list[int]]) -> list[list[int]]:
    h = [r[:] for r in g]
    k = h[:]
    if h and h[0]:
        h[0][0] = 1
    return k

def rows7(n: int) -> list[list[int]]:
    r = [1, 2]
    g = [r for _ in range(3)]
    g[0][0] = n
    return g

def rows9(xs: list[int], n: int) -> list[list[int]]:
    g = []
    ys = list(xs)
    for i in range(3):
        g.append(ys)
    if xs:
        g[0][0] = n
    return g

def rows10(g: list[list[int]]) -> list[list[int]]:
    h = [r[:] for r in g]
    k = h + [[1]]
    k[0][0] = 5
    return h

def rows11(n: int) -> list[list[int]]:
    g = [[1, 2] for _ in range(2)] * 2
    g[0][0] = n
    return g
'''


# How deep they go into themselves shows, up to Python's limit and past it.
DEEP = '''
import functools
def fact(n: int) -> int: return n if n == 1 else (n * fact(n - 1)) % 1000007
def down(n: int) -> int: return 0 if n <= 0 else down(n - 1)
def even(n: int) -> bool: return True if n == 0 else odd(n - 1)
def odd(n: int) -> bool: return False if n == 0 else even(n - 1)
def gen(n: int) -> int: return 1 if n < 1 else sum(gen(n - 1) for _ in range(1))
def inner(n: int) -> int:
    def go(k):
        if k == 0: return 1
        return go(k - 2) + 1
    return go(n)
def cached(n: int, level: int) -> int:
    @functools.cache
    def go(k: int) -> int:
        if k == 0: return level
        return go(k - 1) % 97 + 1
    return go(n)
def fill(xs: list[int], i: int) -> None:
    if i == len(xs): return
    xs[i] += 1
    fill(xs, i + 1)
def caught(n: int) -> int:
    try:
        return down(n) + fact(n)
    except RecursionError:
        return -5
def flood(d: dict[int, int], n: int) -> dict[int, int]:
    d[n] = 1
    return flood(d, n - 1) if n else d
def level(level: int) -> int: return level if level < 5 else level_(level - 1)
def level_(n: int) -> int: return level(n - 1)
def above(n: int) -> int: return down(n) + 1
def top(n: int) -> int: return above(n) * 2 if n > 0 else inner(n)
def with_one_inside(n: int) -> int:
    def go(k: int) -> int: return down(k)
    return go(n) + n
'''


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class DraftOrder(unittest.TestCase):
    def test_work_and_sharing(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "m.py").write_text(FINE + SHARED)
            run("prime", root / "m.py", root / "port")
            out = run("draft", root / "port", "--seed", 5).stdout
            for name in re.findall(r"^def (\w+)", FINE, re.M):
                with self.subTest(name):
                    self.assertRegex(out, rf"█ m\.{name} +drafted, \d+ inputs")
            for name, why in REFUSED.items():
                with self.subTest(name):
                    self.assertRegex(out, rf"░ m\.{name} +can't translate {re.escape(why)}")
            # Lines are as far in as their braces.
            text = (root / "port/src/m.blood").read_text()
            self.assertIn("\n        for i in 0..(xs.len().to_i64() + 1) {\n            if (py.at(xs, i)? == n) {\n                found_1 = true\n", text)
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 6).stdout)


    def test_how_deep(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "m.py").write_text(DEEP)
            run("prime", root / "m.py", root / "port")
            # The last depth that goes well differs by one for each function in between.
            config = json.loads((root / "port/paint.json").read_text())
            config["domains"] = {f"m.{name}": {"n": {"range": [980, 1010]}} for name in ("down", "above", "top", "with_one_inside")}
            (root / "port/paint.json").write_text(json.dumps(config))
            self.assertIn("15 of 15 unwritten functions drafted", run("draft", root / "port", "--seed", 5).stdout)
            self.assertIn("15 painted, 0 differ", run("check", root / "port", "--seed", 6).stdout)

    def test_numbers_that_outgrow_64_bits(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "m.py").write_text("""def bit(n: int, at: int) -> bool:
    return n & (1 << abs(at)) != 0

def mean(xs: list[int]) -> float:
    total = 1
    for x in xs:
        total *= x
    return total / 2

def order(a: int, n: int) -> int:
    for i in range(1, n):
        if pow(a, i) % n == 1:
            return i
    return -1

def kept(n: int) -> int:
    return 1 if 2 ** -abs(n) < 1 else 0

def greedy(n: int) -> list[int]:
    return [n] * (10 ** 12) if n > 5 else [n]
""")
            run("prime", root / "m.py", root / "port")
            config = json.loads((root / "port/paint.json").read_text())
            config["domains"] = {"m.kept": {"n": {"range": [0, 900]}}}
            (root / "port/paint.json").write_text(json.dumps(config))
            out = run("draft", root / "port", "--seed", 5).stdout
            self.assertRegex(out, r"▓ m\.bit +drafted, only for numbers from -20 to 20, as larger ones outgrow 64 bits: ")
            self.assertRegex(out, r"█ m\.order +drafted, \d")  # without the power itself
            self.assertRegex(out, r"\n\d of 5 unwritten functions drafted and matching the original, [12] matching only for the smaller numbers that are in paint.json now, ")
            self.assertRegex(out, r"░ m\.kept +translated, but it differs")  # what the user says stays
            self.assertRegex(out, r"m\.greedy +drafted, .*skipped")
            domains = json.loads((root / "port/paint.json").read_text())["domains"]
            self.assertEqual((domains["m.kept"], domains["m.bit"]), ({"n": {"range": [0, 900]}}, {"n": {"range": [-20, 20]}, "at": {"range": [-20, 20]}}))
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 6).stdout)


if __name__ == "__main__":
    unittest.main()
