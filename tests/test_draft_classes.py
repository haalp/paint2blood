"""Methods of Python classes: python3 -m unittest discover tests. They need blood on PATH."""
import json, pathlib, subprocess, sys, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function and method here must be drafted and match.
FINE = '''from __future__ import annotations
from abc import ABC, abstractmethod
from collections import Counter, defaultdict, deque

class Stack:
    def __init__(self, limit: int = 10) -> None:
        self.stack: list[int] = []
        self.limit = limit

    def push(self, x: int) -> None:
        if len(self.stack) >= self.limit:
            raise OverflowError("full")
        self.stack.append(x)

    def pop(self) -> int:
        if not self.stack:
            raise IndexError("empty")
        return self.stack.pop()

    def top(self) -> int:
        return self.stack[-1]

    def is_empty(self) -> bool:
        return not self.stack

    def __len__(self) -> int:
        return len(self.stack)

    def __contains__(self, x: int) -> bool:
        return x in self.stack

    def swap_top(self) -> None:
        a = self.pop()
        b = self.pop()
        self.push(a)
        self.push(b)

class Union:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))
        self.size = [1] * n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def join(self, a: int, b: int) -> bool:
        a, b = self.find(a), self.find(b)
        if a == b:
            return False
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.parent[b] = a
        self.size[a] += self.size[b]
        return True

class Queue:
    def __init__(self):
        self.items = deque()

    def put(self, x: int) -> None:
        self.items.append(x)

    def get(self) -> int:
        return self.items.popleft()

    @staticmethod
    def half(n: int) -> int:
        return n // 2

class Node:
    def __init__(self, value: int) -> None:
        self.value = value
        self.left = None
        self.right = None

class Tree:
    def __init__(self) -> None:
        self.root = None
        self.count = 0

    def add(self, value: int) -> None:
        self.count += 1
        if self.root is None:
            self.root = Node(value)
            return
        at = self.root
        while True:
            if value < at.value:
                if at.left is None:
                    at.left = Node(value)
                    return
                at = at.left
            else:
                if at.right is None:
                    at.right = Node(value)
                    return
                at = at.right

    def has(self, value: int) -> bool:
        at = self.root
        while at:
            if at.value == value:
                return True
            at = at.left if value < at.value else at.right
        return False

    def height(self) -> int:
        def go(node: Node | None) -> int:
            return 0 if node is None else 1 + max(go(node.left), go(node.right))
        return go(self.root)

class Pile:
    def __init__(self, size: int, under: Pile | None = None) -> None:
        self.size = size
        self.under = under

    def __len__(self) -> int:
        return self.size

def deepest(pile: Pile | None) -> int:
    n = 0
    while pile:
        n += len(pile)
        pile = pile.under
    return n

class Shelf:
    def __init__(self) -> None:
        self.books: list[int] = []
        self.next: Shelf | None = None

    def __iter__(self):
        yield from self.next or []
        for b in self.books:
            if b == 7:
                return
            yield b * 2

    def small(self, most: int):
        for b in self:
            if b < most:
                yield b

    def total(self) -> int:
        return sum(self) + sum(1 for b in self if b > 0)

    def as_text(self) -> str:
        return ", ".join(str(b) for b in self) + str(len(list(self)))

def books_in(shelf: Shelf | None) -> int:
    n = 0
    if shelf is not None:
        for b in shelf:
            n += b
    return n

class Roads:
    def __init__(self) -> None:
        self.ways = defaultdict(list)
        self.uses = Counter()

    def add(self, a: int, b: int) -> None:
        self.ways[a].append(b)
        self.uses[b] += 1

    def ends(self, a: int) -> int:
        return sum(self.ways[a]) + len(self.ways) + self.uses[a]

    def nothing(self) -> bool:
        return self.ways[0] == []

class Base(ABC):
    def __init__(self, size: int = 3) -> None:
        n = size + 1
        self.room = [0] * n
        self.used = 0

    def __len__(self) -> int:
        return self.used

    def free(self) -> int:
        return len(self.room) - self.used

    @abstractmethod
    def put(self, x: int) -> None: ...

class Lane(Base):
    def __init__(self, name: str, n: int) -> None:
        super().__init__(abs(n) % 9)
        self.name = name

    def put(self, x: int) -> None:
        if self.free() < 1:
            raise IndexError
        self.room[self.used] = x
        self.used += 1

class Plain(Base):
    def put(self, x: int) -> None:
        self.room.append(x)

def written(xs: list[int | None], word: str | None) -> str:
    return " ".join(str(x) for x in xs) + f"/{word}/{xs[0]}"

def filled(xs: list[int]) -> int:
    lane = Lane("a", 4)
    for x in xs:
        if lane.free():
            lane.put(x)
    return len(lane)

class Place:
    def double(self, x: int) -> int:
        return self.once(x) * 2

    def once(self, x: int) -> int:
        return x + 1

def by_place(x: int) -> int:
    return Place().double(x)

def sorted_by_stack(xs: list[int]) -> list[int]:
    stack = Stack(100)
    out = []
    for x in xs:
        while len(stack) and stack.top() > x:
            out.append(stack.pop())
        stack.push(x)
    while not stack.is_empty():
        out.append(stack.pop())
    return out

def groups(n: int, pairs: list[tuple[int, int]]) -> int:
    n = abs(n) % 20 + 1
    u = Union(n)
    for a, b in pairs:
        if u.join(a % n, b % n):
            n -= 1
    return n
'''

# Texts, objects that their own methods fill, and loops over one field while others change. Only `grow` changes the list it goes over.
MORE = '''from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass
from operator import attrgetter, itemgetter

class Sums:
    def __init__(self, xs: list[int]) -> None:
        self.size = len(xs)
        self.sums = [0] * (self.size + 1)
        self.build(xs)

    def build(self, xs: list[int]) -> None:
        for i in range(len(xs)):
            self.sums[i + 1] = self.sums[i] + xs[i]

    def total(self, a: int, b: int) -> int:
        return self.sums[b] - self.sums[a]

def range_sum(xs: list[int], a: int, b: int) -> int:
    return Sums(xs).total(a, b)

class Net:
    def __init__(self) -> None:
        self.ways: dict[int, list[int]] = defaultdict(list)
        self.seen: dict[int, bool] = {}
        self.order: list[int] = []
        self.name = ""

    def link(self, a: int, b: int) -> None:
        self.ways[a].append(b)

    def walk(self, at: int) -> None:
        self.seen[at] = True
        self.order.append(at)
        for to in self.ways[at]:
            if to not in self.seen:
                self.walk(to)

    def grow(self, at: int) -> int:
        n = 0
        for to in self.ways[at]:
            n += to
            if n < 50:
                self.more(at)
        return n

    def more(self, at: int) -> None:
        self.ways[at].append(1)

    def label(self, name: str) -> str:
        self.name = name
        return f"{self.order} {self.name!r} {self.seen}"

    def __repr__(self) -> str:
        return f"Net({self.name})"

def shown(net: Net, x: float, xs: list[float], words: list[str], both: tuple[int, str], maybe: list[int | None]) -> str:
    return f"{net} {x}" + str(xs) + str(words) + repr(both) + str(maybe) + str(net) + repr(words)

def exponents(x: float, n: int) -> str:
    return str(x * 10.0 ** (n % 40)) + str(x / 10.0 ** (n % 40)) + str({"a": x, "b": 1.5})

class Kept:
    def __init__(self, xs: list[int]) -> None:
        self.xs = xs

    def add(self, more: list[int]) -> None:
        for x in more:
            self.xs.append(x)

def parent(d: dict[str, int | None], k: str) -> int:
    k = next(iter(d), k)
    found = d.get(k)
    if found is None:
        raise ValueError(k)
    gone = d.copy()
    if gone.pop(k, None) is None or gone.get(k, None) is not None:
        return -1
    return found + len(gone)

def either(xs: list[int] | None, name: str | None) -> list[int]:
    ys = list(xs or [])
    ys.append(len(tuple(ys)))
    ys.append(len(name or ""))
    return ys if 3 in tuple(ys) else (xs or []) + ys

@dataclass
class Stop:
    gas: int
    far: float

class Knot:
    def __init__(self, value: int) -> None:
        self.value = value
        self.left: Knot | None = None
        self.right: Knot | None = None

def in_order(root: Knot | None) -> list[Knot]:
    out: list[Knot] = []
    if root:
        out = [*in_order(root.left), root, *in_order(root.right)]
    return out

def values(nodes: list[Knot]) -> int:
    return sum(n.value for n in nodes if n.left is None)

def best(stops: list[Stop]) -> int:
    n = 0
    for s in stops:
        kept = s
        if kept.gas > n:
            n = kept.gas
    return n

class Ring:
    def __init__(self, n: int) -> None:
        self.n = n
        self.items: list[int | None] = [None] * n
        self.weights: list[float] = [0] * n

    def put(self, i: int, x: int) -> None:
        self.items[i % self.n] = x
        self.weights[0] += 1

    def drop(self, x: int) -> None:
        self.items.remove(x)

def zeros(s: str, n: int) -> str:
    return f"{s:05}{n:03}"

def ordered(xs: list[str], order: str, stops: list[Stop]) -> list[str]:
    return sorted(xs, key=order.find) + [str(s.gas) for s in sorted(stops, key=attrgetter("far"), reverse=True)]

def firsts(xs: list[tuple[str, int]], x: float) -> str:
    return max(xs, key=itemgetter(1))[0] + str(round(x, ndigits=2))

class Point:
    def __init__(self, x: int) -> None:
        self.x = x

@dataclass
class Box:
    p: Point

def twins(a: Box, b: Box) -> bool:
    return a == b

def counted(xs: list[int], p: Point) -> int:
    seen = []
    for x in xs:
        if x != p.x and seen.count(x) < 1:
            seen.append(x)
    return len(seen) + len(set({x: 1 for x in xs}))

def bits(text: str, n: int) -> str:
    return "".join(f"{ord(c):08b}" for c in text if ord(c) < 128) + f"{n:04}{text:09}"

class Table:
    def __init__(self, names: list[str] | None = None) -> None:
        self.rows: list[list[int]] = []
        self.names: dict[str, int] = {}
        for name in names or []:
            self.add(name)

    def add(self, name: str) -> None:
        if name in self.names:
            return
        for row in self.rows:
            row.append(0)
        self.names[name] = len(self.rows)
        self.rows.append([0] * (len(self.rows) + 1))

def widened(rows: list[list[int]], x: int) -> list[list[int]]:
    out = [list(r) for r in rows]
    for row in out:
        row.append(x)
        row[0] = len(row)
    return out

def leaks(rows: list[list[int]]) -> list[int]:
    kept: list[int] = []
    out = [list(r) for r in rows]
    for row in out:
        kept = row
        row.append(1)
    return kept

def places(rows: list[list[int]], one: list[int]) -> int:
    n = rows.count(one) + (5 if one in rows else 0)
    for _, x in [(1, 2), (3, 4)]:
        n += x
    if 0 == 1 or [1, 2] not in rows:
        n += 10
    return n + rows.index(one)

def layers(d: dict[int, list[int]], start: int) -> list[list[int]]:
    now = [start]
    out = []
    for _ in range(3):
        out.append([x + 1 for x in now])
        nxt = []
        for x in now:
            nxt.extend(d.get(x, []))
        now = nxt
    return out
'''

# Classes whose objects can't be told by their fields.
LEFT_OUT = '''import random

class Late:
    def __init__(self, x: int) -> None:
        self.x = x
    def start(self) -> None:
        self.y = 1

class Clever:
    def __init__(self, x: int) -> None:
        self.x = x
    def __getattr__(self, name):
        return 3
    def get(self) -> int:
        return self.x

class Mixed:
    def __init__(self) -> None:
        self.x = 1
    def grow(self) -> None:
        self.x = "a"

class Child(Late):
    def get(self) -> int:
        return self.x

class Fine:
    def __init__(self, x: int) -> None:
        self.x = x
    def get(self) -> int:
        return self.x

class Twice(Fine):
    def get(self) -> int:
        return super().get() * 2

class Open:
    def __init__(self) -> None:
        self.items = []
    def size(self) -> int:
        return len(self.items)
'''

LEARNED = '''from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

class Node:
    def __init__(self, data):
        self.data = data
        self.next = None

class Chain:
    """
    >>> c = Chain()
    >>> c.add(4)
    >>> c.add(5)
    >>> c.add("x")
    >>> c.seen.append(1)
    >>> c.total(2)
    11
    """
    def __init__(self):
        self.head = None
        self.seen = []
    def add(self, data):
        node = Node(data)
        node.next = self.head
        self.head = node
    def total(self, more):
        if type(self.head.data) is str:
            self.head = self.head.next
        out, at = more, self.head
        while at:
            out += at.data
            at = at.next
        return out
    def count(self) -> int:
        n, at = 0, self.head
        while at is not None:
            n, at = n + 1, at.next
        return n + len(self.seen)

@dataclass
class Leaf:
    data: Any
    next: "Leaf | None" = None

class Row:
    """
    >>> r = Row()
    >>> r.put(3)
    >>> list(r)
    [3]
    """
    def __init__(self) -> None:
        self.first: Leaf | None = None
    def put(self, x: Any) -> None:
        self.first = Leaf(x, self.first)
    def __iter__(self) -> Iterator[Any]:
        at = self.first
        while at:
            yield at.data
            at = at.next
'''


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class DraftClasses(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.root = pathlib.Path(self.dir.name)
        (self.root / "lib").mkdir()

    def facts(self, code, *types):
        (self.root / "lib/m.py").write_text(code)
        out = subprocess.run([sys.executable, str(ROOT / "adapters/python.py"), "facts", str(self.root / "lib"), *map(str, types)], capture_output=True, text=True, check=True).stdout
        return {f["name"]: f for f in json.loads(out)["functions"]}

    def test_methods(self):
        found = self.facts(FINE)
        stack = "m.Stack{stack: Vec<i64>, limit: i64}"
        self.assertEqual(([p["kind"] for p in found["Stack_push"]["params"]], found["Stack_push"]["returns"]), ([stack, "i64"], stack))
        self.assertEqual(found["Stack_pop"]["returns"], f"(i64, {stack})")
        self.assertEqual((found["Stack_new"]["params"], found["Stack_new"]["returns"]), ([{"name": "limit", "kind": "i64"}], stack))
        self.assertEqual(found["Queue_half"]["params"], [{"name": "n", "kind": "i64"}])
        port = self.root / "port"
        run("prime", self.root / "lib", port)
        out = run("draft", port, "--seed", 5).stdout
        self.assertIn(f"{len(found)} of {len(found)} unwritten functions drafted and matching", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_texts_and_loops(self):
        found, port = self.facts(MORE), self.root / "port"
        run("prime", self.root / "lib", port)
        out = run("draft", port, "--seed", 5).stdout
        for name, why in {"Net_grow": "a loop over this, which changes in it", "twins": "comparing values that may be records without equality",
                          "leaks": "row, a list inside another, changes"}.items():
            self.assertRegex(out, rf"░ m\.{name} +can't translate {why}")
        # The list that it changes may be the one that it is handed.
        self.assertIn("could be, or hold, the same value as more", found.pop("Kept_add")["trouble"])
        self.assertIn(f"{len(found) - 3} of {len(found)} unwritten functions drafted and matching", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_wire_leaves_methods_alone(self):
        code = "class Place:\n    def {0}(self, n: int) -> int:\n        return sum(i % 7 for i in range(abs(n) * 9))\n\ndef {0}(n: int) -> int:\n    return sum(i % 7 for i in range(abs(n) * 9))\n".format("slow")
        (self.root / "lib/m.py").write_text(code)
        run("prime", self.root / "lib", self.root / "port")
        run("draft", self.root / "port", "--seed", 5)
        out = run("wire", self.root / "port", "--seed", 5)
        self.assertRegex(out.stdout, r"m\.Place_slow +wire doesn't replace methods yet", out.stderr)
        self.assertRegex(out.stdout, r"█ m\.slow ")

    def test_what_is_left_out(self):
        self.assertEqual(list(self.facts(LEFT_OUT)), ["Fine_get"])

    def test_fields_from_doctests(self):
        self.assertEqual(self.facts(LEARNED), {})
        types, port = self.root / "types.json", self.root / "port"
        out = run("types", self.root / "lib", "--doctests", "--out", types).stdout
        self.assertRegex(out, r"m\.Node +data: int, next: m\.Node \| None; from 3 calls")
        self.assertRegex(out, r"m\.Chain +head: m\.Node \| None, seen: list\[int\]; from 5 calls")
        self.assertRegex(out, r"m\.Chain_add +data: int; from 3 calls")
        (self.root / "seen.json").write_text(json.dumps(json.loads(types.read_text())["observed types"]))
        found = self.facts(LEARNED, self.root / "seen.json")
        self.assertEqual((found["Chain_count"]["returns"], found["Row___iter__"]["returns"]), ("i64", "Vec<i64>"))
        run("prime", self.root / "lib", port, "--types", types)
        out = run("draft", port, "--seed", 5).stdout
        for name in ("Chain_count", "Chain_add", "Row_put", "Row___iter__"):
            self.assertRegex(out, rf"█ m\.{name} +drafted")


if __name__ == "__main__":
    unittest.main()
