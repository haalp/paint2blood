"""operator, itertools and methods with a name of their own in Python drafts: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

PLAIN = '''
from collections.abc import Callable
import operator
from itertools import dropwhile, filterfalse, islice, repeat, starmap, takewhile
from math import comb, perm
from operator import mul


def dot(a: list[int], b: list[int]) -> int:
    return sum(map(mul, a, b))


def products(a: list[int], b: list[int]) -> list[int]:
    return list(starmap(operator.add, zip(a, b)))


def scaled(xs: list[int], y: int) -> list[int]:
    return list(map(mul, xs, repeat(y)))


def distinct(xs: list[int]) -> list[int]:
    seen = set()
    seen_add = seen.add
    out = []
    keep = out.append
    for x in xs:
        if x not in seen:
            seen_add(x)
            keep(x)
    return out


def take(xs: list[int], n: int) -> list[int]:
    return list(islice(xs, n))


def middle(xs: list[int], a: int) -> list[int]:
    return list(islice(xs, a, None))


def head(xs: list[int]) -> list[int]:
    return list(takewhile(lambda x: x > 0, xs))


def tail(xs: list[int]) -> list[int]:
    return list(dropwhile(lambda x: x > 0, xs))


def odd(xs: list[int]) -> list[int]:
    return list(filterfalse(lambda x: x % 2, xs))


def pool(xs: list[int], i: int) -> int:
    items = tuple(xs)
    return items[i] + len(items)


def same(xs: list[int], ys: list[int]) -> bool:
    items = tuple(xs)
    return items == ys


def once(xs: list[int]) -> int:
    it = iter(xs)
    total = 0
    for x in it:
        total += x
    return total


def chosen(n: int, k: int) -> int:
    return comb(n, k) + perm(min(n, 9), k)


def less(a: int, b: int) -> bool:
    return operator.lt(a, b) and operator.not_(a)


def kept(xs: list[int], pred: "Callable[[int], object] | None" = None) -> list[int]:
    return list(filter(pred, xs))
'''


class Plain(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/plain.py").write_text(PLAIN)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 150)
            for name in "dot products scaled distinct take middle head tail odd pool once chosen less kept".split():
                self.assertRegex(out, rf"█ plain.{name} ")
            self.assertNotRegex(out, r"[█▒] plain.same ")  # a tuple is never equal to a list
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 200))


if __name__ == "__main__":
    unittest.main()
