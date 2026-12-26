"""End-to-end tests of `draft` on Python functions inside others, and on try: python3 -m unittest discover tests. They need blood on PATH."""
import pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted and match.
FINE = '''
import functools

def distance(a: str, b: str) -> int:
    la = len(a)
    lb = len(b)
    @functools.cache
    def go(i: int, j: int) -> int:
        if i >= la:
            return lb - j
        if j >= lb:
            return la - i
        return min(1 + go(i + 1, j), 1 + go(i, j + 1), int(a[i] != b[j]) + go(i + 1, j + 1))
    return go(0, 0)

def combos(array: list[int], target: int) -> int:
    def count(t: int) -> int:
        if t < 0:
            return 0
        if t == 0:
            return 1
        return sum(count(t - item) for item in array if item > 2)
    return count(target % 12)

def subsets(xs: list[int]) -> list[list[int]]:
    res = []
    xs = xs[:5]
    def back(i: int, path: list[int]) -> None:
        if i == len(xs):
            res.append(path[:])
            return
        back(i + 1, path)
        path.append(xs[i])
        back(i + 1, path)
        path.pop()
    start: list[int] = []
    back(0, start)
    return res

def subsets2(xs: list[int]) -> list[list[int]]:
    res = []
    xs = xs[:5]
    def back(i: int, path: list[int]) -> None:
        if i == len(xs):
            res.append(path)
            return
        back(i + 1, path)
        back(i + 1, path + [xs[i]])
    back(0, [])
    return res

def counter(xs: list[int]) -> int:
    n = 0
    def hit(x: int) -> None:
        nonlocal n
        if x > 0:
            n += 1
    for x in xs:
        hit(x)
    return n

def even(n: int) -> bool:
    def is_even(k: int) -> bool:
        return True if k == 0 else is_odd(k - 1)
    def is_odd(k: int) -> bool:
        return False if k == 0 else is_even(k - 1)
    return is_even(abs(n) % 50)

def memo(n: int) -> int:
    cache2: dict[int, int] = {}
    def fib(k: int) -> int:
        if k < 2:
            return k
        if k in cache2:
            return cache2[k]
        cache2[k] = fib(k - 1) + fib(k - 2)
        return cache2[k]
    return fib(n % 80)

def late(n: int) -> int:
    def f() -> int:
        return total + 1
    total = n
    a = f()
    total = 5
    return a + f()

def parse(s: str) -> int:
    try:
        return int(s)
    except ValueError:
        return -1

def parse2(s: str) -> int:
    try:
        n = int(s, 16)
    except ValueError as e:
        raise ValueError(f"bad {e}") from e
    return n * 2

def pick(d: dict[str, int], k: str) -> int:
    try:
        v = d[k]
    except (KeyError, IndexError):
        v = 7
    return v

def pick2(xs: list[int], i: int) -> int:
    try:
        return xs[i] // xs[0]
    except ZeroDivisionError:
        return 0
    except LookupError:
        return 1

def pick3(xs: list[int], i: int) -> int:
    try:
        return xs[i] // xs[0]
    except Exception:
        return 5

def pick4(xs: list[int], i: int) -> int:
    n = 0
    for x in xs:
        try:
            n += 100 // x
        except ZeroDivisionError:
            continue
    return n

def again(xs: list[int]) -> int:
    try:
        return xs[3]
    except IndexError:
        if len(xs) > 1:
            raise
        return 0

def other(s: str) -> int:
    try:
        return int(s)
    except KeyError:
        return 3

def binary(a: int, b: int) -> str:
    n = max(len(bin(abs(a))), len(bin(abs(b))))
    return f"0b{a & b:0{n}b}" + f"{a:0{n}}" + format(a, "b")
'''

# Reason and source of functions that must be left alone.
REFUSED = {
    "can't translate two names for the value cur, which changes": """
def shared(xs: list[int]) -> list[list[int]]:
    cur: list[int] = []
    out: list[list[int]] = []
    def keep() -> None:
        out.append(cur)
    for x in xs:
        keep()
        cur.append(x)
    return out
""",
    "can't translate a function inside it whose types aren't written": """
def untyped(xs: list[int]) -> int:
    def f(x):
        return x + 1
    return f(len(xs))
""",
    "can't translate try": """
def fin(s: str) -> int:
    try:
        return int(s)
    finally:
        pass
""",
}


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


# Constant tables, which are read where they are written.
TABLES = """DAYS = [31, -28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
NAMES = ["zero", "one", "two", "three"]
RATES = (0.5, 1.5, 2.5)


def days(m: int) -> int:
    return DAYS[m]


def name(i: int) -> str:
    return NAMES[i] + "!"


def pair(i: int) -> int:
    a, b = DAYS[i : i + 2]
    return a * 100 + b


def texts(i: int) -> str:
    a, b = NAMES[i : i + 2]
    return b + a


def middle(xs: list[int], i: int) -> int:
    a, b, c = xs[i : i + 3]
    return a - b + c


def moved(xs: list[int]) -> list[int]:
    a, b = xs[-2:]
    xs2 = [b, a]
    return xs2


def total(ms: list[int]) -> int:
    return sum(DAYS[m % 12] for m in ms)
"""


class DraftInside(unittest.TestCase):
    def test_functions_inside_and_try(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / "m.py").write_text(FINE + "".join(REFUSED.values()))
        done = run("prime", root / "m.py", root / "port")
        self.assertEqual(done.returncode, 0, done.stderr)
        out = run("draft", root / "port", "--seed", 5).stdout
        for name in re.findall(r"^def (\w+)", FINE, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"█ m\.{name} +drafted, \d+ inputs")
        for why, source in REFUSED.items():
            name = re.search(r"def (\w+)", source)[1]
            with self.subTest(name):
                self.assertRegex(out, rf"░ m\.{name} +{re.escape(why)}")
        self.assertIn(" 0 differ", run("check", root / "port", "--seed", 6).stdout)
        # Drafting again leaves what is written alone.
        before = (root / "port/src/m.blood").read_text()
        run("draft", root / "port", "--seed", 7)
        self.assertEqual((root / "port/src/m.blood").read_text(), before)

    def test_tables_are_not_made_again(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "t.py").write_text(TABLES)
            run("prime", root / "t.py", root / "port")
            self.assertIn("7 of 7 unwritten functions drafted", run("draft", root / "port", "--seed", 5).stdout)
            port = (root / "port/src/t.blood").read_text()
            self.assertIn("table_1[from_1 + 1]", port)
            self.assertNotIn("py.ints", port)


if __name__ == "__main__":
    unittest.main()
