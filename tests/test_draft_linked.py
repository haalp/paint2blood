"""Drafts of Python functions over trees and linked lists: python3 -m unittest discover tests. They need blood on PATH."""
import pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted and match.
FINE = '''from __future__ import annotations
from collections import deque
from dataclasses import dataclass

@dataclass
class Tree:
    val: int = 0
    left: Tree | None = None
    right: Tree | None = None

class Link:
    def __init__(self, x: int) -> None:
        self.x = x
        self.next: Link | None = None

def height(root: Tree | None) -> int:
    if root is None:
        return 0
    return 1 + max(height(root.left), height(root.right))

def levels(root: Tree | None) -> list[list[int]]:
    out: list[list[int]] = []
    if not root:
        return out
    queue: deque[Tree] = deque([root])
    while queue:
        row = []
        for _ in range(len(queue)):
            node = queue.popleft()
            row.append(node.val)
            if node.left:
                queue.append(node.left)
            if node.right is not None:
                queue.append(node.right)
        out.append(row)
    return out

def leaves(root: Tree) -> int:
    def go(node: Tree | None) -> int:
        if node is None:
            return 0
        if not node.left and not node.right:
            return 1
        return go(node.left) + go(node.right)
    return go(root)

def smallest(root: Tree | None) -> int:
    while root.left:
        root = root.left
    return root.val

def mirrored(root: Tree | None) -> Tree | None:
    if root is None:
        return None
    return Tree(root.val, mirrored(root.right), mirrored(root.left))

def from_sorted(xs: list[int]) -> Tree | None:
    if not xs:
        return None
    mid = len(xs) // 2
    node = Tree(xs[mid])
    node.left = from_sorted(xs[:mid])
    node.right = from_sorted(xs[mid + 1:])
    return node

def total(head: Link | None) -> int:
    out, node = 0, head
    while node:
        out += node.x
        node = node.next
    return out

def chained(xs: list[int]) -> Link | None:
    head = None
    last = None
    for x in xs:
        node = Link(x)
        if last is None:
            head = node
        else:
            last.next = node
        last = node
    return head

def middle(head: Link | None) -> Link | None:
    slow = fast = head
    while fast and fast.next:
        slow = slow.next
        fast = fast.next.next
    return slow

def sum_paths(root: Tree | None, goal: int) -> bool:
    if root is None:
        return False
    stack: list[tuple[Tree, int]] = [(root, root.val)]
    while stack:
        node, val = stack.pop()
        if node.left is None and node.right is None and val == goal:
            return True
        if node.left is not None:
            stack.append((node.left, val + node.left.val))
        if node.right is not None:
            stack.append((node.right, val + node.right.val))
    return False

def one_path(root: Tree | None, goal: int) -> bool:
    return total(chained([goal])) == goal and sum_paths(root, goal)

def count_nodes(root: Tree | None) -> int:
    count = 0
    def walk(node: Tree | None) -> None:
        nonlocal count
        if node:
            count += 1
            walk(node.left)
            walk(node.right)
    walk(root)
    return count

def same(a: Tree | None, b: Tree | None) -> bool:
    if a is None and b is None:
        return True
    if a is not None and b is not None:
        return a.val == b.val and same(a.left, b.left) and same(a.right, b.right)
    return False

def meets(a: Link | None, b: Link | None) -> bool:
    return a is b

def deepest(root: Tree | None) -> list[int]:
    best = None
    todo = [(root, 0)]
    most = -1
    while todo:
        node, depth = todo.pop()
        if node is None:
            continue
        if depth > most:
            best, most = node, depth
        todo.append((node.left, depth + 1))
        todo.append((node.right, depth + 1))
    return [best.val, most] if best else []

def tallest(root: Tree | None) -> int:
    if root is None:
        return 0
    count = 0
    queue = deque([root])
    while queue:
        count += 1
        level = deque()
        while queue:
            node = queue.popleft()
            if node.left is not None:
                level.append(node.left)
            if node.right is not None:
                level.append(node.right)
        queue = level
    return count

def has(node: Link | None, x: int) -> bool:
    if node is None:
        return False
    return node.x == x or has(node.next, x)

def halved(head: Link | None) -> int:
    slow = fast = head
    n = 0
    while fast and fast.next:
        fast = fast.next.next
        slow = slow.next
        n += 1
    if slow:
        slow.next = None
    return n

def same_back(head: Link | None) -> bool:
    values = []
    while head:
        values.append(head.x)
        head.x = 0
        head = head.next
    return values == values[::-1]

def add_one(head: Link | None) -> Link | None:
    at = head
    while at:
        at.x += 1
        at = at.next
    return head

def both(head: Link | None) -> int:
    n = halved(head)
    return n + (1 if same_back(head) else 0)

def two_names(rows: list[int]) -> int:
    level: list[int] = []
    for x in rows:
        queue = level
        queue.append(x)
        level.append(x)
    return len(level)

def sorted_values(root: Tree | None) -> list[int]:
    seen: list[int] = []
    def go(node):
        if node is None:
            return
        go(node.left)
        seen.append(node.val)
        go(node.right)
    go(root)
    return sorted(seen)

def merged(a: Link | None, b: Link | None) -> Link | None:
    head = Link(0)
    at = head
    while a and b:
        if a.x <= b.x:
            at.next = Link(a.x)
            a = a.next
        else:
            at.next = Link(b.x)
            b = b.next
        at = at.next
    rest = a or b
    while rest:
        at.next = Link(rest.x)
        at, rest = at.next, rest.next
    return head.next

def find(root: Tree | None, x: int) -> Tree | None:
    while root and root.val != x:
        root = root.left if x < root.val else root.right
    return root

def forest(xs: list[int]) -> list[Tree | None]:
    return [from_sorted(xs[i:]) for i in range(min(3, len(xs)))]

def loops(head: Link | None) -> bool:
    if not head:
        return False
    slow = head
    fast = head.next
    while fast and fast.next:
        if slow is fast:
            return True
        slow, fast = slow.next, fast.next.next
    return False

def cyclic(x: int) -> Link:
    a = Link(x)
    a.next = a
    return a

def deep_chain(n: int) -> int:
    head = None
    for i in range(abs(n) % 3000):
        new = Link(i)
        new.next = head
        head = new
    return total(head)

class Bag:
    def __init__(self, items: list[int], more: Bag | None = None) -> None:
        self.items = items
        self.more = more

def grown(bag: Bag, x: int) -> int:
    new = Bag([x], bag)
    at = new.more
    new.items.append(1)
    return len(new.items) + len(at.items)

def held(bag: Bag | None) -> list[list[int]]:
    out = []
    while bag is not None:
        out.append(bag.items)
        bag = bag.more
    return out

def inverse(a: int, m: int) -> int: return pow(a, -1, m)
def three(a: int, b: int, m: int) -> int: return pow(a, b, m)
def rest(a: int, b: int, m: int) -> int: return a ** abs(b) % m
def big(a: int, b: int) -> int: return pow(a, abs(b), 4000000000000000007) + 3 ** abs(b) % -9000000000000000001
def root(n: int) -> int: return int(n ** 0.5)
def scaled(a: float, b: float) -> float: return a ** b * 2
'''

REFUSED = {
    "two_names": "can't translate two names for one value, queue, which changes",
    "meets": "can't translate is, on records from two arguments",
    "grown": "can't translate changing a list inside a m.Bag",
}
# A value that leads to itself has no end as text.
UNCHECKED = ["loops", "cyclic"]


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class DraftLinked(unittest.TestCase):
    def test_names_from_above(self):
        """A package whose files import each other by its full name, although only a folder of it is ported."""
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d) / "algos"
            (root / "tree").mkdir(parents=True)
            for folder in (root, root / "tree"):
                (folder / "__init__.py").write_text("")
            (root / "tree/node.py").write_text("class Node:\n    def __init__(self, x: int) -> None:\n        self.val = x\n        self.next: 'Node | None' = None\n")
            (root / "size.py").write_text("import math\nfrom algos.tree.node import Node\nfrom algos import more\n\ndef size(n: Node | None) -> int:\n    return 0 if n is None else more.one(1) + size(n.next)\n"
                                          "\ndef common(a: int, b: int) -> int:\n    return math.gcd(a, b)\n"
                                          "\ndef made(x: int) -> Node:\n    return Node(x)\n")
            # A folder with the name of one of Python's own modules is another one.
            (root / "math").mkdir()
            (root / "math/__init__.py").write_text("from algos.math.gcd import gcd\n")
            (root / "math/gcd.py").write_text("def gcd(a: int, b: int) -> int:\n    raise ValueError(a)\n")
            (root / "more.py").write_text("def one(x: int) -> int:\n    return x\n")
            run("prime", root, root.parent / "port")
            self.assertIn("4 of 5 unwritten functions drafted and matching the original, 1 drafted but not checked", run("draft", root.parent / "port", "--seed", 5).stdout)

    def test_linked(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "m.py").write_text(FINE)
            run("prime", root / "m.py", root / "port")
            out = run("draft", root / "port", "--seed", 5).stdout
            for name in re.findall(r"^def (\w+)", FINE, re.M):
                with self.subTest(name):
                    why = REFUSED.get(name)
                    self.assertRegex(out, rf"░ m\.{name} +{re.escape(why)}" if why else rf"▒ m\.{name} +drafted" if name in UNCHECKED else rf"█ m\.{name} +drafted, \d+ inputs")
            self.assertIn(" 0 differ", run("check", root / "port", "--seed", 6).stdout)


if __name__ == "__main__":
    unittest.main()
