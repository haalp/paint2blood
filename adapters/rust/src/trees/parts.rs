//! Functions that a draft needs for itself: a generic one for other types than those that it is taken for, and what the
//! project's own traits give a number. They stand next to the drafted function and are no functions of the port.
use super::*;
use crate::plain::{plainly, Element, Named};
use syn::visit_mut::{self, VisitMut};

pub struct Part { key: String, pub tree: Value }

/// `FpResult<f32>`, when `FpResult` is taken for other types: a type of its own.
pub struct Special { name: String, of: String, args: Vec<Type>, item: Item }

/// A trait's member as it is for one type, and what the names of types in it stand for.
struct Given { member: TraitItem, names: HashMap<String, Type>, asks: Option<Type> }

thread_local! { static ROUNDS: std::cell::Cell<u32> = const { std::cell::Cell::new(0) }; }

/// Before every function, as one that failed may have left this as it was.
pub fn start() { ROUNDS.set(0) }

/// Puts plain names where a type or a path goes through others: `<f32 as Float>::Int` is `u32`.
struct Direct<'a, 'b>(&'a Walk<'b>);

impl VisitMut for Direct<'_, '_> {
    fn visit_path_mut(&mut self, p: &mut Path0) {
        visit_mut::visit_path_mut(self, p);
        if let Some(name) = p.segments.first().and_then(|s| self.0.special(s)) {
            let first = &mut p.segments[0];
            (first.ident, first.arguments) = (Ident::new(&name, first.ident.span()), PathArguments::None);
        }
    }
    fn visit_type_mut(&mut self, t: &mut Type) {
        visit_mut::visit_type_mut(self, t);
        let new = match t {
            Type::Path(TypePath { qself: Some(q), path }) if !path.segments.is_empty() => self.0.associated(&q.ty, &path.segments.last().unwrap().ident.to_string()),
            Type::Path(TypePath { qself: None, path }) if path.segments.len() == 2 && path.segments[0].arguments.is_none() => {
                let of = &path.segments[0].ident;
                self.0.associated(&parse_quote!(#of), &path.segments[1].ident.to_string())
            }
            Type::Path(TypePath { qself: None, path }) if path.segments.len() == 1 => self.0.alias(&path.segments[0]),
            _ => None,
        };
        // One that stands for itself, such as `type Subpixel = P::Subpixel`, stays as it is.
        let Some(mut new) = new.filter(|_| ROUNDS.get() < 20) else { return };
        ROUNDS.set(ROUNDS.get() + 1);
        self.visit_type_mut(&mut new);
        ROUNDS.set(ROUNDS.get() - 1);
        *t = new;
    }
    fn visit_macro_mut(&mut self, m: &mut Macro) {
        let all = &m.tokens;
        if let Ok(mut all) = m.parse_body_with(punctuated::Punctuated::<Expr, Token![,]>::parse_terminated) {
            all.iter_mut().for_each(|e| self.visit_expr_mut(e));
            m.tokens = all.to_token_stream();
        } else if let Ok(Expr::Repeat(mut r)) = parse2::<Expr>(quote::quote!([#all])) {
            self.visit_expr_repeat_mut(&mut r);
            let (e, n) = (&r.expr, &r.len);
            m.tokens = quote::quote!(#e; #n);
        }
    }
    fn visit_expr_path_mut(&mut self, p: &mut ExprPath) {
        visit_mut::visit_expr_path_mut(self, p);
        // The type that the last name belongs to.
        let mut of: Type = match &p.qself {
            Some(q) if p.path.segments.len() <= q.position + 1 => (*q.ty).clone(),
            Some(_) => return,
            None if p.path.segments.len() < 2 => return,
            None => {
                let mut path = p.path.clone();
                path.segments.pop();
                path.segments.pop_punct();
                Type::Path(TypePath { qself: None, path })
            }
        };
        if !matches!(&of, Type::Path(t) if t.path.get_ident().is_some()) { self.visit_type_mut(&mut of) }
        let Type::Path(TypePath { qself: None, path }) = &of else { return };
        let Some(of) = path.get_ident() else { return };
        let last = p.path.segments.last().unwrap();
        if number(&of.to_string()).is_some() || p.qself.is_some() || p.path.segments.len() == 3 && self.0.scope.data.contains_key(&of.to_string()) { *p = parse_quote!(#of::#last) }
    }
}

/// What is the type of `self`, given to something with this type in it. Binds the names that stand for any type.
fn fits(pattern: &Type, t: &Type, any: &HashSet<String>, names: &mut HashMap<String, Type>) -> bool {
    if let Type::Path(p) = pattern { if let Some(i) = p.path.get_ident().map(|i| i.to_string()).filter(|i| any.contains(i)) { return names.entry(i).or_insert(t.clone()) == t } }
    pattern == t
}

/// The same for `Rgb<T>` and the arguments that a form of `Rgb` has. What one says of another is left to the compiler.
fn forms(pattern: &Type, of: &str, args: &[Type], any: &HashSet<String>, names: &mut HashMap<String, Type>) -> bool {
    let Type::Path(p) = pattern else { return false };
    let last = p.path.segments.last().unwrap();
    let PathArguments::AngleBracketed(a) = &last.arguments else { return false };
    let given: Vec<&Type> = a.args.iter().filter_map(|a| if let GenericArgument::Type(t) = a { Some(t) } else { None }).collect();
    last.ident == of && given.len() == args.len() && given.iter().zip(args).all(|(p, t)| p.to_token_stream().to_string().contains("::") || fits(p, t, any, names))
}

/// Reads `let (a, b) = xs.split_at_mut(n);` as `n` alone, with `a[i]` and `b[i]` as the places in `xs` that they are.
struct Halves(usize);

impl VisitMut for Halves {
    /// `Two(ref mut x) => x.reverse()` changes a copy, and puts it back.
    fn visit_expr_match_mut(&mut self, m: &mut ExprMatch) {
        let mut place = &*m.expr;
        while let Expr::Unary(ExprUnary { op: UnOp::Deref(_), expr: e, .. }) | Expr::Field(ExprField { base: e, .. }) | Expr::Paren(ExprParen { expr: e, .. }) = place { place = e }
        if let Some(root) = if let Expr::Path(p) = place { p.path.get_ident().cloned() } else { None } {
            let place = &m.expr;
            for a in &mut m.arms {
                let Pat::TupleStruct(p) = &mut a.pat else { continue };
                if !p.elems.iter().any(|p| matches!(p, Pat::Ident(p) if p.by_ref.is_some() && p.mutability.is_some())) || !p.elems.iter().all(|p| matches!(p, Pat::Wild(_)) || matches!(p, Pat::Ident(p) if p.subpat.is_none())) || a.guard.is_some() { continue }
                struct Leaves(bool);
                impl<'a> Visit<'a> for Leaves {
                    fn visit_expr_return(&mut self, _: &'a ExprReturn) { self.0 = true }
                    fn visit_expr_break(&mut self, _: &'a ExprBreak) { self.0 = true }
                    fn visit_expr_continue(&mut self, _: &'a ExprContinue) { self.0 = true }
                    fn visit_expr_try(&mut self, _: &'a ExprTry) { self.0 = true }
                }
                // What it gives may not lead back to what is changed. Options have another way.
                fn leads(e: &Expr) -> bool {
                    match e {
                        Expr::Path(_) | Expr::Reference(_) | Expr::Field(_) | Expr::Index(_) => true,
                        Expr::MethodCall(m) => m.method.to_string().ends_with("_mut") || leads(&m.receiver) && ["unwrap", "expect", "next"].iter().any(|n| m.method == n),
                        Expr::Block(b) => matches!(b.block.stmts.last(), Some(Stmt::Expr(e, None)) if leads(e) && !given_by_let(&b.block, e)),
                        Expr::Lit(_) | Expr::Binary(_) | Expr::Unary(_) | Expr::Assign(_) | Expr::Macro(_) => false,
                        Expr::Call(c) => matches!(&*c.func, Expr::Path(p) if p.path.segments.last().unwrap().ident.to_string().starts_with(char::is_uppercase)) && c.args.iter().any(leads),
                        _ => true,
                    }
                }
                fn given_by_let(b: &Block, e: &Expr) -> bool {
                    b.stmts.iter().any(|s| matches!(s, Stmt::Local(syn::Local { pat: Pat::Ident(p), init: Some(LocalInit { expr, .. }), .. }) if matches!(e, Expr::Path(e) if e.path.is_ident(&p.ident)) && !leads(expr)))
                }
                if ["Some", "Ok", "Err"].iter().any(|n| p.path.is_ident(n)) || leads(&a.body) { continue }
                let (mut leaves, mut inside) = (Leaves(false), HashSet::new());
                leaves.visit_expr(&a.body);
                crate::link::words(a.body.to_token_stream(), &mut inside);
                if leaves.0 || inside.contains(&root.to_string()) { continue }
                let (mut names, mut lets) = (vec![], Vec::<Stmt>::new());
                for (i, p) in p.elems.iter_mut().enumerate() {
                    if let Pat::Wild(_) = p { let rest = Ident::new(&format!("rest{i}"), Span::call_site()); *p = parse_quote!(#rest) }
                    let Pat::Ident(p) = p else { unreachable!() };
                    let name = p.ident.clone();
                    p.ident = Ident::new(&format!("{name}_there"), name.span());
                    let there = &p.ident;
                    (p.by_ref, p.mutability) = (None, None);
                    lets.push(parse_quote!(let mut #name = #there.clone();));
                    names.push(name);
                }
                let (path, body) = (&p.path, &a.body);
                a.body = parse_quote!({ #(#lets)* let given_back = #body; #place = #path(#(#names),*); given_back });
            }
        }
        visit_mut::visit_expr_match_mut(self, m);
    }
    fn visit_block_mut(&mut self, b: &mut Block) {
        for at in 0..b.stmts.len() {
            // What follows is short enough to stand in both.
            if let Some((names, i)) = either(&b.stmts[at]).filter(|_| (1..4).contains(&(b.stmts.len() - at - 1))) {
                let rest = Block { brace_token: b.brace_token, stmts: b.stmts[at + 1..].to_vec() };
                let with = |all: &[Expr]| { let mut rest = rest.clone(); for (n, e) in names.iter().zip(all) { Element(n, e).visit_block_mut(&mut rest) } rest };
                let (c, x, y) = (&i.0, with(&i.1), with(&i.2));
                b.stmts.truncate(at);
                b.stmts.push(Stmt::Expr(parse_quote!(if #c #x else #y), None));
                return self.visit_block_mut(b);
            }
            let Some((sides, list, n)) = halves(&b.stmts[at]) else { continue };
            self.0 += 1;
            let mid = Ident::new(&format!("split{}", if self.0 == 1 { String::new() } else { self.0.to_string() }), Span::call_site());
            let mut rest: Vec<Stmt> = b.stmts[at + 1..].to_vec();
            let mut side = Side { sides: &sides, list: &list, mid: &mid };
            rest.iter_mut().for_each(|s| side.visit_stmt_mut(s));
            let mut left = HashSet::new();
            rest.iter().for_each(|s| crate::link::words(s.to_token_stream(), &mut left));
            if sides.iter().any(|s| left.contains(&s.to_string())) { continue }
            b.stmts.truncate(at);
            b.stmts.push(parse_quote!(let #mid: usize = #n;));
            b.stmts.push(parse_quote!(assert!(#mid <= #list.len());));
            b.stmts.extend(rest);
            return self.visit_block_mut(b);
        }
        visit_mut::visit_block_mut(self, b);
    }
}

/// `let (a, b) = if c { (&mut x, &mut y) } else { (&mut z, &mut w) };`: the names, `c`, and what they are in both cases.
fn either(s: &Stmt) -> Option<(Vec<Ident>, (Expr, Vec<Expr>, Vec<Expr>))> {
    let Stmt::Local(syn::Local { pat, init: Some(LocalInit { expr, diverge: None, .. }), .. }) = s else { return None };
    let Expr::If(ExprIf { cond, then_branch, else_branch: Some((_, other)), .. }) = &**expr else { return None };
    let Expr::Block(other) = &**other else { return None };
    fn all(b: &Block) -> Option<Vec<Expr>> {
        let [Stmt::Expr(e, None)] = &b.stmts[..] else { return None };
        let each: Vec<&Expr> = if let Expr::Tuple(t) = e { t.elems.iter().collect() } else { vec![e] };
        each.into_iter().map(|e| match e { Expr::Reference(r) if r.mutability.is_some() && matches!(&*r.expr, Expr::Path(_)) => Some((*r.expr).clone()), _ => None }).collect()
    }
    let name = |p: &Pat| if let Pat::Ident(p) = p { Some(p.ident.clone()) } else { None };
    let names: Vec<Ident> = if let Pat::Tuple(t) = pat { t.elems.iter().map(name).collect::<Option<_>>()? } else { vec![name(pat)?] };
    let (x, y) = (all(then_branch)?, all(&other.block)?);
    (names.len() == x.len() && x.len() == y.len()).then(|| (names, ((**cond).clone(), x, y)))
}

fn halves(s: &Stmt) -> Option<([Ident; 2], Expr, Expr)> {
    let Stmt::Local(syn::Local { pat: Pat::Tuple(t), init: Some(LocalInit { expr, diverge: None, .. }), .. }) = s else { return None };
    let Expr::MethodCall(m) = &**expr else { return None };
    let (Some(Pat::Ident(a)), Some(Pat::Ident(b)), 2) = (t.elems.first(), t.elems.last(), t.elems.len()) else { return None };
    let mut place = &*m.receiver;
    while let Expr::Field(f) = place { place = &f.base }
    (m.method == "split_at_mut" && m.args.len() == 1 && matches!(place, Expr::Path(_))).then(|| ([a.ident.clone(), b.ident.clone()], (*m.receiver).clone(), m.args[0].clone()))
}

struct Side<'a> { sides: &'a [Ident; 2], list: &'a Expr, mid: &'a Ident }

impl VisitMut for Side<'_> {
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        visit_mut::visit_expr_mut(self, e);
        let (list, mid) = (self.list, self.mid);
        let which = |e: &Expr| if let Expr::Path(p) = e { self.sides.iter().position(|s| p.path.is_ident(s)) } else { None };
        match e {
            Expr::Index(x) if !matches!(&*x.index, Expr::Range(_)) => if let Some(side) = which(&x.expr) {
                let i = &x.index;
                *e = if side == 0 { parse_quote!(#list[p2b_below(#i, #mid)]) } else { parse_quote!(#list[#mid + (#i)]) };
            },
            Expr::MethodCall(m) if m.method == "len" => if let Some(side) = which(&m.receiver) { *e = if side == 0 { parse_quote!(#mid) } else { parse_quote!((#list.len() - #mid)) } },
            _ => {}
        }
    }
}

fn params(g: &Generics) -> Vec<String> { g.params.iter().filter_map(|p| if let GenericParam::Type(t) = p { Some(t.ident.to_string()) } else { None }).collect() }

/// Puts the form of a generic type where a value of it is written with only its name.
struct Literal(String, String);

impl VisitMut for Literal {
    fn visit_expr_struct_mut(&mut self, s: &mut ExprStruct) {
        if s.path.get_ident().is_some_and(|i| *i == self.0) { s.path = Ident::new(&self.1, Span::call_site()).into() }
        visit_mut::visit_expr_struct_mut(self, s);
    }
    fn visit_expr_call_mut(&mut self, c: &mut ExprCall) {
        if let Expr::Path(p) = &mut *c.func { if p.path.get_ident().is_some_and(|i| *i == self.0) { p.path = Ident::new(&self.1, Span::call_site()).into() } }
        visit_mut::visit_expr_call_mut(self, c);
    }
}

/// Whether a function has a type parameter that neither its arguments nor what it gives show.
pub fn is_hidden(f: &ItemFn) -> bool {
    let mut names = HashSet::new();
    f.sig.inputs.iter().for_each(|a| link::words(a.to_token_stream(), &mut names));
    link::words(f.sig.output.to_token_stream(), &mut names);
    params(&f.sig.generics).iter().any(|n| !names.contains(n))
}

/// `T` in `Option<T>` and `Result<T, E>`.
fn ok_or_some(t: &Type) -> &Type { if type_name(t) == "Option" { arguments(t).first().copied().unwrap_or(t) } else { ok_type(t).unwrap_or(t) } }

fn member(i: &TraitItem) -> Option<String> {
    Some(match i { TraitItem::Fn(f) => &f.sig.ident, TraitItem::Const(c) => &c.ident, TraitItem::Type(t) => &t.ident, _ => return None }.to_string())
}

impl<'b> Walk<'b> {
    /// What a derived order looks at, from the first to the last.
    fn order_keys(&mut self, x: Node, lists: bool, out: &mut Vec<Node>) -> Out<()> {
        fn still(n: &Node) -> bool { matches!(n.k, "name" | "int") || (matches!(n.k, "field" | "index" | "unbox") && n.a.iter().all(still)) }
        match self.see(&x.t) {
            Record(of) => {
                // An order that is written by hand would be a function of its own.
                if !still(&x) || self.scope.functions.contains(&format!("{of}_cmp")) || self.item(&of).is_none_or(|i| !derives(&i, "PartialOrd")) { return no("an order of this type") }
                for (name, t) in self.fields(&of) { let t = self.ty(&t)?; self.order_keys(node("field", name, t, vec![x.clone()]), lists, out)? }
            }
            Bool | Char | Str => out.push(x),
            t if is_whole(&t) => out.push(x),
            List(t) if lists && is_whole(&self.see(&t)) => out.push(x),
            _ => return no("an order of this type"),
        }
        Ok(())
    }

    /// `lists`: whether those can be in it, which only `cmp` has a way for.
    pub fn ordered(&mut self, x: Node, lists: bool) -> Out<Node> {
        let mut all = vec![];
        self.order_keys(x, lists, &mut all)?;
        Ok(match all.len() { 0 => return no("an order of this type"), 1 => all.remove(0), _ => node("tuple", "", Tuple(all.iter().map(|x| x.t.clone()).collect()), all) })
    }

    /// `x.cmp(y)`.
    pub fn compared(&mut self, x: Node, y: Node) -> Out<Node> {
        // One after the other, also those that are records themselves.
        let own = |w: &Self, t: &Ty| matches!(w.see(t), Record(of) if !w.scope.functions.contains(&format!("{of}_cmp")));
        let (mut x, mut y) = (x, y);
        if x.k == "tuple" && y.k == "tuple" && x.a.iter().any(|x| own(self, &x.t)) {
            for n in [&mut x, &mut y] {
                for i in 0..n.a.len() { if own(self, &n.a[i].t) { n.a[i] = self.ordered(n.a[i].clone(), true)? } }
                n.t = Tuple(n.a.iter().map(|x| x.t.clone()).collect());
            }
        }
        let (x, y) = if matches!(self.see(&x.t), Record(of) if !self.scope.functions.contains(&format!("{of}_cmp"))) { (self.ordered(x, true)?, self.ordered(y, true)?) } else { (x, y) };
        Ok(node("method", "cmp", Order, vec![x, y]))
    }

    /// `size_of::<T>()`.
    pub fn bytes_of(&self, f: &Expr) -> Option<Node> {
        let Expr::Path(p) = f else { return None };
        let PathArguments::AngleBracketed(a) = &p.path.segments.last().filter(|s| s.ident == "size_of")?.arguments else { return None };
        let GenericArgument::Type(t) = a.args.first()? else { return None };
        Some(node("int", self.layout(t, 0)?.0.to_string(), size(), vec![]))
    }

    /// The size of a type, what it is aligned to, and how many values around it an Option can use, up to a hundred; on 64 bits, for the types where the compiler has no choice.
    fn layout(&self, t: &Type, depth: usize) -> Option<(u64, u64, u64)> {
        if depth > 20 { return None }
        let deeper = |t: &Type| self.layout(t, depth + 1);
        let round = |n: u64, to: u64| n.div_ceil(to) * to;
        // Fields go from the largest alignment to the smallest, which leaves room only at the end.
        let together = |all: Vec<(u64, u64, u64)>| { let to = all.iter().map(|x| x.1).max().unwrap_or(1); (round(all.iter().map(|x| x.0).sum(), to), to, all.iter().map(|x| x.2).max().unwrap_or(0)) };
        let unsized_ = |t: &Type| match t { Type::Slice(_) => Some(true), Type::Path(p) if p.path.is_ident("str") => Some(true), Type::TraitObject(_) => None, _ => Some(false) };
        match t {
            Type::Paren(p) => deeper(&p.elem),
            Type::Group(p) => deeper(&p.elem),
            Type::Tuple(t) => Some(together(t.elems.iter().map(deeper).collect::<Option<_>>()?)),
            Type::Array(a) => { let (n, x) = (self.scope.size(&a.len)?, deeper(&a.elem)?); Some((n * x.0, x.1, if n > 0 { x.2 } else { 0 })) }
            Type::Reference(r) => Some((if unsized_(&r.elem)? { 16 } else { 8 }, 8, 1)),
            Type::Path(p) if p.qself.is_none() => {
                let last = p.path.segments.last()?;
                let name = last.ident.to_string();
                let first = match &last.arguments { PathArguments::AngleBracketed(a) => a.args.iter().find_map(|a| if let GenericArgument::Type(t) = a { Some(t) } else { None }), _ => None };
                match self.item(&name) {
                    Some(Item::Type(t)) if t.generics.params.is_empty() => return deeper(&t.ty),
                    Some(Item::Struct(s)) if s.generics.params.iter().all(|g| matches!(g, GenericParam::Lifetime(_))) => {
                        if s.attrs.iter().any(|a| a.path().is_ident("repr") && !a.meta.to_token_stream().to_string().contains("transparent")) { return None }
                        return Some(together(s.fields.iter().map(|f| deeper(&f.ty)).collect::<Option<_>>()?));
                    }
                    Some(Item::Enum(e)) if (2..=150).contains(&e.variants.len()) && e.variants.iter().all(|v| v.fields.is_empty() && v.discriminant.is_none()) && !e.attrs.iter().any(|a| a.path().is_ident("repr")) => return Some((1, 1, 100)),
                    Some(_) => return None,
                    None => {}
                }
                if self.scope.types.contains(&name) { return None }
                Some(match (name.as_str(), first) {
                    ("bool", _) => (1, 1, 100),
                    ("char", _) => (4, 4, 100),
                    ("PhantomData", _) => (0, 1, 0),
                    ("Vec" | "String", _) => (24, 8, 100),
                    ("Box" | "Rc" | "Arc", Some(t)) => (if unsized_(t)? { 16 } else { 8 }, 8, 1),
                    ("Option", Some(t)) => { let x = deeper(t)?; if x.2 > 0 { (x.0, x.1, x.2 - 1) } else { (round(x.0 + x.1, x.1), x.1, 100) } }
                    (n, _) => { let n = width(n)?; (n, n, 0) }
                })
            }
            _ => None,
        }
    }

    pub fn item(&self, name: &str) -> Option<Item> {
        self.scope.data.get(name).cloned().or_else(|| self.special.borrow().iter().find(|s| s.name == name).map(|s| s.item.clone()))
    }

    /// The function that a method of a type is: its own, or that of the generic type that it comes from.
    pub fn own_name(&self, of: &str, name: &str) -> String {
        let own = format!("{of}_{name}");
        if self.scope.functions.contains(&own) { own } else { format!("{}_{name}", self.base(of)) }
    }

    /// The generic type that `name` comes from.
    pub fn base(&self, name: &str) -> String {
        if let Some(m) = self.made.get(name) { return m.of.clone() }
        self.special.borrow().iter().find(|s| s.name == name).map_or(name.to_string(), |s| s.of.clone())
    }

    /// The name of `FpResult<f32>`.
    fn special(&self, s: &PathSegment) -> Option<String> {
        let (of, PathArguments::AngleBracketed(a)) = (s.ident.to_string(), &s.arguments) else { return None };
        let args: Vec<Type> = a.args.iter().filter_map(|a| if let GenericArgument::Type(t) = a { Some(t.clone()) } else { None }).collect();
        if let Some((name, _)) = self.made.iter().find(|(_, m)| m.of == of && m.args == args) { return Some(name.clone()) }
        let made = self.made.get(&of)?;
        let plain = |t: &Type| matches!(t, Type::Path(p) if p.path.get_ident().is_some_and(|i| number(&i.to_string()).is_some()));
        let Item::Struct(mut item) = made.item.clone() else { return None };
        if args.len() != made.args.len() || !args.iter().all(plain) { return None }
        let known = self.special.borrow().iter().find(|s| s.of == of && s.args == args).map(|s| s.name.clone());
        if known.is_some() { return known }
        let own: String = [&self.root, &of].into_iter().map(|n| n.as_str()).chain(args.iter().map(|_| "")).flat_map(|n| n.split('_')).map(|n| n[..n.len().min(1)].to_uppercase() + n.get(1..).unwrap_or("")).collect();
        let name = own + &args.iter().map(|t| type_name(t).to_uppercase()).collect::<String>();
        let names = params(&item.generics).into_iter().zip(args.iter().cloned()).collect();
        item.generics = Generics::default();
        Named(&names).visit_item_struct_mut(&mut item);
        self.special.borrow_mut().push(Special { name: name.clone(), of, args, item: Item::Struct(item) });
        Some(name)
    }

    /// The types that the parts have, for the port.
    pub fn types(&mut self) -> Out<Vec<Value>> {
        let names: Vec<String> = self.special.borrow().iter().map(|s| s.name.clone()).collect();
        let mut out = vec![];
        for name in names {
            let mut fields = vec![];
            for (n, t) in self.fields(&name) { let t = self.ty(&t)?; fields.push(json!({"name": n, "kind": self.text(&t)?})) }
            out.push(json!({"name": name, "params": fields, "changes": [], "body": {"k": "type", "v": "", "t": "", "a": []}}));
        }
        Ok(out)
    }

    /// The type of a value as it is written, when a part can be made for it.
    pub fn written(&self, t: &Ty) -> Option<Type> {
        let name = match self.see(t) {
            Num(n) => n.to_string(), Bool => "bool".into(), Char => "char".into(), Str => "String".into(),
            Record(n) | Union(n) | Choice(n) => n,
            List(x) => { let x = self.written(&x)?; return Some(parse_quote!(Vec<#x>)) }
            _ => return None,
        };
        parse_str(&name).ok()
    }

    /// Everything called `name` that the project's traits give type `t`.
    fn given(&self, t: &Type, name: &str) -> Vec<Given> {
        let mut out = vec![];
        // For another form of a generic type, what is written for all of them.
        let form = if let Type::Path(p) = t { p.path.get_ident().and_then(|i| self.made.get_key_value(&i.to_string())).filter(|(n, m)| **n != m.of) } else { None };
        let all = form.and_then(|(_, m)| self.made.get(&m.of)).into_iter().flat_map(|m| &m.impls);
        for i in self.file.items.iter().filter_map(|i| if let Item::Impl(i) = i { Some(i) } else { None }).chain(all) {
            let ItemImpl { trait_: Some((_, path, _)), self_ty, items, generics, .. } = i else { continue };
            let last = path.segments.last().unwrap();
            let Some(of) = self.file.items.iter().find_map(|i| if let Item::Trait(x) = i { (x.ident == last.ident).then_some(x) } else { None }) else { continue };
            let mut names = HashMap::new();
            let any: HashSet<String> = params(generics).into_iter().collect();
            let of_form = form.is_some_and(|(_, m)| forms(self_ty, &m.of, &m.args, &any, &mut names));
            if !of_form && !fits(self_ty, t, &any, &mut names) { continue }
            let own = items.iter().find_map(|x| match x {
                ImplItem::Fn(f) if f.sig.ident == name => Some(TraitItem::Fn(TraitItemFn { attrs: vec![], sig: f.sig.clone(), default: Some(f.block.clone()), semi_token: None })),
                ImplItem::Const(c) if c.ident == name => { let (n, t, e) = (&c.ident, &c.ty, &c.expr); Some(parse_quote!(const #n: #t = #e;)) }
                ImplItem::Type(x) if x.ident == name => { let (n, t) = (&x.ident, &x.ty); Some(parse_quote!(type #n = #t;)) }
                _ => None,
            });
            let Some(member) = own.or_else(|| of.items.iter().find(|x| member(x).as_deref() == Some(name)).cloned()) else { continue };
            let args: Vec<Type> = match &last.arguments { PathArguments::AngleBracketed(a) => a.args.iter().filter_map(|a| if let GenericArgument::Type(t) = a { Some(t.clone()) } else { None }).collect(), _ => vec![] };
            for (n, t) in params(&of.generics).into_iter().zip(&args) { names.entry(n).or_insert(t.clone()); }
            names.insert("Self".into(), t.clone());
            out.push(Given { member, names, asks: args.first().cloned() });
        }
        out
    }

    fn associated(&self, t: &Type, name: &str) -> Option<Type> {
        self.given(t, name).into_iter().find_map(|g| match g.member { TraitItem::Type(x) => x.default.map(|(_, mut t)| { Named(&g.names).visit_type_mut(&mut t); t }), _ => None })
    }

    /// `Bits<f32>`, for `type Bits<F> = <F as Float>::Int`.
    fn alias(&self, s: &PathSegment) -> Option<Type> {
        let PathArguments::AngleBracketed(a) = &s.arguments else { return None };
        let x = self.file.items.iter().find_map(|i| if let Item::Type(x) = i { (x.ident == s.ident).then_some(x) } else { None })?;
        let args = a.args.iter().filter_map(|a| if let GenericArgument::Type(t) = a { Some(t.clone()) } else { None });
        let mut t = (*x.ty).clone();
        Named(&params(&x.generics).into_iter().zip(args).collect()).visit_type_mut(&mut t);
        Some(t)
    }

    pub fn direct(&self, f: &mut ItemFn) {
        Halves(0).visit_item_fn_mut(f);
        if self.file.items.iter().any(|i| matches!(i, Item::Trait(_))) { Direct(self).visit_item_fn_mut(f) }
    }

    /// A constant that a trait gives a number.
    pub fn given_constant(&mut self, of: &str, name: &str) -> Out<Option<Node>> {
        let own = format!("{of}_{name}");
        if let Some((_, l, _)) = self.constants.iter().find(|(n, _, _)| *n == own) { return Ok(Some(node("name", l.name.clone(), l.t.clone(), vec![]))) }
        let Ok(t) = parse_str::<Type>(of) else { return Ok(None) };
        let Some((names, c)) = self.given(&t, name).into_iter().find_map(|g| if let TraitItem::Const(c) = g.member { Some((g.names, c)) } else { None }) else { return Ok(None) };
        let (Some((_, mut e)), mut t) = (c.default, c.ty) else { return Ok(None) };
        Named(&names).visit_type_mut(&mut t);
        Named(&names).visit_expr_mut(&mut e);
        Direct(self).visit_type_mut(&mut t);
        Direct(self).visit_expr_mut(&mut e);
        self.define(&own, &t, &e).map(Some)
    }

    /// A call to a function that a trait gives type `on`, whose first argument may be there already.
    pub fn given_function(&mut self, on: &Ty, name: &str, asks: Option<Type>, first: Option<Node>, args: &[&Expr]) -> Out<Option<Node>> {
        let Some(t) = self.written(on) else { return Ok(None) };
        let all: Vec<(Given, ItemFn)> = self.given(&t, name).into_iter().filter(|g| asks.is_none() || g.asks == asks).filter_map(|g| {
            let TraitItem::Fn(TraitItemFn { sig, default: Some(b), .. }) = g.member.clone() else { return None };
            Some((g, ItemFn { attrs: vec![], vis: Visibility::Inherited, sig, block: Box::new(b) }))
        }).collect();
        if all.is_empty() { return Ok(None) }
        let mut a: Vec<Node> = first.into_iter().collect();
        for e in args { a.push(self.expr(e)?) }
        if all.len() == 1 {
            let (g, f) = all.into_iter().next().unwrap();
            return self.part_for(&t, name, g.names, f, a).map(Some);
        }
        // `x.cast()` is told by what it gives, which may only be known later.
        let gives = self.var(Hint::Any);
        self.later.push((t, name.into(), gives.clone(), a.iter().map(|x| x.t.clone()).collect()));
        Ok(Some(node("later", (self.later.len() - 1).to_string(), gives, a)))
    }

    /// The part for one that had to wait.
    fn settled(&mut self, i: usize) -> Out<String> {
        let (t, name, gives, takes) = self.later[i].clone();
        let want = self.written(&gives).ok_or(format!("{name}() to a type that isn't clear"))?;
        let g = self.given(&t, &name).into_iter().find(|g| g.asks.as_ref() == Some(&want)).ok_or(format!("{name}() to this type"))?;
        let TraitItem::Fn(TraitItemFn { sig, default: Some(b), .. }) = g.member else { return no(format!("{name}()")) };
        let f = ItemFn { attrs: vec![], vis: Visibility::Inherited, sig, block: Box::new(b) };
        let n = self.part_for(&t, &format!("{name}_{}", type_name(&want)), g.names, f, takes.into_iter().map(|t| node("name", "", t, vec![])).collect())?;
        self.same(&n.t, &gives)?;
        Ok(n.v)
    }

    pub fn settle_later(&mut self, b: &mut Node) -> Out<()> {
        for x in &mut b.a { self.settle_later(x)? }
        // `let status;`, which something sets before it is read.
        if b.k == "let" && b.a.len() > 1 && b.a[1].k == "none" { if let Record(_) = self.see(&b.a[0].t) { b.a[1] = self.blank(&b.a[0].t.clone())? } }
        if b.k == "later" { b.v = self.settled(b.v.parse().unwrap())?; b.k = "own" }
        Ok(())
    }

    fn blank(&mut self, t: &Ty) -> Out<Node> {
        let Record(of) = self.see(t) else { return Ok(node("empty", "", t.clone(), vec![])) };
        let mut a = vec![];
        for (name, t) in self.fields(&of) { let t = self.ty(&t)?; a.push(node("with", name, Unit, vec![self.blank(&t)?])) }
        Ok(node("record", "", Record(of), a))
    }

    pub fn part_for(&mut self, t: &Type, name: &str, names: HashMap<String, Type>, f: ItemFn, a: Vec<Node>) -> Out<Node> {
        let of: String = t.to_token_stream().to_string().chars().filter(|c| c.is_alphanumeric() || *c == '_').collect();
        let mut f = f;
        if let Some(FnArg::Receiver(r)) = f.sig.inputs.first() {
            let changes = r.reference.is_some() && r.mutability.is_some();
            if changes && a.first().is_none_or(|x| x.k != "mut") { return no(format!("{name}(), which changes a number")) }
            let m = &r.mutability;
            f.sig.inputs[0] = if changes { parse_quote!(this: &mut #t) } else { parse_quote!(#m this: #t) };
        }
        let f = parse2::<ItemFn>(plainly(f.to_token_stream(), Some(&Ident::new("Self", Span::call_site())), &HashMap::new())).map_err(|_| "this function")?;
        self.part(&format!("{of}_{name}"), f, names, a)
    }

    /// `Buffer::new(w, h)` where another form of `Buffer` is wanted than the one that it is taken for.
    pub fn form_call(&mut self, e: &Expr, t: &Ty) -> Out<Option<Node>> {
        let t = match self.see(t) { Maybe(x) | Outcome(x) => self.see(&x), t => t };
        let (Expr::Call(c), Record(form)) = (e, t) else { return Ok(None) };
        let Expr::Path(p) = &*c.func else { return Ok(None) };
        let Some(m) = self.made.get(&form).filter(|m| m.of != form) else { return Ok(None) };
        if p.path.segments.len() != 2 || p.path.segments[0].ident != m.of { return Ok(None) }
        let name = format!("{}_{}", m.of, p.path.segments[1].ident);
        let Some(f) = self.generic.get(&name) else { return Ok(None) };
        self.generic_call(&name, f, &c.args.iter().collect::<Vec<_>>(), Some(&form)).map(Some)
    }

    /// `TimeZone::from_offset(&x)`, which only what it has to give tells the type of, as `Utc::from_offset(&x)`.
    pub fn wanted_call(&self, e: &Expr, t: &Type) -> Option<Expr> {
        let (Expr::Call(c), Type::Path(t)) = (e, t) else { return None };
        let (Expr::Path(p), Some(t)) = (&*c.func, t.path.get_ident()) else { return None };
        if p.qself.is_some() || p.path.segments.len() != 2 || p.path.segments[0].arguments != PathArguments::None { return None }
        let (of, name) = (&p.path.segments[0].ident, &p.path.segments[1].ident);
        let own = |s: &Signature| s.receiver().is_none() && matches!(&s.output, ReturnType::Type(_, t) if matches!(&**t, Type::Path(p) if p.path.is_ident("Self")));
        let is = self.file.items.iter().any(|i| matches!(i, Item::Trait(x) if x.ident == *of && x.items.iter().any(|m| matches!(m, TraitItem::Fn(f) if f.sig.ident == *name && own(&f.sig)))));
        let args = &c.args;
        is.then(|| parse_quote!(#t::#name(#args)))
    }

    /// `Found::One(x)` as `FoundMoment::One(x)`, where that is what is taken apart.
    pub fn of_form(&self, p: &Pat, t: &Ty) -> Option<Pat> {
        let Union(form) = self.see(t) else { return None };
        let of = self.made.get(&form).map(|m| &m.of).filter(|of| **of != form)?;
        let mut new = p.clone();
        let path = match &mut new { Pat::TupleStruct(p) => &mut p.path, Pat::Struct(p) => &mut p.path, Pat::Path(p) => &mut p.path, _ => return None };
        if path.segments.len() != 2 || path.segments[0].ident != *of { return None }
        path.segments[0] = PathSegment::from(Ident::new(&form, Span::call_site()));
        Some(new)
    }

    /// Writes what `e` gives with the type that it has to be: `Found::One(x)` of a `Found<Moment>` is `FoundMoment::One(x)`.
    pub fn as_wanted(&self, e: &mut Expr, t: &Type) {
        if let Some(new) = self.wanted_call(e, t) { *e = new; return }
        let form = |p: &mut syn::Path| {
            let Type::Path(t) = t else { return };
            let Some((name, m)) = t.path.get_ident().and_then(|i| self.made.get_key_value(&i.to_string())) else { return };
            if m.of != *name && p.segments.len() == 2 && p.segments[0].ident == m.of && matches!(m.item, Item::Enum(_)) { p.segments[0] = PathSegment::from(Ident::new(name, Span::call_site())) }
        };
        match e {
            Expr::Paren(p) => self.as_wanted(&mut p.expr, t),
            Expr::Group(g) => self.as_wanted(&mut g.expr, t),
            Expr::Block(b) => self.last_as_wanted(&mut b.block, t),
            Expr::If(i) => { self.last_as_wanted(&mut i.then_branch, t); if let Some((_, e)) = &mut i.else_branch { self.as_wanted(e, t) } }
            Expr::Match(m) => m.arms.iter_mut().for_each(|a| self.as_wanted(&mut a.body, t)),
            Expr::Path(p) if p.qself.is_none() => form(&mut p.path),
            Expr::Struct(s) => form(&mut s.path),
            Expr::Call(c) => {
                let Expr::Path(p) = &mut *c.func else { return };
                if (p.path.is_ident("Some") && type_name(t) == "Option" || p.path.is_ident("Ok") && ok_type(t).is_some()) && c.args.len() == 1 { self.as_wanted(&mut c.args[0], ok_or_some(t)) }
                else if p.qself.is_none() { form(&mut p.path) }
            }
            // Its type is told where it is walked.
            Expr::MethodCall(_) if self.is_form(t) => *e = parse_quote!({ let given_here: #t = #e; given_here }),
            _ => {}
        }
    }

    /// The function behind `+` for `t` that isn't there under its own name, as another one is: with `by` on the right, or any.
    pub fn operator(&self, t: &Type, verb: &str, by: Option<&Type>) -> Option<ItemFn> {
        self.file.items.iter().find_map(|i| {
            let Item::Impl(ItemImpl { trait_: Some((_, path, _)), self_ty, items, generics, .. }) = i else { return None };
            let last = path.segments.last()?;
            if last.ident.to_string().to_lowercase() != verb || **self_ty != *t || !generics.params.is_empty() { return None }
            let PathArguments::AngleBracketed(a) = &last.arguments else { return None };
            if by.is_some_and(|by| !matches!(a.args.first(), Some(GenericArgument::Type(x)) if x == by)) { return None }
            let ty = items.iter().find_map(|x| if let ImplItem::Type(t) = x { Some(t.ty.clone()) } else { None })?;
            let f = items.iter().find_map(|x| if let ImplItem::Fn(f) = x { Some(f) } else { None })?;
            let mut f = ItemFn { attrs: vec![], vis: Visibility::Inherited, sig: f.sig.clone(), block: Box::new(f.block.clone()) };
            Named(&HashMap::from([("Self::Output".to_string(), ty)])).visit_item_fn_mut(&mut f);
            Some(f)
        })
    }

    /// Whether a type of the project has `_` for one of its parameters.
    pub fn is_open(&self, t: &Type) -> bool {
        match t {
            Type::Reference(r) => self.is_open(&r.elem),
            // `Z::Shift`, when nothing says yet what `Z` is.
            Type::Path(TypePath { qself: Some(q), .. }) if matches!(&*q.ty, Type::Infer(_)) => true,
            t => self.made.contains_key(&type_name(t)) && arguments(t).iter().any(|a| matches!(a, Type::Infer(_))),
        }
    }

    /// Whether it is an enum with parameters under the name for some of them.
    pub fn is_form(&self, t: &Type) -> bool { self.made.get(&type_name(t)).is_some_and(|m| m.of != type_name(t) && matches!(m.item, Item::Enum(_))) }

    pub fn last_as_wanted(&self, b: &mut Block, t: &Type) {
        struct Returns<'a, 'b>(&'a Walk<'b>, &'a Type);
        impl VisitMut for Returns<'_, '_> {
            fn visit_expr_return_mut(&mut self, r: &mut ExprReturn) { visit_mut::visit_expr_return_mut(self, r); if let Some(e) = &mut r.expr { self.0.as_wanted(e, self.1) } }
            // What a closure returns is its own.
            fn visit_expr_closure_mut(&mut self, _: &mut ExprClosure) {}
            fn visit_item_mut(&mut self, _: &mut Item) {}
        }
        Returns(self, t).visit_block_mut(b);
        if let Some(Stmt::Expr(e, None)) = b.stmts.last_mut() { self.as_wanted(e, t) }
    }

    /// A function of a generic type for one of its forms, whose arguments are those of the type by their names.
    pub fn for_form(&mut self, form: &str, name: &str, f: &ItemFn, args: &[&Expr]) -> Out<Node> {
        let other = || format!("a call to {name} for another form of its type");
        let of = self.base(form);
        let given = self.special.borrow().iter().find(|s| s.name == form).map(|s| s.args.clone()).or_else(|| self.made.get(form).map(|m| m.args.clone())).ok_or_else(other)?;
        let own = match self.made.get(&of).map(|m| &m.item) { Some(Item::Struct(s)) => params(&s.generics), Some(Item::Enum(e)) => params(&e.generics), _ => vec![] };
        if own.len() != given.len() || own.is_empty() || !params(&f.sig.generics).iter().all(|n| own.contains(n)) { return Err(other()) }
        let mut a = vec![];
        for e in args { a.push(self.expr(e)?) }
        self.part(name, f.clone(), own.into_iter().zip(given).collect(), a)
    }

    /// A call to a generic function, with the types that its arguments have.
    /// `gives`: what it has to give, when that is known.
    pub fn generic_call(&mut self, name: &str, f: &ItemFn, args: &[&Expr], gives: Option<&str>) -> Out<Node> {
        let mut a = vec![];
        for (i, e) in args.iter().enumerate() {
            let changes = matches!(f.sig.inputs.get(i), Some(FnArg::Typed(p)) if matches!(&*p.ty, Type::Reference(r) if r.mutability.is_some()));
            if !changes { a.push(self.expr(e)?); continue }
            let to = self.target(match e { Expr::Reference(r) => &r.expr, e => e })?;
            a.push(node("mut", "", to.t.clone(), vec![to]));
        }
        let mut names = HashMap::new();
        if let (Some(m), ReturnType::Type(_, t)) = (gives.and_then(|g| self.made.get(g)), &f.sig.output) {
            forms(ok_or_some(t), &m.of, &m.args, &params(&f.sig.generics).into_iter().collect(), &mut names);
        }
        self.part(name, f.clone(), names, a)
    }

    /// `Buffer { .. }` without its arguments is what the function gives.
    pub fn form_given(&self, f: &mut ItemFn, output: Option<&Type>) {
        let Some(t) = output.cloned().or(match &f.sig.output { ReturnType::Type(_, t) => Some((**t).clone()), _ => None }) else { return };
        self.last_as_wanted(&mut f.block, &t);
        let form = type_name(ok_or_some(&t));
        let of = self.base(&form);
        if of != form { Literal(of, form).visit_item_fn_mut(f) }
    }

    fn part(&mut self, name: &str, mut f: ItemFn, mut names: HashMap<String, Type>, a: Vec<Node>) -> Out<Node> {
        if f.sig.inputs.len() != a.len() { return no(format!("{name}() with other arguments")) }
        for (p, x) in f.sig.inputs.iter().zip(&a) {
            let FnArg::Typed(p) = p else { return no("a method") };
            if x.k != "mut" && matches!(&*p.ty, Type::Reference(r) if r.mutability.is_some()) { return no(format!("a call to {name}, which changes what it is handed, for other types")) }
            let t = match &*p.ty { Type::Reference(r) => &*r.elem, t => t };
            let Type::Path(t) = t else { continue };
            // `FpResult<T>`, which something made for `FpResult<f32>` is handed to.
            if let (Record(have) | Union(have), PathArguments::AngleBracketed(a)) = (self.see(&x.t), &t.path.segments.last().unwrap().arguments) {
                let given = self.special.borrow().iter().find(|s| s.name == have).map(|s| s.args.clone()).or_else(|| self.made.get(&have).map(|m| m.args.clone()));
                for (n, t) in a.args.iter().filter(|a| !matches!(a, GenericArgument::Lifetime(_))).zip(given.into_iter().flatten()) { names.entry(n.to_token_stream().to_string()).or_insert(t); }
            }
            let Some(i) = t.path.get_ident().map(|i| i.to_string()) else { continue };
            let open = params(&f.sig.generics).contains(&i) || !names.contains_key(&i) && i.len() == 1;
            if !open || names.contains_key(&i) { continue }
            // A number without a type is one of these.
            if let Var(k) = self.see(&x.t) { match self.vars[k].1 { Hint::Real => self.same(&x.t, &Num("f64"))?, Hint::Whole => self.same(&x.t, &Num("i32"))?, _ => {} } }
            names.insert(i, self.written(&x.t).ok_or(format!("a call to {name} with a type that isn't clear"))?);
        }
        let mut key = name.to_string();
        for n in params(&f.sig.generics) { if !names.contains_key(&n) { return no(format!("a call to {name}, which is generic")) } }
        // Everything that it depends on is in its name.
        let mut by: Vec<&String> = names.keys().filter(|n| *n != "Self").collect();
        by.sort();
        for n in by { key += &format!("_{}", names[n].to_token_stream()) }
        let key: String = key.chars().filter(|c| c.is_alphanumeric() || *c == '_').collect();
        f.sig.generics = Generics::default();
        Named(&names).visit_item_fn_mut(&mut f);
        self.direct(&mut f);
        f.sig.ident = Ident::new(&key, Span::call_site());
        self.form_given(&mut f, None);
        let mut takes = vec![];
        let mut handed = vec![];
        for (p, x) in f.sig.inputs.iter_mut().zip(&a) {
            if let (FnArg::Typed(p), "mut") = (&mut *p, x.k) {
                let (Pat::Ident(n), Type::Reference(r)) = (&mut *p.pat, &*p.ty) else { return no("a pattern for what is changed") };
                n.mutability = Some(Default::default());
                handed.push(n.ident.to_string().trim_start_matches("r#").to_string());
                *p.ty = (*r.elem).clone();
            }
            let FnArg::Typed(p) = p else { unreachable!() };
            let t = self.ty(&p.ty)?;
            self.same(&x.t, &t)?;
            takes.push(t);
        }
        let gives = match &f.sig.output { ReturnType::Type(_, t) => self.ty(t)?, _ => Unit };
        let own = format!("{}_{key}", self.root);
        if !self.parts.borrow().iter().any(|p| p.key == key) {
            let before = self.parts.borrow().len();
            self.parts.borrow_mut().push(Part { key: key.clone(), tree: Value::Null });
            let mut w = self.another();
            w.handed = handed.clone();
            let tree = w.whole(&f, None);
            // What it needed itself goes with it when it can't be drafted.
            if tree.is_err() || takes.iter().any(|t| self.text(t).is_err()) { self.parts.borrow_mut().truncate(before) }
            let tree = tree?;
            let named: Vec<Value> = f.sig.inputs.iter().zip(&takes).enumerate().map(|(i, (p, t))| {
                let FnArg::Typed(p) = p else { unreachable!() };
                let name = if let Pat::Ident(p) = &*p.pat { p.ident.to_string() } else { format!("arg{i}") };
                Ok(json!({"name": name, "kind": self.text(t)?}))
            }).collect::<Out<_>>()?;
            let tree = json!({"name": own, "params": named, "changes": handed, "body": tree});
            self.parts.borrow_mut().iter_mut().find(|p| p.key == key).unwrap().tree = tree;
        }
        Ok(node("own", format!("+{own}"), gives, a))
    }
}
