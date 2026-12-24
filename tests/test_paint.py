"""python3 -m unittest discover tests. The port tests need blood on PATH."""
import pathlib, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = ROOT / "plugin/skills/paint/paint.py"
sys.path.insert(0, str(TOOL.parent))
import paint


def run(*args):
    return subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True)


class Scan(unittest.TestCase):
    def reasons(self, code):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "m.py")
            path.write_text(code)
            return {f["name"]: f["reason"] for f in paint.scan(path)}

    def test_accepts_pure_functions(self):
        self.assertEqual(self.reasons("import math\ndef f(x: float, y: 'int | None') -> list[str]:\n return [str(math.sqrt(x))]\n"), {"f": None})

    def test_rejects_impure_functions(self):
        for body, word in {"return len(open(x).read())": "open", "return os.getpid()": "os",
                           "global g; g = 1; return 1": "outer", "return state[0]": "state",
                           "import time; return 1": "imports"}.items():
            reason = self.reasons(f"import os\nstate = [1]\ndef f(x: str) -> int:\n {body}\n")["f"]
            self.assertIn(word, reason or "", body)

    def test_rejects_changed_arguments(self):
        for body in ("xs.append(1)", "xs[0] = 1"):
            self.assertIn("changes its argument", self.reasons(f"def f(xs: list[int]) -> int:\n {body}\n return 1\n")["f"])

    def test_impure_callee_spreads(self):
        found = self.reasons("def a(x: int) -> int:\n return b(x)\ndef b(x: int) -> int:\n return c(x)\ndef c(x: int) -> int:\n print(x); return x\n")
        self.assertIn("calls c", found["b"])
        self.assertIn("calls b", found["a"])

    def test_callees_come_first(self):
        names = [f["name"] for f in paint.scan(ROOT / "examples/textkit/textkit.py")]
        self.assertLess(names.index("gcd"), names.index("simplify"))


class Compare(unittest.TestCase):
    def test_types_matter(self):
        self.assertFalse(paint.same(True, 1, 0))
        self.assertFalse(paint.same([1], [1, 2], 0))
        self.assertTrue(paint.same(1.0, 1, 0))
        self.assertFalse(paint.same(0.1 + 0.2, 0.3, 0))
        self.assertTrue(paint.same(0.1 + 0.2, 0.3, 1e-9))

    def test_out_of_range_is_skipped(self):
        self.assertFalse(paint.fits(2**63, "i64"))
        self.assertFalse(paint.fits(float("nan"), "f64"))
        self.assertFalse(paint.fits(True, "i64"))


@unittest.skipUnless(shutil.which("blood"), "blood is not on PATH")
class Port(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name, "textkit")
        shutil.copytree(ROOT / "examples/textkit", self.root, ignore=shutil.ignore_patterns(".blood", "painted"))
        self.port = self.root / "port"
        self.source = self.port / "src/textkit.blood"

    def sabotage(self, old, new):
        text = self.source.read_text()
        self.assertEqual(text.count(old), 1, old)
        self.source.write_text(text.replace(old, new))

    def test_example_is_painted(self):
        done = run("check", self.port, "--all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("11 painted, 0 differ", done.stdout)

    def test_catches_wrong_ports(self):
        for name, old, new in (
                ("floor_mod", "return rest + b", "return rest"),
                ("fibonacci", "for _i in 1..n", "for _i in 0..n"),
                ("clamp", 'if low > high { fail paint.Raise { kind: "ValueError" } }', ""),
                ("is_palindrome", "codes[n - 1 - i]", "codes[n - i]"),
                ("run_lengths", "run = 0\n        }", "run = 1\n        }")):
            with self.subTest(name):
                kept = self.source.read_text()
                self.sabotage(old, new)
                done = run("check", self.port, "--seed", 7)
                self.source.write_text(kept)
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertRegex(done.stdout, rf"✗ textkit\.{name} ")

    def test_prime_keeps_bodies(self):
        before = self.source.read_text()
        self.assertIn("Wrote 0 stubs", run("prime", self.root / "textkit.py", self.port).stdout)
        self.assertEqual(self.source.read_text(), before)

    def test_changed_original_is_noticed(self):
        original = self.root / "textkit.py"
        original.write_text(original.read_text().replace("return a % b", "return a % b + 1"))
        self.assertRegex(run("check", self.port).stdout, r"✗ textkit\.floor_mod ")

    def test_new_function_starts_bare(self):
        original = self.root / "textkit.py"
        original.write_text(original.read_text() + "\ndef match(type: int) -> int:\n    return type\n")
        self.assertRegex(run("check", self.port).stdout, r"░ textkit\.match ")
        self.assertEqual(run("check", self.port, "--all").returncode, 1)


    def test_package_with_several_modules(self):
        src = pathlib.Path(self.dir.name, "pkg")
        (src / "sub").mkdir(parents=True)
        (src / "app.py").write_text("def one(x: int) -> int:\n    return x + 1\n")
        (src / "sub/deep.py").write_text("def two(s: str, f: float) -> str:\n    return s\n")
        port = pathlib.Path(self.dir.name, "out")
        self.assertIn("Wrote 2 stubs", run("prime", src, port).stdout)
        done = run("check", port)
        self.assertIn("2 not written", done.stdout, done.stderr)


if __name__ == "__main__":
    unittest.main()
