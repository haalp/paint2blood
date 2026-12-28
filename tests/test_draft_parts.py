"""Parts of lists that get other values, := in conditions, and yes or no made of other things: python3 -m unittest discover tests."""
import pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

PARTS = '''
def sieve(n: int) -> list[int]:
    if n <= 2 or n > 5000:
        return []
    flags = [True] * n
    for i in range(3, n, 2):
        if flags[i]:
            flags[i ** 2 :: 2 * i] = [False] * len(range(i ** 2, n, 2 * i))
    return [2] + [i for i in range(3, n, 2) if flags[i]]


def stepped(xs: list[int], ys: list[int], a: int, b: int, step: int) -> list[int]:
    out = xs[:]
    out[a:b:step] = ys
    return out


class History:
    def __init__(self, size: int) -> None:
        self.items = [0] * size

    def push(self, x: int) -> int:
        self.items[1:] = self.items[:-1]
        self.items[0] = x
        return sum(self.items)


def either(a: bool, b: bool) -> bool:
    a |= b
    return a & (not b) ^ (a | b)


def found(xs: list[int]) -> int:
    if (n := len(xs)) > 3 and n < 9:
        return n
    if not (m := n * 2):
        return -1
    return m


def pair(x: int) -> tuple[int, int]:
    if x < 0:
        raise ValueError(x)
    return x, x


def checked(x: int) -> int:
    if pair(x) and x > 3:
        return 1
    return 0


def shapes(a: list[int], b: list[int]) -> bool:
    both = (len(a), 1) + (2, len(b))
    return both[0] == both[3]


class Row:
    def __init__(self, items: list[int]) -> None:
        error = TypeError("a row needs items")
        if not items:
            raise error
        if items[0] < 0:
            raise error
        self.items = items


def lasting(xs: list[bool], i: int) -> bool:
    out = True
    out |= xs[i]
    return out
'''


class Parts(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/parts.py").write_text(PARTS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 200)
            for name in "sieve stepped either found pair checked lasting shapes Row_new History_new History_push".split():
                self.assertRegex(out, rf"█ parts.{name} ")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
