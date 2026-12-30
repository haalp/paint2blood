"""Python drafts of a.x = a.y = value, names that may not have a value yet, startswith() from a place on and formats with a width that is worked out: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

SOURCE = '''
from __future__ import annotations


class Node:
    def __init__(self, data: int):
        self.data = data
        self.next: Node | None = None


class Chain:
    def __init__(self):
        self.head: Node | None = None
        self.tail: Node | None = None

    def append(self, data: int) -> None:
        if self.head is None:
            self.head = self.tail = Node(data)
        else:
            self.tail.next = self.tail = Node(data)

    def total(self) -> int:
        node, out = self.head, 0
        while node:
            out, node = out * 3 + node.data, node.next
        return out


def chained(xs: list[int]) -> int:
    made = Chain()
    for x in xs:
        made.append(x)
    return made.total()


def spots(n: int) -> list[int]:
    out = [0] * 5
    out[n % 5] = out[2] = n
    return out


def last(xs: list[int]) -> int:
    for x in xs:
        if x > 0:
            found = x
    return found


def until(n: int) -> int:
    while True:
        n -= 3
        if n < 0:
            half = n * 2
            break
    return half


def either(n: int) -> str:
    if n > 5:
        word = "more"
    elif n < 0:
        word = "less"
    return word + "!"


def starts(text: str, word: str, at: int) -> bool:
    return text.startswith(word, at)


def ends(text: str, at: int) -> bool:
    return text.endswith("a", at) or text.startswith("", at)


def bits(n: int, width: int) -> str:
    return format(n, f"0{width % 20 + 1}b")
'''


class Before(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/m.py").write_text(SOURCE)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 100)
            for name in ("Chain_append", "chained", "spots", "last", "until", "either", "starts", "ends", "bits"):
                self.assertRegex(out, rf"█ m.{name} ")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
