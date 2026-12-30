//! Rust adapter for paint2blood. See ../README.md for the protocol.
//!
//! The chosen functions are copied, with their module's constants and std imports, into one file that
//! needs nothing else, so the project's own dependencies are never built. Functions that don't compile
//! that way are reported back and left out.
use proc_macro2::Span;
use quote::ToTokens;
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::process::{exit, Command, Stdio};
use syn::spanned::Spanned;
use syn::visit::{self, Visit};
use syn::*;

mod cfg;
mod link;
mod macros;
mod plain;
mod safe;
mod trees;

fn fail(message: impl std::fmt::Display) -> ! {
    eprintln!("{message}");
    exit(1)
}

/// Where a type is written: its module, and the types that module declares.
struct Place<'a> {
    module: &'a str,
    scope: &'a Scope,
}

impl Place<'_> {
    /// Describes a type as ../README.md says, or "" when nothing fits. `open` holds the declared types being
    /// described: in one that contains itself, its name alone stands for it.
    fn kind(&self, t: &Type, open: &[&str]) -> String {
        match t {
            Type::Paren(p) => self.kind(&p.elem, open),
            Type::Group(g) => self.kind(&g.elem, open),
            Type::Reference(r) if r.mutability.is_none() => self.kind(&r.elem, open),
            Type::Slice(s) => wrap("Vec", self.kind(&s.elem, open)),
            // In a value of the project's own it is told by what it gives, which needs two whole numbers.
            // One that is handed the type that it is in would never end.
            Type::BareFn(f) if !open.is_empty() && f.inputs.len() == 2 => if mentions(f, self.scope).iter().any(|n| open.contains(&n.as_str())) { String::new() } else { self.function(f) },
            Type::Array(a) => match (self.kind(&a.elem, open), self.scope.size(&a.len)) {
                (x, Some(n)) if !x.is_empty() => format!("[{x}; {n}]"),
                _ => String::new(),
            },
            Type::Tuple(t) if t.elems.len() > 1 && t.elems.len() <= 8 => {
                let parts: Vec<String> = t.elems.iter().map(|e| self.kind(e, open)).collect();
                if parts.iter().any(String::is_empty) { String::new() } else { format!("({})", parts.join(", ")) }
            }
            Type::Path(p) if p.qself.is_none() => {
                let last = p.path.segments.last().unwrap();
                let name = last.ident.to_string();
                if p.path.segments.len() == 1 && last.arguments.is_none() {
                    if let Some(item) = self.scope.data.get(&name) {
                        return self.declared(&name, item, open);
                    }
                }
                let mut inner = vec![];
                match &last.arguments {
                    PathArguments::AngleBracketed(a) => {
                        for a in &a.args {
                            if matches!(a, GenericArgument::Lifetime(_)) { continue }
                            let GenericArgument::Type(t) = a else { return String::new() };
                            inner.push(self.kind(t, open));
                        }
                    }
                    PathArguments::None => {}
                    _ => return String::new(),
                }
                let own = self.scope.imports.get(&name).is_none_or(|p| is_std(p));
                match (name.as_str(), &inner[..]) {
                    ("Vec", [x]) => wrap("Vec", x.clone()),
                    ("Range", [x]) if own && is_key(x, true) && !x.starts_with('(') => format!("({x}, {x})"),
                    // What is left to go over.
                    ("IntoIter", [x]) if p.path.segments.iter().any(|s| s.ident == "vec") || self.scope.imports.get(&name).is_some_and(|p| p.ends_with("vec::IntoIter")) => wrap("Vec", x.clone()),
                    ("Iter", [x]) if p.path.segments.iter().any(|s| s.ident == "slice") || self.scope.imports.get(&name).is_some_and(|p| p.ends_with("slice::Iter")) => wrap("Vec", x.clone()),
                    ("Fuse" | "Peekable", [x]) if own && x.starts_with("Vec<") => x.clone(),
                    ("VecDeque" | "LinkedList", [x]) if own => wrap("Vec", x.clone()),
                    // Only a type that contains itself needs the box: otherwise what is in it does.
                    ("Box" | "Rc" | "Arc", [x]) if own => if self.scope.boxed(arguments(t)[0]) { wrap("Box", x.clone()) } else { x.clone() },
                    // A text or list that may be borrowed.
                    ("Cow", [x]) if own => x.clone(),
                    ("HashSet" | "BTreeSet", [x]) if own && is_key(x, name == "BTreeSet") => wrap("Set", x.clone()),
                    ("Ordering", []) if own => "Ordering{\"Less\", \"Equal\", \"Greater\"}".into(),
                    ("Option", [x]) => wrap("Option", x.clone()),
                    ("HashMap" | "BTreeMap", [k, v]) if own && is_key(k, name == "BTreeMap") && !v.is_empty() => format!("Map<{k}, {v}>"),
                    ("i64" | "isize", []) => "i64".into(),
                    ("u64" | "usize", []) => "u64".into(),
                    ("str" | "String", []) => "str".into(),
                    (n, []) if own && n.starts_with("NonZero") => match n[7..].to_lowercase().as_str() { "usize" => "u64".into(), "isize" => "i64".into(), t if is_key(t, true) => t.into(), _ => String::new() },
                    (n @ ("i8" | "i16" | "i32" | "u8" | "u16" | "u32" | "u128" | "i128" | "f32" | "f64" | "bool" | "char"), []) => n.into(),
                    _ => String::new(),
                }
            }
            _ => String::new(),
        }
    }

    /// What an iterator that comes back gives, or "". A port gives the whole list.
    fn given(&self, t: &Type) -> String {
        if let Type::ImplTrait(i) = t {
            let of = i.bounds.iter().find_map(|b| match b { TypeParamBound::Trait(t) => t.path.segments.last().filter(|s| s.ident == "Iterator" || s.ident == "DoubleEndedIterator"), _ => None });
            let Some(PathArguments::AngleBracketed(a)) = of.map(|s| &s.arguments) else { return String::new() };
            return a.args.iter().find_map(|a| if let GenericArgument::AssocType(x) = a { Some(self.kind(&x.ty, &[])) } else { None }).unwrap_or_default();
        }
        let (name, all) = (type_name(t), arguments(t));
        if self.scope.types.contains(&name) || self.scope.imports.get(&name).is_some_and(|p| !is_std(p)) { return String::new() }
        let one = |t: &Type| match self.kind(t, &[]).strip_prefix("Vec<") { Some(k) => k[..k.len() - 1].to_string(), None => self.given(t) };
        match (name.as_str(), &all[..]) {
            ("Zip", [a, b]) => { let (a, b) = (one(a), one(b)); if a.is_empty() || b.is_empty() { String::new() } else { format!("({a}, {b})") } }
            ("Enumerate", [a]) => { let a = one(a); if a.is_empty() { a } else { format!("(u64, {a})") } }
            ("Chain", [a, _]) => one(a),
            ("Rev" | "Cloned" | "Copied" | "Skip" | "Take" | "StepBy", [a]) => one(a),
            _ => String::new(),
        }
    }

    /// A function that is handed over, when there are some of its type to try.
    fn function(&self, f: &TypeBareFn) -> String {
        let takes: Vec<String> = f.inputs.iter().map(|a| self.kind(&a.ty, &[])).collect();
        let ReturnType::Type(_, gives) = &f.output else { return String::new() };
        let gives = self.kind(gives, &[]);
        let whole = format!("fn({}) -> {}", takes.join(", "), if gives.starts_with("Ordering") { "Ordering" } else { &gives });
        let names: &[&str] = match whole.as_str() {
            "fn(f64) -> f64" | "fn(f32) -> f32" | "fn(Vec<f64>) -> Vec<f64>" => &["half", "bowl", "down", "hill"],
            "fn(i64) -> i64" => &["half", "bowl", "down"],
            "fn() -> i64" => &["one"],
            "fn(i64, i64) -> Ordering" => &["up", "down"],
            "fn(i64, i64) -> i64" => &["least", "most", "sum"],
            "fn(i64, i64) -> bool" => &["less", "more"],
            "fn(i64) -> bool" => &["even", "above"],
            _ => return String::new(),
        };
        format!("{whole}{{{}}}", names.iter().map(|n| format!("{n:?}")).collect::<Vec<_>>().join(", "))
    }

    fn declared(&self, name: &str, item: &Item, open: &[&str]) -> String {
        if open.contains(&name) {
            return if matches!(item, Item::Type(_)) { String::new() } else { self.scope.place(self.module, name) };
        }
        let open: Vec<&str> = open.iter().copied().chain([name]).collect();
        match item {
            Item::Type(t) => self.kind(&t.ty, &open),
            Item::Enum(e) if carries(e) => {
                let mut all = vec![];
                for v in &e.variants {
                    let fields: Vec<(String, String)> = v.fields.iter().enumerate().map(|(i, f)| (field_name(i, f), self.kind(&f.ty, &open))).collect();
                    if fields.iter().any(|(_, k)| k.is_empty()) {
                        return String::new();
                    }
                    all.push(format!("{}{{{}}}", v.ident, fields.iter().map(|(n, k)| format!("{n}: {k}")).collect::<Vec<_>>().join(", ")));
                }
                format!("{}{{{}}}", self.scope.place(self.module, name), all.join(", "))
            }
            Item::Enum(e) => format!("str{{{}}}", e.variants.iter().map(|v| format!("{:?}", v.ident.to_string())).collect::<Vec<_>>().join(", ")),
            Item::Struct(s) => {
                let fields: Vec<(String, String)> = s.fields.iter().enumerate().filter(|(_, f)| !hollow(f)).map(|(i, f)| (field_name(i, f), self.kind(&f.ty, &open), can_be_unseen(f)))
                    .filter(|(_, k, optional)| !k.is_empty() || !optional).map(|(n, k, _)| (n, k)).collect();
                if fields.iter().any(|(_, k)| k.is_empty()) {
                    return String::new();
                }
                format!("{}{{{}}}", self.scope.place(self.module, name), fields.iter().map(|(n, k)| format!("{n}: {k}")).collect::<Vec<_>>().join(", "))
            }
            _ => String::new(),
        }
    }
}

/// Whether a set or map can have such keys: also tuples of them, and an enum without values, which is a `str` in a port and
/// so would come in another order.
fn is_key(kind: &str, sorted: bool) -> bool {
    // The project's own types can be, when the original has them there. Those with values of several kinds aren't yet.
    if kind.starts_with("str{") || (kind.contains('.') && !kind.contains("}, ") && !["f64", "f32", "Map<", "Set<", "fn("].iter().any(|t| kind.contains(t))) { return !sorted && !kind.is_empty() }
    let mut parts = kind.split(['(', ')', ',', ' ']).filter(|p| !p.is_empty()).peekable();
    parts.peek().is_some() && parts.all(|p| matches!(p, "str" | "i8" | "i16" | "i32" | "i64" | "u8" | "u16" | "u32" | "u64" | "char"))
}

/// Whether any variant of an enum has values.
pub fn carries(e: &ItemEnum) -> bool { e.variants.iter().any(|v| !v.fields.is_empty()) }

/// Whether a type is only data that can be copied out: a struct with named fields (the copy's can all be set),
/// an enum, or another name for a type.
fn is_data(item: &Item, module: &str) -> bool {
    let plain = |name: &Ident| !name.to_string().starts_with("r#");
    let given = |attrs: &[Attribute]| !attrs.iter().any(|a| a.path().is_ident("cfg") || a.path().is_ident("cfg_attr"));
    if !module.chars().all(|c| c.is_ascii_alphanumeric() || "_-./".contains(c)) {
        return false;
    }
    match item {
        // Another name for a slice is written out where it is used.
        Item::Type(t) => t.generics.params.is_empty() && !matches!(&*t.ty, Type::Slice(_)) && given(&t.attrs) && !has_reference(&t.ty),
        Item::Enum(e) => e.generics.params.is_empty() && given(&e.attrs) && !e.variants.is_empty()
            && e.variants.iter().all(|v| plain(&v.ident) && given(&v.attrs) && v.fields.iter().all(|f| given(&f.attrs) && f.ident.as_ref().is_none_or(plain)))
            // Blood's variants start with a capital letter too.
            && (!carries(e) || e.variants.iter().all(|v| { let n = v.ident.to_string(); n.is_ascii() && n.starts_with(|c: char| c.is_ascii_uppercase()) })),
        Item::Struct(s) => s.generics.params.is_empty() && given(&s.attrs)
            && s.fields.iter().all(|f| given(&f.attrs) && f.ident.as_ref().is_none_or(plain)),
        _ => false,
    }
}

/// A field's name; those of `struct Days(u64)` have a number, which becomes `f0`.
pub fn field_name(i: usize, f: &Field) -> String { f.ident.as_ref().map_or_else(|| format!("f{i}"), |n| n.to_string()) }

fn wrap(outer: &str, inner: String) -> String {
    if inner.is_empty() { inner } else { format!("{outer}<{inner}>") }
}

/// The value type of a `Result<T, E>`.
fn ok_type(t: &Type) -> Option<&Type> {
    let Type::Path(p) = t else { return None };
    let last = p.path.segments.last()?;
    let PathArguments::AngleBracketed(a) = &last.arguments else { return None };
    match a.args.first()? {
        GenericArgument::Type(t) if last.ident == "Result" => Some(t),
        _ => None,
    }
}

/// A field that holds nothing, which a port leaves out.
pub fn hollow(f: &Field) -> bool { is_unit(&f.ty) || type_name(&f.ty) == "PhantomData" || f.attrs.iter().any(|a| a.path().is_ident("p2b_unseen")) }

/// An optional field whose type has no kind is left out as well, and is always None. Functions that name it, or its type,
/// aren't taken: to the others it makes no difference.
fn can_be_unseen(f: &Field) -> bool { f.ident.is_some() && type_name(&f.ty) == "Option" }

pub fn is_unit(t: &Type) -> bool { matches!(t, Type::Tuple(t) if t.elems.is_empty()) }

fn has_reference(t: &Type) -> bool {
    t.to_token_stream().to_string().contains('&')
}

fn arguments(t: &Type) -> Vec<&Type> {
    let Type::Path(p) = t else { return vec![] };
    let PathArguments::AngleBracketed(a) = &p.path.segments.last().unwrap().arguments else { return vec![] };
    a.args.iter().filter_map(|a| if let GenericArgument::Type(t) = a { Some(t) } else { None }).collect()
}

fn type_name(t: &Type) -> String {
    if let Type::Path(p) = t { p.path.segments.last().unwrap().ident.to_string() } else { String::new() }
}

/// The owned type to decode for a type that has a kind, written for the outside of module `ns`.
fn owned(t: &Type, scope: &Scope, ns: &str) -> String {
    let inner = |t: &Type| arguments(t).into_iter().map(|a| owned(a, scope, ns)).collect::<Vec<_>>().join(", ");
    match t {
        Type::Paren(p) => owned(&p.elem, scope, ns),
        Type::Group(g) => owned(&g.elem, scope, ns),
        Type::Reference(r) => owned(&r.elem, scope, ns),
        Type::Slice(s) => format!("Vec<{}>", owned(&s.elem, scope, ns)),
        Type::BareFn(f) => {
            let mut f = f.clone();
            if let ReturnType::Type(_, t) = &mut f.output { if type_name(t) == "Ordering" { **t = parse_quote!(std::cmp::Ordering) } }
            f.to_token_stream().to_string()
        }
        Type::Array(a) => format!("[{}; {}]", owned(&a.elem, scope, ns), scope.size(&a.len).unwrap_or(0)),
        Type::Tuple(t) => format!("({})", t.elems.iter().map(|e| owned(e, scope, ns)).collect::<Vec<_>>().join(", ")),
        _ => match type_name(t).as_str() {
            "str" => "String".into(),
            n if scope.data.contains_key(n) => format!("{ns}::{}", scope.shown(n)),
            n @ ("HashMap" | "BTreeMap" | "HashSet" | "BTreeSet" | "VecDeque" | "LinkedList") => format!("std::collections::{n}<{}>", inner(t)),
            n @ ("Rc" | "Arc" | "Box") if matches!(arguments(t)[..], [Type::Slice(_)]) || matches!(&arguments(t)[..], [x] if type_name(x) == "str") => {
                let of = match arguments(t)[0] { Type::Slice(s) => format!("[{}]", owned(&s.elem, scope, ns)), _ => "str".into() };
                format!("std::{}::{n}<{of}>", match n { "Rc" => "rc", "Arc" => "sync", _ => "boxed" })
            }
            n @ ("Rc" | "Arc") => format!("std::{}::{n}<{}>", if n == "Rc" { "rc" } else { "sync" }, inner(t)),
            "Ordering" => "std::cmp::Ordering".into(),
            "Iter" => format!("std::slice::Iter<'static, {}>", inner(t)),
            "IntoIter" => format!("std::vec::IntoIter<{}>", inner(t)),
            n @ ("Fuse" | "Peekable") => format!("std::iter::{n}<{}>", inner(t)),
            "Cow" => format!("std::borrow::Cow<'static, {}>", arguments(t)[0].to_token_stream()),
            "Range" => format!("std::ops::Range<{}>", inner(t)),
            n if n.starts_with("NonZero") => format!("std::num::{n}"),
            n @ ("Vec" | "Option" | "Box") => format!("{n}<{}>", inner(t)),
            n => n.into(),
        },
    }
}

/// Turns `v`, a reference to the decoded value, into what a parameter of type `t` takes. Inside another value
/// (not `outside`) there is nowhere to keep something made on the way, so that has no answer.
fn passing(t: &Type, v: &str, outside: bool) -> Option<String> {
    match t {
        Type::Paren(p) => passing(&p.elem, v, outside),
        Type::Group(g) => passing(&g.elem, v, outside),
        Type::Reference(r) => match &*r.elem {
            Type::Slice(s) if has_reference(&s.elem) => {
                outside.then_some(())?;
                Some(format!("&{v}.iter().map(|x| {}).collect::<Vec<_>>()[..]", passing(&s.elem, "x", false)?))
            }
            Type::Slice(_) => Some(format!("&{v}[..]")),
            e if type_name(e) == "str" => Some(format!("{v}.as_str()")),
            e if has_reference(e) => {
                outside.then_some(())?;
                Some(format!("&{}", passing(e, v, false)?))
            }
            _ => Some(v.into()),
        },
        Type::BareFn(_) => Some(format!("*{v}")),
        t if !has_reference(t) => Some(format!("{v}.clone()")),
        Type::Tuple(t) => {
            let parts: Option<Vec<String>> = t.elems.iter().enumerate().map(|(i, e)| passing(e, &format!("(&{v}.{i})"), false)).collect();
            Some(format!("({})", parts?.join(", ")))
        }
        Type::Array(a) => Some(format!("{v}.each_ref().map(|x| {})", passing(&a.elem, "x", false)?)),
        t => match (type_name(t).as_str(), &arguments(t)[..]) {
            ("Vec", [x]) => Some(format!("{v}.iter().map(|x| {}).collect::<Vec<_>>()", passing(x, "x", false)?)),
            ("HashSet" | "BTreeSet" | "VecDeque" | "LinkedList", [x]) => Some(format!("{v}.iter().map(|x| {}).collect()", passing(x, "x", false)?)),
            ("Option", [x]) => Some(format!("{v}.as_ref().map(|x| {})", passing(x, "x", false)?)),
            (_, [k, x]) => Some(format!("{v}.iter().map(|(k, x)| ({}, {})).collect()", passing(k, "k", false)?, passing(x, "x", false)?)),
            _ => None,
        },
    }
}

struct Module {
    name: String,
    /// It is from another crate, which isn't what is being ported.
    guest: bool,
    /// The crates that the project names and whose source isn't there, with the names of their packages.
    absent: HashMap<String, String>,
    text: String,
    file: File,
    /// The functions that change their arguments, which are read as giving them back.
    changes: HashMap<String, plain::Changes>,
    /// The functions that were methods.
    methods: HashMap<String, plain::Method>,
    /// The generic types, which are taken for one type each.
    made: HashMap<String, plain::Made>,
    /// The types that have lifetimes, and how many.
    lifetimes: HashMap<String, usize>,
    /// The functions that were generic, as they were.
    generic: HashMap<String, ItemFn>,
    /// The constants that belonged to types, as they are written.
    constants: HashMap<String, String>,
    /// Every `macro_rules!` of the project, as it is written.
    macros: Vec<String>,
    linked: link::Linked,
}

impl Module {
    /// Whether the file has its own way to clone a type.
    fn clones(&self, name: &str) -> bool {
        self.file.items.iter().any(|i| matches!(i, Item::Impl(ItemImpl { trait_: Some((_, t, _)), self_ty, .. }) if type_name(self_ty) == name && t.segments.last().is_some_and(|s| s.ident == "Clone")))
    }

    /// The file's own functions, without those that came from other files.
    fn functions(&self) -> impl Iterator<Item = &ItemFn> { functions(&self.file).filter(|f| !self.linked.homes.contains_key(&f.sig.ident.to_string())) }
}

fn rust_files(dir: &Path, out: &mut Vec<PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else { return };
    let mut entries: Vec<_> = entries.flatten().map(|e| e.path()).collect();
    entries.sort();
    for p in entries {
        let name = p.file_name().unwrap().to_string_lossy().into_owned();
        if p.is_dir() {
            if !name.starts_with('.') && !["target", "tests", "benches", "examples", "vendor", "node_modules"].contains(&name.as_str()) {
                rust_files(&p, out);
            }
        } else if name.ends_with(".rs") && name != "build.rs" && name != "tests.rs" {
            out.push(p);
        }
    }
}

/// A `static` that nothing can change is a constant.
fn fixed(s: &ItemStatic) -> Option<ItemConst> {
    let t = s.ty.to_token_stream().to_string();
    if !matches!(s.mutability, StaticMutability::None) || ["Cell", "Mutex", "Lock", "Atomic", "Once", "Lazy", "* mut"].iter().any(|n| t.contains(n)) { return None }
    Some(ItemConst { attrs: s.attrs.clone(), vis: s.vis.clone(), const_token: token::Const(s.static_token.span), ident: s.ident.clone(), generics: Default::default(),
        colon_token: s.colon_token, ty: s.ty.clone(), eq_token: s.eq_token, expr: s.expr.clone(), semi_token: s.semi_token })
}

fn load(src: &str) -> (Vec<Module>, Vec<String>) {
    let src = Path::new(src);
    let (mut files, mut skipped) = (vec![], vec![]);
    let root = if src.is_dir() {
        rust_files(src, &mut files);
        src
    } else {
        files.push(src.to_path_buf());
        src.parent().unwrap_or(src)
    };
    let build = cfg::Build::of(root);
    let mut sources = vec![];
    // What the project depends on is read as well when it is there, in a workspace: its types can be in signatures here.
    let mut crates = vec![(String::new(), root.to_path_buf(), files, build)];
    let mut at = 0;
    let mut absent = HashMap::new();
    // The outermost folder with a Cargo.toml is that of the project.
    let near = crates[0].1.ancestors().filter(|d| d.join("Cargo.toml").exists()).last().unwrap_or(root).to_path_buf();
    while at < crates.len() {
        // Those that a dependency has itself aren't the project's.
        if at > 0 && !crates[at].1.starts_with(&near) { at += 1; continue }
        for (name, dir, features) in crates[at].3.neighbours(&crates[at].1, &mut absent) {
            if crates.iter().any(|c| c.0 == name || c.1 == dir) { continue }
            let mut files = vec![];
            rust_files(&dir, &mut files);
            let build = cfg::Build::with(&dir, features);
            crates.push((name, dir, files, build));
        }
        at += 1;
    }
    for (krate, root, files, build) in &crates {
        for path in files {
            let rel = path.strip_prefix(root).unwrap_or(path).with_extension("");
            let mut parts: Vec<String> = rel.iter().map(|p| p.to_string_lossy().into_owned()).filter(|p| p != "src").collect();
            if parts.len() > 1 && parts.last().is_some_and(|p| p == "mod") {
                parts.pop();
            }
            if !krate.is_empty() { parts.insert(0, krate.clone()) }
            let parsed = std::fs::read_to_string(path).map_err(|e| e.to_string()).and_then(|text| {
                parse_file(&text).map(|file| (text, file)).map_err(|e| format!("line {}: {e}", e.span().start().line))
            });
            match parsed {
                Ok((text, mut file)) => {
                    syn::visit_mut::VisitMut::visit_file_mut(&mut cfg::Only(build), &mut file);
                    sources.push(link::Source { name: parts.join("/"), krate: krate.clone(), text, file });
                }
                Err(e) if krate.is_empty() => skipped.push(format!("{}: {e}", rel.display())),
                Err(_) => {}
            }
        }
    }
    let build = &crates[0].3;
    let others = macros::apart(&sources.iter().map(|s| (s.krate.as_str(), &s.file)).collect::<Vec<_>>());
    for (s, names) in sources.iter_mut().zip(&others).filter(|(_, names)| !names.is_empty()) {
        let text = macros::renamed(&s.text, names);
        let Ok(mut file) = parse_file(&text) else { continue };
        syn::visit_mut::VisitMut::visit_file_mut(&mut cfg::Only(crates.iter().find(|c| c.0 == s.krate).map_or(build, |c| &c.3)), &mut file);
        (s.text, s.file) = (text, file);
    }
    let macros: Vec<String> = sources.iter().flat_map(|s| s.file.items.iter().filter_map(|i| match i {
        Item::Macro(m) if m.ident.is_some() && !is_test(&m.attrs) => Some(source(&s.text, m.mac.path.span().join(m.span()).unwrap_or(m.span())).to_string()),
        _ => None,
    })).collect();
    let texts: Vec<File> = sources.iter().map(|s| s.file.clone()).collect();
    let mut all = macros::Macros::of(texts.iter(), build);
    for s in &mut sources {
        // What a macro writes can have macros too.
        for _ in 0..8 {
            let Some((text, mut file)) = all.items(&s.file, &s.text).and_then(|t| parse_file(&t).ok().map(|f| (t, f))) else { break };
            syn::visit_mut::VisitMut::visit_file_mut(&mut cfg::Only(crates.iter().find(|c| c.0 == s.krate).map_or(build, |c| &c.3)), &mut file);
            (s.text, s.file) = (text, file);
        }
        syn::visit_mut::VisitMut::visit_file_mut(&mut all, &mut s.file);
        for i in &mut s.file.items { if let Item::Static(x) = i { if let Some(c) = fixed(x) { *i = Item::Const(c) } } }
        // The tables of another crate aren't looked into, as nothing here can use them.
        if !s.krate.is_empty() { for i in &mut s.file.items { if let Item::Const(c) = i { if c.expr.span().byte_range().len() > 4000 { *c.expr = Expr::Verbatim(c.expr.to_token_stream()) } } } }
    }
    let project = link::Project::new(sources);
    // Files can have different types for one generic type, which is taken for one of them everywhere.
    let mut args = plain::Args::new();
    // Where the project's own types among those are, for the file of the generic type, which may not name them.
    let mut homes: HashMap<String, (usize, String)> = HashMap::new();
    // What is next to the project is only looked at as far as something leads there.
    let guests = project.names().iter().enumerate().filter(|(_, s)| !s.krate.is_empty()).map(|(n, _)| n).collect::<HashSet<_>>();
    let leads = |l: &link::Linked, left: &mut Vec<usize>, seen: &mut HashSet<usize>| for n in l.brought.iter().map(|b| b.1).chain(l.files.iter().copied()) { if guests.contains(&n) && seen.insert(n) { left.push(n) } };
    let (mut left, mut seen): (Vec<usize>, HashSet<usize>) = ((0..project.names().len()).filter(|n| !guests.contains(n)).rev().collect(), HashSet::new());
    while let Some(n) = left.pop() {
        let s = &project.names()[n];
        let read = guarded(|| {
            let mut file = s.file.clone();
            let mut linked = project.link(n, &mut file, &[]);
            let args = plain::plain(&mut file, &s.name, &s.text, &mut linked, &plain::Args::new()).args;
            (linked, args)
        });
        // It is said below.
        let Ok((linked, found)) = read else { continue };
        leads(&linked, &mut left, &mut seen);
        for (of, all) in found {
            let seen = args.entry(of).or_default();
            let mut words = HashSet::new();
            all.iter().flatten().for_each(|t| link::words(t.to_token_stream(), &mut words));
            for w in words { if let Some(home) = project.home(linked.homes.get(&w).unwrap_or(&format!("{}.{w}", s.name))) { homes.entry(w).or_insert(home); } }
            for a in all { if !seen.contains(&a) { seen.push(a) } }
        }
    }
    let mut out: Vec<Module> = project.names().iter().map(|s| Module { name: s.name.clone(), absent: absent.clone(), guest: !s.krate.is_empty(), text: String::new(), file: File { shebang: None, attrs: vec![], items: vec![] }, changes: HashMap::new(),
        methods: HashMap::new(), made: HashMap::new(), lifetimes: HashMap::new(), constants: HashMap::new(), generic: HashMap::new(), linked: Default::default(), macros: macros.clone() }).collect();
    left = (0..out.len()).filter(|n| !guests.contains(n)).collect();
    seen.clear();
    while let Some(n) = left.pop() {
        let s = &project.names()[n];
        let mut file = s.file.clone();
        let mut also = HashSet::new();
        args.iter().filter(|(of, _)| of.rsplit_once('.').is_some_and(|x| x.0 == s.name)).flat_map(|(_, all)| all.iter().flatten()).for_each(|t| link::words(t.to_token_stream(), &mut also));
        let mut also: Vec<(usize, String)> = also.iter().filter_map(|w| homes.get(w).cloned()).filter(|h| h.0 != n).collect();
        also.sort();
        let read = guarded(|| {
            let mut linked = project.link(n, &mut file, &also);
            let plain = plain::plain(&mut file, &s.name, &s.text, &mut linked, &args);
            (linked, plain)
        });
        let (linked, plain::Plain { changes, methods, made, lifetimes, constants, generic, .. }) = match read {
            Ok(v) => v,
            Err(why) => { if s.krate.is_empty() { skipped.push(format!("{}: {why}", s.name)) } continue }
        };
        leads(&linked, &mut left, &mut seen);
        out[n] = Module { name: s.name.clone(), absent: absent.clone(), guest: !s.krate.is_empty(), text: s.text.clone(), file, changes, methods, made, lifetimes, constants, generic, linked, macros: macros.clone() };
    }
    (out, skipped)
}

/// `use` declarations, flattened to (name in scope, full path).
fn imports(tree: &UseTree, prefix: &str, out: &mut Vec<(String, String)>) {
    let join = |name: &str| if prefix.is_empty() { name.to_string() } else { format!("{prefix}::{name}") };
    match tree {
        UseTree::Path(p) => imports(&p.tree, &join(&p.ident.to_string()), out),
        UseTree::Name(n) if n.ident == "self" => out.push((prefix.rsplit("::").next().unwrap().into(), prefix.into())),
        UseTree::Name(n) => out.push((n.ident.to_string(), join(&n.ident.to_string()))),
        UseTree::Rename(r) => out.push((r.rename.to_string(), join(&r.ident.to_string()))),
        UseTree::Glob(_) => out.push(("*".into(), prefix.into())),
        UseTree::Group(g) => g.items.iter().for_each(|t| imports(t, prefix, out)),
    }
}

/// The enum whose variants `use Shape::*` brings, for one entry of `imports`.
fn opened(name: &str, path: &str, s: &Scope) -> Option<String> {
    let of = path.rsplit("::").next().unwrap();
    (name == "*" && !is_std(path) && matches!(s.data.get(of), Some(Item::Enum(_)))).then(|| of.to_string())
}

/// The type in `size_of::<u64>`.
fn size_of(f: &Expr) -> Option<String> {
    let Expr::Path(p) = f else { return None };
    let last = p.path.segments.last().filter(|s| s.ident == "size_of")?;
    let PathArguments::AngleBracketed(a) = &last.arguments else { return None };
    match a.args.first()? { GenericArgument::Type(t) => Some(type_name(t)), _ => None }
}

/// How many bytes a value of a plain type has.
pub fn width(name: &str) -> Option<u64> {
    Some(match name { "u8" | "i8" | "bool" => 1, "u16" | "i16" => 2, "u32" | "i32" | "f32" | "char" => 4, "u64" | "i64" | "f64" | "usize" | "isize" => 8, "u128" | "i128" => 16, _ => return None })
}

/// The call in an `unsafe` block that only leaves out a check of its argument.
pub fn unchecked(u: &ExprUnsafe) -> Option<&Expr> {
    let [Stmt::Expr(e @ Expr::Call(c), None)] = &u.block.stmts[..] else { return None };
    let Expr::Path(p) = &*c.func else { return None };
    let name = p.path.segments.last()?.ident.to_string();
    (name == "from_utf8_unchecked" || (name == "new_unchecked" && p.path.segments.iter().any(|s| s.ident.to_string().starts_with("NonZero")))).then_some(e)
}

struct Scope {
    imports: HashMap<String, String>,
    functions: HashSet<String>,
    constants: HashSet<String>,
    statics: HashSet<String>,
    types: HashSet<String>,
    data: HashMap<String, Item>,
    idle: HashSet<String>, // functions that do nothing
    traits: HashSet<String>, // and names for the types that they give
    methods: HashSet<String>, // of the types in `data`
    homes: HashMap<String, String>, // what isn't from this file, as `file.name`
    sizes: HashMap<String, u64>, // the constants that can be the length of an array
    rounds: HashSet<String>, // the types that contain themselves
    indexes: HashMap<String, String>, // what a list can be indexed with, and the method that gives the number
    unseen: HashSet<String>, // the names of fields that are left out, and of their types
    odd: HashSet<String>, // the types whose Clone is written by hand, and those with one of them inside
    held: HashSet<String>, // those of them with an iterator that is cloned to see what is left of it
    made: HashMap<String, String>, // how the types that are generic are written outside their module: `Heap::<i64>`
}

impl Scope {
    /// Whether something of type `t` is cloned on its way in or out by a Clone that can do anything.
    fn altered(&self, t: &Type) -> bool {
        let mut names = HashSet::new();
        link::words(t.to_token_stream(), &mut names);
        let copies = passing(t, "x", true).is_some_and(|p| p != "x.clone()" && p.contains(".clone()")) || names.contains("Fuse") || names.contains("Peekable");
        names.iter().any(|n| self.held.contains(n) || copies && self.odd.contains(n))
    }

    /// Where `name` of file `module` lives, with its name there.
    fn place(&self, module: &str, name: &str) -> String { self.homes.get(name).cloned().unwrap_or_else(|| format!("{module}.{name}")) }

    fn boxed(&self, t: &Type) -> bool { matches!(t, Type::Path(p) if p.path.get_ident().is_some_and(|i| self.rounds.contains(&i.to_string()))) }

    fn shown<'s>(&'s self, name: &'s str) -> &'s str { self.made.get(name).map_or(name, |s| s) }

    /// The length of an array, when it is a number, a constant, or worked out from those.
    fn size(&self, e: &Expr) -> Option<u64> {
        match e {
            Expr::Lit(ExprLit { lit: Lit::Int(i), .. }) => i.base10_parse().ok(),
            Expr::Paren(p) => self.size(&p.expr),
            Expr::Group(g) => self.size(&g.expr),
            Expr::Cast(c) => self.size(&c.expr),
            Expr::Path(p) if p.path.segments.len() == 2 && p.path.segments[1].ident == "BITS" => Some(width(&p.path.segments[0].ident.to_string())? * 8),
            Expr::Path(p) => self.sizes.get(&p.path.get_ident()?.to_string()).copied(),
            Expr::Call(c) if c.args.is_empty() => width(&size_of(&c.func)?),
            Expr::Binary(b) => {
                let (x, y) = (self.size(&b.left)?, self.size(&b.right)?);
                match b.op {
                    BinOp::Add(_) => x.checked_add(y),
                    BinOp::Sub(_) => x.checked_sub(y),
                    BinOp::Mul(_) => x.checked_mul(y),
                    BinOp::Div(_) => x.checked_div(y),
                    BinOp::Rem(_) => x.checked_rem(y),
                    BinOp::Shl(_) if y < 32 => x.checked_mul(1 << y),
                    _ => None,
                }
            }
            _ => None,
        }
    }
}

fn is_std(path: &str) -> bool {
    matches!(path.split("::").next(), Some("std" | "core" | "alloc"))
}

fn is_test(attrs: &[Attribute]) -> bool {
    attrs.iter().any(|a| {
        let text = a.meta.to_token_stream().to_string();
        text == "test" || text.replace(' ', "").contains("cfg(test")
    })
}

/// What stands before the types of a generic type that has lifetimes as well.
fn always(m: &Module, of: &str) -> String { "'static, ".repeat(m.lifetimes.get(of).copied().unwrap_or(0)) }

/// How a type with lifetimes is written where its values are read: what those refer to is never freed.
fn lasting(m: &Module) -> impl Iterator<Item = (String, String)> + '_ { m.lifetimes.iter().filter(|(name, _)| !m.made.contains_key(*name)).map(|(name, n)| (name.clone(), format!("{name}::<{}>", vec!["'static"; *n].join(", ")))) }

/// Whether a Clone that is written by hand does what a derived one does: `Self { a: self.a, b: self.b.clone() }`.
fn clones_all(i: &ItemImpl) -> bool {
    let Some(f) = i.items.iter().find_map(|x| match x { ImplItem::Fn(f) if f.sig.ident == "clone" => Some(f), _ => None }) else { return false };
    let [Stmt::Expr(Expr::Struct(s), None)] = &f.block.stmts[..] else { return false };
    s.rest.is_none() && s.fields.iter().all(|f| {
        let (Member::Named(name), text) = (&f.member, f.expr.to_token_stream().to_string()) else { return false };
        [format!("self . {name}"), format!("self . {name} . clone ()"), "PhantomData".into()].contains(&text)
    })
}

fn scope(m: &Module) -> Scope {
    let (module, file) = (m.name.as_str(), &m.file);
    let mut s = Scope { imports: HashMap::new(), functions: HashSet::new(), constants: HashSet::new(), statics: HashSet::new(), types: HashSet::new(),
        data: HashMap::new(), idle: HashSet::new(), traits: HashSet::new(), methods: HashSet::new(), homes: m.linked.homes.clone(), indexes: m.linked.indexes.clone(), sizes: HashMap::new(), rounds: HashSet::new(), unseen: HashSet::new(), odd: HashSet::new(), held: HashSet::new(),
        made: m.made.iter().map(|(n, x)| { let args = &x.args; (n.clone(), format!("{}::<{}{}>", x.of, always(m, &x.of), quote::quote!(#(#args),*))) }).chain(lasting(m)).collect() };
    // One can be made from others that come later.
    loop {
        let before = s.sizes.len();
        for item in &file.items {
            let Item::Const(c) = item else { continue };
            if let Some(n) = s.size(&c.expr) { s.sizes.insert(c.ident.to_string(), n); }
        }
        if s.sizes.len() == before { break }
    }
    for item in &file.items {
        match item {
            Item::Use(u) => {
                let mut found = vec![];
                imports(&u.tree, "", &mut found);
                s.imports.extend(found);
            }
            Item::Fn(f) => {
                if f.sig.inputs.is_empty() && f.block.stmts.is_empty() { s.idle.insert(f.sig.ident.to_string()); }
                s.functions.insert(f.sig.ident.to_string());
            }
            Item::Const(c) => drop(s.constants.insert(c.ident.to_string())),
            Item::Static(c) => drop(s.statics.insert(c.ident.to_string())),
            Item::Struct(t) => drop(s.types.insert(t.ident.to_string())),
            Item::Enum(t) => drop(s.types.insert(t.ident.to_string())),
            Item::Type(t) => {
                if matches!(&*t.ty, Type::Path(TypePath { qself: Some(_), .. })) { s.traits.insert(t.ident.to_string()); }
                s.types.insert(t.ident.to_string());
            }
            Item::Trait(t) => { s.types.insert(t.ident.to_string()); s.traits.insert(t.ident.to_string()); }
            _ => {}
        }
        if is_data(item, module) {
            match item {
                Item::Struct(ItemStruct { ident, .. }) | Item::Enum(ItemEnum { ident, .. }) | Item::Type(ItemType { ident, .. }) => drop(s.data.insert(ident.to_string(), item.clone())),
                _ => {}
            }
        }
    }
    let by_hand: HashSet<String> = file.items.iter().filter_map(|i| if let Item::Impl(i) = i { Some(i) } else { None })
        .filter(|i| i.trait_.as_ref().is_some_and(|(_, t, _)| t.segments.last().unwrap().ident == "Clone") && !clones_all(i)).map(|i| type_name(&i.self_ty)).collect();
    let by_hand = |n: &String| by_hand.contains(n) || m.made.get(n).is_some_and(|x| by_hand.contains(&x.of));
    for name in s.data.keys() {
        if let Item::Struct(_) | Item::Enum(_) = &s.data[name] {
            let mut iterates = false;
            // Everything it leads to.
            let (mut seen, mut left) = (HashSet::new(), vec![name.clone()]);
            while let Some(n) = left.pop() {
                let Some(item) = s.data.get(&n) else { continue };
                let mut inside = HashSet::new();
                match item {
                    Item::Struct(x) => x.fields.iter().for_each(|f| link::words(f.ty.to_token_stream(), &mut inside)),
                    Item::Enum(e) => e.variants.iter().flat_map(|v| &v.fields).for_each(|f| link::words(f.ty.to_token_stream(), &mut inside)),
                    i => link::words(i.to_token_stream(), &mut inside),
                }
                iterates |= inside.contains("Fuse") || inside.contains("Peekable");
                left.extend(inside.into_iter().filter(|n| s.data.contains_key(n) && seen.insert(n.clone())));
            }
            if seen.contains(name) { s.rounds.insert(name.clone()); }
            if by_hand(name) || seen.iter().any(&by_hand) {
                s.odd.insert(name.clone());
                if iterates { s.held.insert(name.clone()); }
            }
        }
    }
    // A type that has no kind can't be copied out either.
    let names: Vec<String> = s.data.keys().cloned().collect();
    let place = Place { module, scope: &s };
    let gone: Vec<&String> = names.iter().filter(|n| place.declared(n, &s.data[*n], &[]).is_empty()).collect();
    let mut data = s.data.clone();
    gone.iter().for_each(|n| drop(data.remove(*n)));
    let mut unseen = HashSet::new();
    for item in data.values_mut() {
        let Item::Struct(x) = item else { continue };
        for f in x.fields.iter_mut().filter(|f| can_be_unseen(f)) {
            if !place.kind(&f.ty, &[]).is_empty() { continue }
            let mut names = HashSet::new();
            link::words(f.ty.to_token_stream(), &mut names);
            unseen.extend(names.into_iter().filter(|n| s.types.contains(n) || s.imports.get(n).is_some_and(|p| !is_std(p))));
            unseen.insert(f.ident.as_ref().unwrap().to_string());
            f.attrs.push(parse_quote!(#[p2b_unseen]));
        }
    }
    s.unseen = unseen;
    s.data = data;
    for item in &file.items {
        let Item::Impl(i) = item else { continue };
        // A clone is taken for a copy; one that isn't shows in what it gives.
        if i.trait_.as_ref().is_some_and(|(_, t, _)| t.segments.last().is_some_and(|s| s.ident == "Clone")) { continue }
        // What is only there for some of a generic type is told apart when it is called.
        if s.data.contains_key(&type_name(&i.self_ty)) && !i.generics.params.iter().any(|g| matches!(g, GenericParam::Type(_))) {
            // One of a trait that the type's own method hides stays there for `Trait::name(x)`: `x.name()` is the other.
            let hidden = |n: &str| i.trait_.is_some() && m.methods.get(&format!("{}_{n}", type_name(&i.self_ty))).is_some_and(|x| !x.of_trait);
            s.methods.extend(i.items.iter().filter_map(|x| if let ImplItem::Fn(f) = x { Some(f.sig.ident.to_string()) } else { None }).filter(|n| !hidden(n)));
        }
    }
    s
}

struct Uses<'a> {
    scope: &'a Scope,
    local: HashSet<String>,
    data: bool, // it has values of the module's data types
    named: HashSet<String>, // those types
    faults: HashSet<String>, // types that only an error has
    out: Vec<Value>,
}

impl Uses<'_> {
    fn note(&mut self, what: &str, name: &str, origin: &str) {
        self.out.push(json!({"what": what, "name": name, "origin": origin}));
    }
}

impl Uses<'_> {
    fn function(&mut self, name: &str) {
        if self.scope.idle.contains(name) { return }
        let (home, name) = self.scope.homes.get(name).and_then(|h| h.rsplit_once('.')).unwrap_or(("", name));
        self.note("function", name, home);
    }
}

/// The fields that values are made with: `Why { small, inner: None }`.
struct Filled(Vec<String>);
impl<'a> Visit<'a> for Filled {
    fn visit_expr_struct(&mut self, e: &'a ExprStruct) {
        self.0.extend(e.fields.iter().map(|f| f.member.to_token_stream().to_string()).filter(|n| e.fields.iter().any(|f| f.colon_token.is_some() && f.member.to_token_stream().to_string() == *n)));
        visit::visit_expr_struct(self, e);
    }
}

fn count(tokens: proc_macro2::TokenStream, name: &str) -> usize {
    tokens.into_iter().map(|t| match t { proc_macro2::TokenTree::Ident(i) => (i == name) as usize, proc_macro2::TokenTree::Group(g) => count(g.stream(), name), _ => 0 }).sum()
}

struct Locals(HashSet<String>);
impl<'a> Visit<'a> for Locals {
    fn visit_pat_ident(&mut self, p: &'a PatIdent) {
        self.0.insert(p.ident.to_string());
        visit::visit_pat_ident(self, p);
    }
    fn visit_item(&mut self, i: &'a Item) {
        match i {
            Item::Fn(f) => drop(self.0.insert(f.sig.ident.to_string())),
            Item::Const(c) => drop(self.0.insert(c.ident.to_string())),
            _ => {}
        }
        visit::visit_item(self, i);
    }
}

impl<'a> Visit<'a> for Uses<'_> {
    fn visit_expr_unsafe(&mut self, u: &'a ExprUnsafe) {
        if let Some(e) = unchecked(u) { return self.visit_expr(e) }
        self.note("unsafe", "", "");
    }
    fn visit_expr_await(&mut self, _: &'a ExprAwait) {
        self.note("generator", "", "");
    }
    fn visit_expr_method_call(&mut self, m: &'a ExprMethodCall) {
        // Only the fields are copied out, not what is implemented on them.
        if self.data && self.scope.methods.contains(&m.method.to_string()) {
            self.note("module", &m.method.to_string(), &format!("the method {}", m.method));
        } else if self.data {
            let mut all: Vec<String> = self.scope.data.keys().map(|t| format!("{t}_{}", m.method)).filter(|n| self.scope.functions.contains(n)).collect();
            all.sort();
            // `map` is mostly that of an Option, and not that of a type from another file.
            const EVERYWHERE: [&str; 22] = ["map", "and_then", "unwrap", "expect", "unwrap_or", "unwrap_or_else", "ok", "or", "or_else", "and", "filter", "iter", "len", "is_empty", "get", "push", "insert", "contains", "take",
                "next", "min", "max"];
            all.retain(|n| !EVERYWHERE.iter().any(|e| m.method == e) || !self.scope.homes.contains_key(n) && n.strip_suffix(&format!("_{}", m.method)).is_some_and(|t| self.named.contains(t)));
            for name in all { self.function(&name) }
        }
        visit::visit_expr_method_call(self, m);
    }
    fn visit_macro(&mut self, m: &'a Macro) {
        let name = m.path.segments.last().unwrap().ident.to_string();
        const STD: [&str; 16] = ["format", "vec", "matches", "assert", "assert_eq", "assert_ne", "debug_assert", "debug_assert_eq", "debug_assert_ne",
            "panic", "unreachable", "todo", "unimplemented", "write", "writeln", "concat"];
        if STD.contains(&name.as_str()) {
            // The arguments are ordinary expressions; what doesn't parse is left to the compiler.
            if let Ok(args) = m.parse_body_with(punctuated::Punctuated::<Expr, Token![,]>::parse_terminated) {
                args.iter().for_each(|e| self.visit_expr(e));
            }
        } else if ["print", "println", "eprint", "eprintln", "dbg", "env", "option_env", "include", "include_str", "include_bytes"].contains(&name.as_str()) {
            self.note("builtin", &format!("{name}!"), "");
        } else {
            self.note("module", &name, &format!("the macro {name}!"));
        }
    }
    fn visit_path(&mut self, p: &'a Path0) {
        visit::visit_path(self, p);
        let parts: Vec<String> = p.segments.iter().map(|s| s.ident.to_string()).collect();
        let first = parts[0].as_str();
        if self.faults.contains(first) {
            return;
        }
        if parts.len() == 1 {
            if self.local.contains(first) {
                return;
            }
            if self.scope.functions.contains(first) {
                return self.function(first);
            }
            if self.scope.constants.contains(first) {
                return self.note("constant", first, "");
            }
            if self.scope.statics.contains(first) {
                return self.note("variable", first, "");
            }
        }
        if let Some(item) = self.scope.data.get(first) {
            let variant = matches!(item, Item::Enum(e) if parts.len() == 2 && e.variants.iter().any(|v| v.ident == parts[1]));
            if parts.len() == 1 || variant {
                return;
            }
            let method = parts.join("_");
            if parts.len() == 2 && self.scope.functions.contains(&method) {
                return self.function(&method);
            }
            if parts.len() == 2 && parts[1] == "default" && derives(item, "Default") {
                return;
            }
        }
        if self.scope.traits.contains(first) && parts.len() == 2 { return }
        if self.scope.types.contains(first) {
            return self.note("module", first, &format!("the type {first}"));
        }
        let full = match self.scope.imports.get(first) {
            Some(path) if parts.len() == 1 => path.clone(),
            Some(path) => format!("{path}::{}", parts[1..].join("::")),
            None if matches!(first, "std" | "core" | "alloc" | "crate" | "super" | "self") => parts.join("::"),
            None if parts.len() > 1 && first.starts_with(|c: char| c.is_lowercase()) && width(first).is_none() && first != "str" && !self.local.contains(first) => return self.note("module", first, &format!("the crate {first}")),
            None => return, // the prelude, a primitive type, or something only the compiler can tell
        };
        if is_std(&full) {
            if full.ends_with("::PhantomData") { return }
            let part: Vec<&str> = full.split("::").collect();
            self.note("module", part.last().unwrap(), &format!("std::{}", part.get(1).unwrap_or(&"")));
        } else {
            self.note("module", first, &full);
        }
    }
}
use syn::Path as Path0;

/// Whether `derive` gives a type this.
fn derives(item: &Item, name: &str) -> bool {
    let (Item::Struct(ItemStruct { attrs, .. }) | Item::Enum(ItemEnum { attrs, .. })) = item else { return false };
    attrs.iter().filter(|a| a.path().is_ident("derive")).any(|a| {
        a.parse_args_with(punctuated::Punctuated::<Path0, Token![,]>::parse_terminated).is_ok_and(|all| all.iter().any(|p| p.segments.last().unwrap().ident == name))
    })
}

fn attributes_ok(attrs: &[Attribute]) -> bool {
    attrs.iter().all(|a| {
        let p = a.path();
        ["doc", "inline", "must_use", "allow", "expect", "warn", "deny", "cold", "track_caller", "rustfmt", "deprecated", "non_exhaustive"].iter().any(|n| p.is_ident(n)) || p.segments.len() > 1
    })
}

/// Where the source of a function starts; the types in its signature can come from elsewhere.
fn first_token(sig: &Signature) -> proc_macro2::Span {
    sig.constness.map(|t| t.span).or(sig.asyncness.map(|t| t.span)).or(sig.unsafety.map(|t| t.span)).or(sig.abi.as_ref().map(|a| a.extern_token.span)).unwrap_or(sig.fn_token.span)
}

/// The texts and numbers in a function and in the constants it names.
fn hints(m: &Module, f: &ItemFn) -> Vec<Value> {
    fn read(all: proc_macro2::TokenStream, out: &mut Vec<Value>, names: &mut Vec<String>) {
        for t in all {
            let new = match t {
                proc_macro2::TokenTree::Group(g) => { read(g.stream(), out, names); continue }
                proc_macro2::TokenTree::Ident(i) => { names.push(i.to_string()); continue }
                proc_macro2::TokenTree::Punct(_) => continue,
                proc_macro2::TokenTree::Literal(l) => match Lit::new(l) {
                    // A text with holes is for people.
                    Lit::Str(s) if s.value().len() <= 40 && !s.value().contains('{') => json!(s.value()),
                    Lit::Char(c) => json!(c.value().to_string()),
                    Lit::Byte(b) => json!(b.value()),
                    Lit::Int(i) => match i.base10_parse::<i64>() { Ok(n) => json!(n), _ => continue },
                    Lit::Float(x) => match x.base10_parse::<f64>() { Ok(x) if x.is_finite() => json!(x), _ => continue },
                    _ => continue,
                },
            };
            if out.len() < 40 && !out.contains(&new) { out.push(new) }
        }
    }
    let (mut out, mut names) = (vec![], vec![]);
    read(f.block.to_token_stream(), &mut out, &mut names);
    for i in &m.file.items { if let Item::Const(c) = i { if names.contains(&c.ident.to_string()) { read(c.expr.to_token_stream(), &mut out, &mut vec![]) } } }
    out.into_iter().map(|v| json!(v.to_string())).collect()
}

fn describe(m: &Module, s: &Scope, f: &ItemFn) -> Value {
    let place = Place { module: &m.name, scope: s };
    let mut params = vec![];
    let mut trouble = "";
    let mut local = Locals(HashSet::new());
    for (i, a) in f.sig.inputs.iter().enumerate() {
        let FnArg::Typed(a) = a else { continue };
        local.visit_pat(&a.pat);
        let name = match &*a.pat {
            Pat::Ident(p) => p.ident.to_string().trim_start_matches("r#").to_string(),
            _ => format!("arg{i}"),
        };
        if matches!(&*a.ty, Type::Reference(r) if r.mutability.is_some()) {
            trouble = "changes its arguments";
        }
        let k = if let Type::BareFn(f) = &*a.ty { place.function(f) } else if passing(&a.ty, "x", true).is_some() && !s.altered(&a.ty) { place.kind(&a.ty, &[]) } else { String::new() };
        params.push(json!({"name": name, "kind": k}));
    }
    local.visit_block(&f.block);
    if f.sig.generics.params.iter().any(|g| !matches!(g, GenericParam::Lifetime(_))) {
        trouble = "is generic";
    }
    if f.sig.asyncness.is_some() {
        trouble = "is a generator or coroutine";
    }
    if safe::truly(f) {
        trouble = "is unsafe";
    }
    if !attributes_ok(&f.attrs) {
        trouble = "has an attribute that changes how it's built";
    }
    let mut named = HashSet::new();
    link::words(f.to_token_stream(), &mut named);
    // Those that only fill it in don't depend on it, and neither do those that call them.
    let mut made = Filled(vec![]);
    made.visit_item_fn(f);
    let filled = |n: &str| s.types.contains(n) || made.0.iter().filter(|m| *m == n).count() == count(f.to_token_stream(), n);
    let all: Vec<&String> = named.iter().filter(|n| s.unseen.contains(*n)).collect();
    let how = if all.iter().all(|n| filled(n)) { "makes" } else { "uses" };
    let unseen = all.into_iter().filter(|n| how == "makes" || !filled(n)).min().map(|n| format!("{how} {n}, whose type has no equal in Blood")).unwrap_or_default();
    if trouble.is_empty() { trouble = &unseen }
    // What it is handed or gives back could be read, if only it was there.
    let mut words = HashSet::new();
    link::words(f.sig.to_token_stream(), &mut words);
    let from = |n: &String| s.imports.get(n).map_or(n.as_str(), |p| p.trim_start_matches("::").split("::").next().unwrap()).to_string();
    let missing = words.iter().filter_map(|n| m.absent.get(&from(n))).min().map(|n| format!("needs the source of `{n}`; run cargo fetch")).unwrap_or_default();
    if !missing.is_empty() { trouble = &missing }
    let output = m.changes.get(&f.sig.ident.to_string()).and_then(|c| c.output.clone()).or(match &f.sig.output { ReturnType::Type(_, t) => Some((**t).clone()), _ => None });
    let faults = output.iter().filter(|t| ok_type(t).is_some()).filter_map(|t| arguments(t).get(1).map(|e| type_name(e))).filter(|n| s.types.contains(n)).collect();
    let mut uses = Uses { scope: s, local: local.0, data: !mentions(f, s).is_empty(), named: mentions(f, s), faults, out: vec![] };
    uses.visit_block(&f.block);
    let returns = match &f.sig.output {
        ReturnType::Default => String::new(),
        // Whether it fails is an answer.
        ReturnType::Type(_, t) if ok_type(t).is_some_and(is_unit) => "()".into(),
        ReturnType::Type(_, t) if s.altered(t) => String::new(),
        ReturnType::Type(_, t) => match place.kind(ok_type(t).unwrap_or(t), &[]) { k if k.is_empty() => wrap("Vec", place.given(t)), k => k },
    };
    let (from, to) = (first_token(&f.sig).start().line, f.block.span().end().line);
    json!({"hints": hints(m, f), "module": m.name, "name": f.sig.ident.to_string(), "line": from, "lines": to - from + 1, "trouble": trouble,
        "params": params, "returns": returns, "uses": uses.out})
}

fn functions(file: &File) -> impl Iterator<Item = &ItemFn> {
    file.items.iter().filter_map(|i| match i {
        Item::Fn(f) if !is_test(&f.attrs) && f.sig.ident != "main" => Some(f),
        _ => None,
    })
}

thread_local! {
    static FAILED: std::cell::RefCell<String> = const { std::cell::RefCell::new(String::new()) };
    static GUARDED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) };
}

/// What `f` gives, or what it failed on: one function that this adapter has a mistake for shouldn't stop a whole project.
fn guarded<T>(f: impl FnOnce() -> T) -> std::result::Result<T, String> {
    GUARDED.set(true);
    let out = std::panic::catch_unwind(std::panic::AssertUnwindSafe(f)).map_err(|_| format!("the adapter failed on it: {}", FAILED.take()));
    GUARDED.set(false);
    out
}

/// Keeps what a panic says, with its place, for `guarded`; without one it is shown.
fn keep_panics() {
    std::panic::set_hook(Box::new(|p| {
        let said = p.payload().downcast_ref::<&str>().map(|s| s.to_string()).or(p.payload().downcast_ref::<String>().cloned()).unwrap_or_default();
        let at = p.location().map(|l| format!(" ({}:{})", l.file(), l.line())).unwrap_or_default();
        let said = format!("{}{at}", said.lines().next().unwrap_or(""));
        if GUARDED.get() { FAILED.set(said) } else { eprintln!("{said}") }
    }));
}

/// A function that can't be told about, for `why`.
fn untold(m: &Module, f: &ItemFn, why: &str) -> Value {
    let (from, to) = (first_token(&f.sig).start().line, f.block.span().end().line);
    json!({"module": m.name, "name": f.sig.ident.to_string(), "line": from, "lines": to - from + 1, "trouble": why, "params": [], "returns": "", "uses": []})
}

fn facts(src: &str) {
    let (modules, skipped) = load(src);
    let scopes: Vec<std::cell::OnceCell<std::result::Result<Scope, String>>> = modules.iter().map(|_| Default::default()).collect();
    let told = |n: usize, f: &ItemFn| match scopes[n].get_or_init(|| guarded(|| scope(&modules[n]))) {
        Ok(s) => guarded(|| describe(&modules[n], s, f)).unwrap_or_else(|why| untold(&modules[n], f, &why)),
        Err(why) => untold(&modules[n], f, why),
    };
    let mut out: Vec<Value> = modules.iter().enumerate().filter(|(_, m)| !m.guest).flat_map(|(n, m)| m.functions().map(move |f| (n, f))).map(|(n, f)| told(n, f)).collect();
    // What those call in other crates is told too, as it has to be as pure as they are.
    let mut others: HashMap<String, (usize, &ItemFn)> = modules.iter().enumerate().filter(|(_, m)| m.guest).flat_map(|(n, m)| m.functions().map(move |f| (format!("{}.{}", m.name, f.sig.ident), (n, f)))).collect();
    let mut at = 0;
    while at < out.len() && !others.is_empty() {
        let home = out[at]["module"].as_str().unwrap_or("").to_string();
        let calls: Vec<String> = out[at]["uses"].as_array().into_iter().flatten().filter(|u| u["what"] == "function").map(|u| {
            let origin = u["origin"].as_str().filter(|o| !o.is_empty()).unwrap_or(&home);
            format!("{origin}.{}", u["name"].as_str().unwrap_or(""))
        }).collect();
        for c in calls { if let Some((n, f)) = others.remove(&c) { let mut one = told(n, f); one["guest"] = json!(true); out.push(one) } }
        at += 1;
    }
    println!("{}", json!({"root": src, "functions": out, "skipped": skipped}));
}

fn source(text: &str, span: Span) -> &str {
    &text[span.byte_range()]
}

/// The module's data types that something names, and those inside them.
fn mentions(what: &impl ToTokens, s: &Scope) -> HashSet<String> {
    fn words(tokens: proc_macro2::TokenStream, out: &mut Vec<String>) {
        for t in tokens {
            match t {
                proc_macro2::TokenTree::Ident(i) => out.push(i.to_string()),
                proc_macro2::TokenTree::Group(g) => words(g.stream(), out),
                _ => {}
            }
        }
    }
    let (mut found, mut left) = (HashSet::new(), vec![]);
    words(what.to_token_stream(), &mut left);
    while let Some(name) = left.pop() {
        if let Some(item) = s.data.get(&name) {
            if found.insert(name) { words(item.to_token_stream(), &mut left) }
        }
    }
    found
}

/// A data type without the attributes that need its crate. One that is passed gets Clone, to be passed more than once.
fn copied(item: &Item, passed: bool) -> String {
    let mut derived = vec![];
    if passed { derived.push("Clone".to_string()) }
    let mut keep = |attrs: &[Attribute]| {
        for a in attrs.iter().filter(|a| a.path().is_ident("derive")) {
            let Ok(names) = a.parse_args_with(punctuated::Punctuated::<Path0, Token![,]>::parse_terminated) else { continue };
            derived.extend(names.iter().map(|p| p.segments.last().unwrap().ident.to_string())
                .filter(|n| *n == "Clone" && !passed || ["Copy", "Debug", "PartialEq", "Eq", "PartialOrd", "Ord", "Hash", "Default"].contains(&n.as_str())));
        }
    };
    let public: Visibility = parse_quote!(pub);
    let mut item = item.clone();
    match &mut item {
        Item::Struct(s) => {
            keep(&s.attrs);
            s.attrs.clear();
            s.vis = public.clone();
            s.fields.iter_mut().for_each(|f| { f.attrs.clear(); f.vis = public.clone() });
        }
        Item::Enum(e) => {
            keep(&e.attrs);
            e.attrs.clear();
            e.vis = public;
            e.variants.iter_mut().for_each(|v| {
                v.attrs.retain(|a| a.path().is_ident("default"));
                v.fields.iter_mut().for_each(|f| f.attrs.clear());
            });
        }
        Item::Type(t) => {
            t.attrs.clear();
            t.vis = public;
            return format!("{}\n", t.to_token_stream());
        }
        _ => {}
    }
    format!("#[derive({})] {}\n", derived.join(", "), item.to_token_stream())
}

/// How a copied type is read and written: a struct as an object, an enum as its variant's name, or as an object with
/// that one key when any variant has values.
fn encoding(item: &Item, ns: &str, s: &Scope) -> String {
    let own = match item { Item::Struct(ItemStruct { ident, .. }) | Item::Enum(ItemEnum { ident, .. }) => ident.to_string(), _ => String::new() };
    let own = s.shown(&own);
    // What comes back may refer to something that isn't kept.
    let any = own.replace("'static", "'_");
    match item {
        Item::Struct(s) => {
            let nothing: String = s.fields.iter().enumerate().filter(|(_, f)| hollow(f)).map(|(i, f)| format!("{}: Default::default(), ", f.ident.as_ref().map_or_else(|| i.to_string(), |n| n.to_string()))).collect();
            let names: Vec<(String, String)> = s.fields.iter().enumerate().filter(|(_, f)| !hollow(f)).map(|(i, f)| (field_name(i, f), f.ident.as_ref().map_or_else(|| i.to_string(), |n| n.to_string()))).collect();
            let read: String = names.iter().map(|(n, own)| format!("{own}: p2b::Arg::arg(v.get({n:?})), ")).collect();
            let write: String = names.iter().enumerate().map(|(i, (n, own))| format!("out.push_str({:?}); ok &= self.{own}.put(out); ", format!("{}\"{n}\":", if i > 0 { "," } else { "" }))).collect();
            format!("impl p2b::Arg for {ns}::{0} {{ fn arg(v: &p2b::Json) -> Self {{ {ns}::{0} {{ {read}{nothing}}} }} }}\nimpl p2b::Reply for {ns}::{any} {{ fn put(&self, out: &mut String) -> bool {{ let mut ok = true; out.push('{{'); {write}out.push('}}'); ok }} }}\n", own)
        }
        Item::Enum(e) if carries(e) => {
            let (mut read, mut write) = (String::new(), String::new());
            for v in &e.variants {
                let name = v.ident.to_string();
                // `Circle { 0: x }` is another way to write `Circle(x)`.
                let fields: Vec<(String, String)> = v.fields.iter().enumerate().map(|(i, f)| (field_name(i, f), f.ident.as_ref().map_or_else(|| i.to_string(), |n| n.to_string()))).collect();
                let given: String = fields.iter().map(|(n, own)| format!("{own}: p2b::Arg::arg(v.get({n:?})), ")).collect();
                let taken: String = fields.iter().enumerate().map(|(i, (_, own))| format!("{own}: x{i}, ")).collect();
                let put: String = fields.iter().enumerate().map(|(i, (n, _))| format!("out.push_str({:?}); ok &= x{i}.put(out); ", format!("{}\"{n}\":", if i > 0 { "," } else { "" }))).collect();
                read += &format!("{name:?} => {ns}::{own}::{name} {{ {given}}}, ");
                write += &format!("{ns}::{any}::{name} {{ {taken}}} => {{ out.push_str({:?}); {put}}} ", format!("{{\"{name}\":{{"));
            }
            format!("impl p2b::Arg for {ns}::{0} {{ fn arg(v: &p2b::Json) -> Self {{ let (name, v) = v.only(); match name {{ {read}_ => panic!() }} }} }}\nimpl p2b::Reply for {ns}::{any} {{ fn put(&self, out: &mut String) -> bool {{ let mut ok = true; match self {{ {write}}} out.push_str(\"}}}}\"); ok }} }}\n", own)
        }
        Item::Enum(e) => {
            let read: String = e.variants.iter().map(|v| format!("{:?} => {ns}::{}::{}, ", v.ident.to_string(), e.ident, v.ident)).collect();
            let write: String = e.variants.iter().map(|v| format!("{ns}::{}::{} => {:?}, ", e.ident, v.ident, v.ident.to_string())).collect();
            format!("impl p2b::Arg for {ns}::{0} {{ fn arg(v: &p2b::Json) -> Self {{ match v.text() {{ {read}_ => panic!() }} }} }}\nimpl p2b::Reply for {ns}::{0} {{ fn put(&self, out: &mut String) -> bool {{ (match self {{ {write}}}).put(out) }} }}\n", e.ident)
        }
        _ => String::new(),
    }
}

/// The inside of a tuple.
fn listed(all: &[String]) -> String { all.iter().map(|x| format!("{x},")).collect() }

/// The lines of a text that grows, without counting all of it again each time.
#[derive(Default)]
struct Counted { at: usize, ends: usize }

impl Counted {
    fn lines(&mut self, text: &str) -> usize {
        self.ends += text.as_bytes()[self.at..].iter().filter(|b| **b == b'\n').count();
        self.at = text.len();
        self.ends + (!text.is_empty() && !text.ends_with('\n')) as usize
    }
}

/// A trait in parts that are lines of their own, so that one that can't be built leaves the others: what it asks for,
/// which the types that have it do without, and its methods. A part without a name is needed for all.
fn trait_parts(t: &ItemTrait) -> Vec<(String, String)> {
    fn asks(of: &str, all: &punctuated::Punctuated<TypeParamBound, Token![+]>, out: &mut Vec<(String, String)>) {
        out.push((String::new(), ":".into()));
        for (i, b) in all.iter().enumerate() { out.push((format!("{of}: {i}"), format!("{} +", b.to_token_stream()))) }
    }
    let (name, generics, whole, r#unsafe) = (&t.ident, &t.generics, &t.generics.where_clause, &t.unsafety);
    let mut out = vec![(String::new(), quote::quote!(pub #r#unsafe trait #name #generics).to_string())];
    asks("", &t.supertraits, &mut out);
    out.push((String::new(), quote::quote!(#whole).to_string() + " {"));
    for x in &t.items {
        match x {
            TraitItem::Fn(f) => out.push((format!(".{}", f.sig.ident), if f.default.is_some() { or_missing(&f.sig, f) } else { f.to_token_stream().to_string() })),
            TraitItem::Type(x) if x.generics.params.is_empty() && x.default.is_none() => {
                out.push((String::new(), format!("type {}", x.ident)));
                asks(&format!(".{}", x.ident), &x.bounds, &mut out);
                out.push((String::new(), ";".into()));
            }
            x => out.push((String::new(), x.to_token_stream().to_string())),
        }
    }
    out.push((String::new(), "}".into()));
    out
}

/// An implementation of a trait in parts, in the same way.
fn impl_parts(i: &ItemImpl) -> Vec<(String, String)> {
    let text = ItemImpl { items: vec![], ..i.clone() }.to_token_stream().to_string();
    let mut out = vec![(String::new(), text.trim_end().trim_end_matches('}').to_string())];
    for x in &i.items {
        out.push(match x {
            ImplItem::Fn(f) => (format!(".{}", f.sig.ident), or_missing(&f.sig, f)),
            x => (String::new(), x.to_token_stream().to_string()),
        });
    }
    out.push((String::new(), "}".into()));
    out
}

/// Between the two forms of a method.
const MISSING: &str = "\0";

fn or_missing(sig: &Signature, whole: &impl ToTokens) -> String {
    let mut sig = sig.clone();
    // A body has no use for `mut`, and some patterns can't be left without one.
    for (i, a) in sig.inputs.iter_mut().enumerate() { if let FnArg::Typed(a) = a { *a.pat = Pat::Ident(PatIdent { attrs: vec![], by_ref: None, mutability: None, ident: Ident::new(&format!("a{i}"), proc_macro2::Span::call_site()), subpat: None }) } }
    format!("{}{MISSING}{}", whole.to_token_stream(), quote::quote!(#sig { crate::p2b::missing() }))
}

/// A function, or an implementation with one, in the form that only says that it's missing. Those that call it still build.
fn only_said(text: &str) -> Option<String> {
    let missing = |sig: &Signature| Some(format!("{}\n", or_missing(sig, &quote::quote!()).split_once(MISSING)?.1));
    match syn::parse_str(text).ok()? {
        Item::Fn(f) => Some(format!("pub {}", missing(&f.sig)?)),
        Item::Impl(i) => {
            let [ImplItem::Fn(f)] = &i.items[..] else { return None };
            let head = ItemImpl { items: vec![], ..i.clone() }.to_token_stream().to_string();
            Some(format!("{} pub {} }}\n", head.trim_end().strip_suffix('}')?, missing(&f.sig)?.trim_end()))
        }
        _ => None,
    }
}

/// Whether a key is that of what a trait asks for.
fn is_ask(key: &str) -> bool { key.starts_with('#') && key.contains(".trait ") && key.contains(": ") }

/// Write the copied functions. Also returns each function's lines in the result. What only helps them has a key that
/// starts with `#`, and stays out when it is in `dropped`.
fn assemble(modules: &[Module], wanted: &HashSet<String>, dropped: &HashSet<String>) -> (String, Vec<(String, usize, usize)>) {
    let mut out = String::from("#![allow(warnings)] extern crate alloc;\n");
    let (mut on, mut glued) = (Counted::default(), Counted::default());
    let (mut calls, mut times, mut places) = (String::new(), String::new(), vec![]);
    let (mut glue, mut glue_places, mut keys) = (String::new(), vec![], vec![]);
    for (i, text) in modules.first().map(|m| &m.macros[..]).unwrap_or_default().iter().enumerate() {
        let key = format!("#macro {i}");
        if dropped.contains(&key) { continue }
        let start = on.lines(&out) + 1;
        out += text;
        out.push('\n');
        places.push((key, start, on.lines(&out)));
    }
    // Every file is a module of its own, with what it uses of the others brought in by name.
    let mut there: Vec<usize> = (0..modules.len()).filter(|n| modules[*n].functions().any(|f| wanted.contains(&format!("{}.{}", modules[*n].name, f.sig.ident)))).collect();
    let mut at = 0;
    while at < there.len() {
        let l = &modules[there[at]].linked;
        for n in l.brought.iter().map(|b| b.1).chain(l.files.iter().copied()) { if !there.contains(&n) { there.push(n) } }
        at += 1;
    }
    there.sort();
    let scopes: HashMap<usize, Scope> = there.iter().map(|n| {
        let mut s = scope(&modules[*n]);
        // The types in `Heap::<Job>` are looked for from outside of the module, also those in `Heap::<Pair<Job>>`.
        for _ in 0..8 {
            let made: HashMap<String, String> = modules[*n].made.iter().map(|(name, x)| (name.clone(), format!("{}::<{}{}>", x.of, always(&modules[*n], &x.of), x.args.iter().map(|t| owned(t, &s, &format!("m{n}"))).collect::<Vec<_>>().join(", ")))).chain(lasting(&modules[*n])).collect();
            if made == s.made { break }
            s.made = made;
        }
        (*n, s)
    }).collect();
    // The types that functions are handed or give, whose compile errors belong to all of those functions.
    let mut passed: HashMap<(usize, String), Vec<String>> = HashMap::new();
    // Those that something is handed, to be cloned for it; an error may hold what can't be.
    let mut handed: HashSet<(usize, String)> = HashSet::new();
    let (mut others, mut cloned): (std::collections::BTreeMap<String, (usize, String, Vec<String>)>, HashSet<(usize, String)>) = Default::default();
    for (n, s) in &scopes {
        let m = &modules[*n];
        for f in m.functions() {
            let key = format!("{}.{}", m.name, f.sig.ident);
            if !wanted.contains(&key) { continue }
            let mut of = mentions(f, s);
            if let Some(x) = m.methods.get(&f.sig.ident.to_string()) { of.extend(mentions(&Ident::new(&x.of, proc_macro2::Span::call_site()), s)) }
            let mut taken = mentions(&f.sig.inputs, s);
            if let Some(x) = m.methods.get(&f.sig.ident.to_string()) { taken.extend(mentions(&Ident::new(&x.of, proc_macro2::Span::call_site()), s)) }
            for name in of {
                let is_taken = taken.contains(&name);
                if let Some(x) = m.made.get(&name).filter(|x| x.of != name) {
                    // One of a generic type's other forms: it is read and written once, whoever has it.
                    let base = m.linked.brought.iter().find(|b| b.0 == x.of).map_or((*n, x.of.clone()), |b| (b.1, b.2.clone()));
                    cloned.insert(base);
                    others.entry(s.place(&m.name, &name)).or_insert((*n, name.clone(), vec![])).2.push(key.clone());
                    continue;
                }
                let home = m.linked.brought.iter().find(|b| b.0 == name).map_or((*n, name), |b| (b.1, b.2.clone()));
                if is_taken { handed.insert(home.clone()); }
                passed.entry(home).or_default().push(if is_taken { key.clone() } else { format!("~{key}") });
            }
        }
    }
    for (n, name, users) in others.values() {
        let from = glued.lines(&glue) + 1;
        glue += &encoding(&scopes[n].data[name], &format!("m{n}"), &scopes[n]);
        for k in users { glue_places.push((k.clone(), from, glued.lines(&glue))) }
    }
    for n in there {
        let (m, s) = (&modules[n], &scopes[&n]);
        let ns = format!("m{n}");
        out += &format!("pub mod {ns} {{\nuse super::p2b::Arg as _P2bArg;\n");
        let mut extras: Vec<(String, String)> = vec![];
        for (own, from, name) in &m.linked.brought { extras.push((format!("use {own}"), format!("pub use super::m{from}::{name} as {own};"))) }
        for (i, item) in m.file.items.iter().enumerate() {
            let own = i < m.linked.own;
            match item {
                Item::Use(u) if own => {
                    let mut found = vec![];
                    imports(&u.tree, "", &mut found);
                    // Without it, a pattern with only a variant's name would be a new variable.
                    for of in found.iter().filter_map(|(n, p)| opened(n, p, s)) { extras.push((format!("use {of}::*"), format!("use {of}::*;"))) }
                    for (name, path) in found.into_iter().filter(|(_, p)| is_std(p)) {
                        let path = path.replacen("alloc::", "std::", 1);
                        extras.push((format!("use {name} {path}"), if name == "*" { format!("use {path}::*;") } else { format!("use {path} as {name};") }));
                    }
                }
                Item::Const(c) => if let Some(text) = m.constants.get(&c.ident.to_string()) { extras.push((format!("const {}", c.ident), text.clone())) }
                    else if own && !is_test(&c.attrs) { extras.push((format!("const {}", c.ident), ItemConst { attrs: vec![], vis: parse_quote!(pub), ..c.clone() }.to_token_stream().to_string())) },
                Item::Trait(t) if own && !is_test(&t.attrs) => {
                    let whole = format!("#{}.trait {}", m.name, t.ident);
                    if dropped.contains(&whole) { continue }
                    for (part, text) in trait_parts(t) { extras.push((format!("trait {}{part}", t.ident), text)) }
                }
                Item::Struct(ItemStruct { ident, attrs, .. }) | Item::Enum(ItemEnum { ident, attrs, .. }) | Item::Type(ItemType { ident, attrs, .. }) if own && !is_test(attrs) => {
                    let name = ident.to_string();
                    let users = passed.get(&(n, name.clone())).filter(|_| s.data.contains_key(&name));
                    let start = on.lines(&out) + 1;
                    let Some(users) = users else { extras.push((format!("type {name}"), copied(m.linked.types.get(&name).unwrap_or(item), cloned.contains(&(n, name.clone())) && !m.clones(&name)))); continue };
                    out += &copied(m.linked.types.get(&name).unwrap_or(item), handed.contains(&(n, name.clone())) && !m.clones(&name));
                    let from = glued.lines(&glue) + 1;
                    glue += &encoding(&s.data[&name], &ns, s);
                    for k in users {
                        places.push((k.clone(), start, on.lines(&out)));
                        glue_places.push((k.trim_start_matches('~').into(), from, glued.lines(&glue)));
                    }
                }
                _ => {}
            }
        }
        let freed: HashSet<(&str, &str)> = m.methods.values().map(|x| (m.made.get(&x.of).map_or(x.of.as_str(), |f| f.of.as_str()), x.name.as_str())).collect();
        for (i, x) in m.linked.impls.iter().enumerate() {
            if dropped.contains(&format!("#{}.impl {i}", m.name)) { continue }
            for (part, text) in impl_parts(x) { extras.push((format!("impl {i}{part}"), text)) }
        }
        // `impl<T> Answer<T>` can be for another name of the type.
        let real = |of: &str| m.linked.other.get(of).cloned().unwrap_or(of.to_string());
        for (i, (of, name, text)) in m.linked.methods.iter().enumerate() { if !freed.contains(&(real(of).as_str(), name.as_str())) { extras.push((format!("method {i}"), text.clone())) } }
        for (what, text) in extras {
            let mut key = format!("#{}.{what}", m.name);
            // A method of a trait has two forms: as it is, and one that only says that it's missing.
            let mut text = text;
            if let Some((as_is, missing)) = text.split_once(MISSING) {
                let gone = dropped.contains(&key);
                if gone { key.push('!') }
                text = if gone { missing } else { as_is }.to_string();
            }
            if what.starts_with("method ") && dropped.contains(&key) {
                let Some(missing) = only_said(&text) else { continue };
                key.push('!');
                text = missing;
            }
            if dropped.contains(&key) { continue }
            let start = on.lines(&out) + 1;
            out += text.trim_end();
            out += "\n";
            places.push((key, start, on.lines(&out)));
        }
        for f in m.functions() {
            let name = f.sig.ident.to_string();
            let key = format!("{}.{name}", m.name);
            let start = on.lines(&out) + 1;
            let from = first_token(&f.sig).byte_range().start;
            let text = m.linked.sources.get(&from).map_or(&m.text[from..f.block.span().byte_range().end], |s| s.as_str());
            let method = m.methods.get(&name);
            let text = match method {
                // Its implementation is there already, among those of traits.
                Some(x) if x.shows.is_some() => "\n".into(),
                Some(x) => format!("{} {{ pub {} }}\n", x.head, x.code.as_deref().unwrap_or(text)),
                None => format!("pub {text}\n"),
            };
            if !wanted.contains(&key) {
                // Others may call it.
                let mut key = format!("#{key}");
                let mut text = text;
                if dropped.contains(&key) && !is_test(&f.attrs) {
                    let Some(missing) = only_said(&text) else { continue };
                    key.push('!');
                    text = missing;
                }
                if !dropped.contains(&key) && !is_test(&f.attrs) {
                    out += &text;
                    places.push((key, start, on.lines(&out)));
                }
                continue;
            }
            out += &text;
            let path = method.map_or(format!("{ns}::{name}"), |x| {
                // The compiler finds the lifetimes of a call.
                let of = if m.lifetimes.contains_key(&x.of) { &x.of } else { s.shown(&x.of) };
                format!("{ns}::{of}::{}", x.name)
            });
            let (mut decode, mut types, mut pass, mut send) = (vec![], vec![], vec![], vec![]);
            let sliced: Vec<usize> = m.changes.get(&name).map(|c| c.slices.clone()).unwrap_or_default();
            for (i, a) in f.sig.inputs.iter().enumerate() {
                let FnArg::Typed(a) = a else { continue };
                let t = owned(&a.ty, s, &ns);
                let p = passing(&a.ty, &format!("(&a{i})"), true).unwrap();
                // Nothing else has it, so the function gets it as it was read: a Clone that is written by hand can do anything.
                let p = if p == format!("(&a{i}).clone()") { format!("a{i}") } else { p };
                let q = passing(&a.ty, &format!("(&x.{i})"), true).unwrap();
                decode.push(format!("<{t} as p2b::Arg>::arg(r.at({i}))"));
                types.push(t);
                let slice = sliced.contains(&i);
                if m.changes.get(&name).is_some_and(|c| c.at.contains(&i)) {
                    pass.push(if slice { format!("&mut a{i}[..]") } else { format!("&mut a{i}") });
                    send.push(if slice { format!("&mut x.{i}.clone()[..]") } else { format!("&mut x.{i}.clone()") });
                    continue;
                }
                pass.push(p);
                send.push(q);
            }
            let shows = method.and_then(|x| x.shows);
            let called = |a: &[String]| match shows {
                Some(how) => format!("std::fmt::Write::write_fmt({}, format_args!({how:?}, {}))", a[1], a[0]),
                None if f.sig.unsafety.is_some() => format!("unsafe {{ {path}({}) }}", a.join(", ")),
                None => format!("{path}({})", a.join(", ")),
            };
            // What a value with lifetimes refers to has to stay.
            let stays = |i: usize| !m.lifetimes.is_empty() && !m.changes.get(&name).is_some_and(|c| c.at.contains(&i));
            let lets: String = decode.iter().enumerate().map(|(i, d)| if stays(i) && pass[i] != format!("a{i}") { format!("let a{i}: &'static {} = Box::leak(Box::new({d})); ", types[i]) } else { format!("let mut a{i} = {d}; ") }).collect();
            let pass: Vec<String> = pass.into_iter().enumerate().map(|(i, p)| if stays(i) { p.replace(&format!("(&a{i})"), &format!("a{i}")) } else { p }).collect();
            let gives = Place { module: &m.name, scope: s };
            let list = m.changes.get(&name).is_none() && matches!(&f.sig.output, ReturnType::Type(_, t) if ok_type(t).is_none() && gives.kind(t, &[]).is_empty() && !gives.given(t).is_empty());
            let failing = match m.changes.get(&name) {
                Some(c) => c.output.as_ref().is_some_and(|t| ok_type(t).is_some()),
                None => matches!(&f.sig.output, ReturnType::Type(_, t) if ok_type(t).is_some()),
            };
            let reply = if failing { "match v { Ok(v) => p2b::ok(&v), Err(_) => p2b::error() }" } else if list { "p2b::ok(&v.take(1 << 20).collect::<Vec<_>>())" } else { "p2b::ok(&v)" };
            let reply = match m.changes.get(&name).filter(|c| !c.at.is_empty()) {
                Some(c) => {
                    let mut all: Vec<String> = c.at.iter().map(|i| format!("a{i}")).collect();
                    if c.gives { all.insert(0, "v".into()) }
                    let ok = if all.len() == 1 { format!("p2b::ok(&{})", all[0]) } else { format!("p2b::ok(&({}))", all.join(", ")) };
                    if failing { format!("match v {{ Ok(v) => {ok}, Err(_) => p2b::error() }}") } else { ok }
                }
                None => reply.to_string(),
            };
            calls += &format!("({:?}, {name:?}) => {{ {lets}let v = {}; {reply} }}\n", m.name, called(&pass));
            times += &format!("({:?}, {name:?}) => {{ let inputs: Vec<({})> = all.iter().map(|r| ({})).collect();\np2b::best(inputs.len(), || {{ for x in std::hint::black_box(&inputs) {{ std::hint::black_box({}); }} }}) }}\n",
                m.name, listed(&types), listed(&decode), called(&send));
            places.push((key.clone(), start, on.lines(&out)));
            keys.push(key);
        }
        out += "}\n";
    }
    let start = on.lines(&out) + 1;
    out += &format!("fn p2b_call(module: &str, name: &str, r: &p2b::Json) -> String {{ match (module, name) {{\n{calls}_ => \"{{\\\"skip\\\":\\\"unknown\\\"}}\".into() }} }}\n");
    // The call and timing arms belong to their function too, for error messages.
    for (i, k) in keys.iter().enumerate() {
        places.push((k.clone(), start + 1 + i, start + 1 + i));
    }
    let start = on.lines(&out) + 1;
    out += &format!("fn p2b_time(module: &str, name: &str, all: &[&p2b::Json]) -> f64 {{ match (module, name) {{\n{times}_ => 0.0 }} }}\n");
    for (i, k) in keys.iter().enumerate() {
        places.push((k.clone(), start + 1 + 2 * i, start + 2 + 2 * i));
    }
    let start = on.lines(&out);
    places.extend(glue_places.into_iter().map(|(k, from, to)| (k, start + from, start + to)));
    (out + &glue + include_str!("runtime.rs"), places)
}

/// How much of the compiler to run: only look for errors, which is much faster, or build with or without checks for overflow and debug assertions.
#[derive(PartialEq)]
enum Build { Look, Checked, Release }

/// The line of an error, what it says, and the lines of what asked for something that isn't there.
type Problem = (usize, String, Vec<usize>);

fn rustc(file: &Path, out: &Path, src: &str, how: Build) -> std::result::Result<(), Vec<Problem>> {
    let mut cmd = Command::new("rustc");
    // Code that is nested deeply needs more than it takes by itself.
    if std::env::var_os("RUST_MIN_STACK").is_none() { cmd.env("RUST_MIN_STACK", (1 << 28).to_string()); }
    let mut features: Vec<String> = cfg::Build::of(Path::new(src)).features.into_iter().collect();
    features.sort();
    for f in features { cmd.arg("--cfg").arg(format!("feature={f:?}")); }
    cmd.args(["--edition", &edition(src), "--error-format=json", "-A", "warnings", "-o"]).arg(out).arg(file);
    // Blood builds for x86-64-v3 by default, so Rust gets the same instructions.
    let cpu = if cfg!(target_arch = "x86_64") { "target-cpu=x86-64-v3" } else { "target-cpu=native" };
    if how == Build::Look { cmd.arg("--emit=metadata"); }
    if how == Build::Release { cmd.args(["-C", "opt-level=3", "-C", "codegen-units=1", "-C", cpu]); } else { cmd.args(["-C", "opt-level=1", "-C", "debug-assertions=on", "-C", "overflow-checks=on", "--cfg", "p2b_checked"]); }
    let done = cmd.output().unwrap_or_else(|e| fail(format!("rustc: {e}")));
    if done.status.success() {
        return Ok(());
    }
    let own = file.to_string_lossy();
    let mut errors = vec![];
    let said = String::from_utf8_lossy(&done.stderr);
    for line in said.lines() {
        let Ok(v) = serde_json::from_str::<Value>(line) else { continue };
        if v["level"] != "error" {
            continue;
        }
        let message = v["message"].as_str().unwrap_or("").to_string();
        if message.starts_with("aborting due to") { continue }
        let spans: Vec<&Value> = v["spans"].as_array().into_iter().flatten().collect();
        let mut lines: Vec<usize> = spans.iter().filter(|s| s["is_primary"] == true).filter_map(|s| line_of(s, &own)).collect();
        if lines.is_empty() { lines = spans.iter().filter_map(|s| line_of(s, &own)).collect() }
        // Line 0 is an error that isn't tied to any line.
        if lines.is_empty() { lines.push(0) }
        let asked: Vec<usize> = v["children"].as_array().into_iter().flatten().filter(|c| c["message"].as_str().is_some_and(|m| m.starts_with("required by a bound")))
            .flat_map(|c| c["spans"].as_array().into_iter().flatten()).filter(|s| s["is_primary"] == true).filter_map(|s| line_of(s, &own)).collect();
        errors.extend(lines.into_iter().map(|l| (l, message.clone(), asked.clone())));
    }
    // It has no code when a signal stopped it.
    let crashed = matches!(done.status.code(), Some(101) | None);
    if crashed { if let Some(l) = crashed_at(&said, &own) { errors.push((l, "the compiler crashes on it".into(), vec![])) } }
    // Otherwise it doesn't say on what.
    if errors.is_empty() && crashed { return Err(vec![(0, "the compiler crashes on it".into(), vec![])]) }
    if errors.is_empty() { fail(format!("rustc: {} {}", done.status, said.lines().last().unwrap_or(""))) }
    Err(errors)
}

/// The line of `file` that the compiler was at when it crashed: "checking that `m1::<impl at original.rs:3:1: 3:27>` is well-formed".
fn crashed_at(said: &str, file: &str) -> Option<usize> {
    let (_, stack) = said.split_once("query stack during panic")?;
    stack.lines().find_map(|l| l.split_once(&format!("{file}:"))?.1.split(':').next()?.parse().ok())
}

/// The line of `file` that a place in an error is at. What a macro of the standard library wrote is at the macro's call.
fn line_of(span: &Value, file: &str) -> Option<usize> {
    let mut span = span;
    while span["file_name"] != file { span = span["expansion"].get("span")? }
    span["line_start"].as_u64().map(|l| l as usize)
}

/// Whether this machine's C library gives the powers, exponentials and logarithms of helpers/src/libm.blood, told by
/// many of them at once.
fn digits() {
    use std::hint::black_box as given;
    let (mut seen, mut state) = (0xcbf29ce484222325u64, 1u64);
    for _ in 0..20000 {
        state = state.wrapping_mul(6364136223846793005);
        state = state.wrapping_add(1442695040888963407);
        let (x, y) = given(((state >> 32) as f64 / 4194304.0, ((state >> 20) % 4096) as f64 / 1024.0 - 2.0));
        for v in [x.powf(y), (x / 512.0).powf(given(0.5)), (y * 5.0).exp(), x.ln(), x.log2(), x.log10(), (1.0 + y / 40.0).log2()] {
            seen = (seen ^ v.to_bits()).wrapping_mul(0x100000001b3);
        }
    }
    println!("{}", json!({"tolerant": false, "powers": seen == POWERS, "carries": false}));
}

/// What `digits` gets with glibc's functions, on a processor with fused multiplications.
const POWERS: u64 = 0x085e5e5cfeed2918;

fn edition(src: &str) -> String {
    let mut dir = Some(Path::new(src));
    while let Some(d) = dir {
        if let Ok(text) = std::fs::read_to_string(d.join("Cargo.toml")) {
            let found = text.lines().find_map(|l| l.trim().strip_prefix("edition").map(|r| r.chars().filter(char::is_ascii_digit).collect::<String>()));
            if let Some(e) = found.filter(|e| e.len() == 4) {
                return e;
            }
        }
        dir = d.parent();
    }
    "2021".into()
}

/// Leaves out of `wanted` whatever calls a removed function; the Blood side works out the same.
fn without_callers(all: &[Value], wanted: &mut HashSet<String>) {
    // One that was never asked for only helps, and is built as it is.
    let asked: HashSet<String> = all.iter().map(key).collect();
    loop {
        let gone: Vec<String> = all.iter().filter(|f| wanted.contains(&key(f)) && f["uses"].as_array().unwrap().iter().any(|u| {
            let home = u["origin"].as_str().filter(|o| !o.is_empty()).or(f["module"].as_str()).unwrap();
            let callee = format!("{home}.{}", u["name"].as_str().unwrap());
            u["what"] == "function" && asked.contains(&callee) && !wanted.contains(&callee)
        })).map(key).collect();
        if gone.is_empty() { break }
        for g in &gone { wanted.remove(g); }
    }
}

fn key(f: &Value) -> String { format!("{}.{}", f["module"].as_str().unwrap(), f["name"].as_str().unwrap()) }

/// The part of `keys` that builds together with `kept`, found by halves: for errors that aren't tied to any function.
fn sound(keys: &[String], kept: &HashSet<String>, builds: &dyn Fn(&HashSet<String>) -> bool) -> HashSet<String> {
    let all: HashSet<String> = kept.iter().chain(keys).cloned().collect();
    if builds(&all) { return all }
    if keys.len() < 2 { return kept.clone() }
    let (a, b) = keys.split_at(keys.len() / 2);
    sound(b, &sound(a, kept, builds), builds)
}

fn prepare(src: &str, work: &str) {
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input).unwrap();
    let wanted_list: Vec<Value> = input.lines().map(|l| serde_json::from_str(l).unwrap()).collect();
    let mut wanted: HashSet<String> = wanted_list.iter().map(key).collect();
    let (modules, _) = load(src);
    let file = Path::new(work).join("original.rs");
    let look = Path::new(work).join("original.meta");
    let mut dropped = HashSet::new();
    let problem = |k: &str, message: &str| println!("{}", json!({"key": k, "problem": format!("doesn't compile on its own: {message}")}));
    loop {
        let (text, places) = assemble(&modules, &wanted, &dropped);
        std::fs::write(&file, &text).unwrap_or_else(|e| fail(e));
        // The last one is looked at again as a whole, as some errors only show when it is built.
        let looked = rustc(&file, &look, src, Build::Look);
        let whole = looked.is_ok();
        let Err(errors) = looked.and_then(|_| rustc(&file, &Path::new(work).join("original"), src, Build::Checked)) else { break };
        let before = (wanted.len(), dropped.len());
        for (line, message, asked) in &errors {
            // A type that lost what a trait asks for can have the trait all the same.
            let mut free: Vec<&String> = asked.iter().flat_map(|l| places.iter().filter(move |(k, from, to)| is_ask(k) && (*from..=*to).contains(l))).map(|(k, _, _)| k).collect();
            free.dedup();
            if !free.is_empty() { dropped.extend(free.into_iter().cloned()); continue }
            for (k, _, _) in places.iter().filter(|(_, from, to)| (*from..=*to).contains(line)) {
                // One that isn't handed the type has no need of its Clone.
                let k = match k.strip_prefix('~') { Some(_) if message.contains(": Clone` is not satisfied") => continue, Some(k) => &k.to_string(), None => k };
                // What a trait has no more can't be in an implementation, in no form.
                if k.contains(".impl ") && message.contains("is not a member of trait") { dropped.insert(k.trim_end_matches('!').into()); dropped.insert(format!("{}!", k.trim_end_matches('!'))); continue }
                if k.starts_with('#') { dropped.insert(k.clone()); }
                // An implementation needs all of its methods, if only by name.
                if let Some((whole, _)) = k.strip_suffix('!').and_then(|k| k.rsplit_once('.')).filter(|(k, _)| k.contains(".impl ")) { dropped.insert(whole.into()); }
                if wanted.remove(k) { dropped.insert(format!("#{k}")); problem(k, message) }
            }
        }
        if (wanted.len(), dropped.len()) == before {
            let builds = |some: &HashSet<String>, dropped: &HashSet<String>| {
                let mut some = some.clone();
                without_callers(&wanted_list, &mut some);
                let (text, places) = assemble(&modules, &some, dropped);
                std::fs::write(&file, &text).unwrap_or_else(|e| fail(e));
                let built = if whole { rustc(&file, &Path::new(work).join("original"), src, Build::Checked) } else { rustc(&file, &look, src, Build::Look) };
                // An error with a place is for the next round.
                !built.is_err_and(|e| e.iter().any(|(line, ..)| !places.iter().any(|(_, from, to)| (*from..=*to).contains(line))))
            };
            let mut keys: Vec<String> = wanted.iter().cloned().collect();
            keys.sort();
            let good = sound(&keys, &HashSet::new(), &|some| builds(some, &dropped));
            // One copy of an implementation can spoil many functions: then it goes, and they stay.
            if keys.len() - good.len() > 1 {
                let mut copies: Vec<String> = places.iter().map(|p| &p.0).filter(|k| k.starts_with('#') && (k.contains(".method ") || k.contains(".impl "))).map(|k| match k.split_once(".impl ") {
                    Some((m, i)) => format!("{m}.impl {}", i.split('.').next().unwrap()),
                    None => k.clone(),
                }).collect();
                copies.sort();
                copies.dedup();
                let without = |some: &HashSet<String>| builds(&wanted, &copies.iter().filter(|k| !some.contains(*k)).chain(&dropped).cloned().collect());
                if without(&HashSet::new()) {
                    let fine = sound(&copies, &HashSet::new(), &without);
                    if copies.len() - fine.len() < keys.len() - good.len() {
                        dropped.extend(copies.into_iter().filter(|k| !fine.contains(k)));
                        continue;
                    }
                }
            }
            for k in keys.iter().filter(|k| !good.contains(*k)) { problem(k, &errors[0].1) }
            // Nothing is left to leave out, so the fault isn't in the functions.
            if good.len() == wanted.len() || good.is_empty() { fail(format!("rustc: {}", errors[0].1)) }
            wanted = good;
        }
        without_callers(&wanted_list, &mut wanted);
    }
    let _ = std::fs::remove_file(&look);
    // Built on demand by `time`.
    let _ = std::fs::remove_file(Path::new(work).join("original-release"));
}

fn run(src: &str, work: &str, timing: bool) {
    let release = Path::new(work).join("original-release");
    if timing && !release.exists() {
        if let Err(e) = rustc(&Path::new(work).join("original.rs"), &release, src, Build::Release) { fail(format!("{e:?}")) }
    }
    let mut cmd = Command::new(Path::new(work).join(if timing { "original-release" } else { "original" }));
    if timing { cmd.arg("time"); }
    let status = cmd.stdin(Stdio::inherit()).status().unwrap_or_else(|e| fail(e));
    std::io::stdout().flush().unwrap();
    exit(if status.success() { 0 } else { 1 });
}

fn main() {
    keep_panics();
    // Code can be nested deeply, and all that is kept of it is this thread's own.
    let whole = [1 << 30, 1 << 28, 1 << 26].into_iter().find_map(|size| std::thread::Builder::new().stack_size(size).spawn(answer).ok());
    if whole.unwrap_or_else(|| fail("no memory for a thread")).join().is_err() { fail("the adapter failed; please report this source") }
}

fn answer() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.iter().map(String::as_str).collect::<Vec<_>>()[..] {
        ["facts", src] => facts(src),
        ["digits"] => digits(),
        ["prepare", src, work] => prepare(src, work),
        ["trees", src] => trees::trees(src),
        ["run", src, work] => run(src, work, false),
        ["time", src, work] => run(src, work, true),
        _ => fail("usage: facts SRC | trees SRC | prepare SRC WORK | run SRC WORK | time SRC WORK"),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_panic_is_only_that_functions_problem() {
        keep_panics();
        let gone: Vec<i32> = vec![];
        let why = guarded(|| gone[2]).unwrap_err();
        assert!(why.starts_with("the adapter failed on it: index out of bounds"), "{why}");
        assert!(why.contains("main.rs:"), "{why}");
        assert_eq!(guarded(|| 7), Ok(7));
    }
}
