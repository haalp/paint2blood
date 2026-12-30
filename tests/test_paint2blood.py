"""End-to-end tests: python3 -m unittest discover tests. They need blood on PATH.

The unit tests are in Blood: run `blood test` in the repository root.
"""
import json, os, pathlib, re, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
IGNORE = shutil.ignore_patterns(".blood", "painted", "__pycache__")

FORMULAS = """
import math

def distance(x1: float, y1: float, x2: float, y2: float) -> float:
    return ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5

def compound(p: float, rate: float, n: int) -> float:
    return p * (1 + rate / 100) ** n

def decay(t: float, k: float) -> float:
    return math.exp(-k * t / 1000) + math.pow(abs(t), 0.3)

def info(p: float) -> float:
    return math.log(abs(p) + 1) + math.log(abs(p) + 2, 10)

def mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)
"""


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class Adapter(unittest.TestCase):
    def facts(self, code):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "m.py")
            path.write_text(code)
            out = subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "facts", str(path)],
                                 capture_output=True, text=True, check=True).stdout
            return {f["name"]: f for f in json.loads(out)["functions"]}

    def test_types(self):
        f = self.facts("from typing import Optional\ndef f(a: 'int | None', b: list[list[str]], c: Optional[bool], d: dict) -> float: ...\n")["f"]
        self.assertEqual([p["kind"] for p in f["params"]], ["Option<i64>", "Vec<Vec<str>>", "Option<bool>", ""])
        self.assertEqual(f["returns"], "f64")

    def test_type_variables_are_ints_where_an_int_is_allowed(self):
        head = """from enum import Enum
from typing import Any, Protocol, TypeVar
class Comparable(Protocol):
    def __lt__(self, other: Any) -> bool: ...
class Sized(Protocol):
    def __len__(self) -> int: ...
T = TypeVar("T")
Item = TypeVar("Item", bound="Comparable")
Number = TypeVar("Number", int, float)
Text = TypeVar("Text", str, bytes)
Choice = TypeVar("Choice", bound="Enum")
Length = TypeVar("Length", bound=Sized)
Truth = TypeVar("Truth", bound=bool)
"""
        for name in ("T", "Item", "Number", "'T'"):
            f = self.facts(f"{head}def f(xs: list[{name}], x: {name}) -> dict[str, {name}]: ...\n")["f"]
            self.assertEqual([*(p["kind"] for p in f["params"]), f["returns"], f["trouble"], f["uses"]], ["Vec<i64>", "i64", "Map<str, i64>", "", []], name)
        for name, why in (("Text", "it is one of str, bytes"), ("Choice", "its bound is Enum"), ("Length", "its bound is Sized"), ("Truth", "its bound is bool")):
            f = self.facts(f"{head}def f(xs: list[{name}]) -> int: ...\n")["f"]
            self.assertEqual((f["params"][0]["kind"], f["trouble"]), ("", f"its type variable {name} can't be an int: {why}"))
        if sys.version_info >= (3, 12):
            f = self.facts(head + "def f[A: Comparable, B: Sized, *C](x: A) -> A: ...\ndef g[B: Sized](x: B) -> int: ...\ndef h(x: A) -> int: ...\n")
            self.assertEqual((f["f"]["params"][0]["kind"], f["f"]["trouble"]), ("i64", ""))
            self.assertIn("its bound is Sized", f["g"]["trouble"])
            self.assertEqual(f["h"]["params"][0]["kind"], "")  # another function's variable

    def test_sequences_and_sets(self):
        head = "import typing\nfrom collections.abc import Collection, Iterable, Iterator, MutableSequence, Sequence\nfrom typing import Set\n"
        for text, kind in {"Sequence[float]": "Vec<f64>", "MutableSequence[int]": "Vec<i64>", "Iterable[tuple[int, str]]": "Vec<(i64, str)>",
                           "Collection[Sequence[int]] | None": "Option<Vec<Vec<i64>>>", "typing.Sequence[int]": "Vec<i64>", "Iterator[int]": "",
                           "set[int]": "Set<i64>", "Set[str]": "Set<str>", "set[float]": "", "frozenset[int]": "", "Sequence": "", "list": ""}.items():
            self.assertEqual(self.facts(f"{head}def f(x: {text}) -> int: ...\n")["f"]["params"][0]["kind"], kind, text)
        self.assertEqual(self.facts("def f(x: Sequence[int]) -> int: ...\n")["f"]["params"][0]["kind"], "")  # not known to be a list

    def test_uses(self):
        for body, what in {"global g; g = 1": "outer", "yield x": "generator", "import os": "import",
                           "x.append(1)": "mutates", "x[0] = 1": "mutates", "x[0][1] = 1": "mutates", "return os.name": "module",
                           "return state": "variable", "return LIMIT": "constant", "return open": "builtin",
                           "return g(x)": "function"}.items():
            f = self.facts(f"import os\nstate = LIMIT = 1\ndef g(x): ...\ndef f(x):\n {body}\n")["f"]
            self.assertIn(what, [u["what"] for u in f["uses"]], body)


class Command(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name, "textkit")
        shutil.copytree(ROOT / "examples/python", self.root, ignore=IGNORE)
        self.port = self.root / "port"
        self.original = self.root / "textkit.py"
        self.source = self.port / "src/textkit.blood"

    def sabotage(self, old, new):
        text = self.source.read_text()
        self.assertEqual(text.count(old), 1, old)
        self.source.write_text(text.replace(old, new))

    def test_scan(self):
        out = run("scan", self.original).stdout
        self.assertIn("░ textkit.first_above(Vec<i64>, i64) -> Option<i64>", out)
        self.assertIn("· textkit.roll: depends on random", out)
        self.assertLess(out.index("textkit.gcd("), out.index("textkit.simplify("))
        self.assertIn("12 of 14", out)

    def test_example_is_painted(self):
        done = run("check", self.port, "--all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("12 painted, 0 differ", done.stdout)
        self.assertIn("93% painted", (self.port / "map.svg").read_text())
        self.assertTrue((self.port / "card.png").read_bytes().startswith(b"\x89PNG"))

    def test_wrong_ports_are_caught(self):
        for name, old, new in (
                ("floor_mod", "return rest + b", "return rest"),
                ("fibonacci", "for _i in 1..n", "for _i in 0..n"),
                ("clamp", 'if low > high { fail paint.Raise { kind: "ValueError" } }', ""),
                ("clamp", 'if low > high { fail paint.Raise { kind: "ValueError" } }',
                 'if low > high { fail paint.Raise { kind: "TypeError" } }'),
                ("is_palindrome", "codes[n - 1 - i]", "codes[n - i]"),
                ("overlap", "Span { start, end }", "Span { start, end: b.end }"),
                ("run_lengths", "run = 0\n        }", "run = 1\n        }")):
            with self.subTest(name):
                kept = self.source.read_text()
                self.sabotage(old, new)
                done = run("check", self.port, "--seed", 7)
                self.source.write_text(kept)
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertRegex(done.stdout, rf"✗ textkit\.{name} ")

    def test_crash_and_hang_name_the_input(self):
        self.sabotage("    if x < low { return low }", "    if x > 300 { return low / (x - x) }\n    if x < low { return low }")
        self.sabotage("    let x = magnitude(a)\n", "    let x = magnitude(a)\n    while a == 2 { x = magnitude(a) }\n")
        out = run("check", self.port, "--timeout", 2).stdout
        self.assertRegex(out, r"✗ textkit\.clamp .*clamp\(\d+, .*crashed")
        self.assertRegex(out, r"✗ textkit\.gcd .*gcd\(2, .*no reply in 2s")
        self.assertRegex(out, r"✗ textkit\.simplify ")
        self.assertRegex(out, r"█ textkit\.mean ")

    def test_dull_and_oversized_results_are_not_painted(self):
        self.original.write_text(self.original.read_text()
                                 + "\ndef same(x: int) -> int:\n    return 7\n\ndef huge(x: int) -> int:\n    return 10 ** 30 + x\n"
                                 + "\ndef lies(x: int) -> int:\n    return x / 1\n")
        run("prime", self.original, self.port)
        text = self.source.read_text()
        for name in ("same", "huge", "lies"):
            head, tail = text.split(f"pub fn {name}(x: i64)", 1)
            text = head + f"pub fn {name}(x: i64)" + tail.replace('fail paint.Raise { kind: "Unpainted" }', "7", 1)
        self.source.write_text(text)
        done = run("check", self.port)
        for name in ("same", "huge", "lies"):
            self.assertRegex(done.stdout, rf"▒ textkit\.{name} ")
        self.assertEqual(done.returncode, 1)

    def test_prime_keeps_bodies(self):
        before = self.source.read_text()
        self.assertIn("Wrote 0 stubs", run("prime", self.original, self.port).stdout)
        self.assertEqual(self.source.read_text(), before)

    def test_changed_original_is_noticed(self):
        self.original.write_text(self.original.read_text().replace("return a % b", "return a % b + 1"))
        self.assertRegex(run("check", self.port).stdout, r"✗ textkit\.floor_mod ")

    def test_new_function_starts_bare(self):
        self.original.write_text(self.original.read_text() + "\ndef match(type: int) -> int:\n    return type\n")
        self.assertRegex(run("check", self.port).stdout, r"░ textkit\.match ")
        self.assertEqual(run("check", self.port, "--all").returncode, 1)

    def test_new_package_with_several_modules(self):
        src = pathlib.Path(self.dir.name, "pkg")
        (src / "sub").mkdir(parents=True)
        (src / "app.py").write_text("def one(x: int) -> int:\n    print('noise')\n    return x + 1\n\ndef two(x: int) -> int:\n    return x\n")
        (src / "sub/deep.py").write_text("def two(s: str, f: float) -> str:\n    return s\n")
        port = pathlib.Path(self.dir.name, "out")
        self.assertIn("Wrote 2 stubs", run("prime", src, port).stdout)
        done = run("check", port)
        self.assertIn("2 not written", done.stdout, done.stderr)

    def test_mistakes_are_explained(self):
        config = self.port / "paint.json"
        config.write_text(config.read_text().replace("textkit.fibonacci", "textkit.fibonaci"))
        self.assertIn("unknown function or argument: textkit.fibonaci", run("check", self.port).stderr)
        self.assertIn("does not exist", run("scan", self.root / "nothing").stderr)
        self.assertIn("run prime first", run("check", self.root).stderr)
        self.assertIn("unknown option --sed", run("check", self.port, "--sed", 1).stderr)
        self.assertEqual(run().returncode, 2)

    def test_bench_times_painted_functions(self):
        done = run("bench", self.port, "--cases", 40)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(done.stdout, r"textkit\.gcd +[\d.]+ [nu]s +[\d.]+ [nu]s +[\d.]+x")


class Worth(unittest.TestCase):
    LIBRARY = """import functools

def slow(n: int) -> int:
    return sum(i * i % 7 for i in range(n))

def around(n: int) -> int:
    return slow(n) + 1

def shout(n: int) -> int:
    print("noise", n)
    return around(n)

@functools.singledispatch
def kept(n: int) -> int:
    return slow(n)

def deep(n: int) -> int:
    return 0 if n == 0 else deep(n - 1) + slow(300)

def idle(n: int) -> int:
    return n

class Box:
    def open(self, n):
        return slow(n)
"""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name)
        (self.root / "lib").mkdir()
        (self.root / "lib/m.py").write_text(self.LIBRARY)

    def worth(self, script, *args, src="lib"):
        (self.root / "go.py").write_text(script)
        return run("worth", self.root / src, "--", self.root / "go.py", *args)

    def test_the_table(self):
        done = self.worth("""import sys
sys.path.insert(0, sys.path[0] + "/lib")
import m
if __name__ == "__main__":
    assert sys.argv[1:] == ["--seed", "x"]
    for _ in range(20): m.shout(20000)
    m.kept(20000); m.Box().open(20000); m.deep(100)
    sys.exit(0)
""", "--seed", "x")
        self.assertEqual(done.returncode, 0, done.stderr)
        out = done.stdout
        self.assertNotIn("noise", out)
        self.assertRegex(out, r"m\.slow +[\d.]+% +122 +[\d.]+ \w+ +can be painted: at most [\d.]+x faster overall")
        self.assertRegex(out, r"m\.shout +[\d.]+% +20 .* uses print")
        self.assertRegex(out, r"m\.kept +[\d.]+% +1 .* has a decorator")
        self.assertRegex(out, r"m\.(Box\.)?open +[\d.]+% +1 .* isn't at the top level of its file")
        self.assertRegex(out, r"m\.deep +[\d.]+% +101 .* can be painted")
        self.assertNotIn("m.idle", out)
        shares = [float(x) for x in re.findall(r"^m\.\S+ +([\d.]+)%", out, re.M)]
        self.assertEqual(shares, sorted(shares, reverse=True))
        self.assertLess(max(shares), 100)
        self.assertRegex(out.splitlines()[-1], r"^Start with m\.slow: ")

    def test_nothing_worth_it(self):
        self.assertIn("None is worth porting: the script called no function", self.worth("print(1)\n").stdout)
        out = self.worth("import sys, time\nsys.path.append(sys.path[0] + '/lib')\nimport m\nm.idle(1)\ntime.sleep(0.2)\n").stdout
        self.assertRegex(out.splitlines()[-1], r"^None is worth porting: without m\.idle, .* only 1\.00x faster")

    def test_a_script_inside_the_project(self):
        (self.root / "lib/m.py").write_text(self.LIBRARY + "\nif __name__ == '__main__':\n    slow(200000)\n")
        done = run("worth", self.root / "lib/m.py", "--", self.root / "lib/m.py")
        self.assertIn("Start with m.slow", done.stdout, done.stderr)

    def test_failures_are_explained(self):
        for script, why in (("print('noise')\nraise ValueError('bad day')\n", "ValueError: bad day"), ("import sys\nsys.exit(3)\n", "exit code 3"),
                            ("import sys\nsys.exit('no data')\n", "no data"), ("def f(:\n", "SyntaxError"),
                            ("import os\nos._exit(0)\n", "stopped its process")):
            with self.subTest(why):
                done = self.worth(script)
                self.assertEqual((done.returncode, done.stdout), (1, ""))
                self.assertIn(why, done.stderr)
                self.assertNotIn("noise", done.stderr)
                self.assertNotIn("adapters/python.py", done.stderr)
        self.assertIn("there is no script python", run("worth", self.root / "lib", "--", "python", "go.py").stderr)
        self.assertIn("needs a script to run", run("worth", self.root / "lib").stderr)
        self.assertIn("only for Python for now", run("worth", ROOT / "examples/go", "--", "main.go").stderr)


class Types(unittest.TestCase):
    LIBRARY = """def scale(xs, by):
    return [x * by for x in xs]

def half(n):
    if n < 0:
        raise ValueError(n)
    return n // 2

def close(a, b):
    return abs(a - b) < 0.5

def digits(n):
    return len(str(n))

def ratio(a: int, b: int):
    return 0 if b == 0 else a / b

def first(xs, default=None):
    return xs[0] if xs else default

def size(xs):
    return len(xs)

def pick(table, key):
    return table[key]

def flag(on):
    return not on

def noisy(n):
    print("noise", n)
    return n

def grow(xs):
    xs.append(1)
    return xs

def unused(n):
    return n

def written(n: int) -> int:
    return n

def odd(f, n):
    return f(n)

def half_written(name: str, n) -> str:
    return name * n

def ends(xs):
    return xs[0], xs[-1]

def nobody(x):
    raise KeyError(x)

def deep(n):
    return 0 if n == 0 else 1 + deep(n - 1)

def refuses(n):
    if not isinstance(n, int):
        raise TypeError
    return n
"""
    SCRIPT = """import sys
sys.path.insert(0, sys.path[0] + "/lib")
import m
assert sys.argv[1:] == ["--seed", "x"]
print(m.scale([1, 2], 3), m.scale([], 3))
assert m.half(9) == 4
try: m.half(-1)
except ValueError: pass
m.close(1, 1.25); m.close(2.5, 7)
m.digits(1); m.digits(1.5)
m.ratio(1, 2); m.ratio(1, 0)
m.first([1, 2]); m.first([], 5); m.first([3], None)
m.size([]); m.size([])
m.pick({"a": 1.5}, "a")
m.flag(True); m.flag(1)
m.noisy(1); m.written(1); m.odd(abs, 1); m.half_written("a", 2)
xs = [1]
assert m.grow(xs) is xs and xs == [1, 1]
m.ends(list(range(100000)))
try: m.nobody("a")
except KeyError: pass
assert m.deep(900) == 900
m.refuses(1)
try: m.refuses("a")
except TypeError: pass
for i in range(1000): m.flag(1)
"""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name)
        (self.root / "lib").mkdir()
        self.source, self.out, self.port = self.root / "lib/m.py", self.root / "seen.json", self.root / "port"
        self.source.write_text(self.LIBRARY)

    def learn(self, script=SCRIPT, *args):
        (self.root / "go.py").write_text(script)
        return run("types", self.root / "lib", "--out", self.out, "--", self.root / "go.py", *args)

    def test_what_is_learned(self):
        done = self.learn(self.SCRIPT, "--seed", "x")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.source.read_text(), self.LIBRARY)
        out = done.stdout
        for line in (r"░ m\.scale +xs: list\[int\], by: int, return: list\[int\]; from 2 calls", r"░ m\.half +n: int, return: int; from 2 calls",
                     r"░ m\.close +a: float, b: float, return: bool; from 2 calls", r"· m\.digits +.*argument n was int and float, and it doesn't treat them the same",
                     r"· m\.ratio +the result was int and float", r"░ m\.first +xs: list\[int\], default: int \| None, return: int; from 3 calls",
                     r"· m\.size +return: int; argument xs was only an empty list", r"░ m\.pick +table: dict\[str, float\], key: str, return: float",
                     r"· m\.flag +return: bool; argument on was bool and int; from the first 200 calls", r"· m\.noisy +n: int, return: int; can't be painted: uses print",
                     r"░ m\.grow +xs: list\[int\]; from 1 call", r"· m\.unused +it wasn't called", r"· m\.odd +.*argument f was a value of class builtin_function_or_method",
                     r"░ m\.half_written +n: int; from 1 call\n", r"░ m\.ends +xs: list\[int\], return: tuple\[int, int\]", r"· m\.nobody +x: str; none of its calls returned",
                     r"· m\.refuses +return: int; argument n was int and str"):
            self.assertRegex(out, line)
        self.assertNotIn("noise", out)
        self.assertNotIn("m.written", out)
        self.assertRegex(out, r"10 of 19 functions can be painted with them, 1 without")
        kept = json.loads(self.out.read_text())["observed types"]
        self.assertEqual(kept["m.half"], {"n": "int", "return": "int"})
        self.assertNotIn("m.unused", kept)

    def test_a_port_remembers_them(self):
        self.source.write_text("def half(n):\n    return n // 2\n\ndef twice(n: float):\n    return n + n\n\ndef shout(s: str) -> str:\n    return s + '!'\n")
        self.learn("import sys\nsys.path.insert(0, sys.path[0] + '/lib')\nimport m\nm.half(3); m.twice(2); m.twice(5)\n")
        self.assertIn("2 of 3 functions can be painted", run("scan", self.source).stdout)
        scanned = run("scan", self.source, "--types", self.out).stdout
        self.assertIn("░ m.half(i64) -> i64", scanned)
        self.assertIn("░ m.twice(f64) -> f64", scanned)  # with whole numbers for floats it still gives floats
        self.assertIn("Wrote 3 stubs", run("prime", self.source, self.port, "--types", self.out).stdout)
        self.out.unlink()
        self.assertIn("3 of 3 unwritten functions drafted", run("draft", self.port, "--seed", 5).stdout)
        self.assertIn("3 painted, 0 differ", run("check", self.port).stdout)
        self.assertIn("Wrote 0 stubs for 3 functions", run("prime", self.source, self.port).stdout)
        done = run("wire", self.port, "half", "--slower")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        asked = "import sys; sys.path.insert(0, sys.argv[1]); import m; print(m.half(9), m.half(9.5), hasattr(m.half, '__paint2blood__'))"
        self.assertEqual(subprocess.run([sys.executable, "-c", asked, str(self.root / "lib")], capture_output=True, text=True).stdout, "4 4.0 True\n")
        self.assertIn("3 painted, 0 differ", run("check", self.port).stdout)

    def test_a_port_from_an_earlier_version(self):
        """One function whose types are read in another way now is left out, and the others are still checked."""
        self.source.write_text("def half(n: float) -> float:\n    return n / 2\n\ndef next_one(n: int) -> int:\n    return n + 1\n")
        self.assertIn("Wrote 2 stubs", run("prime", self.source, self.port).stdout)
        self.assertIn("2 of 2 unwritten functions drafted", run("draft", self.port, "--seed", 5).stdout)
        file = self.port / "src/m.blood"
        text = file.read_text()
        self.assertIn("pub fn half(n: f64) -> f64", text)
        file.write_text(text.replace("pub fn half(n: f64) -> f64", "pub fn half(n: str) -> str").replace("n / 2.0", "n.clone()"))
        done = run("check", self.port)
        self.assertIn("the port has it as (n: str) -> str, and its types are read as (n: f64) -> f64 now", done.stdout, done.stderr)
        self.assertIn("1 painted, 0 differ", done.stdout)
        self.assertEqual(done.returncode, 0)

    def test_annotations_that_leave_something_open(self):
        self.source.write_text("""from collections.abc import Iterable, Sequence
from typing import Any, List

def total(xs: list) -> int:
    return sum(xs)

def ends(xs: Sequence, sizes: dict[str, Any]) -> tuple:
    return xs[0], sizes["a"]

def rows(m: List[list]) -> list:
    return [row[0] for row in m]

def both(a: set, b: set[int]) -> set:
    return a & b

def count(xs: Iterable) -> int:
    return len(xs)

def nothing(xs: list = None) -> int:
    return 0 if xs is None else len(xs)

def real(x: float, xs: list[Any]) -> bool:
    return x in xs

def wrong(x: Any) -> list:
    return (x, x)

def closed(x: "list[int]") -> int:
    return x[0]

def order(a: set[int]) -> list[int]:
    return [x for x in a]

def pushes(xs: list) -> list:
    xs.append(0)
    return xs
""")
        done = self.learn("""import sys
sys.path.insert(0, sys.path[0] + "/lib")
import m
m.total([1, 2]); m.ends([1.5], {"a": "b"}); m.rows([[1], [2]]); m.both({1, 2}, {2}); m.count("abc"); m.nothing(); m.nothing([1])
m.real(1, [1.5]); m.wrong(1); m.closed(["a"]); m.pushes([1])
""")
        out = done.stdout
        for line in (r"░ m\.total +xs: list\[int\]; from", r"░ m\.ends +xs: list\[float\], sizes: dict\[str, str\], return: tuple\[float, str\]", r"░ m\.rows +m: list\[list\[int\]\], return: list\[int\]",
                     r"░ m\.both +a: set\[int\], return: set\[int\]", r"░ m\.count +xs: str;", r"· m\.nothing +argument xs was list\[int\] \| None, which doesn't go with list;",
                     r"░ m\.real +xs: list\[float\]", r"· m\.wrong +x: int; the result was tuple\[int, int\], which doesn't go with list;", r"░ m\.pushes +xs: list\[int\];"):
            self.assertRegex(out, line, done.stderr)
        self.assertNotIn("m.closed", out)
        self.assertIn("Wrote 9 stubs", run("prime", self.source, self.port, "--types", self.out).stdout)
        drafted = run("draft", self.port, "--seed", 5).stdout
        for name in ("total", "ends", "rows", "both", "count", "real", "closed", "pushes"):
            self.assertRegex(drafted, rf"█ m\.{name} ")
        self.assertRegex(drafted, r"░ m\.order +can't translate going over a set, whose order varies")

    def test_new_types_for_an_old_port(self):
        self.source.write_text("def half(n):\n    return n // 2\n\ndef same(n: int) -> int:\n    return n\n")
        run("prime", self.source, self.port)
        config = json.loads((self.port / "paint.json").read_text())
        self.assertNotIn("types", config)
        config["domains"] = {"m.same": {"n": {"range": [0, 9]}}}
        (self.port / "paint.json").write_text(json.dumps(config))
        self.learn("import sys\nsys.path.insert(0, sys.path[0] + '/lib')\nimport m\nm.half(3)\n")
        self.assertIn("Wrote 1 stubs for 2 functions", run("prime", self.source, self.port, "--types", self.out).stdout)
        config["types"] = {"m.half": {"n": "int", "return": "int"}}
        self.assertEqual(json.loads((self.port / "paint.json").read_text()), config)

    def test_an_input_over_a_megabyte(self):
        self.source.write_text("def size(s: str) -> int:\n    return len(s)\n")
        run("prime", self.source, self.port)
        config = json.loads((self.port / "paint.json").read_text())
        config["domains"] = {"m.size": {"s": {"values": ["a" * n for n in range(20)] + ["a" * 1_100_000]}}}
        (self.port / "paint.json").write_text(json.dumps(config))
        self.assertRegex(run("draft", self.port, "--seed", 5).stdout, r"█ m\.size ")

    def test_annotations_win(self):
        self.source.write_text("def half(n: float):\n    return n / 2\n\ndef same(n) -> str:\n    return n\n")
        self.out.write_text('{"observed types": {"m.half": {"n": "int", "return": "float"}, "m.same": {"n": "str", "return": "int"}, "m.gone": {"n": "int"}}}')
        out = run("scan", self.source, "--types", self.out).stdout
        self.assertIn("░ m.half(f64) -> f64", out)
        self.assertIn("░ m.same(str) -> str", out)

    def test_doctests(self):
        self.source.write_text('def half(n):\n    """\n    >>> half(4)\n    2\n    >>> half(5)\n    "wrong"\n    """\n    return n // 2\n')
        (self.root / "lib/broken.py").write_text("import nothing_like_this\n")
        done = run("types", self.root / "lib", "--doctests", "--out", self.out)
        self.assertIn("░ m.half   n: int, return: int; from 2 calls", done.stdout, done.stderr)
        self.assertIn("no doctests from broken: ModuleNotFoundError", done.stderr)

    def test_a_type_that_stays_unknown(self):
        self.source.write_text('class Thing:\n    pass\n\nTHING = Thing()\n\ndef half(n, thing: Thing = THING) -> int:\n    """\n    >>> half(4)\n    2\n    """\n    return n // 2\n')
        done = run("types", self.root / "lib", "--doctests", "--out", self.out)
        self.assertRegex(done.stdout, r"m\.half +n: int; can.t be painted: argument thing has a missing or unsupported type; from 1 call", done.stderr)

    def test_mistakes_are_explained(self):
        lib = self.root / "lib"
        self.assertIn("needs a script to run, or --doctests", run("types", lib).stderr)
        self.assertIn("there is no script python", run("types", lib, "--", "python").stderr)
        self.assertIn("only for Python", run("types", ROOT / "examples/go", "--doctests").stderr)
        self.assertIn("ValueError: bad day", self.learn("raise ValueError('bad day')\n").stderr)
        self.assertFalse(self.out.exists())
        self.out.write_text('{"compilerOptions": {}}')
        self.assertIn("is not a file that paint2blood types wrote", self.learn("print(1)\n").stderr)
        self.assertEqual(self.out.read_text(), '{"compilerOptions": {}}')
        self.assertIn("is not a file that paint2blood types wrote", run("scan", lib, "--types", self.out).stderr)
        self.out.write_text('{"observed types": {"m.f": {"n": "int"}}}')
        self.assertIn("--types is for scan and prime", run("check", self.port, "--types", self.out).stderr)
        self.source.write_text("def f(n: int) -> int:\n    return n\n")
        self.assertIn("there is nothing to learn", self.learn("print(1)\n").stdout)


class Draft(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name)
        self.port = self.root / "port"

    def prime(self, code, name="m.py"):
        self.original = self.root / name
        self.original.write_text(code)
        done = run("prime", self.original, self.port)
        self.assertEqual(done.returncode, 0, done.stderr)

    def draft(self, *options):
        done = run("draft", self.port, "--seed", 5, *options)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def body(self, name):
        text = (self.port / "src/m.blood").read_text()
        return text.split(f"pub fn {name}(", 1)[1].split("{\n", 1)[1].split("\n}", 1)[0]

    def test_files_of_a_killed_run(self):
        self.prime("def one(n: int) -> int:\n    return n + 1\n")
        script = 'mkdir -p "$TMPDIR/paint2blood-$$/draft/src"; echo "not Blood" > "$TMPDIR/paint2blood-$$/draft/src/left.blood"; exec "$0" draft "$1" --seed 5'
        done = subprocess.run(["sh", "-c", script, str(ROOT / "paint2blood"), str(self.port)], capture_output=True, text=True, env={**os.environ, "TMPDIR": str(self.root)})
        self.assertIn("1 of 1 unwritten functions drafted and matching", done.stdout, done.stderr)

    def test_most_of_the_example_is_drafted(self):
        self.prime((ROOT / "examples/python/textkit.py").read_text(), "textkit.py")
        shutil.copy(ROOT / "examples/python/port/paint.json", self.port)
        config = json.loads((self.port / "paint.json").read_text())
        (self.port / "paint.json").write_text(json.dumps({**config, "source": "../textkit.py"}))
        out = self.draft()
        # Python's integers can grow past 64 bits on the way; the port written by hand avoids the last step.
        self.assertRegex(out, r"█ textkit\.fibonacci .*with 128 bits inside")
        self.assertIn("12 of 12 unwritten functions drafted and matching the original, 0 drafted but not checked", out)
        # Another seed, and the ordinary check.
        self.assertIn("12 painted, 0 differ, 0 too few inputs, 0 not written", run("check", self.port, "--seed", 9).stdout)
        self.assertIn("Every function already has a body", self.draft())

    def test_python_corners(self):
        self.prime((ROOT / "tests/tricks.py").read_text(), "tricks.py")
        out = self.draft()
        for line in out.splitlines():
            if " tricks." in line:
                self.assertRegex(line, r"^░ .* can't translate" if ".bad_" in line else r"^█ .* drafted, \d+ inputs")
        self.assertIn("39 of 44", out)

    def test_your_bodies_are_kept(self):
        self.prime("def mine(x: int) -> int:\n    return x + 1\n\ndef other(x: int) -> int:\n    return mine(x) * 2\n")
        source = self.port / "src/m.blood"
        wrong = "    // mine, and wrong\n    return x + 2"
        source.write_text(source.read_text().replace('    fail paint.Raise { kind: "Unpainted" }', wrong, 1))
        out = self.draft()
        self.assertEqual(self.body("mine"), wrong)
        # What calls it is compared as it is, so it differs too.
        self.assertRegex(out, r"░ m\.other .*it differs: other\(")
        self.assertIn("Unpainted", self.body("other"))

    def test_what_differs_goes_back_to_a_stub_with_its_callers(self):
        self.prime("def big(x: int) -> int:\n    return 1 if 2 ** -abs(x) < 1 else 0\n\ndef calls(x: int) -> int:\n    return big(x) * 0 + x\n\n"
                   "def closure(x: int) -> int:\n    f = lambda y: y\n    return f(x)\n\ndef fine(x: int) -> int:\n    return x * 3\n")
        out = self.draft()
        self.assertRegex(out, r"░ m\.big .*translated, but it differs: big\(")
        self.assertRegex(out, r"░ m\.calls .*calls m\.big, which has no body yet")
        self.assertRegex(out, r"░ m\.closure .*can't translate a lambda")
        self.assertRegex(out, r"█ m\.fine ")
        self.assertIn("1 of 4 unwritten functions drafted and matching the original, 0 drafted but not checked, 3 left as stubs", out)
        for name in ("big", "calls", "closure"):
            self.assertEqual(self.body(name), '    fail paint.Raise { kind: "Unpainted" }')
        self.assertIn("1 painted, 0 differ, 0 too few inputs, 3 not written", run("check", self.port).stdout)

    def test_inexact_floats_need_a_tolerance(self):
        self.prime("import math\n\ndef wave(x: float) -> int:\n    return int(math.sin(x) * 4 + math.exp(x / 1000))\n\n"
                   "def total(xs: list[float]) -> float:\n    return sum(xs)\n")
        self.assertRegex(self.draft(), r"░ m\.wave .*set a tolerance in paint\.json")
        config = self.port / "paint.json"
        config.write_text(config.read_text().replace('"tolerance": 0', '"tolerance": 1e-9'))
        self.assertIn("1 of 1 unwritten", self.draft())

    def test_float_formulas_match_to_the_last_digit(self):
        self.prime(FORMULAS)
        out = self.draft()
        exact = json.loads(subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "digits"], capture_output=True, text=True).stdout)["powers"]
        for name in re.findall(r"def (\w+)", FORMULAS):
            with self.subTest(name):
                if exact or name == "mean":
                    self.assertRegex(out, rf"█ m\.{name} ")
                else:
                    self.assertRegex(out, rf"▓ m\.{name} .*within 1e-9|░ m\.{name} .*set a tolerance in paint\.json")
        self.assertIn(" 0 differ", run("check", self.port, "--seed", 8, "--cases", 3000).stdout)

    def test_too_few_inputs_are_counted_apart(self):
        self.prime("def same(x: int) -> int:\n    return 7\n\ndef slow(x: int) -> int:\n    while x % 2 == 0:\n        pass\n    return x\n")
        out = self.draft("--timeout", 2)
        self.assertRegex(out, r"▒ m\.same .*not checked: every input gives")
        self.assertRegex(out, r"▒ m\.slow .*not checked: the original took over 2s")
        self.assertIn("0 of 2 unwritten functions drafted and matching the original, 2 drafted but not checked", out)

    def test_answers_that_take_too_much_room(self):
        self.prime("def big(n: int) -> list[int]:\n    return [n] * (n % 1000 * 500)\n")
        self.assertRegex(self.draft(), r"█ m\.big .*drafted")

    def test_a_failure_leaves_the_port_alone(self):
        self.prime("def f(x: int) -> int:\n    return x\n")
        (self.port / "src/extra.blood").write_text("namespace extra\n\npub fn broken( {\n")
        before = {p: p.read_text() for p in (self.port / "src").iterdir()}
        done = run("draft", self.port)
        self.assertEqual(done.returncode, 1)
        self.assertIn("nothing was drafted", done.stderr)
        self.assertEqual(before, {p: p.read_text() for p in (self.port / "src").iterdir()})
        (self.port / "src/extra.blood").unlink()
        (self.port / "src/py.blood").write_text("namespace py\n")
        self.assertIn("rename yours", run("draft", self.port).stderr)

    def test_a_module_that_cannot_be_imported_is_set_aside(self):
        self.original = self.root / "m.py"
        self.original.write_text("import nowhere\n\ndef f(x: int) -> int:\n    return x\n")
        self.assertIn("nothing to paint", run("prime", self.original, self.port).stderr)


class Scan(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_typescript_writes_through_a_pattern(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "a.ts")
            path.write_text("export function swap(a: number[]): number[] { [a[0], a[1]] = [a[1], a[0]]; return a }\n"
                            "export function set(a: number[]): number { ({ x: a[0] } = { x: 3 }); return a[0] }\n"
                            "export function fine(a: number, b: number): number { [a, b] = [b, a]; return a - b }\n")
            out = run("scan", path).stdout
        self.assertIn("░ a.swap(Vec<f64>) -> Vec<f64>\n", out)  # it gives back the array itself
        self.assertIn("░ a.set(Vec<f64>) -> (f64, Vec<f64>)", out)
        self.assertIn("░ a.fine(f64, f64) -> f64", out)

    @unittest.skipUnless(shutil.which("go"), "needs go")
    def test_two_names_that_become_one(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d, "src")
            root.mkdir()
            (root / "go.mod").write_text("module m\n\ngo 1.21\n")
            (root / "a.go").write_text("package m\n\nfunc Twice(n int) int { return n * 2 }\n\nfunc twice(n int) int { return n + n }\n\n"
                                       "func HTTPGet(n int) int { return n }\n\nfunc HttpGet(n int) int { return n + 1 }\n")
            done = run("prime", root, pathlib.Path(d, "port"))
            self.assertEqual(done.returncode, 0, done.stderr)
            out = run("scan", root).stdout
            self.assertIn("░ m.twiceInner(i64) -> i64\n", out)  # the one that isn't exported
            self.assertIn("gets the same Blood name as", out)

    @unittest.skipUnless(shutil.which("go"), "needs go")
    def test_files_behind_build_tags_are_left_out(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d, "src")
            root.mkdir()
            (root / "go.mod").write_text("module m\n\ngo 1.21\n")
            (root / "a.go").write_text("package m\n\nfunc Twice(n int) int { return n * 2 }\n")
            (root / "gen.go").write_text("//go:build generate\n\npackage main\n\nfunc Thrice(n int) int { return n * 3 }\n")
            (root / "b_plan9.go").write_text("package m\n\nfunc Plan(n int) int { return n * 9 }\n")
            done = run("prime", root, pathlib.Path(d, "port"))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("Wrote 1 stubs for 1 functions", done.stdout)

    @unittest.skipUnless(shutil.which("go"), "needs go")
    def test_a_module_for_an_older_go(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d, "src")
            root.mkdir()
            (root / "go.mod").write_text("module m\n\ngo 1.16\n")
            (root / "a.go").write_text("package m\n\nfunc Twice(n int) int { return n * 2 }\n")
            port = pathlib.Path(d, "port")
            self.assertIn("Wrote 1 stubs", run("prime", root, port).stdout)
            self.assertIn("1 of 1 unwritten functions drafted", run("draft", port).stdout)

    def test_a_new_port_names_the_blood_that_is_installed(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "a.py").write_text("def f(n: int) -> int:\n    return n\n")
            other = root / "blood"
            other.write_text('#!/bin/sh\necho "blood 9.8.7 (#abc)"\n')
            other.chmod(0o755)
            run("scan", root / "a.py")  # so that the tool itself is built with the real one
            done = subprocess.run([str(ROOT / "paint2blood"), "prime", str(root / "a.py"), str(root / "port")], capture_output=True, text=True, env={**os.environ, "BLOOD": str(other)})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn('toolchain: "9.8.7"', (root / "port/package.blood").read_text())

    def test_a_package_with_folders_named_like_pythons_own_modules(self):
        """`math` and `string` are taken before the project is looked at, so its modules go by their full names."""
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d, "lib")
            for folder in ("", "math", "string"):
                (root / folder).mkdir()
                (root / folder / "__init__.py").write_text("")
            (root / "math/half.py").write_text("import math\n\ndef half(n: int) -> int:\n    return math.floor(n / 2)\n")
            (root / "string/twice.py").write_text("import string\n\ndef twice(s: str) -> str:\n    return s + string.digits\n")
            port = pathlib.Path(d, "port")
            self.assertIn("Wrote 2 stubs for 2 functions", run("prime", root, port).stdout)
            self.assertIn("math.half", run("draft", port).stdout)
            self.assertIn("2 painted, 0 differ", run("check", port).stdout)


class Languages(unittest.TestCase):
    """Each example port is right, and a change to it is caught."""

    CASES = {
        "go": ("kit", 7, [("MinMax", "(low, high)\n}", "(high, low)\n}"),
                          ("checksum", ".wrapping_mul(16_777_619)", ".wrapping_mul(16_777_617)"),
                          ("ParsePort", "n > 65_535", "n > 65_536"),
                          ("Largest", "let best = xs[0]", "if xs.is_empty() { return 0 }\n    let best = xs[0]"),
                          ("RunLengths", "j - i < 255", "j - i < 9")]),
        "typescript": ("kit", 8, [("tally", "+ 1.0) }\n    counts", "+ 1.0) }\n    counts.remove(\"b\")\n    counts"),
                                  ("truncate", "used += 1\n        }\n        out", "}\n        out"),
                                  ("toHex", 'kind: "RangeError"', 'kind: "Error"'),
                                  ("roundHalfUp", ">= 0.5", "> 0.5"),
                                  ("average", "return .None", "return .Some(0.0)")]),
        "rust": ("lib", 8, [("bump", "minor: v.minor + 1, patch: 0", "minor: v.minor + 1, patch: v.patch"),
                            ("mix", "y >> 27", "y >> 28"), ("parse_hex", "n > 4_294_967_295", "n > 4_294_967_294"),
                            ("window_sum", "xs[i] +", "(if i < xs.len() { xs[i] } else { 0 }) +"),
                            ("most_common", "> longest", ">= longest")]),
    }

    def test_languages(self):
        for language, (module, count, faults) in self.CASES.items():
            if not shutil.which({"go": "go", "typescript": "node", "rust": "cargo"}[language]):
                continue
            with self.subTest(language), tempfile.TemporaryDirectory() as d:
                root = pathlib.Path(d, language)
                shutil.copytree(ROOT / "examples" / language, root, ignore=IGNORE)
                before = sorted(p for p in root.rglob("*") if "port" not in p.parts)
                done = run("check", root / "port", "--all")
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn(f"{count} painted, 0 differ", done.stdout)
                self.assertEqual(before, sorted(p for p in root.rglob("*") if "port" not in p.parts))
                source = root / f"port/src/{module}.blood"
                text = source.read_text()
                for name, old, new in faults:
                    self.assertEqual(text.count(old), 1, old)
                    source.write_text(text.replace(old, new))
                    self.assertRegex(run("check", root / "port", "--seed", 3).stdout, rf"✗ {module}\.{name} ")

    @unittest.skipUnless(shutil.which("cargo"), "needs cargo")
    def test_rust_function_that_needs_its_crate_is_set_aside(self):
        with tempfile.TemporaryDirectory() as d:
            src = pathlib.Path(d, "a.rs")
            src.write_text("use other::Extra;\npub fn f(x: i64) -> i64 { x.extra() }\npub fn g(x: i64) -> i64 { f(x) }\npub fn h(x: i64) -> i64 { x + 1 }\n")
            port = pathlib.Path(d, "port")
            self.assertIn("Wrote 1 stubs", run("prime", src, port).stdout)
            out = run("check", port).stdout
            self.assertRegex(out, r"· a\.f .*doesn't compile on its own")
            self.assertRegex(out, r"· a\.g .*calls f, which can't be painted")


if __name__ == "__main__":
    unittest.main()
