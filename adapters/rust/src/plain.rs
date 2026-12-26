//! Makes plain functions of two kinds that have no signature in a port otherwise: a generic one is taken for whole
//! numbers, and one that changes what it is handed gives that back instead. Only the parsed copy changes: the
//! original is built and called as it is written.
use crate::*;
use proc_macro2::{TokenStream, TokenTree};
use std::collections::BTreeMap;
use syn::visit::Visit;
use syn::visit_mut::{self, VisitMut};

/// The traits that `i64` has, so that a function that asks for nothing else can be taken for it.
const TRAITS: [&str; 22] = ["Ord", "PartialOrd", "Eq", "PartialEq", "Copy", "Clone", "Debug", "Display", "Default", "Hash", "Sized", "Add", "Sub", "Mul",
    "Div", "Rem", "Neg", "AddAssign", "SubAssign", "MulAssign", "Sum", "ToString"];

struct Named<'a>(&'a HashSet<String>);

impl VisitMut for Named<'_> {
    fn visit_path_mut(&mut self, p: &mut syn::Path) {
        if p.leading_colon.is_none() && p.segments[0].arguments.is_none() && self.0.contains(&p.segments[0].ident.to_string()) {
            p.segments[0].ident = Ident::new("i64", p.segments[0].ident.span());
        }
        visit_mut::visit_path_mut(self, p);
    }
}

fn fits(bounds: &syn::punctuated::Punctuated<TypeParamBound, Token![+]>) -> bool {
    bounds.iter().all(|b| match b {
        TypeParamBound::Trait(t) => t.path.segments.last().is_some_and(|s| TRAITS.contains(&s.ident.to_string().as_str())),
        _ => false,
    })
}

/// Takes the type parameters of `f` for `i64` where that is allowed.
fn whole_numbers(f: &mut ItemFn) {
    let g = &f.sig.generics;
    let names: HashSet<String> = g.params.iter().filter_map(|p| if let GenericParam::Type(t) = p { Some(t.ident.to_string()) } else { None }).collect();
    let plain = g.params.iter().all(|p| match p {
        GenericParam::Type(t) => fits(&t.bounds),
        GenericParam::Lifetime(_) => true,
        GenericParam::Const(_) => false,
    }) && g.where_clause.iter().flat_map(|w| &w.predicates).all(|w| match w {
        WherePredicate::Type(t) => fits(&t.bounds) && matches!(&t.bounded_ty, Type::Path(p) if p.path.get_ident().is_some_and(|i| names.contains(&i.to_string()))),
        _ => true,
    });
    if names.is_empty() || !plain {
        return;
    }
    f.sig.generics.params = f.sig.generics.params.iter().filter(|p| matches!(p, GenericParam::Lifetime(_))).cloned().collect();
    f.sig.generics.where_clause = None;
    Named(&names).visit_item_fn_mut(f);
}

/// What a function that changes its arguments was: which ones, and what it gave back itself.
pub struct Changes {
    pub at: Vec<usize>,
    pub names: Vec<String>,
    /// Those that were slices.
    pub slices: Vec<usize>,
    pub output: Option<Type>,
    /// Whether it gives a value besides what it changed.
    pub gives: bool,
    /// Why its body can't be read, or "".
    pub problem: String,
}

fn ident(e: &Expr) -> Option<Ident> {
    match e {
        Expr::Path(p) => p.path.get_ident().cloned(),
        Expr::Paren(p) => ident(&p.expr),
        _ => None,
    }
}

/// Where a function came from that was a method: its type, its own name, and its source if that isn't the project's text.
pub struct Method { pub of: String, pub name: String, pub code: Option<String> }

/// Tokens with `self` as `this` and `Self` as the type. `named`: what the implementation says its own types are.
fn plainly(tokens: TokenStream, of: Option<&Ident>, named: &HashMap<String, TokenStream>) -> TokenStream {
    let all: Vec<TokenTree> = tokens.into_iter().collect();
    let colon = |i: usize| matches!((all.get(i), all.get(i + 1)), (Some(TokenTree::Punct(a)), Some(TokenTree::Punct(b))) if a.as_char() == ':' && b.as_char() == ':');
    let mut out = TokenStream::new();
    let mut i = 0;
    while i < all.len() {
        match &all[i] {
            TokenTree::Group(g) => {
                let mut new = proc_macro2::Group::new(g.delimiter(), plainly(g.stream(), of, named));
                new.set_span(g.span());
                out.extend([TokenTree::Group(new)]);
            }
            TokenTree::Ident(id) if id == "Self" => {
                if let (true, Some(TokenTree::Ident(what))) = (colon(i + 1), all.get(i + 3)) {
                    if let Some(t) = named.get(&what.to_string()) { out.extend(t.clone()); i += 4; continue }
                }
                match of { Some(of) => out.extend([TokenTree::Ident(Ident::new(&of.to_string(), id.span()))]), None => out.extend([all[i].clone()]) }
            }
            TokenTree::Ident(id) if id == "self" && of.is_some() && !colon(i + 1) => out.extend([TokenTree::Ident(Ident::new("this", id.span()))]),
            t => out.extend([t.clone()]),
        }
        i += 1;
    }
    out
}

/// The operators and conversions that the file's types have, as they are written: other functions may use them.
pub fn is_operator(i: &ItemImpl) -> bool {
    const KNOWN: [&str; 25] = ["Add", "Sub", "Mul", "Div", "Rem", "Neg", "Not", "BitAnd", "BitOr", "BitXor", "Shl", "Shr", "AddAssign", "SubAssign", "MulAssign", "DivAssign",
        "RemAssign", "PartialEq", "Eq", "PartialOrd", "Ord", "From", "Default", "Display", "Index"];
    i.trait_.as_ref().is_some_and(|(_, t, _)| t.segments.last().is_some_and(|s| KNOWN.contains(&s.ident.to_string().as_str())))
}

pub fn operators(file: &File, text: &str) -> Vec<String> {
    file.items.iter().filter_map(|i| match i {
        Item::Impl(i) if !is_test(&i.attrs) && is_operator(i) =>
            text.get(i.impl_token.span.byte_range().start..i.brace_token.span.close().byte_range().end).map(String::from),
        _ => None,
    }).collect()
}

/// Puts the methods of the file's own types next to its functions: `fn area(&self)` of `Shape` is `fn Shape_area(this: &Shape)`.
fn free_methods(file: &mut File, linked: &mut link::Linked) -> HashMap<String, Method> {
    let mut taken: HashSet<String> = file.items.iter().filter_map(|i| if let Item::Fn(f) = i { Some(f.sig.ident.to_string()) } else { None }).collect();
    let own: HashSet<String> = file.items.iter().filter_map(|i| match i {
        Item::Struct(s) if s.generics.params.is_empty() => Some(s.ident.to_string()),
        Item::Enum(e) if e.generics.params.is_empty() => Some(e.ident.to_string()),
        _ => None,
    }).collect();
    let (mut found, mut freed) = (HashMap::new(), vec![]);
    for (at, item) in file.items.iter_mut().enumerate() {
        let Item::Impl(i) = item else { continue };
        let on = match &*i.self_ty { Type::Reference(r) if r.mutability.is_none() => &*r.elem, t => t };
        let Type::Path(p) = on else { continue };
        let Some(of) = p.path.get_ident().cloned() else { continue };
        if is_test(&i.attrs) || !own.contains(&of.to_string()) || i.generics.params.iter().any(|g| !matches!(g, GenericParam::Lifetime(_))) { continue }
        if i.trait_.as_ref().is_some_and(|(_, t, _)| t.segments.last().is_some_and(|s| s.ident == "Clone")) { continue }
        let named: HashMap<String, TokenStream> = i.items.iter().filter_map(|x| if let ImplItem::Type(t) = x { Some((t.ident.to_string(), t.ty.to_token_stream())) } else { None }).collect();
        i.items.retain(|x| {
            let ImplItem::Fn(f) = x else { return true };
            let name = f.sig.ident.to_string();
            let free = format!("{of}_{name}");
            let mut sig = f.sig.clone();
            if let Some(FnArg::Receiver(r)) = sig.inputs.first() {
                if r.colon_token.is_some() { return true }
                let own = match (&r.reference, &r.mutability) {
                    (Some(_), Some(_)) => parse_quote!(this: &mut #of),
                    (Some(_), None) => parse_quote!(this: &#of),
                    (None, Some(_)) => parse_quote!(mut this: #of),
                    (None, None) => parse_quote!(this: #of),
                };
                sig.inputs[0] = own;
            }
            if is_test(&f.attrs) || taken.contains(&free) { return true }
            sig.ident = Ident::new(&free, f.sig.ident.span());
            let whole = ItemFn { attrs: f.attrs.clone(), vis: f.vis.clone(), sig, block: Box::new(f.block.clone()) };
            let Ok(whole) = syn::parse2::<ItemFn>(plainly(whole.to_token_stream(), Some(&of), &named)) else { return true };
            let code = (!named.is_empty()).then(|| {
                let (sig, block) = (&f.sig, &f.block);
                plainly(quote::quote!(#sig #block), None, &named).to_string()
            });
            if at >= linked.own { if let Some(home) = linked.homes.get(&of.to_string()).cloned() { linked.homes.insert(free.clone(), home); } }
            taken.insert(free.clone());
            found.insert(free, Method { of: of.to_string(), name, code });
            freed.push(Item::Fn(whole));
            false
        });
    }
    file.items.extend(freed);
    found
}

type Changing = BTreeMap<String, (Vec<usize>, bool)>;

/// Moves calls of functions that change a part of a list in front of the statement they are in, as they get a list of
/// their own for it: `sort(&mut v[1..])` becomes `let mut part = v[1..].to_vec(); sort(&mut part);`, copied back into `v`.
struct Calls<'a> {
    all: &'a Changing,
    before: Vec<Stmt>,
    read: usize,
}

/// Where an argument that is changed lives, and which part of the list there it is.
fn place(e: &Expr) -> Option<(Expr, Option<ExprRange>)> {
    match e {
        Expr::Paren(p) => place(&p.expr),
        Expr::Path(p) if p.path.get_ident().is_some() => Some((e.clone(), None)),
        Expr::MethodCall(m) if m.method == "as_mut_slice" => place(&m.receiver),
        Expr::Reference(r) if r.mutability.is_some() => match &*r.expr {
            Expr::Unary(ExprUnary { op: UnOp::Deref(_), expr, .. }) => place(expr),
            Expr::Index(i) => match &*i.index {
                Expr::Range(range) if range.start.is_none() && range.end.is_none() => place(&i.expr),
                Expr::Range(range) => match place(&i.expr)? { (p, None) => Some((p, Some(range.clone()))), _ => None },
                _ => Some((r.expr.as_ref().clone(), None)),
            },
            Expr::Path(_) => Some((r.expr.as_ref().clone(), None)),
            _ => None,
        },
        _ => None,
    }
}

impl Calls<'_> {
    fn moved(&mut self, e: &Expr) -> Option<Expr> {
        let Expr::Call(c) = e else { return None };
        let (at, gives) = self.all.get(&ident(&c.func)?.to_string())?;
        let places: Option<Vec<_>> = at.iter().map(|i| place(&c.args[*i])).collect();
        let places = places?;
        let mut call = c.clone();
        let (mut first, mut last): (Vec<Stmt>, Vec<Stmt>) = (vec![], vec![]);
        for (i, (to, part)) in at.iter().zip(&places) {
            let Some(r) = part else { call.args[*i] = parse_quote!(&mut #to); continue };
            let name = Ident::new(&format!("part{}", if first.is_empty() { String::new() } else { (first.len() + 1).to_string() }), proc_macro2::Span::call_site());
            first.push(parse_quote!(let mut #name = #to[#r].to_vec();));
            call.args[*i] = parse_quote!(&mut #name);
            last.push(match &r.start {
                Some(from) => parse_quote!(for k in 0..#name.len() { #to[#from + k] = #name[k]; }),
                None => parse_quote!(for k in 0..#name.len() { #to[k] = #name[k]; }),
            });
        }
        self.read += 1;
        if first.is_empty() { return Some(Expr::Call(call)) }
        self.before.append(&mut first);
        self.before.push(if *gives { parse_quote!(let given = #call;) } else { parse_quote!(#call;) });
        self.before.append(&mut last);
        Some(if *gives { parse_quote!(given) } else { parse_quote!(()) })
    }
}

impl VisitMut for Calls<'_> {
    fn visit_block_mut(&mut self, b: &mut Block) {
        let outer = std::mem::take(&mut self.before);
        let mut out = vec![];
        for mut s in std::mem::take(&mut b.stmts) {
            let mut nothing = false;
            match &mut s {
                Stmt::Local(l) => if let Some(i) = &mut l.init { self.visit_expr_mut(&mut i.expr); if let Some((_, e)) = &mut i.diverge { self.inside(e) } },
                Stmt::Expr(e, _) => { self.visit_expr_mut(e); nothing = matches!(e, Expr::Tuple(t) if t.elems.is_empty()) }
                _ => {}
            }
            let before = std::mem::take(&mut self.before);
            nothing &= !before.is_empty();
            // Two results in one statement would have the same name.
            out.extend(before);
            if !nothing { out.push(s) }
        }
        b.stmts = out;
        self.before = outer;
    }
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        match e {
            Expr::If(i) => {
                self.visit_expr_mut(&mut i.cond);
                self.visit_block_mut(&mut i.then_branch);
                if let Some((_, e)) = &mut i.else_branch { self.inside(e) }
            }
            Expr::Match(m) => {
                self.visit_expr_mut(&mut m.expr);
                for a in &mut m.arms { self.inside(&mut a.body) }
            }
            Expr::ForLoop(f) => { self.visit_expr_mut(&mut f.expr); self.visit_block_mut(&mut f.body) }
            Expr::While(w) => {
                let kept = w.cond.clone();
                let outer = std::mem::take(&mut self.before);
                let read = self.read;
                self.visit_expr_mut(&mut w.cond);
                // What a condition needs first can't leave the loop.
                if !std::mem::replace(&mut self.before, outer).is_empty() { w.cond = kept; self.read = read }
                self.visit_block_mut(&mut w.body)
            }
            Expr::Binary(b) if matches!(b.op, BinOp::And(_) | BinOp::Or(_)) => { self.visit_expr_mut(&mut b.left); self.inside(&mut b.right) }
            Expr::Closure(_) => {}
            _ => {
                visit_mut::visit_expr_mut(self, e);
                if let Some(value) = self.moved(e) { *e = value }
            }
        }
    }
    fn visit_item_mut(&mut self, _: &mut Item) {}
}

impl Calls<'_> {
    /// An expression that only runs sometimes, so what it needs before it can't leave it.
    fn inside(&mut self, e: &mut Expr) {
        let outer = std::mem::take(&mut self.before);
        self.visit_expr_mut(e);
        let mut before = std::mem::replace(&mut self.before, outer);
        if !before.is_empty() {
            before.push(Stmt::Expr(e.clone(), None));
            *e = parse_quote!({ #(#before)* });
        }
    }
}

struct Count<'a>(&'a Changing, usize);
impl<'a> Visit<'a> for Count<'_> {
    fn visit_expr_call(&mut self, c: &'a ExprCall) {
        self.1 += ident(&c.func).is_some_and(|f| self.0.contains_key(&f.to_string())) as usize;
        syn::visit::visit_expr_call(self, c);
    }
}

/// Moves the calls in `b`, and says whether that is all of them.
fn move_calls(b: &mut Block, all: &Changing) -> bool {
    let mut there = Count(all, 0);
    there.visit_block(b);
    let there = there.1;
    let mut calls = Calls { all, before: vec![], read: 0 };
    calls.visit_block_mut(b);
    there == calls.read
}

/// Reads loops over references that can change a list as loops over its places: `for x in xs.iter_mut() { *x += 1 }`
/// is `for at in 0..xs.len() { xs[at] += 1 }`.
struct Loops {
    /// Names that are references to a list already.
    lists: HashSet<String>,
    taken: HashSet<String>,
}

struct Element<'a>(&'a Ident, &'a Expr);

impl VisitMut for Element<'_> {
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        let own = |e: &Expr| ident(e).is_some_and(|i| i == *self.0);
        let to = self.1;
        match e {
            Expr::Unary(ExprUnary { op: UnOp::Deref(_), expr, .. }) if own(expr) => { *e = to.clone(); return }
            Expr::Call(c) => for a in &mut c.args { if own(a) { *a = parse_quote!(&mut #to) } },
            _ => {}
        }
        if own(e) { *e = to.clone(); return }
        visit_mut::visit_expr_mut(self, e);
    }
}

impl Loops {
    fn list(&self, e: &Expr) -> Option<Expr> {
        match e {
            Expr::Paren(p) => self.list(&p.expr),
            Expr::Path(_) if ident(e).is_some_and(|i| self.lists.contains(&i.to_string())) => Some(e.clone()),
            Expr::Reference(r) if r.mutability.is_some() => Some((*r.expr).clone()),
            Expr::MethodCall(m) if m.method == "iter_mut" && m.args.is_empty() => Some((*m.receiver).clone()),
            _ => None,
        }
    }
    /// The same steps over the places, and which part of the pattern is the element: all of it (0), or one of two.
    fn places(&self, e: &Expr) -> Option<(Expr, Expr, usize)> {
        if let Some(list) = self.list(e) {
            let whole: Expr = parse_quote!(0..#list.len());
            return Some((whole, list, 0));
        }
        let Expr::MethodCall(m) = e else { return None };
        let (from, list, at) = self.places(&m.receiver)?;
        let at = match m.method.to_string().as_str() {
            "enumerate" if at == 0 => 2,
            "zip" if at == 0 => 1,
            "skip" | "take" | "step_by" | "rev" => at,
            _ => return None,
        };
        let mut m = m.clone();
        *m.receiver = if matches!(from, Expr::Range(_)) { parse_quote!((#from)) } else { from };
        Some((Expr::MethodCall(m), list, at))
    }
    fn change(&mut self, pat: &mut Pat, over: &Expr, body: &mut Block) -> Option<Expr> {
        let (over, list, at) = self.places(over)?;
        let part = match (at, &mut *pat) {
            (0, p) => p,
            (n, Pat::Tuple(t)) if t.elems.len() == 2 => &mut t.elems[n - 1],
            _ => return None,
        };
        let Pat::Ident(name) = part else { return None };
        let old = name.ident.clone();
        let mut at = "at".to_string();
        let mut n = 1;
        while self.taken.contains(&at) { n += 1; at = format!("at{n}"); }
        self.taken.insert(at.clone());
        name.ident = Ident::new(&at, old.span());
        let new = &name.ident;
        Element(&old, &parse_quote!(#list[#new])).visit_block_mut(body);
        // A plain range needs no brackets.
        Some(match over { Expr::Paren(p) => *p.expr, e => e })
    }
}

impl VisitMut for Loops {
    fn visit_item_mut(&mut self, _: &mut Item) {}
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        if let Expr::MethodCall(m) = e {
            if let (true, [Expr::Closure(c)]) = (m.method == "for_each", &m.args.iter().cloned().collect::<Vec<_>>()[..]) {
                if let (true, true) = (c.inputs.len() == 1, self.places(&m.receiver).is_some()) {
                    let (p, over, body) = (&c.inputs[0], &m.receiver, &c.body);
                    *e = parse_quote!(for #p in #over { #body; });
                }
            }
        }
        if let Expr::ForLoop(f) = e {
            let over = (*f.expr).clone();
            if let Some(over) = self.change(&mut f.pat, &over, &mut f.body) { *f.expr = over }
        }
        visit_mut::visit_expr_mut(self, e);
    }
}

struct Names(HashSet<String>);
impl<'a> Visit<'a> for Names {
    fn visit_ident(&mut self, i: &'a Ident) { self.0.insert(i.to_string()); }
}

/// Puts the functions inside `file`'s functions next to them, where their names are free.
fn lift(file: &mut File, homes: &mut HashMap<String, String>) {
    let mut names: HashMap<String, usize> = HashMap::new();
    let mut inner: Vec<ItemFn> = vec![];
    fn count(names: &mut HashMap<String, usize>, items: &[Item]) {
        for i in items {
            let Item::Fn(f) = i else { continue };
            *names.entry(f.sig.ident.to_string()).or_default() += 1;
            let inside: Vec<Item> = f.block.stmts.iter().filter_map(|s| if let Stmt::Item(i) = s { Some(i.clone()) } else { None }).collect();
            count(names, &inside);
        }
    }
    count(&mut names, &file.items);
    for item in &mut file.items {
        let Item::Fn(f) = item else { continue };
        if is_test(&f.attrs) { continue }
        f.block.stmts.retain(|s| match s {
            Stmt::Item(Item::Fn(g)) if names[&g.sig.ident.to_string()] == 1 => {
                if let Some(home) = homes.get(&f.sig.ident.to_string()).cloned() { homes.insert(g.sig.ident.to_string(), home); }
                inner.push(g.clone());
                false
            }
            _ => true,
        });
    }
    file.items.extend(inner.into_iter().map(Item::Fn));
}

fn changed(f: &ItemFn) -> Vec<usize> {
    f.sig.inputs.iter().enumerate().filter(|(_, a)| matches!(a, FnArg::Typed(a) if matches!(&*a.ty, Type::Reference(r) if r.mutability.is_some()))).map(|(i, _)| i).collect()
}

pub fn plain(file: &mut File, linked: &mut link::Linked) -> (HashMap<String, Changes>, HashMap<String, Method>) {
    let methods = free_methods(file, linked);
    lift(file, &mut linked.homes);
    let mut all = BTreeMap::new();
    for item in &mut file.items {
        let Item::Fn(f) = item else { continue };
        whole_numbers(f);
        let at = changed(f);
        let named = f.sig.inputs.iter().all(|a| matches!(a, FnArg::Typed(a) if matches!(&*a.pat, Pat::Ident(_))));
        if !at.is_empty() && named && !matches!(&f.sig.output, ReturnType::Type(_, t) if has_reference(t)) {
            all.insert(f.sig.ident.to_string(), (at, matches!(f.sig.output, ReturnType::Type(..))));
        }
    }
    let mut out = HashMap::new();
    for item in &mut file.items {
        let Item::Fn(f) = item else { continue };
        let name = f.sig.ident.to_string();
        let own = all.get(&name);
        let lists = f.sig.inputs.iter().enumerate().filter_map(|(i, a)| match a {
            FnArg::Typed(a) if own.is_some_and(|(at, _)| at.contains(&i)) => if let Pat::Ident(p) = &*a.pat { Some(p.ident.to_string()) } else { None },
            _ => None,
        }).collect();
        let mut taken = Names(HashSet::new());
        taken.visit_item_fn(f);
        Loops { lists, taken: taken.0 }.visit_block_mut(&mut f.block);
        let whole = move_calls(&mut f.block, &all);
        let problem = if whole { String::new() } else { "a call that changes part of a value".to_string() };
        let output = match &f.sig.output { ReturnType::Type(_, t) => Some((**t).clone()), ReturnType::Default => None };
        let Some((at, _)) = own else {
            if !whole { out.insert(name, Changes { at: vec![], names: vec![], slices: vec![], output, gives: true, problem }); }
            continue;
        };
        let (mut names, mut types, mut slices) = (vec![], vec![], vec![]);
        for (i, a) in f.sig.inputs.iter_mut().enumerate() {
            let FnArg::Typed(a) = a else { continue };
            if !at.contains(&i) { continue }
            let Type::Reference(r) = &mut *a.ty else { continue };
            if matches!(&*r.elem, Type::Slice(_)) { slices.push(i) }
            r.mutability = None;
            let own: Type = match &*r.elem { Type::Slice(s) => { let e = &s.elem; parse_quote!(Vec<#e>) } t => t.clone() };
            *a.ty = own.clone();
            types.push(own);
            let Pat::Ident(p) = &mut *a.pat else { continue };
            p.mutability = Some(Default::default());
            names.push(p.ident.to_string().trim_start_matches("r#").to_string());
        }
        // An error leaves nothing to compare but itself.
        let value = output.as_ref().map(|t| ok_type(t).unwrap_or(t).clone()).filter(|t| !matches!(t, Type::Tuple(t) if t.elems.is_empty()));
        f.sig.output = match (&value, &types[..]) {
            (Some(t), all) => parse_quote!(-> (#t, #(#all),*)),
            (None, [one]) => parse_quote!(-> #one),
            (None, all) => parse_quote!(-> (#(#all),*)),
        };
        out.insert(name, Changes { at: at.clone(), names, slices, output, gives: value.is_some(), problem });
    }
    (out, methods)
}
