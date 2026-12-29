"""Logarithms to the last digit, translate() and names of classes in Python drafts: python3 -m unittest discover tests."""
import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

LOGS = '''
import math
import string


def size(x: int) -> int:
    return 0 if x == 0 else math.floor(math.log10(abs(x))) + 1


def bits(x: float) -> float:
    return math.log2(x) * 3


def plain(s: str) -> str:
    return s.lower().translate(str.maketrans("", "", string.punctuation))


def other(s: str) -> str:
    return s.translate(s.maketrans("abc", "XYZ"))


class Base:
    def __init__(self, a: int) -> None:
        self.a = a

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.a})"


class Lone:
    def __init__(self, a: int) -> None:
        self.a = a

    def shown(self, x: int) -> str:
        return f"{type(self).__name__} {type(x).__name__}"


class Below(Base):
    pass
'''


class Logs(unittest.TestCase):
    def test_draft(self):
        exact = json.loads(subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "digits"], capture_output=True, text=True).stdout)["logs"]
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/logs.py").write_text(LOGS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 200)
            for name in ["plain", "other", "Base___repr__", "Below___repr__", *(["size", "bits"] if exact else [])]:
                self.assertRegex(out, rf"█ logs.{name} ")
            self.assertRegex(out, r"▒ logs.Lone_shown .*Lone int")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 1000))


if __name__ == "__main__":
    unittest.main()
