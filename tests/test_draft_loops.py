"""Python drafts with loops over lists and dicts that change on the way, and over sets where the order makes no difference: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

LOOPS = '''
def grows(xs: list[int], top: int) -> list[int]:
    for x in xs:
        if x < top and len(xs) < 40:
            xs.append(x + 3)
    return xs


def drops(xs: list[int], at: int) -> int:
    n = 0
    for x in xs:
        n += 1
        if x > at:
            xs.remove(x)
    return n * 100 + len(xs)


def pairs(xs: list[tuple[int, str]]) -> str:
    out = ""
    for n, s in xs:
        out += s
        if n % 2 and len(xs) < 20:
            xs.append((n // 2, s))
    return out


def inside(groups: dict[str, list[int]], key: str) -> dict[str, list[int]]:
    if key in groups:
        for x in groups[key]:
            if x % 2 == 0:
                groups[key].remove(x)
    return groups


def doubled(d: dict[str, int]) -> dict[str, int]:
    for k in d:
        d[k] = d[k] * 2
    for k, v in d.items():
        d[k] = v + 1
    return d


def more_keys(d: dict[int, int]) -> dict[int, int]:
    for k in d:
        d[k + 1] = 0
    return d


def total(xs: list[int]) -> int:
    seen = set(xs)
    out = 0
    for x in seen:
        half = x // 2
        if half < 0:
            continue
        while half > 9:
            half //= 10
        out += half
    return out


def first(xs: list[int]) -> int:
    for x in set(xs):
        if x > 3:
            return x
    return 0


def joined(words: list[str]) -> str:
    out = ""
    for w in set(words):
        out += w
    return out


def lengths(words: list[str]) -> int:
    seen = set(words)
    sizes = {len(w) for w in seen}
    return len(sizes) + sum(len(w) for w in seen) + (1 if any(w.startswith("a") for w in seen) else 0)


def last_one(words: list[str]) -> int:
    n = 0
    for w in set(words):
        n = len(w)
    return n


def tenth(xs: list[int]) -> bool:
    return any(10 // x > 3 for x in set(xs))
'''


class Loops(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/m.py").write_text(LOOPS)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 100)
            for name in ("grows", "drops", "pairs", "inside", "doubled", "total", "lengths"):
                self.assertRegex(out, rf"█ m.{name} ")
            self.assertRegex(out, r"░ m.more_keys .*a loop over d, which changes in it")
            for name in ("first", "joined", "last_one", "tenth"):
                self.assertRegex(out, rf"░ m.{name} .*whose order varies")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
