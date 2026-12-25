"""End-to-end tests of `wire` and `unwire` on a small Python project: python3 -m unittest tests/test_wire.py"""
import json, os, pathlib, shutil, stat, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

KIT = '''\
#!/usr/bin/env python3
# Comments above the docstring.
"""A small library."""
from __future__ import annotations

import math; LIMIT = 9
from typing import Optional


class Empty(ValueError):
    """Raised with a message that callers read."""


# The digits of a number, added up.
def digits(n: int, base: int = 10) -> int:
    """
    >>> digits(1234)
    10
    >>> digits(n=255, base=16)
    30
    """
    if base < 2:
        raise ValueError(f"base {base} is too small")
    n, out = abs(n), 0
    while n:
        out += n % base
        n //= base
    return out


def grow(n: int, /) -> int:
    out = 1
    for i in range(3):
        out *= n * 1003 + i
    return out


def longest(words: list[str], least: Optional[int] = None) -> str | None:
    out = None
    for w in words:
        if (least is None or len(w) >= least) and (out is None or len(w) > len(out)):
            out = w
    return out


def table(rows: list[list[int]]) -> list[list[int]]:
    out = []
    for row in rows:
        out.append([x + 1 for x in row])
    return out


def spread(xs: list[float]) -> float:
    if not xs:
        raise Empty("no numbers")
    return max(xs) - min(xs)


def halves(xs: list[float], how: float) -> list[float]:
    return [x * how for x in xs]


def odd(xs: list[int]) -> bool:
    return len(xs) % 2 == 1


def squeeze(text: str, mark: str) -> str:
    out = ""
    for c in text:
        if not (c == mark and out.endswith(mark)):
            out += c
    return out


def steps(n: int) -> int:
    return 0 if n <= 0 else steps(n - 2) + 1


def deeper(n: int) -> int:
    return steps(n) + 1


def keep(xs: list[int]) -> list[int]:
    return xs


def pair(a: int, b: int) -> tuple[int, int]:
    return b, a


def digit(n: int) -> int:
    return abs(n) % LIMIT


def cube(n: int) -> int:
    return (n * 10007) ** 3
'''

# Without a docstring or an import, with Windows line ends and no newline at the end.
PLAIN = "def twice(text: str) -> str:\r\n    return text + text\r\n\r\n\r\ndef first(xs: list[int]) -> Optional[int]:\r\n    return xs[0] if xs else None"

BODIES = {
    "digits": """
    if base < 2 { fail paint.Raise { kind: "ValueError" } }
    let rest = if n < 0 { 0 - n } else { n }
    let out: i64 = 0
    while rest > 0 {
        out += rest % base
        rest = rest / base
    }
    out""",
    "grow": "    let out: i64 = 1\n    for i in 0..3 { out = out * (n * 1_003 + i.to_i64()) }\n    out",
    "longest": """
    let out: Option<str> = .None
    let most: i64 = -1
    for w in words {
        let size = std.text.char_count(w).to_i64()
        if least is .Some(l) { if size < l { continue } }
        if size > most {
            most = size
            out = .Some(w.clone())
        }
    }
    out""",
    "table": "    [[x + 1 for x in row] for row in rows]",
    "spread": """
    if xs.is_empty() { fail paint.Raise { kind: "Empty" } }
    let (low, high) = (xs[0], xs[0])
    for x in xs {
        if x < low { low = x }
        if x > high { high = x }
    }
    high - low""",
    "halves": "    [x * how for x in xs]",
    "odd": "    xs.len() % 2 == 1",
    "squeeze": """
    let out = ""
    for c in text.chars() {
        let one = ""
        one.push_char(c)
        if !(one == mark && out.ends_with(mark)) { out.push(one) }
    }
    out""",
    "steps": "    if n <= 0 { 0 } else { steps(n - 2)? + 1 }",
    "deeper": "    steps(n)? + 1",
    "keep": "    xs.clone()",
    "pair": "    (b, a)",
    # Right wherever the result fits 64 bits, and wrong where `check` can't look: it wraps around.
    "cube": "    let m = n * 10_007\n    m.wrapping_mul(m).wrapping_mul(m)",
    "digit": "    (if n < 0 { 0 - n } else { n }) % 9",
    "twice": '    "$text$text"',
    "first": "    if xs.is_empty() { .None } else { .Some(xs[0]) }",
}

TESTS = '''\
import doctest, unittest
from lib import kit, plain

class Kit(unittest.TestCase):
    def test_kit(self):
        self.assertEqual(kit.digits(99), 18)
        self.assertEqual(kit.longest(["a", "bcd", "ef"]), "bcd")
        with self.assertRaisesRegex(kit.Empty, "no numbers"):
            kit.spread([])
        self.assertEqual(plain.twice("ab"), "abab")

    def test_examples(self):
        done = doctest.testmod(kit)
        self.assertEqual((done.failed, done.attempted), (0, 2))
'''

# Every call here must give the same value of the same type, or the same error, wired or not.
CALLS = '''\
import json, math, sys
sys.path.insert(0, sys.argv[1])
from lib import kit, plain
calls = {
    "digits": [(1234,), (255, 16), (5, 1), (-7,), (2 ** 80,), (-2 ** 63,), (2 ** 63 - 1,), (True,), (5.0,), ("x",), (), (1540483477, 2 ** 40)],
    "grow": [(2,), (0,), (10 ** 9,), (1.5,)],
    "longest": [([],), (["a", "bb"],), (["a", "bb"], 2), (["a"], 9), ([""],), (["\\ud800", "x"],), (("a", "bc"),), (["🩸", "é\\0é"],), (["a", 1],), (["a"], True)],
    "table": [([],), ([[1, 2], []],), ([[2 ** 63 - 1]],), ([[True]],), ([[1.5]],)],
    "spread": [([],), ([1.5, -2.0],), ([1, 2],), ([math.nan, 1.0],), ([math.inf, 1.0],), ([1e308, -1e308],), ([0.0, 0.0],), ([True],)],
    "halves": [([], 2.0), ([1.0, -0.0], 0.5), ([1e308], 10.0), ([float(x) for x in range(5000)], 0.1), ([1.0], 2)],
    "odd": [([],), ([1],), ([1, 2],), ("abc",), (None,)],
    "squeeze": [("a  b   c", " "), ("", ""), ("🩸🩸x", "🩸"), ("ab" * 9000, "b"), ("\\0\\0", "\\0"), (b"aa", b"a")],
    "digit": [(-5,), (0,), (9,), (2 ** 70,)],
}
out = []
def ask(name, call, args):
    try:
        out.append([name, repr(call(*args))])
    except Exception as error:
        out.append([name, type(error).__module__, type(error).__name__, str(error)])
for name, inputs in calls.items():
    for args in inputs:
        ask(name, getattr(kit, name), args)
for args in (("ab",), ("",), (3,), ("\\udfff",)):
    ask("twice", plain.twice, args)
for args in (([],), ([7, 8],), ([2 ** 64],), ([None],)):
    ask("first", plain.first, args)
wired = sorted(m.__name__.split(".")[-1] + "." + n for m in (kit, plain) for n, f in vars(m).items() if hasattr(f, "__paint2blood__"))
json.dump({"out": out, "wired": wired}, open(sys.argv[2], "w"))
'''


def run(*args, **env):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True, env={**os.environ, **env})


class Wire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """Paint the project once; every test gets its own copy."""
        cls.shared = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.shared.cleanup)
        cls.painted = pathlib.Path(cls.shared.name, "project")
        (cls.painted / "lib").mkdir(parents=True)
        (cls.painted / "lib/__init__.py").write_text("")
        (cls.painted / "lib/kit.py").write_text(KIT)
        (cls.painted / "lib/kit.py").chmod(0o751)
        (cls.painted / "lib/plain.py").write_bytes(b"from typing import Optional\r\n\r\n" + PLAIN.encode())
        (cls.painted / "test_project.py").write_text(TESTS)
        done = run("prime", cls.painted / "lib", cls.painted / "blood port")
        assert done.returncode == 0, done.stderr
        for path in (cls.painted / "blood port/src/kit.blood", cls.painted / "blood port/src/plain.blood"):
            text = path.read_text()
            for name, body in BODIES.items():
                if f"pub fn {name}(" in text:
                    head, tail = text.split(f"pub fn {name}(", 1)
                    text = head + f"pub fn {name}(" + tail.replace('    fail paint.Raise { kind: "Unpainted" }', body.strip("\n"), 1)
            path.write_text(text)
        config = json.loads((cls.painted / "blood port/paint.json").read_text())
        config["domains"] = {"kit.digit": {"n": {"range": [-500, 500]}}, "kit.digits": {"base": {"range": [0, 40]}}}
        (cls.painted / "blood port/paint.json").write_text(json.dumps(config))

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name, "project")
        shutil.copytree(self.painted, self.root, ignore=shutil.ignore_patterns("__pycache__"))
        self.port, self.kit, self.plain = self.root / "blood port", self.root / "lib/kit.py", self.root / "lib/plain.py"
        self.before = self.sources()

    def sources(self):
        return {p: (p.read_bytes(), stat.S_IMODE(p.stat().st_mode)) for p in self.root.rglob("*.py") if "wired" not in p.parts}

    def wire(self, *args, code=0, **env):
        done = run("wire", self.port, "--seed", 5, "--cases", 80, *args, **env)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def unwire(self, *args, code=0):
        done = run("unwire", self.port, *args)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def python(self, *args, **env):
        return subprocess.run([sys.executable, "-B", *map(str, args)], capture_output=True, text=True, cwd=self.root, env={**os.environ, **env})

    def answers(self, **env):
        out = pathlib.Path(self.dir.name, "answers.json")
        script = pathlib.Path(self.dir.name, "calls.py")
        script.write_text(CALLS)
        done = self.python(script, self.root, out, **env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(out.read_text()), done.stderr

    def test_the_whole_way(self):
        plain, _ = self.answers()
        self.assertEqual(plain["wired"], [])
        out = self.wire("--slower")
        self.assertRegex(out, r"· kit\.pair +wire doesn't pass the type \(i64, i64\) yet")
        self.assertRegex(out, r"· kit\.steps +its port calls itself")
        self.assertRegex(out, r"· kit\.deeper +its port calls itself")
        self.assertRegex(out, r"✗ kit\.cube +answers cube\(-?\d+\), where the original's answer doesn't fit i64")
        self.assertRegex(out, r"✗ kit\.keep +returns a list it was given")
        self.assertRegex(out, r"█ kit\.digits +[\d.]+ [nu]s +[\d.]+ [nu]s +[\d.]+x")

        with self.subTest("equal results and errors"):
            wired, errors = self.answers()
            names = ["digit", "digits", "grow", "halves", "longest", "odd", "spread", "squeeze", "table"]
            self.assertEqual(wired["wired"], ["kit." + n for n in names] + ["plain.first", "plain.twice"])
            self.assertEqual(wired["out"], plain["out"])
            self.assertEqual(errors, "")
        with self.subTest("the project's own tests"):
            for env in ({}, {"PAINT2BLOOD": "off"}):
                done = self.python("-m", "unittest", "test_project", **env)
                self.assertEqual(done.returncode, 0, done.stderr)
        with self.subTest("the switch"):
            off, _ = self.answers(PAINT2BLOOD="off")
            self.assertEqual(off["wired"], [])
            self.assertEqual(off["out"], plain["out"])
            self.assertIn("use on, off or auto", self.python("-c", "from lib import kit", PAINT2BLOOD="of").stderr)
        with self.subTest("Blood answers, and the original is asked for the rest"):
            code = ("from lib import kit\nimport threading\n"
                    "def count(name, *args):\n"
                    "    f = getattr(kit, name); seen = []; own = f.__wrapped__\n"
                    "    f.__closure__[f.__code__.co_freevars.index('p2b_original')].cell_contents = lambda *a: (seen.append(1), own(*a))[1]\n"
                    "    try: f(*args)\n    except ValueError: pass\n"
                    "    return len(seen)\n"
                    "print(count('digits', 12), count('digits', 2 ** 70), count('digits', 5, 1), count('digits', 5, 41), count('digit', 500), count('digit', 501),"
                    " count('spread', [0.0]), count('longest', ['a'], 5), count('squeeze', 'a' * 99999, 'b'))\n")
            self.assertEqual(self.python("-c", code).stdout.split(), "0 1 1 1 0 1 0 0 0".split())
        with self.subTest("threads"):
            code = ("from lib import kit\nfrom concurrent.futures import ThreadPoolExecutor\n"
                    "texts = [str(i) * (i % 4000) for i in range(3000)]\n"
                    "with ThreadPoolExecutor(8) as pool: got = list(pool.map(lambda t: kit.squeeze(t, '1'), texts))\n"
                    "print(got == [kit.squeeze.__wrapped__(t, '1') for t in texts])\n")
            self.assertEqual(self.python("-c", code).stdout.strip(), "True")

        with self.subTest("check still compares with the original"):
            self.assertIn("16 painted, 0 differ", run("check", self.port).stdout)
            source = self.port / "src/kit.blood"
            kept = source.read_text()
            source.write_text(kept.replace("out += rest % base", "out += rest % base + 1"))
            self.assertRegex(run("check", self.port).stdout, r"✗ kit\.digits .*original .*Blood")
            source.write_text(kept)
        with self.subTest("a change of the original is noticed"):
            text = self.kit.read_bytes()
            self.kit.write_bytes(text.replace(b"return abs(n) % LIMIT", b"return abs(n) % LIMIT + 1"))
            self.assertRegex(run("check", self.port).stdout, r"✗ kit\.digit ")
            done = self.python("-c", "from lib import kit, plain; print(kit.digit(5), hasattr(kit.digit, '__paint2blood__'), hasattr(plain.twice, '__paint2blood__'))")
            self.assertEqual(done.stdout.split(), ["6", "False", "True"])
            self.assertIn("kit.py changed since it was wired; using the originals", done.stderr)
            # Taking one function out must not make the change count as checked.
            self.unwire("odd")
            self.assertIn("changed since it was wired", self.python("-c", "from lib import kit").stderr)
            self.kit.write_bytes(self.kit.read_bytes().replace(b"% LIMIT + 1", b"% LIMIT"))
        with self.subTest("one function"):
            self.assertIn("1 function calls the original again, 9 still call Blood", self.unwire("kit.digits"))
            self.assertNotIn(b'_p2b.wired("kit.digits")', self.kit.read_bytes())
        with self.subTest("everything"):
            self.unwire()
            self.assertEqual(self.sources(), self.before)
            self.assertFalse((self.port / "wired").exists())
            self.assertIn("nothing is wired", self.unwire(code=1))

    def test_a_wrong_port_is_not_wired(self):
        source = self.port / "src/plain.blood"
        source.write_text(source.read_text().replace('"$text$text"', '"$text$text "'))
        source = self.port / "src/kit.blood"
        source.write_text(source.read_text().replace('kind: "Empty"', 'kind: "ValueError"'))
        out = self.wire("twice", "spread", "--slower", code=1)
        self.assertRegex(out, r"✗ plain\.twice +differs: twice\(")
        self.assertRegex(out, r"✗ kit\.spread +differs: spread\(")
        self.assertIn("Nothing to wire", out)
        self.assertEqual(self.sources(), self.before)
        self.assertFalse((self.port / "wired").exists())

    def test_a_port_that_became_wrong_is_taken_out(self):
        self.wire("twice", "odd", "--slower")
        source = self.port / "src/plain.blood"
        source.write_text(source.read_text().replace('"$text$text"', '"$text$text "'))
        self.assertRegex(self.wire("odd", "--slower"), r"plain\.twice +was wired, and calls the original again")
        self.assertEqual(self.plain.read_bytes(), self.before[self.plain][0])

    def test_what_gets_slower_is_left_out(self):
        out = self.wire("odd", code=1)
        self.assertRegex(out, r"· kit\.odd .*left out: no gain once the call into Blood is counted")
        self.assertIn("1 get slower, --slower wires them too", out)
        self.assertEqual(self.sources(), self.before)

    def test_dry_run_writes_nothing(self):
        out = self.wire("digits", "twice", "--slower", "--dry-run")
        self.assertRegex(out, r'\+ @_p2b\.wired\("kit\.digits"\)')
        self.assertIn("Would wire 2 functions", out)
        self.assertEqual(self.sources(), self.before)
        self.assertFalse((self.port / "wired").exists())

    def test_edited_marks_are_refused(self):
        self.wire("digits", "odd", "--slower")
        wired = self.kit.read_text()
        mark = next(line for line in wired.splitlines(True) if line.startswith('@_p2b.wired("kit.odd")'))
        for edited in (wired.replace(mark, ""), wired.replace(mark, mark.replace("runs", "run")), wired.replace(mark, mark + mark),
                       wired.replace("import importlib.util as _p2b_util, os", "import importlib.util as _p2b_util, sys, os")):
            self.kit.write_text(edited)
            for refused in (self.unwire(code=1), self.unwire("digits", code=1), self.wire("digits", "--slower", code=1)):
                self.assertIn("nothing was changed", refused)
            self.assertEqual(self.kit.read_text(), edited)
        # An edit anywhere else stays.
        self.kit.write_text(wired + "\n\nEXTRA = 1\n")
        self.unwire()
        self.assertEqual(self.kit.read_text(), KIT + "\n\nEXTRA = 1\n")

    def test_a_missing_library_is_never_silent(self):
        self.wire("digits", "--slower")
        library = next((self.port / "wired").glob("*.so"))
        for broken in (b"not a library", None):
            library.write_bytes(broken) if broken else library.unlink()
            done = self.python("-c", "from lib import kit")
            self.assertIn("ImportError: paint2blood: can't load", done.stderr)
            ask = "from lib import kit; print(kit.digits(1234), hasattr(kit.digits, '__paint2blood__'))"
            done = self.python("-c", ask, PAINT2BLOOD="auto")
            self.assertEqual(done.stdout.split(), ["10", "False"])
            self.assertIn("RuntimeWarning: paint2blood: can't load", done.stderr)
            done = self.python("-c", ask, PAINT2BLOOD="off")
            self.assertEqual((done.stdout.split(), done.stderr), (["10", "False"], ""))
        self.wire("digits", "--slower")
        self.assertEqual(self.python("-c", ask).stdout.split(), ["10", "True"])

    def test_a_failure_halfway_changes_nothing(self):
        # The function is replaced after its definition, so the wired project wouldn't call Blood.
        self.kit.write_text(KIT + "\n\nodd = (lambda f: lambda xs: f(xs))(odd)\n")
        self.before = self.sources()
        out = self.wire("odd", "twice", "--slower", code=1)
        self.assertIn("something after its definition replaces it", out)
        self.assertEqual(self.sources(), self.before)
        self.assertFalse((self.port / "wired").exists())
        self.assertEqual([p for p in self.root.rglob("*paint2blood-new*")], [])

    @unittest.skipIf(os.geteuid() == 0, "root can write anywhere")
    def test_a_directory_that_cannot_be_written(self):
        self.kit.parent.chmod(0o555)
        self.addCleanup(self.kit.parent.chmod, 0o755)
        self.assertIn("every file is as it was", self.wire("odd", "--slower", code=1))
        self.assertEqual(self.sources(), self.before)

    def test_mistakes_are_explained(self):
        self.assertIn("there is no function nothing", self.wire("nothing", code=1))
        self.assertIn("nothing is wired", self.unwire(code=1))

    @unittest.skipUnless(shutil.which("go"), "needs go")
    def test_other_languages_are_refused(self):
        shutil.copytree(ROOT / "examples/go", self.root / "go", ignore=shutil.ignore_patterns(".blood", "painted"))
        done = run("wire", self.root / "go/port")
        self.assertEqual(done.returncode, 1)
        self.assertIn("wire works only for Python so far, not go", done.stderr)


if __name__ == "__main__":
    unittest.main()
