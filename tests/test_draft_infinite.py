"""Python drafts of lists and dicts of whole numbers next to infinity, == between linked objects, tuple(xs) in a text and [None] * n that is filled later: python3 -m unittest discover tests."""
import pathlib, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

SOURCE = '''
from __future__ import annotations
from dataclasses import dataclass

INF = float("inf")


class Node:
    def __init__(self, val: int):
        self.val = val
        self.next: Node | None = None


@dataclass
class Box:
    val: int
    next: Box | None = None


def cheapest(cost: list[list[int]]) -> int:
    n = len(cost)
    best = [INF] * n
    best[0] = 0
    for i in range(n):
        for j in range(i + 1, n):
            best[j] = min(best[j], best[i] + cost[i][j])
    return best[n - 1]


def table(xs: list[int]) -> list[list[int]]:
    out = [[0 for _ in xs] for _ in xs]
    for i in range(len(xs)):
        for j in range(i):
            out[i][j] = INF
            for k in range(j, i):
                if xs[k] < out[i][j]:
                    out[i][j] = xs[k]
    return out


def costs(edges: list[tuple[str, int]]) -> dict[str, int]:
    best = {}
    best["a"] = 0
    for name, c in edges:
        if c < best.get(name, float("inf")):
            best[name] = c
    return best


def maybe_infinite(xs: list[int]) -> int:
    best = [INF, INF]
    for x in xs:
        best[x % 2] = x
    return best[0]


def same_end(head: Node | None) -> bool:
    slow = fast = head
    while fast and fast.next:
        slow = slow.next
        fast = fast.next.next
        if slow == fast:
            return True
    return slow != head


def boxes(head: Box | None) -> bool:
    return head is not None and head.next is not None and head == head.next


def text(xs: list[int], words: list[str]) -> str:
    return f"Row{tuple(xs)}" + str(tuple(words)) + repr(tuple(xs))


def merged(a: list[int], b: list[int]) -> list[int]:
    out = [None] * (len(a) + len(b))
    i = 0
    for x in a:
        out[i] = x
        i += 1
    for x in b:
        out[i] = x
        i += 1
    return out


def holes(n: int) -> list[int]:
    out = [None] * 3
    out[n % 4] = n
    return out


class Pile:
    def __init__(self, items: list[int]):
        self.items = items
        self.rest: list[int] = []

    def turn(self) -> int:
        pop = self.items.pop
        put = self.rest.append
        while self.items:
            put(pop())
        return len(tuple(iter(self.rest)))
'''


class Infinite(unittest.TestCase):
    def test_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            (root / "lib").mkdir()
            (root / "lib/m.py").write_text(SOURCE)
            run = lambda *args: subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True).stdout
            run("prime", root / "lib", root / "port")
            out = run("draft", root / "port", "--seed", 3, "--cases", 100)
            for name in ("cheapest", "table", "costs", "maybe_infinite", "same_end", "text", "merged", "Pile_turn"):
                self.assertRegex(out, rf"█ m.{name} ")
            self.assertRegex(out, r"░ m.boxes .*can't translate == on")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 101, "--cases", 300))


if __name__ == "__main__":
    unittest.main()
