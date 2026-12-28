"""Regular expressions and texts made with % and format() in Python drafts: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

TEXTS = r'''
import re
from re import compile as made

WORD = re.compile(r"(\w)(\w*)", re.I)
SPACES = r"\s+"


def camel(s: str) -> str:
    return re.sub(r"(?:^|_)(.)", lambda m: m.group(1).upper(), s)

def snake(s: str) -> str:
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    return re.sub(r"([a-z\d])([A-Z])", r'\1_\2', s).lower()

def swapped(s: str) -> str:
    return WORD.sub(lambda m: m[2] + m[1], s)

def pairs(s: str) -> list[tuple[str, str]]:
    return WORD.findall(s)

def words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", s.lower())

def number(s: str) -> int:
    m = re.search(r"-?\d+", s)
    if m is None:
        return 0
    return int(m.group())

def place(s: str) -> tuple[int, int]:
    if m := re.search(r"b(?P<x>a+)?", s):
        return m.start(), m.end("x")
    return -1, -1

def maybe(s: str) -> "str | None":
    m = re.match(r"a(b)?", s)
    return m.group(1) if m else None

def phone(s: str) -> bool:
    pattern = made(r"^(?:0|94|\+94|0{2}94)7(0|1|2|4|5|6|7|8)(-| |)\d{7}$")
    return bool(re.search(pattern, s))

def natural(s: str) -> list[str]:
    return [x.lower() for x in re.split("([0-9]+)", s)]

def tidy(s: str) -> str:
    return re.sub(SPACES, " ", s, count=1)

def has(s: str, p: str) -> bool:
    return re.search(p, s) is not None

def escaped(s: str) -> str:
    return re.escape(s)

def ends(s: str) -> list[int]:
    return [m.end() for m in re.finditer(r"a|\b", s)]

def shown(a: int, b: str, x: float) -> str:
    return "%d of %s, %.2f%% %5s" % (a, b, x, b) + "{0} {1}".format(a, b) if a < 0 else "{0}-{b:>4}-{x:.1f}{{}}".format(a, b=b, x=x)

def title(s: str) -> str:
    return "%s" % s.title()

TABLE = ["a"]
def fill(x: str) -> int:
    TABLE.append(x)
    return 0
def filled(x: str) -> bool:
    return x in TABLE
def verbose(s: str) -> bool:
    return re.search("a b", s, re.X) is not None
def unsure(s: str, p: str) -> str:
    m = re.search(p, s)
    return m.group(1) if m else ""
'''


class Regexes(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/texts.py").write_text(TEXTS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 150)
            for name in "camel snake swapped pairs words number place maybe natural tidy has escaped ends shown title".split():
                self.assertRegex(out, rf"█ texts.{name} ")
            self.assertRegex(out, r"[█▒] texts.phone .*drafted")
            for name in ("filled", "verbose", "unsure"):
                self.assertNotRegex(out, rf"[█▒] texts.{name} ")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 200))


if __name__ == "__main__":
    unittest.main()
