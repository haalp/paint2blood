"""Python drafts with floats whose last digits depend on the C library: python3 -m unittest discover tests."""
import json, pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

CLOSE = '''
import math
from math import atan2, hypot


def height(length: float, angle: float) -> float:
    return length * math.sin(math.radians(angle))


def twice(length: float) -> float:
    return 2 * height(length, 30.0)


def polar(x: float, y: float) -> tuple[float, float]:
    return hypot(x, y), atan2(y, x)


def turned(x: float, y: float, angle: float) -> float:
    return atan2(y * math.cos(angle) - x * math.sin(angle), x)


def both(x: float) -> tuple[float, float]:
    return polar(-1.0, height(x, 180.0) - height(x, 180.0))


def small(n: float) -> float:
    return n * 10 ** -3


def area(r: float) -> float:
    return math.pi * r * r


def digits(x: float) -> str:
    return str(math.sin(x))


def size(x: float) -> int:
    return 0 if x == 0 else math.floor(math.log10(abs(x))) + 1
'''


class Close(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/waves.py").write_text(CLOSE)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 150)
            for name in ("height", "twice", "polar"):
                self.assertRegex(out, rf"▓ waves.{name} .*, floats within 1e-9")
            self.assertRegex(out, r"█ waves.area .*results\n")  # the others stay exact
            self.assertRegex(out, r"░ waves.size .*set a tolerance")  # there the last digit decides
            self.assertRegex(out, r"░ waves.turned .*set a tolerance")  # and there whether it is 180 or -180 degrees
            self.assertRegex(out, r"░ waves.both .*set a tolerance")
            self.assertRegex(out, r"░ waves.digits .*set a tolerance")
            self.assertRegex(out, r"matching with floats that differ in the last digits at most, ")
            close = json.loads((root / "port/paint.json").read_text())["close"]
            self.assertTrue({"waves.height", "waves.twice", "waves.polar"} <= set(close) and "waves.area" not in close, close)
            seen = run("check", root / "port", "--seed", 101, "--cases", 300)
            self.assertIn(" 0 differ", seen)
            self.assertRegex(seen, r"waves.height .*floats within 1e-9")
            wired = run("wire", root / "port", "--slower")
            self.assertRegex(wired, r"█ waves.area ")
            self.assertNotRegex(wired, r"█ waves.(height|twice) ")


if __name__ == "__main__":
    unittest.main()
