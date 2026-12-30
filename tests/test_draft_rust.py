"""End-to-end tests of `draft` on Rust: python3 -m unittest discover tests. They need blood and cargo on PATH."""
import json, os, pathlib, re, shutil, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted and match, whatever Blood would do by itself.
FINE = r'''
use std::cmp::Ordering;
use std::collections::{BTreeMap, HashMap, HashSet};

const STEPS: [i64; 4] = [3, 1, 4, 1];
const VOWELS: &str = "aeiou";

pub fn divided(a: i64, b: i64) -> i64 { if b == 0 { 0 } else { a / b + a % b } }
pub fn euclid(a: i32, b: i32) -> i32 { if b == 0 || b == -1 { 0 } else { a.rem_euclid(b) + a.div_euclid(b) } }
pub fn overflowing(a: i32, b: i32) -> i32 { a * b }
pub fn narrow(a: u8, b: u8) -> u8 { a - b }
pub fn wrapped(a: i32, b: i32) -> i32 { a.wrapping_mul(b).wrapping_add(0x7fff_ffff) }
pub fn checked(a: i64, b: i64) -> Option<i64> { a.checked_mul(b)?.checked_add(1) }
pub fn saturated(a: i8, b: i8) -> i8 { a.saturating_add(b).saturating_sub(3) }
pub fn clipped(a: i64, b: i64) -> i64 { a.saturating_mul(b).saturating_sub(a) }
pub fn casts(a: i64) -> i64 { (a as u8) as i64 + (a as i8) as i64 + (a as u32) as i64 + (a as i16) as i64 }
pub fn truncated(x: f64) -> i64 { (x as i32) as i64 + (x as u8) as i64 }
pub fn bits(a: u32, b: u32) -> u32 { ((a & b) ^ (a | 5)) + (!b >> 4) + (a << 3 >> 5) + a.count_ones() + b.leading_zeros() + a.rotate_left(7) / 9 }
pub fn powers(a: i64) -> i64 { (a % 50).pow(3) + 2i64.pow(10) }
pub fn floats(x: f64, y: f64) -> f64 { if x > y { x.floor() + y.abs().sqrt() } else { x.round() - y.trunc() } }

pub fn units(s: &str) -> u64 { let mut sum = s.len() as u64; for b in s.bytes() { sum = (sum * 31 + b as u64) % 65521; } sum }
pub fn backwards(s: &str) -> String { s.chars().rev().collect() }
pub fn vowels(s: &str) -> usize { s.chars().filter(|c| VOWELS.contains(*c)).count() }
pub fn digits(s: &str) -> u32 { s.chars().filter_map(|c| c.to_digit(10)).sum() }
pub fn shouted(s: &str) -> String { let mut out = String::new(); for c in s.chars() { if c.is_ascii_alphabetic() { out.push(c.to_ascii_uppercase()) } else { out.push('-') } } out }
pub fn words(s: &str) -> Vec<String> { s.split_whitespace().map(|w| w.to_string()).collect() }
pub fn shown(a: i64, s: &str) -> String { format!("{}|{:>5}|{:03}|{s}|{:x}", a, s, a % 100, a & 0xff) }
pub fn mirrored(s: &str) -> bool { let c: Vec<char> = s.chars().collect(); let n = c.len(); (0..n / 2).all(|i| c[i] == c[n - 1 - i]) }
pub fn shifted(s: &str, by: u8) -> String { s.chars().map(|c| if c.is_ascii_lowercase() { ((c as u8 - b'a' + by % 26) % 26 + b'a') as char } else { c }).collect() }

pub fn total(xs: &[i64]) -> i64 { xs.iter().map(|x| x % 1000).sum::<i64>() + STEPS.iter().sum::<i64>() }
pub fn largest(xs: &[i64]) -> Option<i64> { xs.iter().copied().max() }
pub fn furthest(xs: &[i32]) -> Option<usize> { xs.iter().enumerate().max_by_key(|(_, x)| **x).map(|(i, _)| i) }
pub fn nearest(xs: &[i32]) -> Option<usize> { xs.iter().enumerate().min_by_key(|(_, x)| **x).map(|(i, _)| i) }
pub fn sorted(xs: &[i32]) -> Vec<i32> { let mut out = xs.to_vec(); out.sort_by(|a, b| b.cmp(a)); out.dedup(); out }
pub fn after(xs: &[i64]) -> i64 { let mut out = 0i64; for (i, x) in xs.iter().rev().enumerate() { out = out.wrapping_mul(7).wrapping_add(x.wrapping_mul(i as i64 + 1)); } out }
pub fn before(xs: &[i64]) -> i64 { let mut out = 0i64; for (i, x) in xs.iter().enumerate().rev() { out = out.wrapping_mul(7).wrapping_add(x.wrapping_mul(i as i64 + 1)); } out }
pub fn letters(s: &str) -> usize { s.chars().rev().enumerate().map(|(i, c)| i * (c as usize)).sum() }
pub fn stepped(a: i32, b: i32) -> Vec<i32> { (a % 40..b % 40).step_by(3).collect() }
pub fn counted(n: u32) -> Vec<u32> { let mut out = Vec::new(); for i in (0..=n % 20).rev() { if i == 13 { continue } out.push(i * i) } out }
pub fn pairs(xs: &[i32]) -> usize { xs.windows(2).filter(|w| w[0] < w[1]).count() + xs.chunks(3).count() }
pub fn halves(xs: &[i32]) -> (Vec<i32>, Vec<i32>) { let (a, b) = xs.split_at(xs.len() / 2); (a.to_vec(), b.to_vec()) }
pub fn grid(n: usize) -> Vec<Vec<usize>> { let n = n % 6; let mut g = vec![vec![0; n]; n]; for i in 0..n { for j in 0..n { g[i][j] = i * j } } g }
pub fn swapped(xs: &[i32]) -> Vec<i32> { let mut v = xs.to_vec(); let n = v.len(); if n > 1 { v.swap(0, n - 1); v[0] = v[0] / 2; } v }
pub fn beyond(xs: &[i32], i: usize) -> i32 { xs[i % 8] }

pub fn unique(xs: &[i32]) -> usize { let s: HashSet<i32> = xs.iter().cloned().collect(); s.len() }
pub fn commonest(s: &str) -> usize { let mut m: HashMap<char, usize> = HashMap::new(); for c in s.chars() { *m.entry(c).or_insert(0) += 1; } m.values().copied().max().unwrap_or(0) }
pub fn uneven(s: &str) -> bool { let mut m: HashMap<char, usize> = HashMap::new(); for c in s.chars() { *m.entry(c).or_insert(0) += 1; } m.values().filter(|&&n| n % 2 == 1).count() <= 1 && m.iter().all(|(k, v)| *k != 'x' || *v < 3) }
pub fn both(a: &[i32], b: &[i32]) -> i64 { let s: HashSet<i32> = a.iter().map(|x| x % 10).collect(); let t: HashSet<i32> = b.iter().map(|x| x % 10).collect(); s.iter().filter(|x| t.contains(x)).map(|x| *x as i64).sum() }
pub fn ordered(xs: &[i32]) -> Vec<(i32, u32)> { let mut m = BTreeMap::new(); for x in xs { *m.entry(*x).or_insert(0u32) += 1; } m.into_iter().collect() }

pub fn named(n: i32) -> &'static str { match n { i32::MIN..=-1 => "less", 0 => "none", 1 | 2 | 3 => "few", x if x % 2 == 0 => "even", _ => "many" } }
pub fn compared(a: i32, b: i32) -> i32 { match a.cmp(&b) { Ordering::Less => -1, Ordering::Equal => 0, Ordering::Greater => 1 } }
pub fn parsed(s: &str) -> Result<i32, String> { let n: i32 = s.trim().parse().map_err(|_| "no".to_string())?; if n < 0 { return Err("less".into()) } Ok(n) }
pub fn opened(a: Option<i64>, b: Option<i64>) -> i64 { match (a, b) { (Some(x), Some(y)) if x > y => 1, (Some(_), None) => 2, (None, _) => 3, _ => 4 } }
pub fn told(a: Option<i64>) -> i64 { if let Some(x) = a { x / 2 } else { -1 } }
pub fn must(a: Option<i64>) -> i64 { a.unwrap() / 2 + a.map(|x| x % 3).unwrap_or(7) }
pub fn labelled(n: u32) -> u32 { let mut seen = 0; 'out: for i in 0..n % 30 { for j in 0..i { if i * j == 20 { break 'out } if j > 6 { continue 'out } seen += 1; } } seen }
pub fn looped(n: u32) -> u32 { let mut n = n % 1000 + 1; let mut steps = 0; let last = loop { if n == 1 { break steps } n = if n % 2 == 0 { n / 2 } else { 3 * n + 1 }; steps += 1; }; last + 1 }
pub fn outer(n: u32) -> Option<u32> { let mut i = 0; let r = 'a: loop { i += 1; loop { if i * i > n % 5000 { break 'a Some(i) } if i > 60 { break 'a None } break } }; r }
pub fn factorial(n: u64) -> u64 { if n < 2 { 1 } else { n * factorial(n - 1) } }
pub fn shadowed(a: i32) -> i32 { let a = a / 3; let b = { let a = a / 5; a - 1 }; let a = a - b; a }
pub fn given(a: &[i32]) -> i32 { assert!(!a.is_empty(), "empty"); a[0] / 2 }
'''

# Enums whose variants carry values. `use Turn::*` makes a bare name in a pattern a variant, not a new variable.
UNIONS = r'''
use Turn::*;

#[derive(Clone, Debug, PartialEq)]
pub enum Shape { Circle(f64), Rect { w: f64, h: f64 }, Named(String, Option<i64>), Empty }
#[derive(Clone, Copy, Debug, PartialEq, Default)]
pub enum Turn { Left(u8), Right(u8), #[default] Stay }
#[derive(Clone, Debug, PartialEq)]
pub enum Token { Number(i64), Word(String), Sign(char), Pair(Turn, (i32, i32)), Many(Vec<Turn>), End }
#[derive(Clone, Debug)]
pub struct Card { pub title: String, pub shape: Shape }
#[derive(Debug)]
pub enum Fault { Low(i64), High }
pub enum Only { One(i64) }

pub fn area(s: &Shape) -> f64 { match s { Shape::Circle(r) => 3.0 * r * r, Shape::Rect { w, h } => w * h, Shape::Named(..) => 1.0, Shape::Empty => 0.0 } }
pub fn grown(s: Shape, by: f64) -> Shape { match s { Shape::Circle(r) => Shape::Circle(r + by), Shape::Rect { w, h } => Shape::Rect { h: h + by, w }, other => other } }
pub fn label(s: &Shape) -> String { match s { Shape::Named(name, Some(n)) if *n > 3 => format!("{name}:{n}"), Shape::Named(name, None) => name.clone(), Shape::Named(_, Some(0)) => "zero".to_string(), Shape::Named(name, _) => name.to_uppercase(), _ => String::new() } }
pub fn radius(s: &Shape) -> Option<f64> { if let Shape::Circle(r) = s { Some(*r) } else { None } }
pub fn wide(s: &Shape) -> bool { matches!(s, Shape::Rect { w, h } if w > h) }
pub fn round(s: &Shape) -> bool { matches!(s, Shape::Circle(_) | Shape::Empty) }
pub fn height(s: &Shape) -> f64 { let Shape::Rect { h, .. } = s else { return -1.0 }; h * 2.0 }
pub fn made(n: i64) -> Shape { if n % 3 == 0 { Shape::Empty } else if n % 3 == 1 { Shape::Circle(n as f64) } else { Shape::Named(n.to_string(), Some(n)) } }
pub fn same(a: &Shape, b: &Shape) -> bool { a == b || *a == Shape::Empty }
pub fn total(all: &[Shape]) -> f64 { all.iter().map(|s| area(s)).sum() }
pub fn circles(rs: &[f64]) -> Vec<Shape> { rs.iter().copied().map(Shape::Circle).collect() }
pub fn found(all: &[Shape]) -> Option<Shape> { all.iter().find(|s| matches!(s, Shape::Named(..))).cloned() }

pub fn turned(at: i32, t: Turn) -> i32 { match t { Left(n) => at - n as i32, Right(n) => at + n as i32, Stay => at } }
pub fn stays(t: Turn) -> bool { match t { Stay => true, _ => false } }
pub fn back(t: Turn) -> Turn { match t { Left(n) => Right(n), Right(n) => Left(n), Stay => Turn::default() } }
pub fn crossed(a: Turn, b: Turn) -> u32 { match (a, b) { (Left(x), Right(y)) => x as u32 * 2 + y as u32, (Stay, _) | (_, Stay) => 1, _ => 2 } }

pub fn tokens(s: &str) -> Vec<Token> {
    let mut out = Vec::new();
    for w in s.split_whitespace() {
        if let Ok(n) = w.parse::<i64>() { out.push(Token::Number(n)) }
        else if w.len() == 1 { out.push(Token::Sign(w.chars().next().unwrap())) }
        else { out.push(Token::Word(w.to_string())) }
    }
    out.push(Token::End);
    out
}
pub fn weight(t: &Token) -> i64 {
    match t {
        Token::Number(n @ 0..=9) => *n,
        Token::Number(n) => n / 2,
        Token::Word(w) => w.len() as i64,
        Token::Sign('-') => -1,
        Token::Sign(c) => *c as i64,
        Token::Pair(Turn::Left(k), (a, _)) => *k as i64 + *a as i64,
        Token::Pair(_, (_, b)) => *b as i64,
        Token::Many(all) => all.iter().filter(|t| **t != Turn::Stay).count() as i64,
        Token::End => 1000,
    }
}
pub fn retitled(c: Card) -> Card { let shape = match c.shape { Shape::Circle(mut r) => { r += 1.0; Shape::Circle(r) } s => s }; Card { shape, ..c } }
pub fn cards(c: &Card) -> usize { match &c.shape { Shape::Named(n, _) => n.len() + c.title.len(), _ => c.title.len() } }
pub fn lookup(all: std::collections::BTreeMap<String, Turn>, key: &str) -> Turn { all.get(key).copied().unwrap_or(Turn::Stay) }
pub fn last(all: Option<Turn>, k: (Turn, bool)) -> Turn { match all { Some(Turn::Left(n)) if k.1 => Turn::Right(n), Some(t) => t, None => k.0 } }
pub fn guarded(n: i64) -> Result<i64, Fault> { if n < 0 { Err(Fault::Low(n)) } else if n > 90 { Err(Fault::High) } else { Ok(n / 2) } }
pub fn only(o: &Only) -> i64 { match o { Only::One(n) => n / 3 } }
pub fn only_let(o: Only) -> i64 { let Only::One(n) = o; n / 3 }
pub fn swapped(mut s: Shape) -> String { let Shape::Named(mut n, k) = s else { return "none".into() }; n.push('!'); s = Shape::Named(n.clone(), k); if let Shape::Named(m, Some(_)) = &s { format!("{m}{n}") } else { n } }
pub fn renamed(mut s: Shape) -> String { let mut out = String::new(); if let Shape::Named(n, _) = &s { out = n.clone(); s = Shape::Empty; } out.push_str(if s == Shape::Empty { "e" } else { "f" }); out }

impl Shape {
    pub fn reset(&mut self) { if self.is_round() { *self = Shape::Empty } }
    pub fn is_round(&self) -> bool { matches!(self, Self::Circle(_)) }
    pub fn unit() -> Self { Self::Circle(1.0) }
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Reading { Value(f32), Bits(u64), Flag(bool), Letter(char), Gone }
pub fn doubled(r: Reading) -> Reading { match r { Reading::Value(x) => Reading::Value(x / 0.3), Reading::Bits(b) => Reading::Bits(b.wrapping_mul(3)), Reading::Flag(f) => Reading::Flag(!f), Reading::Letter(c) => Reading::Letter(c.to_ascii_uppercase()), Reading::Gone => r } }
pub fn exact(r: Reading) -> u8 { match r { Reading::Value(1.0) => 1, Reading::Value(_) => 2, Reading::Flag(true) => 3, Reading::Letter('a'..='c') => 4, Reading::Bits(b) if b > 5 => 5, _ => 6 } }
#[derive(Clone, Copy)]
pub enum Bit { On(bool), Off }
pub fn few(b: Bit) -> bool { match b { Bit::On(x) => x, Bit::Off => false } }
pub fn stacked(all: Vec<Token>) -> Vec<i64> { let mut stack: Vec<Token> = Vec::new(); let mut out = vec![]; for t in all { match t { Token::End => while let Some(Token::Number(n)) = stack.pop() { out.push(n) }, t => stack.push(t) } } out }

// An error may hold what an argument can't.
#[derive(Debug)]
pub enum Trouble { #[doc = "less"] Low(#[allow(dead_code)] i64), Said(&'static str) }
pub fn tried(n: i64) -> Result<i64, Trouble> { if n < 0 { Err(Trouble::Low(n)) } else if n > 50 { Err(Trouble::Said("much")) } else { Ok(n / 2) } }
'''

# Arrays, sets, orders, functions that only fail, generic types, functions handed over, and the project's own macros.
MORE = r'''
use std::cmp::Ordering;
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet, VecDeque};
use std::fmt;

const SIDE: usize = 3;
const CELLS: usize = SIDE * SIDE + 1;
static NAMES: [&str; 3] = ["zero", "one", "two"];
type Graph<V, E> = BTreeMap<V, BTreeMap<V, E>>;
type Rows = [Vec<usize>];

pub fn cross(a: [f64; 3], b: [f64; 3]) -> [f64; 3] { [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] }
pub fn cells(g: &[[u8; SIDE]; SIDE]) -> [u32; CELLS] { let mut out = [0; CELLS]; for (i, r) in g.iter().enumerate() { for (j, c) in r.iter().enumerate() { out[i * SIDE + j] = *c as u32; } } out }
pub fn mixed(state: &mut [u32; 4], by: u32) { state[0] = state[0].wrapping_add(by); state[3] ^= state[0]; state.swap(1, 2); }
pub fn named(n: usize) -> &'static str { NAMES[n % 4] }
pub fn valid(a: i64, b: i64) -> Result<(), String> { if a < b { return Err("less".to_string()); } Ok(()) }
pub fn both(a: i64, b: i64) -> Result<i64, String> { valid(a, b)?; valid(a, 0)?; Ok(a / 2 - b / 2) }
pub fn by_size(a: &[i32], b: &[i32]) -> Ordering { a.len().cmp(&b.len()).then(a.first().cmp(&b.first())) }
pub fn part(a: f64, b: f64) -> Option<Ordering> { a.partial_cmp(&b) }
pub fn way(o: Ordering, n: i32) -> i32 { match o { Ordering::Less => n / 2, Ordering::Equal => 0, Ordering::Greater => n / 3 } }
pub fn letters(s: &str) -> HashSet<char> { s.chars().filter(|c| c.is_alphabetic()).collect() }
pub fn missing(s: &str, all: &HashSet<char>) -> bool { all.iter().any(|c| !s.contains(*c)) }
pub fn add_all(seen: &mut BTreeSet<i32>, xs: &[i32]) -> usize { let mut n = 0; for x in xs { if seen.insert(*x % 7) { n += 1; } } n }
pub fn places(ps: &HashSet<(i32, i32)>, at: (i32, i32)) -> bool { ps.contains(&at) || ps.len() > 5 }
pub fn turned(q: &mut VecDeque<i32>, n: usize) -> Option<i32> { for _ in 0..n % 5 { if let Some(x) = q.pop_front() { q.push_back(x); } } q.push_front(1); q.back().copied() }
pub fn edge(g: &mut Graph<i32, i32>, a: i32, b: i32, w: i32) { g.entry(a).or_insert_with(BTreeMap::new).insert(b, w); g.entry(b).or_default(); }
pub fn degree<V: Ord + Copy, E: Copy>(g: &Graph<V, E>, v: V) -> usize { g.get(&v).map_or(0, |r| r.len()) }
pub fn widest(rows: &Rows) -> usize { rows.iter().map(|r| r.len()).max().unwrap_or(0) }
pub fn sine<T: Into<f64>>(x: T, n: u32) -> f64 { let x: f64 = x.into(); let mut t = x / 8.0; let mut s = t; for k in 1..n % 6 { t *= -x / (k as f64 * 2.0); s += t; } s }
pub fn joined<T: AsRef<str>>(xs: &[T], last: impl Into<String>) -> String { let mut out: String = last.into(); for x in xs { out.push_str(x.as_ref()); } out }
pub fn relu(xs: &mut Vec<f32>) -> &mut Vec<f32> { for x in xs.iter_mut() { *x = if *x > 0.0 { *x } else { 0.0 }; } xs }
pub fn wrapped(b: &Box<i64>, k: std::rc::Rc<String>) -> usize { (**b % 7) as usize + k.len() }

pub struct Tree<T: Copy> { data: Vec<T>, size: usize }
impl<T: Copy + std::ops::Add<Output = T> + Default + std::ops::AddAssign> Tree<T> {
    pub fn new(n: usize) -> Self { Tree { data: vec![T::default(); n % 9 + 1], size: n % 9 } }
    pub fn add(&mut self, i: usize, by: T) { let mut i = i % 9 + 1; while i <= self.size { self.data[i] += by; i += i & (!i + 1); } }
    pub fn sum(&self, i: usize) -> T { let mut t = T::default(); let mut i = i; while i > 0 { t += self.data[i]; i &= i - 1; } t }
}
pub fn filled(xs: &[i64]) -> i64 { let mut t = Tree::<i64>::new(8); for (i, x) in xs.iter().enumerate() { t.add(i, *x % 100); } t.sum(5) }

#[derive(Clone, Debug)]
pub enum Unit { Metre(f64), Foot, Named { name: String, n: u8 } }
impl fmt::Display for Unit {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Unit::Metre(x) => write!(f, "{x} m"),
            Unit::Foot => f.write_str("ft"),
            Unit::Named { name, n } => { for _ in 0..*n % 4 { write!(f, "{}-", name)?; } writeln!(f, "{:>4}", n) }
        }
    }
}
pub fn told(u: &Unit) -> String { format!("<{}>", u) + &u.to_string() }

pub fn bumped(xs: &mut Vec<i64>, i: usize) { if let Some(x) = xs.get_mut(i) { *x /= 2; } if let Some(x) = xs.last_mut() { *x ^= 5; } *xs.first_mut().unwrap() = 9; }
pub fn counts(m: &mut HashMap<String, Vec<i32>>, k: &str, n: i32) -> bool { match m.get_mut(k) { Some(v) => { v.push(n); v.len() > 2 } None => { m.insert(k.to_string(), vec![]); false } } }
pub fn grouped(xs: &[i32]) -> BTreeMap<i32, Vec<i32>> { let mut m = BTreeMap::new(); for x in xs { let g = m.entry(x % 3).or_insert(vec![]); g.push(*x); if g.len() > 3 { g.clear(); } } m }
pub fn parts(xs: &mut Vec<i32>, i: usize) { let n = xs.len(); xs[i % 9..].sort(); xs[..n / 2].reverse(); let two = [1, 2]; xs[1..3].copy_from_slice(&two); }
pub fn moved(a: &mut Vec<i32>, b: &mut Vec<i32>) -> Vec<i32> { a.append(b); let k = a.len() / 3; b.extend(a.drain(k..)); a.drain(..).rev().collect() }
pub fn best(xs: &[f64]) -> Option<f64> { xs.iter().copied().max_by(|a, b| a.partial_cmp(b).unwrap()) }
pub fn least(ps: &[(i32, i32)]) -> Option<(i32, i32)> { ps.iter().cloned().min_by(|a, b| (a.0 % 4).cmp(&(b.0 % 4))) }
pub fn split(xs: &[i32]) -> (Vec<i32>, Vec<i32>) { let (a, b): (Vec<i32>, Vec<i32>) = xs.iter().partition(|x| **x % 2 == 0); (b, a) }
pub fn apart(xs: &[(i32, char)]) -> (Vec<i32>, Vec<char>) { xs.iter().cloned().unzip() }
pub fn bytes(x: u32) -> [u8; 4] { let b = x.to_be_bytes(); [b[0], b[1], b[2], b[3]] }
pub fn words(b: &[u8]) -> Vec<u32> { b.chunks_exact(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect() }
pub fn plain(x: f64) -> String { format!("{x}|{}", (x * 1e18).to_string()) }
pub fn sorts(xs: &[(i32, String)]) -> Vec<(i32, String)> { let mut v = xs.to_vec(); v.sort(); v }
pub fn parsed(s: &str) -> Result<u32, String> { match s { "km" => Ok(1000), "mile" => Ok(1609), _ => Err(format!("what is {s}")) } }
pub fn sixteen(b: &[u8]) -> u32 { assert_eq!(b.len(), 16); b.iter().map(|x| *x as u32).sum() }
pub fn grows(n: u64) -> Vec<u64> { let mut v = vec![1]; for _ in 0..n { let w = v.clone(); v.extend(w); } v }
macro_rules! or_none { ($e:expr) => { match $e { Some(v) => v, None => return None } }; ($e:expr, $($more:expr),+) => { or_none!($e) + or_none!($($more),+) } }
macro_rules! each { ($i:ident to $n:expr => { $($b:tt)* }) => { for $i in 0..$n { $($b)* } } }
pub fn tried(a: Option<i32>, b: Option<i32>) -> Option<i32> { let mut s = or_none!(a.map(|x| x / 4), b.map(|y| y / 4)); each!(k to 3 => { s += k; }); Some(s) }
pub fn sides(n: i32) -> i32 { same(match n { x @ (1 | 2) => x, x => x / 2 }) }
fn same(n: i32) -> i32 { n }
pub fn area(f: fn(f64) -> f64, a: f64, n: u8) -> f64 { let mut s = 0.0; for i in 0..n % 20 { s += f(a + i as f64 / 4.0); } s }
pub fn again<F>(f: F, x: f64) -> f64 where F: Fn(f64) -> f64 { f(f(x)) }
pub fn down(f: impl Fn(&[f64]) -> Vec<f64>, x: &mut Vec<f64>) -> &mut Vec<f64> { let g = f(x); for (a, b) in x.iter_mut().zip(g.iter()) { *a -= b / 4.0; } x }
pub fn most<T: Eq, I: IntoIterator<Item = T>>(it: I) -> usize { let mut n = 0; let mut last = None; for x in it { let x = Some(x); if x == last { n += 1; } last = x; } n }
pub fn picked(xs: &[i64], better: fn(&i64, &i64) -> bool) -> Option<i64> { let mut out = *xs.first()?; for x in xs { if better(x, &out) { out = *x; } } Some(out) }
pub fn sided<T: Ord>(xs: &[T], up: bool) -> usize { let better: fn(&T, &T) -> Ordering = if up { |a, b| a.cmp(b) } else { |a, b| b.cmp(a) }; let mut k = 0; for i in 1..xs.len() { if better(&xs[i], &xs[k]) == Ordering::Greater { k = i; } } k }
pub fn counted<T: Into<u64> + From<u8> + std::ops::AddAssign + Copy>(xs: &[T]) -> T { let mut t = T::from(1); for x in xs { if (*x).into() as usize % 3 == 0 { t += T::from(2); } } t }
pub fn alike(a: &str, b: &str) -> bool { let s: HashSet<char> = a.chars().collect(); let t: HashSet<char> = b.chars().collect(); s == t || s.is_subset(&t) || s.difference(&t).count() + s.intersection(&t).count() == 1 }
pub fn spare(a: &BTreeSet<i32>, b: &BTreeSet<i32>) -> Vec<i32> { a.union(b).cloned().chain(a.symmetric_difference(b).copied()).collect() }
pub fn mirrored(s: &str) -> bool { let mut c = s.chars().filter(|c| c.is_ascii_alphanumeric()).map(|c| c.to_ascii_lowercase()); while let (Some(a), Some(b)) = (c.next(), c.next_back()) { if a != b { return false; } } true }
fn or_else<T: Copy>(x: Option<T>, y: T) -> T { match x { Some(v) => v, None => y } }
pub fn elses(a: Option<bool>, b: Option<f64>, s: Option<char>) -> (bool, f64, char) { (or_else(a, true), or_else(b, 0.5), or_else(s, 'x')) }
pub struct Grid { cells: [[u8; 3]; 2], at: (usize, usize) }
impl Grid { const STEPS: [(usize, usize); 2] = [(0, 1), (1, 0)]; pub fn walk(&self) -> u32 { let mut n = 0; for (a, b) in Self::STEPS { n += self.cells[(self.at.0 + a) % 2][(self.at.1 + b) % 3] as u32; } n + Grid::STEPS.len() as u32 } }
pub fn bits_of(x: f64, n: usize) -> (f64, f64, usize) { (x.abs().log2(), (x.abs() + 0.1).log10(), (2.0 * n as f64).log2() as usize) }
'''

# Integers of 128 bits.
BROAD = r'''
use std::collections::HashMap;
pub fn adds(a: u128, b: u128) -> u128 { a.wrapping_add(b).wrapping_mul(3) }
pub fn takes(a: u128, b: u128) -> u128 { a - b }
pub fn times(a: u128, b: u128) -> u128 { a * b }
pub fn parts(a: u128, b: u128) -> (u128, u128) { (a / b, a % b) }
pub fn scaled(a: u128, b: u128, n: u32) -> (u128, u128) { let b = b >> (n % 100); if b == 0 { (a, 0) } else { (a / b, a % b) } }
pub fn signed(a: i128, b: i128) -> (i128, i128) { (a / b, a % b) }
pub fn mixed(a: i128, b: i128) -> i128 { a * b - (a + b) * 2 }
pub fn product(a: u64, b: u64, m: u64) -> u64 { if m == 0 { 0 } else { ((a.wrapping_mul(99999999977) as u128 * b.wrapping_mul(88888888801) as u128) % m as u128) as u64 } }
pub fn fibonacci(n: u32) -> u128 { let (mut a, mut b) = (0u128, 1); for _ in 0..n % 200 { let c = a + b; a = b; b = c; } a }
pub fn cached(n: u32, seen: &mut HashMap<u32, u128>) -> u128 { if n < 2 { return n as u128; } if let Some(x) = seen.get(&n) { return *x; } let x = cached(n - 1, seen).wrapping_add(cached(n - 2, seen)); seen.insert(n, x); x }
pub fn shifts(a: u128, b: i128, n: u32) -> (u128, u128, i128) { let n = n % 128; (a << n, a >> n, b >> n) }
pub fn bits(a: u128, b: u128) -> (u32, u32, u32, u128) { (a.count_ones(), b.leading_zeros(), a.trailing_zeros(), (a & b) ^ (a | 77) ^ !b) }
pub fn floats(a: u128, b: i128) -> (f64, f64) { (a as f64, b as f64) }
pub fn from_float(x: f64) -> (u128, i128) { ((x * 1e30) as u128, (x * 1e33) as i128) }
pub fn casts(a: i128, b: u128, c: i64, d: u8) -> (i32, u64, i128, u128, i128) { (a as i32, b as u64, c as i128, c as u128, d as i128 - 1) }
pub fn ordered(a: u128, b: u128, xs: &[i128]) -> (bool, u128, Option<i128>) { (a < b, a.max(b), xs.iter().copied().max()) }
pub fn shown(a: u128, b: i128) -> String { format!("{a}|{b:>12}|{}", b.to_string()) }
pub fn parsed(s: &str) -> Option<u128> { s.parse::<u128>().ok() }
pub fn read(s: &str) -> i128 { let mut n: i128 = 0; for c in s.chars() { if let Some(d) = c.to_digit(10) { n = n * 10 + d as i128; } } n }
pub fn total(xs: &[u128]) -> u128 { xs.iter().sum::<u128>() + xs.iter().take(3).map(|x| x % 1000).product::<u128>() }
pub fn steps(n: u128) -> Vec<u128> { let mut out = vec![]; for i in 1..=n % 30 { if n % i == 0 { out.push(i); } } out }
pub fn powers(a: i128, n: u32) -> Option<i128> { a.checked_pow(n % 9) }
pub fn fits(a: i128, b: u64) -> (Option<u8>, Option<i64>, u128) { (u8::try_from(a).ok(), i64::try_from(a).ok(), u128::from(b)) }
pub fn halves(mut n: i128) -> u32 { let mut k = 0; while n % 2 == 0 && n != 0 { n /= 2; k += 1; } if n < 0 { k + 100 } else { k } }
pub fn negative(a: i128) -> i128 { -a.abs() + a.signum() }
'''

# Types that contain themselves.
ROUNDS = r'''
use std::cmp::Ordering;
use std::collections::HashMap;
#[derive(Clone, Debug, PartialEq)]
pub struct Node<T: Ord> { value: T, height: usize, left: Option<Box<Node<T>>>, right: Option<Box<Node<T>>> }
impl<T: Ord + Copy> Node<T> {
    pub fn new(value: T) -> Self { Node { value, height: 1, left: None, right: None } }
    pub fn size(&self) -> usize { 1 + self.left.as_ref().map_or(0, |n| n.size()) + self.right.as_ref().map_or(0, |n| n.size()) }
    pub fn contains(&self, v: &T) -> bool {
        match v.cmp(&self.value) { Ordering::Equal => true, Ordering::Less => match &self.left { Some(n) => n.contains(v), None => false }, Ordering::Greater => self.right.as_ref().is_some_and(|n| n.contains(v)) }
    }
    pub fn add(&mut self, v: T) {
        if v < self.value {
            if let Some(n) = self.left.as_mut() { n.add(v); } else { self.left = Some(Box::new(Node::new(v))); }
        } else if v > self.value {
            match self.right { Some(ref mut n) => n.add(v), None => self.right = Some(Box::new(Node::new(v))) }
        }
        self.height += 1;
    }
    pub fn least(&self) -> &T { match self.left { Some(ref n) => n.least(), None => &self.value } }
    pub fn deepest(&self) -> usize { let mut at = self; let mut k = 0; while let Some(n) = &at.left { at = n; k += 1; } k }
}
pub fn push(tree: &mut Option<Box<Node<i32>>>, v: i32) -> bool {
    if let Some(n) = tree {
        if n.value == v { return false; }
        for i in 0..3 { if i == n.height { break; } n.height += 1; }
        if v < n.value { push(&mut n.left, v) } else { push(&mut n.right, v) }
    } else { *tree = Some(Box::new(Node { value: v, height: 0, left: None, right: None })); true }
}
pub fn cut(tree: &mut Option<Box<Node<i32>>>) -> Option<i32> { let n = tree.take()?; *tree = n.left.clone(); Some(n.value) }
pub fn build(xs: &[i32]) -> Option<Box<Node<i32>>> { let mut t = None; for x in xs { push(&mut t, *x % 50); } t }

#[derive(Clone, Debug)]
pub enum Expr { Num(i64), Neg(Box<Expr>), Sum(Box<Expr>, Box<Expr>), All(Vec<Expr>) }
pub fn eval(e: &Expr) -> i64 { match e { Expr::Num(n) => n % 1000, Expr::Neg(a) => -eval(a), Expr::Sum(a, b) => eval(a).wrapping_add(eval(b)), Expr::All(xs) => xs.iter().map(eval).sum() } }
pub fn double(e: Expr) -> Expr { Expr::Sum(Box::new(e.clone()), Box::new(Expr::Neg(Box::new(e)))) }
pub fn depth(e: &Expr) -> usize { match e { Expr::Num(_) => 0, Expr::Neg(a) => depth(a) + 1, Expr::Sum(a, b) => depth(a).max(depth(b)) + 1, Expr::All(xs) => xs.len() } }

#[derive(Default, Debug)]
pub struct Trie { kids: HashMap<char, Trie>, end: bool }
impl Trie {
    pub fn new() -> Self { Self::default() }
    pub fn has(&self, s: &str) -> bool { match s.chars().next() { None => self.end, Some(c) => self.kids.get(&c).is_some_and(|t| t.has(&s[c.len_utf8()..])) } }
    pub fn count(&self) -> usize { self.kids.values().map(|t| t.count()).sum::<usize>() + self.end as usize }
}
pub struct Counter { last: Option<i64>, n: u32 }
impl Counter { pub fn step(&mut self, by: i64) -> Option<i64> { if let Some(x) = &mut self.last { *x = x.wrapping_add(by); self.n = 3; } self.last } }
pub struct Leaves { one: Box<i32>, tail: Option<Box<Leaves>> }
impl Leaves { pub fn sum(&self) -> i64 { *self.one as i64 + match self.tail.as_deref() { Some(t) => t.sum(), None => 0 } } }

fn put(root: Option<Box<Node<i32>>>, v: i32) -> Box<Node<i32>> {
    match root {
        None => Box::new(Node::new(v)),
        Some(mut n) => { if v <= n.value { n.left = Some(put(n.left.take(), v)); } else { n.right = Some(put(n.right.take(), v)); } n.height += 1; n }
    }
}
pub fn grown(xs: &[i32]) -> Option<Box<Node<i32>>> { let mut t = None; for x in xs { t = Some(put(t.take(), *x % 9)); } t }
pub fn second(mut n: Box<Node<i32>>, by: i32) -> i32 { n.value = n.value / 2 + by % 3; push(&mut n.left, by); n.left.map_or(0, |l| l.value % 7) + n.value }
'''

# Heaps, searches, functions in values, and loops over hash tables that do the same in every order.
HEAPS = r'''
use std::cmp::{Ordering, Reverse};
use std::collections::{BinaryHeap, BTreeMap, BTreeSet, HashMap, HashSet, LinkedList};
use std::ops::Range;
pub fn largest(xs: &[i32], k: usize) -> Vec<i32> { let mut h = BinaryHeap::new(); for x in xs { h.push(*x); if h.len() > 6 { h.pop(); } } let mut out = vec![]; while let Some(x) = h.pop() { if out.len() < k { out.push(x); } } out }
pub fn smallest(xs: &[(u32, u32)]) -> Vec<u32> { let mut h = BinaryHeap::from(xs.iter().map(|(a, b)| (Reverse(a % 5), *b)).collect::<Vec<_>>()); let mut out = vec![]; while let Some((Reverse(a), b)) = h.pop() { out.push(a * 7 + b % 7); } out }
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct State { cost: u32, at: usize }
impl Ord for State { fn cmp(&self, o: &Self) -> Ordering { o.cost.cmp(&self.cost) } }
impl PartialOrd for State { fn partial_cmp(&self, o: &Self) -> Option<Ordering> { Some(self.cmp(o)) } }
pub fn costs(xs: &[u32]) -> Vec<usize> { let mut h = BinaryHeap::new(); for (at, x) in xs.iter().enumerate() { h.push(State { cost: x % 4, at }); } let mut out = vec![]; while let Some(State { at, .. }) = h.pop() { out.push(at); } out }
pub fn cheaper(a: State, b: State) -> bool { a > b }
pub struct Heap<T> { items: Vec<T>, better: fn(&T, &T) -> bool }
impl<T: Ord> Heap<T> {
    pub fn new(better: fn(&T, &T) -> bool) -> Self { Self { items: vec![], better } }
    pub fn least() -> Self { Self::new(|a, b| a < b) }
    pub fn best(&self) -> usize { let mut k = 0; for i in 1..self.items.len() { if (self.better)(&self.items[i], &self.items[k]) { k = i; } } k }
    pub fn add(&mut self, x: T) { self.items.push(x); let k = self.best(); self.items.swap(0, k); }
}
pub struct Tree<T, F> where T: Default + Copy, F: Fn(T, T) -> T { nodes: Vec<T>, merge: F }
impl<T, F> Tree<T, F> where T: Default + Copy, F: Fn(T, T) -> T {
    pub fn from(xs: &[T], merge: F) -> Self { let n = xs.len(); let mut nodes = vec![T::default(); 2 * n]; nodes[n..].copy_from_slice(xs); for i in (1..n).rev() { nodes[i] = merge(nodes[2 * i], nodes[2 * i + 1]); } Tree { nodes, merge } }
    pub fn all(&self, r: Range<usize>) -> Option<T> { let mut out = None; for i in r { let x = self.nodes[i % (self.nodes.len() + 1)]; out = Some(match out { None => x, Some(y) => (self.merge)(y, x) }); } out }
}
pub fn cut(r: Range<usize>, by: usize) -> Range<usize> { let r = r.start..r.end.min(by); if r.is_empty() { 0..by } else { r.start..r.start + r.len() } }
pub fn inside(rs: &[Range<i32>], x: i32) -> usize { rs.iter().filter(|r| r.contains(&x)).count() }
pub fn blocks(xs: &mut [u8], n: usize) { for (i, b) in xs.chunks_mut(n % 5 + 1).enumerate() { b.reverse(); b[0] ^= i as u8; for x in b.iter_mut() { *x = x.wrapping_add(1); } } }
pub fn queue(q: &mut LinkedList<i32>, x: i32) -> Option<i32> { q.push_back(x); if q.len() > 3 { q.pop_front() } else { q.front().copied() } }
pub fn placed(xs: &mut Vec<i32>, x: i32) -> bool { xs.sort(); match xs.binary_search(&x) { Ok(_) => true, Err(i) => { xs.insert(i, x); false } } }
pub fn rank(xs: &[i32], x: i32) -> (usize, usize) { let mut v = xs.to_vec(); v.sort(); (v.partition_point(|y| *y < x), v.binary_search_by(|y| y.cmp(&x)).unwrap_or_else(|i| i)) }
pub fn halves(xs: &mut Vec<i32>, i: usize) -> Vec<i32> { let mut back = xs.split_off(i % 9); back.append(&mut vec![7; xs.len() % 3]); back }
pub fn strict(a: u8, b: i64) -> Result<u8, (String, u8)> { let mut n = 250; n += a % 9; if b < 0 { return Err((format!("bad {}", 100 / (b + 3)), n)); } Ok(n) }
pub fn either(a: Option<i64>, b: i64) -> i64 { a.map_or(100 / b, |x| x / 2) + a.unwrap_or(b - 1) % 5 }
pub fn room(n: usize) -> Vec<u8> { let mut v = Vec::with_capacity(n - 1); v.push(1); v }
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
pub struct Key(u32);
impl From<u32> for Key { fn from(n: u32) -> Self { Key(n % 50) } }
pub fn keyed(xs: &[u32], k: Key) -> bool { let mut seen: HashSet<Key> = HashSet::new(); for x in xs { seen.insert((*x).into()); } seen.contains(&k) }
pub fn lowest(s: &mut BTreeSet<(i32, i32)>) -> Option<i32> { let (a, _) = s.pop_first()?; Some(a / 2 + s.last().map_or(0, |p| p.0 % 5)) }
pub fn turned(m: &HashMap<String, u32>) -> HashMap<String, u32> { m.iter().map(|(k, v)| (k.clone(), v / 2)).collect() }
pub fn tallied(m: &HashMap<u32, Vec<u32>>) -> (BTreeMap<u32, u32>, u64, bool) { let mut out = BTreeMap::new(); let mut n = 0u64; let mut big = false; for (k, vs) in m { let mut t = 0; for v in vs { t += v % 9; } out.insert(*k, t); if t > 20 { big = true; } n += t as u64; } (out, n, big) }
pub fn marked(s: &HashSet<usize>) -> Vec<bool> { let mut v = vec![false; 2000]; for i in s { v[*i] = true; } v }
pub fn every(s: &HashSet<i32>) -> bool { for x in s { if x % 3 == 1 { return false; } } true }
pub fn flags(a: bool, b: bool, xs: &[bool]) -> bool { (a ^ true) & b | xs[0] }
#[derive(Clone)]
pub struct Moves { all: Vec<u8>, side: u8 }
pub fn moved(m: &mut Option<Moves>, x: u8) -> usize { if m.is_none() { *m = Some(Moves { all: vec![x], side: 1 }); return 0; } let own = m.as_mut().unwrap(); if own.side > 100 { own.all.clear(); return 1; } own.all.push(x); own.side += 1; own.all.len() }
pub fn paired(a: &mut Vec<i32>, b: &[i32]) -> Vec<i32> { let mut v = vec![0; a.len()]; for ((x, y), z) in a.iter_mut().zip(v.iter_mut()).zip(b.iter()) { *y = *x ^ z; *x = *y / 2; } v }
pub fn replaced(m: &mut BTreeMap<i32, i32>, k: i32, v: i32) -> i32 { match m.insert(k % 5, v) { Some(old) => old / 2, None => m.len() as i32 } }
pub fn nearest(xs: &[i32], x: i32) -> usize { let mut v = xs.to_vec(); v.push(x); v.sort(); v.binary_search(&x).unwrap() }
'''

REFUSED = r'''
#[derive(Clone, Copy)]
pub enum Side { Left(i64), Right(i64), Both }
pub fn mixed(xs: &[i32]) -> i32 { let s: std::collections::HashSet<i32> = xs.iter().copied().collect(); let mut n = 0; for x in &s { n = n / 2 + x / 9 } n / 9 * 0 } // going over a hash table, whose order varies
pub fn waves(x: f64) -> f64 { x.sin() } // sin(), whose last digit may differ, without a tolerance
pub fn listed(s: &std::collections::HashSet<i32>) -> usize { let mut v = vec![]; for x in s { v.push(*x) } v.len() } // going over a hash table, whose order varies
pub fn either(s: Side) -> i64 { if let Side::Left(n) | Side::Right(n) = s { n / 2 } else { 0 } } // a pattern with | that names a value
pub fn pushed(s: &mut Side, by: i64) { if let Side::Left(n) = s { *n ^= by } } // a change through a pattern
'''


# Functions that change what they are handed, and generic ones, which are taken for whole numbers.
CHANGING = r'''
pub fn bubble_sort<T: Ord>(arr: &mut [T]) {
    if arr.is_empty() {
        return;
    }
    let mut sorted = false;
    let mut n = arr.len();
    while !sorted {
        sorted = true;
        for i in 0..n - 1 {
            if arr[i] > arr[i + 1] {
                arr.swap(i, i + 1);
                sorted = false;
            }
        }
        n -= 1;
    }
}

pub fn biggest<T>(xs: &[T]) -> Option<T> where T: PartialOrd + Copy {
    let mut best = *xs.first()?;
    for &x in xs {
        if x > best {
            best = x;
        }
    }
    Some(best)
}

pub fn take_all(xs: &mut Vec<i32>, n: i32) -> usize {
    let before = xs.len();
    xs.push(n);
    xs.retain(|x| *x != 3);
    before
}

pub fn bump(x: &mut i32, by: i32) {
    *x = x.wrapping_add(by);
}

pub fn insertion_sort<T: PartialOrd + Copy>(arr: &mut [T]) {
    for i in 1..arr.len() {
        let cur = arr[i];
        let mut j = i;
        while j > 0 && arr[j - 1] > cur {
            arr[j] = arr[j - 1];
            j -= 1;
        }
        arr[j] = cur;
    }
}

fn rec<T: Ord>(arr: &mut [T], n: usize) {
    if n <= 1 { return; }
    for i in 0..n - 1 { if arr[i] > arr[i + 1] { arr.swap(i, i + 1); } }
    rec(arr, n - 1);
}

pub fn rec_sort<T: Ord>(arr: &mut [T]) {
    let n = arr.len();
    rec(arr, n);
}

pub fn quick_sort<T: PartialOrd>(arr: &mut [T]) {
    fn cut<T: PartialOrd>(arr: &mut [T]) -> usize {
        let hi = arr.len() - 1;
        let mut i = 0;
        for j in 0..hi {
            if arr[j] <= arr[hi] { arr.swap(i, j); i += 1; }
        }
        arr.swap(i, hi);
        i
    }
    if arr.len() > 1 {
        let p = cut(arr);
        quick_sort(&mut arr[..p]);
        quick_sort(&mut arr[p + 1..]);
    }
}

fn step(a: &mut i64, b: &mut i64, q: i64) {
    let t = *b;
    *b = a.wrapping_sub(q.wrapping_mul(*b));
    *a = t;
}

pub fn steps(q: i64) -> (i64, i64) {
    let (mut a, mut b) = (1, 0);
    for i in 0..5 { step(&mut a, &mut b, q.wrapping_add(i)); }
    (a, b)
}

fn walk(n: usize, start: usize, k: usize, cur: &mut Vec<usize>, all: &mut Vec<Vec<usize>>) {
    if cur.len() >= k || all.len() > 50 { all.push(cur.clone()); return; }
    for i in start..n.min(6) { cur.push(i); walk(n, i + 1, k, cur, all); cur.pop(); }
}

pub fn combinations(n: u8, k: u8) -> Vec<Vec<usize>> {
    let mut all = vec![];
    let mut cur = Vec::new();
    walk((n % 6) as usize, 0, (k % 4) as usize, &mut cur, &mut all);
    all
}

pub fn merge<T: Ord + Copy>(arr: &mut [T], mid: usize) {
    let left = arr[..mid].to_vec();
    let right = arr[mid..].to_vec();
    let (mut l, mut r) = (0, 0);
    for v in arr {
        if r == right.len() || (l < left.len() && left[l] < right[r]) { *v = left[l]; l += 1; } else { *v = right[r]; r += 1; }
    }
}

pub fn merge_sort<T: Ord + Copy>(arr: &mut [T]) {
    if arr.len() > 1 {
        let mid = arr.len() / 2;
        merge_sort(&mut arr[..mid]);
        merge_sort(&mut arr[mid..]);
        merge(arr, mid);
    }
}

pub fn grid(g: &mut Vec<Vec<i64>>, by: i64) {
    for (i, row) in g.iter_mut().enumerate() {
        for c in row.iter_mut().skip(1) { *c = c.wrapping_mul(by).wrapping_add(i as i64); }
        row.reverse();
    }
    g.iter_mut().for_each(|r| r.push(by));
}

pub fn checked(xs: &mut Vec<i64>, n: i64) -> Result<i64, String> {
    if n < 0 { return Err("negative".to_string()); }
    xs.push(n);
    Ok(n / 2)
}

pub fn pop_while(xs: &mut Vec<i64>) -> usize {
    let mut n = 0;
    while !xs.is_empty() && take(xs) > 0 { n += 1; }
    n
}

fn take(xs: &mut Vec<i64>) -> i64 { xs.pop().unwrap() }

pub fn zipped(a: &[i32], b: &[i32]) -> Vec<i32> {
    let mut out = a.to_vec();
    for (x, y) in out.iter_mut().zip(b.iter()) { *x ^= *y; }
    out
}

pub fn compound(p: f64, r: f64, n: u32) -> f64 { p * (1.0 + r / 100.0).powf(n as f64) + r.abs().powf(2.0) }
pub fn squares(xs: &[f64]) -> Vec<f64> { xs.iter().map(|x| x.powf(2f64)).collect() }
pub fn inverses(xs: &[f64]) -> Vec<f64> { xs.iter().map(|x| x.powf(-1.0)).collect() }
pub fn roots(xs: &[f64]) -> Vec<f64> { xs.iter().map(|x| x.abs().powf(0.5)).collect() }
pub fn entropy(xs: &[f64]) -> f64 { let mut s = 0.0; for x in xs { let a = x.abs() + 1.0; s += a.ln() * (-a).exp(); } s }
'''


# Structs, enums, methods, operators, characters and functions without input.
SHAPES = r'''
use std::collections::HashMap;

#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub struct Point { x: f64, y: f64 }

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Turn { Left, Right, Straight }

#[derive(Clone, Debug, PartialEq, Default)]
pub struct Path { points: Vec<Point>, name: String, closed: Option<bool>, uses: u32 }

impl Point {
    pub const fn new(x: f64, y: f64) -> Self { Self { x, y } }
    pub fn length(&self) -> f64 { (self.x * self.x + self.y * self.y).sqrt() }
    pub fn moved(self, by: Point) -> Point { Point { x: self.x + by.x, ..self } }
    pub fn turn(&self, b: &Point, c: &Point) -> Turn {
        let cross = (b.x - self.x) * (c.y - self.y) - (b.y - self.y) * (c.x - self.x);
        if cross > 0.0 { Turn::Left } else if cross < 0.0 { Turn::Right } else { Turn::Straight }
    }
    fn scale(&mut self, by: f64) { self.x *= by; self.y *= by; }
}

impl Turn {
    pub fn back(self) -> Turn { match self { Turn::Left => Turn::Right, Turn::Right => Self::Left, Turn::Straight => Turn::Straight } }
    pub fn number(&self) -> i32 { *self as i32 * 10 }
    pub fn sharp(&self, other: Turn) -> bool { *self == other && !matches!(self, Turn::Straight) }
}

impl Path {
    pub fn new(name: &str) -> Self { Path { points: Vec::new(), name: name.to_string(), ..Default::default() } }
    pub fn add(&mut self, p: Point) -> usize { self.points.push(p); self.uses = self.uses.wrapping_add(1); self.points.len() }
    pub fn double(&mut self) { for p in self.points.iter_mut() { p.scale(2.0); } self.name.push('!'); }
    pub fn total(&self) -> f64 { let mut t = 0.0; for p in &self.points { t += p.length(); } t }
    pub fn describe(&self) -> String { let Path { name, uses, .. } = self; format!("{name}:{uses}:{}", self.points.len()) }
    pub fn grown(mut self, n: u32) -> Path { for i in 0..n % 5 { self.add(Point::new(i as f64, 1.0)); } self }
}

impl std::ops::Neg for Point { type Output = Point; fn neg(self) -> Self::Output { Point { x: -self.x, y: -self.y } } }

pub fn fresh() -> Path { Path::default() }
pub fn most(m: &HashMap<String, i32>) -> i32 { m.values().copied().max().unwrap_or(0) }
const ORIGIN: Point = Point { x: 0.0, y: 1.0 };
type Real = f64;
const HALF: Real = 0.5;
#[derive(Debug)]
pub enum Bad { Zero, Named(String) }
impl std::ops::Sub for Point { type Output = Point; fn sub(self, o: Point) -> Point { Point { x: self.x - o.x, y: self.y - o.y } } }
impl std::ops::Mul<f64> for &Point { type Output = Point; fn mul(self, k: f64) -> Point { Point { x: self.x * k, y: self.y * k } } }
impl std::ops::AddAssign for Point { fn add_assign(&mut self, o: Point) { self.x += o.x; self.y += o.y; } }
pub fn between(a: Point, b: Point) -> Point { let mut d = -(a - b); d += ORIGIN; d }
pub fn halved(p: Point) -> Result<Point, Bad> { if p.x == 0.0 { return Err(Bad::Zero) } if p.y == 0.0 { return Err(Bad::Named("y".to_string())) } Ok(&p * HALF) }
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Days(pub(crate) u64);
pub struct Pair(i32, String);
impl Days { pub const fn new(n: u64) -> Self { Self(n) } pub fn weeks(self) -> u64 { let Days(n) = self; n / 7 } pub fn more(&mut self) { self.0 = self.0.wrapping_add(1) } }
impl Pair { pub fn join(&self) -> String { format!("{}{}", self.1, self.0) } }
#[cfg(feature = "none")]
pub fn gone(n: i32) -> i32 { n }
#[cfg(not(feature = "none"))]
#[deprecated]
pub fn here(n: i32) -> i32 { n / 2 }
pub fn low(c: char) -> bool { c.is_ascii_lowercase() }
pub fn up(cs: &[char]) -> Vec<char> { cs.iter().map(|c| c.to_ascii_uppercase()).collect() }
pub fn text(cs: &[char]) -> String { cs.iter().collect() }
pub fn count(s: &str) -> HashMap<char, usize> { let mut m = HashMap::new(); for c in s.chars() { *m.entry(c).or_insert(0) += 1; } m }
pub fn first(s: &str) -> Option<char> { s.chars().next() }
pub fn answer() -> i32 { 6 * 7 }
pub fn grid(g: &[Vec<i32>], r: usize, c: usize) -> i32 { g[r][c] }
#[derive(Clone)]
pub struct Bag { items: Vec<char> }
impl Bag { pub fn new() -> Self { Bag { items: vec!['a'] } } pub fn get(&self, i: usize) -> char { self.items[i] } }
'''

# A crate whose files use each other.
CRATE = {
    'Cargo.toml': r'''
[package]
name = "multi"
version = "0.1.0"
edition = "2021"
[features]
default = ["std"]
std = []
''',
    'src/area.rs': r'''
use super::geo::{self, Rect as R};
use crate::*;
pub fn total(all: &[Rect]) -> u64 { all.iter().map(|r| r.area()).sum() }
pub fn tall(r: &R) -> bool { r.side() == geo::Side::Tall }
pub fn grown(mut r: Rect, n: u32) -> geo::shape::Rect { r.grow(n); r }
pub fn ratio(a: u32, b: u32) -> u32 { crate::gcd(a, b).max(1) }
pub fn both(r: Rect) -> i64 { r.scaled() + crate::SCALE }
''',
    'src/geo/mod.rs': r'''
pub mod shape;
pub use self::shape::{Rect, Side};
''',
    'src/geo/shape.rs': r'''
use crate::SCALE;
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Side { Wide, Tall }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Corner { pub x: i32, pub y: i32 }
#[derive(Clone, Copy, Debug)]
pub struct Rect { at: Corner, w: u32, h: u32 }
impl Rect {
    pub fn new(x: i32, y: i32, w: u32, h: u32) -> Self { Rect { at: Corner { x, y }, w, h } }
    pub fn area(&self) -> u64 { self.w as u64 * self.h as u64 }
    pub fn side(&self) -> Side { if self.w > self.h { Side::Wide } else { Side::Tall } }
    #[cfg(feature = "std")]
    pub fn grow(&mut self, by: u32) { self.w = self.w.wrapping_add(by); }
    pub fn scaled(&self) -> i64 { self.at.x as i64 * SCALE }
}
''',
    'src/lib.rs': r'''
pub mod geo;
pub mod area;
pub use geo::shape::Rect;
pub const SCALE: i64 = 3;
pub fn gcd(a: u32, b: u32) -> u32 { if b == 0 { a } else { gcd(b, a % b) } }
''',
}


DROPS = r"""/// What can fail stays, also where its value isn't wanted.
pub fn counted(mut value: u32) -> u32 {
    let mut count = 0;
    loop {
        debug_assert!(value != 0, "no zero");
        if value % 5 != 0 { return count }
        value /= 5;
        count += 1;
    }
}
pub fn same_sum(a: i32, b: i32) -> i32 { debug_assert_eq!(a % 7, b % 7); debug_assert_ne!(a, 3, "not {}", a); a.wrapping_add(b) }
pub fn room(xs: Vec<i32>, less: usize) -> usize { let mut out: Vec<i32> = Vec::with_capacity(xs.len() - less); out.extend(xs); out.len() }
pub fn more_room(mut xs: Vec<i32>, less: usize) -> usize { xs.reserve(xs.len() - less); xs.len() }
pub fn ignored(xs: &[i32], at: usize) -> usize { let _ = xs[at]; xs.len() }
pub fn ignored_too(xs: &[i32], at: usize) -> usize { let _unused = xs[at] + 1; xs[at..].len(); xs.len() }
pub fn or_first(x: Option<i32>, xs: &[i32]) -> i32 { x.unwrap_or(xs[0]) }
pub fn mapped(x: Option<i32>, xs: &[i32]) -> i32 { x.map_or(xs[0], |v| v.wrapping_mul(2)) }
pub fn other(x: Option<i32>, xs: &[i32]) -> Option<i32> { x.or(Some(xs[1])) }
pub fn named(xs: &[i32], at: usize) -> Result<i32, String> { if at > 3 { return Err(format!("{}", xs[at])) } Ok(1) }
pub fn counted_only(xs: &[i32]) -> usize { xs.iter().map(|x| 100 / x).count() }
pub fn last_only(xs: &[i32]) -> Option<i32> { xs.iter().map(|x| 100 / x).last() }
pub fn cut(s: &str, at: usize) -> usize { let (_, _) = s.split_at(at); s.len() }
pub fn never(n: u8) -> bool { let big = n + 1; let _ = big; true }
pub fn stepped(n: usize, by: usize) -> usize { let _ = (0..n % 50).step_by(by); n }
pub fn sized(xs: &[i32], by: usize) -> usize { let _ = xs.chunks(by); let _ = xs.windows(by); 1 }
pub fn filled(n: i32) -> [i32; 3] { [n + 1, n - 1, 0] }
pub fn lengths(a: &[i32], mut b: Vec<i32>) -> Vec<i32> { b.copy_from_slice(a); b }
pub fn shift(n: u32, by: u32) -> u32 { let _ = n << by; n }
pub fn swapped(mut a: Vec<i32>, i: usize, j: usize) -> usize { a.swap(i, j); a.len() }
pub fn removed(mut a: Vec<i32>, i: usize) -> bool { a.remove(i); true }
"""

TRAITS = r"""use std::ops::{Add, Shr};
/// The project's own traits on numbers, and generic functions for more than one type.
pub trait Real: Copy + PartialOrd + Add<Output = Self> {
    type Bits: Whole;
    const ZERO: Self;
    const HALF: Self;
    const WIDTH: u32;
    const EDGE: u32 = Self::WIDTH - 1;
    fn bits(self) -> Self::Bits;
    fn of_bits(b: Self::Bits) -> Self;
    fn negative(self) -> bool { self.bits().top(Self::EDGE) }
    fn size(self) -> Self { if self.negative() { return Self::of_bits(self.bits().clear(Self::EDGE)); } self }
}
pub trait Whole: Copy + Shr<u32, Output = Self> + PartialEq { const ONE: Self; const NONE: Self; fn top(self, at: u32) -> bool { (self >> at) == Self::ONE } fn clear(self, at: u32) -> Self; }
macro_rules! whole { ($($t:ty)*) => { $(impl Whole for $t { const ONE: Self = 1; const NONE: Self = 0; fn clear(self, at: u32) -> Self { self & !(1 << at) } })* } }
whole!(u32 u64);
impl Real for f32 { type Bits = u32; const ZERO: Self = 0.0; const HALF: Self = 0.5; const WIDTH: u32 = 32; fn bits(self) -> u32 { self.to_bits() } fn of_bits(b: u32) -> f32 { f32::from_bits(b) } }
impl Real for f64 { type Bits = u64; const ZERO: Self = 0.0; const HALF: Self = 0.5; const WIDTH: u32 = 64; fn bits(self) -> u64 { self.to_bits() } fn of_bits(b: u64) -> f64 { f64::from_bits(b) } }
type BitsOf<F> = <F as Real>::Bits;
pub trait To<T> { fn to(self) -> T; }
macro_rules! to { ($($a:ty, $b:ty;)*) => { $(impl To<$b> for $a { fn to(self) -> $b { self as $b } })* } }
to!(u64, u8; u64, u16; u64, u32; u32, u64;);
fn larger<F: Real>(x: F, y: F) -> F { if x.size() < y.size() { return y; } x }
fn quiet<F: Real>(x: F) -> bool where F::Bits: Whole { let none = BitsOf::<F>::NONE; if x < F::ZERO { return false; } x.bits() == none || x.bits() == F::Bits::NONE }
pub fn larger32(x: f32, y: f32) -> f32 { larger(x, y) }
pub fn larger64(x: f64, y: f64) -> f64 { larger(x, y) + f64::HALF }
pub fn quiet32(x: f32) -> bool { quiet(x) }
pub fn low(n: u64) -> u8 { let b: u8 = n.to(); let c: u16 = To::<u16>::to(n); b.wrapping_add(c as u8) }
pub fn wide(n: u64) -> u64 { let b: u32 = n.to(); let w: u64 = b.to(); w + 1 }
"""

UNSAFE = r"""use std::ptr;
static ODD: [u32; 4] = [1, 3, 5, 7];
/// Unsafe code that only leaves out a check.
pub fn at(xs: &[i32], i: usize) -> i32 { unsafe { *xs.get_unchecked(i) } }
pub fn put(mut xs: Vec<i32>, i: usize, x: i32) -> Vec<i32> { unsafe { *xs.get_unchecked_mut(i) = x; } xs }
pub fn bits(x: f64) -> u64 { unsafe { std::mem::transmute::<f64, u64>(x) } }
pub fn evaluated(x: f64) -> f64 { let y = x + 1.0; unsafe { ptr::read_volatile(&(x * 2.0)); } y }
unsafe fn odd(i: usize) -> u32 { debug_assert!(i < 4); *ODD.get_unchecked(i) }
pub fn sum_odd(n: usize) -> u32 { let mut s = 0; for i in 0..n % 4 { s += unsafe { odd(i) }; } s }
pub fn sure(x: Option<u8>) -> u8 { match x { Some(x) => x, None => unsafe { std::hint::unreachable_unchecked() } } }
pub fn letter(n: u8) -> char { unsafe { char::from_u32_unchecked(n as u32) } }
pub fn first_word(s: &str) -> &str { let b = s.as_bytes(); let mut i = 0; while i < b.len() && unsafe { *b.get_unchecked(i) } != b' ' { i += 1; } &s[..i] }
"""

HOLLOW = """use std::marker::PhantomData;
#[derive(Clone, Debug, PartialEq, Default)]
pub struct Parsed { pub year: Option<i32>, _dummy: () }
pub struct Metre;
#[derive(Clone, Debug, PartialEq)]
pub struct Long { n: i64, of: PhantomData<u8> }
impl Parsed {
    pub fn new() -> Parsed { Parsed::default() }
    pub fn with(y: i32) -> Parsed { Parsed { year: Some(y), _dummy: () } }
    pub fn set(&mut self, y: i32) -> bool { if self.year.is_some() { return false } self.year = Some(y); true }
}
impl Long { pub fn more(&self, by: i64) -> Long { Long { n: self.n.wrapping_add(by), of: PhantomData } } }
"""

PAIRS = """/// A generic type that functions have for more than one type.
pub trait Real: Copy + PartialOrd { const ZERO: Self; fn half(self) -> Self; }
impl Real for f32 { const ZERO: Self = 0.0; fn half(self) -> Self { self / 2.0 } }
impl Real for f64 { const ZERO: Self = 0.0; fn half(self) -> Self { self / 2.0 } }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Flags(u8);
pub struct Told<T> { pub val: T, pub flags: Flags }
impl Flags { pub const NONE: Self = Self(0); pub const LOW: Self = Self(1 << 1); pub fn any(self) -> bool { self.0 != 0 } }
impl<T> Told<T> {
    pub fn new(val: T, flags: Flags) -> Self { Self { val, flags } }
    pub fn fine(val: T) -> Self { Self { val, flags: Flags::NONE } }
    fn low(&self) -> bool { self.flags.any() }
}
fn halved<F: Real>(x: F) -> Told<F> { if x < F::ZERO { return Told::new(x.half(), Flags::LOW); } Told::fine(x.half()) }
pub fn half64(x: f64) -> f64 { halved(x).val }
pub fn half32(x: f32) -> f32 { let t = halved(x); if t.low() { t.val - 1.0 } else { t.val } }
#[derive(Debug, Clone, PartialEq)]
pub struct Wrong(&'static str);
pub fn sign(x: i64) -> Result<i64, Wrong> { if x == 0 { return Err(Wrong("none")); } Ok(x.signum()) }
pub fn flags(x: i64) -> Flags { let f; if x > 3 { f = Flags::LOW } else { f = Flags::NONE } f }
"""

UNITS = """use std::collections::BTreeMap;
#[derive(Clone, Debug, PartialEq)]
pub enum Value { Null, Bool(bool), Number(Number), Text(String), List(Vec<Value>), Object(Map<String, Value>) }
#[derive(Clone, Debug, PartialEq)]
pub struct Number { n: N }
#[derive(Clone, Copy, Debug, PartialEq)]
enum N { Plus(u64), Minus(i64) }
#[derive(Clone, Debug, PartialEq)]
pub struct Map<K, V> { map: Table<K, V> }
type Table<K, V> = BTreeMap<K, V>;
impl Map<String, Value> { pub fn len(&self) -> usize { self.map.len() } pub fn has(&self, k: &str) -> bool { self.map.contains_key(k) } }
pub struct Writer;
impl Writer {
    pub fn yes(self, v: bool) -> Result<Value, String> { Ok(Value::Bool(v)) }
    pub fn number(self, v: i64) -> Value { if v < 0 { Value::Number(Number { n: N::Minus(v) }) } else { Value::Number(Number { n: N::Plus(v as u64) }) } }
    pub fn twice(self, v: i64) -> i64 { v.wrapping_mul(2) }
}
pub fn write(v: i64) -> i64 { Writer.twice(v) + 1 }
impl Value {
    pub fn is_number(&self) -> bool { matches!(self, Value::Number(_)) }
    pub fn as_bool(&self) -> Option<bool> { match self { Value::Bool(b) => Some(*b), _ => None } }
    pub fn size(&self) -> usize { match self { Value::List(l) => l.len(), Value::Object(m) => m.len(), _ => 0 } }
    pub fn as_list(&self) -> Option<&Vec<Value>> { match self { Value::List(l) => Some(l), _ => None } }
}
"""

ALIASES = """type Ll = i64;
type Graph = Vec<Vec<usize>>;
type Word = u32;
pub trait IntoUnit { fn into_unit(self) -> Result<Unit, String>; }
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Unit { Bar, Pascal }
impl IntoUnit for Unit { fn into_unit(self) -> Result<Unit, String> { Ok(self) } }
impl IntoUnit for &str { fn into_unit(self) -> Result<Unit, String> { match self { "bar" => Ok(Unit::Bar), "pa" => Ok(Unit::Pascal), _ => Err("no unit".to_string()) } } }
pub fn size(a: Ll, b: Ll) -> Ll { Ll::abs(a / 2 - b / 2) }
pub fn joined(n: usize) -> Graph { let mut g = Graph::new(); g.resize(n % 5, vec![]); for i in 1..n % 5 { g[i - 1].push(i); } g }
pub fn word(b: &[u8]) -> Word { let mut w = [0u8; 4]; for (i, x) in b.iter().take(4).enumerate() { w[i] = *x; } Word::from_le_bytes(w) }
pub fn converted<F, T>(x: f64, from: F, to: T) -> Result<f64, String> where F: IntoUnit, T: IntoUnit {
    let (a, b) = (from.into_unit()?, to.into_unit()?);
    Ok(match (a, b) { (Unit::Bar, Unit::Pascal) => x * 100000.0, (Unit::Pascal, Unit::Bar) => x / 100000.0, _ => x })
}
pub trait Loud { fn loud(&self) -> String; fn twice(&self) -> usize { self.loud().len() * 2 } }
impl Loud for String { fn loud(&self) -> String { format!("{}!", self) } }
impl Loud for i64 { fn loud(&self) -> String { format!("{}.", self) } }
pub fn shout(s: &str) -> usize { s.to_string().twice() + s.to_string().loud().len() }
pub fn number(n: i64) -> usize { n.twice() }
pub struct Grid { cells: Vec<i64>, wide: usize }
impl std::ops::Index<[usize; 2]> for Grid { type Output = i64; fn index(&self, at: [usize; 2]) -> &i64 { let [i, j] = at; if j >= self.wide { panic!("outside") } &self.cells[i * self.wide + j] } }
pub fn corner(g: &Grid) -> i64 { g[[0, 0]].wrapping_sub(1) }
"""

PICTURES = """use std::marker::PhantomData;
use std::ops::Deref;
/// A generic type that the project has with many arguments.
pub trait Dot { type Part: Copy; const PARTS: usize; }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Grey<T>(pub [T; 1]);
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Rgb<T>(pub [T; 3]);
impl<T: Copy> Dot for Grey<T> { type Part = T; const PARTS: usize = 1; }
impl<T: Copy> Dot for Rgb<T> { type Part = T; const PARTS: usize = 3; }
#[derive(Debug, PartialEq)]
pub struct Buffer<P: Dot, C> { width: u32, height: u32, _dot: PhantomData<P>, data: C }
impl<P: Dot, C> Clone for Buffer<P, C> where C: Deref<Target = [P::Part]> + Clone { fn clone(&self) -> Self { Buffer { width: self.width, height: self.height, _dot: PhantomData, data: self.data.clone() } } }
impl<P: Dot, C> Buffer<P, C> where C: Deref<Target = [P::Part]> {
    pub fn width(&self) -> u32 { self.width }
    pub fn size(&self) -> (u32, u32) { (self.width, self.height) }
}
#[derive(Clone, Debug, PartialEq)]
pub enum Picture { Grey8(Buffer<Grey<u8>, Vec<u8>>), Rgb8(Buffer<Rgb<u8>, Vec<u8>>), Rgb16(Buffer<Rgb<u16>, Vec<u16>>) }
macro_rules! each { ($p:expr, $b:pat => $go:expr) => { match $p { Picture::Grey8($b) => $go, Picture::Rgb8($b) => $go, Picture::Rgb16($b) => $go } } }
impl Picture {
    pub fn width(&self) -> u32 { each!(*self, ref p => { p.width() }) }
    pub fn both(&self) -> u32 { each!(self, p => p.size().0.wrapping_add(p.size().1)) }
    pub fn as_rgb(&self) -> Option<&Buffer<Rgb<u8>, Vec<u8>>> { match *self { Picture::Rgb8(ref p) => Some(p), _ => None } }
    pub fn into_grey(self) -> Option<Buffer<Grey<u8>, Vec<u8>>> { match self { Picture::Grey8(p) => Some(p), _ => None } }
}
/// Methods that only one form of a type has.
pub struct Sums<T>(PhantomData<T>);
impl Sums<f32> { pub fn add(x: f32, y: f32) -> f32 { x + y } }
impl Sums<f64> { pub fn add(x: f64, y: f64) -> f64 { x + y } pub fn half(x: f64) -> f64 { Self::add(x, 0.0) / 2.0 } }
impl Buffer<Rgb<u16>, Vec<u16>> { pub fn wide(&self) -> bool { self.width > self.height } }
pub struct Words<'a> { text: &'a str }
impl Words<'_> { pub fn long(&self) -> bool { self.text.len() > 3 } }
"""

WRITES = """use std::collections::BTreeMap;
use std::borrow::Borrow;
use std::io;
#[derive(Clone, Debug, PartialEq)]
pub struct Table { map: BTreeMap<String, i64> }
impl Table {
    pub fn get<Q>(&self, key: &Q) -> Option<&i64> where String: Borrow<Q>, Q: ?Sized + Ord + Eq { self.map.get(key) }
    pub fn has<Q>(&self, key: &Q) -> bool where String: Borrow<Q>, Q: ?Sized + Ord + Eq { self.map.contains_key(key) }
}
pub fn indent<W>(out: &mut W, n: usize, s: &[u8]) -> io::Result<()> where W: ?Sized + io::Write { for _ in 0..n % 5 { out.write_all(s)?; } Ok(()) }
pub fn mark<W: io::Write>(out: &mut W, first: bool) -> io::Result<()> { if first { Ok(()) } else { out.write_all(b",") } }
pub fn digits(n: u64) -> usize { let mut b = itoa::Buffer::new(); b.format(n).len() }
"""

MAPS = """use std::collections::{BTreeMap, HashMap};
use std::io;
use std::iter::FromIterator;
pub type Result<T> = std::result::Result<T, i64>;
#[derive(Clone, Debug, PartialEq)]
pub struct Table { map: BTreeMap<String, i64> }
impl Table {
    pub fn empty(&mut self) { self.map.clear() }
    pub fn pair(&self, k: &str) -> Option<(&String, &i64)> { self.map.get_key_value(k) }
    pub fn taken(&mut self, k: &str) -> Option<(String, i64)> { self.map.remove_entry(k) }
    pub fn joined(&mut self, other: &mut Table) { self.map.append(&mut other.map); }
    pub fn more(&mut self, all: Vec<(String, i64)>) { self.map.extend(all); }
    pub fn same(&self, other: &Table) -> bool { self.map.eq(&other.map) }
    pub fn made(all: Vec<(String, i64)>) -> Table { Table { map: FromIterator::from_iter(all) } }
}
pub fn counted(a: HashMap<i64, i64>, b: HashMap<i64, i64>) -> usize { let mut a = a; a.extend(b); a.len() }
pub fn own(n: i64) -> Result<i64> { if n > 5 { Err(n) } else { Ok(n / 3) } }
pub fn put(out: &mut Vec<u8>, s: &[u8]) -> io::Result<()> { io::Write::write_all(out, s)?; Ok(()) }
fn begin<W: ?Sized + io::Write>(out: &mut W, n: u8) -> io::Result<()> { out.write_all(&[n]) }
"""

ORDER = """/// What is changed or can fail in places that are easy to miss.
pub fn reduced(mut key: Vec<Vec<i32>>, by: i32) -> Vec<Vec<i32>> { for row in &mut key { for val in row { *val = val.rem_euclid(by); } } key }
pub fn raised(mut key: Vec<Vec<i64>>) -> i64 { let mut all = 0i64; for row in key.iter_mut() { for (i, val) in row.iter_mut().enumerate() { *val = val.wrapping_add(i as i64); } for val in row { all = all.wrapping_add(*val); } } all }
fn at(xs: &mut Vec<usize>, i: usize) -> Option<usize> { if i == 7 { return None } xs[0] += 1; Some(xs[i]) }
pub fn both(mut xs: Vec<usize>, i: usize, j: usize) -> (bool, Vec<usize>) { let b = matches!((at(&mut xs, i), at(&mut xs, j)), (Some(a), Some(b)) if a == b); (b, xs) }
pub fn fails(xs: &[i32], i: usize, j: usize) -> bool { matches!((xs.get(i), xs[j]), (Some(3), 4)) }
"""

FLAT = """pub fn bytes(h: &[u64], n: usize) -> Vec<u8> { h.iter().flat_map(|n| n.to_le_bytes()).take(n).collect() }
pub fn some(h: &[Vec<i32>], n: usize) -> i32 { h.iter().flatten().take(n).map(|x| x / 3).sum() }
pub fn long(h: &[Vec<i32>]) -> usize { h.iter().flatten().take(3).skip(1).count() }
const WIDE: usize = 4;
pub fn word(b: &[u8]) -> u32 { if let Ok(a) = <[u8; WIDE]>::try_from(b) { u32::from_le_bytes(a) } else { 7 } }
"""

EMPTIES = """#[derive(Clone, Debug, PartialEq)]
pub struct Out;
#[derive(Clone, Debug, PartialEq)]
pub struct Never { _of: () }
pub fn out(n: i64) -> Result<Out, String> { if n > 3 { Ok(Out) } else { Err("no".into()) } }
pub fn outs(n: u8) -> Vec<Out> { vec![Out; (n % 4) as usize] }
pub fn pair(n: i64) -> (Never, i64) { (Never { _of: () }, n / 2) }
pub fn maybe(n: i64) -> Option<Out> { if n > 0 { Some(Out) } else { None } }
"""

FLOATS = """use std::f32::consts::{FRAC_PI_2, LN_2};
pub fn turn(x: f32) -> f32 { x * FRAC_PI_2 + LN_2 }
pub fn half(x: f64) -> f64 { x - std::f64::consts::FRAC_PI_4 }
pub fn low(xs: &[f32]) -> f32 { let mut m = f32::INFINITY; for x in xs { if *x < m { m = *x; } } m }
pub fn capped(x: f32) -> f32 { if x > f32::EPSILON { f32::MAX } else if x < 0.0 { f32::MIN } else { f32::MIN_POSITIVE } }
pub fn carry(a: u128, b: u128) -> (u128, bool) { a.overflowing_add(b) }
pub fn borrow(a: i128, b: i128) -> (i128, bool) { let (x, o) = a.overflowing_sub(b); (x, !o) }
"""

# Files with things of the same name.
NAMES = {
    "lib.rs": """pub mod left;
pub mod right;
pub mod tone;
pub mod both;
""",
    "left.rs": """pub const LIMIT: i64 = 10;
#[derive(Debug, Clone, PartialEq)]
pub struct Mark { pub at: i64 }
impl Mark {
    pub const START: Mark = Mark { at: LIMIT };
    pub fn moved(&self, by: i64) -> Mark { Mark { at: self.at.wrapping_add(by) } }
}
pub fn step(n: i64) -> i64 { n.wrapping_add(LIMIT) }
""",
    "right.rs": """use std::num::ParseIntError;
pub type Result<T> = std::result::Result<T, ParseIntError>;
pub const LIMIT: i64 = 500;
#[derive(Clone, PartialEq)]
pub struct Mark { pub on: bool }
impl std::fmt::Debug for Mark {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { write!(f, "<{}>", self.on) }
}
pub fn step(n: i64) -> i64 { n.wrapping_mul(LIMIT) }
pub fn number(s: &str) -> Result<i64> { s.trim().parse::<i64>() }
""",
    "tone.rs": """use std::hash::{Hash, Hasher};
pub trait Mix { const SHARE: i64; fn mixed(self) -> i64; }
impl Mix for i64 { const SHARE: i64 = 7; fn mixed(self) -> i64 { self.wrapping_mul(Self::SHARE) } }
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Shade { pub deep: i64 }
impl Hash for Shade { fn hash<H: Hasher>(&self, state: &mut H) { self.deep.hash(state) } }
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct Paint { pub shade: Shade }
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Tone { Dark, Light, Grey }
""",
    "both.rs": """use crate::tone::Tone::{self, Light as Lit, *};
use super::left;
use super::tone::*;
use super::right::{self, Mark};

pub const LIMIT: i64 = 3;

pub fn step(n: i64) -> i64 { left::step(n).wrapping_add(right::step(n)).wrapping_add(LIMIT) }
pub fn limits() -> i64 { left::LIMIT * 1000 + right::LIMIT + LIMIT }
pub fn seen(m: Mark, n: &left::Mark) -> String { format!("{:?} {} {}", m, n.at, vec![right::LIMIT; 2].len()) }
pub fn mixing(n: i64) -> i64 { n.mixed().wrapping_add(<i64 as Mix>::SHARE) }
pub fn deeper(p: &Paint) -> i64 { p.shade.deep.mixed() }
pub fn start(by: i64) -> left::Mark { left::Mark::START.moved(by) }
pub fn bright(t: Tone) -> i64 { match t { Dark => 0, Light => 2, Grey => 1 } }
pub fn read(s: &str) -> Result<i64, String> { right::number(s).map_err(|_| "no number".to_string()) }
pub fn inside(t: Tone) -> bool { use super::tone::Tone::Grey as Mid; use super::left::step; (matches!(t, Lit) || t == Mid) && step(1) == 11 }
""",
}


# A type whose variants name one generic type of another file.
PICS = {
    "lib.rs": r"""pub mod buffer; pub mod color; pub mod dynamic;
""",
    "color.rs": r"""pub trait Blank: Copy { const NONE: Self; }
impl Blank for u8 { const NONE: u8 = 0; }
impl Blank for u16 { const NONE: u16 = 0; }
impl Blank for f32 { const NONE: f32 = 0.0; }
pub trait Pixel { type Part: Copy; const PARTS: u8; }
macro_rules! colors { {$( $(#[$doc:meta])* pub struct $n:ident<T: $($b:ident)*>([T; $k:expr]) = $s:literal; )*} => { $( $(#[$doc])* #[derive(PartialEq, Eq, Clone, Debug, Copy, Hash)] #[repr(transparent)] #[allow(missing_docs)] pub struct $n<T>(pub [T; $k]); impl<T: $($b+)*> Pixel for $n<T> { type Part = T; const PARTS: u8 = $k; } )* } }
colors! {
    /// Grey.
    pub struct Luma<T: Blank>([T; 1]) = "Y";
    /// Three.
    pub struct Rgb<T: Blank>([T; 3]) = "RGB";
}
impl<T: Blank + PartialEq> Luma<T> { pub fn blank(&self) -> bool { self.0[0] == T::NONE } }
pub fn dark(x: &Luma<u8>) -> bool { x.0[0] < 9 }
""",
    "buffer.rs": r"""use std::marker::PhantomData;
use crate::color::{Luma, Blank, Pixel, Rgb};
#[derive(Hash, PartialEq, Eq, Debug)]
pub struct Buffer<P: Pixel, C> { width: u32, height: u32, _phantom: PhantomData<P>, data: C }
impl<P, C> Buffer<P, C> where P: Pixel { pub fn width(&self) -> u32 { self.width } }
impl<P> Buffer<P, Vec<P::Part>> where P: Pixel, P::Part: Blank { pub fn new(width: u32, height: u32) -> Buffer<P, Vec<P::Part>> { let n = (width % 7) as usize * (height % 7) as usize * P::PARTS as usize; Buffer { data: vec![<P::Part as Blank>::NONE; n], width, height, _phantom: PhantomData } } }
impl<P, C> Clone for Buffer<P, C> where P: Pixel, C: Clone { fn clone(&self) -> Buffer<P, C> { Buffer { data: self.data.clone(), width: self.width, height: self.height, _phantom: PhantomData } } }
pub type GreyImage = Buffer<Luma<u8>, Vec<u8>>;
pub(crate) type Grey16Image = Buffer<Luma<u16>, Vec<u16>>;
pub(crate) type Rgb32FImage = Buffer<Rgb<f32>, Vec<f32>>;
pub(crate) type Grey32FImage = Buffer<Luma<f32>, Vec<f32>>;
pub fn brightest(b: &Grey32FImage) -> f32 { b.data.iter().fold(0.0, |m, x| if *x > m { *x } else { m }) }
impl<P, C> Buffer<P, C> where P: Pixel, C: std::ops::Deref<Target = [P::Part]> { pub fn first(&self) -> Option<P::Part> { self.data.first().copied() } }
impl<P, C> Buffer<P, C> where P: Pixel { fn size(width: u32) -> usize { width as usize % 1000 * P::PARTS as usize } pub fn needs(&self) -> usize { Self::size(self.width) + 1 } }
""",
    "dynamic.rs": r"""use crate::buffer::{Buffer, Grey16Image, Grey32FImage, GreyImage, Rgb32FImage};
#[derive(Debug, PartialEq)]
#[non_exhaustive]
pub enum Dynamic { L8(GreyImage), L16(Grey16Image), F(Rgb32FImage), G(Grey32FImage) }
macro_rules! dynamic_map { ($dynimage: expr, $image: pat => $action: expr) => ({ use Dynamic::*; match $dynimage { L8($image) => L8($action), L16($image) => L16($action), F($image) => F($action), G($image) => G($action) } }); ($dynimage: expr, $image:pat_param, $action: expr) => ( match $dynimage { Dynamic::L8($image) => $action, Dynamic::L16($image) => $action, Dynamic::F($image) => $action, Dynamic::G($image) => $action } ); }
impl Clone for Dynamic { fn clone(&self) -> Self { dynamic_map!(*self, ref p => p.clone()) } }
impl Dynamic {
    pub fn new_grey(w: u32, h: u32) -> Dynamic { Dynamic::L8(Buffer::new(w, h)) }
    pub fn new_rgb(w: u32, h: u32) -> Dynamic { Dynamic::F(Buffer::new(w, h)) }
    pub fn new_16(w: u32) -> Dynamic { Dynamic::L16(Buffer::new(w, 2)) }
    pub fn needs(&self) -> usize { dynamic_map!(*self, ref p, { p.needs() }) }
    pub fn width(&self) -> u32 { dynamic_map!(*self, ref p, { p.width() }) }
    pub fn as_grey(&self) -> Option<&GreyImage> { match *self { Dynamic::L8(ref p) => Some(p), _ => None } }
}
""",
}

# A type whose fields have the types that a trait gives its argument.
ZONES = {
    "lib.rs": r"""pub mod zone; pub mod time;
""",
    "zone.rs": r"""use crate::time::{Found, Moment};
pub trait Shift: Sized + Clone { fn seconds(&self) -> i32; fn fixed(&self) -> Fixed { Fixed { east: self.seconds() } } }
pub trait Zone: Sized + Clone { type Shift: Shift; fn at(&self, local: i64) -> Self::Shift; fn from_shift(s: &Self::Shift) -> Self; fn shifts(&self, n: i64) -> Found<Self::Shift>; fn on_day(&self, n: i64) -> Found<Moment<Self>> { self.shifts(n).turned(|s| { Moment::new(n / 2, s) }) } fn at_local(&self, n: i64) -> Found<Moment<Self>> { if n > 0 { Found::One(Moment::new(n, self.at(n))) } else { Found::Nothing } } }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Fixed { pub east: i32 }
impl Shift for Fixed { fn seconds(&self) -> i32 { self.east } }
impl Zone for Fixed { type Shift = Fixed; fn at(&self, _local: i64) -> Fixed { *self } fn from_shift(s: &Fixed) -> Fixed { *s } fn shifts(&self, _: i64) -> Found<Fixed> { Found::One(*self) } }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Local;
impl Zone for Local { type Shift = Fixed; fn at(&self, local: i64) -> Fixed { Fixed { east: (local % 9) as i32 } } fn from_shift(_: &Fixed) -> Local { Local } fn shifts(&self, n: i64) -> Found<Fixed> { Found::One(self.at(n)) } }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Utc;
impl Shift for Utc { fn seconds(&self) -> i32 { 0 } }
impl Zone for Utc { type Shift = Utc; fn at(&self, _: i64) -> Utc { Utc } fn from_shift(_: &Utc) -> Utc { Utc } fn shifts(&self, n: i64) -> Found<Utc> { if n > 0 { Found::One(Utc) } else { Found::Nothing } } }
""",
    "time.rs": r"""use crate::zone::{Fixed, Shift, Utc, Zone};
#[derive(Clone, Debug)]
pub struct Moment<Z: Zone> { seconds: i64, shift: Z::Shift }
impl<Z: Zone> Moment<Z> {
    pub fn new(seconds: i64, shift: Z::Shift) -> Moment<Z> { Moment { seconds, shift } }
    pub fn shift(&self) -> &Z::Shift { &self.shift }
    pub fn local(&self) -> i64 { self.seconds.wrapping_add(self.shift.seconds() as i64) }
    pub fn earlier(&self, other: &Moment<Z>) -> bool { self.seconds < other.seconds }
    pub fn zone(&self) -> Z { Z::from_shift(&self.shift) }
}
impl Moment<Utc> { pub fn day(&self) -> i64 { self.seconds / 86400 } }
impl From<Moment<Utc>> for Moment<Fixed> { fn from(m: Moment<Utc>) -> Self { Moment { seconds: m.seconds, shift: Fixed { east: 0 } } } }
pub fn hours(m: &Moment<Fixed>) -> i64 { m.local() / 3600 }
pub fn since(m: &Moment<Utc>, n: i64) -> i64 { m.day().wrapping_sub(n) }
pub enum Found<T> { One(T), Two { first: T, last: T }, Nothing }
pub type Answer<T> = Found<T>;
impl<T> Answer<T> { pub fn single(self) -> Option<T> { match self { Answer::One(x) => Some(x), Answer::Two { .. } => None, Answer::Nothing => None } } }
pub fn two(a: u8, b: u8) -> Found<u8> { if a > b { Answer::Two { first: b, last: a } } else if a == b { Found::Nothing } else { Answer::One(a) } }
fn changed<Z: Zone, F>(m: &Moment<Z>, mut f: F) -> Option<Moment<Z>> where F: FnMut(Moment<Z>) -> Option<Moment<Z>> { f(m.clone()).filter(|x| x.seconds != 3) }
impl<Z: Zone> Moment<Z> { pub fn with_minute(&self, n: u8) -> Option<Moment<Z>> { changed(self, |x| if n < 60 { Some(Moment { seconds: x.seconds / 3600 + n as i64, shift: x.shift }) } else { None }) } }
fn clocked<F: Fn(Utc) -> i64>(f: F) -> i64 { std::time::Instant::now().elapsed().as_secs() as i64 + f(Utc) }
pub fn late(n: i64) -> i64 { clocked(|_| n) }
fn over<Z: Zone, F: Fn(i64) -> Option<i64>>(m: &Moment<Z>, f: F) -> Option<i64> { if m.seconds == 9 { return None } let a = f(m.seconds)?; f(a.wrapping_mul(3)) }
fn passed<Z: Zone, G: Fn(i64) -> Option<i64>>(m: &Moment<Z>, g: G) -> i64 { over(m, g).unwrap_or(-1) }
impl<Z: Zone> Moment<Z> {
    pub fn plainly(&self, k: i64) -> Option<i64> { over(self, |x| if x > k { None } else { Some(x / 2) }) }
    pub fn onward(&self, k: i64) -> i64 { let by = k / 2; passed(self, |x| x.checked_sub(by)) }
}
pub struct Days<Z: Zone> { at: Moment<Z>, left: u8 }
impl<Z: Zone> Iterator for Days<Z> { type Item = i64; fn next(&mut self) -> Option<Self::Item> { if self.left == 0 { return None } self.left -= 1; self.at.seconds = self.at.seconds.wrapping_add(86400); Some(self.at.seconds) } }
impl<Z: Zone> DoubleEndedIterator for Days<Z> { fn next_back(&mut self) -> Option<Self::Item> { if self.left == 0 { return None } self.left -= 1; let n: Self::Item = self.at.seconds.wrapping_add(86400 * self.left as i64); Some(n) } }
fn mapped<Z: Zone, F: Fn(i64) -> i64>(m: &Moment<Z>, f: F) -> Option<Moment<Z>> { let to = f(m.seconds); let found: Answer<Moment<Z>> = if to > 5 { Answer::One(Moment { seconds: to, shift: m.shift.clone() }) } else { Answer::Nothing }; found.single() }
impl<Z: Zone> Moment<Z> { pub fn halved(&self) -> Option<Moment<Z>> { mapped(self, |x| x / 2) } }
impl<Z: Zone> Moment<Z> {
    pub fn place(&self) -> Z { Zone::from_shift(&self.shift) }
    pub fn moved(&self, n: i64) -> Option<Moment<Z>> { changed(self, |x| self.place().at_local(n).single().filter(|y| y.earlier(&x))) }
    pub fn clock(&self) -> Clock { Clock { s: 5 } + self.shift.fixed() }
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Clock { pub s: u32 }
impl std::ops::Add<u32> for Clock { type Output = Clock; fn add(self, by: u32) -> Clock { Clock { s: self.s.wrapping_add(by) % 86400 } } }
impl std::ops::Add<Fixed> for Clock { type Output = Clock; fn add(self, by: Fixed) -> Clock { Clock { s: (self.s as i64 + by.east as i64).rem_euclid(86400) as u32 } } }
impl<Z: Zone> Moment<Z> { pub fn found(&self, n: i64) -> Found<Moment<Z>> { self.place().at_local(n) } }
pub fn firsts(f: Found<Moment<Utc>>) -> Option<Moment<Utc>> { f.single() }
impl<T> Answer<T> {
    pub fn turned<U, F: FnMut(T) -> U>(self, mut f: F) -> Answer<U> { match self { Answer::Nothing => Answer::Nothing, Answer::One(x) => Answer::One(f(x)), Answer::Two { first, last } => Answer::Two { first: f(first), last: f(last) } } }
}
pub fn later(c: &Clock, n: u32) -> Clock { *c + n + Fixed { east: 7 } }
fn numbers(n: i64) -> Answer<i64> { if n % 3 == 0 { Answer::Nothing } else if n % 3 == 1 { Answer::One(n) } else { Answer::Two { first: n, last: n / 2 } } }
pub fn moments(n: i64) -> Answer<Moment<Utc>> { numbers(n).turned(|x| Moment { seconds: x / 5, shift: Utc }) }
pub fn alone(n: i64) -> Option<Moment<Utc>> { let all: Answer<Moment<Utc>> = numbers(n).turned(|x| Moment { seconds: x / 7, shift: Utc }); all.single() }
impl<Z: Zone> Moment<Z> {
    pub fn day_of(&self, n: i64) -> Option<Moment<Z>> { self.place().on_day(n).single() }
    pub fn with_day(&self, n: i64) -> Option<Moment<Z>> { turned_to(self, |s| s.checked_add(n)) }
}
fn turned_to<Z: Zone, F>(m: &Moment<Z>, mut f: F) -> Option<Moment<Z>> where F: FnMut(i64) -> Option<i64> { f(m.seconds).and_then(|n| m.place().on_day(n).single()) }
pub fn made(n: i64) -> Moment<Utc> { Moment::new(n / 9, Utc) }
""",
}

# Helpers that give a Result, for other types than their own, or that take a function.
RESULTS = r"""#[derive(Clone, Debug, PartialEq)]
pub enum Fault { Range, Clash }
pub type Outcome<T> = Result<T, Fault>;
#[derive(Clone, Debug)]
pub struct Parsed { pub year: Option<i32>, pub hour: Option<u32> }
fn set<T: PartialEq>(old: &mut Option<T>, new: T) -> Outcome<()> { match old { Some(old) if *old != new => Err(Fault::Clash), _ => { *old = Some(new); Ok(()) } } }
fn checked<F: Fn(i64) -> Option<i64>>(n: i64, f: F) -> Outcome<i64> { match f(n) { Some(x) if x > 3 => Ok(x), Some(_) => Err(Fault::Range), None => Err(Fault::Clash) } }
impl Parsed {
    pub fn set_year(&mut self, value: i64) -> Outcome<()> { set(&mut self.year, i32::try_from(value).map_err(|_| Fault::Range)?) }
    pub fn set_hour(&mut self, value: i64) -> Outcome<()> { if !(0..=23).contains(&value) { return Err(Fault::Range) } set(&mut self.hour, value as u32) }
}
pub fn halved(n: i64) -> Outcome<i64> { checked(n, |x| if x % 2 == 0 { Some(x / 2) } else { None }) }
pub fn nothing(n: i64) -> Outcome<()> { checked(n, |x| Some(x)).map(|_| ()) }
"""

# What is handed over has the name of the file that its type is from.
CLASH = {
    "lib.rs": r"""pub mod value;
""",
    "value.rs": r"""#[derive(Clone, Debug, PartialEq)]
pub enum Value { Null, Bool(bool), Number(i64), Text(String) }
impl Value {
    pub fn as_i64(&self) -> Option<i64> { match self { Value::Number(n) => Some(*n), _ => None } }
    pub fn as_str(&self) -> Option<&str> { match self { Value::Text(s) => Some(s), _ => None } }
    pub fn as_bool(&self) -> Option<bool> { match *self { Value::Bool(b) => Some(b), _ => None } }
}
pub mod parts;
""",
    "value/parts.rs": r"""use crate::value::Value;
pub fn eq_i64(value: &Value, other: i64) -> bool { value.as_i64() == Some(other) }
pub fn eq_bool(value: &Value, other: bool) -> bool { value.as_bool() == Some(other) }
pub fn half(value: &Value) -> Value { let n = value.as_i64().unwrap_or(4); Value::Number(n / 2) }
pub fn local(n: i64) -> Option<i64> { let value = Value::Number(n / 3); value.as_i64() }
pub fn add(value: &mut Value, n: i64) { let m = value.as_i64().unwrap_or(1); *value = Value::Number(m ^ n) }
""",
}

# Traits that only generic types have, and an error that holds something without an equal in Blood.
VIEWS = r"""use std::marker::PhantomData;
use std::ops::Deref;
pub trait Small: Copy + PartialOrd { const NONE: Self; }
impl Small for u8 { const NONE: u8 = 0; }
impl Small for u16 { const NONE: u16 = 0; }
pub trait Dot: Copy { type Part: Small; const PARTS: u8; fn first(&self) -> Self::Part; fn of(x: Self::Part) -> Self; }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Grey<T>(pub [T; 1]);
impl<T: Small> Dot for Grey<T> { type Part = T; const PARTS: u8 = 1; fn first(&self) -> T { self.0[0] } fn of(x: T) -> Self { Grey([x]) } }
#[derive(Clone, Debug, PartialEq)]
pub struct Sheet<D: Dot, C> { wide: u32, kind: PhantomData<D>, data: C }
pub trait View { type Dot: Dot; fn wide(&self) -> u32; fn at(&self, x: u32) -> Self::Dot; fn seen(&self) -> Option<Seen<'_, Self::Dot>>; fn odd(&self) -> u32 { elsewhere::odd(self.wide()) } }
pub struct Many<L> { pub list: L }
type Seen<'s, D> = Many<&'s [<D as Dot>::Part]>;
impl<D: Dot, C> View for Sheet<D, C> where C: Deref<Target = [D::Part]> { type Dot = D; fn wide(&self) -> u32 { self.wide % 5 } fn at(&self, x: u32) -> D { D::of(self.data[x as usize]) } fn seen(&self) -> Option<Seen<'_, D>> { if self.wide > 3 { Some(Many { list: &self.data[..] }) } else { None } } fn odd(&self) -> u32 { elsewhere::even(self.wide) } }
pub enum Any { One(Sheet<Grey<u8>, Vec<u8>>), Two(Sheet<Grey<u16>, Vec<u16>>) }
impl View for Any { type Dot = Grey<u8>; fn wide(&self) -> u32 { match self { Any::One(x) => x.wide, Any::Two(x) => x.wide } } fn at(&self, _: u32) -> Grey<u8> { Grey([7]) } fn seen(&self) -> Option<Seen<'_, Grey<u8>>> { None } }
type Part<I> = <<I as View>::Dot as Dot>::Part;
pub enum Fault { Wide(Why) }
pub struct Why { small: bool, inner: Option<Box<dyn std::error::Error + Send + Sync>> }
impl Why { pub fn new(small: bool) -> Why { Why { small, inner: None } } }
pub fn turned<I: View>(x: &I) -> Result<Sheet<I::Dot, Vec<Part<I>>>, Fault> {
    if x.wide() == 0 { return Err(Fault::Wide(Why::new(true))) }
    let mut data = vec![];
    for k in 0..x.wide() { data.push(x.at(x.wide() - 1 - k).first()) }
    Ok(Sheet { wide: x.wide(), kind: PhantomData, data })
}
impl Why { pub fn small(self) -> bool { self.small } }
pub fn why(w: &Why) -> bool { w.inner.is_none() }
pub fn asks(small: bool) -> bool { let w = Why::new(small); why(&w) && w.small }
pub fn least<D: Dot>(a: D, b: D) -> D { if a.first() < b.first() { a } else { b } }
pub fn wider<I: View, J: View>(a: &I, b: &J) -> bool { a.wide() > b.wide() }
"""

# Traits whose methods change what they are handed, whole powers and normal floats, and parts of a list in turn.
SMALL = r"""pub trait Flip { fn flip(&mut self); fn mix(&mut self, other: &Self); }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Two<T>(pub [T; 2]);
impl Flip for Two<u8> { fn flip(&mut self) { let x = self.0; *self = Two([255 - x[1], x[0]]) } fn mix(&mut self, other: &Two<u8>) { if other.0[1] == 0 { return } self.0[0] ^= other.0[0] } }
impl Two<u8> { pub fn turn(&mut self) { Flip::flip(self) } pub fn blend(&mut self, by: &Two<u8>) { Flip::mix(self, by) } }
pub fn cube(x: f32, n: i32) -> f32 { x.powi(3) + (x / 8.0).powi(n % 40) }
pub fn square(x: f32) -> f32 { x.powi(2) - x.powi(-3) }
pub fn normal(x: f32, y: f64) -> (bool, bool) { ((x / 1e38).is_normal(), (y / 1e300 / 1e8).is_normal()) }
pub fn thirds(xs: &mut [u8]) { for p in xs.as_chunks_mut::<3>().0 { p.swap(0, 2); p[1] /= 2 } }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct One<T>(pub [T; 1]);
impl Flip for One<u8> { fn flip(&mut self) { self.0[0] = 255 - self.0[0] } fn mix(&mut self, other: &One<u8>) { self.0[0] /= 2; self.0[0] += other.0[0] / 2 } }
impl One<u8> { pub fn flip(&mut self) { Flip::flip(self); self.0[0] /= 3 } pub fn mix(&mut self, other: &One<u8>) { Flip::mix(self, other) } }
pub trait Dated { fn year(&self) -> i32; }
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Day { n: i32 }
impl Dated for Day { fn year(&self) -> i32 { self.year() } }
impl Day { pub const fn year(&self) -> i32 { self.n / 365 } }
pub fn after(d: &Day) -> i32 { d.year() / 2 + 1 }
"""

CRASH = r"""pub trait Strange { fn strange(&self) -> i64; }
#[derive(Clone, Debug)]
pub enum Way { Left, Right(i64) }
impl Strange for Way { fn strange(&self) -> i64 { 1 } }
impl<const N: usize> From<[u8; N]> for Way { fn from(x: [u8; N]) -> Way { Way::Right(N as i64 + x[0] as i64) } }
pub fn left(w: &Way) -> bool { matches!(w, Way::Left) }
pub fn far(w: &Way) -> i64 { match w { Way::Left => -1, Way::Right(n) => n / 2 } }
pub fn turned(w: Way) -> Way { match w { Way::Left => Way::Right(0), Way::Right(n) => if n > 3 { Way::Left } else { Way::Right(n) } } }
pub fn plain(n: i64) -> i64 { n / 3 }
"""

# A compiler that crashes on one implementation, and says where or not.
CRASHING = """#!/bin/sh
for a in "$@"; do case "$a" in *original.rs)
    n=$(grep -n "impl Strange for Way" "$a" | head -1 | cut -d: -f1)
    if [ -n "$n" ]; then
        echo crash >> "$CRASHES"
        [ -z "$SAYS" ] || printf 'query stack during panic:\\n#0 [x] checking that `m0::<impl at %s:%s:1: %s:9>` is well-formed\\n' "$a" "$n" "$n" >&2
        exit 101
    fi;;
esac; done
exec RUSTC "$@"
"""

# Traits whose types only the methods know, and one that is implemented for a reference that can change.
FROMS = r"""#[derive(Clone, Debug, PartialEq)]
pub enum Value { Null, Number(i64), List(Vec<Value>) }
impl From<i64> for Value { fn from(n: i64) -> Self { Value::Number(n / 2) } }
impl<T: Into<Value>> From<Vec<T>> for Value { fn from(all: Vec<T>) -> Self { Value::List(all.into_iter().map(Into::into).collect()) } }
impl<T> From<Option<T>> for Value where T: Into<Value> { fn from(x: Option<T>) -> Self { match x { None => Value::Null, Some(x) => x.into() } } }
pub trait Turned<S> { fn turned(&self, by: S) -> i64; }
#[derive(Clone, Debug)]
pub enum Way { Left, Right(i64) }
impl<S: Into<i64> + Copy> Turned<S> for Way { fn turned(&self, by: S) -> i64 { match self { Way::Left => by.into(), Way::Right(n) => n ^ by.into() } } }
pub fn depth(v: &Value) -> usize { match v { Value::List(all) => 1 + all.iter().map(depth).max().unwrap_or(0), _ => 0 } }
pub trait Prints { type Done; fn number(self, n: u8) -> Result<Self::Done, String>; fn pair(self, a: u8, b: u8) -> Result<Self::Done, String>; }
#[derive(Debug)]
pub struct Page<W> { to: W, lines: u32 }
impl<'a, W: std::io::Write> Prints for &'a mut Page<W> {
    type Done = ();
    fn number(self, n: u8) -> Result<(), String> { if n > 200 { return Err("large".into()) } self.lines = self.lines.wrapping_add(1); Ok(()) }
    fn pair(mut self, a: u8, b: u8) -> Result<(), String> { self.lines /= 2; if a > b { self.lines += 1 } Ok(()) }
}
pub struct Twos<I: Iterator> { items: I, last: Option<I::Item> }
impl<I, A> Iterator for Twos<I> where I: Iterator<Item = A>, A: Clone {
    type Item = (A, A);
    fn next(&mut self) -> Option<(A, A)> { let b = self.items.next()?; let a = self.last.replace(b.clone())?; Some((a, b)) }
    fn count(self) -> usize { self.items.count() / 2 }
}
"""

# Down a tree of maps, where each node is made when it is missing.
WALKS = r"""use std::collections::{BTreeMap, HashMap};
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Node { pub below: HashMap<char, Node>, pub ends: bool, pub seen: u32 }
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Words { pub root: Node, pub count: usize }
impl Words {
    pub fn insert(&mut self, word: &str) -> bool {
        let mut node = &mut self.root;
        for c in word.chars() {
            node.seen = node.seen.wrapping_add(1);
            node = node.below.entry(c).or_default();
        }
        let new = !node.ends;
        node.ends = true;
        if new { self.count = self.count.wrapping_add(1) }
        new
    }
    pub fn last(&mut self, word: &str) -> u32 {
        let mut node = &mut self.root;
        for c in word.chars() { node = node.below.entry(c).or_insert_with(Node::default); }
        node.seen /= 2;
        node.seen
    }
}
#[derive(Debug)]
pub struct Tree(BTreeMap<u8, Box<Tree>>);
impl Tree {
    pub fn new() -> Self { Tree(BTreeMap::new()) }
    pub fn add(&mut self, keys: &[u8]) {
        let mut at = self;
        for k in keys.iter().take(5) { at = at.0.entry(*k % 4).or_insert_with(|| Box::new(Tree::new())); }
        at.0.insert(9, Box::new(Tree::new()));
    }
}
impl Tree { pub fn plain(&mut self, keys: &[u8]) { let mut at = self; for k in keys { at = at.0.entry(*k % 3).or_default(); } at.0.clear(); } }
impl Default for Tree { fn default() -> Self { let mut t = Tree::new(); t.0.insert(7, Box::new(Tree::new())); t } }
pub fn stops(w: &mut Words, word: &str) -> bool {
    let mut node = &mut w.root;
    for c in word.chars() { if c == 'x' { return false } node = node.below.entry(c).or_default(); }
    node.ends = true;
    true
}
"""

# A trait that asks for what is in another crate, and what is written to under names from other files.
INKS = {
    "lib.rs": r"""pub mod kinds; pub mod inks; pub mod io; pub mod notes; pub mod marks;
""",
    "kinds.rs": r"""use elsewhere::{Bounded, Num};
pub trait Part: Copy + Num + Bounded + PartialOrd<Self> + Wide { const MOST: Self; }
impl Part for u8 { const MOST: u8 = 255; }
impl Part for f32 { const MOST: f32 = 1.0; }
pub trait Wide: Sized {
    type More: Copy + Num;
    fn more(self) -> Self::More;
    fn half(self) -> Self { use elsewhere::Cast; Cast::from(self.more()).unwrap() }
}
impl Wide for u8 { type More = u32; fn more(self) -> u32 { elsewhere::cast(self) } }
impl Wide for f32 { type More = f64; fn more(self) -> f64 { self as f64 } }
pub trait Ink { type Part: Part; const PARTS: u8; }
pub fn doubled(x: f32) -> f64 { x.more() + x.more() }
""",
    "inks.rs": r"""use std::marker::PhantomData;
use crate::kinds::{Ink, Part};
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Grey<T>(pub [T; 1]);
impl<T: Part> Ink for Grey<T> { type Part = T; const PARTS: u8 = 1; }
impl<T: Part> Grey<T> { pub fn brighter(&self, other: &Grey<T>) -> bool { self.0[0] > other.0[0] } }
#[derive(Clone, Debug, PartialEq)]
pub struct Sheet<P: Ink, C> { wide: u32, kind: PhantomData<P>, data: C }
impl<P: Ink, C> Sheet<P, C> { pub fn wide(&self) -> u32 { self.wide / P::PARTS as u32 } }
pub type GreySheet = Sheet<Grey<u8>, Vec<u8>>;
pub fn full(s: &GreySheet) -> bool { s.wide() > 3 && s.data.iter().all(|x| *x == <u8 as Part>::MOST) }
pub trait Mixed { fn dark(&self) -> bool; fn mixed(&self) -> Self; }
impl Mixed for Grey<u8> {
    fn dark(&self) -> bool { self.0[0] < 9 }
    fn mixed(&self) -> Self { Grey([elsewhere::zero()]) }
}
pub fn darkest(a: &Grey<u8>, b: &Grey<u8>) -> bool { a.dark() && b.dark() }
#[derive(Clone, Debug)]
pub struct Tone { pub v: u8 }
impl PartialEq for Tone { fn eq(&self, other: &Tone) -> bool { elsewhere::same(self.v, other.v) } }
pub fn alike(a: Tone, b: Tone) -> bool { a == b }
pub fn rarely(a: Tone, b: Tone) -> u8 { if a.v > 250 && a == b { 1 } else { b.v / 2 } }
struct Held { tone: Tone, on: bool }
impl Drop for Held { fn drop(&mut self) { if self.on && self.tone == (Tone { v: 1 }) { self.tone.v = 2 } } }
fn at(all: &[u8], n: u8) -> u8 { all[n as usize] }
pub fn unwound(n: u8) -> u8 { let mut h = Held { tone: Tone { v: n }, on: n > 240 }; let x = at(&[7; 241], n); h.on = false; x / 2 + n / 4 }
""",
    "io.rs": r"""use std::io as imp;
pub use self::imp::{Result, Write};
""",
    "notes.rs": r"""use crate::io;
pub struct Notes<W> { to: W, many: usize }
impl<W> Notes<W> where W: io::Write {
    pub fn new(to: W) -> Self { Notes { to, many: 0 } }
    pub fn many(&self) -> usize { self.many + 1 }
}
""",
    "marks.rs": r"""use std::io::Write;
pub struct Marks<W: Write> { to: W, last: u8 }
impl<W: Write> Marks<W> { pub fn new(to: W, last: u8) -> Marks<W> { Marks { to, last } } }
""",
}


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


@unittest.skipUnless(shutil.which("cargo"), "needs cargo")
class DraftRust(unittest.TestCase):
    def draft(self, name, source, *options, tolerance=0):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / f"{name}.rs").write_text(source)
        port = root / "port"
        done = run("prime", root / f"{name}.rs", port)
        self.assertEqual(done.returncode, 0, done.stderr)
        if tolerance:
            config = json.loads((port / "paint.json").read_text())
            (port / "paint.json").write_text(json.dumps({**config, "tolerance": tolerance}))
        done = run("draft", port, *options)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return port, done.stdout

    def test_what_rust_does_is_kept(self):
        port, out = self.draft("fine", FINE, "--seed", 5)
        names = re.findall(r"^pub fn (\w+)", FINE, re.M)
        for name in names:
            with self.subTest(name):
                self.assertRegex(out, rf"█ fine\.{name} +drafted, \d+ inputs")
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_changed_arguments_are_given_back(self):
        port, out = self.draft("changing", CHANGING, "--seed", 5)
        names = re.findall(r"^ *(?:pub )?fn (\w+)", CHANGING, re.M)
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        # What it is handed is changed in place, so a call that changes one more item doesn't copy the rest.
        self.assertRegex((port / "src/changing.blood").read_text(), r"walk_in_place\(n, [^,]+, k, mut cur, mut all\)\?")

    def all_of(self, name, source):
        """Every function of a source is drafted and matches, also with another seed."""
        port, out = self.draft(name, source, "--seed", 5)
        names = re.findall(r"\bfn (\w+)[(<]", source)
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted and matching", out, "\n".join(l for l in out.splitlines() if "█" not in l))
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return port

    def test_more_types(self):
        port = self.all_of("more", MORE)
        self.assertIn("pub fn told", (port / "src/more.blood").read_text())

    def test_integers_of_128_bits(self):
        port = self.all_of("broad", BROAD)
        # A wrong digit in a long number is found.
        path = port / "src/broad.blood"
        path.write_text(path.read_text().replace(".wrapping_mul(wide.U128.of(3))", ".wrapping_mul(wide.U128.of(5))"))
        self.assertRegex(run("check", port, "--seed", 6).stdout, r"broad\.adds +differs")

    def test_types_that_contain_themselves(self):
        port = self.all_of("rounds", ROUNDS)
        self.assertIn("left: Option<Box<rounds.Node>>", (port / "src/paint.blood").read_text())

    def test_heaps_searches_and_functions_in_values(self):
        port = self.all_of("heaps", HEAPS)
        # A heap that prefers the greatest instead of the least is told apart by what its function gives.
        path = port / "src/heaps.blood"
        text = path.read_text()
        self.assertIn("{ a, b => a < b }", text)
        path.write_text(text.replace("{ a, b => a < b }", "{ a, b => a > b }"))
        self.assertRegex(run("check", port, "--seed", 6).stdout, r"heaps\.Heap_least +differs")

    def test_small_inputs_for_what_grows_fast(self):
        _, out = self.draft("grow", "pub fn moves(n: u32) -> u64 { if n == 0 { 0 } else { moves(n - 1) + 1 + moves(n - 1) } }\npub fn unit(s: &str) -> Option<u32> { match s { \"furlong\" => Some(220), \"chain\" => Some(22), _ => None } }\n", "--timeout", 5)
        self.assertRegex(out, r"█ grow\.moves +drafted, .*with small numbers and short lists")
        # The words that it looks for are in its own text.
        self.assertRegex(out, r"█ grow\.unit +drafted, \d+ inputs, 3 distinct")

    def test_structs_and_methods(self):
        port, out = self.draft("shapes", SHAPES, "--seed", 5)
        self.assertRegex(out, r"(\d+) of \1 unwritten functions drafted")
        self.assertNotIn("░", out)
        self.assertNotIn("gone", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_enums_with_values(self):
        port, out = self.draft("unions", UNIONS, "--seed", 5)
        names = re.findall(r"^ *pub fn (\w+)", UNIONS, re.M)
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted and matching", out)
        self.assertIn("pub enum unions.Shape {\n    Circle { f0: f64 },\n    Rect { w: f64, h: f64 },", (port / "src/paint.blood").read_text())
        # A domain can list whole values, or narrow the fields of one variant.
        config = json.loads((port / "paint.json").read_text())
        whole = [{"Circle": {"f0": n / 2}} for n in range(20)]
        domains = {"unions.area": {"s": {"values": whole}}, "unions.wide": {"s": {"fields": {"Rect": {"fields": {"w": {"range": [0, 1]}}}}}}}
        (port / "paint.json").write_text(json.dumps({**config, "domains": domains}))
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertRegex(done.stdout, r"unions\.area +painted +20 inputs, 20 distinct")
        # A port that gives another variant, or another value in the same one, is found out.
        path = port / "src/unions.blood"
        text = path.read_text()
        for right, wrong in [("unions.Turn.Right { f0: n }", "unions.Turn.Left { f0: n }"), ("unions.Turn.Right { f0: n }", "unions.Turn.Right { f0: 7 }")]:
            self.assertIn(right, text)
            path.write_text(text.replace(right, wrong, 1))
            self.assertRegex(run("check", port, "--seed", 6).stdout, r"unions\.\w+ +differs")

    def test_a_clone_that_changes_the_value(self):
        source = """
#[derive(Debug, PartialEq)]
pub struct Odd { pub n: i64, pub copies: i64 }
impl Clone for Odd { fn clone(&self) -> Self { Odd { n: self.n, copies: self.copies.wrapping_add(1) } } }
pub enum Hand { A(i64), B }
impl Clone for Hand { fn clone(&self) -> Self { Hand::B } }
pub fn same(t: Odd) -> i64 { t.copies }
pub fn twice(t: &Odd) -> Odd { t.clone() }
pub fn hand(t: Hand) -> i64 { match t { Hand::A(n) => n, _ => 0 } }
"""
        _, out = self.draft("odd", source, "--seed", 5)
        # The originals get what is asked, and a copy that isn't one is found out.
        self.assertRegex(out, r"█ odd\.same +drafted")
        self.assertRegex(out, r"█ odd\.hand +drafted")
        self.assertRegex(out, r"░ odd\.twice +translated, but it differs")

    def test_files_that_use_each_other(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in CRATE.items():
                path = pathlib.Path(d, "crate", name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            port = pathlib.Path(d, "port")
            self.assertIn("Wrote 11 stubs", run("prime", pathlib.Path(d, "crate"), port).stdout)
            self.assertIn("11 of 11 unwritten functions drafted", run("draft", port, "--seed", 5).stdout)
            self.assertIn("geo_shape.rect_grow_in_place(mut r, n)?", (port / "src/area.blood").read_text())

    def test_what_can_fail_stays(self):
        port = self.all_of("drops", DROPS)
        done = run("check", port, "--all", "--seed", 101, "--cases", 300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_unsafe_code_that_leaves_out_a_check(self):
        self.all_of("unsafes", UNSAFE)

    def test_traits_of_the_project_on_numbers(self):
        port, out = self.draft("traits", TRAITS, "--seed", 5)
        self.assertIn("7 of 7 unwritten functions drafted and matching", out)
        self.assertIn("/// Part of larger32.\nfn larger32_larger_f32(x: f32, y: f32) -> f32", (port / "src/traits.blood").read_text())
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_generic_types_for_more_than_one_type(self):
        port, out = self.draft("pairs", PAIRS, "--seed", 5)
        self.assertIn("9 of 9 unwritten functions drafted and matching", out)
        self.assertIn("struct Half32ToldF32 {\n    val: f32\n    flags: pairs.Flags\n}", (port / "src/pairs.blood").read_text())

    def test_types_that_contain_each_other_and_types_without_fields(self):
        self.all_of("units", UNITS)

    def test_other_names_of_types_and_traits_of_types(self):
        _, out = self.draft("names", ALIASES, "--seed", 5)
        self.assertIn("9 of 9 unwritten functions drafted and matching", out)

    def test_a_generic_type_with_many_arguments(self):
        _, out = self.draft("pictures", PICTURES, "--seed", 5)
        self.assertIn("11 of 11 unwritten functions drafted and matching", out)

    def test_bytes_that_are_written_to_and_borrowed_keys(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "writes.rs")
            path.write_text(WRITES)
            self.assertIn("writes.digits: depends on the crate itoa", run("scan", path).stdout)
        _, out = self.draft("writes", WRITES, "--seed", 5)
        self.assertIn("4 of 4 unwritten functions drafted and matching", out)

    def test_a_file_that_only_passes_on_the_standard_library(self):
        with tempfile.TemporaryDirectory() as d:
            crate = pathlib.Path(d, "crate")
            crate.mkdir()
            (crate / "io.rs").write_text("use std::io as imp;\npub use self::imp::{Error, ErrorKind};\npub use std::io::Write;\n")
            (crate / "lib.rs").write_text("pub mod io;\npub mod told;\n")
            (crate / "told.rs").write_text("""use crate::io;
use crate::io::Write;
pub enum Fault { Io(io::Error), Bad(i64) }
pub fn half(n: i64) -> Result<i64, Fault> { if n % 2 == 1 { return Err(Fault::Bad(n)) } Ok(n / 2) }
pub fn put(n: u8) -> usize { let mut v: Vec<u8> = Vec::new(); let _ = v.write_all(&[n, n]); v.len() + n as usize }
""")
            port = pathlib.Path(d, "port")
            self.assertIn("Wrote 2 stubs", run("prime", crate, port).stdout)

    def test_more_methods_of_maps_and_the_result_of_io(self):
        # Table_empty always gives the same.
        _, out = self.draft("maps", MAPS, "--seed", 5)
        self.assertIn("9 of 10 unwritten functions drafted and matching the original, 1 drafted but not checked", out)

    def test_changes_in_inner_loops_and_calls_in_a_pattern(self):
        self.all_of("order", ORDER)

    def test_some_of_lists_in_lists_and_lists_of_a_size(self):
        self.all_of("flat", FLAT)

    def test_other_names_for_forms_of_a_generic_type(self):
        with tempfile.TemporaryDirectory() as d:
            crate, port = pathlib.Path(d, "crate"), pathlib.Path(d, "port")
            crate.mkdir()
            for name, text in PICS.items():
                (crate / name).write_text(text)
            self.assertIn("Wrote 14 stubs", run("prime", crate, port).stdout)
            self.assertIn("14 of 14 unwritten functions drafted and matching", run("draft", port, "--seed", 5).stdout)

    def test_types_that_only_methods_have(self):
        port, out = self.draft("froms", FROMS, "--seed", 5)
        self.assertIn("6 of 6 unwritten functions drafted and matching", out)
        self.assertIn("pub fn page_number(this: Page, n: u8) -> Page", (port / "src/froms.blood").read_text())

    def test_types_that_a_trait_gives(self):
        with tempfile.TemporaryDirectory() as d:
            crate, port = pathlib.Path(d, "crate"), pathlib.Path(d, "port")
            crate.mkdir()
            for name, text in ZONES.items():
                (crate / name).write_text(text)
            self.assertIn("Wrote 43 stubs", run("prime", crate, port).stdout)
            out = run("draft", port, "--seed", 5).stdout
            self.assertIn("31 of 43 unwritten functions drafted and matching the original, 8 drafted but not checked", out)
            for name in ("with_minute", "moved", "place", "clock"): self.assertRegex(out, rf"█ time\.Moment_{name} |▒ time\.Moment_{name} ")
            # What a helper needs besides its arguments still counts.
            self.assertRegex(run("scan", crate).stdout, r"· time\.late: calls clocked, which can't be painted")

    def test_helpers_that_give_a_result(self):
        _, out = self.draft("results", RESULTS, "--seed", 5)
        self.assertIn("5 of 5 unwritten functions drafted and matching", out)

    def test_arguments_with_the_name_of_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            crate, port = pathlib.Path(d, "crate"), pathlib.Path(d, "port")
            (crate / "value").mkdir(parents=True)
            for name, text in CLASH.items():
                (crate / name).write_text(text)
            self.assertIn("Wrote 8 stubs", run("prime", crate, port).stdout)
            self.assertIn("8 of 8 unwritten functions drafted and matching", run("draft", port, "--seed", 5).stdout)
            # A part is found again by this line when its file is written once more.
            parts = [x for x in (port / "src/value_parts.blood").read_text().split("\n") if x.startswith("/// Part of ")]
            self.assertEqual(len(parts), 4)
            for part in parts: self.assertRegex(part, r"^/// Part of \w+\.$")

    def test_one_function_does_not_stop_the_others(self):
        deep = lambda n: "(" * n + "n" + " ^ 1)" * n
        with tempfile.TemporaryDirectory() as d:
            crate, port = pathlib.Path(d, "crate"), pathlib.Path(d, "port")
            crate.mkdir()
            # Code that is nested too deeply for the compiler's own stack, for ours or for Blood's JSON.
            (crate / "deep.rs").write_text(f"pub fn fine(n: i64) -> i64 {{ n / 3 }}\npub fn some(n: i64) -> i64 {{ {deep(50)} }}\npub fn nested(n: i64) -> i64 {{ {deep(1500)} }}\npub fn sums(n: i64) -> i64 {{ {' ^ '.join(['n'] * 3500)} }}\n")
            # A type with a function that is handed the type.
            (crate / "table.rs").write_text("pub struct Table { pub call: fn(Handle, i64) -> i64, pub n: i64 }\npub struct Handle { pub table: Box<Table>, pub id: i64 }\npub fn of(h: &Handle) -> i64 { h.id + h.table.n }\n")
            # Files that bring in everything of each other.
            for k in range(9):
                (crate / f"part{k}.rs").write_text("".join(f"pub use crate::part{j}::*;\n" for j in range(9) if j != k) + f"pub fn own{k}(n: i64) -> i64 {{ missing{k}::<i64>(); n / {k + 2} }}\n")
            (crate / "lib.rs").write_text("pub mod deep; pub mod table; " + " ".join(f"pub mod part{k};" for k in range(9)))
            out = run("scan", crate).stdout
            self.assertRegex(out, r"· table\.of: argument h has a missing or unsupported type")
            self.assertIn("Wrote 4 stubs", run("prime", crate, port).stdout)
            out = run("draft", port, "--seed", 5).stdout
            self.assertIn("2 of 4 unwritten functions drafted and matching", out)
            self.assertRegex(out, r"░ deep\.nested +can't translate code that is nested this deeply")
            self.assertRegex(out, r"░ deep\.sums +can't translate an expression that goes this deep")

    def test_a_panic_of_the_adapter_is_one_functions_problem(self):
        with tempfile.TemporaryDirectory() as d:
            done = subprocess.run(["cargo", "test", "-q", "--offline", "--manifest-path", str(ROOT / "adapters/rust/Cargo.toml"), "--target-dir", d], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("1 passed", done.stdout)

    def test_traits_that_only_generic_types_have(self):
        port, out = self.draft("views", VIEWS, "--seed", 5)
        self.assertIn("8 of 9 unwritten functions drafted and matching the original, 1 drafted but not checked", out)
        # What reads that part of the error can't be painted, and neither can those that call it.
        self.assertNotIn("asks(", (port / "src/views.blood").read_text())
        self.assertIn("pub fn least(a: GreyU8, b: GreyU8) -> GreyU8", (port / "src/views.blood").read_text())

    def test_traits_that_change_and_powers_of_f32(self):
        port, out = self.draft("small", SMALL, "--seed", 5)
        self.assertIn("12 of 12 unwritten functions drafted and matching", out)
        self.assertIn("12 painted, 0 differ", run("check", port, "--all", "--seed", 6).stdout)

    def test_a_compiler_that_crashes_on_a_copy(self):
        self.assertIn("Wrote 5 stubs", self.primed_with(None)[0])
        for says in ("", "1"):
            with self.subTest(says=says):
                out, crashes = self.primed_with(says)
                self.assertIn("Wrote 5 stubs", out)
                self.assertGreater(crashes, 0)
                if says: self.assertEqual(crashes, 1)

    def primed_with(self, says):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            (root / "crash.rs").write_text(CRASH)
            (root / "bin").mkdir()
            env = dict(os.environ)
            if says is not None:
                (root / "bin/rustc").write_text(CRASHING.replace("RUSTC", shutil.which("rustc")))
                (root / "bin/rustc").chmod(0o755)
                env |= {"PATH": f"{root}/bin:{env['PATH']}", "SAYS": says, "CRASHES": str(root / "crashes")}
            done = subprocess.run([str(ROOT / "paint2blood"), "prime", str(root / "crash.rs"), str(root / "port")], capture_output=True, text=True, env=env)
            crashes = (root / "crashes").read_text().count("crash") if (root / "crashes").exists() else 0
            return done.stdout + done.stderr, crashes

    def test_going_down_a_tree_of_maps(self):
        port, out = self.draft("walks", WALKS, "--seed", 5)
        self.assertIn("6 of 7 unwritten functions drafted and matching", out)
        # It can leave on the way.
        self.assertRegex(out, r"░ walks\.stops +can't translate the value of an entry\(\) here")
        done = run("check", port, "--all", "--seed", 6)
        self.assertIn("6 painted, 0 differ", done.stdout)

    def test_traits_of_other_crates_and_writers(self):
        with tempfile.TemporaryDirectory() as d:
            crate, port = pathlib.Path(d, "crate"), pathlib.Path(d, "port")
            crate.mkdir()
            for name, text in INKS.items():
                (crate / name).write_text(text)
            self.assertIn("Wrote 14 stubs", run("prime", crate, port).stdout)
            out = run("draft", port, "--seed", 5).stdout
            self.assertIn("10 of 14 unwritten functions drafted and matching", out)
            # The process stops there, as it comes to that method during a panic; smaller inputs go without it.
            self.assertRegex(out, r"░ inks\.unwound +translated, but it needs a method that can't be built on its own")
            # One that needs a method that isn't there never counts, not even when most inputs go without it.
            file = port / "src/inks.blood"
            for name, body in {"alike": "a.v == b.v", "rarely": "if a.v > 250 && a.v == b.v { 1 } else { b.v / 2 }"}.items():
                text = re.sub(rf"(pub fn {name}\(.*\{{\n)[^}}]*(\}}[^}}]*)?\n\}}", lambda m: m[1] + f"    {body}\n}}", file.read_text(), count=1)
                self.assertIn(body, text)
                file.write_text(text)
            done = run("check", port, "--seed", 6).stdout
            for name in ("alike", "rarely"):
                self.assertRegex(done, rf"· inks\.{name} +can't be painted +needs a method that can't be built on its own")
            self.assertIn("10 painted, 0 differ", done)

    def test_results_without_fields(self):
        # Two of these always give the same but for how many there are.
        _, out = self.draft("empties", EMPTIES, "--seed", 5)
        self.assertIn("4 of 4 unwritten functions drafted and matching", out)

    def test_what_cannot_be_read_is_named(self):
        port, _ = self.draft("one", "pub fn one(n: i64) -> i64 { n / 2 }\n", "--seed", 5)
        (port / "paint.json").write_text('{\n  "source": "x",\n  "seed": }\n')
        done = run("draft", port)
        self.assertEqual(done.returncode, 1)
        self.assertRegex(done.stderr, r"can't read .*paint\.json, line 3: expected")

    def test_constants_of_f32_and_carries_of_128_bits(self):
        self.all_of("floats", FLOATS)

    def test_fields_that_hold_nothing(self):
        self.all_of("hollow", HOLLOW)

    def test_one_that_cannot_be_built_leaves_the_others(self):
        # The error is at a line of the standard library's macro.
        source = "#[derive(Clone, PartialEq, Show)]\npub struct Seat { pub row: i64 }\npub fn bad(a: Seat) -> i64 { assert_eq!(a, Seat { row: 1 }); a.row }\npub fn good(a: Seat) -> i64 { a.row / 2 }\n"
        _, out = self.draft("seats", source, "--seed", 5)
        self.assertIn("1 of 1 unwritten functions drafted and matching", out)

    def test_files_with_the_same_names(self):
        with tempfile.TemporaryDirectory() as d:
            crate, port = pathlib.Path(d, "crate"), pathlib.Path(d, "port")
            crate.mkdir()
            for name, text in NAMES.items():
                (crate / name).write_text(text)
            self.assertIn("Wrote 14 stubs", run("prime", crate, port).stdout)
            self.assertIn("14 of 14 unwritten functions drafted and matching", run("draft", port, "--seed", 5).stdout)
            text = (port / "src/both.blood").read_text()
            self.assertIn("left.step(n)?.wrapping_add(right.step(n)?).wrapping_add(limit)", text)
            self.assertIn("((limit_left * 1000) + limit_right) + limit", text)

    def test_memory_is_limited(self):
        _, out = self.draft("hungry", "pub fn hungry(n: u32) -> usize { let mut v = vec![0u64]; loop { v.push(n as u64); if v.len() == n as usize { return v.len() } } }\n", "--timeout", 20)
        self.assertRegex(out, "not checked|memory allocation")

    def test_what_is_not_sure_is_refused(self):
        port, out = self.draft("refused", REFUSED)
        for name, why in re.findall(r"^pub fn (\w+)\(.*// (.+)$", REFUSED, re.M):
            with self.subTest(name):
                self.assertRegex(out, rf"░ refused\.{name} +can't translate {re.escape(why)}")
        self.assertEqual((port / "src/refused.blood").read_text().count('kind: "Unpainted"'), 5)

    def test_sines_need_a_tolerance(self):
        _, out = self.draft("wave", "pub fn wave(x: f64) -> f64 { x.sin() + (x * x + 1.0).ln() + x.abs().powf(0.3) }\n", tolerance=1e-9)
        self.assertIn("1 of 1 unwritten functions drafted and matching", out)

    def test_a_port_with_its_own_rust_is_left_alone(self):
        port, _ = self.draft("own", "pub fn next(n: i64) -> i64 { n / 2 }\n")
        (port / "src/rust.blood").write_text("namespace rust\n")
        self.assertIn("rename yours", run("draft", port).stderr)

    def test_an_older_edition(self):
        """Rust 2018 has fewer names in scope."""
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d, "crate")
            (root / "src").mkdir(parents=True)
            (root / "Cargo.toml").write_text('[package]\nname = "old"\nversion = "0.1.0"\nedition = "2018"\n')
            (root / "src/lib.rs").write_text("pub fn half(n: i64) -> i64 { n / 2 }\n")
            self.assertIn("Wrote 1 stubs", run("prime", root, root / "port").stdout)
            self.assertIn("1 of 1 unwritten functions drafted", run("draft", root / "port").stdout)

    def test_example(self):
        with tempfile.TemporaryDirectory() as d:
            port = pathlib.Path(d, "port")
            run("prime", ROOT / "examples/rust", port)
            self.assertIn("8 of 8 unwritten functions drafted", run("draft", port).stdout)
            self.assertIn("8 painted, 0 differ", run("check", port).stdout)


if __name__ == "__main__":
    unittest.main()
