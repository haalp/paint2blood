"""Python drafts where a list or dict gets another name or place, and its first name isn't used again: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

HANDED = '''
def runs(xs: list[int]) -> list[list[int]]:
    out = []
    run = [0]
    for i in range(1, len(xs)):
        if xs[i] < xs[i - 1]:
            out.append(run)
            run = [xs[i]]
        else:
            run.append(xs[i])
    out.append(run)
    return out


def shared(xs: list[int]) -> list[list[int]]:
    out = []
    run = [0]
    for x in xs:
        out.append(run)
        if x > 0:
            run = [x]
        run.append(x)
    return out


def renamed(xs: list[int]) -> list[int]:
    low = []
    for x in xs:
        low.append(x)
    rest = low
    rest.extend([1, 2])
    return rest


def both(xs: list[int]) -> list[int]:
    low = []
    for x in xs:
        low.append(x)
    rest = low
    rest.append(1)
    return low


def swapped(rows: list[list[int]], i: int) -> int:
    made = [[x for x in row] for row in rows]
    k = i % len(made)
    made[0], made[k] = made[k], made[0]
    return sum(len(x) * j for j, x in enumerate(made))


def table(text: str) -> dict[str, int]:
    seen = {}
    for c in text:
        fresh = {}
        for k in list(seen):
            fresh["0" + k] = seen[k] + 1
        seen = fresh
        seen[c] = 0
    return seen


def last(xs: list[int]) -> list[list[int]]:
    out = []
    row = []
    for x in xs:
        try:
            row.append(10 // x)
            out.append(row)
            row = []
        except ZeroDivisionError:
            row.append(0)
    return out


def split(xs: list[int], most: int):
    buf = []
    for x in xs:
        buf.append(x)
        if x > 3:
            yield buf
            if most == 1:
                buf = list(xs)
                if buf:
                    yield buf
                return
            buf = []
    if buf:
        yield buf


def deeper(n: int) -> list[list[int]]:
    if n % 31 == 0:
        return [[n]]
    return [[deeper(n % 31 - 1)[0][0] + 1]]  # the call is made once, not again for the length
'''


class Handed(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/m.py").write_text(HANDED)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 100)
            for name in ("runs", "renamed", "swapped", "table", "last", "split", "deeper"):
                self.assertRegex(out, rf"█ m.{name} ")
            for name in ("shared", "both"):  # these change the list under its other name
                self.assertRegex(out, rf"░ m.{name} .*two names for")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
