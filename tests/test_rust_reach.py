"""What the Rust adapter takes besides plain data: python3 -m unittest tests.test_rust_reach. They need blood and cargo on PATH."""
import os, pathlib, re, subprocess, tempfile, unittest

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

# More of them, which drafts have to translate.
MORE = r'''
#[derive(Clone, Debug)]
pub struct Back<I: Iterator> { top: Option<I::Item>, iter: I }
impl<I: Iterator> Back<I> {
    pub fn put(&mut self, x: I::Item) -> Option<I::Item> { self.top.replace(x) }
    pub fn with(mut self, x: I::Item) -> Self { self.put(x); self }
}
impl<I: Iterator> Iterator for Back<I> {
    type Item = I::Item;
    fn next(&mut self) -> Option<I::Item> { match self.top { None => self.iter.next(), ref mut some => some.take() } }
    fn size_hint(&self) -> (usize, Option<usize>) { let (a, b) = self.iter.size_hint(); if self.top.is_some() { (a + 1, b.map(|x| x + 1)) } else { (a, b) } }
}
pub fn total(it: std::vec::IntoIter<i32>) -> i64 { let mut it = it; let mut n = 0; while let Some(x) = it.next() { if let Some(y) = it.next_back() { n += (x as i64) * (y as i64) } else { n += 1 } } n }
pub fn runs(it: Peekable<std::vec::IntoIter<i32>>, _o: Option<i32>) -> Vec<(i32, usize)> { let mut it = it; let mut out = vec![]; while let Some(x) = it.next() { let mut n = 1; while it.next_if_eq(&x).is_some() { n += 1 } out.push((x, n)) } out }
pub fn has<I: IntoIterator, F: FnMut(I::Item) -> bool>(it: I, f: F) -> bool { it.into_iter().any(f) }
pub fn hasnt<I: Iterator>(mut it: I, f: fn(I::Item) -> bool) -> bool { !it.any(f) }
pub fn joined<I, J>(i: I, j: J) -> std::iter::Chain<I::IntoIter, J::IntoIter> where I: IntoIterator, J: IntoIterator<Item = I::Item> { i.into_iter().chain(j) }
pub fn numbered(xs: Vec<u8>) -> std::iter::Rev<std::vec::IntoIter<u8>> { xs.into_iter().rev() }
pub fn all_turns(a: Vec<i64>, b: Vec<i64>) -> i64 { let mut n = 0; for x in turns(a, b) { n = n.max(x) } n }
pub struct Kept { it: Peekable<std::vec::IntoIter<i32>>, seen: u32 }
impl Kept {
    pub fn while_same(&mut self, y: i32) -> usize { let mut n = 0; while self.it.next_if_eq(&y).is_some() { n += 1; self.seen += 1 } if let Some(z) = self.it.peek() { n += *z as usize % 3 } while self.it.next_if(|v| *v > y).is_some() { n += 10 } n }
    pub fn rest(self) -> i32 { self.it.map(|x| x / 2).fold(0, |a, b| a ^ b) }
}
pub struct Buffer { it: Fuse<std::vec::IntoIter<i32>>, seen: Vec<i32> }
impl Buffer {
    pub fn fill(&mut self, n: usize) { let more = n.saturating_sub(self.seen.len()); self.seen.extend(self.it.by_ref().take(more)); }
    pub fn small(&mut self) -> (bool, Option<i32>) { let a = self.it.any(|x| x < 0); (a, self.it.next()) }
    pub fn big(&mut self) -> (bool, Option<usize>) { let a = self.it.all(|x| x > -50); let b = self.it.position(|x| x % 2 == 0); (a, b) }
    pub fn far(&mut self, n: usize) -> (Option<i32>, Option<i32>) { let a = self.it.nth(n % 7); (a, self.it.find(|x| *x > 10)) }
}
pub fn backwards(it: std::vec::IntoIter<i32>) -> i64 { it.rfold(1, |a, x| a / 2 + x as i64) }
pub fn twice(mut it: std::vec::IntoIter<i32>) -> i32 { if it.any(|x| x > 5) { it.next().unwrap_or(-1) } else { it.len() as i32 } }

/// Goes over a list of the caller's.
#[derive(Debug)]
pub struct Borrowed<'a>(std::slice::Iter<'a, u16>);
impl<'a> Iterator for Borrowed<'a> { type Item = u16; fn next(&mut self) -> Option<u16> { self.0.next().map(|x| x / 2) } }
pub fn borrowed(xs: &[u16]) -> Borrowed<'_> { Borrowed(xs.iter()) }

/// Literals, or no end of them.
pub struct Literals { all: Option<Vec<Vec<u8>>> }
impl Literals {
    pub fn push(&mut self, x: Vec<u8>) { let all = match self.all { None => return, Some(ref mut all) => all }; if all.last().map_or(false, |y| y == &x) { return; } all.push(x); }
    pub fn clear(&mut self) { let all = match self.all { None => return, Some(ref mut all) => all }; for x in all.iter_mut() { x.clear(); } }
}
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

# A crate that uses types of others that Cargo has fetched, in several versions, and of one that it hasn't.
KEPT = {
    "home/registry/src/index/dots-1.2.3/Cargo.toml": '[package]\nname = "dots"\nversion = "1.2.3"\nedition = "2021"\n',
    "home/registry/src/index/dots-1.2.3/src/lib.rs": """use std::ops::Deref;

pub trait Part: Copy { fn most() -> Self; }
impl Part for u8 { fn most() -> u8 { 255 } }

#[derive(Clone, Debug, PartialEq)]
pub struct Dot { pub x: u32, pub y: u32 }
macro_rules! steps { ($name:ident) => { impl $name { pub fn step(&self) -> u32 { 7 } } } }
steps!(Dot);
impl Dot { pub fn turned(&self) -> Dot { Dot { x: self.y, y: self.x } } }

#[derive(Clone, Debug, PartialEq)]
pub struct Grid<T> { pub side: u32, pub all: Vec<T> }
impl<T: Part> Deref for Grid<T> { type Target = [T]; fn deref(&self) -> &<Self as Deref>::Target { &self.all } }
""",
    "home/registry/src/index/dots-2.0.0/Cargo.toml": '[package]\nname = "dots"\nversion = "2.0.0"\nedition = "2021"\n',
    "home/registry/src/index/dots-2.0.0/src/lib.rs": "pub struct Dot;\n",
    "home/registry/src/index/scripted-0.3.1/Cargo.toml": '[package]\nname = "scripted"\nversion = "0.3.1"\nedition = "2021"\n',
    "home/registry/src/index/scripted-0.3.1/build.rs": "fn main() {}\n",
    "home/registry/src/index/scripted-0.3.1/src/lib.rs": "pub struct Done { pub n: u8 }\n",
    "user/Cargo.toml": """[package]
name = "user"
version = "0.1.0"
edition = "2021"

[dependencies]
dots = "1.2"
scripted = "0.3"
far-away = { version = "1", default-features = false }
""",
    "user/src/lib.rs": """use dots::{Dot, Grid};
use far_away::Star;

pub fn wide(d: &Dot) -> u32 { d.x.max(d.y) }
pub fn top(g: &Grid<u8>) -> u8 { g.iter().copied().max().unwrap_or(0) }
pub fn turn(d: &Dot) -> Dot { d.turned() }
pub fn plain(n: u32) -> u32 { n / 2 }
pub struct Walk { pub n: u32 }
macro_rules! steps { ($name:ident) => { impl $name { pub fn step(&self) -> u32 { self.n / 3 } } } }
steps!(Walk);
pub fn far(s: &Star) -> u32 { s.n }
pub fn first(s: far_away::Sky) -> u32 { s.n }
pub fn scripted(d: &scripted::Done) -> u8 { d.n }
""",
}

# A generic type in a file that doesn't know what it is used for.
APART = {
    "Cargo.toml": '[package]\nname = "apart"\nversion = "0.1.0"\nedition = "2021"\n',
    "src/interval.rs": """
pub trait Interval: Copy + std::fmt::Debug + PartialEq { fn low(&self) -> u32; fn high(&self) -> u32; }

#[derive(Clone, Debug, PartialEq)]
pub struct Set<I> { all: Vec<I>, folded: bool }

impl<I: Interval> Set<I> {
    pub fn push(&mut self, x: I) { self.all.push(x); self.folded = false }
    pub fn len(&self) -> usize { self.all.len() }
}
""",
    "src/lib.rs": """
use crate::interval::{Interval, Set};
mod interval;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Bytes { a: u8, b: u8 }
impl Interval for Bytes { fn low(&self) -> u32 { self.a as u32 } fn high(&self) -> u32 { self.b as u32 } }

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Chars { a: char, b: char }
impl Interval for Chars { fn low(&self) -> u32 { self.a as u32 } fn high(&self) -> u32 { self.b as u32 } }

#[derive(Clone, Debug)]
pub struct ByteClass { set: Set<Bytes> }
impl ByteClass { pub fn size(&self) -> usize { self.set.len() + 1 } }

#[derive(Clone, Debug)]
pub struct CharClass { set: Set<Chars> }
impl CharClass { pub fn size(&self) -> usize { self.set.len() * 2 } }
""",
}

# Sets of ranges over a trait whose methods have bodies, for two types, that are changed in place.
SETS = {"Cargo.toml": MANIFEST, "src/interval.rs": r'''use core::fmt::Debug;

/// Ranges in order.
#[derive(Clone, Debug, PartialEq)]
pub struct Set<I> { ranges: Vec<I>, folded: bool }

impl<I: Interval> Set<I> {
    pub fn new<T: IntoIterator<Item = I>>(intervals: T) -> Set<I> {
        let ranges: Vec<I> = intervals.into_iter().collect();
        let folded = ranges.is_empty();
        let mut set = Set { ranges, folded };
        set.canonicalize();
        set
    }
    pub fn push(&mut self, mut interval: I) {
        let Err(i) = self.ranges.binary_search(&interval) else { return; };
        let mut start = i;
        if let Some(before_i) = i.checked_sub(1) {
            let before = &self.ranges[before_i];
            if let Some(union) = before.union(&interval) { interval = union; start = before_i; }
        }
        let mut end = i;
        for after_i in i..self.ranges.len() {
            let after = &self.ranges[after_i];
            let Some(union) = interval.union(after) else { break; };
            interval = union;
            end = after_i + 1;
        }
        self.ranges.splice(start..end, core::iter::once(interval));
        self.folded = false;
    }
    pub fn iter(&self) -> SetIter<'_, I> { SetIter(self.ranges.iter()) }
    pub fn intervals(&self) -> &[I] { &self.ranges }
    pub fn intersect(&mut self, other: &Set<I>) {
        if self.ranges.is_empty() { return; }
        if other.ranges.is_empty() { self.ranges.clear(); self.folded = true; return; }
        let drain_end = self.ranges.len();
        let mut ita = 0..drain_end;
        let mut itb = 0..other.ranges.len();
        let mut a = ita.next().unwrap();
        let mut b = itb.next().unwrap();
        loop {
            if let Some(ab) = self.ranges[a].intersect(&other.ranges[b]) { self.ranges.push(ab); }
            let (it, aorb) = if self.ranges[a].upper() < other.ranges[b].upper() { (&mut ita, &mut a) } else { (&mut itb, &mut b) };
            match it.next() { Some(v) => *aorb = v, None => break }
        }
        self.ranges.drain(..drain_end);
        self.folded = self.folded && other.folded;
    }
    fn canonicalize(&mut self) {
        if self.is_canonical() { return; }
        self.ranges.sort();
        assert!(!self.ranges.is_empty());
        let mut canonical_index = 0;
        for next_index in 1..self.ranges.len() {
            let (before, after) = self.ranges.split_at_mut(next_index);
            let canonical = &mut before[canonical_index];
            let next = &after[0];
            if let Some(union) = canonical.union(next) { *canonical = union; }
            else { canonical_index += 1; if canonical_index != next_index { before[canonical_index] = *next; } }
        }
        self.ranges.truncate(canonical_index + 1);
    }
    fn is_canonical(&self) -> bool {
        for pair in self.ranges.windows(2) {
            if pair[0] >= pair[1] { return false; }
            if pair[0].is_contiguous(&pair[1]) { return false; }
        }
        true
    }
}

#[derive(Debug)]
pub struct SetIter<'a, I>(core::slice::Iter<'a, I>);

impl<'a, I> Iterator for SetIter<'a, I> {
    type Item = &'a I;
    fn next(&mut self) -> Option<&'a I> { self.0.next() }
}

pub trait Interval: Clone + Copy + Debug + Default + Eq + PartialEq + PartialOrd + Ord {
    type Bound: Bound;
    fn lower(&self) -> Self::Bound;
    fn upper(&self) -> Self::Bound;
    fn set_lower(&mut self, bound: Self::Bound);
    fn set_upper(&mut self, bound: Self::Bound);
    fn create(lower: Self::Bound, upper: Self::Bound) -> Self {
        let mut int = Self::default();
        if lower <= upper { int.set_lower(lower); int.set_upper(upper); } else { int.set_lower(upper); int.set_upper(lower); }
        int
    }
    fn union(&self, other: &Self) -> Option<Self> {
        if !self.is_contiguous(other) { return None; }
        let lower = core::cmp::min(self.lower(), other.lower());
        let upper = core::cmp::max(self.upper(), other.upper());
        Some(Self::create(lower, upper))
    }
    fn intersect(&self, other: &Self) -> Option<Self> {
        let lower = core::cmp::max(self.lower(), other.lower());
        let upper = core::cmp::min(self.upper(), other.upper());
        if lower <= upper { Some(Self::create(lower, upper)) } else { None }
    }
    fn is_contiguous(&self, other: &Self) -> bool {
        let lower1 = self.lower().as_u32();
        let upper1 = self.upper().as_u32();
        let lower2 = other.lower().as_u32();
        let upper2 = other.upper().as_u32();
        core::cmp::max(lower1, lower2) <= core::cmp::min(upper1, upper2).saturating_add(1)
    }
}

pub trait Bound: Copy + Clone + Debug + Eq + PartialEq + PartialOrd + Ord { fn as_u32(self) -> u32; }
impl Bound for u8 { fn as_u32(self) -> u32 { u32::from(self) } }
impl Bound for char { fn as_u32(self) -> u32 { u32::from(self) } }
''', "src/lib.rs": r'''use crate::interval::{Interval, Set, SetIter};
pub mod interval;

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq, PartialOrd, Ord)]
pub struct CharRange { start: char, end: char }
impl Interval for CharRange {
    type Bound = char;
    fn lower(&self) -> char { self.start }
    fn upper(&self) -> char { self.end }
    fn set_lower(&mut self, bound: char) { self.start = bound; }
    fn set_upper(&mut self, bound: char) { self.end = bound; }
}

#[derive(Clone, Copy, Debug, Default, Eq, PartialEq, PartialOrd, Ord)]
pub struct ByteRange { start: u8, end: u8 }
impl Interval for ByteRange {
    type Bound = u8;
    fn lower(&self) -> u8 { self.start }
    fn upper(&self) -> u8 { self.end }
    fn set_lower(&mut self, bound: u8) { self.start = bound; }
    fn set_upper(&mut self, bound: u8) { self.end = bound; }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Chars { set: Set<CharRange> }
impl Chars {
    pub fn new<I: IntoIterator<Item = CharRange>>(ranges: I) -> Chars { Chars { set: Set::new(ranges) } }
    pub fn push(&mut self, range: CharRange) { self.set.push(range); }
    pub fn iter(&self) -> CharsIter<'_> { CharsIter(self.set.iter()) }
    pub fn ranges(&self) -> &[CharRange] { self.set.intervals() }
    pub fn count(&self) -> usize { self.iter().filter(|r| r.start != r.end).count() }
    pub fn intersect(&mut self, other: &Chars) { self.set.intersect(&other.set); }
}

#[derive(Debug)]
pub struct CharsIter<'a>(SetIter<'a, CharRange>);
impl<'a> Iterator for CharsIter<'a> { type Item = &'a CharRange; fn next(&mut self) -> Option<&'a CharRange> { self.0.next() } }

#[derive(Clone, Debug, PartialEq)]
pub struct Bytes { set: Set<ByteRange> }
impl Bytes {
    pub fn new<I: IntoIterator<Item = ByteRange>>(ranges: I) -> Bytes { Bytes { set: Set::new(ranges) } }
    pub fn push(&mut self, range: ByteRange) { self.set.push(range); }
    pub fn iter(&self) -> BytesIter<'_> { BytesIter(self.set.iter()) }
    pub fn intersect(&mut self, other: &Bytes) { self.set.intersect(&other.set); }
    pub fn total(&self) -> usize { let mut n = 0; for r in self.iter() { n += r.end as usize; } n }
}

#[derive(Debug)]
pub struct BytesIter<'a>(SetIter<'a, ByteRange>);
impl<'a> Iterator for BytesIter<'a> { type Item = &'a ByteRange; fn next(&mut self) -> Option<&'a ByteRange> { self.0.next() } }

/// Two ranges that go on in turn.
pub fn in_turn(n: u8, m: u8) -> Vec<u8> {
    let (mut a, mut b) = (0..n % 9, 3..m % 9);
    let mut out = vec![];
    loop {
        match a.next() { Some(x) => out.push(x), None => break }
        match b.next() { Some(x) => out.push(x), None => out.push(99) }
    }
    out.extend(b);
    out
}
'''}

# Parts of enums that are changed where they are, orders of pairs of records, and smaller things of the standard library.
SMALL = {"Cargo.toml": MANIFEST, "src/lib.rs": r'''use std::cmp::Ordering;
use std::slice;

/// One to three pairs.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Row { One((u8, u8)), Two([(u8, u8); 2]), Named(u8, u32) }

impl Row {
    pub fn reverse(&mut self) { match *self { Row::One(_) => {} Row::Two(ref mut x) => x.reverse(), Row::Named(ref mut a, ref mut n) => { *a = a.wrapping_add(1); *n = n.wrapping_mul(3); } } }
    pub fn as_slice(&self) -> &[(u8, u8)] { match *self { Row::One(ref r) => slice::from_ref(r), Row::Two(ref r) => &r[..], Row::Named(..) => &[] } }
    /// Gives what it had.
    pub fn next(&mut self) -> u32 { match *self { Row::Named(_, ref mut n) => { let had = *n; *n /= 2; had } _ => 0 } }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Place { at: usize, line: usize }

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Part { start: Place, end: Place }

impl Ord for Part { fn cmp(&self, other: &Part) -> Ordering { (&self.start, &self.end).cmp(&(&other.start, &other.end)) } }
impl PartialOrd for Part { fn partial_cmp(&self, other: &Part) -> Option<Ordering> { Some(self.cmp(other)) } }

#[derive(Clone, Debug, PartialEq)]
pub struct Limits { most: u32, nested: bool }
impl Default for Limits { fn default() -> Limits { Limits { most: 250, nested: true } } }

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Builder { limits: Limits, names: Vec<String> }
impl Builder { pub fn new() -> Builder { Builder::default() } }

pub fn bytes_of(c: char) -> Vec<u8> { c.encode_utf8(&mut [0; 4]).to_string().into_bytes() }
pub fn line_of(c: char, count: usize) -> String { core::iter::repeat(c).take(count % 50).collect() }
pub fn small(c: char) -> Option<u8> { u8::try_from(c).ok() }

/// A byte in a text, with capitals.
pub fn shown(b: u8) -> String {
    let mut bytes = [0u8; 10];
    let mut len = 0;
    for (i, mut b) in core::ascii::escape_default(b).enumerate() {
        if i >= 2 && b'a' <= b && b <= b'f' { b -= 32; }
        bytes[len] = b;
        len += 1;
    }
    core::str::from_utf8(&bytes[..len]).unwrap().to_string()
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Found { bytes: Vec<u8>, exact: bool }

pub fn sorted(all: &mut Vec<Found>) { all.sort(); }

pub struct Told { n: u32, sure: bool }
impl std::fmt::Debug for Told {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result { let tag = if self.sure { "Sure" } else { "Maybe" }; f.debug_tuple(tag).field(&self.n).finish() }
}
'''}

# Ids that lists are indexed with, sizes, texts for debugging, derived orders and values that take the place of others.
IDS = {"Cargo.toml": MANIFEST, "src/ids.rs": r'''#[derive(Clone, Copy, Debug, Default, Eq, PartialEq, PartialOrd, Ord)]
pub struct Id(u32);

impl Id {
    pub const SIZE: usize = core::mem::size_of::<Id>();
    pub fn as_usize(&self) -> usize { self.0 as usize }
}

impl<T> core::ops::Index<Id> for [T] { type Output = T; fn index(&self, index: Id) -> &T { &self[index.as_usize()] } }
impl<T> core::ops::Index<Id> for Vec<T> { type Output = T; fn index(&self, index: Id) -> &T { &self[index.as_usize()] } }
impl<T> core::ops::IndexMut<Id> for Vec<T> { fn index_mut(&mut self, index: Id) -> &mut T { &mut self[index.as_usize()] } }
''', "src/lib.rs": r'''use std::fmt;
use std::mem::size_of;
use crate::ids::Id;
pub mod ids;

/// A set of ids that can be cleared at once.
#[derive(Clone, Debug)]
pub struct Sparse { dense: Vec<Id>, sparse: Vec<Id>, len: usize }

impl Sparse {
    pub fn has(&self, id: Id) -> bool { let at = self.sparse[id]; at.as_usize() < self.len && self.dense[at] == id }
    pub fn put(&mut self, id: Id, at: Id) { self.sparse[id] = at; self.dense[at] = id; }
    pub fn room(&self) -> usize { self.dense.len() * size_of::<Id>() + size_of::<Self>() + size_of::<Kept>() + size_of::<Option<Id>>() + size_of::<Option<Kept>>() }
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Kept { some: bool, name: Option<String>, at: u32, small: u16, other: Option<u8> }

#[derive(Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct Span { start: u32, end: u32 }

impl fmt::Debug for Span {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { f.debug_struct("Span").field("start", &self.start).field("end", &self.end).finish() }
}

pub struct Named { of: u32, at: Span }

impl fmt::Debug for Named {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { f.debug_tuple("Named").field(&self.of).field(&self.at).finish() }
}

impl Span {
    pub fn moved(&self, by: u32) -> Span { Span { start: self.start.wrapping_add(by), end: self.end.wrapping_add(by) } }
    pub fn from(&self, start: u32) -> Span { Span { start, ..self.moved(1) } }
}

pub fn in_order(all: &[Span]) -> bool { all.windows(2).all(|w| w[0] < w[1]) }
pub fn later(a: &Span, b: &Span) -> bool { a >= b }

#[derive(Clone, Debug, PartialEq)]
pub enum Saver { Nothing, Saved(u32), Waiting { at: u32, text: String } }

impl Saver {
    pub fn take(&mut self) -> Option<(u32, String)> {
        match core::mem::replace(self, Saver::Nothing) { Saver::Nothing | Saver::Saved(_) => None, Saver::Waiting { at, text } => Some((at, text)) }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Look { Start = 1 << 0, End = 1 << 1, Word = 1 << 6 }

impl Look { pub fn bits(self) -> u16 { self as u16 } }

pub fn letter(b: u8) -> char { char::try_from(b).unwrap() }

pub fn place(all: &[(u8, u32)], b: u8) -> (bool, usize) { match all.binary_search_by_key(&b, |t| t.0) { Ok(at) => (true, at), Err(at) => (false, at) } }
'''}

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


def run(*args, **env):
    return subprocess.run([ROOT / "paint2blood", *map(str, args)], capture_output=True, text=True, timeout=1800, env={**os.environ, **env})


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
        self.assertIn("11 of 11 unwritten functions drafted and matching the original", done.stdout + done.stderr)
        text = (port / "src/lib.blood").read_text()
        self.assertIn("pub fn spaced(s: str) -> str", text)
        done = run("check", port, "--seed", 6)
        self.assertIn("11 painted, 0 differ", done.stdout)

    def test_a_field_without_a_kind_is_left_out(self):
        port = self.primed(HELD)
        said = run("scan", port.parent / "src").stdout
        self.assertIn("lib.Config_has_quick: uses quick, whose type has no equal in Blood", said)
        self.assertIn("lib.Config_told: calls Config_has_quick, which can't be painted", said)
        self.assertIn("6 of 8 functions can be painted", said)
        done = run("draft", port, "--seed", 5)
        self.assertIn("6 of 6 unwritten functions drafted and matching the original", done.stdout, done.stdout + done.stderr)

    def test_types_of_a_crate_next_to_it(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for path, text in NEXT.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text)
            said = run("scan", root / "user/src").stdout
            self.assertIn("lib.mapped(u64) -> u64", said)
            self.assertIn("lib.width(tiny_shape_span.Span) -> u64", said)
            # What is called over there isn't one of the project's own.
            self.assertNotIn("double", said)
            self.assertIn("3 of 3 functions can be painted", said)
            done = run("prime", root / "user/src", root / "port")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            done = run("draft", root / "port", "--seed", 5)
            self.assertIn("2 of 3 unwritten functions drafted and matching the original", done.stdout, done.stdout + done.stderr)

    def test_types_of_crates_that_cargo_has(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for path, text in KEPT.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text)
            # The adapter is built with the real one.
            run("scan", root / "home/registry/src/index/dots-1.2.3/src")
            home = str(root / "home")
            said = run("scan", root / "user/src", CARGO_HOME=home).stdout
            self.assertIn("lib.wide(dots_lib.Dot) -> u32", said)
            self.assertIn("lib.top(dots_lib.Grid) -> u8", said)
            self.assertIn("lib.far: needs the source of `far-away`; run cargo fetch", said)
            self.assertIn("lib.first: needs the source of `far-away`; run cargo fetch", said)
            # This one is there, and what its build script does isn't known.
            self.assertRegex(said, r"lib.scripted: (?!needs the source)")
            self.assertNotIn("turned", said)
            self.assertIn("5 of 8 functions can be painted", said)
            done = run("prime", root / "user/src", root / "port", CARGO_HOME=home)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("5 stubs", done.stdout)
            done = run("draft", root / "port", "--seed", 5, CARGO_HOME=home)
            self.assertIn("3 of 5 unwritten functions drafted and matching the original", done.stdout, done.stdout + done.stderr)
            # Both crates have a macro with this name.
            self.assertIn("n / 3", (root / "port/src/lib.blood").read_text())

    def test_a_generic_type_that_others_use(self): self.all_drafted(APART)

    def test_sets_of_two_types(self): self.all_drafted(SETS)

    def test_changes_inside_enums(self): self.all_drafted(SMALL)

    def test_ids_sizes_and_orders(self): self.all_drafted(IDS)

    def all_drafted(self, files):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for path, text in files.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(text)
            said = run("scan", root / "src").stdout
            self.assertRegex(said, r"(\d+) of \1 functions can be painted")
            done = run("prime", root / "src", root / "port")
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            done = run("draft", root / "port", "--seed", 5)
            self.assertRegex(done.stdout, r"(\d+) of \1 unwritten functions drafted and matching the original", done.stdout + done.stderr)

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

    def test_iterators_are_drafted(self):
        port = self.primed(GOING + MORE)
        done = run("draft", port, "--seed", 5)
        self.assertRegex(done.stdout, r"(\d+) of \1 unwritten functions drafted and matching the original", done.stdout + done.stderr)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_wrong_iterator_is_caught(self):
        done = self.written({**GOING_PORT, "evens": "[x for x in xs if x % 2 != 0]", "best": "if it.is_empty() { .None } else { .Some(it[0]) }"})
        self.assertIn("6 painted, 2 differ", done.stdout, done.stdout + done.stderr)
