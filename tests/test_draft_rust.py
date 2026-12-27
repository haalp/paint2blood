"""End-to-end tests of `draft` on Rust: python3 -m unittest discover tests. They need blood and cargo on PATH."""
import json, pathlib, re, shutil, subprocess, tempfile, unittest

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

REFUSED = r'''
#[derive(Clone, Copy)]
pub enum Side { Left(i64), Right(i64), Both }
pub fn mixed(xs: &[i32]) -> i32 { let s: std::collections::HashSet<i32> = xs.iter().copied().collect(); let mut n = 0; for x in &s { n = n / 2 + x / 9 } n / 9 * 0 } // going over a hash table, whose order varies
pub fn waves(x: f64) -> f64 { x.sin() } // sin(), whose last digit may differ, without a tolerance
pub fn wide(a: u64, b: u64) -> u64 { (a as u128 * b as u128 % 97) as u64 } // the type u128
pub fn either(s: Side) -> i64 { match s { Side::Left(n) | Side::Right(n) => n / 2, Side::Both => 0 } } // a pattern with | that names a value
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

    def test_enums_without_a_kind(self):
        source = """
pub enum Tree { Leaf(i64), Node(Vec<Tree>) }
pub enum Many<T> { One(T), Nothing }
pub enum Lent { Text(&'static str) }
pub enum Hand { A(i64), B }
impl Clone for Hand { fn clone(&self) -> Self { Hand::B } }
pub fn tree(t: Tree) -> i64 { match t { Tree::Leaf(n) => n, _ => 0 } }
pub fn many(t: Many<i64>) -> i64 { match t { Many::One(n) => n, _ => 0 } }
pub fn lent(t: Lent) -> usize { match t { Lent::Text(s) => s.len() } }
pub fn hand(t: Hand) -> i64 { match t { Hand::A(n) => n, _ => 0 } }
"""
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d, "odd.rs")
            path.write_text(source)
            out = run("scan", path).stdout
        for name in ["tree", "many", "lent", "hand"]: self.assertIn(f"odd.{name}: argument t has a missing or unsupported type", out)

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
