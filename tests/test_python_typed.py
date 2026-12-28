"""Types from .pyi files, docstrings and returned values: python3 -m unittest discover tests."""
import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

MORE = '''"""A module."""
from collections.abc import Sequence
Size = int


def told(x: float, names):
    """
    >>> told(1, ["a"])
    'a'
    """
    if x > 0:
        return names[0]
    return 0


def count(xs, wanted=1):
    """How often.

    >>> count([1, 2, 1])
    2
    >>> row = [3, 4]
    >>> count(row, wanted=5)
    0
    """
    return sum(1 for x in xs if x == wanted)


def scaled(xs, by=None):
    """
    >>> scaled(range(3))
    [0, 1, 2]
    >>> scaled([1, 2], 3)
    [3, 6]
    """
    return [x * (by or 1) for x in xs]


def mixed(x):
    """
    >>> mixed(1)
    1
    >>> mixed("a")
    'a'
    """
    return x


def computed(x):
    """
    >>> computed(open("f").read())
    1
    """
    return 1


def falls(w: int):
    if w < 0:
        return 0


def either(w: int, x: float):
    if w < 0:
        return 0
    return x


def last(xs, default):
    out = default
    for x in xs:
        out = x
    return out


def sized(n, s):
    return n


def written(xs: list, d: dict):
    """
    >>> written([1.5], {"a": 1})
    """
    return len(xs) + len(d)


class Point:
    def __init__(self, x):
        self.x = x

    def moved(self, by):
        return self.x + by
'''

STUB = '''from typing import Iterable, Sequence, TypeVar, overload
from sizes import Size
_T = TypeVar("_T")
_U = TypeVar("_U")
def told(x: int, names: "list[int]") -> int: ...
@overload
def last(xs: Iterable[_T]) -> _T: ...
@overload
def last(xs: Iterable[_T], default: _U) -> _T | _U: ...
def sized(n: Size, s: Sequence[int]) -> int: ...
def scaled(nothing: str) -> str: ...
class Point:
    x: int
    def __init__(self, x: int) -> None: ...
    def moved(self, by: int) -> int: ...
'''


class PythonTyped(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name)
        (self.root / "lib").mkdir()
        (self.root / "lib/more.py").write_text(MORE)

    def facts(self):
        out = subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "facts", str(self.root / "lib")], capture_output=True, text=True, check=True).stdout
        return {f["name"]: ([p["kind"] for p in f["params"]], f["returns"], f["typed"]) for f in json.loads(out)["functions"]}

    def test_examples_and_results(self):
        f = self.facts()
        self.assertEqual(f["count"], (["Vec<i64>", "i64"], "i64", "its doctests"))
        self.assertEqual(f["scaled"], (["Vec<i64>", "Option<i64>"], "Vec<i64>", "its doctests"))
        self.assertEqual(f["told"], (["f64", "Vec<str>"], "str", "its doctests"))
        self.assertEqual(f["written"], (["Vec<f64>", "Map<str, i64>"], "i64", "its doctests and what it returns"))
        self.assertEqual(f["falls"], (["i64"], "Option<i64>", "what it returns"))
        self.assertEqual(f["either"], (["i64", "f64"], "", ""))  # an int or a float
        self.assertEqual([f["mixed"][0], f["computed"][0], f["last"][0]], [[""], [""], ["", ""]])

    def test_pyi(self):
        (self.root / "lib/more.pyi").write_text(STUB)
        f = self.facts()
        self.assertEqual(f["told"], (["f64", "Vec<i64>"], "i64", "more.pyi"))  # the annotation in the source stays
        self.assertEqual(f["last"], (["Vec<i64>", "i64"], "i64", "more.pyi"))
        self.assertEqual(f["sized"][0], ["", "Vec<i64>"])  # Size is something else in the module
        self.assertEqual(f["scaled"][2], "its doctests")
        self.assertEqual(f["Point_moved"][:2], (["more.Point{x: i64}", "i64"], "i64"))
        (self.root / "lib/more.pyi").write_text("def told(:")
        self.assertEqual(self.facts()["count"][2], "its doctests")

    def test_output(self):
        run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
        self.assertIn("more.count(Vec<i64>, i64) -> i64  (types from its doctests)", run("scan", self.root / "lib"))
        run("prime", self.root / "lib", self.root / "port")
        self.assertIn("of the original; types from its doctests\npub fn count(", (self.root / "port/src/more.blood").read_text())
        for out in run("draft", self.root / "port", "--seed", 3, "--cases", 60), run("check", self.root / "port", "--seed", 4, "--cases", 60):
            self.assertRegex(out, r"█ more.count .*; types from its doctests\n")


if __name__ == "__main__":
    unittest.main()
