"""Lists that only one name has, and infinity among whole numbers, in Python drafts: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

SHARED = '''from collections.abc import Iterator
def rows(n: int, row: list[int]) -> list[list[int]]:
    out = [[0] for _ in range(max(n % 5, 1))]
    out[0] = same(row)
    out[0].append(1)
    return out + [row]


def same(row: list[int]) -> list[int]:
    return row


def groups(xs: list[int]) -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for x in xs:
        if x in out:
            out[x].append(x)
        else:
            out[x] = [x]
    return out


def twice(row: list[int]) -> list[list[int]]:
    out = [row, row]
    out[0].append(1)
    return out


def hidden(rows: list[list[int]], x: int) -> list[list[int]]:
    out = [x for x in rows]
    if out:
        out[0].append(1)
    return out


def least(xs: list[int]) -> int:
    best = float("inf")
    for x in xs:
        if x < best:
            best = x
    return best if best != float("inf") else -1


def largest(xs: list[int]) -> int:
    best = -float("inf")
    for x in xs:
        best = max(best, x * 2)
    return best


def halves(xs: list[int]) -> int:
    best = float("inf")
    for x in xs:
        best = min(best, x / 2)
    return best


def primes(numbers: list[int]) -> Iterator[int]:
    larger = (n for n in numbers if n > 1)
    for i in (n for n in larger if n < 50):
        if all(i % j for j in range(2, i)):
            yield i


def closure(graph: list[list[int]]) -> list[list[int]]:
    width = min([len(graph), *map(len, graph)])
    out = [[graph[i][j] for j in range(width)] for i in range(width)]
    for i in range(width):
        out[i][i] = 1
    return out


def step(row: list[int]) -> list[int]:
    out = []
    for x in row:
        out.append(x + 1)
    return out


def grid(size: int, count: int) -> list[list[int]]:
    out = [[0] * (size % 5) for _ in range(count % 7)]
    for i in range(1, len(out)):
        out[i] = step(out[i - 1])
        out[i].append(i)
    return out
'''


class Shared(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/shares.py").write_text(SHARED)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 150)
            for name in "groups least largest primes closure step grid".split():
                self.assertRegex(out, rf"█ shares.{name} ")
            for name in "rows twice hidden halves".split():  # two names have the list, or it isn't a whole number
                self.assertNotRegex(out, rf"[█▓▒] shares.{name} ")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 200))


if __name__ == "__main__":
    unittest.main()
