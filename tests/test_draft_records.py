"""End-to-end tests of `draft` on Python's records, and on functions that use another module: python3 -m unittest discover tests. They need blood on PATH."""
import pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

SHAPES = '''
from dataclasses import dataclass
from typing import NamedTuple, TypedDict

@dataclass
class Point:
    x: float
    y: float

@dataclass(frozen=True)
class Box:
    low: Point
    high: Point
    name: str = "box"
    kind: int = -1

class Item(NamedTuple):
    label: str
    count: int = 1

@dataclass
class Bag:
    items: list[Item]
    limit: int
    type: str = ""

LIMIT = 2 ** 3
FAR = LIMIT * 2

class User(TypedDict):
    name: str
    age: int

def moved(p: Point, by: float = 0.5) -> Point:
    return Point(p.x + by, y=p.y - by)
'''

# Every function here must be drafted and match.
FINE = '''
import shapes
import shapes as sh
from typing import Literal, Optional
from shapes import FAR, LIMIT, Bag, Box, Item, Point, User, moved

def area(b: Box) -> float:
    w = b.high.x - b.low.x
    return w * (b.high.y - b.low.y)

def around(ps: list[Point]) -> Box:
    if not ps:
        raise ValueError("no points")
    low = Point(min(p.x for p in ps), min(p.y for p in ps))
    return Box(low, sh.Point(max(p.x for p in ps), max(p.y for p in ps)))

def twice(p: Point) -> shapes.Point:
    return moved(sh.moved(shapes.moved(p, 1.0), by=2.0))

def under(n: int) -> int:
    return min(n, LIMIT) + shapes.LIMIT

def tally(words: list[str]) -> list[Item]:
    out = []
    for w in words:
        out.append(shapes.Item(w, words.count(w)))
    return out

def fits(b: Bag, item: Item) -> bool:
    return len(b.items) < b.limit and item not in b.items

def biggest(items: list[Item]) -> Optional[Item]:
    best = None
    for i in items:
        if best is None or i.count > best.count:
            best = i
    return best

def ordered(items: list[Item]) -> list[str]:
    return [i.label for i in sorted(items, key=lambda i: (i.count, i.label))]

def parts(i: Item) -> str:
    label, count = i
    return label * (count % 4) + i[0] + i[-2]

def loops(items: list[Item]) -> int:
    n = 0
    for label, count in items:
        n += len(label) + count
    return n + sum(a * len(b) for b, a in items)

def packed(items: list[Item], limit: int) -> Bag:
    kept = []
    for i in items:
        if i.count <= limit:
            kept.append(i)
    return Bag(kept, limit, type="packed")

def walked(p: Point, steps: list[str]) -> Point:
    at = Point(p.x, p.y)
    for s in steps:
        if len(s) % 2:
            at.x += 1.0
        else:
            at.y = at.y - 2.0
    return at

def gathered(items: list[Item], limit: int) -> Bag:
    bag = Bag([], limit)
    for i in items:
        bag.items.append(i)
        bag.limit -= 1
    return bag

def nudged(ps: list[Point]) -> list[Point]:
    out = [Point(p.x, p.y) for p in ps]
    for i in range(len(out)):
        out[i].x += 1.0
    return out

def merged(items: list[Item]) -> list[Item]:
    out: list[Item] = []
    for i in items:
        if out and len(out[-1].label) == len(i.label):
            out[-1] = Item(out[-1].label, out[-1].count + i.count)
        else:
            out.append(i)
    return out

def by_label(items: list[Item]) -> dict[str, list[Item]]:
    out = {}
    for i in items:
        out.setdefault(i.label, []).append(i)
    return out

def older(u: User, by: int) -> User:
    return {"age": u["age"] + by, "name": u["name"]}

def oldest(us: list[User]) -> Optional[User]:
    return max(us, key=lambda u: u["age"]) if us else None

def count_or(i: Optional[Item], other: int) -> int:
    return i.count if i else other

def turned(n: int, way: Literal["left", "right"]) -> int:
    return n - 1 if way == "left" else n + 1
'''

# Reason and source of functions that must be left alone.
REFUSED = {
    "can't translate two names for one value, b, which changes": """
def aliased(p: Point) -> Point:
    a = Point(p.x, p.y)
    b = a
    b.x = 9.0
    return a
""",
    "can't translate two names for the value a, which changes": """
def shared(p: Point) -> list[Point]:
    a = Point(p.x, p.y)
    out = [a]
    a.x = 7.0
    return out
""",
    "can't translate two names for the value kept, which changes": """
def leaky(items: list[Item]) -> Bag:
    kept = [Item("a")]
    bag = Bag(kept, 3)
    kept.append(Item("b", len(items)))
    return bag
""",
    "can't translate the constant FAR": """
def far(n: int) -> int:
    return n + FAR
""",
    "translated, but it differs": """
def frozen(b: Box) -> Box:
    c = Box(b.low, b.high)
    c.name = "x"
    return c
""",
}


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


class DraftRecords(unittest.TestCase):
    def test_records(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / "src").mkdir()
        (root / "src/shapes.py").write_text(SHAPES)
        (root / "src/kit.py").write_text(FINE + "".join(REFUSED.values()))
        done = run("prime", root / "src", root / "port")
        self.assertEqual(done.returncode, 0, done.stderr)
        out = run("draft", root / "port", "--seed", 5).stdout
        for name in re.findall(r"^def (\w+)", FINE, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"█ kit\.{name} +drafted, \d+ inputs")
        for why, source in REFUSED.items():
            name = re.search(r"def (\w+)", source)[1]
            with self.subTest(name):
                self.assertRegex(out, rf"░ kit\.{name} +{re.escape(why)}")
        self.assertIn(" 0 differ", run("check", root / "port", "--seed", 6).stdout)


if __name__ == "__main__":
    unittest.main()
