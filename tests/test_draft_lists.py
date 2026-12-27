"""End-to-end tests of `draft` on Python's itertools, unpacking with *, module constants and methods of records: python3 -m unittest discover tests."""
import json, pathlib, re, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# All of it must be drafted and match, but for what is named below.
SOURCE = '''
import math, sys, itertools
from dataclasses import dataclass
from itertools import combinations, permutations, product, chain, accumulate, pairwise, repeat
G = 9.80665
rate = 2.5
table = {"a": 1, "b": 2}
words = ["x", "yy", "zzz"]
grown = [1]
grown.append(2)
@dataclass
class Point:
    x: float
    y: float
    tag: str = "p"
    def norm(self) -> float:
        return abs(self.x) + abs(self.y)
    def scaled(self, by: float) -> "Point":
        return Point(self.x * by, self.y * by, self.tag)
    @property
    def double(self) -> float:
        return self.norm() * 2
    def move(self, by: float) -> None:
        self.x += by
class Pair:
    def __init__(self, a: int, b: int = 3) -> None:
        self.a = a
        self.b = b
    def total(self) -> int:
        return self.a + self.b
def far(p: Point, q: Point) -> bool: return p.norm() > q.norm()
def sumn(ps: list[Point]) -> float: return sum(p.double for p in ps)
def scal(p: Point) -> Point:
    q = p.scaled(2.0)
    return q.scaled(q.x)
def pairs(n: int) -> int:
    p = Pair(n)
    return p.total() + Pair(1, 2).total()
def samep(p: Pair, q: Pair) -> bool: return p == q
def pick(p: Pair) -> int: return p.a if p.a == p.b else p.b
def fall(t: float) -> float: return G * t * rate
def look(k: str) -> int: return table[k] + len(words)
def gr(i: int) -> int: return grown[i]
def comb2(xs: list[int]) -> list[tuple[int, int]]: return list(combinations(xs, 2))
def combk(xs: list[int], k: int) -> list[list[int]]: return [list(c) for c in combinations(xs[:6], k)]
def comb3(xs: list[int], t: int) -> bool: return any(a + b == t for a, b in combinations(xs, 2))
def perm(xs: list[int]) -> list[list[int]]: return [list(p) for p in permutations(xs[:4])]
def permk(xs: list[int], k: int) -> list[list[int]]: return [list(p) for p in itertools.permutations(xs[:5], k)]
def prod(a: list[int], b: list[int]) -> list[tuple[int, int]]: return list(product(a, b))
def prodr(n: int) -> int:
    t = 0
    for a, b, c in product(range(n % 5), repeat=3): t += a * b - c
    return t
def prodn(xs: list[int], n: int) -> int: return len(list(product(xs[:3], repeat=n % 4)))
def prods(m: list[list[int]]) -> list[list[int]]: return [list(r) for r in product(*[r[:2] for r in m[:4]])]
def cha(a: list[int], b: list[int]) -> list[int]: return list(chain(a, b))
def chs(m: list[list[int]]) -> int: return sum(chain(*m)) + sum(chain.from_iterable(m))
def acc(xs: list[int]) -> list[int]: return list(accumulate(xs))
def accf(xs: list[float]) -> list[float]: return list(accumulate(xs))
def pw(xs: list[int]) -> bool: return all(a <= b for a, b in pairwise(xs))
def rep(n: int) -> list[int]: return list(repeat(7, n % 20))
def trans(m: list[list[int]]) -> list[list[int]]: return [list(r) for r in zip(*m)]
def trans2(m: list[list[int]]) -> list[list[int]]: return list(map(list, zip(*m)))
def zips(a: list[int], b: list[str]) -> list[tuple[int, str]]: return list(zip(a, b))
def zipd(a: list[str], b: list[int]) -> dict[str, int]: return dict(zip(a, b))
def zipc(a: list[int], b: list[int]) -> int: return sum(x * y for x, y in zip(a, b[1:]))
def zip3(a: list[int]) -> list[tuple[int, int, int]]: return list(zip(a, a[1:], a[2:]))
def enum(xs: list[str]) -> list[tuple[int, str]]: return list(enumerate(xs, 1))
def enumc(xs: list[int]) -> int: return sum(i * x for i, x in enumerate(xs[1:], 2))
def maps(s: list[str]) -> list[int]: return list(map(len, s))
def mapl(xs: list[int]) -> list[int]: return list(map(lambda x: x * 2, xs))
def mapu(xs: list[str]) -> str: return "".join(map(str.upper, xs))
def filt(xs: list[int]) -> list[int]: return list(filter(lambda v: v > 3, xs))
def filn(xs: list[int]) -> list[int]: return list(filter(None, xs))
def mapo(xs: list[int]) -> list[int]: return sorted(map(pairs, xs))
def star(xs: list[int]) -> tuple[int, list[int]]:
    a, *r = xs
    return a, r
def star2(xs: list[int]) -> tuple[int, list[int], int]:
    a, b, *r, c = xs
    return a + b, r, c
def star3(xs: list[int]) -> list[int]: return [1, *xs, 2, *xs[1:]]
def big(n: int) -> int: return min(n, sys.maxsize) + 0
def consts(x: float) -> float: return x * math.pi + math.e - math.tau
def flatd(d: dict[str, list[int]]) -> list[tuple[str, int]]: return [(k, v) for k, vs in d.items() for v in vs]
def bits(n: int) -> tuple[int, int]: return n.bit_length(), n.bit_count()
def where(s: str) -> int: return s.index("a") + "xyz".index("z")
def starts(s: str) -> bool: return s.startswith(("a", "ab", "  "))
def keys(xs: list[int]) -> dict[int, int]: return dict.fromkeys(xs, 7)
def turn(t: tuple[int, int, int], i: int) -> int: return t[i] + t[i % 3]
def weight(x: int) -> int: return x % 7
def heavy(xs: list[int]) -> tuple[list[int], int]: return sorted(xs, key=weight, reverse=True), max(xs, key=weight)
def three(xs: list[int]) -> int:
    a, b, c = (x * 2 for x in xs[:3])
    return a + b * c
def forever(n: int) -> int:
    while 1:
        n += 3 * 4
        if n > 0: return n + (2 ** 5) * (10 * 10)
def rowof(i: int) -> int: return [((1, 2), 3), ((4, 5), 6)][i][1]
def mk(n: int) -> dict[int, int]: return {i * j: i for i in range(n % 6) for j in range(3) if i != j}
'''
REFUSED = {"gr": None, "Point_move": None, "samep": "comparing values that may be records without equality"}


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class DraftLists(unittest.TestCase):
    def test_lists_and_methods(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "m.py").write_text(SOURCE)
            scan = run("scan", root / "m.py").stdout
            self.assertIn("░ m.Point_scaled(m.Point, f64) -> m.Point", scan)
            self.assertIn("· m.gr: reads the module variable grown", scan)
            run("prime", root / "m.py", root / "port")
            out = run("draft", root / "port", "--seed", 5).stdout
            for name in re.findall(r"^def (\w+)", SOURCE, re.M) + ["Point_norm", "Point_scaled", "Point_double", "Pair_total"]:
                with self.subTest(name):
                    if name not in REFUSED:
                        self.assertRegex(out, rf"█ m\.{name} +drafted, \d+ inputs")
                    elif REFUSED[name]:
                        self.assertRegex(out, rf"░ m\.{name} +can't translate {REFUSED[name]}")
            self.assertTrue((root / "port/src/pylists.blood").exists())
            self.assertIn("pub fn point_norm(this: ", (root / "port/src/m.blood").read_text())
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 6).stdout)

    def test_which_classes_are_records(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "m.py")
            path.write_text("""class Kept:
    def __init__(self, a: int) -> None:
        self.a = a
    def get(self) -> int:
        return self.a
class Works:
    def __init__(self, a: int) -> None:
        self.a = a + 1
class Untyped:
    def __init__(self, a):
        self.a = a
class Counts:
    def __init__(self, a: int) -> None:
        self.a = a
    def __len__(self) -> int:
        return self.a
def f(a: Kept, b: Works, c: Untyped, d: Counts) -> int: ...
""")
            out = subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "facts", str(path)], capture_output=True, text=True, check=True).stdout
            found = {f["name"]: f for f in json.loads(out)["functions"]}
            self.assertEqual([p["kind"] for p in found["f"]["params"]], ["m.Kept{a: i64}", "m.Works{a: i64}", "", "m.Counts{a: i64}"])
            self.assertEqual(sorted(found), ["Counts___len__", "Counts_new", "Kept_get", "Works_new", "f"])


if __name__ == "__main__":
    unittest.main()
