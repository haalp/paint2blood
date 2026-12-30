//! Writes out the project's own `macro_rules!` where its functions use them, in the parsed copy only: the original is
//! built with the macros themselves.
use crate::*;
use proc_macro2::{Delimiter, TokenStream, TokenTree};
use syn::visit_mut::{self, VisitMut};

enum Piece {
    Token(TokenTree),
    Group(Delimiter, Vec<Piece>),
    /// `$name:kind`, and just `$name` on the right.
    Name(String, String),
    /// `$(..),*`: what is in it, what stands between, and the `*`, `+` or `?`.
    Many(Vec<Piece>, Vec<TokenTree>, char),
}

#[derive(Clone)]
enum Bound { One(TokenStream), Many(Vec<HashMap<String, Bound>>) }

/// A macro's rules: what each matches and what it stands for.
type Rules = Vec<(Vec<Piece>, Vec<Piece>)>;

fn is(t: Option<&TokenTree>, c: char) -> bool { matches!(t, Some(TokenTree::Punct(p)) if p.as_char() == c) }

fn pieces(all: TokenStream) -> Option<Vec<Piece>> {
    let all: Vec<TokenTree> = all.into_iter().collect();
    let mut out = vec![];
    let mut i = 0;
    while i < all.len() {
        match &all[i] {
            TokenTree::Punct(p) if p.as_char() == '$' => match all.get(i + 1)? {
                TokenTree::Ident(name) if name == "crate" => { out.push(Piece::Token(all[i + 1].clone())); i += 2 }
                TokenTree::Ident(name) => {
                    let kind = match all.get(i + 3) { Some(TokenTree::Ident(kind)) if is(all.get(i + 2), ':') => kind.to_string(), _ => String::new() };
                    i += if kind.is_empty() { 2 } else { 4 };
                    out.push(Piece::Name(name.to_string(), kind));
                }
                TokenTree::Group(g) => {
                    let from = i + 2;
                    i = from;
                    while !(is(all.get(i), '*') || is(all.get(i), '+') || is(all.get(i), '?')) { all.get(i)?; i += 1 }
                    let TokenTree::Punct(how) = &all[i] else { return None };
                    out.push(Piece::Many(pieces(g.stream())?, all[from..i].to_vec(), how.as_char()));
                    i += 1;
                }
                _ => return None,
            },
            TokenTree::Group(g) => { out.push(Piece::Group(g.delimiter(), pieces(g.stream())?)); i += 1 }
            t => { out.push(Piece::Token(t.clone())); i += 1 }
        }
    }
    Some(out)
}

fn rules(m: &ItemMacro) -> Option<Rules> {
    let all: Vec<TokenTree> = m.mac.tokens.clone().into_iter().collect();
    let mut out = vec![];
    let mut i = 0;
    while i < all.len() {
        let (TokenTree::Group(left), TokenTree::Group(right)) = (all.get(i)?, all.get(i + 3)?) else { return None };
        if !is(all.get(i + 1), '=') || !is(all.get(i + 2), '>') { return None }
        // In the pattern `$x:expr` has a kind; on the right a colon after a name is only a colon.
        out.push((pieces(left.stream())?, pieces(right.stream())?));
        i += if is(all.get(i + 4), ';') { 5 } else { 4 };
    }
    Some(out)
}

/// The start of `all` that is one `T`, and how many tokens it has.
fn parsed<T: ToTokens>(all: &[TokenTree], how: impl FnOnce(parse::ParseStream) -> Result<T>) -> Option<(TokenStream, usize)> {
    let whole: TokenStream = all.iter().cloned().collect();
    let read = |p: parse::ParseStream| { let x = how(p)?; Ok((x.to_token_stream(), p.parse::<TokenStream>()?)) };
    let (x, rest) = parse::Parser::parse2(read, whole).ok()?;
    let taken = all.len() - rest.into_iter().count();
    (taken > 0).then_some((x, taken))
}

fn matched(want: &[Piece], all: &[TokenTree], out: &mut HashMap<String, Bound>) -> Option<usize> {
    let mut at = 0;
    for piece in want {
        match piece {
            Piece::Token(t) => {
                if all.get(at)?.to_string() != t.to_string() { return None }
                at += 1;
            }
            Piece::Group(d, inner) => {
                let TokenTree::Group(g) = all.get(at)? else { return None };
                let inside: Vec<TokenTree> = g.stream().into_iter().collect();
                if g.delimiter() != *d || matched(inner, &inside, out)? != inside.len() { return None }
                at += 1;
            }
            Piece::Name(name, kind) => {
                let rest = &all[at..];
                let whole = |x: (TokenStream, usize)| (TokenStream::from(TokenTree::Group(proc_macro2::Group::new(Delimiter::None, x.0))), x.1);
                let (tokens, taken) = match kind.as_str() {
                    "ident" => match rest.first()? { t @ TokenTree::Ident(_) => (t.clone().into(), 1), _ => return None },
                    "tt" => (rest.first()?.clone().into(), 1),
                    "expr" | "expr_2021" => whole(parsed(rest, |p| p.parse::<Expr>())?),
                    "literal" => parsed(rest, |p| p.parse::<ExprLit>())?,
                    "ty" => whole(parsed(rest, |p| p.parse::<Type>())?),
                    "path" => parsed(rest, |p| p.parse::<Path0>())?,
                    "block" => parsed(rest, |p| p.parse::<Block>())?,
                    "meta" => parsed(rest, |p| p.parse::<Meta>())?,
                    "item" => parsed(rest, |p| p.parse::<Item>())?,
                    "vis" => { let vis = parsed(rest, |p| p.parse::<Visibility>()); vis.unwrap_or_default() }
                    "lifetime" => (rest.get(..2)?.iter().cloned().collect(), 2),
                    "pat" | "pat_param" => parsed(rest, Pat::parse_multi)?,
                    _ => return None,
                };
                at += taken;
                out.insert(name.clone(), Bound::One(tokens));
            }
            Piece::Many(inner, between, how) => {
                let mut found = vec![];
                loop {
                    let mut next = at;
                    if !found.is_empty() {
                        let here = all.get(at..at + between.len());
                        if !here.is_some_and(|h| h.iter().zip(between).all(|(a, b)| a.to_string() == b.to_string())) { break }
                        next += between.len();
                    }
                    let mut one = HashMap::new();
                    let Some(n) = matched(inner, &all[next..], &mut one) else { break };
                    if n == 0 { break }
                    at = next + n;
                    found.push(one);
                    if *how == '?' { break }
                }
                if *how == '+' && found.is_empty() { return None }
                let mut names = vec![];
                named(inner, &mut names);
                for n in names { out.insert(n.clone(), Bound::Many(found.iter().filter_map(|f| f.get(&n).map(|b| HashMap::from([(n.clone(), b.clone())]))).collect())); }
            }
        }
    }
    Some(at)
}

fn named(all: &[Piece], out: &mut Vec<String>) {
    for p in all {
        match p { Piece::Name(n, _) => out.push(n.clone()), Piece::Group(_, x) | Piece::Many(x, ..) => named(x, out), Piece::Token(_) => {} }
    }
}

fn written(all: &[Piece], with: &HashMap<String, Bound>, out: &mut TokenStream) -> Option<()> {
    for p in all {
        match p {
            Piece::Token(t) => out.extend([t.clone()]),
            Piece::Group(d, inner) => {
                let mut inside = TokenStream::new();
                written(inner, with, &mut inside)?;
                out.extend([TokenTree::Group(proc_macro2::Group::new(*d, inside))]);
            }
            Piece::Name(n, kind) => {
                let Bound::One(t) = with.get(n)? else { return None };
                out.extend(t.clone());
                if !kind.is_empty() { out.extend(format!(":{kind}").parse::<TokenStream>().ok()?) }
            }
            Piece::Many(inner, between, _) => {
                let mut names = vec![];
                named(inner, &mut names);
                let many: Vec<&Vec<HashMap<String, Bound>>> = names.iter().filter_map(|n| if let Some(Bound::Many(all)) = with.get(n) { Some(all) } else { None }).collect();
                let times = many.first()?.len();
                if many.iter().any(|m| m.len() != times) { return None }
                for i in 0..times {
                    if i > 0 { out.extend(between.iter().cloned()) }
                    let mut one = with.clone();
                    for m in &many { one.extend(m[i].clone()) }
                    written(inner, &one, out)?;
                }
            }
        }
    }
    Some(())
}

/// The names that a macro's own text has, apart from those after a dot.
fn own_names(all: &[Piece], out: &mut HashSet<String>) {
    let mut after_dot = false;
    for p in all {
        match p {
            Piece::Token(TokenTree::Ident(i)) if !after_dot => drop(out.insert(i.to_string())),
            Piece::Group(_, x) | Piece::Many(x, ..) => own_names(x, out),
            _ => {}
        }
        after_dot = matches!(p, Piece::Token(TokenTree::Punct(p)) if p.as_char() == '.');
    }
}

fn names(all: TokenStream, out: &mut HashSet<String>) {
    for t in all {
        match t { TokenTree::Ident(i) => drop(out.insert(i.to_string())), TokenTree::Group(g) => names(g.stream(), out), _ => {} }
    }
}

fn bound(b: &Bound, out: &mut HashSet<String>) {
    match b { Bound::One(t) => names(t.clone(), out), Bound::Many(all) => all.iter().flat_map(|one| one.values()).for_each(|b| bound(b, out)) }
}

/// Other names for the macros of each file, where several files have different ones under one name: a crate sees its own,
/// and the project keeps the name. Where it isn't clear which one is meant, the name leads nowhere.
pub fn apart(files: &[(&str, &File)]) -> Vec<HashMap<String, String>> {
    let mut all: HashMap<String, Vec<(usize, String)>> = HashMap::new();
    for (n, (_, f)) in files.iter().enumerate() {
        for i in &f.items { if let Item::Macro(ItemMacro { ident: Some(name), mac, .. }) = i { all.entry(name.to_string()).or_default().push((n, mac.tokens.to_string())) } }
    }
    let mut out = vec![HashMap::new(); files.len()];
    for (name, of) in all.iter().filter(|(_, of)| of.iter().any(|x| x.1 != of[0].1)) {
        for (n, (krate, _)) in files.iter().enumerate() {
            let near: Vec<usize> = of.iter().filter(|x| files[x.0].0 == *krate).map(|x| x.0).collect();
            let same = near.iter().all(|x| of.iter().filter(|y| near.contains(&y.0)).all(|y| y.0 == *x || of.iter().any(|z| z.0 == *x && z.1 == y.1)));
            let to = match near.first() {
                None => continue,
                Some(_) if same && krate.is_empty() => continue,
                Some(first) if same => format!("{name}_{first}"),
                Some(_) if near.contains(&n) => format!("{name}_{n}"),
                Some(_) => format!("{name}_unclear"),
            };
            out[n].insert(name.clone(), to);
        }
    }
    out
}

/// A file's text with other names for macros, where they are made and where they are used.
pub fn renamed(text: &str, names: &HashMap<String, String>) -> String {
    fn find(all: TokenStream, names: &HashMap<String, String>, out: &mut Vec<(std::ops::Range<usize>, String)>) {
        let all: Vec<TokenTree> = all.into_iter().collect();
        for (i, t) in all.iter().enumerate() {
            match t {
                TokenTree::Group(g) => find(g.stream(), names, out),
                TokenTree::Ident(n) if is(all.get(i + 1), '!') && !is(all.get(i + 2), '=') || i > 1 && is(all.get(i - 1), '!') && matches!(&all[i - 2], TokenTree::Ident(m) if m == "macro_rules") => {
                    if let Some(to) = names.get(&n.to_string()) { out.push((n.span().byte_range(), to.clone())) }
                }
                _ => {}
            }
        }
    }
    let (mut out, mut at) = (text.to_string(), vec![]);
    if let Ok(all) = text.parse() { find(all, names, &mut at) }
    for (place, to) in at.into_iter().rev() { out.replace_range(place, &to) }
    out
}

pub struct Macros<'b> { all: HashMap<String, Rules>, depth: usize, build: &'b cfg::Build }

/// Tokens as text, where an argument that is a calculation gets brackets.
fn flat(all: TokenStream, out: &mut TokenStream) {
    for t in all {
        let TokenTree::Group(g) = &t else { out.extend([t]); continue };
        let mut inside = TokenStream::new();
        flat(g.stream(), &mut inside);
        let bare = g.delimiter() == Delimiter::None && (inside.clone().into_iter().count() == 1 || parse2::<Type>(inside.clone()).is_ok());
        if bare { out.extend(inside); continue }
        let around = if g.delimiter() == Delimiter::None { Delimiter::Parenthesis } else { g.delimiter() };
        out.extend([TokenTree::Group(proc_macro2::Group::new(around, inside))]);
    }
}

impl<'b> Macros<'b> {
    pub fn of<'a>(files: impl Iterator<Item = &'a File>, build: &'b cfg::Build) -> Macros<'b> {
        let mut all = HashMap::new();
        for m in files.flat_map(|f| &f.items).filter_map(|i| if let Item::Macro(m) = i { Some(m) } else { None }) {
            if let (Some(name), Some(r)) = (&m.ident, rules(m)) { all.insert(name.to_string(), r); }
        }
        Macros { all, depth: 0, build }
    }

    /// A file's text with the macros between its items written out, on the lines that they are on. Nothing if there are none.
    pub fn items(&self, file: &File, text: &str) -> Option<String> {
        let mut out = text.to_string();
        // Those among the methods of a type are alike.
        let all: Vec<(&Macro, Span, bool)> = file.items.iter().flat_map(|i| match i {
            Item::Macro(m) if m.ident.is_none() => vec![(&m.mac, m.span(), false)],
            Item::Impl(i) => i.items.iter().filter_map(|x| if let ImplItem::Macro(m) = x { Some((&m.mac, m.span(), true)) } else { None }).collect(),
            _ => vec![],
        }).collect();
        for (mac, span, within) in all.into_iter().rev() {
            let Some(new) = self.write_out(mac, false) else { continue };
            if within && parse2::<ItemImpl>(quote::quote!(impl Of { #new })).is_err() || !within && parse2::<File>(new.clone()).is_err() { continue }
            let mut bare = TokenStream::new();
            flat(new, &mut bare);
            let at = span.byte_range();
            let lines = "\n".repeat(text[at.clone()].matches('\n').count());
            out.replace_range(at, &format!("{bare}{lines}"));
        }
        (out != text).then_some(out)
    }

    fn write_out(&self, m: &Macro, inside: bool) -> Option<TokenStream> {
        let rules = self.all.get(&m.path.segments.last()?.ident.to_string())?;
        let given: Vec<TokenTree> = m.tokens.clone().into_iter().collect();
        for (want, right) in rules {
            let mut with = HashMap::new();
            if matched(want, &given, &mut with) != Some(given.len()) { continue }
            // A name that the macro's text and its arguments share may be two different things.
            let (mut own, mut theirs) = (HashSet::new(), HashSet::new());
            own_names(right, &mut own);
            with.values().for_each(|b| bound(b, &mut theirs));
            let keyword = |n: &str| parse_str::<Ident>(n).is_err() || ["Some", "None", "Ok", "Err", "Self", "self"].contains(&n);
            if inside && own.intersection(&theirs).any(|n| !keyword(n)) { return None }
            let mut out = TokenStream::new();
            written(right, &with, &mut out)?;
            return Some(out);
        }
        None
    }
}

impl VisitMut for Macros<'_> {
    fn visit_item_mut(&mut self, i: &mut Item) { if !self.all.is_empty() { visit_mut::visit_item_mut(self, i) } }
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        // An argument that is a calculation gets brackets, as it may be printed.
        while let Expr::Group(g) = e {
            let one = matches!(&*g.expr, Expr::Path(_) | Expr::Lit(_) | Expr::Paren(_) | Expr::Call(_) | Expr::MethodCall(_) | Expr::Index(_) | Expr::Field(_) | Expr::Macro(_) | Expr::Group(_));
            let inner = (*g.expr).clone();
            *e = if one { inner } else { Expr::Paren(ExprParen { attrs: vec![], paren_token: Default::default(), expr: Box::new(inner) }) };
        }
        if let Expr::Macro(m) = e {
            if self.depth < 16 { if let Some(new) = self.write_out(&m.mac, true).and_then(|t| parse2::<Expr>(t.clone()).or_else(|_| parse2::<Expr>(quote::quote!({ #t }))).ok()) {
                *e = Expr::Paren(ExprParen { attrs: vec![], paren_token: Default::default(), expr: Box::new(new) });
                self.depth += 1;
                self.visit_expr_mut(e);
                self.depth -= 1;
                return;
            } }
        }
        visit_mut::visit_expr_mut(self, e);
    }
    fn visit_block_mut(&mut self, b: &mut Block) {
        // One that writes nothing isn't there, so what is before it can be the block's value.
        b.stmts.retain(|s| !matches!(s, Stmt::Macro(m) if self.write_out(&m.mac, true).is_some_and(|t| t.is_empty())));
        visit_mut::visit_block_mut(self, b);
    }
    fn visit_stmt_mut(&mut self, s: &mut Stmt) {
        if let Stmt::Macro(m) = s {
            // A name that it declares would be seen after it.
            let new = self.write_out(&m.mac, true).and_then(|t| parse2::<Block>(quote::quote!({ #t })).ok()).map(|mut b| { cfg::Only(self.build).visit_block_mut(&mut b); b }).filter(|b| !b.stmts.iter().any(|s| matches!(s, Stmt::Local(_))));
            if let (Some(b), true) = (new, self.depth < 16) {
                *s = match (&b.stmts[..], m.semi_token) {
                    ([Stmt::Expr(e, _)], semi) => Stmt::Expr(e.clone(), semi),
                    (_, semi) => Stmt::Expr(Expr::Block(ExprBlock { attrs: vec![], label: None, block: b }), semi),
                };
                self.depth += 1;
                self.visit_stmt_mut(s);
                self.depth -= 1;
                return;
            }
        }
        visit_mut::visit_stmt_mut(self, s);
    }
}
