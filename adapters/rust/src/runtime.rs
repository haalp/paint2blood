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

    /// `MAYBE`: null is one of its values, so an Option of it puts what is there in a list of one.
    pub trait Arg: Sized { const MAYBE: bool = false; fn arg(v: &Json) -> Self; }
    macro_rules! numbers { ($($t:ty)*) => { $(
        impl Arg for $t { fn arg(v: &Json) -> $t { match v { Json::Num(n) => n.parse().unwrap(), _ => panic!() } } }
    )* } }
    numbers!(i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize f32 f64);
    /// Set when an argument was a value that its type doesn't have.
    pub static BAD: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    /// For a method that can't be built here: what needs it has no answer to compare, also when the panic is caught.
    /// It is said at once: a panic during another one stops the process.
    pub fn missing() -> ! {
        if !MISSING.swap(true, std::sync::atomic::Ordering::Relaxed) {
            use std::io::Write;
            let mut out = std::io::stdout();
            let _ = writeln!(out, "{{\"missing\":true}}").and_then(|_| out.flush());
        }
        panic!()
    }
    pub static MISSING: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    macro_rules! above_zero { ($($t:ident $of:ty),*) => { $(
        impl Arg for std::num::$t {
            fn arg(v: &Json) -> Self { std::num::$t::new(<$of>::arg(v)).unwrap_or_else(|| { BAD.store(true, std::sync::atomic::Ordering::Relaxed); std::num::$t::new(1).unwrap() }) }
        }
        impl Reply for std::num::$t { fn put(&self, out: &mut String) -> bool { self.get().put(out) } }
    )* } }
    above_zero!(NonZeroI8 i8, NonZeroI16 i16, NonZeroI32 i32, NonZeroI64 i64, NonZeroIsize isize, NonZeroU8 u8, NonZeroU16 u16, NonZeroU32 u32, NonZeroU64 u64, NonZeroUsize usize);
    impl Arg for bool { fn arg(v: &Json) -> bool { matches!(v, Json::Bool(true)) } }
    impl Arg for char { fn arg(v: &Json) -> char { char::from_u32(u32::arg(v)).unwrap() } }
    impl Arg for String { fn arg(v: &Json) -> String { v.text().to_string() } }
    impl<T: Arg> Arg for &'static [T] { fn arg(v: &Json) -> &'static [T] { Vec::<T>::arg(v).leak() } }
    impl Arg for &'static str { fn arg(v: &Json) -> &'static str { String::arg(v).leak() } }
    impl<T: Arg> Arg for &'static T { const MAYBE: bool = T::MAYBE; fn arg(v: &Json) -> &'static T { Box::leak(Box::new(T::arg(v))) } }
    impl<T: ToOwned + ?Sized> Arg for std::borrow::Cow<'static, T> where T::Owned: Arg { fn arg(v: &Json) -> Self { std::borrow::Cow::Owned(T::Owned::arg(v)) } }
    impl<T: Arg> Arg for Vec<T> { fn arg(v: &Json) -> Vec<T> { match v { Json::List(l) => l.iter().map(T::arg).collect(), _ => panic!() } } }
    impl<T: Arg> Arg for Option<T> { const MAYBE: bool = true; fn arg(v: &Json) -> Option<T> { match v { Json::Null => None, _ => Some(T::arg(if T::MAYBE { v.at(0) } else { v })) } } }

    impl<K: Arg + std::hash::Hash + Eq, V: Arg> Arg for std::collections::HashMap<K, V> { fn arg(v: &Json) -> Self { pairs(v) } }
    impl<K: Arg + Ord, V: Arg> Arg for std::collections::BTreeMap<K, V> { fn arg(v: &Json) -> Self { pairs(v) } }
    fn items<T: Arg, S: std::iter::FromIterator<T>>(v: &Json) -> S { match v { Json::List(l) => l.iter().map(T::arg).collect(), _ => panic!() } }
    impl<T: Arg + std::hash::Hash + Eq> Arg for std::collections::HashSet<T> { fn arg(v: &Json) -> Self { items(v) } }
    impl<T: Arg + Ord> Arg for std::collections::BTreeSet<T> { fn arg(v: &Json) -> Self { items(v) } }
    impl<T: Arg> Arg for std::collections::VecDeque<T> { fn arg(v: &Json) -> Self { items(v) } }
    impl<T: Arg, const N: usize> Arg for [T; N] { fn arg(v: &Json) -> Self { std::convert::TryFrom::try_from(items::<T, Vec<T>>(v)).ok().unwrap() } }
    impl<T: Arg> Arg for Box<T> { const MAYBE: bool = T::MAYBE; fn arg(v: &Json) -> Self { Box::new(T::arg(v)) } }
    impl<T: Arg> Arg for std::rc::Rc<T> { const MAYBE: bool = T::MAYBE; fn arg(v: &Json) -> Self { std::rc::Rc::new(T::arg(v)) } }
    impl<T: Arg> Arg for std::sync::Arc<T> { const MAYBE: bool = T::MAYBE; fn arg(v: &Json) -> Self { std::sync::Arc::new(T::arg(v)) } }
    macro_rules! held { ($($t:ident)::+) => {
        impl<T: Arg> Arg for $($t)::+<[T]> { fn arg(v: &Json) -> Self { Vec::<T>::arg(v).into() } }
        impl Arg for $($t)::+<str> { fn arg(v: &Json) -> Self { v.text().into() } }
    } }
    held!(std::boxed::Box);
    held!(std::rc::Rc);
    held!(std::sync::Arc);
    impl<T: Arg> Arg for std::collections::LinkedList<T> { fn arg(v: &Json) -> Self { items(v) } }
    // What is left to go over is a list, also when it was looked ahead.
    impl<T: Arg> Arg for std::slice::Iter<'static, T> { fn arg(v: &Json) -> Self { let all: &'static [T] = Arg::arg(v); all.iter() } }
    impl<T: Arg> Arg for std::vec::IntoIter<T> { fn arg(v: &Json) -> Self { Vec::<T>::arg(v).into_iter() } }
    impl<I: Arg + Iterator> Arg for std::iter::Fuse<I> { fn arg(v: &Json) -> Self { I::arg(v).fuse() } }
    impl<I: Arg + Iterator> Arg for std::iter::Peekable<I> { fn arg(v: &Json) -> Self { I::arg(v).peekable() } }
    impl<T: Arg> Arg for std::ops::Range<T> { fn arg(v: &Json) -> Self { T::arg(v.at(0))..T::arg(v.at(1)) } }
    impl Arg for std::cmp::Ordering {
        fn arg(v: &Json) -> Self { match v.text() { "Less" => std::cmp::Ordering::Less, "Equal" => std::cmp::Ordering::Equal, _ => std::cmp::Ordering::Greater } }
    }
    /// Functions for those that take one, the same as in helpers/src/given.blood.
    macro_rules! functions { ($($t:ty: $($name:literal $f:expr),+;)*) => { $(
        impl Arg for $t { fn arg(v: &Json) -> $t { match v.text() { $($name => $f,)+ _ => panic!() } } }
    )* } }
    functions! {
        fn(f64) -> f64: "half" |x| x / 2.0, "bowl" |x| x * x - 2.0, "down" |x| 3.0 - x, "hill" |x| 1.5 - (x - 1.0) * (x - 1.0);
        fn(f32) -> f32: "half" |x| x / 2.0, "bowl" |x| x * x - 2.0, "down" |x| 3.0 - x, "hill" |x| 1.5 - (x - 1.0) * (x - 1.0);
        fn(&[f64]) -> Vec<f64>: "half" |x| x.iter().map(|v| v / 2.0).collect(), "bowl" |x| x.iter().map(|v| v * v - 2.0).collect(),
            "down" |x| x.iter().map(|v| 3.0 - v).collect(), "hill" |x| x.iter().map(|v| 1.5 - (v - 1.0) * (v - 1.0)).collect();
        fn(i64) -> i64: "half" |x| x / 2, "bowl" |x| x.wrapping_mul(x).wrapping_sub(2), "down" |x| 3i64.wrapping_sub(x);
        fn(i64, i64) -> i64: "least" |x, y| x.min(y), "most" |x, y| x.max(y), "sum" |x, y| x.wrapping_add(y);
        fn(&i64) -> i64: "half" |x| x / 2, "bowl" |x| x.wrapping_mul(*x).wrapping_sub(2), "down" |x| 3i64.wrapping_sub(*x);
        fn() -> i64: "one" || 41;
        fn(i64, i64) -> std::cmp::Ordering: "up" |x, y| x.cmp(&y), "down" |x, y| y.cmp(&x);
        fn(&i64, &i64) -> std::cmp::Ordering: "up" |x, y| x.cmp(y), "down" |x, y| y.cmp(x);
        fn(i64, i64) -> bool: "less" |x, y| x < y, "more" |x, y| x > y;
        fn(&i64, &i64) -> bool: "less" |x, y| x < y, "more" |x, y| x > y;
        fn(i64) -> bool: "even" |x| x % 2 == 0, "above" |x| x > 3;
        fn(&i64) -> bool: "even" |x| x % 2 == 0, "above" |x| *x > 3;
    }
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

    pub trait Reply { fn maybe(&self) -> bool { false } fn put(&self, out: &mut String) -> bool; }
    macro_rules! shown { ($($t:ty)*) => { $( impl Reply for $t { fn put(&self, out: &mut String) -> bool { out.push_str(&self.to_string()); true } } )* } }
    shown!(i8 i16 i32 i64 i128 isize u8 u16 u32 u64 u128 usize bool);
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
    impl<T: Reply + ?Sized> Reply for &T { fn maybe(&self) -> bool { (**self).maybe() } fn put(&self, out: &mut String) -> bool { (**self).put(out) } }
    impl<T: Reply + ToOwned + ?Sized> Reply for std::borrow::Cow<'_, T> { fn put(&self, out: &mut String) -> bool { (**self).put(out) } }
    fn put_items<'a, T: Reply + 'a>(all: impl Iterator<Item = &'a T>, out: &mut String) -> bool {
        out.push('[');
        let mut ok = true;
        for (i, x) in all.enumerate() { if i > 0 { out.push(',') } ok &= x.put(out) }
        out.push(']');
        ok
    }
    impl<T: Reply> Reply for [T] { fn put(&self, out: &mut String) -> bool { put_items(self.iter(), out) } }
    impl<T: Reply, const N: usize> Reply for [T; N] { fn put(&self, out: &mut String) -> bool { put_items(self.iter(), out) } }
    impl<T: Reply> Reply for std::collections::VecDeque<T> { fn put(&self, out: &mut String) -> bool { put_items(self.iter(), out) } }
    impl<T: Reply> Reply for std::collections::HashSet<T> { fn put(&self, out: &mut String) -> bool { put_items(self.iter(), out) } }
    impl<T: Reply> Reply for std::collections::BTreeSet<T> { fn put(&self, out: &mut String) -> bool { put_items(self.iter(), out) } }
    impl<T: Reply + ?Sized> Reply for Box<T> { fn maybe(&self) -> bool { (**self).maybe() } fn put(&self, out: &mut String) -> bool { (**self).put(out) } }
    impl<T: Reply + ?Sized> Reply for std::rc::Rc<T> { fn maybe(&self) -> bool { (**self).maybe() } fn put(&self, out: &mut String) -> bool { (**self).put(out) } }
    impl<T: Reply + ?Sized> Reply for std::sync::Arc<T> { fn maybe(&self) -> bool { (**self).maybe() } fn put(&self, out: &mut String) -> bool { (**self).put(out) } }
    impl Reply for std::cmp::Ordering { fn put(&self, out: &mut String) -> bool { format!("{self:?}").put(out) } }
    impl<T: Reply> Reply for std::collections::LinkedList<T> { fn put(&self, out: &mut String) -> bool { put_items(self.iter(), out) } }
    impl<T: Reply> Reply for std::slice::Iter<'_, T> { fn put(&self, out: &mut String) -> bool { self.as_slice().put(out) } }
    impl<T: Reply> Reply for std::vec::IntoIter<T> { fn put(&self, out: &mut String) -> bool { self.as_slice().put(out) } }
    impl<I: Iterator + Clone> Reply for std::iter::Fuse<I> where I::Item: Reply { fn put(&self, out: &mut String) -> bool { self.clone().collect::<Vec<_>>().put(out) } }
    impl<I: Iterator + Clone> Reply for std::iter::Peekable<I> where I::Item: Reply + Clone { fn put(&self, out: &mut String) -> bool { self.clone().collect::<Vec<_>>().put(out) } }
    impl<T: Reply> Reply for std::ops::Range<T> { fn put(&self, out: &mut String) -> bool { put_items([&self.start, &self.end].into_iter(), out) } }
    // A function in a result is told by what it gives for a few numbers.
    const TRIED: [i64; 5] = [-7, 0, 1, 2, 40];
    macro_rules! tried { ($($t:ty: |$f:ident, $x:ident, $y:ident| $call:expr;)*) => { $(
        impl Reply for $t {
            fn put(&self, out: &mut String) -> bool {
                let $f = self;
                let all: Vec<_> = TRIED.iter().flat_map(|$x| TRIED.iter().map(move |$y| $call)).collect();
                all.put(out)
            }
        }
    )* } }
    tried! {
        fn(i64, i64) -> i64: |f, x, y| f(*x, *y);
        fn(i64, i64) -> bool: |f, x, y| f(*x, *y);
        fn(&i64, &i64) -> bool: |f, x, y| f(x, y);
    }
    impl Reply for () { fn put(&self, out: &mut String) -> bool { out.push_str("[]"); true } }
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
    impl<T: Reply> Reply for Option<T> {
        fn maybe(&self) -> bool { true }
        fn put(&self, out: &mut String) -> bool {
            match self {
                None => { out.push_str("null"); true }
                Some(x) if x.maybe() => { out.push('['); let ok = x.put(out); out.push(']'); ok }
                Some(x) => x.put(out),
            }
        }
    }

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
        p2b::BAD.store(false, std::sync::atomic::Ordering::Relaxed);
        let reply = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| p2b_call(r.get("module").text(), r.get("name").text(), r.get("args"))));
        if p2b::MISSING.swap(false, std::sync::atomic::Ordering::Relaxed) { continue }
        if p2b::BAD.load(std::sync::atomic::Ordering::Relaxed) { writeln!(out, "{{\"skip\":\"an argument its type doesn't have\"}}").unwrap(); continue }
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
