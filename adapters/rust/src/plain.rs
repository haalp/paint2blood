//! Makes plain functions of two kinds that have no signature in a port otherwise: a generic one is taken for whole
//! numbers, and one that changes what it is handed gives that back instead. Only the parsed copy changes: the
//! original is built and called as it is written.
use crate::*;
use proc_macro2::{TokenStream, TokenTree};
use std::collections::BTreeMap;
use syn::visit::Visit;
use syn::visit_mut::{self, VisitMut};

/// The traits that every type here has that can stand for a type parameter.
const COMMON: [&str; 12] = ["PartialOrd", "PartialEq", "Clone", "Debug", "Display", "Default", "Sized", "ToString", "Send", "Sync", "Unpin", "Any"];
const EXACT: [&str; 3] = ["Ord", "Eq", "Hash"];
const NUMERIC: [&str; 14] = ["Copy", "Add", "Sub", "Mul", "Div", "Rem", "AddAssign", "SubAssign", "MulAssign", "DivAssign", "RemAssign", "Neg", "Sum", "Product"];
const BITWISE: [&str; 11] = ["BitAnd", "BitOr", "BitXor", "Shl", "Shr", "Not", "BitAndAssign", "BitOrAssign", "BitXorAssign", "ShlAssign", "ShrAssign"];

type Bounds = syn::punctuated::Punctuated<TypeParamBound, Token![+]>;

/// Whether a type meets a bound: a number, a `String` or a list of bytes.
fn meets(t: &str, bound: &str, of: &str) -> bool {
    let whole = matches!(t, "i64" | "u64" | "usize" | "i32" | "u32" | "u8");
    if t == "char" || t == "bool" { return of.is_empty() && (COMMON.contains(&bound) || EXACT.contains(&bound) || bound == "Copy") }
    let real = t == "f64" || t == "f32";
    // A generic type of the project: the compiler says whether it has these.
    if t.contains('<') && !t.starts_with("Vec") && ["Copy", "Clone", "Debug", "Send", "Sync", "Sized", "PartialEq"].contains(&bound) { return of.is_empty() }
    match bound {
        "Display" | "ToString" | "Default" | "PartialOrd" if t == "Vec<u8>" => bound == "Default" || bound == "PartialOrd",
        "Neg" => of.is_empty() && (real || t.starts_with('i')),
        b if COMMON.contains(&b) => of.is_empty(),
        b if EXACT.contains(&b) => !real && of.is_empty(),
        b if NUMERIC.contains(&b) => (whole || real) && (of.is_empty() || of == t),
        b if BITWISE.contains(&b) => whole && (of.is_empty() || of == t),
        "Into" => of == t,
        "From" => of == t || matches!((t, of), ("i64", "i8" | "i16" | "i32" | "u8" | "u16" | "u32" | "bool") | ("u64", "u8" | "u16" | "u32" | "bool") | ("f64", "i8" | "i16" | "i32" | "u8" | "u16" | "u32" | "f32") | ("String", "&str" | "char")),
        "AsRef" | "Borrow" => matches!((t, of), ("String", "str") | ("Vec<u8>", "[u8]")),
        _ => false,
    }
}

/// The traits that bounds ask for, each with its type argument or "". Nothing when one is of another form.
fn asked(all: &[&Bounds]) -> Option<Vec<(String, String)>> {
    let mut asks: Vec<(String, String)> = vec![];
    for b in all.iter().flat_map(|b| b.iter()) {
        match b {
            TypeParamBound::Lifetime(_) => {}
            TypeParamBound::Trait(t) => {
                let last = t.path.segments.last()?;
                let of = match &last.arguments {
                    PathArguments::AngleBracketed(a) => a.args.iter().find_map(|a| if let GenericArgument::Type(t) = a { Some(t.to_token_stream().to_string().replace(' ', "")) } else { None }).unwrap_or_default(),
                    PathArguments::None => String::new(),
                    _ => return None,
                };
                asks.push((last.ident.to_string(), of));
            }
            _ => return None,
        }
    }
    Some(asks)
}

pub type Args = HashMap<String, Vec<Vec<Type>>>;

/// The project's own traits, and the plain types that have each.
type Traits = HashMap<String, HashSet<String>>;

fn traits(file: &File) -> (Traits, Parts) {
    let mut out: Traits = file.items.iter().filter_map(|i| if let Item::Trait(t) = i { Some((t.ident.to_string(), HashSet::new())) } else { None }).collect();
    for i in &file.items {
        let Item::Impl(ItemImpl { trait_: Some((_, t, _)), self_ty, .. }) = i else { continue };
        if let Some(all) = t.segments.last().and_then(|s| out.get_mut(&s.ident.to_string())) { all.insert(self_ty.to_token_stream().to_string()); }
    }
    // `impl<T: Primitive> Pixel for Rgb<T>` is there for an `Rgb<u8>`. One can need another.
    // A struct says what it is, and an enum can be many things. No trait has the name of a keyword.
    out.insert("enum".into(), file.items.iter().filter_map(|i| if let Item::Enum(e) = i { Some(e.ident.to_string()) } else { None }).collect());
    let mut parts = Parts(HashMap::new(), file.items.iter().filter_map(|i| if let Item::Type(t) = i { matches!(&*t.ty, Type::Path(TypePath { qself: Some(_), .. })).then(|| (t.ident.to_string(), t.clone())) } else { None }).collect(), HashMap::new());
    for i in &file.items {
        let Item::Impl(i @ ItemImpl { trait_: Some(_), .. }) = i else { continue };
        if let Some((of, names)) = parameters(&i.self_ty).filter(|(_, names)| names.iter().all(|n| i.generics.type_params().any(|p| p.ident == n))) {
            for x in &i.items { if let ImplItem::Type(x) = x { let mut t = x.ty.clone(); Written(&i.self_ty).visit_type_mut(&mut t); parts.2.insert(format!("{of}::{}", x.ident), (names.clone(), t)); } }
        }
        if !i.generics.params.is_empty() || arguments(&i.self_ty).is_empty() && !matches!(&*i.self_ty, Type::Path(p) if p.path.get_ident().is_some()) { continue }
        for x in &i.items { if let ImplItem::Type(x) = x { let mut t = x.ty.clone(); Written(&i.self_ty).visit_type_mut(&mut t); parts.0.insert(format!("{}::{}", i.self_ty.to_token_stream(), x.ident), t); } }
    }
    for _ in 0..3 {
        let (mut more, mut found) = (vec![], vec![]);
        for i in &file.items {
            let Item::Impl(ItemImpl { trait_: Some((_, t, _)), self_ty, generics, items, .. }) = i else { continue };
            let Some(name) = t.segments.last().map(|s| s.ident.to_string()).filter(|n| out.contains_key(n)) else { continue };
            if parameters(self_ty).is_none() || !generics.params.iter().any(|p| matches!(p, GenericParam::Type(_))) { continue }
            let Some(all) = stand_ins(generics, &HashMap::new(), &out) else { continue };
            let all: HashMap<String, Type> = all.into_iter().map(|(n, t)| (n, smallest(generics, t, &out))).collect();
            let whole = |t: &Type| { let mut t = t.clone(); for _ in 0..2 { Named(&all).visit_type_mut(&mut t); parts.visit_type(&mut t) } t };
            let t = whole(self_ty).to_token_stream().to_string();
            for x in items { if let ImplItem::Type(x) = x { let to = whole(&x.ty); found.push((format!("{t}::{}", x.ident), to)) } }
            more.push((name, t));
        }
        parts.0.extend(found);
        let before: usize = out.values().map(HashSet::len).sum();
        for (name, t) in more { out.get_mut(&name).unwrap().insert(t); }
        if out.values().map(HashSet::len).sum::<usize>() == before { break }
    }
    (out, parts)
}

/// The types that belong to others: `<Rgb<u8>>::Part` is `u8`.
/// The others are names for such types: `type Part<I> = <<I as View>::Dot as Dot>::Part;`.
///
/// And what a generic type gives for any arguments, by the names of its parameters: `T` for `Rgb<T>`.
struct Parts(HashMap<String, Type>, HashMap<String, ItemType>, HashMap<String, (Vec<String>, Type)>);

struct Put<'a>(&'a Parts);

impl VisitMut for Put<'_> {
    fn visit_type_mut(&mut self, t: &mut Type) {
        visit_mut::visit_type_mut(self, t);
        let given = arguments(t).into_iter().cloned().collect::<Vec<_>>();
        let Type::Path(TypePath { qself, path }) = &*t else { return };
        let (Some(first), Some(last)) = (path.segments.first(), path.segments.last()) else { return };
        let of = match qself { Some(q) => q.ty.to_token_stream().to_string(), None if path.segments.len() == 2 && first.arguments.is_none() => first.ident.to_string(), None => String::new() };
        if let Some(to) = self.0.0.get(&format!("{of}::{}", last.ident)) { *t = to.clone(); return }
        if let Some(q) = qself {
            let given = arguments(&q.ty);
            if let Some((names, to)) = self.0.2.get(&format!("{}::{}", type_name(&q.ty), last.ident)).filter(|x| x.0.len() == given.len()) {
                let mut to = to.clone();
                Named(&names.iter().cloned().zip(given.into_iter().cloned()).collect()).visit_type_mut(&mut to);
                *t = to;
                return;
            }
        }
        let Some(other) = self.0.1.get(&last.ident.to_string()).filter(|a| of.is_empty() && path.segments.len() == 1 && a.generics.type_params().count() == given.len() && !given.is_empty()) else { return };
        let mut to = (*other.ty).clone();
        Named(&other.generics.type_params().map(|p| p.ident.to_string()).zip(given).collect()).visit_type_mut(&mut to);
        if to != *t { self.visit_type_mut(&mut to); *t = to }
    }
}

impl Parts {
    fn visit_type(&self, t: &mut Type) { Put(self).visit_type_mut(t) }
    fn visit_function(&self, f: &mut ItemFn) { Put(self).visit_item_fn_mut(f) }
}

/// Bytes, where a number stands for a part of a generic type and they have the traits that it needs too.
fn smallest(g: &Generics, t: Type, own: &Traits) -> Type {
    let bounds: Vec<&Bounds> = g.params.iter().filter_map(|p| if let GenericParam::Type(t) = p { Some(&t.bounds) } else { None }).chain(g.where_clause.iter().flat_map(|w| &w.predicates).filter_map(|p| if let WherePredicate::Type(t) = p { Some(&t.bounds) } else { None })).collect();
    if width(&type_name(&t)).is_some() && g.type_params().count() == 1 && allowed("u8", &bounds, own) { parse_quote!(u8) } else { t }
}

fn allowed(t: &str, all: &[&Bounds], own: &Traits) -> bool {
    asked(all).is_some_and(|asks| asks.iter().all(|(name, of)| match own.get(name) { Some(types) => types.contains(t), None => meets(t, name, of) }))
}

const ITERATORS: [&str; 5] = ["Iterator", "DoubleEndedIterator", "ExactSizeIterator", "FusedIterator", "IntoIterator"];

/// The list that stands for what is gone over once: `I: Iterator` is `std::vec::IntoIter<i64>`. `items`: what is asked of what it gives.
fn iterated(all: &[&Bounds], items: &[&Bounds], own: &Traits) -> Option<Type> {
    let mut given = None;
    let mut whole = true;
    for b in all.iter().flat_map(|b| b.iter()) {
        let TypeParamBound::Trait(t) = b else { continue };
        let last = t.path.segments.last()?;
        let name = last.ident.to_string();
        if !ITERATORS.contains(&name.as_str()) { if ["Clone", "Debug", "Sized", "Default", "Send", "Sync"].contains(&name.as_str()) { continue } else { return None } }
        whole &= name == "IntoIterator";
        if let PathArguments::AngleBracketed(a) = &last.arguments { given = given.or(a.args.iter().find_map(|a| if let GenericArgument::AssocType(x) = a { (x.ident == "Item").then(|| x.ty.clone()) } else { None })) }
    }
    let item = match given { Some(t) => t, None => stand_in(items, own)? };
    Some(if whole { parse_quote!(Vec<#item>) } else { parse_quote!(std::vec::IntoIter<#item>) })
}

/// What a list that stands for an iterator gives.
fn item_of(t: &Type) -> Option<Type> { matches!(type_name(t).as_str(), "Vec" | "IntoIter").then(|| arguments(t).first().copied().cloned()).flatten() }

fn iterates(all: &[&Bounds]) -> bool { all.iter().flat_map(|b| b.iter()).any(|b| matches!(b, TypeParamBound::Trait(t) if t.path.segments.last().is_some_and(|s| ITERATORS.contains(&s.ident.to_string().as_str())))) }

/// Adds what the lists among these give: `I::Item` and `I::IntoIter`.
fn with_parts(mut all: HashMap<String, Type>) -> HashMap<String, Type> {
    for (n, t) in all.clone() {
        let Some(of) = item_of(&t) else { continue };
        all.insert(format!("{n}::IntoIter"), parse_quote!(std::vec::IntoIter<#of>));
        all.insert(format!("{n}::Item"), of);
    }
    all
}

/// What stands for the type parameters of an implementation that its type doesn't have: `T` in `impl<I: Iterator<Item = T>, T> .. for Seen<I>`.
fn others(i: &ItemImpl, args: &[String], own: &Traits) -> Option<HashMap<String, Type>> {
    let mut g = i.generics.clone();
    g.params = g.params.into_iter().filter(|p| !matches!(p, GenericParam::Type(t) if args.contains(&t.ident.to_string()))).collect();
    if !g.params.iter().any(|p| matches!(p, GenericParam::Type(_))) { return Some(HashMap::new()) }
    stand_ins(&g, &HashMap::new(), own)
}

/// `I::Item` or `<I as IntoIterator>::Item` as "I::Item".
fn part_of(t: &Type) -> Option<String> {
    let Type::Path(p) = t else { return None };
    let names: Vec<String> = p.path.segments.iter().map(|s| s.ident.to_string()).collect();
    match &p.qself {
        Some(q) => Some(format!("{}::{}", if let Type::Path(i) = &*q.ty { i.path.get_ident()?.to_string() } else { return None }, names.last()?)),
        None => (names.len() == 2).then(|| names.join("::")),
    }
}

/// Writes out the types that the project's traits give its own types: `Utc::Offset` or `<Utc as TimeZone>::Offset`.
struct Belonging(HashMap<String, Option<Type>>);

impl Belonging {
    fn of(file: &File, made: &HashMap<String, Made>) -> Self {
        let mut all: HashMap<String, Option<Type>> = HashMap::new();
        let mut add = |of: &str, items: &[ImplItem], names: &HashMap<String, Type>| for x in items {
            let ImplItem::Type(x) = x else { continue };
            let mut t = x.ty.clone();
            Named(names).visit_type_mut(&mut t);
            Written(&parse_str(of).unwrap()).visit_type_mut(&mut t);
            // Two traits can have one name for different types.
            all.entry(format!("{of}::{}", x.ident)).and_modify(|o| if o.as_ref() != Some(&t) { *o = None }).or_insert(Some(t));
        };
        for i in &file.items {
            let Item::Impl(i @ ItemImpl { trait_: Some(_), .. }) = i else { continue };
            let Type::Path(p) = &*i.self_ty else { continue };
            if let (Some(of), true) = (p.path.get_ident(), i.generics.params.is_empty()) { add(&of.to_string(), &i.items, &HashMap::new()) }
        }
        for (name, m) in made.iter().filter(|(n, m)| m.of != **n) {
            for i in made.get(&m.of).map(|m| &m.impls[..]).unwrap_or_default() {
                let Some((_, names)) = parameters(&i.self_ty).filter(|(_, names)| names.len() == m.args.len()) else { continue };
                add(name, &i.items, &names.into_iter().zip(m.args.iter().cloned()).collect());
            }
        }
        Belonging(all)
    }
}

impl VisitMut for Belonging {
    fn visit_type_mut(&mut self, t: &mut Type) {
        visit_mut::visit_type_mut(self, t);
        // One can lead to another.
        for _ in 0..4 {
            let Some(Some(to)) = part_of(t).and_then(|n| self.0.get(&n)) else { return };
            *t = to.clone();
        }
    }
}

/// The type to take for a type parameter with these bounds: the one it can be turned into when they name one, and
/// otherwise `i64`, or the first number that has the project's own traits.
fn stand_in(all: &[&Bounds], own: &Traits) -> Option<Type> {
    if iterates(all) { return iterated(all, &[], own) }
    for b in all.iter().flat_map(|b| b.iter()) {
        let TypeParamBound::Trait(t) = b else { continue };
        let last = t.path.segments.last()?;
        // What can be written to is a text.
        if last.ident == "Write" && last.arguments.is_none() { return parse_str(if t.path.segments.iter().any(|s| s.ident == "io") { "Vec<u8>" } else { "String" }).ok() }
        // What leads to a slice is a list.
        if last.ident == "Deref" || last.ident == "DerefMut" {
            if let PathArguments::AngleBracketed(a) = &last.arguments {
                if let Some(of) = a.args.iter().find_map(|a| match a { GenericArgument::AssocType(AssocType { ident, ty: Type::Slice(s), .. }) if ident == "Target" => Some(&s.elem), _ => None }) { return Some(parse_quote!(Vec<#of>)) }
            }
        }
        // A function that is handed over is a plain one.
        if let ("Fn" | "FnMut" | "FnOnce", PathArguments::Parenthesized(p)) = (last.ident.to_string().as_str(), &last.arguments) {
            let (inputs, output) = (&p.inputs, &p.output);
            return Some(parse_quote!(fn(#inputs) #output));
        }
    }
    let asks = asked(all)?;
    let named = asks.iter().find_map(|(name, of)| match (name.as_str(), of.as_str()) {
        ("Into", of) => Some(of),
        ("AsRef" | "Borrow", "str") => Some("String"),
        ("AsRef" | "Borrow", "[u8]") => Some("Vec<u8>"),
        _ => None,
    });
    let t = match named {
        None if asks.iter().any(|(name, _)| own.contains_key(name)) => {
            // Numbers first, then the project's own types by name.
            let mut others: Vec<&str> = own.iter().filter(|(n, _)| *n != "enum").flat_map(|(_, t)| t).map(|t| t.as_str()).filter(|t| parse_str::<Ident>(t).is_ok() || parse_str::<Type>(t).is_ok_and(|t| known_whole(&t))).collect();
            // Those without parameters first.
            others.sort_by_key(|t| (own.get("enum").is_some_and(|e| e.contains(*t)), t.contains('<'), *t));
            ["f64", "i64", "u64", "i32", "u32", "usize", "u8", "f32", "String"].into_iter().chain(others).find(|t| allowed(t, all, own))?
        }
        t => t.unwrap_or("i64"),
    };
    if !allowed(t, all, own) { return None }
    parse_str(t).ok()
}

/// Whether a type is written with plain numbers for its parameters.
fn known_whole(t: &Type) -> bool {
    let all = arguments(t);
    !all.is_empty() && !type_name(t).is_empty() && all.iter().all(|a| width(&type_name(a)).is_some() || known_whole(a))
}

/// Writes `Self` as the type with its parameters.
struct Written<'a>(&'a Type);

impl VisitMut for Written<'_> {
    fn visit_type_mut(&mut self, t: &mut Type) {
        if matches!(t, Type::Path(p) if p.path.is_ident("Self")) { *t = self.0.clone(); return }
        visit_mut::visit_type_mut(self, t);
    }
    fn visit_path_mut(&mut self, p: &mut syn::Path) {
        visit_mut::visit_path_mut(self, p);
        let Type::Path(on) = self.0 else { return };
        if p.segments[0].ident == "Self" {
            let mut first = on.path.segments.last().unwrap().clone();
            if let PathArguments::AngleBracketed(a) = &mut first.arguments { a.colon2_token = Some(Default::default()) }
            p.segments[0] = first;
        }
    }
}

/// Puts types in the place of type parameters.
pub struct Named<'a>(pub &'a HashMap<String, Type>);

impl Named<'_> {
    /// The type that a path starts with, when that isn't only a name, and what comes after it.
    fn whole(&self, p: &syn::Path) -> Option<(Type, syn::Path)> {
        let to = self.0.get(&p.segments.first()?.ident.to_string())?;
        if p.segments.len() < 2 || p.leading_colon.is_some() || matches!(to, Type::Path(t) if t.path.get_ident().is_some()) { return None }
        Some((to.clone(), syn::Path { leading_colon: None, segments: p.segments.iter().skip(1).cloned().collect() }))
    }
}

impl VisitMut for Named<'_> {
    fn visit_type_mut(&mut self, t: &mut Type) {
        if let Some(to) = part_of(t).and_then(|n| self.0.get(&n)) { *t = to.clone(); return }
        // What a list gives is known by now; `P::Part` of an `Rgb<u8>` is `<Rgb<u8>>::Part`.
        if let Type::Path(p) = t { if p.qself.is_none() { if let Some((of, rest)) = self.whole(&p.path) { *t = parse_quote!(<#of>::#rest); return } } }
        if let Type::Path(p) = t {
            if let Some(to) = p.path.get_ident().filter(|_| p.qself.is_none()).and_then(|i| self.0.get(&i.to_string())) { *t = to.clone(); return }
        }
        visit_mut::visit_type_mut(self, t);
    }
    fn visit_expr_path_mut(&mut self, p: &mut ExprPath) {
        if p.qself.is_none() { if let Some((of, rest)) = self.whole(&p.path) { *p = parse_quote!(<#of>::#rest); return } }
        visit_mut::visit_expr_path_mut(self, p);
    }
    fn visit_path_mut(&mut self, p: &mut syn::Path) {
        let to = if p.leading_colon.is_none() && p.segments[0].arguments.is_none() { self.0.get(&p.segments[0].ident.to_string()) } else { None };
        // `T::default()`; a list has no name that can stand there.
        if let Some(Type::Path(to)) = to {
            if let Some(name) = to.path.get_ident() { p.segments[0].ident = Ident::new(&name.to_string(), p.segments[0].ident.span()) }
        }
        visit_mut::visit_path_mut(self, p);
    }
    fn visit_macro_mut(&mut self, m: &mut Macro) {
        fn put(all: TokenStream, to: &HashMap<String, Type>) -> TokenStream {
            all.into_iter().map(|t| match t {
                TokenTree::Ident(i) => to.get(&i.to_string()).map_or_else(|| TokenTree::Ident(i.clone()).into(), |t| t.to_token_stream()),
                TokenTree::Group(g) => { let mut new = proc_macro2::Group::new(g.delimiter(), put(g.stream(), to)); new.set_span(g.span()); TokenTree::Group(new).into() }
                t => t.into(),
            }).collect()
        }
        m.tokens = put(std::mem::take(&mut m.tokens), self.0);
    }
}

/// What stands for each type parameter, or nothing when one of them can't have anything. `more`: other places with bounds
/// for them, by their names there.
fn stand_ins(g: &Generics, more: &HashMap<String, Vec<Bounds>>, own: &Traits) -> Option<HashMap<String, Type>> {
    let borrowed: Bounds = parse_quote!(Into<String>);
    let mut bounds: BTreeMap<String, Vec<&Bounds>> = BTreeMap::new();
    let mut items: HashMap<String, Vec<&Bounds>> = HashMap::new();
    for p in &g.params {
        match p {
            GenericParam::Type(t) => drop(bounds.insert(t.ident.to_string(), vec![&t.bounds])),
            GenericParam::Lifetime(_) => {}
            GenericParam::Const(_) => return None,
        }
    }
    for w in g.where_clause.iter().flat_map(|w| &w.predicates) {
        let WherePredicate::Type(t) = w else { continue };
        if let Some(n) = part_of(&t.bounded_ty) { items.entry(n).or_default().push(&t.bounds) }
        // `String: Borrow<Q>` says what `Q` is.
        if t.bounded_ty.to_token_stream().to_string() == "String" {
            for b in &t.bounds {
                let TypeParamBound::Trait(b) = b else { continue };
                let last = b.path.segments.last()?;
                if last.ident != "Borrow" { continue }
                if let PathArguments::AngleBracketed(a) = &last.arguments { if let Some(all) = a.args.first().and_then(|a| bounds.get_mut(&a.to_token_stream().to_string())) { all.push(&borrowed) } }
            }
        }
        // The compiler sees to what is asked of other types.
        let Type::Path(p) = &t.bounded_ty else { continue };
        if let Some(all) = p.path.get_ident().and_then(|i| bounds.get_mut(&i.to_string())) { all.push(&t.bounds) }
    }
    for (name, all) in &mut bounds { all.extend(more.get(name).into_iter().flatten()) }
    let mut out: HashMap<String, Type> = HashMap::new();
    for (name, all) in bounds {
        let item = format!("{name}::Item");
        let t = if iterates(&all) { iterated(&all, items.get(&item).map_or(&[], |x| x), own)? } else { stand_in(&all, own)? };
        if iterates(&all) {
            let of = item_of(&t)?;
            out.insert(format!("{name}::IntoIter"), parse_quote!(std::vec::IntoIter<#of>));
            out.insert(item, of);
        }
        out.insert(name, t);
    }
    // One can be made of others: `I: IntoIterator<Item = T>`, also in turn.
    for _ in 0..3 {
        let plain = out.clone();
        out.values_mut().for_each(|t| Named(&plain).visit_type_mut(t));
    }
    Some(out)
}

fn only_lifetimes(g: &mut Generics) {
    g.params = g.params.iter().filter(|p| matches!(p, GenericParam::Lifetime(_))).cloned().collect();
    g.where_clause = None;
}

/// A generic function as a closure, for a call with other types than the ones it is taken for.
pub fn as_closure(f: &ItemFn) -> Option<ExprClosure> {
    if !changed(f).is_empty() { return None }
    let any: HashMap<String, Type> = f.sig.generics.params.iter().filter_map(|p| if let GenericParam::Type(t) = p { Some((t.ident.to_string(), parse_quote!(_))) } else { None }).collect();
    let mut f = f.clone();
    f.sig.generics.params.clear();
    f.sig.generics.where_clause = None;
    Named(&any).visit_item_fn_mut(&mut f);
    let takes: Vec<Pat> = f.sig.inputs.iter().filter_map(|a| if let FnArg::Typed(p) = a { Some(Pat::Type(p.clone())) } else { None }).collect();
    let b = &f.block;
    let gives = &f.sig.output;
    parse2(quote::quote!(|#(#takes),*| #gives #b)).ok()
}

/// Takes the type parameters of `f` for types that they allow, also those written as `impl Into<f64>`.
fn whole_numbers(f: &mut ItemFn, own: &Traits) {
    if let ReturnType::Type(_, t) = &mut f.sig.output { if t.to_token_stream().to_string().ends_with("fmt :: Result") { **t = parse_quote!(Result<(), String>) } }
    for a in &mut f.sig.inputs {
        let FnArg::Typed(a) = a else { continue };
        let of = match &mut *a.ty { Type::Reference(r) => &mut r.elem, _ => &mut a.ty };
        if let Type::ImplTrait(i) = &**of { if let Some(t) = stand_in(&[&i.bounds], own) { **of = t } }
    }
    if !f.sig.generics.params.iter().any(|p| matches!(p, GenericParam::Type(_))) { return }
    let Some(names) = stand_ins(&f.sig.generics, &HashMap::new(), own) else { return };
    only_lifetimes(&mut f.sig.generics);
    Named(&names).visit_item_fn_mut(f);
}

/// The names of the type arguments of `Heap<T>`, when each of them is one.
fn parameters(t: &Type) -> Option<(String, Vec<String>)> {
    let Type::Path(p) = t else { return None };
    let PathArguments::AngleBracketed(a) = &p.path.segments.last()?.arguments else { return None };
    let names: Option<Vec<String>> = a.args.iter().filter(|a| !matches!(a, GenericArgument::Lifetime(_))).map(|a| match a {
        GenericArgument::Type(Type::Path(p)) => p.path.get_ident().map(|i| i.to_string()),
        _ => None,
    }).collect();
    Some((p.path.segments.last()?.ident.to_string(), names?))
}

/// Puts another type where one is written.
struct Same<'a>(&'a Type, &'a Type);

impl VisitMut for Same<'_> {
    fn visit_type_mut(&mut self, t: &mut Type) { if t == self.0 { *t = self.1.clone() } else { visit_mut::visit_type_mut(self, t) } }
}

/// The same for `Buffer<P, Vec<P::Part>>`, where one says what the other is: "" stands for that.
fn partly(t: &Type) -> Option<(String, Vec<String>)> {
    let Type::Path(p) = t else { return None };
    let PathArguments::AngleBracketed(a) = &p.path.segments.last()?.arguments else { return None };
    let names: Vec<String> = a.args.iter().filter(|a| !matches!(a, GenericArgument::Lifetime(_))).map(|a| match a {
        GenericArgument::Type(Type::Path(p)) => p.path.get_ident().map(|i| i.to_string()).unwrap_or_default(),
        _ => String::new(),
    }).collect();
    let made = |a: &GenericArgument| a.to_token_stream().to_string().contains("::");
    a.args.iter().zip(&names).all(|(a, n)| !n.is_empty() || made(a)).then(|| (p.path.segments.last().unwrap().ident.to_string(), names))
}

fn generics(i: &Item) -> Option<(&Ident, &Generics)> {
    match i { Item::Struct(s) => Some((&s.ident, &s.generics)), Item::Enum(e) => Some((&e.ident, &e.generics)), _ => None }
}

/// A generic type of the project as it is written, and what it is taken for: `Heap::<i64>`. `used`: something has it so.
/// `of`: the name of the generic type, which is another one for those of `Listed`. `impls`: its traits, as they are written.
pub struct Made { pub item: Item, pub args: Vec<Type>, pub of: String, used: bool, pub impls: Vec<ItemImpl> }

/// Drops the type arguments where they are those that the type is taken for, so that `Heap<i64>` is `Heap`.
struct Taken<'a>(&'a HashMap<String, Made>);

impl VisitMut for Taken<'_> {
    fn visit_path_mut(&mut self, p: &mut syn::Path) {
        visit_mut::visit_path_mut(self, p);
        for s in &mut p.segments {
            let (Some(made), PathArguments::AngleBracketed(a)) = (self.0.get(&s.ident.to_string()), &s.arguments) else { continue };
            let given: Vec<String> = a.args.iter().filter(|a| !matches!(a, GenericArgument::Lifetime(_))).map(|a| a.to_token_stream().to_string()).collect();
            // Those that are left out have a default.
            let all: Vec<String> = made.args.iter().map(|t| { let mut t = t.clone(); self.visit_type_mut(&mut t); t.to_token_stream().to_string() }).collect();
            if !given.is_empty() && all.starts_with(&given) { s.arguments = PathArguments::None }
        }
    }
}

/// Leaves the lifetimes out where a type has nothing else in its brackets: `Input<'h>` is `Input`.
/// Next to types they go as well, as those say which form of the type it is.
struct Lasting<'a>(&'a HashMap<String, usize>);

impl VisitMut for Lasting<'_> {
    fn visit_path_segment_mut(&mut self, s: &mut PathSegment) {
        visit_mut::visit_path_segment_mut(self, s);
        if let (PathArguments::AngleBracketed(a), true) = (&mut s.arguments, self.0.contains_key(&s.ident.to_string())) {
            a.args = std::mem::take(&mut a.args).into_iter().filter(|a| !matches!(a, GenericArgument::Lifetime(_))).collect();
            if a.args.is_empty() { s.arguments = PathArguments::None }
        }
    }
}

/// The file's types that have lifetimes are read without them. Gives back how many each has, and the implementations
/// as they were.
fn settle_lifetimes(file: &mut File) -> (HashMap<String, usize>, HashMap<usize, ItemImpl>) {
    let lasts = |p: &GenericParam| matches!(p, GenericParam::Lifetime(_));
    let all: HashMap<String, usize> = file.items.iter().filter_map(generics).map(|(n, g)| (n.to_string(), g.params.iter().filter(|p| lasts(p)).count())).filter(|(_, n)| *n > 0).collect();
    let mut whole = HashMap::new();
    if all.is_empty() { return (all, whole) }
    for (at, item) in file.items.iter_mut().enumerate() {
        match item {
            Item::Struct(ItemStruct { ident, generics, .. }) | Item::Enum(ItemEnum { ident, generics, .. }) if all.contains_key(&ident.to_string()) => generics.params = std::mem::take(&mut generics.params).into_iter().filter(|p| !lasts(p)).collect(),
            Item::Impl(i) if i.generics.params.iter().any(lasts) || i.generics.params.is_empty() && i.self_ty.to_token_stream().to_string().contains("'_") => {
                let on = match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t };
                if !all.contains_key(&type_name(on)) { continue }
                whole.insert(at, i.clone());
                i.generics.params = std::mem::take(&mut i.generics.params).into_iter().filter(|p| !lasts(p)).collect();
            }
            _ => {}
        }
        Lasting(&all).visit_item_mut(item);
    }
    (all, whole)
}

/// Writes the type arguments back that `Taken` dropped.
struct Full<'a>(&'a HashMap<String, Made>);

impl VisitMut for Full<'_> {
    fn visit_path_mut(&mut self, p: &mut syn::Path) {
        visit_mut::visit_path_mut(self, p);
        for s in &mut p.segments {
            let (Some(made), PathArguments::None) = (self.0.get(&s.ident.to_string()), &s.arguments) else { continue };
            let args = &made.args;
            s.arguments = PathArguments::AngleBracketed(parse_quote!(<#(#args),*>));
        }
    }
}

/// Whether nothing in a type is left open.
fn concrete(t: &Type, known: &HashSet<String>) -> bool {
    let Type::Path(TypePath { qself: None, path }) = t else { return false };
    let Some(last) = path.segments.last().filter(|_| path.segments.len() == 1) else { return false };
    let name = last.ident.to_string();
    match &last.arguments {
        PathArguments::None => width(&name).is_some() || name == "String" || known.contains(&name),
        PathArguments::AngleBracketed(a) => (known.contains(&name) || ["Vec", "Option", "Box"].contains(&name.as_str())) && a.args.iter().all(|a| matches!(a, GenericArgument::Type(t) if concrete(t, known))),
        _ => false,
    }
}

/// Makes a generic type a type of its own for all other arguments that it is written with: `Image<Rgb<u8>, Vec<u8>>` is
/// `ImageRgbU8VecU8`.
struct Listed<'a> { generic: HashMap<String, Item>, known: HashSet<String>, made: &'a mut HashMap<String, Made>, new: Vec<Item>, homes: &'a mut HashMap<String, String> }

impl VisitMut for Listed<'_> {
    fn visit_path_mut(&mut self, p: &mut syn::Path) {
        visit_mut::visit_path_mut(self, p);
        for s in &mut p.segments {
            let of = s.ident.to_string();
            let (Some(item), PathArguments::AngleBracketed(a)) = (self.generic.get(&of), &s.arguments) else { continue };
            let args: Vec<Type> = a.args.iter().filter_map(|a| if let GenericArgument::Type(t) = a { Some(t.clone()) } else { None }).collect();
            let g = generics(item).unwrap().1;
            let names: Vec<String> = g.params.iter().filter_map(|p| if let GenericParam::Type(t) = p { Some(t.ident.to_string()) } else { None }).collect();
            if names.len() != g.params.len() || args.len() != names.len() || a.args.len() != args.len() || !args.iter().all(|t| concrete(t, &self.known)) { continue }
            let text = quote::quote!(#(#args)*).to_string();
            let how: String = text.split(|c: char| !c.is_alphanumeric()).filter(|w| !w.is_empty()).map(|w| w[..1].to_uppercase() + &w[1..]).collect();
            let name = format!("{of}{how}");
            if !self.made.contains_key(&name) {
                let mut item = item.clone();
                if let Item::Struct(ItemStruct { ident, generics, .. }) | Item::Enum(ItemEnum { ident, generics, .. }) = &mut item { *ident = Ident::new(&name, ident.span()); only_lifetimes(generics) }
                Named(&names.into_iter().zip(args.iter().cloned()).collect()).visit_item_mut(&mut item);
                if let Some(home) = self.homes.get(&of).cloned() { self.homes.insert(name.clone(), format!("{home}{how}")); }
                self.made.insert(name.clone(), Made { item: item.clone(), args, of, used: true, impls: vec![] });
                self.known.insert(name.clone());
                self.new.push(item);
            }
            *s = PathSegment { ident: Ident::new(&name, s.ident.span()), arguments: PathArguments::None };
        }
    }
}

/// `own`: only what is implemented for one form of a type, which `whole` then has as it was.
fn listed(file: &mut File, made: &mut HashMap<String, Made>, homes: &mut HashMap<String, String>, own: Option<&mut HashMap<usize, ItemImpl>>) {
    let mut generic: HashMap<String, Item> = made.iter().filter(|(n, m)| m.of == **n).map(|(n, m)| (n.clone(), m.item.clone())).collect();
    for i in &file.items { if let Some((n, g)) = generics(i) { if g.params.iter().any(|p| matches!(p, GenericParam::Type(_))) { generic.insert(n.to_string(), i.clone()); } } }
    if generic.is_empty() { return }
    let mut all = Listed { generic, known: simple(file), made, new: vec![], homes };
    if let Some(whole) = own {
        for (at, i) in file.items.iter_mut().enumerate() {
            let Item::Impl(i) = i else { continue };
            if i.generics.params.iter().any(|p| !matches!(p, GenericParam::Lifetime(_))) { continue }
            let before = i.clone();
            all.visit_type_mut(&mut i.self_ty);
            if *i.self_ty != *before.self_ty { whole.insert(at, before); }
        }
    } else { for i in &mut file.items {
        let open = match i {
            Item::Fn(f) => f.sig.generics.params.iter().any(|p| matches!(p, GenericParam::Type(_))),
            Item::Struct(ItemStruct { generics, .. }) | Item::Enum(ItemEnum { generics, .. }) | Item::Type(ItemType { generics, .. }) => !generics.params.is_empty(),
            _ => true,
        };
        if !open { all.visit_item_mut(i) }
    }
        // What the types themselves are taken for has the same names: `Buffer<Luma<f32>, Vec<f32>>` when `Luma` is a `Luma<u8>`.
        let own: Vec<(String, Vec<Type>)> = all.made.iter().filter(|(n, m)| m.of == **n).map(|(n, m)| (n.clone(), m.args.clone())).collect();
        for (n, mut args) in own {
            for t in &mut args { Taken(all.made).visit_type_mut(t); all.visit_type_mut(t) }
            all.made.get_mut(&n).unwrap().args = args;
        }
    }
    // One can have others in it.
    let mut at = 0;
    while at < all.new.len() {
        let mut one = all.new[at].clone();
        Taken(all.made).visit_item_mut(&mut one);
        all.visit_item_mut(&mut one);
        all.new[at] = one;
        at += 1;
    }
    file.items.extend(all.new);
}

/// The project's types without parameters.
fn simple(file: &File) -> HashSet<String> {
    file.items.iter().filter_map(generics).filter(|(_, g)| g.params.is_empty()).map(|(n, _)| n.to_string()).collect()
}

/// What stands for the type parameters of a type where it is written with plain types.
struct Used<'o>(String, Vec<Vec<Type>>, &'o HashSet<String>);
impl<'a> Visit<'a> for Used<'_> {
    fn visit_path_segment(&mut self, s: &'a PathSegment) {
        if let (true, PathArguments::AngleBracketed(a)) = (s.ident == self.0, &s.arguments) {
            let args: Vec<Type> = a.args.iter().filter_map(|a| if let GenericArgument::Type(t) = a { Some(t.clone()) } else { None }).collect();
            let plain = |t: &Type| concrete(t, self.2);
            if args.iter().all(plain) && !self.1.contains(&args) { self.1.push(args) }
        }
        syn::visit::visit_path_segment(self, s);
    }
}

/// Takes the file's generic types for one type each, with their methods: `Heap<T>` with `T: Ord` is a `Heap` of whole
/// numbers. Gives back the types, and the implementations as they were.
fn settle_types(file: &mut File, traits: &Traits, everywhere: &dyn Fn(&str) -> Option<Vec<Vec<Type>>>) -> (HashMap<String, Made>, HashMap<usize, ItemImpl>) {
    let (mut made, mut names): (HashMap<String, Made>, HashMap<String, HashMap<String, Type>>) = Default::default();
    let simple: HashSet<String> = file.items.iter().filter_map(generics).map(|(n, _)| n.to_string()).collect();
    for item in &file.items {
        let Some((name, g)) = generics(item) else { continue };
        let own: Vec<String> = g.params.iter().filter_map(|p| if let GenericParam::Type(t) = p { Some(t.ident.to_string()) } else { None }).collect();
        if own.is_empty() || g.params.iter().any(|p| !matches!(p, GenericParam::Type(_))) { continue }
        // Its implementations may ask for more than it does.
        let mut more: HashMap<String, Vec<Bounds>> = HashMap::new();
        for i in &file.items {
            let Item::Impl(i) = i else { continue };
            let on = match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t };
            let Some((of, args)) = parameters(on) else { continue };
            if *name != of || args.len() != own.len() { continue }
            // Where something else stands for one, the bounds say it.
            let Some(rest) = others(i, &args, traits) else { continue };
            let said = |b: &Bounds| { let mut b = b.clone(); for x in &mut b { Named(&rest).visit_type_param_bound_mut(x) } b };
            let place = |n: &Ident| args.iter().position(|a| n == a).map(|k| own[k].clone());
            for p in &i.generics.params { if let GenericParam::Type(t) = p { if let Some(n) = place(&t.ident) { more.entry(n).or_default().push(said(&t.bounds)) } } }
            for w in i.generics.where_clause.iter().flat_map(|w| &w.predicates) {
                let WherePredicate::Type(t) = w else { continue };
                let Type::Path(p) = &t.bounded_ty else { continue };
                if let Some(n) = p.path.get_ident().and_then(place) { more.entry(n).or_default().push(said(&t.bounds)) }
            }
        }
        let mut found = false;
        let mut used = Used(name.to_string(), everywhere(&name.to_string()).unwrap_or_default(), &simple);
        if used.1.is_empty() { file.items.iter().filter(|i| !matches!(i, Item::Mod(_))).for_each(|i| used.visit_item(i)) }
        used.1.retain(|args| args.len() == own.len());
        used.1.sort_by_key(|args| quote::quote!(#(#args),*).to_string());
        // The one that the project uses, when there is only one or when nothing else is known to do.
        let all = stand_ins(g, &more, traits);
        // A generic type that only stands for a trait is a guess, and what the project has isn't.
        let guess = |all: &HashMap<String, Type>| all.values().any(|t| known_whole(t) && !["Vec", "Option", "IntoIter"].contains(&type_name(t).as_str()));
        if all.as_ref().is_none_or(guess) && !used.1.is_empty() { used.1.truncate(1) }
        let mut all = all.unwrap_or_default();
        if let [args] = &used.1[..] {
            all = own.iter().cloned().zip(args.iter().cloned()).collect();
            found = true;
        }
        if all.is_empty() { continue }
        made.insert(name.to_string(), Made { item: item.clone(), args: own.iter().map(|n| all[n].clone()).collect(), of: name.to_string(), used: found, impls: vec![] });
        names.insert(name.to_string(), all);
    }
    // One that is taken for something with itself in it, also through others, would have no end.
    let leads: HashMap<String, HashSet<String>> = made.iter().map(|(n, m)| { let mut all = HashSet::new(); m.args.iter().for_each(|t| link::words(t.to_token_stream(), &mut all)); (n.clone(), all) }).collect();
    let round = |n: &String| {
        let (mut seen, mut left) = (HashSet::new(), vec![n.clone()]);
        while let Some(x) = left.pop() { for y in leads.get(&x).into_iter().flatten() { if y == n { return true } if seen.insert(y.clone()) { left.push(y.clone()) } } }
        false
    };
    made.retain(|n, _| !round(n));
    names.retain(|n, _| made.contains_key(n));
    if made.is_empty() { return (made, HashMap::new()) }
    let mut whole = HashMap::new();
    for (at, item) in file.items.iter_mut().enumerate() {
        match item {
            Item::Struct(ItemStruct { ident, generics, .. }) | Item::Enum(ItemEnum { ident, generics, .. }) => {
                let Some(all) = names.get(&ident.to_string()) else { continue };
                only_lifetimes(generics);
                Named(all).visit_item_mut(item);
            }
            Item::Impl(i) => {
                let on = match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t };
                let Some((of, args)) = parameters(on).or_else(|| partly(on)) else { continue };
                let Some(made) = made.get(&of) else { continue };
                // `impl Libm<f32>` is only there for that form of the type.
                let open = |n: &String| i.generics.params.iter().any(|p| matches!(p, GenericParam::Type(t) if t.ident == n));
                if args.iter().zip(&made.args).any(|(n, t)| !n.is_empty() && !open(n) && t.to_token_stream().to_string() != *n) { continue }
                let Some(mut all) = others(i, &args, traits) else { continue };
                all.extend(args.into_iter().zip(made.args.iter().cloned()).filter(|(n, _)| !n.is_empty()));
                let all = with_parts(all);
                if i.generics.params.iter().any(|p| match p { GenericParam::Type(t) => !all.contains_key(&t.ident.to_string()), GenericParam::Lifetime(_) => false, _ => true }) { continue }
                whole.insert(at, i.clone());
                only_lifetimes(&mut i.generics);
                // What one argument says of another is known now.
                let (from, name, args) = (match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t }.clone(), Ident::new(&of, proc_macro2::Span::call_site()), &made.args);
                Same(&from, &parse_quote!(#name<#(#args),*>)).visit_item_impl_mut(i);
                Named(&all).visit_item_impl_mut(i);
            }
            _ => {}
        }
    }
    (made, whole)
}

/// Writes out other names for types that have type parameters, and those for a slice, which has no size of its own:
/// `Graph<i64>` for `type Graph<V> = BTreeMap<V, V>`.
struct Aliases(HashMap<String, ItemType>, HashMap<String, ItemType>);

impl Aliases {
    fn of(file: &File) -> Aliases {
        // In front of a function's name it can be any other name of a type.
        let all = file.items.iter().filter_map(|i| if let Item::Type(t) = i { Some((t.ident.to_string(), t.clone())) } else { None }).collect();
        Aliases(file.items.iter().filter_map(|i| match i {
            // `<F as Float>::Int` is told when `F` is known.
            Item::Type(t) if (!t.generics.params.is_empty() || matches!(&*t.ty, Type::Slice(_))) && !matches!(&*t.ty, Type::Path(TypePath { qself: Some(_), .. })) => Some((t.ident.to_string(), t.clone())),
            _ => None,
        }).collect(), all)
    }
}

impl Aliases {
    fn first(&self, p: &mut syn::Path) {
        if p.segments.len() != 2 { return }
        let Some(Type::Path(to @ TypePath { qself: None, .. })) = self.1.get(&p.segments[0].ident.to_string()).map(|a| &*a.ty) else { return };
        let Some(last) = to.path.segments.last() else { return };
        p.segments[0] = PathSegment { ident: last.ident.clone(), arguments: PathArguments::None };
    }
}

/// Puts lifetimes in the place of others.
struct Lasts(HashMap<Lifetime, Lifetime>);

impl VisitMut for Lasts {
    fn visit_lifetime_mut(&mut self, l: &mut Lifetime) { if let Some(to) = self.0.get(l) { *l = to.clone() } }
}

impl VisitMut for Aliases {
    fn visit_type_mut(&mut self, t: &mut Type) {
        visit_mut::visit_type_mut(self, t);
        let Type::Path(p) = &*t else { return };
        if p.qself.is_some() || p.path.segments.len() != 1 { return }
        let Some(alias) = self.0.get(&p.path.segments[0].ident.to_string()) else { return };
        let given = arguments(t);
        let names: Vec<String> = alias.generics.params.iter().filter_map(|p| if let GenericParam::Type(t) = p { Some(t.ident.to_string()) } else { None }).collect();
        if given.len() != names.len() { return }
        let all = names.into_iter().zip(given.into_iter().cloned()).collect();
        let mut to = (*alias.ty).clone();
        // `Seen<'_, T>` for `type Seen<'a, T> = View<&'a [T]>`.
        let lasts: Vec<Lifetime> = match &p.path.segments[0].arguments { PathArguments::AngleBracketed(a) => a.args.iter().filter_map(|a| if let GenericArgument::Lifetime(l) = a { Some(l.clone()) } else { None }).collect(), _ => vec![] };
        let own: Vec<Lifetime> = alias.generics.lifetimes().map(|l| l.lifetime.clone()).collect();
        Lasts(own.into_iter().enumerate().map(|(i, l)| (l, lasts.get(i).cloned().unwrap_or(parse_quote!('_)))).collect()).visit_type_mut(&mut to);
        Named(&all).visit_type_mut(&mut to);
        *t = to;
        // It may have been another such name.
        if matches!(t, Type::Path(p) if self.0.contains_key(&p.path.segments[0].ident.to_string())) { self.visit_type_mut(t) }
    }
    /// `Graph::new()` is `BTreeMap::new()`.
    fn visit_expr_path_mut(&mut self, e: &mut ExprPath) {
        visit_mut::visit_expr_path_mut(self, e);
        self.first(&mut e.path)
    }
    fn visit_pat_tuple_struct_mut(&mut self, p: &mut PatTupleStruct) {
        visit_mut::visit_pat_tuple_struct_mut(self, p);
        self.first(&mut p.path)
    }
    fn visit_pat_struct_mut(&mut self, p: &mut PatStruct) {
        visit_mut::visit_pat_struct_mut(self, p);
        self.first(&mut p.path)
    }
    fn visit_expr_struct_mut(&mut self, e: &mut ExprStruct) {
        visit_mut::visit_expr_struct_mut(self, e);
        self.first(&mut e.path)
    }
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

/// Where a function came from that was a method: its type, its own name, what its implementation starts with, and its
/// source if that isn't the project's text. `shows` is the format that calls it, when it writes the value as text.
pub struct Method { pub of: String, pub of_trait: bool, pub name: String, pub head: String, pub code: Option<String>, pub shows: Option<&'static str>, pub generic: Option<ItemFn> }

/// Tokens with `self` as `this` and `Self` as the type. `named`: what the implementation says its own types are.
pub fn plainly(tokens: TokenStream, of: Option<&Ident>, named: &HashMap<String, TokenStream>) -> TokenStream {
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
    const KNOWN: [&str; 26] = ["Debug", "Add", "Sub", "Mul", "Div", "Rem", "Neg", "Not", "BitAnd", "BitOr", "BitXor", "Shl", "Shr", "AddAssign", "SubAssign", "MulAssign", "DivAssign",
        "RemAssign", "PartialEq", "Eq", "PartialOrd", "Ord", "From", "Default", "Display", "Index"];
    i.trait_.as_ref().is_some_and(|(_, t, _)| t.segments.last().is_some_and(|s| KNOWN.contains(&s.ident.to_string().as_str())))
}

/// Puts the methods of the file's own types next to its functions: `fn area(&self)` of `Shape` is `fn Shape_area(this: &Shape)`.
fn free_methods(file: &mut File, linked: &mut link::Linked, whole: &HashMap<usize, ItemImpl>) -> HashMap<String, Method> {
    let mut taken: HashSet<String> = file.items.iter().filter_map(|i| if let Item::Fn(f) = i { Some(f.sig.ident.to_string()) } else { None }).collect();
    let own: HashSet<String> = file.items.iter().filter_map(|i| match i {
        Item::Struct(s) if s.generics.params.is_empty() => Some(s.ident.to_string()),
        Item::Enum(e) if e.generics.params.is_empty() => Some(e.ident.to_string()),
        _ => None,
    }).collect();
    let (mut found, mut freed, mut inherent) = (HashMap::new(), vec![], HashSet::new());
    // `Self::Item` in what isn't the Iterator itself is what that says.
    let mut told: HashMap<String, Vec<(String, TokenStream, TokenStream)>> = HashMap::new();
    for (at, i) in file.items.iter().enumerate() {
        let Item::Impl(i @ ItemImpl { trait_: Some(_), .. }) = i else { continue };
        let types = |i: &ItemImpl| i.items.iter().filter_map(|x| if let ImplItem::Type(t) = x { Some((t.ident.to_string(), t.ty.to_token_stream())) } else { None }).collect::<Vec<_>>();
        for ((n, t), (_, w)) in types(i).into_iter().zip(types(whole.get(&at).unwrap_or(i))) { told.entry(type_name(&i.self_ty)).or_default().push((n, t, w)) }
    }
    // Those of the types themselves first.
    let (own_first, others): (Vec<usize>, Vec<usize>) = (0..file.items.len()).partition(|i| matches!(&file.items[*i], Item::Impl(i) if i.trait_.is_none()));
    for at in own_first.into_iter().chain(others) {
        let item = &mut file.items[at];
        let Item::Impl(i) = item else { continue };
        let on = match &*i.self_ty { Type::Reference(r) => &*r.elem, t => t };
        // `self` of `impl Write for &mut Page` is `&mut self` of `Page`.
        let handed = matches!(&*i.self_ty, Type::Reference(r) if r.mutability.is_some());
        let Type::Path(p) = on else { continue };
        let Some(of) = p.path.get_ident().cloned() else { continue };
        if is_test(&i.attrs) || !own.contains(&of.to_string()) || i.generics.params.iter().any(|g| !matches!(g, GenericParam::Lifetime(_))) { continue }
        if i.trait_.as_ref().is_some_and(|(_, t, _)| t.segments.last().is_some_and(|s| s.ident == "Clone")) { continue }
        let mut named: HashMap<String, TokenStream> = i.items.iter().filter_map(|x| if let ImplItem::Type(t) = x { Some((t.ident.to_string(), t.ty.to_token_stream())) } else { None }).collect();
        let text = i.to_token_stream().to_string();
        let others: Vec<(String, TokenStream, TokenStream)> = told.get(&of.to_string()).into_iter().flatten().filter(|(n, ..)| !named.contains_key(n) && text.contains(&format!("Self :: {n}"))).cloned().collect();
        named.extend(others.iter().map(|(n, t, _)| (n.clone(), t.clone())));
        // `type Output = Self;`.
        let named: HashMap<String, TokenStream> = named.into_iter().map(|(n, t)| (n, plainly(t, Some(&of), &HashMap::new()))).collect();
        let settled = whole.get(&at);
        let source = settled.unwrap_or(i).clone();
        let mut bare = source.generics.clone();
        if !source.self_ty.to_token_stream().to_string().contains('\'') { bare.params = bare.params.into_iter().filter(|p| !matches!(p, GenericParam::Lifetime(_))).collect(); }
        let more = link::methods_own(&source.self_ty, &mut bare);
        let (g, _, w) = bare.split_for_impl();
        let on = match &*source.self_ty { Type::Reference(r) => &*r.elem, t => t };
        let head = quote::quote!(impl #g #on #w).to_string();
        let shows = match i.trait_.as_ref().and_then(|(_, t, _)| t.segments.last()).map(|s| s.ident.to_string()).as_deref() { Some("Display") => Some("{}"), Some("Debug") => Some("{:?}"), _ => None };
        let written: HashMap<String, TokenStream> = source.items.iter().filter_map(|x| if let ImplItem::Type(t) = x { Some((t.ident.to_string(), t.ty.to_token_stream())) } else { None }).chain(others.into_iter().map(|(n, _, w)| (n, w))).collect();
        i.items.retain(|x| {
            let ImplItem::Fn(f) = x else { return true };
            let name = f.sig.ident.to_string();
            let free = format!("{of}_{name}");
            let mut sig = f.sig.clone();
            // It adds to a text that it is handed, whatever stands behind that.
            if shows.is_some() {
                let Some(FnArg::Typed(to)) = sig.inputs.iter_mut().nth(1) else { return true };
                *to.ty = parse_quote!(&mut String);
                sig.output = parse_quote!(-> std::result::Result<(), String>);
            }
            if let Some(FnArg::Receiver(r)) = sig.inputs.first() {
                if r.colon_token.is_some() || handed && r.reference.is_some() { return true }
                let own = match (&r.reference, &r.mutability) {
                    (None, _) if handed => parse_quote!(this: &mut #of),
                    (Some(_), Some(_)) => parse_quote!(this: &mut #of),
                    (Some(_), None) => parse_quote!(this: &#of),
                    (None, Some(_)) => parse_quote!(mut this: #of),
                    (None, None) => parse_quote!(this: #of),
                };
                sig.inputs[0] = own;
            }
            // A type's own method hides one of a trait that has its name.
            if i.trait_.is_some() && inherent.contains(&free) { return true }
            if is_test(&f.attrs) || taken.contains(&free) { return true }
            if i.trait_.is_none() { inherent.insert(free.clone()); }
            sig.ident = Ident::new(&free, f.sig.ident.span());
            let whole = ItemFn { attrs: f.attrs.clone(), vis: f.vis.clone(), sig, block: Box::new(f.block.clone()) };
            let Ok(whole) = syn::parse2::<ItemFn>(plainly(whole.to_token_stream(), Some(&of), &named)) else { return true };
            // As it is written, for other types than those that its type is taken for.
            let generic = settled.filter(|i| i.generics.params.iter().any(|p| matches!(p, GenericParam::Type(_)))).and_then(|i| {
                let ImplItem::Fn(f) = i.items.iter().find(|x| matches!(x, ImplItem::Fn(x) if x.sig.ident == f.sig.ident))? else { return None };
                let (mut sig, on) = (f.sig.clone(), &i.self_ty);
                if let Some(FnArg::Receiver(r)) = sig.inputs.first() {
                    let (m, by) = (&r.mutability, r.reference.is_some());
                    sig.inputs[0] = match (by, m) { (true, Some(_)) => parse_quote!(this: &mut #on), (true, None) => parse_quote!(this: &#on), (false, m) => parse_quote!(#m this: #on) };
                }
                let own = std::mem::replace(&mut sig.generics, i.generics.clone());
                link::add(&mut sig.generics, &own);
                sig.ident = Ident::new(&free, f.sig.ident.span());
                let block = &f.block;
                let mut g = syn::parse2::<ItemFn>(plainly(quote::quote!(#sig #block), Some(&Ident::new("Self", f.sig.ident.span())), &HashMap::new())).ok()?;
                Written(on).visit_item_fn_mut(&mut g);
                Some(g)
            });
            let code = (!named.is_empty() || !more.params.is_empty() || handed).then(|| {
                let f = source.items.iter().find_map(|x| match x { ImplItem::Fn(x) if x.sig.ident == f.sig.ident => Some(x), _ => None }).unwrap_or(f);
                let (mut sig, block) = (f.sig.clone(), &f.block);
                link::add(&mut sig.generics, &more);
                if let (true, Some(x @ FnArg::Receiver(_))) = (handed, sig.inputs.first_mut()) { *x = parse_quote!(&mut self) }
                plainly(quote::quote!(#sig #block), None, &written).to_string()
            });
            if at >= linked.own { if let Some(home) = linked.homes.get(&of.to_string()).cloned() { linked.homes.insert(free.clone(), format!("{home}_{name}")); } }
            taken.insert(free.clone());
            found.insert(free, Method { of: of.to_string(), of_trait: i.trait_.is_some(), name, head: head.clone(), code, shows, generic });
            freed.push(Item::Fn(whole));
            false
        });
    }
    file.items.extend(freed);
    found
}

/// Puts the constants of the file's own types next to its others: `Self::MOVES` in `impl Knight` is `Knight_MOVES`. Gives
/// back how they are written, by their new names.
fn free_constants(file: &mut File, text: &str, linked: &mut link::Linked, whole: &HashMap<usize, ItemImpl>) -> HashMap<String, String> {
    let mut out = HashMap::new();
    let (mut freed, mut others) = (vec![], vec![]);
    for (at, item) in file.items.iter().enumerate() {
        let Item::Impl(i) = item else { continue };
        let (true, Type::Path(p)) = (i.trait_.is_none() && i.generics.params.is_empty(), &*i.self_ty) else { continue };
        let Some(of) = p.path.get_ident() else { continue };
        for x in &i.items {
            let ImplItem::Const(c) = x else { continue };
            let name = format!("{of}_{}", c.ident);
            // One from another file has its paths changed, so it is written out from the copy.
            let own = if at < linked.own { source(text, c.const_token.span().join(c.semi_token.span()).unwrap()).to_string() } else { ImplItemConst { attrs: vec![], vis: Visibility::Inherited, ..c.clone() }.to_token_stream().to_string() };
            let (head, own) = match whole.get(&at) {
                Some(i) => {
                    let ((g, _, w), on) = (i.generics.split_for_impl(), &i.self_ty);
                    let first = i.items.iter().find_map(|x| match x { ImplItem::Const(x) if x.ident == c.ident => Some(ImplItemConst { attrs: vec![], vis: Visibility::Inherited, ..x.clone() }), _ => None });
                    (quote::quote!(impl #g #on #w).to_string(), first.to_token_stream().to_string())
                }
                None => (format!("impl {of}"), own),
            };
            let Ok(c) = parse2::<ItemConst>(plainly(quote::quote!(#c), Some(of), &HashMap::new())) else { continue };
            freed.push(Item::Const(ItemConst { ident: Ident::new(&name, c.ident.span()), ..c.clone() }));
            if at >= linked.own { if let Some(home) = linked.homes.get(&of.to_string()).cloned() { linked.homes.insert(name.clone(), format!("{home}_{}", c.ident)); } others.push(name.clone()) }
            out.insert(name, format!("{head} {{ pub {} }}", own.trim_start_matches("pub ")));
        }
    }
    if freed.is_empty() { return out }
    file.items.extend(freed);
    struct Paths<'a>(&'a HashMap<String, String>);
    impl VisitMut for Paths<'_> {
        fn visit_path_mut(&mut self, p: &mut Path0) {
            visit_mut::visit_path_mut(self, p);
            if p.segments.len() != 2 { return }
            let name = format!("{}_{}", p.segments[0].ident, p.segments[1].ident);
            if self.0.contains_key(&name) { *p = Ident::new(&name, p.segments[1].ident.span()).into() }
        }
    }
    Paths(&out).visit_file_mut(file);
    out.retain(|n, _| !others.contains(n));
    out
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
            Expr::Path(_) | Expr::Field(_) => Some((r.expr.as_ref().clone(), None)),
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

/// Puts another place where a name stands for one.
pub struct Element<'a>(pub &'a Ident, pub &'a Expr);

impl VisitMut for Element<'_> {
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        let own = |e: &Expr| ident(e).is_some_and(|i| i == *self.0);
        let to = self.1;
        match e {
            Expr::Unary(ExprUnary { op: UnOp::Deref(_), expr, .. }) if own(expr) => { *e = to.clone(); return }
            Expr::Call(c) => for a in &mut c.args { if own(a) { *a = parse_quote!(&mut #to) } },
            // Its own items can be changed in turn.
            Expr::ForLoop(f) if own(&f.expr) => *f.expr = parse_quote!(&mut #to),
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
    /// Whether any of the lists that are gone over is one whose items are changed.
    fn changes_items(&self, e: &Expr) -> bool {
        if self.list(e).is_some() { return true }
        let Expr::MethodCall(m) = e else { return false };
        ["enumerate", "zip", "skip", "take", "step_by", "rev"].iter().any(|n| m.method == n) && (self.changes_items(&m.receiver) || (m.method == "zip" && self.list(&m.args[0]).is_some()))
    }
    /// The same steps over the places. Each name of an item becomes that of its place, and `items` keeps what it stood for.
    fn places(&mut self, pat: &mut Pat, e: &Expr, items: &mut Vec<(Ident, Expr)>) -> Option<Expr> {
        if let Some(list) = self.list(e) {
            let Pat::Ident(name) = pat else { return None };
            let mut at = "at".to_string();
            let mut n = 1;
            while self.taken.contains(&at) { n += 1; at = format!("at{n}"); }
            self.taken.insert(at.clone());
            let new = Ident::new(&at, name.ident.span());
            items.push((std::mem::replace(&mut name.ident, new.clone()), parse_quote!(#list[#new])));
            return Some(parse_quote!((0..#list.len())));
        }
        let Expr::MethodCall(m) = e else { return None };
        let mut m = m.clone();
        match (m.method.to_string().as_str(), &mut *pat) {
            ("enumerate", Pat::Tuple(t)) if t.elems.len() == 2 => *m.receiver = self.places(&mut t.elems[1], &m.receiver, items)?,
            ("zip", Pat::Tuple(t)) if t.elems.len() == 2 => {
                if self.changes_items(&m.receiver) { *m.receiver = self.places(&mut t.elems[0], &m.receiver, items)? }
                if self.list(&m.args[0]).is_some() { m.args[0] = self.places(&mut t.elems[1], &m.args[0].clone(), items)? }
            }
            ("skip" | "take" | "step_by" | "rev", p) => *m.receiver = self.places(p, &m.receiver, items)?,
            _ => return None,
        }
        Some(Expr::MethodCall(m))
    }
    /// `for part in xs.chunks_mut(n) { .. }`: each part is a list of its own, which is put back.
    fn parts(&mut self, f: &ExprForLoop) -> Option<Expr> {
        let (over, counted) = match &*f.expr {
            Expr::MethodCall(m) if m.method == "enumerate" => (&*m.receiver, true),
            e => (e, false),
        };
        // `xs.as_chunks_mut::<3>().0` are all of these parts too.
        let exact: Expr;
        let over = match over {
            Expr::Field(ExprField { base, member: Member::Unnamed(Index { index: 0, .. }), .. }) => match &**base {
                Expr::MethodCall(m) if m.method == "as_chunks_mut" && m.args.is_empty() => {
                    let (xs, n) = (&m.receiver, m.turbofish.as_ref()?.args.first()?);
                    exact = parse_quote!(#xs.chunks_exact_mut(#n));
                    &exact
                }
                _ => return None,
            },
            e => e,
        };
        let Expr::MethodCall(m) = over else { return None };
        let whole = m.method == "chunks_exact_mut";
        if !whole && m.method != "chunks_mut" { return None }
        // Nothing may leave before the part is back.
        struct Leaves(bool);
        impl<'a> Visit<'a> for Leaves {
            fn visit_expr_return(&mut self, _: &'a ExprReturn) { self.0 = true }
            fn visit_expr_break(&mut self, _: &'a ExprBreak) { self.0 = true }
            fn visit_expr_continue(&mut self, _: &'a ExprContinue) { self.0 = true }
            fn visit_expr_try(&mut self, _: &'a ExprTry) { self.0 = true }
        }
        let mut leaves = Leaves(false);
        leaves.visit_block(&f.body);
        let (count, part) = match &*f.pat {
            Pat::Ident(p) if !counted => (None, p.ident.clone()),
            Pat::Tuple(t) if counted && t.elems.len() == 2 => match &t.elems[1] { Pat::Ident(p) => (Some(t.elems[0].clone()), p.ident.clone()), _ => return None },
            _ => return None,
        };
        if leaves.0 || f.label.is_some() { return None }
        let (list, n, mut body) = (&m.receiver, &m.args[0], f.body.stmts.clone());
        // More comes after its last line.
        if let Some(Stmt::Expr(_, end @ None)) = body.last_mut() { *end = Some(Default::default()) }
        let first: Option<Stmt> = count.map(|p| parse_quote!(let #p = at;));
        let times: Expr = if whole { parse_quote!(#list.len() / size) } else { parse_quote!(#list.len().div_ceil(size)) };
        Some(parse_quote!({
            let size: usize = #n;
            for at in 0..#times {
                #first
                let from = at * size;
                let to = (from + size).min(#list.len());
                let mut #part = #list[from..to].to_vec();
                #(#body)*
                #list[from..to].copy_from_slice(&#part);
            }
        }))
    }
    fn change(&mut self, pat: &mut Pat, over: &Expr, body: &mut Block) -> Option<Expr> {
        if !self.changes_items(over) { return None }
        let (mut new, mut items) = (pat.clone(), vec![]);
        let over = self.places(&mut new, over, &mut items)?;
        *pat = new;
        for (old, item) in &items { Element(old, item).visit_block_mut(body) }
        // A plain range needs no brackets.
        Some(match over { Expr::Paren(p) => *p.expr, e => e })
    }
}

impl VisitMut for Loops {
    fn visit_item_mut(&mut self, _: &mut Item) {}
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        if let Expr::MethodCall(m) = e {
            if let (true, [Expr::Closure(c)]) = (m.method == "for_each", &m.args.iter().cloned().collect::<Vec<_>>()[..]) {
                if let (true, true) = (c.inputs.len() == 1, self.changes_items(&m.receiver)) {
                    let (p, over, body) = (&c.inputs[0], &m.receiver, &c.body);
                    *e = parse_quote!(for #p in #over { #body; });
                }
            }
        }
        if let Expr::ForLoop(f) = e { if let Some(new) = self.parts(f) { *e = new } }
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
                if let Some(home) = homes.get(&f.sig.ident.to_string()).cloned() { homes.insert(g.sig.ident.to_string(), format!("{}.{}", home.rsplit_once('.').unwrap().0, g.sig.ident)); }
                inner.push(g.clone());
                false
            }
            _ => true,
        });
    }
    file.items.extend(inner.into_iter().map(Item::Fn));
}

/// `fn relu(xs: &mut Vec<f32>) -> &mut Vec<f32>` that gives back the very reference it was handed gives nothing.
fn own_reference(f: &mut ItemFn) {
    struct Returns<'a>(&'a Ident, bool);
    impl VisitMut for Returns<'_> {
        fn visit_expr_closure_mut(&mut self, _: &mut ExprClosure) {}
        fn visit_item_mut(&mut self, _: &mut Item) {}
        fn visit_expr_return_mut(&mut self, r: &mut ExprReturn) {
            if r.expr.as_ref().and_then(|e| ident(e)).is_some_and(|i| i == *self.0) { r.expr = None } else { self.1 = false }
        }
    }
    let ReturnType::Type(_, t) = &f.sig.output else { return };
    let Type::Reference(TypeReference { mutability: Some(_), elem, .. }) = &**t else { return };
    let mut given = f.sig.inputs.iter().filter_map(|a| match a {
        FnArg::Typed(PatType { pat, ty, .. }) => match (&**pat, &**ty) { (Pat::Ident(p), Type::Reference(r)) if r.mutability.is_some() => Some((p.ident.clone(), r.elem.clone())), _ => None },
        _ => None,
    });
    let (Some((name, of)), None) = (given.next(), given.next()) else { return };
    if of.to_token_stream().to_string() != elem.to_token_stream().to_string() { return }
    let mut b = (*f.block).clone();
    if !matches!(b.stmts.last(), Some(Stmt::Expr(e, None)) if ident(e).is_some_and(|i| i == name)) { return }
    b.stmts.pop();
    let mut returns = Returns(&name, true);
    returns.visit_block_mut(&mut b);
    if !returns.1 { return }
    *f.block = b;
    f.sig.output = ReturnType::Default;
}

fn changed(f: &ItemFn) -> Vec<usize> {
    f.sig.inputs.iter().enumerate().filter(|(_, a)| matches!(a, FnArg::Typed(a) if matches!(&*a.ty, Type::Reference(r) if r.mutability.is_some()))).map(|(i, _)| i).collect()
}

/// Whether all references in what `f` gives are to what its arguments refer to in turn, `Option<&'a T>` for a `&mut Iter<'a, T>`,
/// and not to what it changes.
fn lasts_longer(f: &ItemFn, t: &Type) -> bool {
    struct Named(HashSet<String>, bool);
    impl<'a> Visit<'a> for Named {
        fn visit_type_reference(&mut self, r: &'a TypeReference) {
            match &r.lifetime { Some(l) if r.mutability.is_none() => drop(self.0.insert(l.ident.to_string())), _ => self.1 = false }
            syn::visit::visit_type_reference(self, r);
        }
    }
    let mut named = Named(HashSet::new(), true);
    named.visit_type(t);
    let own = f.sig.inputs.iter().filter_map(|a| match a { FnArg::Typed(PatType { ty, .. }) => if let Type::Reference(TypeReference { mutability: Some(_), lifetime, .. }) = &**ty { Some(lifetime.as_ref().map(|l| l.ident.to_string())) } else { None }, _ => None });
    // Without a name it is another one than all that have one.
    named.1 && !named.0.contains("_") && own.flatten().all(|l| !named.0.contains(&l))
}

/// What `plain` found: see the fields of `Module`.
/// `args`: what the file has for the type parameters of each generic type, by where that lives.
/// `lifetimes`: the types that have those, and how many.
pub struct Plain { pub args: Args, pub lifetimes: HashMap<String, usize>, pub changes: HashMap<String, Changes>, pub methods: HashMap<String, Method>, pub made: HashMap<String, Made>, pub constants: HashMap<String, String>, pub generic: HashMap<String, ItemFn> }

/// `args`: what the whole project has for the type parameters of its generic types.
pub fn plain(file: &mut File, name: &str, text: &str, linked: &mut link::Linked, args: &Args) -> Plain {
    safe::check(file);
    let mut aliases = Aliases::of(file);
    if !aliases.1.is_empty() { aliases.visit_file_mut(file) }
    let (own, parts) = traits(file);
    if !parts.2.is_empty() { Put(&parts).visit_file_mut(file) }
    let (lifetimes, lasting) = settle_lifetimes(file);
    let (mut made, mut whole) = settle_types(file, &own, &|n| args.get(linked.homes.get(n).unwrap_or(&format!("{name}.{n}"))).cloned());
    if !made.is_empty() { Taken(&made).visit_file_mut(file) }
    whole.extend(lasting);
    listed(file, &mut made, &mut linked.homes, Some(&mut whole));
    for i in whole.values().filter(|i| i.trait_.is_some()) { if let Some(m) = made.get_mut(&type_name(&i.self_ty)) { m.impls.push(i.clone()) } }
    let methods = free_methods(file, linked, &whole);
    let constants = free_constants(file, text, linked, &whole);
    lift(file, &mut linked.homes);
    let (mut all, mut generic) = (BTreeMap::new(), HashMap::new());
    for item in &mut file.items {
        let Item::Fn(f) = item else { continue };
        let before = f.sig.generics.params.iter().any(|p| matches!(p, GenericParam::Type(_))).then(|| f.clone());
        whole_numbers(f, &own);
        if !parts.0.is_empty() { for _ in 0..2 { parts.visit_function(f) } }
        if let Some(f) = before { generic.insert(f.sig.ident.to_string(), f); }
        if !made.is_empty() { Taken(&made).visit_item_fn_mut(f) }
        own_reference(f);
        let at = changed(f);
        let named = f.sig.inputs.iter().all(|a| matches!(a, FnArg::Typed(a) if matches!(&*a.pat, Pat::Ident(_))));
        if !at.is_empty() && named && !matches!(&f.sig.output, ReturnType::Type(_, t) if has_reference(ok_type(t).unwrap_or(t)) && !lasts_longer(f, t)) {
            all.insert(f.sig.ident.to_string(), (at, matches!(f.sig.output, ReturnType::Type(..))));
        }
    }
    for (name, m) in &methods { if let Some(f) = &m.generic { generic.insert(name.clone(), f.clone()); } }
    let (mut found, simple) = (Args::new(), simple(file));
    for item in &file.items {
        let Some((of, g)) = generics(item) else { continue };
        if g.params.is_empty() && !made.contains_key(&of.to_string()) { continue }
        let mut used = Used(of.to_string(), made.get(&of.to_string()).filter(|m| m.used).map(|m| m.args.clone()).into_iter().collect(), &simple);
        file.items.iter().filter(|i| matches!(i, Item::Fn(_) | Item::Struct(_) | Item::Enum(_))).for_each(|i| used.visit_item(i));
        for t in used.1.iter_mut().flatten() { Full(&made).visit_type_mut(t) }
        found.insert(linked.homes.get(&of.to_string()).cloned().unwrap_or(format!("{name}.{of}")), used.1);
    }
    listed(file, &mut made, &mut linked.homes, None);
    Belonging::of(file, &made).visit_file_mut(file);
    // Those that change what they are handed are read the same way as the others.
    generic.retain(|_, f| {
        let at = changed(f);
        if at.is_empty() { return true }
        let lists = f.sig.inputs.iter().enumerate().filter_map(|(i, a)| match a { FnArg::Typed(PatType { pat, .. }) if at.contains(&i) => if let Pat::Ident(p) = &**pat { Some(p.ident.to_string()) } else { None }, _ => None }).collect();
        let mut taken = Names(HashSet::new());
        taken.visit_item_fn(f);
        Loops { lists, taken: taken.0 }.visit_block_mut(&mut f.block);
        move_calls(&mut f.block, &all)
    });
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
    Plain { lifetimes, args: found, changes: out, methods, made, constants, generic }
}
