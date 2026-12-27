//! Brings what a file uses from the project's other files into its parsed copy, so that the rest of the adapter only
//! ever looks at one file. `homes` keeps where each of those things lives.
use crate::*;
use syn::visit_mut::{self, VisitMut};

pub struct Source { pub name: String, pub text: String, pub file: File }

pub struct Linked {
    pub homes: HashMap<String, String>,
    /// Brought functions and implementations, as text for the copy of the original.
    pub extras: Vec<String>,
    /// Functions of the file whose paths were shortened, by where they start.
    pub sources: HashMap<usize, String>,
    /// How many of the items are the file's own.
    pub own: usize,
}

pub struct Project { files: Vec<Source>, places: HashMap<Vec<String>, usize>, uses: Vec<Vec<(String, Vec<String>)>>, paths: Vec<Vec<String>>, defined: Vec<HashMap<String, usize>> }

fn defined(i: &Item) -> Option<String> {
    Some(match i {
        Item::Fn(f) => &f.sig.ident, Item::Struct(s) => &s.ident, Item::Enum(e) => &e.ident, Item::Type(t) => &t.ident, Item::Const(c) => &c.ident,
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
            places.insert(if matches!(&parts[..], [one] if ["lib", "main", "mod"].contains(&one.as_str())) { vec![] } else { parts }, n);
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
        }).collect();
        Project { files, places, uses, paths, defined }
    }

    pub fn names(&self) -> &[Source] { &self.files }

    fn path_of(&self, m: usize) -> Vec<String> { self.paths[m].clone() }

    fn has(&self, m: usize, name: &str) -> bool { self.defined[m].contains_key(name) }

    /// The item of the project that a path in file `m` leads to, and how much of the path that takes.
    fn find(&self, m: usize, path: &[String], depth: usize) -> Option<(usize, String, usize)> {
        if depth > 8 { return None }
        let mut at = self.path_of(m);
        let mut used = 0;
        match path.first()?.as_str() {
            "crate" => { at.clear(); used = 1 }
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
        self.descend(at, path, used, depth)
    }

    /// As `find`, for the path of a `use`, whose first name isn't one that another `use` gives.
    fn find_from(&self, m: usize, path: &[String], depth: usize) -> Option<(usize, String, usize)> {
        if ["crate", "self", "super"].contains(&path.first()?.as_str()) { return self.find(m, path, depth) }
        let mut at = self.path_of(m);
        at.push(path[0].clone());
        if self.places.contains_key(&at) { return self.descend(at, path, 1, depth) }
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
            let mut whole = to.clone();
            if as_ == "*" { whole.push(name.clone()) }
            if let Some((n, name, taken)) = self.find_from(m, &whole, depth + 1) { if taken == whole.len() { return Some((n, name, used + 1)) } }
        }
        None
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

    /// Adds to `file`, the parsed copy of file `m`, what it uses from the others.
    pub fn link(&self, m: usize, file: &mut File) -> Linked {
        let mut out = Linked { homes: HashMap::new(), extras: vec![], sources: HashMap::new(), own: file.items.len() };
        let mut short = Short { project: self, m, changed: false, found: vec![] };
        for i in file.items.iter_mut().filter(|i| !tests(i)) {
            match i {
                Item::Fn(f) => {
                    short.changed = false;
                    short.visit_item_fn_mut(f);
                    if short.changed { let (s, b) = (&f.sig, &f.block); out.sources.insert(first_token(s).byte_range().start, quote::quote!(#s #b).to_string()); }
                }
                Item::Impl(x) => for f in &mut x.items {
                    short.changed = false;
                    short.visit_impl_item_mut(f);
                    if let (true, ImplItem::Fn(f)) = (short.changed, f) { let (s, b) = (&f.sig, &f.block); out.sources.insert(first_token(s).byte_range().start, quote::quote!(#s #b).to_string()); }
                },
                Item::Use(_) => {}
                i => short.visit_item_mut(i),
            }
        }
        let mut left = short.found;
        let mut known = HashSet::new();
        for i in file.items.iter().filter(|i| !tests(i) && !matches!(i, Item::Use(_))) {
            words(i.to_token_stream(), &mut known);
            left.extend(self.named(m, i.to_token_stream()));
        }
        let mut brought: Vec<(usize, String)> = vec![];
        let mut done: HashSet<(usize, usize, String)> = HashSet::new();
        loop {
            while let Some((n, name)) = left.pop() {
                if n == m || out.homes.contains_key(&name) || self.has(m, &name) || brought.len() > 200 { continue }
                let Some(item) = self.defined[n].get(&name).map(|k| &self.files[n].file.items[*k]) else { continue };
                let item = self.take(n, item.clone(), &mut left, &mut known);
                self.library(m, n, &item, &mut file.items);
                if let Item::Fn(f) = &item { out.extras.push(f.to_token_stream().to_string()) }
                file.items.push(item);
                out.homes.insert(name.clone(), self.files[n].name.clone());
                brought.push((n, name));
            }
            // The methods of the types that came along, as far as something names them.
            for (n, name) in brought.clone() {
                for (at, i) in self.files[n].file.items.iter().enumerate() {
                    let Item::Impl(i) = i else { continue };
                    let on = match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t };
                    if type_name(on) != name || !i.generics.params.iter().all(|g| matches!(g, GenericParam::Lifetime(_))) || is_test(&i.attrs) { continue }
                    let operator = plain::is_operator(i);
                    let mut part = i.clone();
                    part.items.retain(|x| match x {
                        ImplItem::Fn(f) => (operator || known.contains(&f.sig.ident.to_string())) && done.insert((n, at, f.sig.ident.to_string())),
                        _ => true,
                    });
                    if !part.items.iter().any(|x| matches!(x, ImplItem::Fn(_))) { continue }
                    let Item::Impl(part) = self.take(n, Item::Impl(part), &mut left, &mut known) else { continue };
                    self.library(m, n, &Item::Impl(part.clone()), &mut file.items);
                    let mut text = part.clone();
                    if !operator { text.trait_ = None; text.items.retain(|x| !matches!(x, ImplItem::Type(_))) }
                    out.extras.push(text.to_token_stream().to_string());
                    file.items.push(Item::Impl(part));
                }
            }
            if left.is_empty() { break }
        }
        out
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

    /// A copy of an item of file `n` with short paths; what it names goes to `left`.
    fn take(&self, n: usize, mut item: Item, left: &mut Vec<(usize, String)>, known: &mut HashSet<String>) -> Item {
        let mut short = Short { project: self, m: n, changed: false, found: vec![] };
        short.visit_item_mut(&mut item);
        left.append(&mut short.found);
        words(item.to_token_stream(), known);
        left.extend(self.named(n, item.to_token_stream()));
        item
    }
}

/// Writes `crate::geo::Point` as `Point`.
struct Short<'a> { project: &'a Project, m: usize, changed: bool, found: Vec<(usize, String)> }

impl VisitMut for Short<'_> {
    fn visit_path_mut(&mut self, p: &mut Path0) {
        visit_mut::visit_path_mut(self, p);
        if p.leading_colon.is_some() { return }
        let parts: Vec<String> = p.segments.iter().map(|s| s.ident.to_string()).collect();
        let Some((n, name, used)) = self.project.find(self.m, &parts, 0) else { return };
        if used == 1 && parts[0] == name { return }
        if self.project.defined[n].get(&name).is_some_and(|k| matches!(self.project.files[n].file.items[*k], Item::Fn(_))) && used < parts.len() { return }
        let mut last = p.segments[used - 1].clone();
        last.ident = Ident::new(&name, p.segments[used - 1].ident.span());
        p.segments = std::iter::once(last).chain(p.segments.iter().skip(used).cloned()).collect();
        self.changed = true;
        self.found.push((n, name));
    }
}
