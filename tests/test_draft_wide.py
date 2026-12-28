"""Python drafts whose numbers outgrow 64 bits on the way: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

WIDE = '''
def catalan(number: int) -> int:
    if number < 1:
        raise ValueError(number)
    out = 1
    for i in range(1, number):
        out *= 4 * i - 2
        out //= i + 1
    return out


def lucas(n: int) -> int:
    a, b = 2, 1
    for _ in range(n):
        a, b = b, a + b
    return a


def total(xs: list[int]) -> int:
    out = 0
    for x in xs:
        out += x
    return out


def rest(n: int) -> int:
    a, b = 1, 1
    for _ in range(n):
        a, b = b, a + b
    return b % 7


def only() -> int:
    a = 1
    for i in range(1, 60):
        a *= i
    return a % 1000003
'''


class Wide(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/wide.py").write_text(WIDE)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 100)
            for name in ("catalan", "lucas"):
                self.assertRegex(out, rf"█ wide.{name} .*with 128 bits inside")
            self.assertRegex(out, r"█ wide.total .*results\n")  # nothing gets slower without need
            self.assertRegex(out, r"▓ wide.rest .*as larger ones outgrow 64 bits")
            self.assertRegex(out, r"░ wide.only .*differs")  # 59! needs more than 128 bits
            self.assertNotIn("I128", (root / "port/src/wide_.blood").read_text().split("pub fn total(")[1].split("}\n\n")[0])
            for seed in (101, 7):
                self.assertIn(" 0 differ", run("check", root / "port", "--seed", seed, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
