"""Lists that are kept once they are filled, and text methods with places, in Python drafts: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

KEPT = '''
def minor(m: list[list[int]], row: int, col: int) -> list[list[int]]:
    out = []
    for i in range(len(m)):
        if i != row:
            new_row = m[i][:col]
            new_row.extend(m[i][col + 1 :])
            out.append(new_row)
    return out


def other_name(n: int) -> list[list[int]]:
    out = []
    for i in range(n % 5):
        row = [i]
        row.append(1)
        same = row
        out.append(row)
        same.append(2)
    return out


def later(n: int) -> list[list[int]]:
    out = []
    for i in range(n % 5):
        row = [i]
        row.append(1)
        out.append(row)
        row.append(2)
    return out


def subsets(xs: list[int]) -> list[list[int]]:
    out: list[list[int]] = [[]]
    for x in xs[:6]:
        out += [item + [x] for item in out]
    return out


def longest(a: str, b: str) -> str:
    return max(a, b, key=len)


def places(text: str, part: str, a: int, b: int) -> tuple[int, int, int]:
    return text.find(part, a), text.find(part, a, b), text.find("", a, b)


def pieces(text: str, n: int) -> list[str]:
    return text.split(" ", 1) + text.split("a", n)


def rest(n: int, by: int | None = None) -> int:
    if by is not None and not (isinstance(by, int) and by > 0):
        raise ValueError(by)
    return n % by if by else n


def is_text(x: int | None) -> bool:
    return isinstance(x, str)
'''


class Kept(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/kept.py").write_text(KEPT)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 200)
            for name in "minor longest places pieces rest".split():
                self.assertRegex(out, rf"█ kept.{name} ")
            for name in "other_name later".split():  # these lists go on changing after they were kept
                self.assertNotRegex(out, rf"[█▒] kept.{name} ")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
