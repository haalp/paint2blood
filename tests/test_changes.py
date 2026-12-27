"""Python functions that change a list, dict or set they were given: python3 -m unittest discover tests."""
import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

FINE = '''
def bubble(xs: list[int]) -> None:
    for i in range(len(xs)):
        for j in range(len(xs) - 1 - i):
            if xs[j] > xs[j + 1]:
                xs[j], xs[j + 1] = xs[j + 1], xs[j]

def itself(xs: list[int]) -> list[int]:
    bubble(xs)
    return xs

def swap(xs: list[int], i: int, j: int):
    xs[i], xs[j] = xs[j], xs[i]

def partition(xs: list[int], lo: int, hi: int) -> int:
    i = lo
    for j in range(lo, hi):
        if xs[j] < xs[hi]:
            swap(xs, i, j)
            i += 1
    swap(xs, i, hi)
    return i

def quick(xs: list[int], lo: int, hi: int) -> None:
    if lo < hi:
        p = partition(xs, lo, hi)
        quick(xs, lo, p - 1)
        quick(xs, p + 1, hi)

def pass_on(xs: list[int], n: int) -> list[int]:
    if xs:
        xs[0] += n
    return xs if n <= 0 or n > 20 else pass_on(xs, n - 1)

def of_a_copy(xs: list[int]) -> list[int]:
    ys = list(xs)
    return itself(ys)

def of_new_lists(xs: list[int]) -> list[int]:
    return itself(list(xs)) + itself(xs[1:])

def last_two(xs: list[int]) -> int:
    ys = xs[:]
    n = drop(ys)
    return n + len(ys)

def drop(xs: list[int]) -> int:
    return xs.pop()

def own_copy(xs: list[int]) -> list[int]:
    xs = list(xs)
    xs.append(1)
    return xs

def tally(d: dict[str, int], k: str) -> int:
    d[k] = d.get(k, 0) + 1
    return len(d)

def seen(s: set[int], x: int) -> bool:
    if x in s:
        return False
    s.add(x)
    return True

def cut(xs: list[int], a: int, b: int) -> None:
    xs[a:b] = [7, 8]

def thin(xs: list[int]) -> None:
    del xs[1:3]

def by_length(xs: list[str]) -> None:
    xs.sort(key=len, reverse=True)

def from_inside(xs: list[int]) -> int:
    def go(i: int) -> int:
        if i >= len(xs):
            return 0
        xs[i] += 1
        return 1 + go(i + 1)
    return go(0)

def flip(xs: list[int], start: int, end: int) -> None:
    while start < end:
        xs[start], xs[end] = xs[end], xs[start]
        start += 1
        end -= 1

def raises(xs: list[int]) -> None:
    xs.append(1)
    if len(xs) > 3:
        raise ValueError
'''

REFUSED = {
    "can't be painted: two": '''
def two(xs: list[int], ys: list[int]) -> None:
    xs.append(len(ys))
''', "sometimes": '''
def sometimes(xs: list[int]) -> list[int]:
    if not xs:
        return []
    xs[0] = 1
    return xs
''', "inside": '''
def inside(xs: list[int]) -> tuple[list[int], int]:
    xs.append(1)
    return xs, 1
''', "outer": '''
KEPT = []
def outer(xs: list[int]) -> None:
    xs.append(1)
    KEPT.append(xs)
'''}


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class Changes(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.source, self.port = pathlib.Path(self.dir.name, "m.py"), pathlib.Path(self.dir.name, "port")

    def facts(self, code):
        self.source.write_text(code)
        out = subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "facts", str(self.source)], capture_output=True, text=True, check=True).stdout
        return {f["name"]: f for f in json.loads(out)["functions"]}

    def test_what_comes_back(self):
        f = self.facts(FINE)
        for name, changes, gives, returns in (("bubble", ["xs"], "", "Vec<i64>"), ("itself", ["xs"], "xs", "Vec<i64>"), ("swap", ["xs"], "", "Vec<i64>"),
                                              ("partition", ["xs"], "", "(i64, Vec<i64>)"), ("pass_on", ["xs"], "xs", "Vec<i64>"), ("own_copy", [], "", "Vec<i64>"),
                                              ("of_a_copy", [], "", "Vec<i64>"), ("seen", ["s"], "", "(bool, Set<i64>)"), ("tally", ["d"], "", "(i64, Map<str, i64>)")):
            self.assertEqual((f[name]["changes"], f[name]["gives"], f[name]["returns"], f[name]["trouble"]), (changes, gives, returns, ""), name)

    def test_what_is_not_certain(self):
        for name, code in REFUSED.items():
            f = self.facts(code)
            f = f[name.split()[-1]]
            self.assertTrue(f["trouble"].startswith("changes its argument xs") or "outer" in [u["what"] for u in f["uses"]], (name, f))
        # Another name for the list, or for one in it.
        f = self.facts("def f(g: list[list[int]]) -> None:\n    for row in g:\n        row.append(1)\n\ndef h(xs: list[int]) -> None:\n    ys = xs\n    ys.append(1)\n")
        self.assertEqual((f["f"]["changes"], f["h"]["changes"]), (["g"], ["xs"]))

    def test_drafts(self):
        self.source.write_text(FINE + '''
def shared(xs: list[list[int]]) -> list[int]:
    xs.append([1])
    return xs[0]

def other_name(xs: list[int]) -> None:
    ys = xs
    ys.append(1)

def new_value(xs: list[int]) -> None:
    xs.append(1)
    xs = [2]
    xs.append(3)

def middle(xs: list[int]) -> int:
    return len(xs) + drop(xs)
''')
        self.assertIn("23 of 23", run("scan", self.source).stdout)
        run("prime", self.source, self.port)
        out = run("draft", self.port, "--seed", 5, "--cases", 200).stdout
        for name in self.facts(FINE):
            self.assertRegex(out, rf"█ m\.{name} ")
        self.assertRegex(out, r"░ m\.shared +translated, but it changes its argument xs and has a part of it in its result")
        self.assertRegex(out, r"█ m\.middle ")  # the length comes first, as it does here
        for name in ("other_name", "new_value"):
            self.assertRegex(out, rf"░ m\.{name} +can't translate")

    def test_check_bench_and_wire(self):
        code = "def drop(xs: list[int]) -> int:\n    return xs.pop()\n\ndef up(xs: list[int]) -> None:\n    for i in range(len(xs)):\n        xs[i] = 7\n"
        self.source.write_text(code)
        run("prime", self.source, self.port)
        run("draft", self.port, "--seed", 5)
        out = run("bench", self.port, "--cases", 60)
        self.assertRegex(out.stdout, r"m\.drop +[\d.]+ [nu]s", out.stderr)
        wired = run("wire", self.port, "drop")
        self.assertIn("it changes its argument xs, which wire can't do yet", wired.stdout + wired.stderr)
        self.assertEqual(self.source.read_text(), code)
        # The list counts, not only the result.
        text = (self.port / "src/m.blood").read_text()
        (self.port / "src/m.blood").write_text(text.replace("(given, xs)", "(given, [])"))
        self.assertRegex(run("check", self.port).stdout, r"✗ m\.drop ")
