"""Iterators that are used in several places in Python drafts: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

STEPS = '''
from collections.abc import Iterator


def split_at(xs: list[int], most: int) -> Iterator[list[int]]:
    if most == 0:
        yield list(xs)
        return
    buf = []
    it = iter(xs)
    for x in it:
        if x % 3 == 0:
            yield buf
            if most == 1:
                yield list(it)
                return
            buf = []
            most -= 1
        else:
            buf.append(x)
    yield buf


def ends(xs: list[int]) -> Iterator[tuple[bool, bool, int]]:
    it = iter(xs)
    for a in it:
        first = True
        for b in it:
            yield first, False, a
            a = b
            first = False
        yield first, True, a


def differences(xs: list[int]) -> int:
    it = iter(xs)
    last = next(it)
    total = 0
    for x in it:
        total += abs(x - last)
        last = x
    return total


def pairs(xs: list[int]) -> Iterator[int]:
    it = iter(xs)
    for x in it:
        y = next(it, 0)
        yield x * y


def strict(xs: list[int]) -> Iterator[int]:
    it = iter(xs)
    first = next(it)
    yield first
    yield from it


def given(xs: list[int]) -> int:
    it = iter(xs)
    a = next(it, 5)
    return a + helper(it)


def helper(xs: list[int]) -> int:
    return len(xs)


import math
from operator import itemgetter


def least_at(xs: list[int], *, double: bool = False) -> int:
    if double:
        xs = map(lambda x: x * x, xs)
    return min(enumerate(xs), key=itemgetter(1))[0]


def product(xs: list[int], f: list[float]) -> tuple[int, float]:
    return math.prod(x % 7 for x in xs), math.prod(f)
'''


class Steps(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/steps.py").write_text(STEPS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 200)
            for name in "split_at ends differences pairs strict least_at product".split():
                self.assertRegex(out, rf"█ steps.{name} ")
            self.assertNotRegex(out, r"[█▒] steps.given ")  # another function goes on with it
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 500))


if __name__ == "__main__":
    unittest.main()
