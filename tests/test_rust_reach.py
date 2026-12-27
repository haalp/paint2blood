"""What the Rust adapter takes besides plain data: python3 -m unittest tests.test_rust_reach. They need blood and cargo on PATH."""
import pathlib, re, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

MANIFEST = """[package]
name = "reach"
version = "0.1.0"
edition = "2021"

[features]
default = ["fast"]
fast = []
"""

# Types with lifetimes, options in options, borrowed or owned texts, and tuple fields that a feature chooses.
LASTING = r'''use std::borrow::Cow;

/// A type that borrows what it is about.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Input<'h> {
    haystack: &'h [u8],
    start: usize,
    end: usize,
}

impl<'h> Input<'h> {
    pub const LEAST: usize = 2;
    pub fn whole(haystack: &'h [u8]) -> Input<'h> { Input { haystack, start: 0, end: haystack.len() } }
    pub fn rest(&self) -> &'h [u8] { if self.start <= self.end && self.end <= self.haystack.len() { &self.haystack[self.start..self.end] } else { &[] } }
    pub fn long(&self) -> bool { self.rest().len() >= Self::LEAST }
    pub fn skip(&mut self, n: usize) { self.start = self.start.saturating_add(n).min(self.end) }
}

pub fn first(input: Input<'_>) -> Option<u8> { input.rest().first().copied() }

#[derive(Clone, Debug, PartialEq)]
pub enum Word<'a> { Plain(&'a str), Count { of: &'a str, times: usize } }

pub fn length(w: &Word<'_>) -> usize { match w { Word::Plain(s) => s.len(), Word::Count { of, times } => of.len().wrapping_mul(*times) } }

/// What was set, and what was set to nothing.
#[derive(Clone, Debug, Default)]
pub struct Limits { size: Option<Option<usize>>, name: Option<Option<String>> }

impl Limits {
    pub fn size(&self) -> Option<usize> { self.size.unwrap_or(Some(100)) }
    pub fn over(&self, o: Limits) -> Limits { Limits { size: o.size.or(self.size), name: o.name.or(self.name.clone()) } }
}

pub fn plain(s: Cow<'_, str>) -> usize { s.len() }
pub fn spaced(s: &str) -> Cow<'_, str> { if s.contains(' ') { Cow::Owned(s.replace(' ', "_")) } else { Cow::Borrowed(s) } }

#[derive(Clone, Debug)]
pub struct Cache(#[cfg(feature = "fast")] Option<u32>, #[cfg(not(feature = "fast"))] ());

pub fn cached(c: &Cache) -> u32 { c.0.map_or(7, |x| x / 2) }
'''

# Iterators that go in are lists, and so are those that come back; one that is held is what is left of it.
GOING = r'''use std::cmp::Ordering;
use std::fmt::Debug;
use std::iter::{Fuse, Peekable, Zip};

/// Takes from both in turn.
#[derive(Debug)]
pub struct Turns<I, J> { i: Fuse<I>, j: Fuse<J>, second: bool }

macro_rules! clone_fields { ($($f:ident),*) => { fn clone(&self) -> Self { Self { $($f: self.$f.clone(),)* } } } }
impl<I: Clone, J: Clone> Clone for Turns<I, J> { clone_fields!(i, j, second); }

pub fn turns<I, J>(i: I, j: J) -> Turns<<I as IntoIterator>::IntoIter, J::IntoIter> where I: IntoIterator, J: IntoIterator<Item = I::Item> {
    Turns { i: i.into_iter().fuse(), j: j.into_iter().fuse(), second: false }
}

impl<I, J> Iterator for Turns<I, J> where I: Iterator, J: Iterator<Item = I::Item> {
    type Item = I::Item;
    fn next(&mut self) -> Option<Self::Item> {
        self.second = !self.second;
        if self.second { match self.i.next() { None => self.j.next(), x => x } } else { match self.j.next() { None => self.i.next(), x => x } }
    }
}

pub fn largest<I: Iterator>(it: I) -> Option<I::Item> where I::Item: Ord { it.max() }
pub fn ahead(it: &mut Peekable<std::vec::IntoIter<i64>>) -> usize { let mut n = 0; while it.next_if(|x| *x > 0).is_some() { n += 1 } n }
pub fn best<I, F>(it: I, mut by: F) -> Option<I::Item> where I: IntoIterator, F: FnMut(&I::Item, &I::Item) -> Ordering { it.into_iter().reduce(|a, b| if by(&a, &b) == Ordering::Less { b } else { a }) }
pub fn pairs<I, J>(i: I, j: J) -> Zip<I::IntoIter, J::IntoIter> where I: IntoIterator, J: IntoIterator { i.into_iter().zip(j) }
pub fn evens(xs: &[i64]) -> impl Iterator<Item = i64> + '_ { xs.iter().copied().filter(|x| x % 2 == 0) }
pub fn filled(f: impl Fn() -> i64, n: u8) -> Vec<i64> { (0..n).map(|_| f()).collect() }
'''

# A field that can't be written down, texts and lists that are shared, and an iterator of the project's own.
HELD = r'''use std::sync::Arc;

pub trait Finder: Send + Sync + std::fmt::Debug { fn find(&self, s: &[u8]) -> Option<usize>; }

/// Something with a function inside that nobody can write down.
#[derive(Clone, Debug)]
pub struct Quick { by: Arc<dyn Finder> }

#[derive(Clone, Debug, Default)]
pub struct Config { quick: Option<Quick>, limit: Option<usize>, #[cfg(test)] seen: bool }

impl Config {
    pub fn limit(mut self, n: usize) -> Config { self.limit = Some(n); self }
    pub fn has_quick(&self) -> bool { self.quick.is_some() }
    pub fn most(&self) -> usize { self.limit.unwrap_or(10) }
    pub fn told(&self) -> usize { if self.has_quick() { 1 } else { self.most() } }
}

/// Texts and lists that are shared.
#[derive(Clone, Debug, PartialEq)]
pub struct Names { all: Arc<[u32]>, first: Arc<str> }

pub fn total(n: &Names) -> usize { n.all.len() + n.first.len() }
pub fn boxed(xs: Box<[i32]>) -> usize { xs.len() }

#[derive(Clone)]
pub struct Steps { at: u32, end: u32 }
impl Iterator for Steps { type Item = u32; fn next(&mut self) -> Option<u32> { if self.at < self.end { self.at += 1; Some(self.at) } else { None } } }
pub fn steps(n: u8) -> Vec<u32> { let mut out = vec![]; for x in (Steps { at: 3, end: n as u32 }) { out.push(x) } out }
'''

# A crate that uses the types of the one next to it.
NEXT = {
    "shape/Cargo.toml": '[package]\nname = "tiny-shape"\nversion = "0.1.0"\nedition = "2021"\n\n[features]\nnamed = []\n',
    "shape/src/lib.rs": "pub mod span;\npub use crate::span::Span;\npub fn double(n: usize) -> usize { n.wrapping_mul(2) }\n",
    "shape/src/span.rs": """#[derive(Clone, Debug, PartialEq)]
pub struct Span { pub start: usize, pub end: usize, #[cfg(feature = "named")] pub name: String, #[cfg(not(feature = "named"))] pub number: u8 }
""",
    "user/Cargo.toml": """[package]
name = "user"
version = "0.1.0"
edition = "2021"

[dependencies]
tiny-shape = { path = "../shape", version = "0.1", features = ["named"] }
""",
    "user/src/lib.rs": """use tiny_shape::Span;

pub fn width(s: &Span) -> usize { s.end.saturating_sub(s.start) + s.name.len() }
pub fn called(s: &tiny_shape::span::Span) -> String { format!("{}!", s.name) }
pub fn mapped(n: usize) -> usize { tiny_shape::double(n) + 1 }
""",
}

GOING_PORT = {
    "turns": "Turns { i: i.clone(), j: j.clone(), second: false }",
    "largest": "if it.is_empty() { return .None }\n    let most = it[0]\n    for x in it { if x > most { most = x } }\n    .Some(most)",
    "ahead": "let n: u64 = 0\n    while n < it.len() && it[n] > 0 { n += 1 }\n    (n, it[n..it.len()].to_vec())",
    "best": "if it.is_empty() { return .None }\n    let most = it[0]\n    for i in 1..it.len() { if by(most, it[i]) == .Less { most = it[i] } }\n    .Some(most)",
    "pairs": "[(i[k], j[k]) for k in 0..std.num.min(i.len(), j.len())]",
    "evens": "[x for x in xs if x % 2 == 0]",
    "filled": "[f() for _k in 0..n.to_u64()]",
    "turns_next": """let first = !this.second
    let own = if first { !this.i.is_empty() } else { this.j.is_empty() }
    let xs = if own { this.i.clone() } else { this.j.clone() }
    if xs.is_empty() { return (.None, Turns { second: first, ..this.clone() }) }
    let rest = xs[1..xs.len()].to_vec()
    (.Some(xs[0]), if own { Turns { i: rest, j: this.j.clone(), second: first } } else { Turns { i: this.i.clone(), j: rest, second: first } })""",
}


def run(*args):
    return subprocess.run([ROOT / "paint2blood", *map(str, args)], capture_output=True, text=True, timeout=1800)


class RustReach(unittest.TestCase):
    def primed(self, source):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / "src").mkdir()
        (root / "Cargo.toml").write_text(MANIFEST)
        (root / "src/lib.rs").write_text(source)
        done = run("prime", root / "src", root / "port")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return root / "port"

    def test_lifetimes_and_options_in_options(self):
        port = self.primed(LASTING)
        done = run("draft", port, "--seed", 5)
        self.assertIn("9 of 11 unwritten functions drafted and matching the original", done.stdout + done.stderr)
        self.assertRegex(done.stdout, r"░ lib\.spaced +can't translate the type Cow")
        text = (port / "src/lib.blood").read_text()
        self.assertIn("pub fn spaced(s: str) -> str", text)
        done = run("check", port, "--seed", 6)
        self.assertIn("9 painted, 0 differ", done.stdout)

    def test_a_field_without_a_kind_is_left_out(self):
        port = self.primed(HELD)
        said = run("scan", port.parent / "src").stdout
        self.assertIn("lib.Config_has_quick: uses quick, whose type has no equal in Blood", said)
        self.assertIn("lib.Config_told: calls Config_has_quick, which can't be painted", said)
        self.assertIn("6 of 8 functions can be painted", said)
        done = run("draft", port, "--seed", 5)
        self.assertIn("5 of 6 unwritten functions drafted and matching the original", done.stdout, done.stdout + done.stderr)

    def test_types_of_a_crate_next_to_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for path, text in NEXT.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text)
            said = run("scan", root / "user/src").stdout
            # What is called over there would have to be ported too.
            self.assertIn("lib.mapped: depends on tiny_shape/lib.double", said)
            self.assertIn("lib.width(tiny_shape_span.Span) -> u64", said)
            self.assertIn("2 of 3 functions can be painted", said)
            done = run("prime", root / "user/src", root / "port")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            done = run("draft", root / "port", "--seed", 5)
            self.assertIn("2 of 2 unwritten functions drafted and matching the original", done.stdout, done.stdout + done.stderr)

    def written(self, bodies):
        port = self.primed(GOING)
        path = port / "src/lib.blood"
        text = path.read_text()
        for name, body in bodies.items():
            text, n = re.subn(rf"(pub fn {name}\(.*\{{\n)    fail paint\.Raise .*\n", lambda m: f"{m[1]}    {body}\n", text)
            self.assertEqual(n, 1, name)
        path.write_text(text)
        return run("check", port, "--seed", 6)

    def test_iterators_are_lists(self):
        done = self.written(GOING_PORT)
        self.assertIn("8 painted, 0 differ, 0 too few inputs, 0 not written", done.stdout, done.stdout + done.stderr)

    def test_a_wrong_iterator_is_caught(self):
        done = self.written({**GOING_PORT, "evens": "[x for x in xs if x % 2 != 0]", "best": "if it.is_empty() { .None } else { .Some(it[0]) }"})
        self.assertIn("6 painted, 2 differ", done.stdout, done.stdout + done.stderr)
