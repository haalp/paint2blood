"""Python drafts whose numbers outgrow 64 bits on the way: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

WIDE = '''
from math import comb, factorial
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


def odds(n: int, k: int) -> float:
    return comb(n % 90, k) / comb(n % 90 + 7, k) if 0 <= k <= n % 90 else 0.0


def ways(n: int) -> int:
    n = n % 33
    return factorial(n) // factorial(n - n // 2) // factorial(n // 2)


def only() -> int:
    a = 1
    for i in range(1, 60):
        a *= i
    return a % 1000003


def letters(s: str) -> int:
    seen = 0
    for c in s:
        seen |= pow(2, ord(c))
    return seen % 1000


def longest(n: int) -> int:
    return len(str(3 ** (n % 12000)))


def below(n: int, k: int) -> int:
    return 5 if abs(n) ** k < 1 else 6


def listed(n: int) -> int:
    row = [1, 1]
    for i in range(n):
        row.append(row[i] + row[i + 1])
    return row[-1] % 7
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
            for name in ("catalan", "lucas", "odds", "ways"):
                self.assertRegex(out, rf"█ wide.{name} .*with 128 bits inside")
            self.assertRegex(out, r"█ wide.total .*results\n")  # nothing gets slower without need
            for name in ("rest", "only", "letters", "longest"):  # 59! needs more than 128 bits
                self.assertRegex(out, rf"█ wide.{name} .*with numbers of any size inside")
            self.assertRegex(out, r"░ wide.below .*differs")  # a power below 0 is a float
            self.assertRegex(out, r"▓ wide.listed .*as larger ones outgrow 64 bits")
            self.assertNotIn("I128", (root / "port/src/wide_.blood").read_text().split("pub fn total(")[1].split("}\n\n")[0])
            for seed in (101, 7):
                self.assertIn(" 0 differ", run("check", root / "port", "--seed", seed, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
