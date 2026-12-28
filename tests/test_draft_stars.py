"""Python functions with *args and keyword-only arguments: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

STARS = '''
def total(*xs: int) -> int:
    return sum(xs)


def scaled(xs: list[int], *, by: int = 2, shift: int) -> list[int]:
    return [x * by + shift for x in xs]


def joined(first: str, *more: str, gap: str = "-") -> str:
    return gap.join((first, *more))


def learned(*rows, start=0):
    """
    >>> learned([1, 2], [3])
    3
    >>> learned([1], start=4)
    5
    """
    return start + sum(len(r) for r in rows)


def caller(xs: list[int], a: str) -> str:
    n = total(1, *xs) + total() + total(*xs) + scaled(xs or [1], shift=1)[0]
    return joined(a, "b", str(n), gap="+") + joined(a)


def grows(*rows: list[int]) -> int:
    rows[0].append(1)
    return len(rows[0])


def options(a: int, **more: int) -> int:
    return a


def each(*xs: int):
    for x in xs:
        yield x + 1
'''


class Stars(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/stars.py").write_text(STARS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            seen = run("scan", root / "lib")
            self.assertIn("stars.grows: changes what is in *rows", seen)
            self.assertIn("stars.options: uses **kwargs", seen)
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 150)
            for name in "total scaled joined learned caller each".split():
                self.assertRegex(out, rf"█ stars.{name} ")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 200))
            wired = run("wire", root / "port", "--slower")
            self.assertRegex(wired, r"█ stars.caller ")
            self.assertNotRegex(wired, r"█ stars.(total|joined) ")


if __name__ == "__main__":
    unittest.main()
