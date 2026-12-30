"""Python drafts without optional arguments whose type has no counterpart, functions with a cache, and cycle, zip_longest, takewhile, prod and bit_length: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

SOURCE = '''
from __future__ import annotations
from functools import lru_cache
from itertools import cycle, takewhile, zip_longest
from math import prod

nothing = object()


def one(xs: list[int], wrong: Exception | None = None, *, least: int = 0) -> int:
    if len(xs) != 1:
        if wrong is not None:
            raise wrong
        raise ValueError(xs)
    return max(xs[0], least)


def middle(xs: list[int], wrong: type[Exception] | None = None, other: int = 5) -> int:
    if wrong and not xs:
        raise wrong
    return xs[len(xs) // 2] if xs else other


def first(xs: list[int], default=nothing) -> int:
    for x in xs:
        return x
    if default is nothing:
        raise ValueError("nothing")
    return default


def asked(xs: list[int], wrong: Exception | None = None) -> int:
    if wrong is not None:
        raise wrong
    return len(xs)


def asks(xs: list[int]) -> int:
    return asked(xs, wrong=ValueError("x"))


@lru_cache(maxsize=None)
def tribonacci(n: int) -> int:
    return n % 9 if n < 3 else tribonacci(n % 15 - 1) + tribonacci(n % 15 - 2) + 1


def coded(key: list[int], text: list[int]) -> list[int]:
    return [k ^ c for k, c in zip(cycle(key), text)]


def rest(xs: list[int]) -> int:
    return prod(xs) % 1000


def pairs(a: list[int], b: list[int]) -> list[tuple[int, int]]:
    return list(zip_longest(a, b, fillvalue=0))


def digits(a: list[int], b: list[int]) -> int:
    out = 0
    for x, y in zip_longest(a[:9], b[:9]):
        out = out * 3 + (1 if x is None else 2 if y is None else x - y)
    return out


def rising(a: list[int], b: list[int]) -> int:
    return sum(takewhile(lambda x: x < 500, map(abs, a))) + len(b)


def bits(n: int) -> int:
    return n.bit_length() + (-n).bit_length()
'''


class Without(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/m.py").write_text(SOURCE)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 100)
            for name in ("tribonacci", "coded", "rest", "pairs", "digits", "rising", "bits"):
                self.assertRegex(out, rf"█ m.{name} ")
            for name, gone in (("one", "wrong"), ("middle", "wrong"), ("first", "default")):
                self.assertRegex(out, rf"▓ m.{name} .*for calls without {gone}")
            self.assertIn("7 of 10 unwritten functions drafted and matching the original, 3 matching only for calls without some optional arguments, 0 drafted but not checked, 0 left as stubs", out)
            self.assertNotIn("m.asked", out)  # another function gives it what has no counterpart
            self.assertIn("only for calls without wrong", (root / "port/src/m.blood").read_text())
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
