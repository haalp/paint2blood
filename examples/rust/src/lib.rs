//! A small library to paint. Two functions are left out on purpose.
use std::collections::BTreeMap;

const MODULUS: u32 = 65_521;

pub fn adler32(data: &[u8]) -> u32 {
    let (mut a, mut b) = (1u32, 0u32);
    for &byte in data {
        a = (a + u32::from(byte)) % MODULUS;
        b = (b + a) % MODULUS;
    }
    (b << 16) | a
}

pub fn mix(x: u64) -> u64 {
    let x = (x ^ (x >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    x ^ (x >> 27)
}

pub fn parse_hex(text: &str) -> Result<u32, String> {
    let digits = text.strip_prefix("0x").unwrap_or(text);
    u32::from_str_radix(digits, 16).map_err(|e| e.to_string())
}

/// Panics when `i` is past the end, and when the sum overflows.
pub fn window_sum(xs: &[i32], i: usize) -> i32 {
    xs[i] + xs.get(i + 1).copied().unwrap_or(0)
}

pub fn median(xs: &[f64]) -> Option<f64> {
    let mut sorted = xs.to_vec();
    sorted.sort_by(f64::total_cmp);
    let middle = sorted.len() / 2;
    match sorted.len() {
        0 => None,
        n if n % 2 == 1 => Some(sorted[middle]),
        _ => Some((sorted[middle - 1] + sorted[middle]) / 2.0),
    }
}

pub fn most_common<'a>(words: &[&'a str]) -> Option<&'a str> {
    let mut counts: BTreeMap<&str, usize> = BTreeMap::new();
    for &w in words {
        *counts.entry(w).or_default() += 1;
    }
    counts.into_iter().rev().max_by_key(|&(_, n)| n).map(|(w, _)| w)
}

#[derive(Debug, Clone, PartialEq)]
pub struct Version {
    pub major: u32,
    pub minor: u32,
    pub patch: u32,
}

pub enum Part {
    Major,
    Minor,
    Patch,
}

/// The next version after a change to one part.
pub fn bump(v: &Version, part: Part) -> Version {
    match part {
        Part::Major => Version { major: v.major + 1, minor: 0, patch: 0 },
        Part::Minor => Version { minor: v.minor + 1, patch: 0, ..v.clone() },
        Part::Patch => Version { patch: v.patch + 1, ..v.clone() },
    }
}

pub fn shout(text: &str) -> usize {
    println!("{text}!");
    text.len()
}

pub fn double_all(xs: &mut Vec<i64>) {
    xs.iter_mut().for_each(|x| *x *= 2);
}
