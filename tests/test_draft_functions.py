"""Python functions that take functions: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

FUNCS = '''
from collections.abc import Callable, Iterator


def area(f: Callable[[float], float], a: float, b: float, steps: int = 10) -> float:
    if steps < 1 or steps > 100:
        return 0.0
    h, out = (b - a) / steps, 0.0
    for i in range(steps):
        out += f(a + i * h) * h
    return out


def quantify(xs: list[int], pred: Callable[[int], object] | None = None) -> int:
    return sum(1 for x in xs if (pred(x) if pred else x))


def ordered(xs: list[int], key: Callable[[int], int] | None = None) -> list[int]:
    return sorted(xs, key=key)


def folded(xs: list[int], f: Callable[[int, int], int]) -> int:
    out = 0
    for x in xs:
        out = f(out, x)
    return out


def mapped(xs: list[int], f: Callable[[int], int]) -> list[int]:
    return list(map(f, xs))


def split_at(xs: list[int], pred: Callable[[int], bool]) -> Iterator[list[int]]:
    row = []
    for x in xs:
        if pred(x):
            yield row
            row = []
        else:
            row.append(x)
    yield row


def twice(xs: list[int], f: Callable[[int], int]) -> list[int]:
    return mapped(mapped(xs, f), f)


def is_sorted(xs: list[int], key: Callable[[int], int] | None = None, strict: bool = False) -> bool:
    ys = xs if key is None else [key(x) for x in xs]
    return all(a < b if strict else a <= b for a, b in zip(ys, ys[1:]))


def unknown(f: Callable[[str], int]) -> int:
    return f("a")
'''


class Functions(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/funcs.py").write_text(FUNCS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            self.assertIn("funcs.unknown: argument f has a missing or unsupported type", run("scan", root / "lib"))
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 150)
            for name in "area quantify ordered folded mapped split_at twice is_sorted".split():
                self.assertRegex(out, rf"█ funcs.{name} ")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 200))
            self.assertNotIn("█ funcs.", run("wire", root / "port", "--slower"))


if __name__ == "__main__":
    unittest.main()
