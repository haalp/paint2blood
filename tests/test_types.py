"""End-to-end tests for tuples, maps, records and choices, in every language: python3 -m unittest discover tests."""
import json, pathlib, re, shutil, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

PYTHON = '''
from dataclasses import dataclass, replace
from typing import Literal, NamedTuple, Optional, TypedDict

from shapes import Size


@dataclass
class Point:
    x: float
    y: float
    label: "str | None" = None

    def norm(self):
        return abs(self.x) + abs(self.y)


class Pair(NamedTuple):
    a: int
    b: str


class Conf(TypedDict):
    name: str
    size: int


@dataclass
class Checked:
    v: int

    def __post_init__(self):
        self.v += 1


def flip(p: Point) -> Point:
    return Point(-p.x, p.y, p.label)

def swap(t: tuple[int, int]) -> tuple[int, int]:
    return t[1], t[0]

def pair(p: Pair) -> Pair:
    return Pair(p.a + 1, p.b)

def conf(c: Conf) -> Conf:
    return {"name": c["name"] * 2, "size": c["size"]}

def count(s: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in s:
        out[c] = out.get(c, 0) + 1
    return out

def invert(d: dict[int, str]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for k, v in d.items():
        out.setdefault(v, []).append(k)
    return out

def turn(b: Size) -> tuple[int, Size]:
    return b.w * b.h, Size(b.h, b.w)

def moved(p: Point) -> Point:
    return replace(p, x=p.x + 1)

def step(way: Literal["up", "down"], n: int) -> int:
    return n + 1 if way == "up" else n - 1

def pick(d: dict[str, tuple[int, Point]]) -> list[tuple[str, Optional[Point]]]:
    return [(k, p if n % 2 else None) for k, (n, p) in d.items()]

def hidden_change(d: dict[str, list[int]]) -> int:
    for v in d.values():
        v.append(3)
    return len(d)

def not_a_tuple(n: int) -> tuple[int, int]:
    return [n, n]

def sets_field(p: Point) -> float:
    p.x = 1
    return p.x

def sets_key(d: dict[str, int]) -> int:
    d["a"] = 1
    return 1

def updates(d: dict[str, int]) -> int:
    d.update(a=1)
    return 1

def merges(d: dict[str, int]) -> int:
    d |= {"a": 1}
    return 1

def checked(c: Checked) -> int:
    return c.v

def by_float(d: dict[float, int]) -> int:
    return len(d)
'''

GO = '''
package geo

import "errors"

type ID string
type Point struct {
	X, Y  float64
	Label string `json:"l"`
}

func (p Point) MarshalJSON() ([]byte, error) { return nil, errors.New("unused") }

type Shape struct {
	Name ID
	At   []Point
	Meta map[string]uint8
}
type hidden struct{ a int }
type Node struct{ Next []Node }

func Flip(p Point) Point { return Point{-p.X, p.Y, p.Label} }

func DivMod(a, b int) (q, r int) { return a / b, a % b }

func Parse(s string, n int64) (string, int64, error) {
	if n < 0 {
		return "", 0, errors.New("negative")
	}
	return s, n, nil
}

func Count(s string) map[rune]int {
	out := map[rune]int{}
	for _, r := range s {
		out[r]++
	}
	return out
}

func Meta(s Shape) (ID, map[string]uint8) { return s.Name + "!", s.Meta }

func Always(n int) map[string]int { return map[string]int{"a": 1, "b": 2, "c": 3, "d": 4} }

func HiddenChange(m map[string][]int) int {
	for _, v := range m {
		if len(v) > 0 {
			v[0] = -5000
		}
	}
	return len(m)
}

func Deletes(m map[string]int) int { delete(m, "a"); return 1 }
func SetsKey(m map[string]int) int { m["a"] = 1; return 1 }
func Private(h hidden) int         { return h.a }
func Nested(n Node) int            { return len(n.Next) }
'''

GO_USER = '''
package area

import g "example.com/x/geo"

func Shift(p g.Point, by float32) (g.Point, float32) {
	return g.Point{X: p.X + float64(by), Y: p.Y, Label: p.Label}, by
}
'''

TYPESCRIPT = '''
export interface Point { x: number; y: number; label?: string }
type Side = "left" | "right"
enum Color { Red = "r", Blue = "b" }
type Options = { size: number; side: Side; nested: { deep: number | null } }
interface Node { v: number; next: Node | null }
class Thing { v = 1 }

export function flip(p: Point): Point { return { x: -p.x, y: p.y, label: p.label } }
export const swap = (t: [number, number]): [number, number] => [t[1], t[0]]
export function count(s: string): Record<string, number> {
  const out: Record<string, number> = {}
  for (const w of s.split(" ")) out[w] = (out[w] ?? 0) + 1
  return out
}
export function totals(m: ReadonlyMap<string, number[]>): Map<string, number> {
  return new Map([...m].map(([k, v]) => [k, v.length]))
}
export function total({ size, nested: { deep } }: Options, side: Side = "left") {
  return side === "left" ? { sum: size + (deep ?? 0) } : { sum: size }
}
export function part(p: Partial<Point>): number { return (p.x ?? 1) - (p.y ?? 2) }
export function color(c: Color, n: number) { return c === Color.Red ? n : -n }
export function extra(p: Point): Point { const q: any = { ...p, z: 1 }; return q }
export function hiddenChange(p: { xs: number[] }): number { const ys = p.xs; ys.push(1); return ys.length }
export function setsField(p: Point): number { p.x = 1; return 1 }
export function taken({ xs }: { xs: number[] }): number { xs.push(1); return 1 }
export function setsKey(m: Map<string, number>): number { m.set("a", 1); return 1 }
export function nested(n: Node): number { return n.v }
export function thing(t: Thing): number { return t.v }
export function named(e: Error): string { return e.name }
'''

RUST = '''
use std::collections::{BTreeMap, HashMap};

/// A type with attributes of another crate.
#[derive(Debug, Clone, PartialEq, serde::Serialize)]
pub struct Point {
    #[serde(rename = "a")]
    pub x: f64,
    pub label: Option<String>,
}
#[derive(Debug, Default)]
pub enum Side { #[default] Left, Right = 7 }
type Grid = Vec<Vec<i32>>;
pub struct Shape { pub at: Vec<Point>, pub side: Side, pub meta: HashMap<String, u8> }
pub struct Hidden { a: i32 }
pub struct Node { pub next: Vec<Node> }
pub struct Twice { pub a: i32 }
impl Twice { fn twice(&self) -> i32 { self.a * 2 } }

pub struct Odd { pub a: i32 }
impl Clone for Odd { fn clone(&self) -> Self { Odd { a: self.a + 1 } } }

pub fn flip(p: &Point) -> Point { Point { x: -p.x, label: p.label.clone() } }
pub fn swap(t: (i32, i32)) -> (i32, i32) { (t.1, t.0) }
pub fn count(words: &[&str]) -> HashMap<String, usize> {
    let mut out = HashMap::new();
    for w in words { *out.entry(w.to_string()).or_insert(0) += 1 }
    out
}
pub fn sum(m: &BTreeMap<i64, (i32, String)>) -> Result<(i64, usize), String> {
    if m.is_empty() { return Err("empty".into()) }
    Ok((m.keys().sum(), m.values().map(|v| v.1.len()).sum()))
}
pub fn side(s: Shape, d: Side) -> (Side, usize) {
    match (s.side, d) { (Side::Left, Side::Left) => (Side::Left, s.at.len()), _ => (Side::Right, s.meta.len()) }
}
pub fn borrowed(xs: &[(&str, i32)], o: Option<&[u8]>, g: &Grid) -> usize {
    xs.iter().map(|x| x.0.len()).sum::<usize>() + o.map_or(0, |x| x.len()) + g.len()
}
pub fn hidden(h: Hidden) -> i32 { h.a }
pub fn nested(n: Node) -> usize { n.next.len() }
pub fn cloned(o: Vec<Odd>) -> i32 { o.to_vec().iter().fold(0, |n, x| n ^ x.a) }
pub fn beside(o: Option<(&str, Odd)>) -> i32 { o.map_or(0, |x| x.1.a) }
pub fn left(o: Vec<Odd>) -> std::iter::Peekable<std::vec::IntoIter<Odd>> { o.into_iter().peekable() }
pub fn method(t: Twice) -> i32 { t.twice() }
pub fn forever(s: &'static str) -> usize { s.len() }
pub fn shown(s: &Shape) -> String { format!("{:?}", s) }
'''


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


def fill(path, bodies):
    """Replace each function's body, whatever it is now."""
    text = path.read_text()
    for name, body in bodies.items():
        text, n = re.subn(rf"(pub fn {name}\(.*\{{\n)(?:.*\n)*?\}}\n", lambda m: f"{m[1]}    {body.strip()}\n}}\n", text, count=1)
        assert n == 1, name
    path.write_text(text)


class Types(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.src = pathlib.Path(self.dir.name, "src")
        self.port = pathlib.Path(self.dir.name, "port")

    def prime(self, files):
        for name, text in files.items():
            path = self.src / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text.lstrip())
        done = run("prime", self.src, self.port)
        self.assertEqual(done.returncode, 0, done.stderr)

    def painted(self, right, wrong, others):
        """`right` bodies match, each of the `wrong` ones is caught, and `others` have these lines in check's output."""
        for module, bodies in right.items():
            fill(self.port / f"src/{module}.blood", bodies)
        done = run("check", self.port, "--seed", 5)
        for module, bodies in right.items():
            for name in bodies:
                if name not in others:
                    self.assertRegex(done.stdout, rf"(?i)█ \S+\.{name.replace('_', '_?')} ", done.stderr)
        for name, line in others.items():
            self.assertRegex(done.stdout, rf"(?i)\S+\.{name.replace('_', '_?')} .*{line}")
        for module, bodies in wrong.items():
            # Several mistakes for one function are tried one after another.
            for k in range(max(map(len, bodies.values()))):
                now = {name: choices[k] for name, choices in bodies.items() if k < len(choices)}
                fill(self.port / f"src/{module}.blood", now)
                out = run("check", self.port, "--seed", 5)
                for name in now:
                    self.assertRegex(out.stdout, rf"(?i)✗ \S+\.{name.replace('_', '_?')} ", out.stderr)

    COUNT = "let out: Map<{0}, {1}> = Map.new()\n    for w in {2} {{ out.insert(w.clone(), (out.lookup(w) ?? {3}) + {4}) }}\n    {5}\n    out"
    LOSE = "if out.len() > 0 { out.remove(out.keys_view()[0].clone()) }"

    def test_python(self):
        self.prime({"geo.py": PYTHON, "shapes.py": "import dataclasses\n\n@dataclasses.dataclass(frozen=True, slots=True)\nclass Size:\n    w: int\n    h: int\n"})
        chars = "let out: Map<str, i64> = Map.new()\n    for c in s.chars() {\n        let w = \"\"\n        w.push_char(c)\n        out.insert(w.clone(), (out.lookup(w) ?? 0) + 1)\n    }\n    "
        invert = "let out: Map<str, Vec<i64>> = Map.new()\n    for k in d.keys_view() {\n        let v = d.lookup(k) ?? \"\"\n        let all = out.lookup(v) ?? []\n        all.push(k)\n        out.insert(v, all)\n    }\n    out"
        pick = "let out: Vec<(str, Option<Point>)> = []\n    for k in d.keys_view() {\n        if d.get_view(k) is .Some(v) { out.push((k.clone(), if v.0 % 2 != 0 { .Some(v.1.clone()) } else { .None })) }\n    }\n    out"
        changed = "let out = d.clone()\n    out.insert(\"a\", 1)\n    (1, out)"
        self.painted({"geo": {
            "flip": "Point { x: 0.0 - p.x, y: p.y, label: p.label.clone() }", "swap": "(t.1, t.0)", "pair": "Pair { a: p.a + 1, b: p.b.clone() }",
            "moved": "Point { x: p.x + 1.0, y: p.y, label: p.label.clone() }",
            "conf": 'Conf { name: "${c.name}${c.name}", size: c.size }', "count": chars + "out", "invert": invert,
            "turn": "(b.w * b.h, shapes.Size { w: b.h, h: b.w })", "step": 'if way == "up" { n + 1 } else { n - 1 }', "pick": pick,
            "hidden_change": "d.len().to_i64()", "not_a_tuple": "(n, n)", **dict.fromkeys(("sets_key", "updates", "merges"), changed),
            "sets_field": "let out = p.clone()\n    out.x = 1.0\n    (1.0, out)",
        }}, {"geo": {
            **dict.fromkeys(("sets_key", "updates", "merges"), ["(1, d.clone())"]), "sets_field": ["(1.0, p.clone())"],
            "flip": ["Point { x: 0.0 - p.x, y: p.y, label: .None }", "Point { x: p.x, y: p.y, label: p.label.clone() }"],
            "swap": ["t"], "pair": ["Pair { a: p.a, b: p.b.clone() }"], "conf": ["Conf { name: c.name.clone(), size: c.size }"],
            "count": [chars + self.LOSE + "\n    out", chars.replace("+ 1)", "+ 2)") + "out", chars + 'out.insert("zz", 1)\n    out'],
            "invert": [invert.replace("all.push(k)", "all = [k]")], "turn": ["(b.w * b.h, shapes.Size { w: b.w, h: b.h })"],
            "step": ["n + 1"], "pick": [pick.replace("v.0 % 2 != 0", "v.0 % 2 == 0")],
        }}, {
            "hidden_change": "can't be painted +changes its argument d", "not_a_tuple": "too few inputs",
            "checked": "missing or unsupported type", "by_float": "missing or unsupported type",
        })
        out = run("scan", self.src).stdout
        self.assertIn("░ geo.pick(Map<str, (i64, geo.Point)>) -> Vec<(str, Option<geo.Point>)>", out)

    def test_domains_reach_inside(self):
        self.prime({"m.py": "def f(t: tuple[int, str], d: dict[str, int]) -> int:\n    assert 3 <= t[0] <= 9 and set(d) <= {'k', 'l'} and set(d.values()) <= {5, 6}\n    return t[0] + sum(d.values())\n"})
        config = self.port / "paint.json"
        settings = json.loads(config.read_text())
        good = {"t": {"parts": [{"range": [3, 9]}, None]}, "d": {"keys": {"values": ["k", "l"]}, "range": [5, 6]}}
        fill(self.port / "src/m.blood", {"f": "let sum = t.0\n    for k in d.keys_view() { sum += d.lookup(k) ?? 0 }\n    sum"})
        config.write_text(json.dumps({**settings, "domains": {"m.f": good}}))
        self.assertRegex(run("check", self.port).stdout, r"█ m\.f ")
        for bad, why in (({"t": {"parts": [{}]}}, "no tuple of 1 parts"), ({"d": {"fields": {"x": {}}}}, "has no field x"),
                         ({"t": {"values": [0.5]}}, "fits no part")):
            config.write_text(json.dumps({**settings, "domains": {"m.f": bad}}))
            self.assertIn(why, run("check", self.port).stderr)

    def test_draft_reads_and_makes_records(self):
        self.prime({"m.py": "from dataclasses import dataclass\n\n@dataclass\nclass P:\n    x: int\n\ndef f(t: P) -> int:\n    return t.x\n\ndef g(x: int) -> int:\n    return f(P(x))\n\ndef h(x: int) -> int:\n    return x * 2\n"})
        out = run("draft", self.port).stdout
        for name in "fgh":
            self.assertRegex(out, rf"█ m\.{name} ")

    @unittest.skipUnless(shutil.which("go"), "needs go")
    def test_go(self):
        self.prime({"go.mod": "module example.com/x\n\ngo 1.21\n", "geo/geo.go": GO, "area/area.go": GO_USER})
        count = "let out: Map<i32, i64> = Map.new()\n    for c in s.chars() { out.insert(c.to_i32(), (out.lookup(c.to_i32()) ?? 0) + 1) }\n    "
        always = 'let out: Map<str, i64> = Map.new()\n    out.insert("d", 4)\n    out.insert("c", 3)\n    out.insert("b", 2)\n    out.insert("a", 1)\n    out'
        # A list inside the map is changed, so the map comes back too.
        hidden = "let out: Map<str, Vec<i64>> = Map.new()\n    for k in m.keys_view() {\n        let v = m.lookup(k) ?? []\n        if v.len() > 0 { v[0] = -5000 }\n        out.insert(k.clone(), v)\n    }\n    (m.len().to_i64(), out)"
        self.painted({"geo": {
            "flip": "Point { x: 0.0 - p.x, y: p.y, label: p.label.clone() }", "div_mod": "(a / b, a % b)",
            "parse": 'if n < 0 { fail paint.Raise { kind: "error" } }\n    (s.clone(), n)', "count": count + "out",
            "meta": '("${s.name}!", s.meta.clone())', "always": always, "hidden_change": hidden,
        }, "area": {"shift": "(geo.Point { x: p.x + by.to_f64(), y: p.y, label: p.label.clone() }, by)"}}, {"geo": {
            "flip": ['Point { x: 0.0 - p.x, y: p.y, label: "" }'], "div_mod": ["(a % b, a / b)"], "parse": ["(s.clone(), n)"],
            "count": [count + self.LOSE + "\n    out"], "meta": ['("${s.name}!", Map.new())'], "always": [always.replace("4)", "5)")],
            "hidden_change": ["(m.len().to_i64(), m.clone())"],
        }}, {
            # The same map in another order each time is still one result.
            "always": "too few inputs +every input gives",
            "deletes": "not written", "sets_key": "not written", "private": "not written", "nested": "not written",
        })

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_typescript(self):
        self.prime({"geo.ts": TYPESCRIPT})
        count = self.COUNT.format("str", "f64", 's.split(" ")', "0.0", "1.0", "{}")
        totals = "let out: Map<str, f64> = Map.new()\n    for k in m.keys_view() { out.insert(k.clone(), (m.lookup(k) ?? []).len().to_f64()) }\n    out"
        self.painted({"geo": {
            "flip": "Point { x: 0.0 - p.x, y: p.y, label: p.label.clone() }", "swap": "(t.1, t.0)", "count": count.replace("{}", ""), "totals": totals,
            "total": 'TotalResult { sum: arg0.size + (if side == "left" { arg0.nested.deep ?? 0.0 } else { 0.0 }) }',
            "part": "(p.x ?? 1.0) - (p.y ?? 2.0)", "color": 'if c == "r" { n } else { 0.0 - n }', "extra": "p.clone()",
            "hidden_change": "p.xs.len().to_f64()",
        }}, {"geo": {
            "flip": ['Point { x: 0.0 - p.x, y: p.y, label: .Some(p.label.clone() ?? "") }'], "swap": ["t"], "count": [count.replace("{}", self.LOSE)],
            "totals": [totals.replace(".to_f64()", ".to_f64() * 2.0")], "total": ["TotalResult { sum: arg0.size }"], "part": ["(p.x ?? 0.0) - (p.y ?? 2.0)"],
            "color": ['if c == "Red" { n } else { 0.0 - n }'],
        }}, {
            "extra": "too few inputs", "hidden_change": "can't be painted +changes its argument p", "sets_field": "not written",
            "taken": "changes its argument xs", "sets_key": "not written", "nested": "not written",
            "thing": "not written", "named": "missing or unsupported type",
        })

    @unittest.skipUnless(shutil.which("cargo"), "needs cargo")
    def test_rust(self):
        self.prime({"geo.rs": RUST})
        count = self.COUNT.format("str", "u64", "words", "0", "1", "{}")
        sums = 'if m.len() == 0 { fail paint.Raise { kind: "error" } }\n    let a: i64 = 0\n    let b: u64 = 0\n    for k in m.keys_view() {\n        a += k\n        if m.get_view(k) is .Some(v) { b += v.1.len() }\n    }\n    (a, b)'
        side = 'if s.side == "Left" && d == "Left" { ("Left", s.at.len()) } else { ("Right", s.meta.len()) }'
        # It clones once, and nothing else does.
        cloned = "let n: i32 = 0\n    for x in o { n = n ^ (x.a + 1) }\n    n"
        borrowed = "let n = g.len()\n    for x in xs { n += x.0.len() }\n    if o is .Some(b) { n += b.len() }\n    n"
        self.painted({"geo": {
            "flip": "Point { x: 0.0 - p.x, label: p.label.clone() }", "swap": "(t.1, t.0)", "count": count.replace("{}", ""), "sum": sums, "side": side, "borrowed": borrowed, "hidden": "h.a", "method": "t.a * 2", "cloned": cloned,
        }}, {"geo": {
            "flip": ["Point { x: 0.0 - p.x, label: .None }"], "swap": ["t"], "count": [count.replace("{}", self.LOSE)],
            "sum": [sums.replace("a += k", "a -= k")], "side": [side.replace('"Right"', '"right"')], "borrowed": [borrowed.replace("g.len()", "0")], "hidden": ["0"], "method": ["t.a + t.a + 1"], "cloned": [cloned.replace("x.a + 1", "x.a"), cloned.replace("+ 1", "+ 2")],
        }}, {
            "nested": "not written", "beside": "missing or unsupported type", "left": "return type is missing or unsupported",
            "Twice_twice": "not written",
            "shown": "doesn't compile on its own", "forever": "doesn't compile on its own",
        })


if __name__ == "__main__":
    unittest.main()
