// Compiled together with the originals. Standard library only: a small JSON reader and writer.
mod p2b {
    pub enum Json { Null, Bool(bool), Num(String), Str(String), List(Vec<Json>), Map(Vec<(String, Json)>) }

    pub fn parse(s: &str) -> Json { let mut at = 0; value(s.as_bytes(), &mut at) }

    fn space(b: &[u8], at: &mut usize) { while *at < b.len() && b[*at].is_ascii_whitespace() { *at += 1 } }

    fn value(b: &[u8], at: &mut usize) -> Json {
        space(b, at);
        match b[*at] {
            b'n' => { *at += 4; Json::Null }
            b't' => { *at += 4; Json::Bool(true) }
            b'f' => { *at += 5; Json::Bool(false) }
            b'"' => Json::Str(string(b, at)),
            b'[' => {
                *at += 1;
                let mut out = vec![];
                loop {
                    space(b, at);
                    match b[*at] { b']' => { *at += 1; return Json::List(out) } b',' => *at += 1, _ => out.push(value(b, at)) }
                }
            }
            b'{' => {
                *at += 1;
                let mut out = vec![];
                loop {
                    space(b, at);
                    match b[*at] {
                        b'}' => { *at += 1; return Json::Map(out) }
                        b',' => *at += 1,
                        _ => { let k = string(b, at); space(b, at); *at += 1; out.push((k, value(b, at))) }
                    }
                }
            }
            _ => {
                let from = *at;
                while *at < b.len() && matches!(b[*at], b'0'..=b'9' | b'-' | b'+' | b'.' | b'e' | b'E') { *at += 1 }
                Json::Num(String::from_utf8_lossy(&b[from..*at]).into_owned())
            }
        }
    }

    fn string(b: &[u8], at: &mut usize) -> String {
        *at += 1;
        let mut out = vec![];
        while b[*at] != b'"' {
            if b[*at] != b'\\' { out.push(b[*at]); *at += 1; continue }
            let c = b[*at + 1];
            *at += 2;
            match c {
                b'n' => out.push(b'\n'), b't' => out.push(b'\t'), b'r' => out.push(b'\r'), b'b' => out.push(8), b'f' => out.push(12),
                b'u' => {
                    let hex = |i: usize| u32::from_str_radix(std::str::from_utf8(&b[i..i + 4]).unwrap(), 16).unwrap();
                    let mut n = hex(*at);
                    *at += 4;
                    if (0xD800..0xDC00).contains(&n) && b[*at] == b'\\' { n = 0x10000 + ((n - 0xD800) << 10) + (hex(*at + 2) - 0xDC00); *at += 6 }
                    out.extend(char::from_u32(n).unwrap_or('\u{FFFD}').to_string().bytes());
                }
                _ => out.push(c),
            }
        }
        *at += 1;
        String::from_utf8(out).unwrap()
    }

    impl Json {
        pub fn get(&self, key: &str) -> &Json {
            match self { Json::Map(m) => &m.iter().find(|(k, _)| k == key).unwrap().1, _ => panic!() }
        }
        /// The key and value of an object with one.
        pub fn only(&self) -> (&str, &Json) { match self { Json::Map(m) if m.len() == 1 => (&m[0].0, &m[0].1), _ => panic!() } }
        pub fn text(&self) -> &str { match self { Json::Str(s) => s, _ => panic!() } }
        pub fn at(&self, i: usize) -> &Json { match self { Json::List(l) => &l[i], _ => panic!() } }
    }

    pub trait Arg { fn arg(v: &Json) -> Self; }
    macro_rules! numbers { ($($t:ty)*) => { $(
        impl Arg for $t { fn arg(v: &Json) -> $t { match v { Json::Num(n) => n.parse().unwrap(), _ => panic!() } } }
    )* } }
    numbers!(i8 i16 i32 i64 isize u8 u16 u32 u64 usize f32 f64);
    impl Arg for bool { fn arg(v: &Json) -> bool { matches!(v, Json::Bool(true)) } }
    impl Arg for char { fn arg(v: &Json) -> char { char::from_u32(u32::arg(v)).unwrap() } }
    impl Arg for String { fn arg(v: &Json) -> String { v.text().to_string() } }
    impl<T: Arg> Arg for Vec<T> { fn arg(v: &Json) -> Vec<T> { match v { Json::List(l) => l.iter().map(T::arg).collect(), _ => panic!() } } }
    impl<T: Arg> Arg for Option<T> { fn arg(v: &Json) -> Option<T> { match v { Json::Null => None, _ => Some(T::arg(v)) } } }

    impl<K: Arg + std::hash::Hash + Eq, V: Arg> Arg for std::collections::HashMap<K, V> { fn arg(v: &Json) -> Self { pairs(v) } }
    impl<K: Arg + Ord, V: Arg> Arg for std::collections::BTreeMap<K, V> { fn arg(v: &Json) -> Self { pairs(v) } }
    fn pairs<K: Arg, V: Arg, M: std::iter::FromIterator<(K, V)>>(v: &Json) -> M {
        match v { Json::List(l) => l.iter().map(|p| (K::arg(p.at(0)), V::arg(p.at(1)))).collect(), _ => panic!() }
    }
    macro_rules! tuples { ($($($t:ident $i:tt),+;)*) => { $(
        impl<$($t: Arg),+> Arg for ($($t),+) { fn arg(v: &Json) -> Self { ($($t::arg(v.at($i))),+) } }
        impl<$($t: Reply),+> Reply for ($($t),+) {
            fn put(&self, out: &mut String) -> bool {
                let mut ok = true;
                $( out.push(if $i == 0 { '[' } else { ',' }); ok &= self.$i.put(out); )+
                out.push(']');
                ok
            }
        }
    )* } }
    tuples!(A 0, B 1; A 0, B 1, C 2; A 0, B 1, C 2, D 3; A 0, B 1, C 2, D 3, E 4; A 0, B 1, C 2, D 3, E 4, F 5;
        A 0, B 1, C 2, D 3, E 4, F 5, G 6; A 0, B 1, C 2, D 3, E 4, F 5, G 6, H 7;);

    pub trait Reply { fn put(&self, out: &mut String) -> bool; }
    macro_rules! shown { ($($t:ty)*) => { $( impl Reply for $t { fn put(&self, out: &mut String) -> bool { out.push_str(&self.to_string()); true } } )* } }
    shown!(i8 i16 i32 i64 isize u8 u16 u32 u64 usize bool);
    impl Reply for f64 { fn put(&self, out: &mut String) -> bool { out.push_str(&format!("{self:?}")); self.is_finite() } }
    impl Reply for f32 { fn put(&self, out: &mut String) -> bool { out.push_str(&format!("{self:?}")); self.is_finite() } }
    impl Reply for str {
        fn put(&self, out: &mut String) -> bool {
            out.push('"');
            for c in self.chars() {
                match c { '"' => out.push_str("\\\""), '\\' => out.push_str("\\\\"), c if c < ' ' => out.push_str(&format!("\\u{:04x}", c as u32)), c => out.push(c) }
            }
            out.push('"');
            true
        }
    }
    impl Reply for char { fn put(&self, out: &mut String) -> bool { (*self as u32).put(out) } }
    impl Reply for String { fn put(&self, out: &mut String) -> bool { self.as_str().put(out) } }
    impl<T: Reply + ?Sized> Reply for &T { fn put(&self, out: &mut String) -> bool { (**self).put(out) } }
    impl<T: Reply> Reply for [T] {
        fn put(&self, out: &mut String) -> bool {
            out.push('[');
            let mut ok = true;
            for (i, x) in self.iter().enumerate() { if i > 0 { out.push(',') } ok &= x.put(out) }
            out.push(']');
            ok
        }
    }
    fn put_pairs<'a, K: Reply + 'a, V: Reply + 'a>(all: impl Iterator<Item = (&'a K, &'a V)>, out: &mut String) -> bool {
        out.push('[');
        let mut ok = true;
        for (i, (k, v)) in all.enumerate() {
            out.push_str(if i > 0 { ",[" } else { "[" });
            ok &= k.put(out);
            out.push(',');
            ok &= v.put(out);
            out.push(']');
        }
        out.push(']');
        ok
    }
    impl<K: Reply, V: Reply> Reply for std::collections::HashMap<K, V> { fn put(&self, out: &mut String) -> bool { put_pairs(self.iter(), out) } }
    impl<K: Reply, V: Reply> Reply for std::collections::BTreeMap<K, V> { fn put(&self, out: &mut String) -> bool { put_pairs(self.iter(), out) } }
    impl<T: Reply> Reply for Vec<T> { fn put(&self, out: &mut String) -> bool { self.as_slice().put(out) } }
    impl<T: Reply> Reply for Option<T> { fn put(&self, out: &mut String) -> bool { match self { None => { out.push_str("null"); true } Some(x) => x.put(out) } } }

    pub fn ok<T: Reply + ?Sized>(v: &T) -> String {
        let mut out = String::from("{\"ok\":");
        if v.put(&mut out) { out + "}" } else { "{\"skip\":\"not finite\"}".into() }
    }
    pub fn error() -> String { "{\"error\":\"error\"}".into() }

    /// Repeat a pass over all inputs for 200 ms; the best pass, in ns per call.
    pub fn best(calls: usize, mut pass: impl FnMut()) -> f64 {
        let (began, mut best, mut i) = (std::time::Instant::now(), f64::MAX, 0);
        while i < 5 || began.elapsed().as_millis() < 200 {
            let t = std::time::Instant::now();
            pass();
            best = best.min(t.elapsed().as_nanos() as f64 / calls as f64);
            i += 1;
        }
        best
    }
}

fn main() {
    use std::io::{BufRead, Write};
    std::panic::set_hook(Box::new(|_| {}));
    let lines = std::io::stdin().lock().lines().map(|l| p2b::parse(&l.unwrap()));
    if std::env::args().nth(1).as_deref() == Some("time") {
        let all: Vec<p2b::Json> = lines.collect();
        let args: Vec<&p2b::Json> = all.iter().map(|r| r.get("args")).collect();
        println!("{{\"ns\":{}}}", p2b_time(all[0].get("module").text(), all[0].get("name").text(), &args));
        return;
    }
    let mut out = std::io::stdout();
    for r in lines {
        let reply = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| p2b_call(r.get("module").text(), r.get("name").text(), r.get("args"))));
        writeln!(out, "{}", reply.unwrap_or_else(|_| "{\"error\":\"panic\"}".into())).unwrap();
    }
}

/// Random inputs can ask for any amount of memory. A check stops at 1 GB; timing uses the usual allocator.
#[cfg(p2b_checked)]
mod p2b_memory {
    use std::alloc::{GlobalAlloc, Layout, System};
    use std::sync::atomic::{AtomicUsize, Ordering::Relaxed};
    pub struct Limited;
    static HELD: AtomicUsize = AtomicUsize::new(0);
    fn fits(more: usize) -> bool { HELD.fetch_add(more, Relaxed) + more < 1 << 30 }
    unsafe impl GlobalAlloc for Limited {
        unsafe fn alloc(&self, l: Layout) -> *mut u8 { if fits(l.size()) { System.alloc(l) } else { std::ptr::null_mut() } }
        unsafe fn alloc_zeroed(&self, l: Layout) -> *mut u8 { if fits(l.size()) { System.alloc_zeroed(l) } else { std::ptr::null_mut() } }
        unsafe fn dealloc(&self, p: *mut u8, l: Layout) { HELD.fetch_sub(l.size(), Relaxed); System.dealloc(p, l) }
        unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
            if n > l.size() && !fits(n - l.size()) { return std::ptr::null_mut() }
            if n < l.size() { HELD.fetch_sub(l.size() - n, Relaxed); }
            System.realloc(p, l, n)
        }
    }
    #[global_allocator]
    static LIMITED: Limited = Limited;
}
