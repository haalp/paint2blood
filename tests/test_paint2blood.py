"""End-to-end tests: python3 -m unittest discover tests. They need blood on PATH.

The unit tests are in Blood: run `blood test` in the repository root.
"""
import json, pathlib, shutil, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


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

    def test_uses(self):
        for body, what in {"global g; g = 1": "outer", "yield x": "generator", "import os": "import",
                           "x.append(1)": "mutates", "x[0] = 1": "mutates", "return os.name": "module",
                           "return state": "variable", "return LIMIT": "constant", "return open": "builtin",
                           "return g(x)": "function"}.items():
            f = self.facts(f"import os\nstate = LIMIT = 1\ndef g(x): ...\ndef f(x):\n {body}\n")["f"]
            self.assertIn(what, [u["what"] for u in f["uses"]], body)


class Command(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name, "textkit")
        shutil.copytree(ROOT / "examples/textkit", self.root, ignore=shutil.ignore_patterns(".blood", "painted", "__pycache__"))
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
        self.assertIn("11 of 13", out)

    def test_example_is_painted(self):
        done = run("check", self.port, "--all")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("11 painted, 0 differ", done.stdout)
        self.assertIn("93% painted", (self.port / "map.svg").read_text())

    def test_wrong_ports_are_caught(self):
        for name, old, new in (
                ("floor_mod", "return rest + b", "return rest"),
                ("fibonacci", "for _i in 1..n", "for _i in 0..n"),
                ("clamp", 'if low > high { fail paint.Raise { kind: "ValueError" } }', ""),
                ("clamp", 'if low > high { fail paint.Raise { kind: "ValueError" } }',
                 'if low > high { fail paint.Raise { kind: "TypeError" } }'),
                ("is_palindrome", "codes[n - 1 - i]", "codes[n - i]"),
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


if __name__ == "__main__":
    unittest.main()
