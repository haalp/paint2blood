"""Python functions that yield or return an iterator, as lists: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

GENS = '''import itertools
from collections.abc import Iterator, Iterable


def evens(n: int):
    for i in range(n):
        if i % 2 == 0:
            yield i


def rows(xs: list[int], n: int) -> Iterator[list[int]]:
    row = []
    for x in xs:
        row.append(x)
        if len(row) == n:
            yield row
            row = []
    if row:
        yield row


def shared(n: int) -> Iterator[list[int]]:
    row = [0]
    for i in range(n):
        row.append(i)
        yield row


def orders(xs: list[int]) -> Iterator[list[int]]:
    if len(xs) <= 1 or len(xs) > 5:
        yield xs
        return
    for i in range(len(xs)):
        for rest in orders(xs[:i] + xs[i + 1:]):
            yield [xs[i]] + rest


def endless(n: int) -> Iterator[int]:
    while True:
        yield n
        n += 1


def doubled(xs: list[int]) -> Iterator[int]:
    return (x * 2 for x in xs)


def neighbours(xs: list[int]) -> Iterator[tuple[int, int]]:
    return zip(xs, xs[1:])


def total(n: int) -> int:
    return sum(evens(n))


def pieces(text):
    """
    >>> list(pieces("a-b"))
    ['a', 'b']
    """
    yield from text.split("-")


def failing(xs: list[int]) -> Iterator[int]:
    for x in xs:
        if x < 0:
            raise ValueError(x)
        yield 10 // x


def seen(xs: Iterable[int]) -> Iterable[int]:
    return iter(sorted(xs))


def caller(n: int):
    """
    >>> next(learned([1]))
    1
    """
    return [x + 1 for x in evens(n)]


def learned(xs):
    """
    >>> list(learned([1, 2]))
    [1, 2]
    """
    for x in xs:
        yield x
'''


class Generators(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/gens.py").write_text(GENS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            self.assertIn("gens.endless: ", run("scan", root / "lib"))
            run("prime", root / "lib", root / "port")
            stub = (root / "port/src/gens.blood").read_text()
            self.assertIn("types from its doctests; a list of all that it yields\npub fn learned(xs: Vec<i64>) -> Vec<i64>", stub)
            self.assertIn("types from what it yields; a list of all that it yields\npub fn evens(", stub)
            out = run("draft", root / "port", "--seed", 3, "--cases", 150)
            for name in "evens rows orders doubled neighbours total pieces failing caller learned".split():
                self.assertRegex(out, rf"█ gens.{name} ")
            self.assertNotRegex(out, r"[█▒] gens.shared ")  # its rows are one list, which goes on changing
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 200))
            wired = run("wire", root / "port")
            self.assertRegex(wired, r"█ gens.total ")
            self.assertNotRegex(wired, r"█ gens.evens ")  # its caller may want one value at a time
            learned = run("types", root / "lib", "--doctests", "--out", root / "types.json")
            self.assertNotIn("Traceback", learned)


if __name__ == "__main__":
    unittest.main()
