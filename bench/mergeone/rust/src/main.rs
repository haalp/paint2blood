//! main dump|bench CORPUS_DIR: the same algorithms as the Blood port, in safe Rust.
use sha2::{Digest, Sha256};
use std::{env, fs, hint::black_box, time::Instant};

fn hex(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(64);
    for b in Sha256::digest(bytes) {
        out.push(char::from_digit((b >> 4) as u32, 16).unwrap());
        out.push(char::from_digit((b & 15) as u32, 16).unwrap());
    }
    out
}

fn push_context(out: &mut Vec<u8>, line: &str) {
    let mut any = false;
    for part in line.split(char::is_whitespace).filter(|p| !p.is_empty()) {
        if !any {
            out.push(b' ');
        }
        any = true;
        out.extend_from_slice(part.as_bytes());
    }
    if any {
        out.push(b'\n');
    }
}

fn diff(text: &str) -> String {
    let mut sums: Vec<String> = Vec::new();
    let mut file: Vec<u8> = Vec::new();
    let mut open = false;
    for line in text.split('\n') {
        let line = line.trim_end_matches('\r');
        if line.starts_with("diff --git ") {
            if open {
                sums.push(hex(&file));
            }
            file.clear();
            open = true;
        }
        if !open || line.is_empty() || line.starts_with("index ") || line.starts_with("@@") {
            continue;
        }
        let kept = if line.starts_with("+++ ") || line.starts_with("--- ") {
            line
        } else if line.starts_with(['+', '-']) {
            line.trim_end()
        } else if line.starts_with(' ') {
            push_context(&mut file, line);
            continue;
        } else {
            line
        };
        file.extend_from_slice(kept.as_bytes());
        file.push(b'\n');
    }
    if !open {
        return String::new();
    }
    sums.push(hex(&file));
    sums.sort();
    hex(sums.join("\n").as_bytes())
}

#[derive(Clone, Copy)]
struct Point {
    x: f64,
    y: f64,
}

fn interp(x: f64, xs: &[f64], ys: &[f64]) -> f64 {
    let last = xs.len() - 1;
    if x <= xs[0] {
        return ys[0];
    }
    if x >= xs[last] {
        return ys[last];
    }
    let i = xs.partition_point(|&v| v < x);
    if xs[i] == x {
        return ys[i];
    }
    let (x0, y0) = (xs[i - 1], ys[i - 1]);
    y0 + (ys[i] - y0) * (x - x0) / (xs[i] - x0)
}

fn grid(points: &[Point]) -> Vec<f64> {
    let mut sorted = points.to_vec();
    sorted.sort_by(|a, b| a.x.partial_cmp(&b.x).unwrap().then(a.y.partial_cmp(&b.y).unwrap()));
    let mut xs = Vec::new();
    let mut stack: Vec<(f64, f64, usize)> = Vec::new();
    let mut i = 0;
    while i < sorted.len() {
        let x = sorted[i].x;
        let (mut sum, mut j) = (0.0, i);
        while j < sorted.len() && sorted[j].x == x {
            sum += sorted[j].y;
            j += 1;
        }
        let count = (j - i) as f64;
        xs.push(x);
        let mut top = (sum / count, count, 1);
        while let Some(&a) = stack.last() {
            if a.0 <= top.0 {
                break;
            }
            stack.pop();
            let w = a.1 + top.1;
            top = ((a.0 * a.1 + top.0 * top.1) / w, w, a.2 + top.2);
        }
        stack.push(top);
        i = j;
    }
    let mut ys = Vec::new();
    for b in stack {
        ys.extend(std::iter::repeat_n(b.0.clamp(0.0, 1.0), b.2));
    }
    (0..101)
        .map(|k| {
            let g = if k == 100 { 1.0 } else { k as f64 * 0.01 };
            if xs.len() == 1 { ys[0] } else { interp(g, &xs, &ys) }
        })
        .collect()
}

fn compile(pattern: &str) -> String {
    let p = pattern.trim();
    let p = p.strip_prefix("./").unwrap_or(p);
    let mut p = p.strip_prefix('/').unwrap_or(p).to_string();
    if p.ends_with('/') {
        p.push_str("**");
    }
    if p.contains('/') { p } else { format!("**/{p}") }
}

fn matches(p: &[u8], mut i: usize, f: &[u8], mut j: usize) -> bool {
    while i < p.len() {
        let c = p[i];
        if c == b'*' && i + 1 < p.len() && p[i + 1] == b'*' {
            if i + 2 < p.len() && p[i + 2] == b'/' {
                return matches(p, i + 3, f, j)
                    || (j..f.len()).any(|k| f[k] == b'/' && matches(p, i + 3, f, k + 1));
            }
            return i + 2 == p.len() || (j..=f.len()).any(|k| matches(p, i + 2, f, k));
        }
        if c == b'*' {
            let mut k = j;
            loop {
                if matches(p, i + 1, f, k) {
                    return true;
                }
                if k == f.len() || f[k] == b'/' {
                    return false;
                }
                k += 1;
            }
        }
        if j == f.len() {
            return false;
        }
        if c == b'?' {
            if f[j] == b'/' {
                return false;
            }
            j += 1;
            while j < f.len() && f[j] >= 128 && f[j] < 192 {
                j += 1;
            }
        } else {
            if f[j] != c {
                return false;
            }
            j += 1;
        }
        i += 1;
    }
    j == f.len()
}

/// Folds `.`, `..` and repeated slashes, like path.Clean in Go; std has no string version.
fn normalize(path: &str) -> String {
    let mut parts: Vec<&str> = Vec::new();
    for part in path.split('/') {
        match part {
            "" | "." => {}
            ".." if parts.last().is_some_and(|p| *p != "..") => {
                parts.pop();
            }
            ".." if path.starts_with('/') => {}
            _ => parts.push(part),
        }
    }
    let joined = parts.join("/");
    if path.starts_with('/') { format!("/{joined}") } else if joined.is_empty() { ".".into() } else { joined }
}

fn match_any(patterns: &[String], file: &str) -> bool {
    let clean = normalize(file);
    patterns.iter().any(|p| matches(p.as_bytes(), 0, clean.as_bytes(), 0))
}

fn report(name: &str, rounds: &mut [u128], items: usize) {
    rounds.sort();
    println!("{name} {} {} {items}", rounds[rounds.len() / 2], rounds[0]);
}

fn main() {
    let args: Vec<String> = env::args().collect();
    let read = |name: &str| fs::read_to_string(format!("{}/{name}", args[2])).unwrap();
    let (d, p, g, s) = (read("diffs.txt"), read("paths.txt"), read("patterns.txt"), read("points.txt"));
    let diffs: Vec<&str> = d.split("\n@@@@RECORD@@@@\n").collect();
    let paths: Vec<&str> = p.split('\n').collect();
    let patterns: Vec<String> = g.split('\n').map(compile).collect();
    let sets: Vec<Vec<Point>> = s
        .split('\n')
        .map(|line| {
            let v: Vec<f64> = line.split(' ').map(|c| c.parse().unwrap()).collect();
            v.chunks(2).map(|c| Point { x: c[0], y: c[1] }).collect()
        })
        .collect();
    if args[1] == "dump" {
        diffs.iter().for_each(|d| println!("{}", diff(d)));
        for s in &sets {
            grid(s).iter().for_each(|v| print!("{} ", v.to_bits()));
            println!();
        }
        paths.iter().for_each(|p| println!("{p} {}", match_any(&patterns, p)));
        return;
    }
    let (mut a, mut b, mut c) = (vec![], vec![], vec![]);
    for _ in 0..15 {
        let t = Instant::now();
        for d in &diffs {
            black_box(diff(black_box(d)));
        }
        a.push(t.elapsed().as_nanos());
        let t = Instant::now();
        for _ in 0..20 {
            for s in &sets {
                black_box(grid(black_box(s)));
            }
        }
        b.push(t.elapsed().as_nanos() / 20);
        let t = Instant::now();
        for _ in 0..20 {
            for p in &paths {
                black_box(match_any(&patterns, black_box(p)));
            }
        }
        c.push(t.elapsed().as_nanos() / 20);
    }
    report("patchid", &mut a, diffs.len());
    report("isotonic", &mut b, sets.len());
    report("glob", &mut c, paths.len());
}
