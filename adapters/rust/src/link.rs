//! Brings what a file uses from the project's other files into its parsed copy, so that the rest of the adapter only
//! ever looks at one file. `homes` keeps where each of those things lives, as `file.name`.
use crate::*;
use syn::visit_mut::{self, VisitMut};

/// `krate`: the crate that it is from, or "" for the project's own.
pub struct Source { pub name: String, pub krate: String, pub text: String, pub file: File }

#[derive(Default)]
pub struct Linked {
    pub homes: HashMap<String, String>,
    /// What was brought: its name here, its file and its name there.
    pub brought: Vec<(String, usize, String)>,
    /// Other names that the file has for types: `type Answer<T> = Found<T>;`.
    pub other: HashMap<String, String>,
    /// The files that have implementations for that.
    pub files: HashSet<usize>,
    /// The file's own types as they are written.
    pub types: HashMap<String, Item>,
    /// The file's own methods, by type and name, and its implementations of traits, as text for the copy of the original.
    pub methods: Vec<(String, String, String)>,
    pub impls: Vec<ItemImpl>,
    /// Functions of the file whose paths were shortened, by where they start.
    pub sources: HashMap<usize, String>,
    /// The types that a list can be indexed with, and the method that gives the number.
    pub indexes: HashMap<String, String>,
    /// How many of the items are the file's own.
    pub own: usize,
}

/// What a search for a name gives: its file, its name there, and how much of the path that takes.
type Found = Option<(usize, String, usize)>;

/// Files that bring in everything of each other lead to the same searches again and again.
type Searches = std::cell::RefCell<HashMap<(bool, usize, usize, String), Found>>;

pub struct Project { known: Searches, guests: HashSet<String>, files: Vec<Source>, places: HashMap<Vec<String>, usize>, uses: Vec<Vec<(String, Vec<String>)>>, paths: Vec<Vec<String>>, defined: Vec<HashMap<String, usize>>, first: HashMap<String, usize>, given: HashMap<(usize, String), Vec<(usize, usize)>>, indexes: HashMap<(usize, String), String> }

fn number(name: &str) -> bool { width(name).is_some() }

fn defined(i: &Item) -> Option<String> {
    Some(match i {
        Item::Fn(f) => &f.sig.ident, Item::Struct(s) => &s.ident, Item::Enum(e) => &e.ident, Item::Type(t) => &t.ident, Item::Const(c) => &c.ident,
        Item::Trait(t) => &t.ident,
        _ => return None,
    }.to_string())
}

pub fn words(tokens: proc_macro2::TokenStream, out: &mut HashSet<String>) {
    for t in tokens {
        match t {
            proc_macro2::TokenTree::Ident(i) => drop(out.insert(i.to_string())),
            proc_macro2::TokenTree::Group(g) => words(g.stream(), out),
            _ => {}
        }
    }
}

fn tests(i: &Item) -> bool {
    match i { Item::Fn(f) => is_test(&f.attrs), Item::Mod(_) => true, Item::Impl(i) => is_test(&i.attrs), _ => false }
}

impl Project {
    pub fn new(files: Vec<Source>) -> Project {
        let mut places = HashMap::new();
        let mut uses = vec![];
        for (n, f) in files.iter().enumerate() {
            let parts: Vec<String> = f.name.split('/').map(String::from).collect();
            let whole = |one: &String| ["lib", "main", "mod"].contains(&one.as_str());
            places.insert(match &parts[..] { [one] if whole(one) => vec![], [of, one] if *of == f.krate && whole(one) => vec![of.clone()], _ => parts }, n);
            let mut found = vec![];
            for i in &f.file.items { if let Item::Use(u) = i { imports(&u.tree, "", &mut found) } }
            uses.push(found.into_iter().map(|(name, path)| (name, path.split("::").map(String::from).collect())).collect());
        }
        let mut paths = vec![vec![]; files.len()];
        for (p, n) in &places { paths[*n] = p.clone() }
        // The first of each name counts.
        let defined = files.iter().map(|f| {
            let mut all = HashMap::new();
            for (k, i) in f.file.items.iter().enumerate().filter(|(_, i)| !tests(i)) { if let Some(name) = defined(i) { all.entry(name).or_insert(k); } }
            all
        }).collect::<Vec<_>>();
        let mut first = HashMap::new();
        for (n, d) in defined.iter().enumerate() { for name in d.keys() { first.entry(name.clone()).or_insert(n); } }
        let guests = files.iter().map(|f| f.krate.clone()).filter(|k| !k.is_empty()).collect();
        let mut out = Project { known: Default::default(), guests, files, places, uses, paths, defined, first, given: HashMap::new(), indexes: HashMap::new() };
        let mut given: HashMap<(usize, String), Vec<(usize, usize)>> = HashMap::new();
        for (n, f) in out.files.iter().enumerate() {
            for (k, i) in f.file.items.iter().enumerate() {
                let Item::Impl(ItemImpl { trait_: Some((_, t, _)), attrs, .. }) = i else { continue };
                let parts: Vec<String> = t.segments.iter().map(|s| s.ident.to_string()).collect();
                if is_test(attrs) { continue }
                if let Some((from, name, used)) = out.find(n, &parts, 0) { if used == parts.len() { given.entry((from, name)).or_default().push((n, k)) } }
            }
        }
        out.given = given;
        let all = out.files.iter().enumerate().flat_map(|(n, f)| f.file.items.iter().filter_map(move |i| if let Item::Impl(i) = i { Some((n, i)) } else { None }));
        let found: Vec<_> = all.filter_map(|(n, i)| { let (of, by) = indexed(i)?; let (n, name, 1) = out.find(n, &[of], 0)? else { return None }; Some(((n, name), by)) }).collect();
        out.indexes = found.into_iter().collect();
        out
    }

    pub fn names(&self) -> &[Source] { &self.files }

    fn path_of(&self, m: usize) -> Vec<String> { self.paths[m].clone() }

    fn has(&self, m: usize, name: &str) -> bool { self.defined[m].contains_key(name) }

    /// How file `m` calls `name` of file `n`: by another name when that one can also be something else there.
    fn called(&self, m: usize, n: usize, name: &str) -> String {
        let everywhere = ["Result", "Option", "String", "Vec", "Box"].contains(&name);
        if n == m || !everywhere && !self.has(m, name) && self.first.get(name) == Some(&n) { return name.to_string() }
        format!("{name}_{}", self.files[n].name.replace(|c: char| !c.is_alphanumeric(), "_"))
    }

    /// The enum whose variant `word` is in file `m`, through a `use`, and the variant's own name.
    fn variant(&self, m: usize, word: &str) -> Option<(usize, String, String)> {
        if self.has(m, word) { return None }
        self.uses[m].iter().filter(|(name, _)| name == word || name == "*").find_map(|(name, to)| {
            let whole: Vec<String> = to.iter().cloned().chain((name == "*").then(|| word.to_string())).collect();
            let (n, of, taken) = self.find_from(m, &whole, 0).or_else(|| self.find(m, &whole, 0))?;
            let Item::Enum(e) = &self.files[n].file.items[*self.defined[n].get(&of)?] else { return None };
            (taken + 1 == whole.len() && e.variants.iter().any(|v| v.ident == whole[taken])).then(|| (n, of, whole[taken].clone()))
        })
    }

    /// The item of the project that a path in file `m` leads to, and how much of the path that takes.
    fn find(&self, m: usize, path: &[String], depth: usize) -> Found { self.once(false, m, path, depth, || self.find_here(m, path, depth)) }

    fn once(&self, from: bool, m: usize, path: &[String], depth: usize, search: impl FnOnce() -> Found) -> Found {
        let key = (from, m, depth, path.join("::"));
        if let Some(found) = self.known.borrow().get(&key) { return found.clone() }
        let found = search();
        self.known.borrow_mut().insert(key, found.clone());
        found
    }

    fn find_here(&self, m: usize, path: &[String], depth: usize) -> Found {
        if depth > 8 { return None }
        let mut at = self.path_of(m);
        let mut used = 0;
        match path.first()?.as_str() {
            "crate" => { at = self.root(m); used = 1 }
            "self" => used = 1,
            "super" => while path.get(used).is_some_and(|p| p == "super") { at.pop()?; used += 1 },
            "std" | "core" | "alloc" => return None,
            first => {
                if self.has(m, first) { return Some((m, first.to_string(), 1)) }
                if let Some((_, to)) = self.uses[m].iter().find(|(name, _)| name == first) {
                    if to.first() == path.first() && to.len() == 1 { return None }
                    let whole: Vec<String> = to.iter().chain(&path[1..]).cloned().collect();
                    let (n, name, taken) = self.find_from(m, &whole, depth + 1)?;
                    return (taken >= to.len()).then(|| (n, name, taken - to.len() + 1));
                }
            }
        }
        if used == 0 && self.guests.contains(&path[0]) { return self.descend(vec![], path, 0, depth) }
        self.descend(at, path, used, depth)
    }

    /// Where the crate of file `m` starts.
    fn root(&self, m: usize) -> Vec<String> { Some(self.files[m].krate.clone()).filter(|k| !k.is_empty()).into_iter().collect() }

    /// As `find`, for the path of a `use`, whose first name isn't one that another `use` gives.
    fn find_from(&self, m: usize, path: &[String], depth: usize) -> Found { self.once(true, m, path, depth, || self.find_from_here(m, path, depth)) }

    fn find_from_here(&self, m: usize, path: &[String], depth: usize) -> Found {
        if ["crate", "self", "super"].contains(&path.first()?.as_str()) { return self.find(m, path, depth) }
        let mut at = self.path_of(m);
        at.push(path[0].clone());
        if self.places.contains_key(&at) { return self.descend(at, path, 1, depth) }
        if self.guests.contains(&path[0]) { return self.descend(vec![], path, 0, depth) }
        None
    }

    fn descend(&self, mut at: Vec<String>, path: &[String], mut used: usize, depth: usize) -> Option<(usize, String, usize)> {
        // The last name can be a file and also something that this one passes on; it is the latter that can be used.
        while used + 1 < path.len() {
            let mut deeper = at.clone();
            deeper.push(path[used].clone());
            if !self.places.contains_key(&deeper) { break }
            at = deeper;
            used += 1;
        }
        let m = *self.places.get(&at)?;
        let name = path.get(used)?;
        if self.has(m, name) { return Some((m, name.clone(), used + 1)) }
        for (as_, to) in &self.uses[m] {
            if as_ != name && as_ != "*" { continue }
            // It can also pass on another file, which the path goes on in.
            let from = if as_ == "*" { used } else { used + 1 };
            let whole: Vec<String> = to.iter().chain(&path[from..]).cloned().collect();
            if let Some((n, name, taken)) = self.find_from(m, &whole, depth + 1) { if from + taken > to.len() + used { return Some((n, name, from + taken - to.len())) } }
        }
        None
    }

    /// The path in the standard library that a path in file `m` leads to, when a file of the project only passes it on.
    fn outside(&self, m: usize, path: &[String], depth: usize) -> Option<Vec<String>> {
        if depth > 8 || path.is_empty() { return None }
        let mut at = self.path_of(m);
        let mut used = 0;
        match path[0].as_str() {
            "std" | "core" | "alloc" => return Some(path.to_vec()),
            "crate" => { at = self.root(m); used = 1 }
            "self" => used = 1,
            "super" => while path.get(used).is_some_and(|p| p == "super") { at.pop()?; used += 1 },
            first => {
                if self.has(m, first) { return None }
                if let Some((_, to)) = self.uses[m].iter().find(|(name, to)| name == first && to.first() != path.first()) {
                    return self.outside(m, &to.iter().chain(&path[1..]).cloned().collect::<Vec<_>>(), depth + 1);
                }
            }
        }
        while used < path.len() {
            let deeper = [&at[..], &path[used..used + 1]].concat();
            if !self.places.contains_key(&deeper) { break }
            at = deeper;
            used += 1;
        }
        let n = *self.places.get(&at)?;
        let name = path.get(used)?;
        if (n == m && used == 0) || self.has(n, name) { return None }
        // One that is named goes before all that a `*` brings.
        let named = self.uses[n].iter().find(|(as_, _)| as_ == name).map(|(_, to)| to.iter().chain(&path[used + 1..]).cloned().collect::<Vec<_>>());
        if let Some(whole) = named { return self.outside(n, &whole, depth + 1) }
        self.uses[n].iter().filter(|(as_, to)| as_ == "*" && is_std(&to[0])).map(|(_, to)| to.iter().chain(&path[used..]).cloned().collect()).next()
    }

    /// `use crate::io::Write;` as `use std::io::Write;`, when that is what `crate::io` passes on.
    fn passed_on(&self, m: usize, u: &ItemUse) -> Option<Item> {
        let mut all = vec![];
        imports(&u.tree, "", &mut all);
        let mut any = false;
        let all: Vec<String> = all.into_iter().map(|(name, path)| {
            let parts: Vec<String> = path.split("::").map(String::from).collect();
            let std = if is_std(&path) || name == "*" || self.find_from(m, &parts, 0).is_some() { None } else { self.outside(m, &parts, 0) };
            any |= std.is_some();
            let path = std.map_or(path, |p| p.join("::"));
            if name == "*" { format!("{path}::*") } else { format!("{path} as {name}") }
        }).collect();
        if !any { return None }
        parse_str(&format!("use {{{}}};", all.join(", "))).ok()
    }

    /// Everything of the project that `tokens` in file `m` names, once its paths are short.
    fn named(&self, m: usize, tokens: proc_macro2::TokenStream) -> Vec<(usize, String)> {
        let mut all = HashSet::new();
        words(tokens, &mut all);
        let mut out: Vec<(usize, String)> = all.iter().filter_map(|w| self.find(m, std::slice::from_ref(w), 0).or_else(|| {
            let globs = self.uses[m].iter().filter(|(n, _)| n == "*");
            globs.filter_map(|(_, to)| { let whole: Vec<String> = to.iter().cloned().chain([w.clone()]).collect(); self.find_from(m, &whole, 0).filter(|x| x.2 == whole.len()) }).next()
        })).map(|(n, name, _)| (n, name)).collect();
        out.sort();
        out
    }

    /// Where something of the project is that was given as `file.name`.
    pub fn home(&self, whole: &str) -> Option<(usize, String)> {
        let (file, name) = whole.rsplit_once('.')?;
        let n = self.files.iter().position(|f| f.name == file)?;
        self.has(n, name).then(|| (n, name.to_string()))
    }

    /// Adds to `file`, the parsed copy of file `m`, what it uses from the others, and `also`.
    pub fn link(&self, m: usize, file: &mut File, also: &[(usize, String)]) -> Linked {
        let mut out = Linked { homes: HashMap::new(), brought: vec![], other: HashMap::new(), files: HashSet::new(), types: HashMap::new(), methods: vec![], impls: vec![], sources: HashMap::new(), indexes: HashMap::new(), own: file.items.len() };
        let mut short = Short { project: self, m, to: m, changed: false, found: vec![], locals: HashSet::new(), opened: vec![] };
        for i in file.items.iter_mut().filter(|i| !tests(i)) {
            match i {
                Item::Fn(f) => {
                    short.changed = false;
                    short.locals = locals(|l| l.visit_item_fn(f));
                    short.visit_item_fn_mut(f);
                    if short.changed { let (s, b) = (&f.sig, &f.block); out.sources.insert(first_token(s).byte_range().start, quote::quote!(#s #b).to_string()); }
                }
                Item::Impl(x) => {
                    short.locals.clear();
                    short.visit_generics_mut(&mut x.generics);
                    if let Some((_, t, _)) = &mut x.trait_ { short.visit_path_mut(t) }
                    short.visit_type_mut(&mut x.self_ty);
                    for f in &mut x.items {
                        short.changed = false;
                        short.locals = locals(|l| l.visit_impl_item(f));
                        short.visit_impl_item_mut(f);
                        if let (true, ImplItem::Fn(f)) = (short.changed, f) { let (s, b) = (&f.sig, &f.block); out.sources.insert(first_token(s).byte_range().start, quote::quote!(#s #b).to_string()); }
                    }
                },
                Item::Use(u) => if let Some(new) = self.passed_on(m, u) { *i = new },
                i => { short.locals.clear(); short.visit_item_mut(i) }
            }
        }
        for i in &file.items {
            if let Item::Type(t) = i { if matches!(&*t.ty, Type::Path(TypePath { qself: None, .. })) { out.other.insert(t.ident.to_string(), type_name(&t.ty)); } }
            if let Item::Struct(ItemStruct { ident, .. }) | Item::Enum(ItemEnum { ident, .. }) | Item::Type(ItemType { ident, .. }) = i { if !tests(i) { out.types.insert(ident.to_string(), i.clone()); } }
            let Item::Impl(i) = i else { continue };
            if !is_test(&i.attrs) { self.own(m, i, &mut out) }
        }
        let mut left = short.found;
        left.extend(also.iter().cloned());
        let mut known = HashSet::new();
        // A trait gives methods without being named.
        for (name, _) in &self.uses[m] {
            let Some((n, name, 1)) = self.find(m, std::slice::from_ref(name), 0) else { continue };
            if matches!(self.files[n].file.items[self.defined[n][&name]], Item::Trait(_)) { known.insert(name.clone()); left.push((n, name)) }
        }
        for i in file.items.iter().filter(|i| !tests(i) && !matches!(i, Item::Use(_))) {
            words(i.to_token_stream(), &mut known);
            left.extend(self.named(m, i.to_token_stream()));
        }
        for (_, to) in self.uses[m].iter().filter(|(name, _)| name == "*") {
            for (n, of) in self.given.keys() {
                let whole: Vec<String> = to.iter().chain([of]).cloned().collect();
                if *n != m && self.find_from(m, &whole, 0).is_some_and(|x| x.0 == *n && x.2 == whole.len()) { known.insert(of.clone()); left.push((*n, of.clone())) }
            }
        }
        for of in self.defined[m].keys() { if let Some(by) = self.indexes.get(&(m, of.clone())) { out.indexes.insert(of.clone(), by.clone()); } }
        left.sort();
        let mut brought: Vec<(usize, String)> = vec![];
        let mut done: HashSet<(usize, usize, String)> = HashSet::new();
        loop {
            while let Some((n, name)) = left.pop() {
                let own = self.called(m, n, &name);
                if n == m || out.homes.contains_key(&own) || brought.len() > 2000 { continue }
                let Some(item) = self.defined[n].get(&name).map(|k| &self.files[n].file.items[*k]) else { continue };
                let item = self.take(m, n, item.clone(), &mut left, &mut known);
                self.library(m, n, &item, &mut file.items);
                file.items.push(item);
                out.brought.push((own.clone(), n, name.clone()));
                if let Some(by) = self.indexes.get(&(n, name.clone())) { known.insert(by.clone()); out.indexes.insert(own.clone(), by.clone()); }
                out.homes.insert(own, format!("{}.{name}", self.files[n].name));
                brought.push((n, name));
            }
            // The methods of the types that came along, as far as something names them.
            for (n, name) in brought.clone() {
                for (at, i) in self.files[n].file.items.iter().enumerate() {
                    let Item::Impl(i) = i else { continue };
                    let on = match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t };
                    if type_name(on) != name || is_test(&i.attrs) { continue }
                    let operator = plain::is_operator(i);
                    let mut part = i.clone();
                    part.items.retain(|x| match x {
                        ImplItem::Fn(f) => (operator || known.contains(&f.sig.ident.to_string())) && done.insert((n, at, f.sig.ident.to_string())),
                        ImplItem::Const(c) => done.insert((n, at, c.ident.to_string())),
                        _ => true,
                    });
                    // A call finds the type's own method before a trait's of the same name.
                    if part.trait_.is_some() && !operator { part.items.retain(|x| !matches!(x, ImplItem::Fn(f) if self.owns(n, &name, &f.sig.ident))) }
                    if !part.items.iter().any(|x| matches!(x, ImplItem::Fn(_) | ImplItem::Const(_))) { continue }
                    let Item::Impl(part) = self.take(m, n, Item::Impl(part), &mut left, &mut known) else { continue };
                    self.library(m, n, &Item::Impl(part.clone()), &mut file.items);
                    out.files.insert(n);
                    let mut part = part;
                    if !operator { given(&mut part) }
                    file.items.push(Item::Impl(part));
                }
            }
            // What makes numbers and the types here have the project's own traits.
            for (n, of) in brought.iter().cloned().chain(self.defined[m].keys().map(|k| (m, k.clone()))) {
                let traits = || self.defined[n].get(&of).is_some_and(|k| matches!(self.files[n].file.items[*k], Item::Trait(_)));
                if !traits() || !known.contains(&of) && n != m { continue }
                for (from, at) in self.given.get(&(n, of.clone())).into_iter().flatten() {
                    let Item::Impl(i) = &self.files[*from].file.items[*at] else { continue };
                    let on = type_name(&i.self_ty);
                    let here = number(&on) || i.generics.params.iter().any(|g| matches!(g, GenericParam::Type(t) if t.ident == on))
                        || self.find(*from, std::slice::from_ref(&on), 0).is_some_and(|(k, name, _)| k == m || out.homes.contains_key(&self.called(m, k, &name)));
                    if !here || !done.insert((*from, *at, "impl".into())) { continue }
                    let whole = self.take(m, *from, Item::Impl(i.clone()), &mut left, &mut known);
                    self.library(m, *from, &whole, &mut file.items);
                    out.files.insert(*from);
                    // Those of the types here have come along already.
                    if *from != m && (number(&on) || i.generics.params.iter().any(|g| matches!(g, GenericParam::Type(t) if t.ident == on))) { file.items.push(whole) }
                }
            }
            if left.is_empty() { break }
        }
        out
    }

    /// Whether type `name` of file `n` has its own method `method`, outside of any trait.
    fn owns(&self, n: usize, name: &str, method: &Ident) -> bool {
        self.files[n].file.items.iter().any(|i| matches!(i, Item::Impl(i) if i.trait_.is_none() && !is_test(&i.attrs) && type_name(&i.self_ty) == name
            && i.items.iter().any(|x| matches!(x, ImplItem::Fn(f) if f.sig.ident == *method))))
    }

    /// One of the file's own implementations, for the copy of the original.
    fn own(&self, m: usize, i: &ItemImpl, out: &mut Linked) {
        let mut i = i.clone();
        NoDocs.visit_item_impl_mut(&mut i);
        let of = type_name(match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t });
        if i.trait_.is_some() { out.impls.push(i.clone()); }
        if plain::is_operator(&i) { return }
        // Nothing can be put on a number but by a trait.
        if number(&of) || i.generics.params.iter().any(|p| matches!(p, GenericParam::Type(t) if t.ident == of)) { return }
        given(&mut i);
        let hidden = i.trait_.is_some();
        let more = methods_own(&i.self_ty, &mut i.generics);
        for x in &i.items {
            let name = match x { ImplItem::Fn(f) => &f.sig.ident, ImplItem::Const(c) if hidden => &c.ident, _ => continue };
            if hidden && self.owns(m, &of, name) { continue }
            let mut x = x.clone();
            if let ImplItem::Fn(ImplItemFn { vis, .. }) | ImplItem::Const(ImplItemConst { vis, .. }) = &mut x { *vis = parse_quote!(pub) }
            if let ImplItem::Fn(f) = &mut x { add(&mut f.sig.generics, &more) }
            // One by one, so that one that can't be built leaves the others.
            out.methods.push((of.clone(), name.to_string(), ItemImpl { trait_: None, items: vec![x], ..i.clone() }.to_token_stream().to_string()));
        }
    }

    /// Brings what an item of file `n` uses of the standard library along to file `m`.
    fn library(&self, m: usize, n: usize, item: &Item, out: &mut Vec<Item>) {
        let mut all = HashSet::new();
        words(item.to_token_stream(), &mut all);
        for (name, to) in &self.uses[n] {
            if !all.contains(name) || !is_std(&to[0]) || self.uses[m].iter().any(|(n, _)| n == name) || self.has(m, name) { continue }
            let Ok(new) = parse_str::<Item>(&format!("use {} as {name};", to.join("::"))) else { continue };
            if !out.contains(&new) { out.push(new) }
        }
    }

    /// A copy of an item of file `n` for file `m`, with short paths; what it names goes to `left`.
    fn take(&self, m: usize, n: usize, mut item: Item, left: &mut Vec<(usize, String)>, known: &mut HashSet<String>) -> Item {
        let mut short = Short { project: self, m: n, to: m, changed: false, found: vec![], locals: locals(|l| l.visit_item(&item)), opened: vec![] };
        short.visit_item_mut(&mut item);
        NoDocs.visit_item_mut(&mut item);
        if let Item::Fn(ItemFn { sig: Signature { ident, .. }, .. }) | Item::Struct(ItemStruct { ident, .. }) | Item::Enum(ItemEnum { ident, .. }) | Item::Type(ItemType { ident, .. }) | Item::Const(ItemConst { ident, .. }) | Item::Trait(ItemTrait { ident, .. }) = &mut item {
            *ident = Ident::new(&self.called(m, n, &ident.to_string()), ident.span());
        }
        left.append(&mut short.found);
        words(item.to_token_stream(), known);
        left.extend(self.named(n, item.to_token_stream()));
        item
    }
}

/// Takes out the parameters that only the methods of `on` have, once those aren't a trait's: `T` of
/// `impl<T: Into<i64>> From<T> for Value`. The compiler refuses them there, or even crashes.
pub fn methods_own(on: &Type, g: &mut Generics) -> Generics {
    let own = |p: &GenericParam| match p { GenericParam::Type(t) => Some(t.ident.to_string()), GenericParam::Const(c) => Some(c.ident.to_string()), _ => None };
    let (mut out, mut names) = (Generics::default(), HashSet::new());
    words(on.to_token_stream(), &mut names);
    // `I: Iterator<Item = A>` says what `A` is, when `I` is known.
    struct Told(Vec<proc_macro2::TokenStream>);
    impl<'a> syn::visit::Visit<'a> for Told { fn visit_assoc_type(&mut self, a: &'a AssocType) { self.0.push(a.ty.to_token_stream()) } }
    let mut asks: Vec<(proc_macro2::TokenStream, Told)> = vec![];
    for p in &g.params { if let GenericParam::Type(t) = p { let mut all = Told(vec![]); t.bounds.iter().for_each(|b| all.visit_type_param_bound(b)); asks.push((t.ident.to_token_stream(), all)) } }
    for p in g.where_clause.iter().flat_map(|w| &w.predicates) { if let WherePredicate::Type(t) = p { let mut all = Told(vec![]); t.bounds.iter().for_each(|b| all.visit_type_param_bound(b)); asks.push((t.bounded_ty.to_token_stream(), all)) } }
    let params: Vec<String> = g.params.iter().filter_map(own).collect();
    for _ in 0..params.len() {
        for (of, told) in &asks {
            let mut all = HashSet::new();
            words(of.clone(), &mut all);
            if all.iter().any(|w| params.contains(w) && !names.contains(w)) { continue }
            told.0.iter().for_each(|t| words(t.clone(), &mut names));
        }
    }
    let (keep, more): (Vec<_>, Vec<_>) = std::mem::take(&mut g.params).into_iter().partition(|p| own(p).is_none_or(|n| names.contains(&n)));
    let moved: HashSet<String> = more.iter().filter_map(own).collect();
    (g.params, out.params) = (keep.into_iter().collect(), more.into_iter().collect());
    if moved.is_empty() { return out }
    if let Some(w) = &mut g.where_clause {
        let (keep, more): (Vec<_>, Vec<_>) = std::mem::take(&mut w.predicates).into_iter().partition(|p| { let mut names = HashSet::new(); words(p.to_token_stream(), &mut names); names.is_disjoint(&moved) });
        w.predicates = keep.into_iter().collect();
        if !more.is_empty() { out.make_where_clause().predicates = more.into_iter().collect() }
    }
    out
}

pub fn add(g: &mut Generics, more: &Generics) {
    g.params.extend(more.params.iter().cloned());
    if let Some(w) = &more.where_clause { g.make_where_clause().predicates.extend(w.predicates.iter().cloned()) }
}

fn given(i: &mut ItemImpl) {
    let all = i.items.iter().filter_map(|x| match x { ImplItem::Type(t) => Some((t.ident.to_string(), t.ty.clone())), _ => None }).collect();
    Given(all).visit_item_impl_mut(i);
}

/// For `impl<T> Index<StateID> for Vec<T>` that does `&self[index.as_usize()]`: `StateID` and `as_usize`.
fn indexed(i: &ItemImpl) -> Option<(String, String)> {
    let last = i.trait_.as_ref()?.1.segments.last().filter(|s| s.ident == "Index")?;
    let list = matches!(&*i.self_ty, Type::Slice(_)) || type_name(&i.self_ty) == "Vec";
    let (PathArguments::AngleBracketed(a), true) = (&last.arguments, list && !is_test(&i.attrs)) else { return None };
    let GenericArgument::Type(Type::Path(of)) = a.args.first()? else { return None };
    let f = i.items.iter().find_map(|x| if let ImplItem::Fn(f) = x { Some(f) } else { None })?;
    let (FnArg::Typed(PatType { pat, .. }), [Stmt::Expr(Expr::Reference(r), None)]) = (f.sig.inputs.last()?, &f.block.stmts[..]) else { return None };
    let Expr::Index(x) = &*r.expr else { return None };
    let Expr::MethodCall(by) = &*x.index else { return None };
    let same = |e: &Expr, name: &str| matches!(e, Expr::Path(p) if p.path.is_ident(name));
    let Pat::Ident(p) = &**pat else { return None };
    (same(&x.expr, "self") && same(&by.receiver, &p.ident.to_string()) && by.args.is_empty()).then(|| Some((of.path.get_ident()?.to_string(), by.method.to_string())))?
}

struct NoDocs;

impl VisitMut for NoDocs {
    fn visit_attributes_mut(&mut self, all: &mut Vec<Attribute>) { all.retain(|a| !a.path().is_ident("doc")) }
}

/// Writes `Self::Error` as the type that the impl gives it, for methods that lose their trait.
struct Given(HashMap<String, Type>);

impl VisitMut for Given {
    fn visit_type_mut(&mut self, t: &mut Type) {
        visit_mut::visit_type_mut(self, t);
        let Type::Path(p) = &*t else { return };
        let parts: Vec<String> = p.path.segments.iter().map(|s| s.ident.to_string()).collect();
        if let [of, name] = &parts[..] { if let Some(is) = self.0.get(name).filter(|_| of == "Self") { *t = is.clone() } }
    }
}

/// Writes what file `m` calls `crate::geo::Point` as file `to` does, which is `Point` most of the time.
struct Short<'a> { project: &'a Project, m: usize, to: usize, changed: bool, found: Vec<(usize, String)>, locals: HashSet<String>, opened: Vec<(String, usize, String, Vec<String>)> }

/// The names of the variables in what `visit` looks at.
fn locals(visit: impl FnOnce(&mut Variables)) -> HashSet<String> {
    let mut all = Variables(HashSet::new());
    visit(&mut all);
    all.0
}

struct Variables(HashSet<String>);

impl<'a> Visit<'a> for Variables {
    fn visit_pat_ident(&mut self, p: &'a PatIdent) {
        // `Red` and `MAX` in a pattern are no variables.
        if !p.ident.to_string().starts_with(char::is_uppercase) { self.0.insert(p.ident.to_string()); }
        visit::visit_pat_ident(self, p);
    }
}

impl Short<'_> {
    /// What a `use` in this function calls `name`.
    fn opened(&mut self, name: &Ident) -> Option<Path0> {
        let (_, n, own, rest) = self.opened.iter().rev().find(|o| *name == o.0)?;
        let all = std::iter::once(&self.project.called(self.to, *n, own)).chain(rest).map(|p| Ident::new(p, name.span())).collect::<Vec<_>>();
        Some(parse_quote!(#(#all)::*))
    }

    /// The paths in what a macro of another form is given.
    fn tokens(&mut self, all: proc_macro2::TokenStream) -> proc_macro2::TokenStream {
        use proc_macro2::{Group, TokenTree};
        let all: Vec<TokenTree> = all.into_iter().collect();
        let is = |i: usize, c: char| matches!(all.get(i), Some(TokenTree::Punct(p)) if p.as_char() == c);
        let mut out = proc_macro2::TokenStream::new();
        let mut i = 0;
        while i < all.len() {
            match &all[i] {
                TokenTree::Group(g) => { out.extend([TokenTree::Group(Group::new(g.delimiter(), self.tokens(g.stream())))]); i += 1 }
                TokenTree::Ident(first) => {
                    let mut parts = vec![first.clone()];
                    while let (true, true, Some(TokenTree::Ident(next))) = (is(i + 1, ':'), is(i + 2, ':'), all.get(i + 3)) { parts.push(next.clone()); i += 3 }
                    i += 1;
                    let from = i - 1 - 3 * (parts.len() - 1);
                    // A field, a method or something with a type.
                    let other = from > 0 && (is(from - 1, '.') || is(from - 1, ':')) || parts.len() == 1 && is(i, ':');
                    let whole = quote::quote!(#(#parts)::*);
                    let path = if other { None } else { parse2::<Path0>(whole.clone()).ok() };
                    out.extend(path.map_or(whole, |mut p| { self.visit_path_mut(&mut p); p.to_token_stream() }));
                }
                t => { out.extend([t.clone()]); i += 1 }
            }
        }
        out
    }

    /// `Red` as `Color::Red`, when a `use` brought it.
    fn variant(&mut self, name: &Ident) -> Option<Path0> {
        let (n, of, variant) = self.project.variant(self.m, &name.to_string())?;
        let name = Ident::new(&variant, name.span());
        let own = Ident::new(&self.project.called(self.to, n, &of), name.span());
        self.found.push((n, of));
        self.changed = true;
        Some(parse_quote!(#own::#name))
    }
}

fn moved(q: &mut Option<QSelf>, before: usize, after: usize) {
    if let Some(q) = q { if q.position > 0 { q.position = (q.position + after).saturating_sub(before) } }
}

impl VisitMut for Short<'_> {
    /// `W: Write` tells which of the two it is.
    fn visit_trait_bound_mut(&mut self, b: &mut TraitBound) {
        if b.path.is_ident("Write") && self.project.outside(self.m, &["Write".into()], 0).is_some_and(|p| p[1..] == ["io", "Write"]) { b.path = parse_quote!(std::io::Write) }
        visit_mut::visit_trait_bound_mut(self, b);
    }

    /// `use super::Point;` in a function goes, and what it names is written out where it is used.
    fn visit_block_mut(&mut self, b: &mut Block) {
        let before = self.opened.len();
        let mut stmts = vec![];
        for s in std::mem::take(&mut b.stmts) {
            let Stmt::Item(Item::Use(u)) = &s else { stmts.push(s); continue };
            let mut all = vec![];
            imports(&u.tree, "", &mut all);
            let found: Vec<_> = all.iter().map(|(name, path)| {
                let mut parts: Vec<String> = path.split("::").map(String::from).collect();
                if name == "*" { parts.push("*".into()) }
                self.project.find(self.m, &parts, 0).map(|(n, own, used)| (name.clone(), n, own, parts[used..].to_vec()))
            }).collect();
            if found.is_empty() || found.iter().any(Option::is_none) { stmts.push(s); continue }
            for (name, n, own, rest) in found.into_iter().flatten() {
                self.found.push((n, own.clone()));
                if name != "*" { self.opened.push((name, n, own, rest)); continue }
                let path = [&[self.project.called(self.to, n, &own)], &rest[..]].concat().join("::");
                if let Ok(new) = parse_str::<Stmt>(&format!("use {path};")) { stmts.push(new) }
            }
            self.changed = true;
        }
        b.stmts = stmts;
        visit_mut::visit_block_mut(self, b);
        self.opened.truncate(before);
    }

    fn visit_pat_mut(&mut self, p: &mut Pat) {
        // A name alone is a constant or a variant, if there is one, and a new variable otherwise.
        if let Pat::Ident(PatIdent { ident, by_ref: None, mutability: None, subpat: None, .. }) = p {
            let name = ident.to_string();
            if let Some(path) = self.opened(ident).filter(|p| p.segments.len() > 1) { *p = parse_quote!(#path); return }
            let constant = self.project.find(self.m, std::slice::from_ref(&name), 0).filter(|(n, name, _)| matches!(self.project.files[*n].file.items[self.project.defined[*n][name]], Item::Const(_)));
            if let Some((n, of, _)) = constant {
                let own = self.project.called(self.to, n, &of);
                if own != name { *ident = Ident::new(&own, ident.span()); self.found.push((n, of)); self.changed = true }
            } else if let Some(path) = self.variant(&ident.clone()) { *p = parse_quote!(#path) }
            return;
        }
        visit_mut::visit_pat_mut(self, p);
    }

    fn visit_macro_mut(&mut self, m: &mut Macro) {
        let before = std::mem::replace(&mut self.changed, false);
        if let Ok(mut all) = m.parse_body_with(punctuated::Punctuated::<Expr, Token![,]>::parse_terminated) {
            all.iter_mut().for_each(|e| self.visit_expr_mut(e));
            if self.changed { m.tokens = all.to_token_stream() }
        } else if let Ok(Expr::Repeat(mut r)) = parse2::<Expr>({ let all = &m.tokens; quote::quote!([#all]) }) {
            self.visit_expr_repeat_mut(&mut r);
            if self.changed { let (e, n) = (&r.expr, &r.len); m.tokens = quote::quote!(#e; #n) }
        } else {
            let new = self.tokens(m.tokens.clone());
            if self.changed { m.tokens = new }
        }
        self.changed |= before;
    }

    /// `<Self as Deref>::Target`: what is in front of the `>` can get longer or shorter.
    fn visit_type_path_mut(&mut self, t: &mut TypePath) {
        let before = t.path.segments.len();
        visit_mut::visit_type_path_mut(self, t);
        moved(&mut t.qself, before, t.path.segments.len());
    }
    fn visit_expr_path_mut(&mut self, e: &mut ExprPath) {
        let before = e.path.segments.len();
        visit_mut::visit_expr_path_mut(self, e);
        moved(&mut e.qself, before, e.path.segments.len());
    }

    fn visit_path_mut(&mut self, p: &mut Path0) {
        visit_mut::visit_path_mut(self, p);
        if p.leading_colon.is_some() { return }
        let parts: Vec<String> = p.segments.iter().map(|s| s.ident.to_string()).collect();
        // A variable can have the name of a function.
        if parts.len() == 1 && self.locals.contains(&parts[0]) { return }
        if let Some(mut whole) = self.opened(&p.segments[0].ident) {
            whole.segments.last_mut().unwrap().arguments = p.segments[0].arguments.clone();
            whole.segments.extend(p.segments.iter().skip(1).cloned());
            *p = whole;
            return;
        }
        let Some((n, name, used)) = self.project.find(self.m, &parts, 0) else {
            if parts.len() > 1 && !is_std(&parts[0]) {
                if let Some(std) = self.project.outside(self.m, &parts, 0) {
                    let last = p.segments.last().unwrap().arguments.clone();
                    if p.segments.iter().rev().skip(1).all(|s| s.arguments.is_none()) {
                        *p = parse_str(&std.join("::")).unwrap_or(p.clone());
                        p.segments.last_mut().unwrap().arguments = last;
                        self.changed = true;
                        return;
                    }
                }
            }
            if let ([one], Some(first)) = (&parts[..], p.segments.first()) { if first.arguments.is_empty() && *one != "Self" { if let Some(whole) = self.variant(&first.ident.clone()) { *p = whole } } }
            return;
        };
        let own = self.project.called(self.to, n, &name);
        if used == 1 && parts[0] == own { return }
        if self.project.defined[n].get(&name).is_some_and(|k| matches!(self.project.files[n].file.items[*k], Item::Fn(_))) && used < parts.len() { return }
        let mut last = p.segments[used - 1].clone();
        last.ident = Ident::new(&own, p.segments[used - 1].ident.span());
        p.segments = std::iter::once(last).chain(p.segments.iter().skip(used).cloned()).collect();
        self.changed = true;
        self.found.push((n, name));
    }
}
