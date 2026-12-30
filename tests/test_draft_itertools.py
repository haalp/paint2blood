"""Python drafts of groupby, tee, islice, deque(maxlen=), itemgetter, zip(strict=True) and results that are tuples of any length: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

SOURCE = '''
from __future__ import annotations
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from itertools import chain, compress, filterfalse, groupby, islice, repeat, tee
from operator import getitem, itemgetter, sub


def lengths(xs: list[int]) -> list[tuple[int, int]]:
    return [(k, len(list(g))) for k, g in groupby(xs)]


def firsts(xs: list[int], key: Callable[[int], int] | None = None) -> list[int]:
    out = []
    for k, group in groupby(xs, key):
        out.append(list(group)[0])
    return out


def twice_read(xs: list[int]) -> int:
    n = 0
    for _, group in groupby(xs):
        n += len(list(group))
        n += len(list(group))
    return n


def is_same(xs: list[int]) -> bool:
    groups = groupby(xs)
    for _ in groups:
        for _ in groups:
            return False
        return True
    return True


def triples(xs: Iterable[int]) -> Iterator[tuple[int, int, int]]:
    a, b, c = tee(xs, 3)
    next(c, None)
    next(c, None)
    next(b, None)
    return zip(a, b, c)


def steps(xs: Iterable[int]) -> Iterator[int]:
    a, b = tee(xs)
    try:
        first = [next(b)]
    except StopIteration:
        return iter([])
    return chain(first, map(sub, b, a))


def batches(xs: Iterable[int], n: int) -> Iterator[tuple[int, ...]]:
    if n < 1:
        raise ValueError(n)
    it = iter(xs)
    while part := tuple(islice(it, n)):
        yield part


def windows(xs: Iterable[int], n: int) -> Iterator[tuple[int, ...]]:
    last = deque(maxlen=n)
    for x in xs:
        last.append(x)
        if len(last) == n:
            yield tuple(last)


def moving(xs: Iterable[int], n: int, step: int) -> Iterator[tuple[int, ...]]:
    it = iter(xs)
    last = deque(islice(it, n), maxlen=n)
    yield tuple(last)
    more = map(last.append, chain(it, (0,) * n))
    for _ in islice(more, step, None, step):
        yield tuple(last)


def pieces(xs: Iterable[int]) -> Iterator[tuple[int, ...]]:
    seq = tuple(xs)
    for n in range(1, len(seq) + 1):
        parts = map(slice, range(len(seq)), range(n, len(seq) + 1))
        yield from map(getitem, repeat(seq), parts)


def turned(rows: list[list[int]]) -> list[tuple[int, ...]]:
    return list(zip(*rows, strict=True))


def ordered(xs: list[int], back: bool, key: Callable[[int], int] | None = None) -> list[int]:
    return sorted(xs, key=key, reverse=back)


def at(xs: Iterable[int], n: int, other: int = 7) -> int:
    return next(islice(xs, n, None), other)


def count(xs: Iterable[int]) -> int:
    return sum(compress(repeat(1), zip(xs)))


def fresh(xs: Iterable[int]) -> Iterator[int]:
    seen = set()
    for x in filterfalse(seen.__contains__, xs):
        seen.add(x)
        yield x


def by_second(xs: list[tuple[int, int]]) -> list[int]:
    return list(map(itemgetter(0), sorted(xs, key=itemgetter(1))))


def placed(xs: list[int], x: int, start: int) -> int:
    return xs.index(x % 5, start) if x > 0 else 0


def shares(n: int, xs: Iterable[int]) -> list[Iterator[int]]:
    if n < 1:
        raise ValueError(n)
    seq = tuple(xs)
    return [iter(seq[i::n]) for i in range(n % 9)]
'''


class Itertools(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/m.py").write_text(SOURCE)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 100)
            for name in ("lengths", "firsts", "is_same", "triples", "steps", "batches", "windows", "moving", "pieces", "turned", "ordered", "at", "count", "fresh", "by_second", "placed", "shares"):
                self.assertRegex(out, rf"█ m.{name} ")
            self.assertRegex(out, r"░ m.twice_read .*a call to groupby")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
