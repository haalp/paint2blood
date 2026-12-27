"""Names for types and `int | float` in Python: python3 -m unittest discover tests."""
import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class PythonTypes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name)
        (self.root / "lib").mkdir()

    def write(self, **files):
        for name, text in files.items():
            (self.root / f"lib/{name}.py").write_text(text)

    def facts(self):
        out = subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "facts", str(self.root / "lib")], capture_output=True, text=True, check=True).stdout
        return {f["name"]: f for f in json.loads(out)["functions"]}

    def test_names_for_types(self):
        self.write(shapes="Row = list[int]\nMatrix = list[Row]\n", m="""from typing import Any, NewType, TypeAlias, Union
from shapes import Matrix
UserId = NewType("UserId", int)
Pair: TypeAlias = "tuple[int, str]"
Tree = list["Tree"]
Number = int | float
Open = list[Any]
def trace(m: Matrix, u: UserId) -> Pair: ...
def tree(t: Tree) -> int: ...
def opened(t: Open) -> int: ...
def total(xs: list[Number], a: Union[int, float], b: Union[int, None]) -> Number: ...
def median(xs: list[int]) -> int | float: ...
def next_id(u: UserId) -> UserId:
    return UserId(u + 1)
""" + ("type Path = list[tuple[int, int]]\ndef path(p: Path) -> int: ...\n" if sys.version_info >= (3, 12) else ""))
        f = self.facts()
        kinds = lambda name: [*(p["kind"] for p in f[name]["params"]), f[name]["returns"]]
        self.assertEqual(kinds("trace"), ["Vec<Vec<i64>>", "i64", "(i64, str)"])
        self.assertEqual([kinds("tree")[0], kinds("opened")[0]], ["", ""])
        self.assertEqual([*kinds("total"), f["total"]["either"], f["trace"]["either"]], ["Vec<f64>", "f64", "Option<i64>", "f64", True, False])
        self.assertIn("its result is an int or a float", f["median"]["trouble"])
        self.assertEqual((kinds("next_id"), f["next_id"]["uses"]), (["i64", "i64"], []))
        if "path" in f:
            self.assertEqual(kinds("path"), ["Vec<(i64, i64)>", "i64"])

    def test_int_or_float(self):
        self.write(m="""from typing import NewType
UserId = NewType("UserId", int)
Number = int | float
def add(a: Number, b: Number) -> Number:
    return a + b
def mean(xs: list[Number]) -> float:
    return sum(xs) / len(xs)
def power(a: Number) -> Number:
    return a ** 9
def kind(a: Number) -> bool:
    return isinstance(a, int)
def shown(a: Number) -> str:
    return str(a)
def count(a: Number) -> int:
    return len(range(a))
def next_id(u: UserId) -> UserId:
    return UserId(u + 1)
""")
        port = self.root / "port"
        run("prime", self.root / "lib", port)
        out = run("draft", port, "--seed", 5).stdout
        for name in ("add", "mean", "power", "next_id"):
            self.assertRegex(out, rf"█ m\.{name} ")
        self.assertRegex(out, r"░ m\.kind +translated, but it takes int or float and treats them differently: kind\(")
        out = run("check", port).stdout
        for name in ("kind", "shown", "count"):
            self.assertRegex(out, rf"· m\.{name} +can't be painted +takes int or float and treats them differently: {name}\(")
