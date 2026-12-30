//! `trees`: function bodies as typed trees, for `draft`. See ../../README.md.
//!
//! There is no type checker to ask, so the types are worked out here the way the compiler does it: every
//! expression gets a type, equal ones are unified, and a number without any other hint is an i32 or f64. That
//! only holds when everything in the function was understood, so anything unknown refuses the whole function.
//! A reference counts as the value it points to: while it lives, nothing else can change that value.
use super::*;

type Out<T> = std::result::Result<T, String>;

#[derive(Clone, Debug, PartialEq)]
enum Ty {
    Var(usize),
    Num(&'static str),
    Bool,
    Char,
    Str,
    Unit,
    Never,
    Order,
    /// The value inside an `Err`, of which only its being there can be compared.
    Fault,
    List(Box<Ty>),
    Maybe(Box<Ty>),
    Outcome(Box<Ty>),
    Iter(Box<Ty>),
    Range(Box<Ty>),
    /// Hashed or sorted.
    Set(bool, Box<Ty>),
    Map(bool, Box<Ty>, Box<Ty>),
    Tuple(Vec<Ty>),
    /// A struct of the module, an enum without values, and one with them.
    Record(String),
    Choice(String),
    Union(String),
    /// What holds a type that contains itself.
    Own(Box<Ty>),
    /// What a binary search gives: a place, and whether it is there or would be.
    Search,
    /// A BinaryHeap, and `Reverse`, which only turns the order round.
    Heap(Box<Ty>),
    Flip(Box<Ty>),
    /// A function that was handed over.
    Func(Vec<Ty>, Box<Ty>),
}
use Ty::*;

/// What changes the part of a list that it is called on, and gives nothing.
const IN_PLACE: [&str; 13] = ["sort", "sort_unstable", "sort_by", "sort_unstable_by", "sort_by_key", "sort_unstable_by_key", "reverse", "fill", "swap", "rotate_left", "rotate_right",
    "copy_from_slice", "clone_from_slice"];

/// What an iterator has and a list doesn't.
const WHOLE_ITERATOR: [&str; 32] = ["map", "filter", "filter_map", "flat_map", "flatten", "take_while", "skip_while", "enumerate", "rev", "take", "skip", "step_by", "zip", "sum", "product", "count", "min", "max", "min_by", "max_by",
    "min_by_key", "max_by_key", "reduce", "fold", "for_each", "collect", "partition", "unzip", "fuse", "peekable", "cloned", "rfold"];

/// Marks a source whose items come in no order.
const UNORDERED: &str = "unordered";

#[derive(Clone, Copy, PartialEq)]
enum Hint { Any, Whole, Real }

#[derive(Clone, Debug)]
struct Node { k: &'static str, v: String, t: Ty, a: Vec<Node> }

fn node(k: &'static str, v: impl Into<String>, t: Ty, a: Vec<Node>) -> Node { Node { k, v: v.into(), t, a } }
fn member_name(m: &Member) -> String { match m { Member::Named(n) => n.to_string(), Member::Unnamed(i) => format!("f{}", i.index) } }
/// A method call of its own, for what is written out as other steps.
fn m_of(name: &str, args: &[&Expr]) -> ExprMethodCall { let name = Ident::new(name, Span::call_site()); parse_quote!(x.#name(#(#args),*)) }
fn boxed(t: &Ty) -> Box<Ty> { Box::new(t.clone()) }
fn no<T>(why: impl Into<String>) -> Out<T> { Err(why.into()) }

const WHOLE: [&str; 12] = ["i8", "i16", "i32", "i64", "isize", "u8", "u16", "u32", "u64", "usize", "i128", "u128"];
fn number(name: &str) -> Option<Ty> { WHOLE.iter().chain(&["f32", "f64"]).find(|n| **n == name).map(|n| Num(n)) }
fn is_whole(t: &Ty) -> bool { matches!(t, Num(n) if !n.starts_with('f')) }
fn is_real(t: &Ty) -> bool { matches!(t, Num(n) if n.starts_with('f')) }
fn size() -> Ty { Num("usize") }

/// What a variable stands for. `alias` is a place in another one, for `let row = &mut grid[i]`.
#[derive(Clone)]
struct Local { name: String, t: Ty, fixed: bool, alias: Option<Node>, closure: Option<std::rc::Rc<Kept>> }

/// A closure in a variable: it is written out where it is called, with the names it could see.
struct Kept { code: ExprClosure, takes: Vec<Ty>, locals: Vec<HashMap<String, Local>> }

struct Walk<'a> {
    /// How many expressions this one is in.
    deep: usize,
    /// What the call with these arguments has to give, where only that tells the form of a generic type.
    wanted: Option<(String, Type)>,
    changes: &'a HashMap<String, crate::plain::Changes>,
    methods: &'a HashMap<String, crate::plain::Method>,
    generic: &'a HashMap<String, ItemFn>,
    scope: &'a Scope,
    file: &'a File,
    module: &'a str,
    vars: Vec<(Option<Ty>, Hint)>,
    locals: Vec<HashMap<String, Local>>,
    used: HashSet<String>,
    returns: Ty,
    /// How many closures we are in; `return` and `?` mean something else there.
    closures: usize,
    loops: Vec<String>,
    /// For every loop, the variable for the value that its `break`s give, when it is a `loop`.
    results: Vec<Option<(String, Ty)>>,
    constants: Vec<(String, Local, Node)>,
    /// The enums whose variants have been brought in by `use Shape::*`.
    opened: Vec<String>,
    /// The arguments that are named once, in a function without loops.
    once: HashSet<String>,
    /// Names that a pattern gave to a part of a value. A change through one would change the value, which a copy doesn't.
    held: HashSet<String>,
    /// Names of places that `spot` made up, which nothing changes.
    places: HashSet<String>,
    /// The parameters that were references to something that can be changed.
    handed: Vec<String>,
    /// The generic functions that are being written out.
    writing: Vec<String>,
    /// The type of the errors that the function gives.
    fault: Option<Type>,
    /// The function that is drafted, and what it needs next to it.
    root: String,
    parts: std::rc::Rc<std::cell::RefCell<Vec<parts::Part>>>,
    /// The generic types of the project, and those that parts have for other types.
    made: &'a HashMap<String, crate::plain::Made>,
    special: std::rc::Rc<std::cell::RefCell<Vec<parts::Special>>>,
    /// Calls of a trait's function that wait for the type that they give.
    later: Vec<(Type, String, Ty, Vec<Ty>)>,
}

mod parts;

impl Walk<'_> {
    fn place(&self, name: &str) -> String { self.scope.place(self.module, name) }

    fn var(&mut self, hint: Hint) -> Ty { self.vars.push((None, hint)); Var(self.vars.len() - 1) }

    fn see(&self, t: &Ty) -> Ty {
        let mut t = t.clone();
        while let Var(i) = t {
            match &self.vars[i].0 { Some(x) => t = x.clone(), None => break }
        }
        t
    }

    fn holds(&self, t: &Ty, i: usize) -> bool {
        match self.see(t) {
            Var(j) => i == j,
            List(x) | Maybe(x) | Outcome(x) | Iter(x) | Range(x) | Set(_, x) | Own(x) | Heap(x) | Flip(x) => self.holds(&x, i),
            Map(_, k, v) => self.holds(&k, i) || self.holds(&v, i),
            Tuple(all) => all.iter().any(|x| self.holds(x, i)),
            _ => false,
        }
    }

    fn same(&mut self, a: &Ty, b: &Ty) -> Out<()> {
        let (a, b) = (self.see(a), self.see(b));
        match (&a, &b) {
            _ if a == b => Ok(()),
            (Never, _) | (_, Never) => Ok(()),
            (Var(i), Var(j)) => {
                let (x, y) = (self.vars[*i].1, self.vars[*j].1);
                if x != Hint::Any && y != Hint::Any && x != y { return no("types that don't fit") }
                if x == Hint::Any { self.vars[*i].0 = Some(b.clone()) } else { self.vars[*j].0 = Some(a.clone()) }
                Ok(())
            }
            (Var(i), t) | (t, Var(i)) => {
                let fine = match self.vars[*i].1 { Hint::Any => !self.holds(t, *i), Hint::Whole => is_whole(t), Hint::Real => is_real(t) };
                if !fine { return no("types that don't fit") }
                self.vars[*i].0 = Some((*t).clone());
                Ok(())
            }
            (List(x), List(y)) | (Own(x), Own(y)) | (Heap(x), Heap(y)) | (Flip(x), Flip(y)) | (Maybe(x), Maybe(y)) | (Outcome(x), Outcome(y)) | (Iter(x), Iter(y)) | (Range(x), Range(y)) => self.same(x, y),
            (Set(s, x), Set(r, y)) if s == r => self.same(x, y),
            (Map(s, k, v), Map(r, l, w)) if s == r => { self.same(k, l)?; self.same(v, w) }
            (Tuple(x), Tuple(y)) if x.len() == y.len() => {
                for (x, y) in x.iter().zip(y) { self.same(x, y)? }
                Ok(())
            }
            _ => no("types that don't fit"),
        }
    }

    /// The type's name for Blood's side; `char`, `Result` and the two kinds of maps and sets stay apart there.
    fn text(&self, t: &Ty) -> Out<String> {
        Ok(match self.see(t) {
            Var(i) => match self.vars[i].1 { Hint::Whole => "i32".into(), Hint::Real => "f64".into(), Hint::Any => return no("a value whose type isn't clear") },
            Num("usize") => "u64".into(),
            Num("isize") => "i64".into(),
            Num(n) => n.into(),
            Bool => "bool".into(),
            Char => "char".into(),
            Str => "str".into(),
            Unit => "()".into(),
            Never => "!".into(),
            Order => "Ordering".into(),
            Search => "Search".into(),
            Fault => "error".into(),
            List(x) => format!("Vec<{}>", self.text(&x)?),
            Maybe(x) => format!("Option<{}>", self.text(&x)?),
            Outcome(x) => format!("Result<{}>", self.text(&x)?),
            Iter(x) => format!("Iter<{}>", self.text(&x)?),
            Range(x) => format!("Range<{}>", self.text(&x)?),
            Set(sorted, x) => format!("{}<{}>", if sorted { "SortedSet" } else { "Set" }, self.text(&x)?),
            Map(sorted, k, v) => format!("{}<{}, {}>", if sorted { "Sorted" } else { "Map" }, self.text(&k)?, self.text(&v)?),
            Record(n) | Union(n) => self.place(&n),
            Choice(_) => "str".into(),
            Own(x) => format!("Box<{}>", self.text(&x)?),
            Heap(x) => format!("Heap<{}>", self.text(&x)?),
            Flip(x) => format!("Reverse<{}>", self.text(&x)?),
            Func(takes, gives) => format!("fn({}) -> {}", takes.iter().map(|x| self.text(x)).collect::<Out<Vec<_>>>()?.join(", "), self.text(&gives)?),
            Tuple(all) => format!("({})", all.iter().map(|x| self.text(x)).collect::<Out<Vec<_>>>()?.join(", ")),
        })
    }

    fn json(&self, n: &Node) -> Out<Value> {
        // Statements, patterns and closures have no type of their own.
        let t = if n.k.starts_with('p') && n.k.len() > 1 && n.k != "panic" && n.k != "pbind" || n.k == "fn" || n.k == "error" { String::new() } else { self.text(&n.t)? };
        Ok(json!({"k": n.k, "v": n.v, "t": t, "a": n.a.iter().map(|x| self.json(x)).collect::<Out<Vec<_>>>()?}))
    }

    fn ty(&mut self, t: &Type) -> Out<Ty> {
        match t {
            Type::Paren(p) => self.ty(&p.elem),
            Type::Group(g) => self.ty(&g.elem),
            Type::Reference(r) if r.mutability.is_some() => no("a reference that can change its value"),
            Type::Reference(r) => self.ty(&r.elem),
            Type::Slice(s) => Ok(List(Box::new(self.ty(&s.elem)?))),
            Type::Array(s) => Ok(List(Box::new(self.ty(&s.elem)?))),
            Type::BareFn(f) => {
                let ReturnType::Type(_, gives) = &f.output else { return no("a function that gives nothing") };
                Ok(Func(f.inputs.iter().map(|a| self.ty(&a.ty)).collect::<Out<_>>()?, Box::new(self.ty(gives)?)))
            }
            Type::Infer(_) => Ok(self.var(Hint::Any)),
            Type::Never(_) => Ok(Never),
            Type::Tuple(t) if t.elems.is_empty() => Ok(Unit),
            Type::Tuple(t) if t.elems.len() > 1 => Ok(Tuple(t.elems.iter().map(|e| self.ty(e)).collect::<Out<_>>()?)),
            Type::Path(p) if p.qself.is_none() => {
                let name = type_name(t);
                if p.path.segments.len() == 1 && (self.scope.types.contains(&name) || self.item(&name).is_some()) {
                    return match self.item(&name) {
                        Some(Item::Type(a)) => self.ty(&a.ty),
                        Some(Item::Struct(_)) => Ok(Record(name)),
                        Some(Item::Enum(e)) => Ok(if carries(&e) { Union(name) } else { Choice(name) }),
                        _ => no(format!("the type {name}")),
                    };
                }
                let inner = arguments(t).into_iter().map(|x| self.ty(x)).collect::<Vec<_>>();
                let given = |i: usize| inner.get(i).cloned().unwrap_or_else(|| no(format!("the type {name}")));
                // `io::Result` says itself where it is from.
                let foreign = p.path.segments.len() == 1 && self.scope.imports.get(&name).is_some_and(|p| !is_std(p));
                if foreign { return no(format!("the type {name}")) }
                match name.as_str() {
                    "bool" => Ok(Bool),
                    "char" => Ok(Char),
                    "str" | "String" => Ok(Str),
                    "Ordering" => Ok(Order),
                    "BinaryHeap" => Ok(Heap(Box::new(given(0)?))),
                    "Reverse" => Ok(Flip(Box::new(given(0)?))),
                    "Range" => Ok(Range(Box::new(given(0)?))),
                    "Vec" | "VecDeque" | "LinkedList" | "IntoIter" | "Iter" => Ok(List(Box::new(given(0)?))),
                    // An iterator that is kept, handed over or given back is the list of what is left.
                    "Fuse" | "Peekable" | "Rev" | "Cloned" | "Copied" | "Skip" | "Take" | "StepBy" | "Chain" => match given(0)? { List(x) => Ok(List(x)), _ => no(format!("the type {name}")) },
                    "Enumerate" => match given(0)? { List(x) => Ok(List(Box::new(Tuple(vec![size(), *x])))), _ => no(format!("the type {name}")) },
                    "Zip" => match (given(0)?, given(1)?) { (List(x), List(y)) => Ok(List(Box::new(Tuple(vec![*x, *y])))), _ => no(format!("the type {name}")) },
                    // A text or list that is borrowed or not.
                    "Cow" => given(0),
                    // A box can't be told from what is in it, and neither can a shared value that nothing changes.
                    // Only a type that contains itself keeps it.
                    "Box" | "Rc" | "Arc" => { let x = given(0)?; Ok(if self.scope.boxed(arguments(t)[0]) { Own(Box::new(x)) } else { x }) }
                    "Option" => Ok(Maybe(Box::new(given(0)?))),
                    "Result" => Ok(Outcome(Box::new(given(0)?))),
                    "HashSet" | "BTreeSet" if inner.len() == 1 => Ok(Set(name == "BTreeSet", Box::new(given(0)?))),
                    "HashMap" | "BTreeMap" if inner.len() == 2 => Ok(Map(name == "BTreeMap", Box::new(given(0)?), Box::new(given(1)?))),
                    n if n.starts_with("NonZero") => number(&n[7..].to_lowercase()).ok_or(format!("the type {n}")),
                    n => number(n).map_or_else(|| no(format!("the type {n}")), Ok),
                }
            }
            Type::ImplTrait(i) => {
                let of = i.bounds.iter().find_map(|b| match b { TypeParamBound::Trait(t) => t.path.segments.last().filter(|s| s.ident == "Iterator" || s.ident == "DoubleEndedIterator"), _ => None });
                let item = of.and_then(|s| match &s.arguments { PathArguments::AngleBracketed(a) => a.args.iter().find_map(|a| if let GenericArgument::AssocType(x) = a { Some(x.ty.clone()) } else { None }), _ => None });
                match item { Some(t) => Ok(List(Box::new(self.ty(&t)?))), None => no("a type of this form") }
            }
            _ => no("a type of this form"),
        }
    }

    // Variables.

    fn unique(&mut self, name: &str) -> String {
        let name = name.trim_start_matches("r#");
        let taken = ["std", "rust", "paint", "app"].contains(&name) || name == super::Path::new(self.module).file_name().map_or("", |f| f.to_str().unwrap_or(""));
        let mut out = name.to_string();
        let mut n = 2;
        while (taken && n == 2 && out == name) || !self.used.insert(out.clone()) { out = format!("{name}_{n}"); n += 1 }
        out
    }

    fn bind(&mut self, name: &str, t: &Ty, fixed: bool) -> String {
        let unique = self.unique(name);
        self.locals.last_mut().unwrap().insert(name.into(), Local { name: unique.clone(), t: t.clone(), fixed, alias: None, closure: None });
        unique
    }

    fn local(&self, name: &str) -> Option<&Local> { self.locals.iter().rev().find_map(|s| s.get(name)) }

    fn within<T>(&mut self, f: impl FnOnce(&mut Self) -> Out<T>) -> Out<T> {
        self.locals.push(HashMap::new());
        let out = f(self);
        self.locals.pop();
        out
    }

    // Patterns.

    /// The enum and the variant that a path names: `Shape::Circle`, or `Circle` where all are brought in.
    fn variant(&self, p: &Path0) -> Option<(Ty, Variant)> {
        let parts: Vec<String> = p.segments.iter().map(|s| s.ident.to_string()).collect();
        let (from, name) = match &parts[..] { [of, name] => (vec![of.clone()], name), [name] => (self.opened.clone(), name), _ => return None };
        from.into_iter().find_map(|mut of| {
            while let Some(Item::Type(t)) = self.scope.data.get(&of) { of = type_name(&t.ty) }
            let Some(Item::Enum(e)) = self.scope.data.get(&of) else { return None };
            let v = e.variants.iter().find(|v| v.ident == name)?;
            Some((if carries(e) { Union(of) } else { Choice(of) }, v.clone()))
        })
    }

    /// The patterns for the fields of a variant, by their places.
    fn inside_variant<'p>(&mut self, v: &Variant, all: impl Iterator<Item = (usize, &'p Pat)>) -> Out<Node> {
        let mut a = vec![];
        for (i, p) in all {
            let f = v.fields.iter().nth(i).ok_or("a pattern of this form")?;
            let t = self.ty(&f.ty)?;
            a.push(node("with", field_name(i, f), t.clone(), vec![self.pattern(p, &t)?]));
        }
        Ok(node("pvariant", v.ident.to_string(), Unit, a))
    }

    /// A pattern that takes a value apart. Only a reference to a part can be changed through a name without `mut`.
    fn apart(&mut self, p: &Pat, t: &Ty) -> Out<Node> {
        let before = self.used.clone();
        let out = self.pattern(p, t)?;
        self.held.extend(self.locals.last().unwrap().values().filter(|l| l.fixed && !before.contains(&l.name)).map(|l| l.name.clone()));
        Ok(out)
    }

    fn outside(&self, n: &Node) -> Out<()> {
        let mut root = n;
        while matches!(root.k, "index" | "field" | "entry" | "slice" | "first" | "unbox") { root = &root.a[0] }
        if root.k == "name" && self.held.contains(&root.v) { no("a change through a pattern") } else { Ok(()) }
    }

    fn pattern(&mut self, p: &Pat, t: &Ty) -> Out<Node> {
        if let Some(new) = self.of_form(p, t) { return self.pattern(&new, t) }
        let t = &self.see(t);
        let parts = |w: &mut Self, all: &punctuated::Punctuated<Pat, Token![,]>, of: &[Ty]| -> Out<Vec<Node>> {
            if all.len() != of.len() { return no("a pattern with ..") }
            all.iter().zip(of).map(|(p, t)| w.pattern(p, t)).collect()
        };
        match p {
            Pat::Wild(_) => Ok(node("pany", "", Unit, vec![])),
            Pat::Paren(p) => self.pattern(&p.pat, t),
            Pat::Reference(r) if r.mutability.is_none() => self.pattern(&r.pat, t),
            Pat::Type(p) => { let said = self.ty(&p.ty)?; self.same(&said, t)?; self.pattern(&p.pat, &said) }
            Pat::Ident(i) => {
                let name = i.ident.to_string();
                if i.by_ref.is_some() && i.mutability.is_some() { return no("ref mut") }
                if i.subpat.is_none() && i.by_ref.is_none() && i.mutability.is_none() {
                    if name == "None" { let x = self.var(Hint::Any); self.same(t, &Maybe(Box::new(x)))?; return Ok(node("pnone", "", Unit, vec![])) }
                    if self.scope.constants.contains(&name) {
                        let c = self.constant(&name)?;
                        self.same(&c.t, t)?;
                        return Ok(node("plit", "", Unit, vec![c]));
                    }
                    if self.variant(&i.ident.clone().into()).is_some() { return self.pattern(&Pat::Path(ExprPath { attrs: vec![], qself: None, path: i.ident.clone().into() }), t) }
                    if self.full(&[name.clone()]).iter().rev().nth(1).is_some_and(|of| of == "Ordering") { return self.pattern(&Pat::Path(ExprPath { attrs: vec![], qself: None, path: i.ident.clone().into() }), t) }
                    // Perhaps something that was brought in, and not a new variable.
                    if name.starts_with(char::is_uppercase) { return no(format!("the pattern {name}")) }
                }
                let sub = i.subpat.as_ref().map(|(_, p)| self.pattern(p, t)).transpose()?;
                let unique = self.bind(&name, t, i.mutability.is_none());
                Ok(node("pbind", unique, t.clone(), sub.into_iter().collect()))
            }
            Pat::Tuple(all) => {
                let of: Vec<Ty> = match t { Tuple(x) => x.clone(), _ => all.elems.iter().map(|_| self.var(Hint::Any)).collect() };
                self.same(t, &Tuple(of.clone()))?;
                Ok(node("ptuple", "", Unit, parts(self, &all.elems, &of)?))
            }
            Pat::TupleStruct(s) if self.variant(&s.path).is_some() => {
                let (of, v) = self.variant(&s.path).unwrap();
                self.same(t, &of)?;
                if let Choice(_) = of { return no("a pattern of this form") }
                let rest = s.elems.iter().position(|p| matches!(p, Pat::Rest(_))).unwrap_or(s.elems.len());
                // What comes after `..` counts from the end.
                let skipped = (v.fields.len() + 1).saturating_sub(s.elems.len());
                self.inside_variant(&v, s.elems.iter().enumerate().filter(|(i, _)| *i != rest).map(|(i, p)| (if i < rest { i } else { i - 1 + skipped }, p)))
            }
            Pat::TupleStruct(s) => {
                let name = s.path.segments.last().unwrap().ident.to_string();
                if let Some(fields) = self.in_order(&name) {
                    self.same(t, &Record(name))?;
                    if s.elems.len() != fields.len() { return no("a pattern with ..") }
                    let mut a = vec![];
                    for (p, (name, t)) in s.elems.iter().zip(fields) { let t = self.ty(&t)?; a.push(node("with", name, t.clone(), vec![self.pattern(p, &t)?])) }
                    return Ok(node("precord", "", Unit, a));
                }
                let x = self.var(Hint::Any);
                if (name == "Ok" || name == "Err") && s.elems.len() == 1 && *t == Search {
                    let there = node("plit", "", Unit, vec![node("bool", (name == "Ok").to_string(), Bool, vec![])]);
                    return Ok(node("ptuple", "", Unit, vec![there, self.pattern(&s.elems[0], &size())?]));
                }
                if name == "Reverse" && s.elems.len() == 1 {
                    self.same(t, &Flip(boxed(&x)))?;
                    return self.pattern(&s.elems[0], &x);
                }
                let (k, of, inner) = match name.as_str() {
                    "Some" => ("psome", Maybe(boxed(&x)), x),
                    "Ok" => ("psome", Outcome(boxed(&x)), x),
                    "Err" => ("pnone", Outcome(boxed(&x)), Fault),
                    _ => return no(format!("the pattern {name}(..)")),
                };
                self.same(t, &of)?;
                let inside = parts(self, &s.elems, &[inner])?;
                if name == "Err" {
                    if !matches!(inside[0].k, "pany" | "pbind") { return no("a look into an error") }
                    return Ok(node("pnone", "", Unit, vec![]));
                }
                Ok(node(k, "", Unit, inside))
            }
            Pat::Lit(l) => {
                let e = self.expr(&Expr::Lit(l.clone()))?;
                self.same(&e.t, t)?;
                Ok(node("plit", "", Unit, vec![e]))
            }
            Pat::Struct(s) if self.variant(&s.path).is_some() => {
                let (of, v) = self.variant(&s.path).unwrap();
                self.same(t, &of)?;
                if let Choice(_) = of { return no("a pattern of this form") }
                let place = |f: &FieldPat| v.fields.iter().enumerate().position(|(i, x)| field_name(i, x) == member_name(&f.member)).ok_or("a pattern of this form");
                let all = s.fields.iter().map(|f| Ok((place(f)?, &*f.pat))).collect::<Out<Vec<_>>>()?;
                self.inside_variant(&v, all.into_iter())
            }
            Pat::Struct(s) => {
                let of = self.data(&s.path)?;
                self.same(t, &Record(of.clone()))?;
                let mut a = vec![];
                for f in &s.fields {
                    let name = member_name(&f.member);
                    let t = self.field(&of, &name)?;
                    a.push(node("with", name.to_string(), t.clone(), vec![self.pattern(&f.pat, &t)?]));
                }
                Ok(node("precord", "", Unit, a))
            }
            Pat::Path(c) => {
                let e = self.path(&c.path)?;
                self.same(&e.t, t)?;
                if e.k == "order" { return Ok(node("porder", e.v, Unit, vec![])) }
                if e.k == "variant" { return Ok(node("pvariant", e.v, Unit, vec![])) }
                Ok(node("plit", "", Unit, vec![e]))
            }
            Pat::Range(r) => {
                let end = |w: &mut Self, e: &Option<Box<Expr>>| -> Out<Node> {
                    let Some(e) = e else { return Ok(node("none", "", Unit, vec![])) };
                    let n = w.expr(e)?;
                    w.same(&n.t, t)?;
                    Ok(n)
                };
                let both = vec![end(self, &r.start)?, end(self, &r.end)?];
                Ok(node("prange", if matches!(r.limits, RangeLimits::Closed(_)) { "=" } else { "" }, Unit, both))
            }
            Pat::Or(o) => {
                let before = self.used.len();
                let all = o.cases.iter().map(|p| self.pattern(p, t)).collect::<Out<_>>()?;
                if self.used.len() != before { return no("a pattern with | that names a value") }
                Ok(node("por", "", Unit, all))
            }
            Pat::Slice(s) => {
                let x = self.var(Hint::Any);
                self.same(t, &List(boxed(&x)))?;
                let mut out = vec![];
                for p in &s.elems {
                    let rest = match p {
                        Pat::Rest(_) => Some(node("prest", "", Unit, vec![])),
                        Pat::Ident(i) if i.subpat.as_ref().is_some_and(|(_, p)| matches!(**p, Pat::Rest(_))) => {
                            let name = self.bind(&i.ident.to_string(), t, true);
                            Some(node("prest", "", Unit, vec![node("pbind", name, t.clone(), vec![])]))
                        }
                        _ => None,
                    };
                    out.push(match rest { Some(r) => r, None => self.pattern(p, &x)? });
                }
                Ok(node("plist", "", Unit, out))
            }
            _ => no("a pattern of this form"),
        }
    }

    // Expressions.

    fn constant(&mut self, name: &str) -> Out<Node> {
        if let Some((_, l, _)) = self.constants.iter().find(|(n, _, _)| n == name) { return Ok(node("name", l.name.clone(), l.t.clone(), vec![])) }
        let Some(c) = self.file.items.iter().find_map(|i| match i { Item::Const(c) if c.ident == name => Some(c.clone()), _ => None }) else { return no(format!("the constant {name}")) };
        self.define(name, &c.ty, &c.expr)
    }

    fn define(&mut self, name: &str, t: &Type, e: &Expr) -> Out<Node> {
        let t = self.ty(t)?;
        // Nothing of the function is visible in there.
        let (locals, loops) = (std::mem::replace(&mut self.locals, vec![HashMap::new()]), std::mem::take(&mut self.loops));
        self.closures += 1;
        let value = self.expr(e);
        self.closures -= 1;
        (self.locals, self.loops) = (locals, loops);
        let value = value?;
        self.same(&value.t, &t)?;
        let l = Local { name: self.unique(&name.to_lowercase()), t: t.clone(), fixed: true, alias: None, closure: None };
        self.constants.push((name.into(), l.clone(), value));
        Ok(node("name", l.name, t, vec![]))
    }

    fn typed(&mut self, e: &Expr, t: &Ty) -> Out<Node> {
        if let Expr::Call(c) = e {
            let known = !matches!(self.see(t), Var(_));
            if known && c.args.is_empty() && c.func.to_token_stream().to_string() == "Default :: default" { return self.default(t) }
        }
        if let (Expr::If(ExprIf { cond, then_branch, else_branch: Some((_, other)), .. }), Func(..)) = (e, self.see(t)) {
            let one = |b: &Expr| match b { Expr::Block(b) => match &b.block.stmts[..] { [Stmt::Expr(e, None)] => Some(e.clone()), _ => None }, e => Some(e.clone()) };
            if let ([Stmt::Expr(yes, None)], Some(no_)) = (&then_branch.stmts[..], one(other)) {
                let (c, yes, no) = (self.typed(cond, &Bool)?, self.typed(yes, t)?, self.typed(&no_, t)?);
                let give = |n: Node| node("block", "value", t.clone(), vec![n]);
                return Ok(node("if", "", t.clone(), vec![c, give(yes), give(no)]));
            }
        }
        if let (Expr::Closure(c), Func(takes, gives)) = (e, self.see(t)) {
            if c.capture.is_some() || !c.inputs.iter().all(|p| matches!(p, Pat::Ident(_)) || matches!(p, Pat::Reference(r) if matches!(&*r.pat, Pat::Ident(_)))) { return no("a closure of this form") }
            // It can only look at what it is given.
            let before = self.locals.iter().flat_map(|l| l.keys().cloned()).collect::<HashSet<_>>();
            let mut seen = HashSet::new();
            link::words(c.body.to_token_stream(), &mut seen);
            let own: HashSet<String> = { let mut l = Locals(HashSet::new()); c.inputs.iter().for_each(|p| l.visit_pat(p)); l.0 };
            if seen.iter().any(|n| before.contains(n) && !own.contains(n)) { return no("a closure that looks outside") }
            let f = self.closure(e, &takes, Some(&gives))?;
            return Ok(node("lambda", "", t.clone(), vec![f]));
        }
        if let Some(n) = self.form_call(e, t)? { return self.fitting(n, t) }
        if matches!(e, Expr::Call(_) | Expr::Path(_) | Expr::Struct(_) | Expr::If(_) | Expr::Match(_) | Expr::Block(_)) { if let Some(of) = self.written(t) {
            let mut new = e.clone();
            self.as_wanted(&mut new, &of);
            if new != *e { let n = self.expr(&new)?; return self.fitting(n, t) }
        } }
        // `found.map(|x| ..)` gives another form of the type than it has.
        if let (Expr::MethodCall(m), Union(_)) = (e, self.see(t)) { if let Some(of) = self.written(t).filter(|t| self.is_form(t)) {
            let args: Vec<&Expr> = std::iter::once(&*m.receiver).chain(&m.args).collect();
            let before = self.wanted.replace((written_args(&args), of));
            let n = self.expr(e);
            self.wanted = before;
            return self.fitting(n?, t);
        } }
        let n = self.expr(e)?;
        self.fitting(n, t)
    }

    /// A value where one of type `t` is wanted: `&boxed` can stand for what is in the box.
    fn fitting(&mut self, n: Node, t: &Ty) -> Out<Node> {
        let n = if matches!((self.see(&n.t), self.see(t)), (Own(_), Record(_) | Union(_))) { self.unboxed(n) } else { n };
        if let (Iter(_), List(_)) = (self.see(&n.t), self.see(t)) { return self.listed(n, t) }
        self.same(&n.t, t)?;
        Ok(n)
    }

    /// What an iterator still gives, as the list that stands for it where it is kept.
    fn listed(&mut self, n: Node, t: &Ty) -> Out<Node> {
        let n = self.chain(n)?;
        if let (Iter(x), List(y)) = (self.see(&n.t), self.see(t)) { self.same(&x, &y)? }
        Ok(node("end", "collect", t.clone(), vec![n]))
    }

    /// The same for the value that a function ends with.
    fn ending(&mut self, mut n: Node, t: &Ty) -> Out<Node> {
        if !matches!((self.see(&n.t), self.see(t)), (Iter(_), List(_))) { return Ok(n) }
        let last = n.a.len().saturating_sub(1);
        match n.k {
            "block" if n.v == "value" && !n.a.is_empty() => { let x = n.a.pop().unwrap(); let x = self.ending(x, t)?; n.a.push(x) }
            "if" if last == 2 => for i in 1..3 { let x = n.a[i].clone(); n.a[i] = self.ending(x, t)? },
            "block" | "if" | "match" | "within" => return no("an iterator given back from here"),
            _ => return self.listed(n, t),
        }
        n.t = t.clone();
        Ok(n)
    }

    /// What is in a box.
    fn unboxed(&self, n: Node) -> Node {
        match self.see(&n.t) { Own(x) if n.k == "held" => node("first", "", *x, n.a), Own(x) if n.k == "boxed" => Node { t: *x, ..n.a[0].clone() }, Own(x) => node("unbox", "", *x, vec![n]), _ => n }
    }

    fn block(&mut self, b: &Block) -> Out<Node> { self.within(|w| w.statements(&b.stmts)) }

    fn statements(&mut self, all: &[Stmt]) -> Out<Node> {
        if let Some(all) = opened_first(all).or_else(|| gone_down(all, self.file)) { return self.statements(&all) }
        let mut out = vec![];
        let mut t = Unit;
        let t_;
        let mut tail = false;
        for (i, s) in all.iter().enumerate() {
            let last = i + 1 == all.len();
            // `let x = place.as_mut().unwrap();` opens an Option for the rest of the block.
            if let Stmt::Local(syn::Local { pat: Pat::Ident(x), init: Some(LocalInit { expr, diverge: None, .. }), .. }) = s {
                if let Expr::MethodCall(m) = &**expr { if m.method == "unwrap" || m.method == "expect" {
                    let p: Pat = Pat::TupleStruct(PatTupleStruct { attrs: vec![], qself: None, path: parse_quote!(Some), paren_token: Default::default(), elems: std::iter::once(Pat::Ident(x.clone())).collect() });
                    if let Some((place, name, t)) = self.opened(&m.receiver, &p)? {
                        let rest = self.within_option(place, &name, &t, |w| w.statements(&all[i + 1..]), |_| Ok(node("panic", "", Never, vec![])))?;
                        t_ = rest.t.clone();
                        out.push(rest);
                        return Ok(node("block", if self.see(&t_) != Unit { "value" } else { "" }, t_, out));
                    }
                } }
            }
            match s {
                Stmt::Local(l) => out.push(self.declare(l)?),
                Stmt::Item(Item::Use(u)) => {
                    let mut found = vec![];
                    imports(&u.tree, "", &mut found);
                    self.opened.extend(found.iter().filter_map(|(n, p)| opened(n, p, self.scope)));
                }
                Stmt::Item(Item::Const(c)) => {
                    // Seen from here on, under its own name.
                    let before = self.constants.len();
                    self.define(&c.ident.to_string(), &c.ty, &c.expr)?;
                    let (name, l, _) = self.constants[before..].last().unwrap().clone();
                    self.constants.last_mut().unwrap().0 = format!("{name} of a block");
                    self.locals.last_mut().unwrap().insert(name, l);
                }
                Stmt::Item(Item::Fn(_)) => return no("a function inside it"),
                Stmt::Item(_) => return no("a declaration inside it"),
                Stmt::Expr(e, semi) => {
                    let n = self.expr(e)?;
                    if last && semi.is_none() { t = n.t.clone(); tail = true }
                    else if self.see(&n.t) == Never && last { t = Never }
                    if !last && semi.is_none() { self.same(&n.t, &Unit)? }
                    out.push(n);
                }
                Stmt::Macro(m) => {
                    let n = self.mac(&m.mac)?;
                    if last && m.semi_token.is_none() { t = n.t.clone(); tail = true }
                    else if n.t == Never && last { t = Never }
                    out.push(n);
                }
            }
        }
        Ok(node("block", if tail && self.see(&t) != Unit { "value" } else { "" }, t, out))
    }

    fn declare(&mut self, l: &syn::Local) -> Out<Node> {
        let (pat, said) = match &l.pat { Pat::Type(p) => (&*p.pat, Some(self.ty(&p.ty)?)), p => (p, None) };
        if let (Some(i), Pat::Ident(p)) = (&l.init, pat) {
            if let Expr::Closure(c) = &*i.expr {
                if c.capture.is_some() { return no("a move closure kept in a variable") }
                let takes: Vec<Ty> = c.inputs.iter().map(|_| self.var(Hint::Any)).collect();
                let kept = Kept { code: c.clone(), takes, locals: self.locals.clone() };
                let name = p.ident.to_string();
                self.locals.last_mut().unwrap().insert(name.clone(), Local { name, t: Fault, fixed: true, alias: None, closure: Some(std::rc::Rc::new(kept)) });
                return Ok(node("block", "", Unit, vec![]));
            }
            if let Expr::Reference(ExprReference { mutability: Some(_), expr, .. }) = &*i.expr {
                let place = self.expr(expr)?;
                let mut before = vec![];
                let place = self.pinned(place, &mut before).ok_or("a reference that can change its value")?;
                let name = p.ident.to_string();
                self.locals.last_mut().unwrap().insert(name.clone(), Local { name, t: place.t.clone(), fixed: true, alias: Some(place), closure: None });
                return Ok(node("block", "", Unit, before));
            }
        }
        // `let Err(at) = xs.binary_search(&x) else { return };`
        if let (Some(LocalInit { expr, diverge: Some((_, other)), .. }), Pat::TupleStruct(p)) = (&l.init, pat) {
            let of = p.path.get_ident().map(|i| i.to_string()).unwrap_or_default();
            if let (Expr::MethodCall(m), [Pat::Ident(at)], "Ok" | "Err") = (&**expr, &p.elems.iter().cloned().collect::<Vec<_>>()[..], of.as_str()) {
                if m.method.to_string().starts_with("binary_search") {
                    let found = Ident::new(&self.unique("found"), Span::call_site());
                    let other_way = Ident::new(if of == "Ok" { "Err" } else { "Ok" }, Span::call_site());
                    let all: Vec<Stmt> = parse_quote!(let #found = #expr; if let #other_way(_) = #found { #other } let #at = match #found { Ok(place) => place, Err(place) => place };);
                    let mut out = vec![];
                    for s in &all { out.push(match s { Stmt::Local(l) => self.declare(l)?, Stmt::Expr(e, _) => self.expr(e)?, _ => unreachable!() }) }
                    return Ok(node("block", "", Unit, out));
                }
            }
        }
        if let (Some(i), None) = (&l.init, &said) {
            if let (Some((_, other)), Some((found, at, item))) = (&i.diverge, self.spot(&i.expr)?) {
                let other = self.expr(other)?;
                let p = self.spotted(pat, &at, &item).ok_or("a pattern of this form")?;
                return Ok(node("let", "", Unit, vec![p, found, other]));
            }
            if let (Pat::Ident(p), Expr::MethodCall(m)) = (pat, &*i.expr) {
                if m.method == "unwrap" || m.method == "expect" {
                    if let Some((found, at, item)) = self.spot(&m.receiver)? {
                        self.stand(&p.ident, item);
                        let place = node("method", "unwrap", at.t.clone(), vec![found]);
                        return Ok(node("let", "", Unit, vec![node("pbind", at.v, at.t, vec![]), place]));
                    }
                }
                if m.method.to_string().starts_with("or_") {
                    let e = self.expr(&i.expr)?;
                    if e.k == "entry" && self.fixed(&e.a[0], false) {
                        // What is missing goes in first, and then the name stands for what is there.
                        let [map, key, first] = &e.a[..] else { unreachable!() };
                        let at = node("name", self.unique("at"), key.t.clone(), vec![]);
                        let there = node("index", "", e.t.clone(), vec![map.clone(), at.clone()]);
                        self.stand(&p.ident, node("entry", "", e.t.clone(), vec![map.clone(), at.clone(), there]));
                        let missing = node("not", "", Bool, vec![node("method", "contains_key", Bool, vec![map.clone(), at.clone()])]);
                        let put = node("method", "insert", Maybe(boxed(&e.t)), vec![map.clone(), at.clone(), first.clone()]);
                        let named = node("let", "", Unit, vec![node("pbind", at.v, at.t, vec![]), key.clone()]);
                        return Ok(node("block", "", Unit, vec![named, node("if", "", Unit, vec![missing, node("block", "", Unit, vec![put]), node("block", "", Unit, vec![])])]));
                    }
                }
            }
        }
        // An array made from a list has the length that its type says, or there is none.
        if let (Some(i), Pat::Type(PatType { ty, .. }), Some(said)) = (&l.init, &l.pat, &said) {
            if let (Type::Array(a), Expr::MethodCall(m)) = (&**ty, &*i.expr) {
                if m.method == "unwrap" || m.method == "expect" {
                    if let Some(from) = Self::made_from(&i.expr) {
                        let n = self.scope.size(&a.len).ok_or("an array of this length")?;
                        let x = self.typed(from, said)?;
                        let p = self.pattern(pat, said)?;
                        return Ok(node("let", "", Unit, vec![p, node("method", "exactly", said.clone(), vec![x, node("int", n.to_string(), size(), vec![])])]));
                    }
                }
            }
        }
        let value = match (&l.init, &said) {
            (Some(i), Some(t)) if matches!(t, Func(..)) || self.written(t).is_some_and(|t| self.is_form(&t)) => Some(self.typed(&i.expr, t)?),
            (i, _) => i.as_ref().map(|i| self.expr(&i.expr)).transpose()?,
        };
        if let (Some(v), Pat::Wild(_)) = (&value, pat) { if v.k == "written" { return Ok(node("method", "push_str", Unit, v.a.clone())) } }
        let t = match (&value, said) {
            (Some(v), Some(s)) => { self.same(&v.t, &s)?; s }
            (Some(v), None) => v.t.clone(),
            (None, Some(s)) => s,
            (None, None) => self.var(Hint::Any),
        };
        let other = match l.init.as_ref().and_then(|i| i.diverge.as_ref()) {
            Some((_, e)) => { let n = self.expr(e)?; Some(n) }
            None => None,
        };
        let p = if value.is_some() && !matches!(pat, Pat::Ident(_)) { self.apart(pat, &t)? } else { self.pattern(pat, &t)? };
        let mut a = vec![p, value.unwrap_or(node("none", "", t.clone(), vec![]))];
        a.extend(other);
        Ok(node("let", "", Unit, a))
    }

    /// A place that stays the same place while a reference to it lives.
    fn steady(&mut self, e: &Expr) -> Out<Node> {
        let n = self.expr(e)?;
        if !matches!(n.k, "name" | "index" | "field") || !self.fixed(&n, false) { return no("a reference that can change its value") }
        Ok(n)
    }

    /// The same place, with a name for every index that could change later.
    fn pinned(&mut self, mut n: Node, before: &mut Vec<Node>) -> Option<Node> {
        match n.k {
            "name" => {}
            "field" | "first" | "index" => {
                if n.k == "index" && !matches!(self.see(&n.a[0].t), List(_)) { return self.fixed(&n, false).then_some(n) }
                n.a[0] = self.pinned(n.a[0].clone(), before)?;
                if n.k == "index" && !self.fixed(&n.a[1], true) {
                    let at = self.unique("at");
                    self.places.insert(at.clone());
                    before.push(node("let", "", Unit, vec![node("pbind", at.clone(), size(), vec![]), n.a[1].clone()]));
                    n.a[1] = node("name", at, size(), vec![]);
                }
            }
            _ => return None,
        }
        Some(n)
    }

    fn fixed(&self, n: &Node, inner: bool) -> bool {
        match n.k {
            "name" => !inner || self.places.contains(&n.v) || self.locals.iter().flat_map(|s| s.values()).any(|l| l.name == n.v && l.fixed),
            "int" => true,
            "index" => self.fixed(&n.a[0], inner) && self.fixed(&n.a[1], true),
            "field" | "first" => self.fixed(&n.a[0], inner),
            _ => false,
        }
    }

    /// The list in `list.try_into().unwrap()`.
    fn made_from(e: &Expr) -> Option<&Expr> {
        let Expr::MethodCall(m) = e else { return None };
        if m.method == "try_into" && m.args.is_empty() { return Some(&m.receiver) }
        if m.method == "unwrap" || m.method == "expect" { Self::made_from(&m.receiver) } else { None }
    }

    /// For `xs.get_mut(i)` and the like: an Option of the place, the name that the place gets, and what is there.
    fn spot(&mut self, e: &Expr) -> Out<Option<(Node, Node, Node)>> {
        let Expr::MethodCall(m) = e else { return Ok(None) };
        let name = m.method.to_string();
        let args: Vec<&Expr> = m.args.iter().collect();
        if !["get_mut", "last_mut", "first_mut", "back_mut", "front_mut"].contains(&name.as_str()) { return Ok(None) }
        let on = self.steady(&m.receiver)?;
        self.outside(&on)?;
        let at = self.unique("at");
        self.places.insert(at.clone());
        Ok(Some(match (self.see(&on.t), name.as_str(), &args[..]) {
            (List(x), _, _) => {
                let mut a = vec![on.clone()];
                let k = match (name.as_str(), &args[..]) { ("get_mut", [i]) => { a.push(self.typed(i, &size())?); "place_at" } ("last_mut" | "back_mut", []) => "last_place", (_, []) => "first_place", _ => return no("get_mut() of a slice") };
                let at = node("name", at, size(), vec![]);
                (node("method", k, Maybe(Box::new(size())), a), at.clone(), node("index", "", *x, vec![on, at]))
            }
            (Map(_, k, v), "get_mut", [i]) => {
                let i = self.typed(i, &k)?;
                let at = node("name", at, (*k).clone(), vec![]);
                let there = node("index", "", (*v).clone(), vec![on.clone(), at.clone()]);
                (node("method", "key_in", Maybe(k), vec![on.clone(), i]), at.clone(), node("entry", "", *v, vec![on, at, there]))
            }
            _ => return no(format!("{name}() on this type")),
        }))
    }

    /// For `if let Some(x) = &mut place`, `place.as_mut()` or `Some(ref mut x)`: the Option that is opened and closed again.
    fn opened(&mut self, e: &Expr, p: &Pat) -> Out<Option<(Node, Ident, Ty)>> {
        let Pat::TupleStruct(s) = p else { return Ok(None) };
        let (true, 1, Some(Pat::Ident(x))) = (s.path.is_ident("Some"), s.elems.len(), s.elems.first()) else { return Ok(None) };
        let of = match e {
            Expr::Reference(r) if r.mutability.is_some() => &*r.expr,
            Expr::MethodCall(m) if (m.method == "as_mut" || m.method == "as_deref_mut") && m.args.is_empty() => &*m.receiver,
            Expr::Path(p) if p.path.get_ident().is_some_and(|i| self.handed.contains(&i.to_string())) => e,
            e if x.by_ref.is_some() && x.mutability.is_some() => e,
            _ => return Ok(None),
        };
        let place = self.target(of)?;
        let Maybe(t) = self.see(&place.t) else { return Ok(None) };
        Ok(Some((place, x.ident.clone(), *t)))
    }

    /// What is done with what is in an Option, which has it back afterwards.
    fn within_option(&mut self, place: Node, name: &Ident, t: &Ty, yes: impl FnOnce(&mut Self) -> Out<Node>, no: impl FnOnce(&mut Self) -> Out<Node>) -> Out<Node> {
        let (bind, yes) = self.within(|w| {
            let own = w.bind(&name.to_string(), t, false);
            let bind = node("pbind", own.clone(), t.clone(), vec![]);
            if let Own(_) = w.see(t) { w.stand(name, node("held", "", t.clone(), vec![node("name", own, t.clone(), vec![])])) }
            Ok((bind, yes(w)?))
        })?;
        let no = no(self)?;
        self.same(&yes.t, &no.t)?;
        let t = if self.see(&yes.t) == Never { no.t.clone() } else { yes.t.clone() };
        Ok(node("within", "", t, vec![place, bind, yes, no]))
    }

    /// Lets `name` stand for a place.
    fn stand(&mut self, name: &Ident, item: Node) {
        let name = name.to_string();
        self.locals.last_mut().unwrap().insert(name.clone(), Local { name, t: item.t.clone(), fixed: true, alias: Some(item), closure: None });
    }

    /// `Some(x)` for what `spot` found: the pattern that names the place.
    fn spotted(&mut self, p: &Pat, at: &Node, item: &Node) -> Option<Node> {
        let Pat::TupleStruct(s) = p else { return None };
        let (true, 1, Some(Pat::Ident(x))) = (s.path.is_ident("Some"), s.elems.len(), s.elems.first()) else { return None };
        if x.by_ref.is_some() || x.mutability.is_some() || x.subpat.is_some() { return None }
        self.stand(&x.ident, item.clone());
        Some(node("psome", "", Unit, vec![node("pbind", at.v.clone(), at.t.clone(), vec![])]))
    }

    /// Whether an error's value can be left out: nothing it is made of can fail or change anything.
    fn quiet(e: &Expr) -> bool {
        match e {
            Expr::Lit(_) | Expr::Path(_) => true,
            Expr::Paren(p) => Self::quiet(&p.expr),
            Expr::Reference(r) => r.mutability.is_none() && Self::quiet(&r.expr),
            Expr::Field(f) => Self::quiet(&f.base),
            Expr::Tuple(t) => t.elems.iter().all(Self::quiet),
            Expr::Struct(s) => s.rest.is_none() && s.fields.iter().all(|f| Self::quiet(&f.expr)),
            Expr::MethodCall(m) => m.args.is_empty() && ["to_string", "to_owned", "into", "clone", "len"].iter().any(|n| m.method == n) && Self::quiet(&m.receiver),
            Expr::Call(c) => {
                let Expr::Path(p) = &*c.func else { return false };
                let name = p.path.segments.last().unwrap().ident.to_string();
                (name.starts_with(char::is_uppercase) || (name == "from" && p.path.segments.len() == 2 && p.path.segments[0].ident == "String")
                    || (name == "new" && p.path.segments[0].ident == "Box")) && c.args.iter().all(Self::quiet)
            }
            Expr::Macro(m) => m.mac.path.is_ident("format") && m.mac.parse_body_with(punctuated::Punctuated::<Expr, Token![,]>::parse_terminated)
                .is_ok_and(|a| a.iter().all(|e| if let Expr::Assign(x) = e { Self::quiet(&x.right) } else { Self::quiet(e) })),
            _ => false,
        }
    }

    /// What an error's value needs worked out, as that can fail.
    fn effects(&mut self, e: &Expr) -> Out<Vec<Node>> {
        if Self::quiet(e) { return Ok(vec![]) }
        let parts: Vec<Expr> = match e {
            Expr::Paren(p) => vec![(*p.expr).clone()],
            Expr::Reference(r) => vec![(*r.expr).clone()],
            Expr::Tuple(t) => t.elems.iter().cloned().collect(),
            Expr::Struct(s) if s.rest.is_none() => s.fields.iter().map(|f| f.expr.clone()).collect(),
            Expr::MethodCall(m) if m.args.is_empty() && ["to_string", "to_owned", "into", "clone"].iter().any(|n| m.method == n) => vec![(*m.receiver).clone()],
            Expr::Call(c) if matches!(&*c.func, Expr::Path(p) if p.path.segments.last().unwrap().ident.to_string().starts_with(char::is_uppercase) || p.path.is_ident("String::from")) => c.args.iter().cloned().collect(),
            Expr::Macro(m) if m.mac.path.is_ident("format") => {
                let Ok(all) = m.mac.parse_body_with(punctuated::Punctuated::<Expr, Token![,]>::parse_terminated) else { return no("format!") };
                all.into_iter().skip(1).map(|e| if let Expr::Assign(x) = e { *x.right } else { e }).collect()
            }
            // `Why::new(kind)` that only fills in a value.
            Expr::Call(c) if self.only_fills(&c.func) => c.args.iter().cloned().collect(),
            e => return Ok(vec![self.expr(e)?]),
        };
        let mut out = vec![];
        for p in &parts { out.extend(self.effects(p)?) }
        Ok(out)
    }

    /// Whether a function of the project does nothing but put what it is handed in a struct.
    fn only_fills(&self, f: &Expr) -> bool {
        fn plain(e: &Expr) -> bool {
            match e {
                Expr::Struct(s) => s.rest.is_none() && s.fields.iter().all(|f| plain(&f.expr)),
                Expr::Path(_) | Expr::Lit(_) => true,
                _ => false,
            }
        }
        let Expr::Path(p) = f else { return false };
        let parts: Vec<String> = p.path.segments.iter().map(|s| s.ident.to_string()).collect();
        let name = match &parts[..] { [name] => name.clone(), [of, name] => self.own_name(of, name), _ => return false };
        functions(self.file).any(|f| f.sig.ident == name && matches!(&f.block.stmts[..], [Stmt::Expr(e @ Expr::Struct(_), None)] if plain(e)))
    }

    fn silent(e: &Expr) -> Out<()> { if Self::quiet(e) { Ok(()) } else { no("an error whose value is worked out") } }

    /// A closure that only makes an error's value.
    fn silent_closure(e: &Expr) -> Out<()> {
        match e {
            Expr::Closure(c) => Self::silent(match &*c.body { Expr::Block(b) if b.block.stmts.len() == 1 => match &b.block.stmts[0] { Stmt::Expr(e, None) => e, _ => return no("an error whose value is worked out") }, e => e }),
            Expr::Path(_) => Ok(()),
            _ => no("an error whose value is worked out"),
        }
    }

    fn expr(&mut self, e: &Expr) -> Out<Node> {
        // What is written out where it is called could lead back to itself.
        if self.deep > 3000 { return no("an expression that goes this deep") }
        self.deep += 1;
        let n = self.any(e);
        self.deep -= 1;
        n
    }

    fn any(&mut self, e: &Expr) -> Out<Node> {
        match e {
            Expr::Paren(p) => self.expr(&p.expr),
            Expr::Group(g) => self.expr(&g.expr),
            // Nothing else can see a literal behind a reference.
            Expr::Reference(r) if r.mutability.is_some() && !matches!(&*r.expr, Expr::Lit(_)) => no("a reference that can change its value"),
            Expr::Reference(r) => self.expr(&r.expr),
            Expr::Lit(l) => self.literal(&l.lit),
            Expr::Path(p) if p.qself.is_none() => self.path(&p.path),
            Expr::Unary(u) => self.unary(u),
            Expr::Binary(b) => self.binary(b),
            Expr::Cast(c) => {
                let to = self.ty(&c.ty)?;
                let to = if let Var(_) = self.see(&to) { return no("a cast to a type that isn't written out") } else { to };
                let mut x = self.expr(&c.expr)?;
                // A type parameter that turns into one type is taken for that type.
                if x.k == "into" && matches!(self.see(&x.t), Var(_)) { x = x.a[0].clone() }
                if let Choice(of) = self.see(&x.t) {
                    // The number of a variant.
                    let Item::Enum(e) = &self.scope.data[&of] else { unreachable!() };
                    let (mut n, mut a) = (0i64, vec![x.clone()]);
                    for v in &e.variants {
                        if let Some((_, e)) = &v.discriminant { n = match self.scope.size(e) { Some(n) => n as i64, None => e.to_token_stream().to_string().replace([' ', '_'], "").parse().map_err(|_| "a variant with this number")? } }
                        let one = node("plit", "", Unit, vec![node("str", v.ident.to_string(), x.t.clone(), vec![])]);
                        a.push(node("arm", "", Unit, vec![one, node("none", "", Unit, vec![]), node("int", n.to_string(), to.clone(), vec![])]));
                        n += 1;
                    }
                    return Ok(node("match", "", to, a));
                }
                let literal = x.k == "int" || (x.k == "neg" && x.a[0].k == "int");
                // A number without a type of its own takes the one it is cast to.
                if literal && is_whole(&to) && matches!(self.see(&x.t), Var(_)) { self.same(&x.t, &to)?; return Ok(x) }
                if x.k == "float" && is_real(&to) && matches!(self.see(&x.t), Var(_)) { self.same(&x.t, &to)?; return Ok(x) }
                if matches!(self.see(&x.t), Var(i) if self.vars[i].1 == Hint::Any) { return no("a cast of a value whose type isn't clear") }
                Ok(node("cast", "", to, vec![x]))
            }
            Expr::Assign(a) => {
                if let Expr::Infer(_) = &*a.left { let r = self.expr(&a.right)?; return Ok(node("drop", "", Unit, vec![r])) }
                if let Expr::Tuple(t) = &*a.left {
                    let to = t.elems.iter().map(|e| self.target(e)).collect::<Out<Vec<_>>>()?;
                    let r = self.expr(&a.right)?;
                    self.same(&r.t, &Tuple(to.iter().map(|n| n.t.clone()).collect()))?;
                    let mut all = vec![r];
                    all.extend(to);
                    return Ok(node("sets", "", Unit, all));
                }
                let r = self.expr(&a.right)?;
                let to = self.target(&a.left)?;
                let r = self.fitting(r, &to.t.clone())?;
                Ok(node("set", "", Unit, vec![to, r]))
            }
            Expr::Block(b) if b.label.is_none() => self.block(&b.block),
            Expr::If(i) => {
                if let Expr::Let(l) = &*i.cond {
                    if let Some((place, name, t)) = self.opened(&l.expr, &l.pat)? {
                        return self.within_option(place, &name, &t, |w| w.block(&i.then_branch), |w| match &i.else_branch { Some((_, e)) => w.expr(e), None => Ok(node("block", "", Unit, vec![])) });
                    }
                }
                let (c, yes) = self.within(|w| Ok((w.condition(&i.cond)?, w.block(&i.then_branch)?)))?;
                let other = match &i.else_branch { Some((_, e)) => self.expr(e)?, None => node("block", "", Unit, vec![]) };
                self.same(&yes.t, &other.t)?;
                let t = if self.see(&yes.t) == Never { other.t.clone() } else { yes.t.clone() };
                Ok(node("if", "", t, vec![c, yes, other]))
            }
            Expr::Match(m) => {
                // `None => a, ref mut x => b`: the name is the place itself.
                if let [a, Arm { pat: Pat::Ident(PatIdent { ident, by_ref: Some(_), mutability: Some(_), subpat: None, .. }), guard: None, body, .. }] = &m.arms[..] {
                    if a.guard.is_none() && matches!(&a.pat, Pat::Ident(i) if i.ident == "None") {
                        let (on, nothing, mut body) = (&m.expr, &a.body, body.clone());
                        syn::visit_mut::VisitMut::visit_expr_mut(&mut crate::plain::Element(ident, on), &mut body);
                        let whole: Expr = parse_quote!(if #on.is_none() { #nothing } else { #body });
                        return self.expr(&whole);
                    }
                }
                if let ([a, b], true) = (&m.arms[..], m.arms.iter().all(|a| a.guard.is_none())) {
                    let empty = |p: &Pat| matches!(p, Pat::Wild(_)) || matches!(p, Pat::Ident(i) if i.ident == "None");
                    let (yes, no) = if empty(&a.pat) { (b, a) } else { (a, b) };
                    if empty(&no.pat) && !matches!(a.pat, Pat::Wild(_)) {
                        if gives_reference(&yes.pat, &yes.body) { return Err("a reference into an Option".into()) }
                        if let Some((place, name, t)) = self.opened(&m.expr, &yes.pat)? {
                            return self.within_option(place, &name, &t, |w| w.expr(&yes.body), |w| w.expr(&no.body));
                        }
                    }
                }
                let spot = self.spot(&m.expr)?;
                let on = match &spot { Some((found, _, _)) => found.clone(), None => self.expr(&m.expr)? };
                let mut t = Never;
                let mut a = vec![on];
                // `A(n) | B(n) => ..` is an arm for each.
                let arms = m.arms.iter().flat_map(|arm| match &arm.pat {
                    Pat::Or(o) if names_a_value(&arm.pat) => o.cases.iter().map(|p| Arm { pat: p.clone(), ..arm.clone() }).collect(),
                    _ => vec![arm.clone()],
                }).collect::<Vec<_>>();
                for arm in &arms {
                    let of = a[0].t.clone();
                    let one = self.within(|w| {
                        let there = spot.as_ref().and_then(|(_, at, item)| w.spotted(&arm.pat, at, item));
                        let p = match there { Some(p) => p, None => w.apart(&arm.pat, &of)? };
                        let guard = match &arm.guard { Some((_, g)) => w.condition(g)?, None => node("none", "", Unit, vec![]) };
                        let body = w.expr(&arm.body)?;
                        Ok(node("arm", "", Unit, vec![p, guard, body]))
                    })?;
                    self.same(&one.a[2].t, &t)?;
                    if self.see(&t) == Never { t = one.a[2].t.clone() }
                    a.push(one);
                }
                Ok(node("match", "", t, a))
            }
            Expr::Tuple(t) if t.elems.is_empty() => Ok(node("unit", "", Unit, vec![])),
            Expr::Tuple(t) => {
                let a = t.elems.iter().map(|e| self.expr(e)).collect::<Out<Vec<_>>>()?;
                Ok(node("tuple", "", Tuple(a.iter().map(|n| n.t.clone()).collect()), a))
            }
            Expr::Array(l) => self.list(l.elems.iter()),
            Expr::Repeat(r) => self.repeat(&r.expr, &r.len),
            Expr::Field(f) => {
                let on = self.expr(&f.base)?;
                let on = self.unboxed(on);
                match (&f.member, self.see(&on.t)) {
                    (Member::Named(m), Range(x)) if m == "start" || m == "end" => {
                        let on = if on.k == "range" { on } else { self.both_ends(on, &x)? };
                        Ok(on.a[if m == "start" { 0 } else { 1 }].clone())
                    }
                    (Member::Unnamed(i), Flip(x)) if i.index == 0 => Ok(Node { t: *x, ..on }),
                    (Member::Unnamed(i), Tuple(all)) => Ok(node("field", i.index.to_string(), all[i.index as usize].clone(), vec![on])),
                    (m, Record(of)) => { let name = member_name(m); let t = self.field(&of, &name)?; Ok(node("field", name, t, vec![on])) }
                    (m, _) => no(format!("the field {}", m.to_token_stream())),
                }
            }
            Expr::Index(i) => {
                let on = self.expr(&i.expr)?;
                if let Expr::Range(r) = &*i.index { return self.slice(on, r) }
                match self.see(&on.t) {
                    List(x) => {
                        let mut at = self.expr(&i.index)?;
                        // `impl Index<StateID> for Vec<T>`.
                        if let Record(of) = self.see(&at.t) { if let Some(m) = self.scope.indexes.get(&of) { let (m, e) = (Ident::new(m, Span::call_site()), &i.index); at = self.expr(&parse_quote!((#e).#m()))? } }
                        self.same(&at.t, &size())?;
                        Ok(node("index", "", *x, vec![on, at]))
                    }
                    Map(_, k, v) => { let at = self.typed(&i.index, &k)?; Ok(node("index", "", *v, vec![on, at])) }
                    // `impl Index for Grid`.
                    Record(of) if self.scope.functions.contains(&format!("{of}_index")) => self.own(&format!("{of}_index"), &[&*i.expr, &*i.index]),
                    _ => no("an index into this type"),
                }
            }
            Expr::Range(r) => {
                let t = self.var(Hint::Any);
                let end = |w: &mut Self, e: &Option<Box<Expr>>| match e { Some(e) => w.typed(e, &t), None => Ok(node("none", "", Unit, vec![])) };
                let a = vec![end(self, &r.start)?, end(self, &r.end)?];
                Ok(node("range", if matches!(r.limits, RangeLimits::Closed(_)) { "=" } else { "" }, Range(Box::new(t)), a))
            }
            Expr::Return(r) => {
                if self.closures > 0 { return no("return in a closure") }
                let v = match &r.expr { Some(e) => { let t = self.returns.clone(); self.typed(e, &t)? } None => { self.same(&self.returns.clone(), &Unit)?; node("unit", "", Unit, vec![]) } };
                Ok(node("return", "", Never, vec![v]))
            }
            Expr::Break(b) => {
                let out = node("break", self.label(&b.label)?, Never, vec![]);
                let Some(e) = &b.expr else { return Ok(out) };
                let label = b.label.as_ref().map(|l| l.ident.to_string());
                let i = label.map_or(self.loops.len().checked_sub(1), |l| self.loops.iter().rposition(|x| *x == l));
                let Some(Some((name, t))) = i.map(|i| self.results[i].clone()) else { return no("a break with a value") };
                let v = self.typed(e, &t)?;
                Ok(node("block", "", Never, vec![node("set", "", Unit, vec![node("name", name, t, vec![]), v]), out]))
            }
            Expr::Continue(c) => Ok(node("continue", self.label(&c.label)?, Never, vec![])),
            Expr::While(l) => self.within(|w| {
                let c = w.condition(&l.cond)?;
                let b = w.body(&l.label, &l.body)?;
                Ok(node("while", w.name_of(&l.label), Unit, vec![c, b]))
            }),
            Expr::Loop(l) => {
                let result = (self.unique("result"), self.var(Hint::Any));
                self.results.push(Some(result.clone()));
                let b = self.body(&l.label, &l.body);
                self.results.pop();
                let b = b?;
                // Without a break it is never left at the bottom.
                fn leaves(n: &Node, own: bool, label: &str) -> bool {
                    if n.k == "break" && (if n.v.is_empty() { own } else { n.v == label }) { return true }
                    let own = own && !matches!(n.k, "while" | "loop" | "for");
                    n.a.iter().any(|x| leaves(x, own, label))
                }
                let label = self.name_of(&l.label);
                let t = if leaves(&b, true, &label) { Unit } else { Never };
                let (name, given) = result;
                fn gives(n: &Node, name: &str) -> bool { (n.k == "set" && n.a[0].k == "name" && n.a[0].v == name) || n.a.iter().any(|x| gives(x, name)) }
                if !gives(&b, &name) { return Ok(node("loop", label, t, vec![b])) }
                // The variable gets a value before anything reads it.
                let first = node("let", "", Unit, vec![node("pbind", name.clone(), given.clone(), vec![]), node("none", "", Unit, vec![])]);
                Ok(node("block", "value", given.clone(), vec![first, node("loop", label, t, vec![b]), node("name", name, given, vec![])]))
            }
            Expr::ForLoop(l) => self.for_loop(l),
            Expr::Try(t) => {
                if self.closures > 0 { return no("? in a closure") }
                let x = self.expr(&t.expr)?;
                if x.k == "written" { return Ok(node("method", "push_str", Unit, x.a)) }
                match (self.see(&x.t), self.see(&self.returns.clone())) {
                    (Maybe(v), Maybe(_)) | (Outcome(v), Outcome(_)) => Ok(node("try", "", *v, vec![x])),
                    _ => no("? on this type"),
                }
            }
            Expr::Call(c) => self.call(c),
            Expr::MethodCall(m) => self.method(m),
            Expr::Macro(m) => self.mac(&m.mac),
            Expr::Closure(_) => no("a closure as a value"),
            Expr::Struct(s) => self.structure(s),
            Expr::Let(_) => no("let inside an expression"),
            Expr::Unsafe(u) => match unchecked(u) { Some(e) => self.expr(e), None => no("unsafe") },
            _ => no("an expression of this form"),
        }
    }

    fn fields(&self, of: &str) -> Vec<(String, Type)> {
        match self.item(of) { Some(Item::Struct(s)) => s.fields.iter().enumerate().filter(|(_, f)| !hollow(f)).map(|(i, f)| (field_name(i, f), f.ty.clone())).collect(), _ => vec![] }
    }

    fn field(&mut self, of: &str, name: &str) -> Out<Ty> {
        match self.fields(of).into_iter().find(|f| f.0 == name) { Some(f) => self.ty(&f.1), None => no(format!("the field {name}")) }
    }

    /// The fields of `struct Days(u64)`, when that is what `name` is.
    fn in_order(&self, name: &str) -> Option<Vec<(String, Type)>> {
        match self.item(name) { Some(Item::Struct(s)) if matches!(s.fields, Fields::Unnamed(_)) => Some(self.fields(name)), _ => None }
    }

    /// The name behind a path to one of the module's types.
    fn data(&self, p: &Path0) -> Out<String> {
        let mut name = p.get_ident().ok_or("a struct of another module")?.to_string();
        while let Some(Item::Type(t)) = self.item(&name) { name = type_name(&t.ty) }
        if self.item(&name).is_some() { Ok(name) } else { no(format!("the type {name}")) }
    }

    fn structure(&mut self, s: &ExprStruct) -> Out<Node> {
        if let Some((of @ Union(_), v)) = self.variant(&s.path) {
            let mut a = vec![];
            for f in &s.fields {
                let name = member_name(&f.member);
                let (_, field) = v.fields.iter().enumerate().find(|(i, x)| field_name(*i, x) == name).ok_or("a struct of this form")?;
                let t = self.ty(&field.ty)?;
                a.push(node("with", name, Unit, vec![self.typed(&f.expr, &t)?]));
            }
            return Ok(node("variant", v.ident.to_string(), of, a));
        }
        let of = self.data(&s.path)?;
        let (mut a, mut before) = (vec![], None);
        for f in &s.fields {
            let name = member_name(&f.member);
            if let Some(Item::Struct(s)) = self.item(&of) { if s.fields.iter().enumerate().any(|(i, f)| field_name(i, f) == name && hollow(f)) && Self::quiet(&f.expr) { continue } }
            let t = self.field(&of, &name)?;
            a.push(node("with", name.to_string(), Unit, vec![self.typed(&f.expr, &t)?]));
        }
        if let Some(rest) = &s.rest {
            let mut whole = self.typed(rest, &Record(of.clone()))?;
            if !matches!(whole.k, "name" | "field" | "record") {
                // It is worked out before the fields, so those can't be anything that it changes.
                let mut inside = HashSet::new();
                link::words(rest.to_token_stream(), &mut inside);
                let apart = |e: &Expr| match e { Expr::Lit(_) => true, Expr::Path(p) => p.path.get_ident().is_some_and(|i| !inside.contains(&i.to_string())), _ => false };
                if !s.fields.iter().all(|f| apart(&f.expr)) { return no("a struct with the rest of a value that is worked out") }
                let name = self.unique("rest");
                before = Some(node("let", "", Unit, vec![node("pbind", name.clone(), whole.t.clone(), vec![]), whole.clone()]));
                whole = node("name", name, whole.t, vec![]);
            }
            for (name, t) in self.fields(&of) {
                if a.iter().any(|x| x.v == name) { continue }
                let t = self.ty(&t)?;
                let x = if whole.k == "record" { whole.a.iter().find(|x| x.v == name.to_string()).unwrap().a[0].clone() } else { node("field", name.to_string(), t, vec![whole.clone()]) };
                a.push(node("with", name.to_string(), Unit, vec![x]));
            }
        }
        let made = node("record", "", Record(of.clone()), a);
        Ok(match before { Some(b) => node("block", "value", Record(of), vec![b, made]), None => made })
    }

    /// As `default`, for a type as it is written: an array has as many as it says.
    fn default_of(&mut self, t: &Type) -> Out<Node> {
        let Type::Array(a) = t else { let t = self.ty(t)?; return self.default(&t) };
        let n = self.scope.size(&a.len).ok_or("an array of this length")?;
        let x = self.default_of(&a.elem)?;
        Ok(node("repeat", "", List(boxed(&x.t)), vec![x, node("int", n.to_string(), size(), vec![])]))
    }

    /// What a derived `default()` gives.
    fn default(&mut self, t: &Ty) -> Out<Node> {
        Ok(match self.see(t) {
            Record(of) => {
                let own = self.own_name(&of, "default");
                if self.scope.functions.contains(&own) { return self.own(&own, &[]) }
                if !self.item(&of).is_some_and(|i| derives(&i, "Default")) { return no("default() of this type") }
                let mut a = vec![];
                for (name, t) in self.fields(&of) { a.push(node("with", name, Unit, vec![self.default_of(&t)?])) }
                node("record", "", Record(of), a)
            }
            Choice(of) => {
                let Item::Enum(e) = &self.scope.data[&of] else { unreachable!() };
                let first = e.variants.iter().find(|v| v.attrs.iter().any(|a| a.path().is_ident("default"))).ok_or("default() of this type")?;
                node("str", first.ident.to_string(), Choice(of), vec![])
            }
            Union(of) => {
                let Item::Enum(e) = &self.scope.data[&of] else { unreachable!() };
                let first = e.variants.iter().find(|v| v.attrs.iter().any(|a| a.path().is_ident("default"))).ok_or("default() of this type")?;
                node("variant", first.ident.to_string(), Union(of), vec![])
            }
            Maybe(x) => node("nothing", "", Maybe(x), vec![]),
            t => node("empty", "", t, vec![]),
        })
    }

    fn name_of(&self, l: &Option<Label>) -> String { l.as_ref().map_or(String::new(), |l| l.name.ident.to_string()) }
    fn label(&self, l: &Option<Lifetime>) -> Out<String> {
        let name = l.as_ref().map_or(String::new(), |l| l.ident.to_string());
        // Leaving the innermost loop needs no name.
        if self.loops.last() == Some(&name) { return Ok(String::new()) }
        if !name.is_empty() && !self.loops.contains(&name) { return no("a break out of a block") }
        Ok(name)
    }
    fn body(&mut self, label: &Option<Label>, b: &Block) -> Out<Node> {
        let name = self.name_of(label);
        if !name.is_empty() && self.loops.contains(&name) { return no("two loops with one name") }
        self.loops.push(name);
        // A `loop` has said already what its breaks give.
        let other = self.results.len() < self.loops.len();
        if other { self.results.push(None) }
        let out = self.block(b);
        if other { self.results.pop(); }
        self.loops.pop();
        out
    }

    /// A condition, which may bind names with `let`.
    fn condition(&mut self, e: &Expr) -> Out<Node> {
        match e {
            Expr::Paren(p) if !matches!(&*p.expr, Expr::Let(_)) => self.condition(&p.expr),
            Expr::Let(l) => {
                if let Some((found, at, item)) = self.spot(&l.expr)? {
                    let p = self.spotted(&l.pat, &at, &item).ok_or("a pattern of this form")?;
                    return Ok(node("is", "", Bool, vec![found, p]));
                }
                let v = self.expr(&l.expr)?;
                let t = v.t.clone();
                Ok(node("is", "", Bool, vec![v, self.apart(&l.pat, &t)?]))
            }
            Expr::Binary(b) if matches!(b.op, BinOp::And(_)) => Ok(node("and", "", Bool, vec![self.condition(&b.left)?, self.condition(&b.right)?])),
            e => self.typed(e, &Bool),
        }
    }

    fn target(&mut self, e: &Expr) -> Out<Node> {
        let e = match e { Expr::Unary(ExprUnary { op: UnOp::Deref(_), expr, .. }) => expr, e => e };
        let n = self.expr(e)?;
        fn place(n: &Node) -> bool { matches!(n.k, "name" | "entry" | "held") || (matches!(n.k, "index" | "field" | "first" | "unbox") && place(&n.a[0])) }
        if !place(&n) { return no("a change to this place") }
        self.outside(&n)?;
        if n.k == "index" && matches!(self.see(&n.a[0].t), Map(..)) { return no("a change to this place") }
        Ok(n)
    }

    fn literal(&mut self, l: &Lit) -> Out<Node> {
        Ok(match l {
            Lit::Str(s) => node("str", s.value(), Str, vec![]),
            Lit::Char(c) => node("char", (c.value() as u32).to_string(), Char, vec![]),
            Lit::Byte(b) => node("int", b.value().to_string(), Num("u8"), vec![]),
            Lit::ByteStr(b) => node("list", "", List(Box::new(Num("u8"))), b.value().iter().map(|b| node("int", b.to_string(), Num("u8"), vec![])).collect()),
            Lit::Bool(b) => node("bool", b.value.to_string(), Bool, vec![]),
            Lit::Int(i) => {
                let t = match i.suffix() { "" => self.var(Hint::Whole), s => match number(s) { Some(t) => t, None => return no(format!("the type {s}")) } };
                node(if is_real(&t) { "float" } else { "int" }, i.base10_digits(), t, vec![])
            }
            Lit::Float(f) => {
                let t = match f.suffix() { "" => self.var(Hint::Real), s => match number(s) { Some(t) => t, None => return no(format!("the type {s}")) } };
                node("float", f.base10_digits(), t, vec![])
            }
            _ => return no("a literal of this form"),
        })
    }

    fn unary(&mut self, u: &ExprUnary) -> Out<Node> {
        let x = self.expr(&u.expr)?;
        let t = self.see(&x.t);
        match u.op {
            UnOp::Deref(_) => Ok(self.unboxed(x)),
            UnOp::Not(_) if t == Bool => Ok(node("not", "", Bool, vec![x])),
            UnOp::Not(_) if is_whole(&t) || matches!(t, Var(i) if self.vars[i].1 == Hint::Whole) => Ok(node("flip", "", t, vec![x])),
            UnOp::Neg(_) if matches!(&t, Record(of) if self.scope.functions.contains(&format!("{of}_neg"))) => {
                let Record(of) = &t else { unreachable!() };
                self.own(&format!("{of}_neg"), &[&u.expr])
            }
            UnOp::Neg(_) if matches!(t, Num(_)) || matches!(t, Var(i) if self.vars[i].1 != Hint::Any) => Ok(node("neg", "", t, vec![x])),
            _ => no("this operator on a value whose type isn't clear"),
        }
    }

    fn binary(&mut self, b: &ExprBinary) -> Out<Node> {
        if let BinOp::Or(_) = b.op { return Ok(node("or", "", Bool, vec![self.typed(&b.left, &Bool)?, self.typed(&b.right, &Bool)?])) }
        if let BinOp::And(_) = b.op { return Ok(node("and", "", Bool, vec![self.typed(&b.left, &Bool)?, self.typed(&b.right, &Bool)?])) }
        let op = b.op.to_token_stream().to_string();
        let change = op.len() > 1 && op.ends_with('=') && !["==", "!=", "<=", ">="].contains(&op.as_str());
        let x = if change { self.target(&b.left)? } else { self.expr(&b.left)? };
        if let Record(of) | Union(of) = self.see(&x.t) {
            let verb = match op.trim_end_matches('=') { "+" => "add", "-" => "sub", "*" => "mul", "/" => "div", "%" => "rem", "" | "!" => "eq", _ => "" };
            let method = format!("{of}_{verb}{}", if change { "_assign" } else { "" });
            // One that is there for more than one type on the right is told by that.
            if let (false, Some(t), false) = (verb.is_empty() || verb == "eq" || change, self.written(&x.t), matches!(&*b.right, Expr::Lit(_))) {
                if self.operator(&t, verb, None).is_some() {
                    let y = self.expr(&b.right)?;
                    if let Some((by, f)) = self.written(&y.t).and_then(|by| self.operator(&t, verb, Some(&by)).map(|f| (by, f))) { return self.part_for(&t, &format!("{verb}_{}", type_name(&by)), HashMap::new(), f, vec![x, y]) }
                }
            }
            if self.scope.functions.contains(&method) {
                let n = self.own(&method, &[&b.left, &b.right])?;
                return Ok(if op == "!=" { node("not", "", Bool, vec![n]) } else { n });
            }
            let order = format!("{of}_cmp");
            if let (Some(is), true) = (match op.as_str() { "<" => Some("is_lt"), "<=" => Some("is_le"), ">" => Some("is_gt"), ">=" => Some("is_ge"), _ => None }, self.scope.functions.contains(&order)) {
                let n = self.own(&order, &[&b.left, &b.right])?;
                return Ok(node("method", is, Bool, vec![n]));
            }
        }
        let y = self.expr(&b.right)?;
        let bare = op.trim_end_matches('=');
        if ["==", "!=", "<", "<=", ">", ">="].contains(&op.as_str()) {
            self.same(&x.t, &y.t)?;
            // Comparing errors, iterators or sets by themselves has no counterpart.
            return match self.see(&x.t) {
                Fault | Iter(_) | Range(_) | Heap(_) => no("a comparison of this type"),
                Set(..) | Map(..) if op != "==" && op != "!=" => no("a comparison of this type"),
                Record(_) | Choice(_) | Union(_) if op.len() == 1 || op.starts_with(['<', '>']) => {
                    let (x, y) = (self.ordered(x, false)?, self.ordered(y, false)?);
                    Ok(node("cmp", op, Bool, vec![x, y]))
                }
                _ => Ok(node("cmp", op, Bool, vec![x, y])),
            };
        }
        let (s, r) = (self.see(&x.t), self.see(&y.t));
        let numeric = |w: &Self, t: &Ty| matches!(t, Num(_)) || matches!(t, Var(i) if w.vars[*i].1 != Hint::Any);
        if bare == "<<" || bare == ">>" {
            if !numeric(self, &s) || !numeric(self, &r) || is_real(&s) { return no("a shift of a value whose type isn't clear") }
        } else if s == Str {
            if bare != "+" { return no(format!("{bare} on a string")) }
            self.same(&r, &Str)?;
        } else {
            if s == Bool && ["&", "|", "^"].contains(&bare) { self.same(&r, &Bool)? }
            else {
                // Two unknown types could still be anything.
                if !numeric(self, &s) && !numeric(self, &r) { return no("arithmetic on a value whose type isn't clear") }
                self.same(&s, &r)?;
            }
        }
        let t = self.see(&x.t);
        if change { return Ok(node("change", bare, Unit, vec![x, y])) }
        Ok(node("bin", bare, t, vec![x, y]))
    }

    fn list<'b>(&mut self, all: impl Iterator<Item = &'b Expr>) -> Out<Node> {
        let t = self.var(Hint::Any);
        let a = all.map(|e| self.typed(e, &t)).collect::<Out<Vec<_>>>()?;
        Ok(node("list", "", List(Box::new(t)), a))
    }

    fn repeat(&mut self, x: &Expr, n: &Expr) -> Out<Node> {
        let x = self.expr(x)?;
        let n = self.typed(n, &size())?;
        Ok(node("repeat", "", List(boxed(&x.t)), vec![x, n]))
    }

    fn slice(&mut self, on: Node, r: &ExprRange) -> Out<Node> {
        let t = self.see(&on.t);
        if !matches!(t, List(_) | Str) { return no("a slice of this type") }
        let end = |w: &mut Self, e: &Option<Box<Expr>>| match e { Some(e) => w.typed(e, &size()), None => Ok(node("none", "", Unit, vec![])) };
        let (from, to) = (end(self, &r.start)?, end(self, &r.end)?);
        Ok(node("slice", if matches!(r.limits, RangeLimits::Closed(_)) { "=" } else { "" }, t, vec![on, from, to]))
    }

    fn path(&mut self, p: &Path0) -> Out<Node> {
        let parts: Vec<String> = p.segments.iter().map(|s| s.ident.to_string()).collect();
        let name = parts.last().unwrap().clone();
        if parts.len() == 1 {
            if let Some(l) = self.local(&name) {
                if let Some(a) = &l.alias { return Ok(a.clone()) }
                if l.closure.is_some() { return no("a closure as a value") }
                if self.see(&l.t) == Fault { return no("the value of an error") }
                return Ok(node("name", l.name.clone(), l.t.clone(), vec![]));
            }
            // `use std::cmp::Ordering::Equal`.
            if let [.., of, last] = &self.full(&parts)[..] { if of == "Ordering" && ["Less", "Equal", "Greater"].contains(&last.as_str()) { return Ok(node("order", last.clone(), Order, vec![])) } }
            if name == "None" { let x = self.var(Hint::Any); return Ok(node("nothing", "", Maybe(Box::new(x)), vec![])) }
            if self.scope.constants.contains(&name) { return self.constant(&name) }
        }
        if let (1, Some(Item::Struct(x))) = (parts.len(), self.item(&name)) { if matches!(x.fields, Fields::Unit) { return Ok(node("record", "", Record(name), vec![])) } }
        if let Some((of, v)) = self.variant(p) {
            if let Choice(_) = of { return Ok(node("str", name, of, vec![])) }
            if !matches!(v.fields, Fields::Unit) { return no("a variant as a function") }
            return Ok(node("variant", name, of, vec![]));
        }
        let full = self.full(&parts);
        let base = &full[full.len().saturating_sub(2)..];
        if let [of, _] = base {
            if of == "Ordering" && ["Less", "Equal", "Greater"].contains(&name.as_str()) { return Ok(node("order", name, Order, vec![])) }
            let real = |w: &mut Self, t: &'static str| Ok::<_, String>(if w.scope.types.contains(of) { return no(format!("the name {}", parts.join("::"))) } else { node("limit", name.clone(), Num(t), vec![]) });
            if of == "consts" && (full.contains(&"f64".to_string()) || full.contains(&"f32".to_string())) {
                if full.contains(&"f64".to_string()) && ["PI", "E", "TAU"].contains(&name.as_str()) { return real(self, "f64") }
                return match written_float(&name, full.contains(&"f64".to_string())) { Some(n) => Ok(n), None => no(format!("the constant {}", parts.join("::"))) };
            }
            if let Some(Num(t)) = number(of) {
                let whole = is_whole(&Num(t));
                if (whole && ["MIN", "MAX", "BITS"].contains(&name.as_str())) || (!whole && ["MIN", "MAX", "EPSILON", "INFINITY", "NEG_INFINITY", "NAN", "MIN_POSITIVE"].contains(&name.as_str())) {
                    if !whole {
                        if self.scope.types.contains(of) { return no(format!("the name {}", parts.join("::"))) }
                        return if t == "f64" && name != "MIN_POSITIVE" || ["INFINITY", "NEG_INFINITY", "NAN"].contains(&name.as_str()) { real(self, t) } else { Ok(written_float(&name, t == "f64").unwrap()) };
                    }
                    let bits: u32 = if t.ends_with("size") { 64 } else { t[1..].parse().unwrap() };
                    if t == "u128" && name == "MAX" { return Ok(node("int", u128::MAX.to_string(), Num(t), vec![])) }
                    if bits == 128 && t == "i128" && name == "MIN" { return no("i128::MIN") }
                    let v: i128 = match (name.as_str(), t.starts_with('i')) { ("BITS", _) => bits as i128, ("MIN", true) => -(1i128 << (bits - 1)), ("MIN", _) => 0, (_, true) => i128::MAX >> (128 - bits), _ => (1i128 << bits) - 1 };
                    return Ok(node("int", v.to_string(), if name == "BITS" { Num("u32") } else { Num(t) }, vec![]));
                }
            }
        }
        if let [of, name] = &parts[..] {
            let own = format!("{of}_{name}");
            if self.scope.constants.contains(&own) { return self.constant(&own) }
            if let Some(n) = self.given_constant(of, name)? { return Ok(n) }
        }
        no(format!("the name {}", parts.join("::")))
    }

    /// A path with its first part looked up among the imports.
    fn full(&self, parts: &[String]) -> Vec<String> {
        match self.scope.imports.get(&parts[0]) {
            Some(p) => p.split("::").map(String::from).chain(parts[1..].iter().cloned()).collect(),
            None => parts.to_vec(),
        }
    }

    // Closures. The node's first child is the body, the others are the parameters' patterns.

    fn closure(&mut self, e: &Expr, takes: &[Ty], gives: Option<&Ty>) -> Out<Node> {
        let made;
        let c = match e {
            Expr::Closure(c) => c,
            Expr::Path(p) => {
                let names: Vec<Ident> = (0..takes.len()).map(|i| Ident::new(&format!("given{}", if i == 0 { String::new() } else { i.to_string() }), Span::call_site())).collect();
                let c: ExprClosure = parse_quote!(|#(#names),*| #p(#(#names),*));
                made = c;
                &made
            }
            _ => return no("a function made elsewhere"),
        };
        if c.inputs.len() != takes.len() { return no("a closure with other arguments") }
        self.closures += 1;
        // A break in there can't leave a loop outside.
        let loops = std::mem::take(&mut self.loops);
        let results = std::mem::take(&mut self.results);
        let out = self.within(|w| {
            let mut pats = vec![];
            for (p, t) in c.inputs.iter().zip(takes) { pats.push(w.pattern(p, t)?) }
            let body = w.expr(&c.body)?;
            if let ReturnType::Type(_, t) = &c.output { let t = w.ty(t)?; w.same(&body.t, &t)? }
            if let Some(g) = gives { w.same(&body.t, g)? }
            let t = body.t.clone();
            let mut a = vec![body];
            a.extend(pats);
            Ok(node("fn", "", t, a))
        });
        self.loops = loops;
        self.results = results;
        self.closures -= 1;
        out
    }

    fn for_loop(&mut self, l: &ExprForLoop) -> Out<Node> {
        // Changing every element in place: the name stands for the element at a counter.
        let mut over = &*l.expr;
        let mut counted = false;
        if let Expr::MethodCall(m) = over { if m.method == "enumerate" && m.args.is_empty() { over = &m.receiver; counted = true } }
        let inner = match over {
            Expr::MethodCall(m) if m.method == "iter_mut" && m.args.is_empty() => Some(&*m.receiver),
            Expr::Reference(r) if r.mutability.is_some() && !counted => Some(&*r.expr),
            _ => None,
        };
        if let Some(xs) = inner {
            let xs = self.steady(xs)?;
            let List(x) = self.see(&xs.t) else { return no("a loop that changes this type") };
            return self.within(|w| {
                let (at, item) = match &*l.pat {
                    Pat::Tuple(t) if counted && t.elems.len() == 2 => (Some(&t.elems[0]), &t.elems[1]),
                    p if !counted => (None, p),
                    _ => return no("a loop that changes this pattern"),
                };
                let Pat::Ident(item) = item else { return no("a loop that changes this pattern") };
                let counter = w.unique("at");
                let i = node("name", counter.clone(), size(), vec![]);
                let place = node("index", "", (*x).clone(), vec![xs.clone(), i.clone()]);
                let name = item.ident.to_string();
                w.locals.last_mut().unwrap().insert(name.clone(), Local { name, t: *x, fixed: true, alias: Some(place), closure: None });
                let mut first = vec![];
                if let Some(p) = at { let p = w.pattern(p, &size())?; first.push(node("let", "", Unit, vec![p, i])) }
                let mut b = w.body(&l.label, &l.body)?;
                first.append(&mut b.a);
                b.a = first;
                let len = node("method", "len", size(), vec![xs]);
                let from = node("int", "0", size(), vec![]);
                let source = node("chain", "", Iter(Box::new(size())), vec![node("range", "", Range(Box::new(size())), vec![from, len])]);
                Ok(node("for", w.name_of(&l.label), Unit, vec![node("pbind", counter, size(), vec![]), source, b]))
            });
        }
        let over = self.expr(&l.expr)?;
        // The project's own iterator is asked for the next one each time.
        if let Record(of) = self.see(&over.t) {
            if self.scope.functions.contains(&format!("{}_next", self.base(&of))) {
                let (label, x, p, b) = (&l.label, &l.expr, &l.pat, &l.body);
                let whole: Expr = parse_quote!({ let mut going_over = #x; #label while let Some(#p) = going_over.next() #b });
                return self.expr(&whole);
            }
        }
        let over = self.chain(over)?;
        let Iter(x) = over.t.clone() else { unreachable!() };
        self.within(|w| {
            let p = w.pattern(&l.pat, &x)?;
            let b = w.body(&l.label, &l.body)?;
            Ok(node("for", w.name_of(&l.label), Unit, vec![p, over, b]))
        })
    }

    /// A range in a variable, as one that is written out.
    fn both_ends(&self, n: Node, x: &Ty) -> Out<Node> {
        if !matches!(n.k, "name" | "field") { return no("a range that is worked out") }
        let end = |i: &str| node("field", i, x.clone(), vec![n.clone()]);
        Ok(node("range", "", Range(boxed(x)), vec![end("0"), end("1")]))
    }

    /// Anything that can be gone over, as a source with the steps after it.
    fn chain(&mut self, n: Node) -> Out<Node> {
        let t = match self.see(&n.t) {
            Iter(_) if n.k == "chain" => return Ok(n),
            Iter(x) => return Ok(node("chain", "", Iter(x), vec![node("rest", "", Unit, vec![n])])),
            List(x) => x,
            Range(x) if n.k != "range" => {
                let n = self.both_ends(n, &x)?;
                return self.chain(n);
            }
            Range(x) => {
                if n.a[0].k == "none" { return no("a range without a start") }
                if matches!(self.see(&x), Var(i) if self.vars[i].1 == Hint::Any) { return no("a range whose type isn't clear") }
                return Ok(node("chain", "", Iter(x), vec![n]));
            }
            Set(true, x) | Heap(x) => x,
            Map(true, k, v) => return Ok(node("chain", "", Iter(Box::new(Tuple(vec![*k, *v]))), vec![node("items", "", Unit, vec![n])])),
            // `settle` looks whether the order matters.
            Set(false, x) => return Ok(node("chain", "", Iter(x.clone()), vec![node("items", UNORDERED, Unit, vec![node("method", "members", List(x), vec![n])])])),
            Map(false, k, v) => {
                let x = Tuple(vec![*k, *v]);
                return Ok(node("chain", "", Iter(boxed(&x)), vec![node("items", UNORDERED, Unit, vec![node("method", "entries", List(Box::new(x)), vec![n])])]));
            }
            _ => return no("going over this type"),
        };
        Ok(node("chain", "", Iter(t), vec![node("items", "", Unit, vec![n])]))
    }

    /// One more step of a chain, or what ends it.
    fn step(&mut self, mut on: Node, m: &ExprMethodCall) -> Out<Node> {
        let Iter(x) = self.see(&on.t) else { unreachable!() };
        let x = *x;
        // The letters that one letter becomes.
        if m.method == "to_string" && self.see(&x) == Char { return Ok(node("end", "collect", Str, vec![on])) }
        let name = m.method.to_string();
        let args: Vec<&Expr> = m.args.iter().collect();
        let turbofish = m.turbofish.as_ref().and_then(|t| t.args.first()).and_then(|a| if let GenericArgument::Type(t) = a { Some(t.clone()) } else { None });
        // Lists in lists are put together before some are taken, as only one loop is left at once.
        if let ("take", [n], true) = (name.as_str(), &args[..], on.a.iter().any(|s| s.k == "flat_map" || s.k == "flatten")) {
            let n = self.typed(n, &size())?;
            let list = node("end", "collect", List(boxed(&x)), vec![on]);
            return Ok(node("chain", "", Iter(boxed(&x)), vec![node("items", "", Unit, vec![list]), node("take", "", Unit, vec![n])]));
        }
        let mut add = |k: &'static str, t: Ty, a: Vec<Node>| { on.a.push(node(k, "", Unit, a)); on.t = Iter(Box::new(t)); Ok(on.clone()) };
        let ends = |k: &str, t: Ty, mut a: Vec<Node>, on: Node| { a.insert(0, on); Ok(node("end", k, t, a)) };
        match (name.as_str(), &args[..]) {
            ("iter" | "into_iter" | "by_ref" | "fuse" | "copied" | "cloned", []) => if name == "by_ref" { no("by_ref()") } else { Ok(on) },
            ("map", [f]) => { let f = self.closure(f, &[x], None)?; let t = f.t.clone(); add("map", t, vec![f]) }
            ("filter", [f]) => { let f = self.closure(f, &[x.clone()], Some(&Bool))?; add("filter", x, vec![f]) }
            ("take_while", [f]) => { let f = self.closure(f, &[x.clone()], Some(&Bool))?; add("take_while", x, vec![f]) }
            ("skip_while", [f]) => { let f = self.closure(f, &[x.clone()], Some(&Bool))?; add("skip_while", x, vec![f]) }
            ("filter_map", [f]) => { let y = self.var(Hint::Any); let f = self.closure(f, &[x], Some(&Maybe(boxed(&y))))?; add("filter_map", y, vec![f]) }
            ("flat_map", [f]) => {
                let mut f = self.closure(f, &[x], None)?;
                let inner = f.a.remove(0);
                let inner = self.chain(inner)?;
                let Iter(y) = inner.t.clone() else { unreachable!() };
                f.a.insert(0, inner);
                add("flat_map", *y, vec![f])
            }
            ("flatten", []) => match self.see(&x) { List(y) => add("flatten", *y, vec![]), Maybe(y) | Outcome(y) => add("present", *y, vec![]), _ => no("flatten() on this type") },
            ("enumerate", []) => add("enumerate", Tuple(vec![size(), x]), vec![]),
            ("rev", []) => add("rev", x, vec![]),
            ("take" | "skip" | "step_by", [n]) => {
                let n = self.typed(n, &size())?;
                add(match name.as_str() { "take" => "take", "skip" => "skip", _ => "step_by" }, x, vec![n])
            }
            ("zip" | "chain", [o]) => {
                let o = self.expr(o)?;
                let o = self.chain(o)?;
                let Iter(y) = o.t.clone() else { unreachable!() };
                if name == "chain" { self.same(&x, &y)?; return add("chain", x, vec![o]) }
                add("zip", Tuple(vec![x, *y]), vec![o])
            }
            ("sum" | "product", []) => {
                let t = match turbofish { Some(t) => { let t = self.ty(&t)?; self.same(&t, &x)?; t } None => x };
                if matches!(self.see(&t), Var(i) if self.vars[i].1 == Hint::Any) { return no("a sum whose type isn't clear") }
                ends(&name, t, vec![], on)
            }
            ("count", []) => ends("count", size(), vec![], on),
            ("peekable", []) => Ok(on),
            ("next", []) => { let n = node("int", "0", size(), vec![]); ends("nth", Maybe(Box::new(x)), vec![n], on) }
            ("next_back", []) => { on.a.push(node("rev", "", Unit, vec![])); let n = node("int", "0", size(), vec![]); ends("nth", Maybe(Box::new(x)), vec![n], on) }
            ("last" | "min" | "max", []) => ends(&name, Maybe(Box::new(x)), vec![], on),
            ("nth", [n]) => { let n = self.typed(n, &size())?; ends("nth", Maybe(Box::new(x)), vec![n], on) }
            ("any" | "all", [f]) => { let f = self.closure(f, &[x], Some(&Bool))?; ends(&name, Bool, vec![f], on) }
            ("position", [f]) => { let f = self.closure(f, &[x], Some(&Bool))?; ends("position", Maybe(Box::new(size())), vec![f], on) }
            ("find", [f]) => { let f = self.closure(f, &[x.clone()], Some(&Bool))?; ends("find", Maybe(Box::new(x)), vec![f], on) }
            ("find_map", [f]) => { let y = self.var(Hint::Any); let f = self.closure(f, &[x], Some(&Maybe(boxed(&y))))?; ends("find_map", Maybe(Box::new(y)), vec![f], on) }
            ("min_by" | "max_by", [f]) => { let f = self.closure(f, &[x.clone(), x.clone()], Some(&Order))?; ends(&name, Maybe(Box::new(x)), vec![f], on) }
            ("reduce", [f]) => { let f = self.closure(f, &[x.clone(), x.clone()], Some(&x))?; ends(&name, Maybe(Box::new(x)), vec![f], on) }
            ("partition", [f]) => { let f = self.closure(f, &[x.clone()], Some(&Bool))?; let y = List(Box::new(x)); ends(&name, Tuple(vec![y.clone(), y]), vec![f], on) }
            ("unzip", []) => {
                let (a, b) = (self.var(Hint::Any), self.var(Hint::Any));
                self.same(&x, &Tuple(vec![a.clone(), b.clone()]))?;
                ends(&name, Tuple(vec![List(Box::new(a)), List(Box::new(b))]), vec![], on)
            }
            ("for_each", [f]) => { let f = self.closure(f, &[x], Some(&Unit))?; ends("for_each", Unit, vec![f], on) }
            ("fold", [first, f]) => {
                let first = self.expr(first)?;
                let t = first.t.clone();
                let f = self.closure(f, &[t.clone(), x], Some(&t))?;
                ends("fold", t, vec![first, f], on)
            }
            ("rfold", [_, _]) => { let on = self.step(on, &m_of("rev", &[]))?; self.step(on, &m_of("fold", &args)) }
            ("min_by_key" | "max_by_key", [f]) => { let f = self.closure(f, &[x.clone()], None)?; ends(&name, Maybe(Box::new(x)), vec![f], on) }
            ("collect", []) => {
                let t = match turbofish { Some(t) => self.ty(&t)?, None => self.var(Hint::Any) };
                // What it makes may only be said later; `settle` looks at that.
                if let Some(of) = match self.see(&t) { List(y) => Some(*y), Set(_, y) => Some(*y), Map(_, k, v) => Some(Tuple(vec![*k, *v])), _ => None } { self.same(&of, &x)? }
                ends("collect", t, vec![], on)
            }
            _ => no(format!("{name}() on an iterator")),
        }
    }

    /// Whether what ends a chain gives the same in every order.
    fn any_order(&self, n: &Node) -> bool {
        if n.k != "end" || !n.a[0].a[1..].iter().all(|s| matches!(s.k, "map" | "filter" | "filter_map")) { return false }
        match n.v.as_str() {
            "count" | "min" | "max" | "any" | "all" => true,
            "sum" | "product" => is_whole(&self.see(&n.t)) || matches!(self.see(&n.t), Var(i) if self.vars[i].1 == Hint::Whole),
            "collect" => matches!(self.see(&n.t), Set(..)) || (matches!(self.see(&n.t), Map(..)) && Self::keeps_keys(&n.a[0])),
            _ => false,
        }
    }

    /// Whether what goes over a map or a set gives pairs that still have its own keys, so that none is lost to another.
    fn keeps_keys(chain: &Node) -> bool {
        let whole = chain.a[0].a[0].v == "entries";
        chain.a[1..].iter().filter(|s| s.k != "filter").enumerate().all(|(i, s)| {
            let f = &s.a[0];
            let key = f.a.get(1).map(|p| if whole && p.k == "ptuple" { &p.a[0] } else { p }).filter(|p| p.k == "pbind" && (i == 0) && (!whole || f.a[1].k == "ptuple"));
            s.k == "map" && f.a[0].k == "tuple" && f.a[0].a[0].k == "name" && key.is_some_and(|p| p.v == f.a[0].a[0].v)
        }) && (whole || chain.a.len() > 1)
    }

    /// Whether a loop over a hash table does the same in every order: what it changes outside it only adds to, sets to
    /// one value, or changes in another place each time, and it looks at nothing that it changes.
    fn any_order_loop(&self, n: &Node) -> bool {
        #[derive(Default)]
        struct Seen { written: HashSet<String>, own: HashSet<String>, sets: HashMap<String, String>, how: HashMap<String, String>, gives: HashSet<String>, leaves: bool, adds: bool }
        fn text(n: &Node) -> String { format!("{}{}({})", n.k, n.v, n.a.iter().map(text).collect::<Vec<_>>().join(",")) }
        fn root(n: &Node) -> String { if n.k == "name" { n.v.clone() } else { n.a.first().map_or(String::new(), root) } }
        fn names(p: &Node, out: &mut HashSet<String>) { if p.k == "pbind" { out.insert(p.v.clone()); } p.a.iter().for_each(|x| names(x, out)) }
        fn constant(n: &Node) -> bool { matches!(n.k, "bool" | "int" | "str" | "char" | "unit" | "nothing" | "float" | "fault") || (n.k == "some" && constant(&n.a[0])) }
        fn whole(w: &Walk, t: &Ty) -> bool { is_whole(&w.see(t)) || matches!(w.see(t), Bool) || matches!(w.see(t), Var(i) if w.vars[i].1 == Hint::Whole) }
        /// Notes the changes of a statement, and says whether they are all of the kinds that may come in any order.
        fn look(w: &Walk, n: &Node, keys: &HashSet<String>, s: &mut Seen) -> bool {
            let one = |s: &mut Seen, to: &Node, how: &str| {
                let name = root(to);
                if s.own.contains(&name) { return true }
                s.written.insert(name.clone());
                s.how.entry(name).or_insert(how.to_string()) == how
            };
            match n.k {
                "let" => { names(&n.a[0], &mut s.own); n.a.len() == 2 }
                "block" | "if" | "match" | "arm" | "while" | "for" => { if n.k == "for" { names(&n.a[0], &mut s.own) } n.a.iter().all(|x| look(w, x, keys, s)) }
                "change" if whole(w, &n.a[0].t) && ["+", "*", "|", "&", "^"].contains(&n.v.as_str()) => {
                    if n.a[0].k == "entry" && !constant(&n.a[0].a[2]) { return false }
                    s.adds = true;
                    one(s, &n.a[0], &n.v)
                }
                "set" if s.own.contains(&root(&n.a[0])) => true,
                "set" if n.a[0].k == "index" && n.a[0].a[1].k == "name" && keys.contains(&n.a[0].a[1].v) => { s.adds = true; one(s, &n.a[0], "place") }
                "set" if n.a[0].k == "name" && constant(&n.a[1]) => {
                    let (name, v) = (n.a[0].v.clone(), text(&n.a[1]));
                    *s.sets.entry(name).or_insert(v.clone()) == v && one(s, &n.a[0], "set")
                }
                "method" if n.v == "insert" && s.own.contains(&root(&n.a[0])) => true,
                "method" if n.v == "insert" && matches!(w.see(&n.a[0].t), Set(..)) => { s.adds = true; one(s, &n.a[0], "insert") }
                "method" if n.v == "insert" && matches!(w.see(&n.a[0].t), Map(..)) => { s.adds = true; n.a[1].k == "name" && keys.contains(&n.a[1].v) && one(s, &n.a[0], "place") }
                "return" => { s.gives.insert(text(&n.a[0])); constant(&n.a[0]) }
                "break" => { s.leaves = true; n.v.is_empty() }
                "continue" => n.v.is_empty(),
                "set" | "change" | "sets" | "swap" | "take" | "mut" | "written" | "panic" | "assert" | "within" | "loop" | "replace" | "entry" | "drop" | "try" | "fault" => false,
                "method" if ["push", "push_str", "pop", "remove", "clear", "extend", "sort", "truncate", "drain", "append", "retain", "next", "pop_front", "extend_from_slice", "copy_into"].contains(&n.v.as_str()) => false,
                _ => n.a.iter().all(|x| look(w, x, keys, s)),
            }
        }
        // Whether anything that is changed outside is also looked at. The place of a change is not a look.
        fn reads(n: &Node, s: &Seen) -> bool {
            match n.k {
                "name" => s.written.contains(&n.v),
                "set" | "change" => n.a[0].a.iter().skip(1).any(|x| reads(x, s)) || reads(&n.a[1], s),
                "method" if n.v == "insert" => n.a[1..].iter().any(|x| reads(x, s)),
                _ => n.a.iter().any(|x| reads(x, s)),
            }
        }
        let mut keys = HashSet::new();
        let (pat, source) = (&n.a[0], &n.a[1]);
        if source.a.len() != 1 { return false }
        match source.a[0].a[0].v.as_str() {
            "entries" if pat.k == "ptuple" => names(&pat.a[0], &mut keys),
            "members" | "keys" => names(pat, &mut keys),
            _ => {}
        }
        let mut s = Seen::default();
        names(pat, &mut s.own);
        if !look(self, &n.a[2], &keys, &mut s) || reads(&n.a[2], &s) { return false }
        // Leaving early is only the same when nothing else has been changed by then.
        (s.gives.is_empty() || (s.gives.len() == 1 && s.written.is_empty())) && (!s.leaves || !s.adds)
    }

    /// Looks at every `collect` and `into` again, now that their types are known. Again and again, as one can settle another.
    /// Only the `last` time everything must have its type.
    fn settle(&mut self, n: &Node, last: bool) -> Out<()> {
        for (i, x) in n.a.iter().enumerate() {
            self.settle(x, last)?;
            if x.k == "chain" && x.a[0].v == UNORDERED && !(i == 0 && self.any_order(n)) && !(n.k == "for" && i == 1 && self.any_order_loop(n)) { return no("going over a hash table, whose order varies") }
        }
        if n.k == "end" && n.v == "collect" {
            let Iter(x) = self.see(&n.a[0].t) else { unreachable!() };
            match self.see(&n.t) {
                Var(_) if !last => {}
                List(y) | Set(_, y) => self.same(&x, &y)?,
                Map(_, k, v) => self.same(&x, &Tuple(vec![*k, *v]))?,
                Str => if !matches!(self.see(&x), Char | Str) && (last || !matches!(self.see(&x), Var(_))) { return no("collect() of this type to a string") },
                Maybe(y) => match self.see(&y) {
                    Var(_) if !last => {}
                    List(y) => self.same(&x, &Maybe(y))?,
                    Str => if !matches!(self.see(&x), Maybe(y) if matches!(self.see(&y), Char | Str)) { return no("collect() to this type") },
                    _ => return no("collect() to this type"),
                },
                Outcome(y) => match self.see(&y) {
                    Var(_) if !last => {}
                    List(y) => self.same(&x, &Outcome(y))?,
                    Str => if !matches!(self.see(&x), Outcome(y) if matches!(self.see(&y), Char | Str)) { return no("collect() to this type") },
                    _ => return no("collect() to this type"),
                },
                _ => return no("collect() to a type that isn't clear"),
            }
        }
        if last && n.k == "into" && matches!(self.see(&n.t), Var(_)) { return no("into() to a type that isn't clear") }
        Ok(())
    }

    // Calls.

    fn call(&mut self, c: &ExprCall) -> Out<Node> {
        let Expr::Path(p) = &*c.func else {
            let f = self.expr(&c.func)?;
            let Func(takes, gives) = self.see(&f.t) else { return no("a call to a value") };
            if takes.len() != c.args.len() || f.k != "field" { return no("a call to a value") }
            let mut a = vec![f];
            for (e, t) in c.args.iter().zip(&takes) { a.push(self.typed(e, t)?) }
            return Ok(node("handed", "", *gives, a));
        };
        let parts: Vec<String> = p.path.segments.iter().map(|s| s.ident.to_string()).collect();
        let name = parts.last().unwrap().clone();
        let args: Vec<&Expr> = c.args.iter().collect();
        // `<[u8; 8]>::try_from(bytes)` looks at how many there are.
        if let (Some(Type::Array(t)), "try_from", [x]) = (p.qself.as_ref().map(|q| &*q.ty), name.as_str(), &args[..]) {
            let x = match x { Expr::Reference(r) => &*r.expr, x => *x };
            if !Self::quiet(x) { return no("a call to try_from") }
            let n = &t.len;
            return self.expr(&parse_quote!((if #x.len() == #n { Ok(#x.to_vec()) } else { Err(()) })));
        }
        if let Some((of @ Union(_), v)) = self.variant(&p.path) {
            if v.fields.len() != args.len() { return no("a variant of this form") }
            let mut a = vec![];
            for (i, (e, f)) in args.iter().zip(&v.fields).enumerate() { let t = self.ty(&f.ty)?; a.push(node("with", field_name(i, f), Unit, vec![self.typed(e, &t)?])) }
            return Ok(node("variant", name, of, a));
        }
        if parts.len() == 1 {
            if let Some(l) = self.local(&name) {
                let Some(kept) = l.closure.clone() else {
                    let (name, t) = (l.name.clone(), self.see(&l.t));
                    let Func(takes, gives) = &t else { return no("a call to a value") };
                    if takes.len() != args.len() { return no("a function with other arguments") }
                    let mut a = vec![node("name", name, t.clone(), vec![])];
                    for (e, t) in args.iter().zip(takes) { a.push(self.typed(e, t)?) }
                    return Ok(node("handed", "", (**gives).clone(), a));
                };
                if kept.takes.len() != args.len() { return no("a closure with other arguments") }
                let mut a = vec![];
                for (e, t) in args.iter().zip(&kept.takes) { a.push(self.typed(e, t)?) }
                let locals = std::mem::replace(&mut self.locals, kept.locals.clone());
                let f = self.closure(&Expr::Closure(kept.code.clone()), &kept.takes, None);
                self.locals = locals;
                let f = f?;
                let t = f.t.clone();
                a.insert(0, f);
                return Ok(node("apply", "", t, a));
            }
            if let Some(fields) = self.in_order(&name) {
                if fields.len() != args.len() { return no("a struct of this form") }
                let mut a = vec![];
                for (e, (name, t)) in args.iter().zip(fields) { let t = self.ty(&t)?; a.push(node("with", name, Unit, vec![self.typed(e, &t)?])) }
                return Ok(node("record", "", Record(name), a));
            }
            match (name.as_str(), &args[..]) {
                ("from_ref", [x]) if !self.scope.functions.contains("from_ref") => { let x = self.expr(x)?; let x = self.unboxed(x); return Ok(node("list", "", List(boxed(&x.t)), vec![x])) }
                ("p2b_below", [x, n]) => { let (x, n) = (self.typed(x, &size())?, self.typed(n, &size())?); return Ok(node("call", "below", size(), vec![x, n])) }
                ("Some", [x]) => { let x = self.expr(x)?; return Ok(node("some", "", Maybe(boxed(&x.t)), vec![x])) }
                ("Ok", [x]) => { let x = self.expr(x)?; return Ok(node("some", "", Outcome(boxed(&x.t)), vec![x])) }
                ("Err", [x]) => {
                    // Its type can say what a number is.
                    if let Some(t) = self.fault.clone() { if let (Ok(t), Ok(x)) = (self.ty(&t), self.expr(x)) { let _ = self.same(&x.t, &t); } }
                    let a = self.effects(x)?;
                    let t = self.var(Hint::Any);
                    return Ok(node("fault", "", Outcome(Box::new(t)), a));
                }
                _ => {}
            }
        }
        if self.scope.functions.contains(&name) && (parts.len() == 1 || (parts.len() == 2 && parts[0] == "self")) { return self.own(&name, &args) }
        if parts.len() == 2 && self.item(&parts[0]).is_some() {
            let method = self.own_name(&parts[0], &name);
            // `Sheet::size(w)` can be something else for every form of the type, which no argument shows.
            if let (true, Some(f)) = (method != format!("{}_{name}", parts[0]), self.generic.get(&method)) { return self.for_form(&parts[0], &method, f, &args) }
            // The same for `Sheet::<_>::size(w)`, where nothing says any more which form it is.
            let unknown = matches!(&p.path.segments[0].arguments, PathArguments::AngleBracketed(a) if a.args.iter().any(|a| matches!(a, GenericArgument::Type(Type::Infer(_)))));
            if let (true, Some(f)) = (unknown, self.generic.get(&method)) { if parts::is_hidden(f) { return no(format!("a call to {method} for a form that isn't clear")) } }
            if self.scope.functions.contains(&method) { return self.own(&method, &args) }
            if name == "default" && args.is_empty() { let t = self.ty(&parse_str::<Type>(&parts[0]).unwrap())?; return self.default(&t) }
            let on = self.ty(&parse_str::<Type>(&parts[0]).unwrap())?;
            if let Some(n) = self.given_function(&on, &name, None, None, &args)? { return Ok(n) }
        }
        // `Float::exponent(x)`.
        if parts.len() == 2 && self.scope.traits.contains(&parts[0]) && !args.is_empty() {
            let asks = match &p.path.segments[0].arguments { PathArguments::AngleBracketed(a) => a.args.iter().find_map(|a| if let GenericArgument::Type(t) = a { Some(t.clone()) } else { None }), _ => None };
            // `Invert::invert(self)` changes what it is handed.
            let trait_ = self.file.items.iter().find_map(|i| if let Item::Trait(t) = i { (t.ident == parts[0]).then_some(t) } else { None });
            let changes = trait_.is_some_and(|t| t.items.iter().any(|x| matches!(x, TraitItem::Fn(f) if f.sig.ident == name && f.sig.receiver().is_some_and(|r| r.reference.is_some() && r.mutability.is_some()))));
            let first = if changes { let to = self.target(match args[0] { Expr::Reference(r) => &*r.expr, e => e })?; let t = to.t.clone(); node("mut", "", t, vec![to]) } else { self.expr(args[0])? };
            let t = first.t.clone();
            // It has a name of its own, unless the type has a method with that name too.
            if let Record(of) | Union(of) | Choice(of) = self.see(&t) {
                let method = self.own_name(&of, &name);
                if asks.is_none() && self.methods.get(&method).is_some_and(|m| m.of_trait) { return self.own(&method, &args) }
            }
            return self.given_function(&t, &name, asks, Some(first), &args[1..])?.ok_or(format!("a call to {}", parts.join("::")));
        }
        self.library(c, parts, name, args)
    }

    /// A call to a function or a method of the module. A generic one is written out where it is called with other types than
    /// those that it is taken for.
    fn own(&mut self, name: &str, args: &[&Expr]) -> Out<Node> {
        if self.scope.idle.contains(name) { return Ok(node("block", "", Unit, vec![])) }
        let Some(whole) = self.generic.get(name) else { return self.own_call(name, args) };
        let (vars, used, places) = (self.vars.clone(), self.used.clone(), self.places.clone());
        // One that takes functions that no input stands for has no body of its own.
        let place = Place { module: self.module, scope: self.scope };
        let apart = functions(self.file).find(|f| f.sig.ident == name).is_some_and(|f| f.sig.inputs.iter().any(|a| matches!(a, FnArg::Typed(a) if matches!(&*a.ty, Type::BareFn(f) if place.function(f).is_empty()))));
        let why = if apart { format!("a call to {name}, which can't be painted") } else { match self.own_call(name, args) { Ok(n) => return Ok(n), Err(why) => why } };
        (self.vars, self.used, self.places) = (vars, used, places);
        if self.writing.contains(&name.to_string()) { return Err(why) }
        let (vars, used, places, constants) = (self.vars.clone(), self.used.clone(), self.places.clone(), self.constants.clone());
        let why = match self.written_out(name, whole, args, why) { Ok(n) => return Ok(n), Err(why) => why };
        (self.vars, self.used, self.places, self.constants) = (vars, used, places, constants);
        // There is no other way for one that is handed a closure.
        if args.iter().any(|a| matches!(a, Expr::Closure(_))) { return Err(why) }
        self.generic_call(name, whole, args, None).map_err(|e| if e.contains("a call to") { why } else { e })
    }

    /// A generic function as a closure that is written out where it is called.
    fn written_out(&mut self, name: &str, whole: &ItemFn, args: &[&Expr], why: String) -> Out<Node> {
        let Some(mut c) = crate::plain::as_closure(whole) else { return Err(why) };
        if let (Some((of, t)), Expr::Block(b)) = (&self.wanted, &mut *c.body) { if *of == written_args(args) { let t = t.clone(); self.last_as_wanted(&mut b.block, &t); c.output = ReturnType::Default } }
        let mut a = vec![];
        // A closure that it is handed is written out in turn, wherever it is called.
        let mut handed = HashMap::new();
        for (e, p) in args.iter().zip(std::mem::take(&mut c.inputs)) {
            let known = match e { Expr::Path(x) => x.path.get_ident().and_then(|i| self.local(&i.to_string())).and_then(|l| l.closure.clone()), _ => None };
            let kept = match e {
                Expr::Closure(x) => Some(std::rc::Rc::new(Kept { code: x.clone(), takes: x.inputs.iter().map(|_| self.var(Hint::Any)).collect(), locals: self.locals.clone() })),
                _ => known,
            };
            if let (Some(kept), Pat::Type(PatType { pat, .. })) = (kept, &p) {
                let Pat::Ident(name) = &**pat else { return Err(why) };
                let name = name.ident.to_string();
                handed.insert(name.clone(), Local { name, t: Fault, fixed: true, alias: None, closure: Some(kept) });
                continue;
            }
            c.inputs.push(p);
            let Some(Pat::Type(p)) = c.inputs.last() else { return Err(why) };
            // `Found<_>` can be any of its forms.
            let t = if self.is_open(&p.ty) { self.var(Hint::Any) } else { self.ty(&p.ty)? };
            a.push(self.typed(e, &t)?);
        }
        if matches!(&c.output, ReturnType::Type(_, t) if self.is_open(t)) { c.output = ReturnType::Default }
        for p in &mut c.inputs { if let Pat::Type(t) = p { if self.is_open(&t.ty) { *p = (*t.pat).clone() } } }
        let takes: Vec<Ty> = a.iter().map(|x| x.t.clone()).collect();
        let locals = std::mem::replace(&mut self.locals, vec![handed]);
        self.writing.push(name.into());
        let f = self.closure(&Expr::Closure(c), &takes, None);
        self.writing.pop();
        self.locals = locals;
        let f = f?;
        let t = f.t.clone();
        a.insert(0, f);
        Ok(node("apply", "", t, a))
    }

    fn own_call(&mut self, name: &str, args: &[&Expr]) -> Out<Node> {
        {
            let f = functions(self.file).find(|f| f.sig.ident == name).ok_or("a call to a function that is left out")?.clone();
            if !f.sig.generics.params.iter().all(|g| matches!(g, GenericParam::Lifetime(_))) { return no(format!("a call to {name}, which is generic")) }
            let mut a = vec![];
            let mut before = vec![];
            for (e, p) in args.iter().zip(&f.sig.inputs) {
                let FnArg::Typed(p) = p else { return no("a method") };
                let t = self.ty(&p.ty)?;
                if self.changes.get(name).is_some_and(|c| c.at.contains(&a.len())) {
                    let e = match e { Expr::Reference(r) => &r.expr, e => *e };
                    if matches!(e, Expr::Call(_) | Expr::Try(_) | Expr::Struct(_)) || matches!(e, Expr::MethodCall(m) if m.method == "clone") {
                        // Something that was only made for this call gets a name, to be changed.
                        let v = self.typed(e, &t)?;
                        let name = self.unique("made");
                        before.push(node("let", "", Unit, vec![node("pbind", name.clone(), t.clone(), vec![]), v]));
                        a.push(node("mut", "", t.clone(), vec![node("name", name, t, vec![])]));
                        continue;
                    }
                    let to = self.target(e)?;
                    let to = self.fitting(to, &t)?;
                    a.push(node("mut", "", t, vec![to]));
                    continue;
                }
                a.push(self.typed(e, &t)?);
            }
            let output = match self.changes.get(name) { Some(c) => c.output.clone(), None => match &f.sig.output { ReturnType::Type(_, t) => Some((**t).clone()), _ => None } };
            let t = match &output { None => Unit, Some(t) => self.ty(t)? };
            let call = node("own", self.place(name), t.clone(), a);
            if before.is_empty() { return Ok(call) }
            before.push(call);
            Ok(node("block", if self.see(&t) == Unit { "" } else { "value" }, t, before))
        }
    }

    fn library(&mut self, c: &ExprCall, parts: Vec<String>, name: String, args: Vec<&Expr>) -> Out<Node> {
        let Expr::Path(p) = &*c.func else { return no("a call to a value") };
        let full = self.full(&parts);
        if full.len() < 2 { return no(format!("a call to {name}")) }
        let of = full[full.len() - 2].clone();
        if self.scope.types.contains(&of) { return no(format!("a call to {}", parts.join("::"))) }
        let all = parts.join("::");
        let unknown = || no(format!("a call to {all}"));
        if of == "mem" {
            let handed = self.handed.clone();
            let unref = |e: &Expr| match e {
                Expr::Reference(r) if r.mutability.is_some() => Some((*r.expr).clone()),
                Expr::Path(p) if p.path.get_ident().is_some_and(|i| handed.contains(&i.to_string())) => Some(e.clone()),
                _ => None,
            };
            return match (name.as_str(), &args[..]) {
                ("swap", [a, b]) => {
                    let (Some(a), Some(b)) = (unref(a), unref(b)) else { return unknown() };
                    let (a, b) = (self.target(&a)?, self.target(&b)?);
                    self.same(&a.t, &b.t)?;
                    Ok(node("swap", "", Unit, vec![a, b]))
                }
                ("replace", [a, x]) => {
                    let Some(a) = unref(a) else { return unknown() };
                    let a = self.target(&a)?;
                    let x = self.typed(x, &a.t.clone())?;
                    Ok(node("replace", "", a.t.clone(), vec![a, x]))
                }
                ("size_of", []) => match size_of(&c.func).and_then(|t| width(&t)) { Some(n) => Ok(node("int", n.to_string(), size(), vec![])), None => self.bytes_of(&c.func).ok_or(format!("a call to {all}")) },
                ("take", [a]) => { let Some(a) = unref(a) else { return unknown() }; let a = self.target(&a)?; Ok(node("take", "", a.t.clone(), vec![a])) }
                _ => unknown(),
            };
        }
        if let ("ascii", "escape_default", [x]) = (of.as_str(), name.as_str(), &args[..]) {
            let x = self.typed(x, &Num("u8"))?;
            return self.chain(node("call", "escape_default", List(Box::new(Num("u8"))), vec![x]));
        }
        if of == "cmp" && name == "Reverse" && args.len() == 1 { let x = self.expr(args[0])?; return Ok(node("flipped", "", Flip(boxed(&x.t)), vec![x])) }
        if of == "cmp" && (name == "min" || name == "max") && args.len() == 2 {
            let x = self.expr(args[0])?;
            let y = self.typed(args[1], &x.t.clone())?;
            return Ok(node("method", name, x.t.clone(), vec![x, y]));
        }
        if let ("Cow", "Owned" | "Borrowed", [x]) = (of.as_str(), name.as_str(), &args[..]) { return self.expr(x) }
        if ["Box", "Rc", "Arc"].contains(&of.as_str()) {
            return match (name.as_str(), &args[..]) { ("new" | "clone" | "from", [x]) => {
                let x = self.expr(x)?;
                if matches!(self.see(&x.t), Record(of) | Union(of) if self.scope.rounds.contains(&of)) && name != "clone" { return Ok(node("boxed", "", Own(boxed(&x.t)), vec![x])) }
                Ok(x)
            }
            _ => unknown() };
        }
        // Also `Iterator::collect(xs)`.
        if let ("FromIterator", "from_iter", [x]) = (of.as_str(), name.as_str(), &args[..]) { return self.expr(&parse_quote!(#x.into_iter().collect())) }
        if ["Iterator", "IntoIterator", "ToString", "Clone", "Into", "TryInto", "Ord", "PartialOrd"].contains(&of.as_str()) && !args.is_empty() {
            let mut m = m_of(&name, &args[1..]);
            *m.receiver = args[0].clone();
            return self.method(&m);
        }
        if let ("slice", "from_ref", [x]) = (of.as_str(), name.as_str(), &args[..]) { let x = self.expr(x)?; let x = self.unboxed(x); return Ok(node("list", "", List(boxed(&x.t)), vec![x])) }
        // `Option::is_some` and the like: the first argument is what it is called on.
        if ["Option", "Result", "slice"].contains(&of.as_str()) && !args.is_empty() {
            let first = self.expr(args[0])?;
            return self.known_method(first, &name, &args[1..], None);
        }
        if let (Some(t), [x]) = (of.strip_prefix("NonZero").and_then(|t| number(&t.to_lowercase())), &args[..]) {
            let x = self.typed(x, &t)?;
            return match name.as_str() { "new" => Ok(node("call", "above_zero", Maybe(Box::new(t)), vec![x])), "new_unchecked" => Ok(x), _ => unknown() };
        }
        if of == "mem" || full.last().is_some_and(|l| l == "size_of") {
            if let Some(n) = self.bytes_of(&c.func) { return Ok(n) }
        }
        // The container's own type arguments, as in Vec::<u8>::new.
        let said = {
            let at = p.path.segments.len().checked_sub(2);
            match at { Some(i) => { let mut path = p.path.clone(); while path.segments.len() > i + 1 { path.segments.pop(); } while path.segments.last().is_some_and(|s| s.ident.to_string() == "") { path.segments.pop(); } 
                let trimmed: Path0 = Path0 { leading_colon: None, segments: path.segments.into_pairs().map(|p| p.into_value()).collect() }; Some(trimmed) } None => None }
        };
        let holder = match of.as_str() {
            "Vec" | "VecDeque" | "LinkedList" => { let x = self.var(Hint::Any); Some(List(Box::new(x))) }
            "BinaryHeap" => { let x = self.var(Hint::Any); Some(Heap(Box::new(x))) }
            "HashSet" | "BTreeSet" => { let x = self.var(Hint::Any); Some(Set(of == "BTreeSet", Box::new(x))) }
            "HashMap" | "BTreeMap" => { let (k, v) = (self.var(Hint::Any), self.var(Hint::Any)); Some(Map(of == "BTreeMap", Box::new(k), Box::new(v))) }
            "String" => Some(Str),
            _ => None,
        };
        if let Some(t) = holder {
            if let Some(s) = said.filter(|s| !s.segments.last().unwrap().arguments.is_none()) { let s = self.ty(&Type::Path(TypePath { qself: None, path: s }))?; self.same(&s, &t)? }
            return match (name.as_str(), &args[..]) {
                ("new", []) | ("default", []) => Ok(node("empty", "", t, vec![])),
                ("with_capacity", [n]) => { let n = self.typed(n, &size())?; Ok(node("empty", "", t, vec![n])) }
                ("from", [x]) => {
                    let x = self.expr(x)?;
                    match (&t, self.see(&x.t)) {
                        (Str, Str) => Ok(x),
                        (Str, Char) => Ok(node("method", "to_string", Str, vec![x])),
                        (List(_), List(_)) => { self.same(&t, &x.t)?; Ok(x) }
                        (Heap(y), List(z)) => { self.same(y, &z)?; Ok(node("call", "heap_of", t.clone(), vec![x])) }
                        (Set(_, y), List(z)) => { self.same(y, &z)?; let on = self.chain(x)?; Ok(node("end", "collect", t.clone(), vec![on])) }
                        (Map(_, k, v), List(z)) => { self.same(&Tuple(vec![(**k).clone(), (**v).clone()]), &z)?; let on = self.chain(x)?; Ok(node("end", "collect", t.clone(), vec![on])) }
                        _ => unknown(),
                    }
                }
                ("from_utf8", [x]) if t == Str => { let x = self.typed(x, &List(Box::new(Num("u8"))))?; Ok(node("call", "from_utf8", Outcome(Box::new(Str)), vec![x])) }
                ("from_utf8_lossy", [x]) if t == Str => { let x = self.typed(x, &List(Box::new(Num("u8"))))?; Ok(node("call", "from_utf8_lossy", Str, vec![x])) }
                ("from_iter", [x]) => { let x = self.expr(x)?; let on = self.chain(x)?; Ok(node("end", "collect", t, vec![on])) }
                _ => unknown(),
            };
        }
        if of == "str" && name == "from_utf8" && args.len() == 1 { let x = self.typed(args[0], &List(Box::new(Num("u8"))))?; return Ok(node("call", "from_utf8", Outcome(Box::new(Str)), vec![x])) }
        if of == "iter" {
            match (name.as_str(), &args[..]) {
                ("repeat_n", [x, n]) => { let l = self.repeat(x, n)?; return self.chain(l) }
                ("once", [x]) => { let l = self.list(std::iter::once(*x))?; return self.chain(l) }
                ("empty", []) => { let l = self.list(std::iter::empty())?; return self.chain(l) }
                _ => {}
            }
        }
        if of == "iter" { return no(format!("a call to {all}")) }
        let on = match of.as_str() { "char" => Some(Char), "str" => Some(Str), "bool" => Some(Bool), n => number(n) };
        let Some(t) = on else { return unknown() };
        match (name.as_str(), &args[..]) {
            ("from", [x]) => {
                let x = self.expr(x)?;
                if matches!(self.see(&x.t), Var(_)) && x.k == "int" { self.same(&x.t, &t)?; return Ok(x) }
                if matches!(self.see(&x.t), Var(_)) { return no("from() of a value whose type isn't clear") }
                return Ok(node("cast", "", t, vec![x]));
            }
            ("try_from", [x]) => {
                let x = self.expr(x)?;
                if t == Char && self.see(&x.t) == Num("u8") { return Ok(node("some", "", Outcome(boxed(&Char)), vec![node("cast", "", Char, vec![x])])) }
                return self.fitted(x, &t);
            }
            ("from_u32", [x]) if t == Char => { let x = self.typed(x, &Num("u32"))?; return Ok(node("call", "char::from_u32", Maybe(Box::new(Char)), vec![x])) }
            ("from_digit", [x, r]) if t == Char => { let x = self.typed(x, &Num("u32"))?; let r = self.typed(r, &Num("u32"))?; return Ok(node("call", "char::from_digit", Maybe(Box::new(Char)), vec![x, r])) }
            ("from_str_radix", [s, r]) if is_whole(&t) => { let s = self.typed(s, &Str)?; let r = self.typed(r, &Num("u32"))?; return Ok(node("call", "from_str_radix", Outcome(Box::new(t)), vec![s, r])) }
            ("from_be_bytes" | "from_le_bytes" | "from_ne_bytes", [x]) if is_whole(&t) => {
                let x = self.typed(Self::made_from(x).unwrap_or(x), &List(Box::new(Num("u8"))))?;
                return Ok(node("call", name, t, vec![x]));
            }
            ("from_bits", [x]) if is_real(&t) => { let x = self.typed(x, &Num(if t == Num("f64") { "u64" } else { "u32" }))?; return Ok(node("call", "from_bits", t, vec![x])) }
            ("default", []) if matches!(t, Num(_) | Bool) => return Ok(node("empty", "", t, vec![])),
            ("new" | "default", []) if t == Str => return Ok(node("empty", "", Str, vec![])),
            _ => {}
        }
        // A method written as a function: the first argument is what it is called on.
        if let Some(n) = self.given_function(&t, &name, None, None, &args)? { return Ok(n) }
        let Some(first) = args.first() else { return unknown() };
        let first = self.typed(first, &t)?;
        self.known_method(first, &name, &args[1..], None)
    }

    fn fitted(&mut self, x: Node, t: &Ty) -> Out<Node> {
        let from = self.see(&x.t);
        if !(is_whole(&from) && is_whole(t)) && !(from == Num("u32") && *t == Char) && !(from == Char && *t == Num("u8")) { return no("try_from() on this type") }
        Ok(node("call", "try_from", Outcome(boxed(t)), vec![x]))
    }

    fn method(&mut self, m: &ExprMethodCall) -> Out<Node> {
        let name = m.method.to_string();
        let args: Vec<&Expr> = m.args.iter().collect();
        // *counts.entry(k).or_insert(0) += 1 is a change in place.
        if name.starts_with("or_") {
            if let Expr::MethodCall(e) = &*m.receiver {
                if e.method == "entry" && e.args.len() == 1 {
                    let map = self.expr(&e.receiver)?;
                    let Map(_, k, v) = self.see(&map.t) else { return no("entry() on this type") };
                    let key = self.typed(&e.args[0], &k)?;
                    let first = match (name.as_str(), &args[..]) {
                        ("or_insert", [x]) => self.typed(x, &v)?,
                        ("or_default", []) => node("empty", "", (*v).clone(), vec![]),
                        ("or_insert_with", [f]) => match f {
                            Expr::Path(_) => { let f: Expr = parse_quote!(#f()); self.typed(&f, &v)? }
                            Expr::Closure(c) if c.inputs.is_empty() => self.typed(&c.body, &v)?,
                            _ => return no("entry() with this value"),
                        },
                        _ => return no(format!("{name}() on an entry")),
                    };
                    return Ok(node("entry", "", *v, vec![map, key, first]));
                }
            }
        }
        if name == "unwrap" || name == "expect" {
            if let Some((found, at, mut item)) = self.spot(&m.receiver)? {
                // The place is worked out where it is used.
                let place = node("method", "unwrap", at.t.clone(), vec![found]);
                if item.k == "entry" { let [_, key] = &place.a[0].a[..] else { unreachable!() }; let key = key.clone(); item.a[2].a[1] = key.clone(); item.a[1] = key } else { item.a[1] = place }
                return Ok(item);
            }
        }
        if let (Expr::Index(i), true) = (&*m.receiver, IN_PLACE.contains(&name.as_str())) {
            if let Expr::Range(r) = &*i.index { return self.on_part(&i.expr, r, m) }
        }
        // What is taken from an iterator that goes on afterwards.
        if let (Expr::MethodCall(b), "take", [n]) = (&*m.receiver, name.as_str(), &args[..]) {
            if b.method == "by_ref" && b.args.is_empty() {
                let r = &b.receiver;
                let on = self.expr(r)?;
                if !matches!(self.see(&on.t), List(_)) { return no("by_ref()") }
                return self.expr(&parse_quote!(#r.drain(..(#n).min(#r.len()))));
            }
        }
        // `c.encode_utf8(&mut [0; 4])`, whose room nothing else can look at.
        if let ("encode_utf8", [Expr::Reference(r)]) = (name.as_str(), &args[..]) {
            if matches!(&*r.expr, Expr::Repeat(_)) { let c = &m.receiver; return self.expr(&parse_quote!(#c.to_string())) }
        }
        // `repeat(x).take(n)`.
        if let (Expr::Call(c), "take", [n]) = (&*m.receiver, name.as_str(), &args[..]) {
            if let (Expr::Path(p), [x]) = (&*c.func, &c.args.iter().collect::<Vec<_>>()[..]) {
                let parts: Vec<String> = p.path.segments.iter().map(|s| s.ident.to_string()).collect();
                if self.full(&parts).ends_with(&["iter".into(), "repeat".into()]) { let l = self.repeat(x, n)?; return self.chain(l) }
            }
        }
        if name == "finish" && args.is_empty() { if let Some(e) = built(&m.receiver) { return self.expr(&e) } }
        if let ("eq" | "ne", [x]) = (name.as_str(), &args[..]) {
            let (on, x) = (&m.receiver, match x { Expr::Reference(r) => &*r.expr, x => *x });
            return self.expr(&if name == "eq" { parse_quote!((#on == #x)) } else { parse_quote!((#on != #x)) });
        }
        let on = self.expr(&m.receiver)?;
        if matches!(self.see(&on.t), List(_) | Iter(_) | Range(_)) && matches!(on.k, "name" | "field") && !self.once.contains(&on.v) {
            if let Some(e) = asks_on(&m.receiver, &name, &args) { return self.expr(&e) }
        }
        // A range that is kept goes on from where it is.
        if let (Range(x), "name" | "field") = (self.see(&on.t), on.k) {
            if name == "next" && args.is_empty() {
                self.changeable(&on)?;
                if !is_whole(&self.see(&x)) && !matches!(self.see(&x), Var(_)) { return no("next() on this range") }
                let end = |i: &str| node("field", i, (*x).clone(), vec![on.clone()]);
                let (one, gives) = (node("int", "1", (*x).clone(), vec![]), Maybe(x.clone()));
                let step = node("change", "+", Unit, vec![end("0"), one.clone()]);
                let given = node("some", "", gives.clone(), vec![node("bin", "-", (*x).clone(), vec![end("0"), one])]);
                return Ok(node("if", "", gives.clone(), vec![node("cmp", "<", Bool, vec![end("0"), end("1")]), node("block", "value", gives.clone(), vec![step, given]), node("block", "value", gives.clone(), vec![node("nothing", "", gives, vec![])])]));
            }
            if ["next_back", "by_ref", "nth_back"].contains(&name.as_str()) { return no(format!("{name}() on a range")) }
        }
        // What only an iterator has, on one of the project's own: everything that it gives.
        if let Record(of) = self.see(&on.t) {
            if WHOLE_ITERATOR.contains(&name.as_str()) && self.scope.functions.contains(&self.own_name(&of, "next")) && !self.scope.functions.contains(&self.own_name(&of, &name)) {
                let mut m = m.clone();
                let from = &m.receiver;
                m.receiver = parse_quote!({ let mut own_items = #from; let mut all_items = vec![]; while let Some(one_item) = own_items.next() { all_items.push(one_item); } all_items }.into_iter());
                return self.method(&m);
            }
        }
        let on = if name == "clone" && args.is_empty() { on } else { self.unboxed(on) };
        if on.k == "written" && ["unwrap", "expect", "ok"].contains(&name.as_str()) { return Ok(node("method", "push_str", Unit, on.a)) }
        if let List(x) = self.see(&on.t) {
            if let Some(n) = self.left_over(&on, &x, &name, &args)? { return Ok(n) }
            // These leave the rest, which nothing asks for when the iterator isn't named again.
            let once = on.k == "name" && self.once.contains(&on.v) && ["any", "all", "find", "position", "nth", "find_map"].contains(&name.as_str());
            if once || WHOLE_ITERATOR.contains(&name.as_str()) || name == "chain" { let on = self.chain(on)?; return self.step(on, m) }
        }
        if let Record(of) | Choice(of) | Union(of) = self.see(&on.t) {
            let method = self.own_name(&of, &name);
            if self.scope.functions.contains(&method) {
                let all: Vec<&Expr> = std::iter::once(&*m.receiver).chain(args.iter().copied()).collect();
                return self.own(&method, &all);
            }
        }
        match self.see(&on.t) {
            Iter(x) => {
                // Taken from a variable, which goes on from there.
                if on.k == "name" {
                    let gives = Maybe(x.clone());
                    match (name.as_str(), &args[..]) {
                        ("next" | "next_back" | "peek", []) => return Ok(node("method", name, gives, vec![on])),
                        ("len", []) => return Ok(node("method", name, size(), vec![on])),
                        ("clone", []) => return Ok(on),
                        ("next_if", [f]) => { let f = self.closure(f, &[*x], Some(&Bool))?; return Ok(node("method", name, gives, vec![on, f])) }
                        ("next_if_eq", [y]) => { let y = self.typed(y, &x)?; return Ok(node("method", name, gives, vec![on, y])) }
                        ("nth" | "any" | "all" | "find" | "position" | "find_map", _) => return no(format!("{name}() on an iterator kept in a variable")),
                        _ => {}
                    }
                }
                let on = self.chain(on)?;
                return self.step(on, m);
            }
            Range(x) => {
                if name == "clone" && args.is_empty() { return Ok(on) }
                let on = if on.k == "range" { on } else { self.both_ends(on, &x)? };
                if name == "is_empty" && args.is_empty() && on.v.is_empty() { return Ok(node("not", "", Bool, vec![node("cmp", "<", Bool, on.a.clone())])) }
                if name == "len" && args.is_empty() { let on = self.chain(on)?; return Ok(node("end", "count", size(), vec![on])) }
                if name == "contains" {
                    if args.len() != 1 { return no("contains() on a range") }
                    let y = self.typed(args[0], &x)?;
                    return Ok(node("method", "contains", Bool, vec![on, y]));
                }
                let on = self.chain(on)?;
                return self.step(on, m);
            }
            _ => {}
        }
        if name == "parse" && self.see(&on.t) == Str {
            let t = match m.turbofish.as_ref().and_then(|t| t.args.first()) { Some(GenericArgument::Type(t)) => { let t = t.clone(); self.ty(&t)? } _ => self.var(Hint::Any) };
            return Ok(node("method", "parse", Outcome(Box::new(t)), vec![on]));
        }
        self.known_method(on, &name, &args, Some(m))
    }

    /// What only an iterator has, on the list of what is left of one. The first is taken off for `next`.
    fn left_over(&mut self, on: &Node, x: &Ty, name: &str, args: &[&Expr]) -> Out<Option<Node>> {
        let gives = Maybe(boxed(x));
        let all = |on: &Node, more: Vec<Node>| std::iter::once(on.clone()).chain(more).collect::<Vec<_>>();
        Ok(Some(match (name, args) {
            ("next", []) => node("method", "pop_front", gives, all(on, vec![])),
            ("next_back", []) => node("method", "pop", gives, all(on, vec![])),
            ("peek", []) => node("method", "first", gives, all(on, vec![])),
            ("next_if", [f]) => { let f = self.closure(f, &[x.clone()], Some(&Bool))?; node("method", "next_if", gives, all(on, vec![f])) }
            ("next_if_eq", [y]) => { let y = self.typed(y, x)?; node("method", "next_if_eq", gives, all(on, vec![y])) }
            ("by_ref", []) => return no("by_ref()"),
            ("size_hint", []) => {
                let len = node("method", "len", size(), vec![on.clone()]);
                node("tuple", "", Tuple(vec![size(), Maybe(Box::new(size()))]), vec![len.clone(), node("some", "", Maybe(Box::new(size())), vec![len])])
            }
            _ => return Ok(None),
        }))
    }

    /// `xs[from..to].sort()`: a list of its own is sorted, and put back.
    fn on_part(&mut self, on: &Expr, r: &ExprRange, m: &ExprMethodCall) -> Out<Node> {
        let on = self.target(on)?;
        if !matches!(self.see(&on.t), List(_)) { return no("a change to this place") }
        let let_ = |name: &str, t: &Ty, v: Node| node("let", "", Unit, vec![node("pbind", name, t.clone(), vec![]), v]);
        let from = match &r.start { Some(e) => self.typed(e, &size())?, None => node("int", "0", size(), vec![]) };
        let to = match &r.end { Some(e) => self.typed(e, &size())?, None => node("method", "len", size(), vec![on.clone()]) };
        let to = if matches!((&r.limits, &r.end), (RangeLimits::Closed(_), Some(_))) { node("bin", "+", size(), vec![to, node("int", "1", size(), vec![])]) } else { to };
        let (a, b) = (self.unique("from"), self.unique("to"));
        let mut all = vec![let_(&a, &size(), from), let_(&b, &size(), to)];
        let (a, b) = (node("name", a, size(), vec![]), node("name", b, size(), vec![]));
        let part = if m.method == "copy_from_slice" || m.method == "clone_from_slice" { self.typed(&m.args[0], &on.t)? } else {
            self.within(|w| {
                let mut m = m.clone();
                m.receiver = parse_quote!(part);
                let part = w.bind("part", &on.t, false);
                all.push(let_(&part, &on.t, node("slice", "", on.t.clone(), vec![on.clone(), a.clone(), b.clone()])));
                all.push(w.method(&m)?);
                Ok(node("name", part, on.t.clone(), vec![]))
            })?
        };
        all.push(node("method", "copy_into", Unit, vec![on, a, b, part]));
        Ok(node("block", "", Unit, all))
    }

    /// A method of the standard library, or one that a trait of the project gives a number or a type that doesn't have its own.
    fn known_method(&mut self, on: Node, name: &str, args: &[&Expr], m: Option<&ExprMethodCall>) -> Out<Node> {
        let (vars, used, places, constants) = (self.vars.clone(), self.used.clone(), self.places.clone(), self.constants.clone());
        let why = match self.std_method(on.clone(), name, args, m) { Ok(n) => return Ok(n), Err(why) => why };
        if !matches!(self.see(&on.t), Num(_) | Bool | Char | Str | Record(_) | Choice(_) | Union(_)) { return Err(why) }
        (self.vars, self.used, self.places, self.constants) = (vars, used, places, constants);
        let t = on.t.clone();
        self.given_function(&t, name, None, Some(on), args)?.ok_or(why)
    }

    fn std_method(&mut self, on: Node, name: &str, args: &[&Expr], m: Option<&ExprMethodCall>) -> Out<Node> {
        let t = self.see(&on.t);
        let u32_ = Num("u32");
        // The arguments with their types, then the result.
        let simple = |w: &mut Self, on: Node, takes: &[Ty], gives: Ty| -> Out<Node> {
            if takes.len() != args.len() { return no(format!("{name}() with other arguments")) }
            let mut a = vec![on];
            for (e, t) in args.iter().zip(takes) { a.push(w.typed(e, t)?) }
            Ok(node("method", name, gives, a))
        };
        // What works on a value of any type.
        match (name, args) {
            ("clone" | "to_owned" | "borrow" | "as_ref" | "as_slice" | "as_str" | "to_vec" | "into_boxed_slice" | "into_string" | "into_owned" | "copied" | "cloned", []) => {
                if matches!(t, Var(_)) { return no(format!("{name}() on a value whose type isn't clear")) }
                return Ok(on);
            }
            ("into", []) => {
                if matches!(t, Var(_)) { return no("into() on a value whose type isn't clear") }
                let to = self.var(Hint::Any);
                return Ok(node("into", "", to, vec![on]));
            }
            ("try_into", []) => {
                if !is_whole(&t) { return no("try_into() on this type") }
                let to = self.var(Hint::Any);
                return Ok(node("call", "try_from", Outcome(Box::new(to)), vec![on]));
            }
            ("cmp", [y]) if matches!(t, Record(_) | Tuple(_)) => { let y = self.typed(y, &t)?; return self.compared(on, y) }
            ("cmp" | "partial_cmp" | "eq" | "ne" | "total_cmp" | "lt" | "le" | "gt" | "ge", [_]) if !matches!(t, Var(_) | Set(..) | Map(..) | Fault | Record(_) | Choice(_) | Union(_)) => {
                let gives = match name { "cmp" | "total_cmp" => Order, "partial_cmp" => Maybe(Box::new(Order)), _ => Bool };
                if gives == Bool {
                    let y = self.typed(args[0], &t)?;
                    let op = match name { "eq" => "==", "ne" => "!=", "lt" => "<", "le" => "<=", "gt" => ">", _ => ">=" };
                    return Ok(node("cmp", op, Bool, vec![on, y]));
                }
                return simple(self, on, &[t], gives);
            }
            ("min" | "max", [_]) if !matches!(t, List(_)) && !matches!(t, Var(i) if self.vars[i].1 == Hint::Any) => return simple(self, on, &[t.clone()], t),
            ("clamp", [_, _]) if matches!(t, Num(_)) || matches!(t, Var(i) if self.vars[i].1 != Hint::Any) => return simple(self, on, &[t.clone(), t.clone()], t),
            ("to_string", []) if matches!(t, Record(_) | Choice(_) | Union(_)) => return self.told(on, "{}"),
            ("to_string", []) => return simple(self, on, &[], Str),
            _ => {}
        }
        let whole = is_whole(&t) || matches!(t, Var(i) if self.vars[i].1 == Hint::Whole);
        let real = is_real(&t) || matches!(t, Var(i) if self.vars[i].1 == Hint::Real);
        match &t {
            _ if whole => {
                if !matches!(t, Num(_)) && matches!(name, "unsigned_abs" | "abs_diff") { return no(format!("{name}() on a value whose type isn't clear")) }
                let n = if let Num(n) = &t { *n } else { "" };
                let same = Num(match n { "i8" => "u8", "i16" => "u16", "i32" => "u32", "i64" => "u64", "isize" => "usize", "i128" => "u128", n => n });
                match name {
                    "pow" | "wrapping_pow" => simple(self, on, &[u32_], t),
                    // A number that isn't zero is that number.
                    "get" => Ok(on),
                    "to_be_bytes" | "to_le_bytes" | "to_ne_bytes" => simple(self, on, &[], List(Box::new(Num("u8")))),
                    "abs" | "signum" | "wrapping_neg" | "wrapping_abs" | "swap_bytes" | "reverse_bits" | "isqrt" | "isolate_lowest_one" | "next_power_of_two" | "to_ascii_lowercase" | "to_ascii_uppercase" => simple(self, on, &[], t),
                    "unsigned_abs" => simple(self, on, &[], same),
                    "wrapping_add" | "wrapping_sub" | "wrapping_mul" | "saturating_add" | "saturating_sub" | "saturating_mul" | "rem_euclid" | "div_euclid" | "div_ceil" | "midpoint" | "wrapping_div" | "wrapping_rem" => simple(self, on, &[t.clone()], t),
                    "is_multiple_of" => simple(self, on, &[t], Bool),
                    "abs_diff" => simple(self, on, &[t], same),
                    "checked_add" | "checked_sub" | "checked_mul" | "checked_div" | "checked_rem" => simple(self, on, &[t.clone()], Maybe(Box::new(t))),
                    "checked_pow" => simple(self, on, &[u32_], Maybe(Box::new(t))),
                    "checked_neg" | "checked_abs" => simple(self, on, &[], Maybe(Box::new(t))),
                    "overflowing_add" | "overflowing_sub" | "overflowing_mul" => simple(self, on, &[t.clone()], Tuple(vec![t, Bool])),
                    "rotate_left" | "rotate_right" | "wrapping_shl" | "wrapping_shr" => simple(self, on, &[u32_], t),
                    "count_ones" | "count_zeros" | "leading_zeros" | "trailing_zeros" | "leading_ones" | "trailing_ones" | "bit_width" | "ilog2" | "ilog10" => simple(self, on, &[], u32_),
                    "is_power_of_two" | "is_positive" | "is_negative" => simple(self, on, &[], Bool),
                    n if n.starts_with("is_ascii") => simple(self, on, &[], Bool),
                    _ => no(format!("{name}() on an integer")),
                }
            }
            _ if real => match name {
                "sqrt" | "abs" | "floor" | "ceil" | "trunc" | "round" | "fract" | "signum" | "recip" | "sin" | "cos" | "tan" | "asin" | "acos" | "atan" | "sinh" | "cosh" | "tanh" | "exp" | "ln" | "log2" | "log10" | "to_radians" | "to_degrees" | "cbrt" | "exp2" | "ln_1p" | "exp_m1" => simple(self, on, &[], t),
                "powi" => simple(self, on, &[Num("i32")], t),
                "powf" | "midpoint" | "atan2" | "hypot" | "copysign" | "rem_euclid" | "log" => simple(self, on, &[t.clone()], t),
                "mul_add" => simple(self, on, &[t.clone(), t.clone()], t),
                "is_nan" | "is_finite" | "is_infinite" | "is_sign_negative" | "is_sign_positive" | "is_normal" => simple(self, on, &[], Bool),
                "to_bits" if is_real(&t) => { let bits = Num(if t == Num("f64") { "u64" } else { "u32" }); simple(self, on, &[], bits) }
                _ => no(format!("{name}() on a float")),
            },
            Bool => match (name, args) {
                ("then_some", [x]) => { let x = self.expr(x)?; Ok(node("method", name, Maybe(boxed(&x.t)), vec![on, x])) }
                ("then", [f]) => { let f = self.closure(f, &[], None)?; Ok(node("method", name, Maybe(boxed(&f.t)), vec![on, f])) }
                _ => no(format!("{name}() on a bool")),
            },
            Order => match name { "then" => simple(self, on, &[Order], Order), "then_with" if args.len() == 1 => { let f = self.closure(args[0], &[], Some(&Order))?; Ok(node("method", name, Order, vec![on, f])) } "reverse" | "is_lt" | "is_le" | "is_gt" | "is_ge" | "is_eq" | "is_ne" => simple(self, on, &[], if name == "reverse" { Order } else { Bool }), _ => no(format!("{name}() on an Ordering")) },
            Char => match name {
                "is_digit" => simple(self, on, &[u32_], Bool),
                "to_digit" => simple(self, on, &[u32_], Maybe(Box::new(Num("u32")))),
                "len_utf8" => simple(self, on, &[], size()),
                "to_ascii_lowercase" | "to_ascii_uppercase" => simple(self, on, &[], Char),
                "eq_ignore_ascii_case" => simple(self, on, &[Char], Bool),
                n if n.starts_with("is_") => simple(self, on, &[], Bool),
                "to_lowercase" | "to_uppercase" => Ok(node("chain", "", Iter(Box::new(Char)), vec![node("items", "", Unit, vec![node("method", name, List(Box::new(Char)), vec![on])])])),
                _ => no(format!("{name}() on a char")),
            },
            Str => self.on_text(on, name, args, simple),
            // Bytes can be written to, and that never fails.
            List(x) if self.see(x) == Num("u8") && (name == "write_all" && args.len() == 1 || name == "flush" && args.is_empty()) => {
                let fine = node("some", "", Outcome(Box::new(Unit)), vec![node("unit", "", Unit, vec![])]);
                if name == "flush" { return Ok(fine) }
                let more = self.std_method(on, "extend_from_slice", args, m)?;
                Ok(node("block", "value", fine.t.clone(), vec![more, fine]))
            }
            List(x) => self.on_list(on, (**x).clone(), name, args, m, simple),
            Maybe(x) | Outcome(x) => self.on_maybe(on, (**x).clone(), matches!(t, Maybe(_)), name, args, simple),
            Heap(x) => {
                let x = (**x).clone();
                if ["push", "pop", "clear"].contains(&name) { self.changeable(&on)? }
                match name {
                    "len" => simple(self, on, &[], size()),
                    "is_empty" => simple(self, on, &[], Bool),
                    "push" => simple(self, on, &[x], Unit),
                    "pop" | "peek" => simple(self, on, &[], Maybe(Box::new(x))),
                    "clear" => simple(self, on, &[], Unit),
                    "into_sorted_vec" => simple(self, on, &[], List(Box::new(x))),
                    "into_vec" => Ok(Node { t: List(Box::new(x)), ..on }),
                    "iter" | "into_iter" => self.chain(on),
                    _ => no(format!("{name}() on a heap")),
                }
            }
            Set(sorted, x) => {
                let x = (**x).clone();
                if ["insert", "remove", "clear"].contains(&name) { self.outside(&on)? }
                match name {
                    "len" => simple(self, on, &[], size()),
                    "is_empty" => simple(self, on, &[], Bool),
                    "contains" | "insert" | "remove" => simple(self, on, &[x], Bool),
                    "clear" => simple(self, on, &[], Unit),
                    "difference" | "intersection" | "union" | "symmetric_difference" => {
                        let list = simple(self, on, &[t.clone()], List(boxed(&x)))?;
                        Ok(node("chain", "", Iter(Box::new(x)), vec![node("items", if *sorted { "" } else { UNORDERED }, Unit, vec![list])]))
                    }
                    "is_subset" | "is_superset" | "is_disjoint" => simple(self, on, &[t.clone()], Bool),
                    "first" | "last" | "pop_first" | "pop_last" if *sorted => { if name.starts_with("pop") { self.changeable(&on)? } simple(self, on, &[], Maybe(Box::new(x))) }
                    "iter" | "into_iter" => self.chain(on),
                    _ => no(format!("{name}() on a set")),
                }
            }
            Map(sorted, k, v) => {
                let (k, v) = ((**k).clone(), (**v).clone());
                if ["insert", "remove"].contains(&name) { self.outside(&on)? }
                match name {
                    "len" => simple(self, on, &[], size()),
                    "is_empty" | "contains_key" => simple(self, on, if name == "is_empty" { &[] } else { std::slice::from_ref(&k) }, Bool),
                    "get" | "remove" => simple(self, on, &[k], Maybe(Box::new(v))),
                    "insert" => simple(self, on, &[k, v.clone()], Maybe(Box::new(v))),
                    "iter" | "into_iter" => self.chain(on),
                    "keys" | "values" | "into_keys" | "into_values" => {
                        let keys = name.ends_with("keys");
                        let x = if keys { k } else { v };
                        let list = node("method", if keys { "keys" } else { "values" }, List(boxed(&x)), vec![on]);
                        Ok(node("chain", "", Iter(Box::new(x)), vec![node("items", if *sorted { "" } else { UNORDERED }, Unit, vec![list])]))
                    }
                    "pop_first" | "pop_last" if *sorted => { self.changeable(&on)?; simple(self, on, &[], Maybe(Box::new(Tuple(vec![k, v])))) }
                    "clear" => { self.outside(&on)?; simple(self, on, &[], Unit) }
                    // The others are written with those.
                    _ => {
                        let (Some(m), [x]) = (m, args) else { return no(format!("{name}() on a map")) };
                        let on = &m.receiver;
                        let new: Expr = match (name, x) {
                            ("get_key_value", x) if Self::quiet(x) => parse_quote!(#on.get(#x).map(|found| (#x.clone(), found.clone()))),
                            ("remove_entry", x) if Self::quiet(x) => parse_quote!(#on.remove(#x).map(|found| (#x.clone(), found))),
                            ("extend", x) => parse_quote!({ for (key, value) in #x { #on.insert(key, value); } }),
                            ("append", Expr::Reference(r)) => { let x = &r.expr; parse_quote!({ for (key, value) in #x.iter() { #on.insert(key.clone(), value.clone()); } #x.clear(); }) }
                            ("append", x) if Self::quiet(x) => parse_quote!({ for (key, value) in #x.iter() { #on.insert(key.clone(), value.clone()); } #x.clear(); }),
                            _ => return no(format!("{name}() on a map")),
                        };
                        self.expr(&new)
                    }
                }
            }
            Search => {
                let part = |i: &str, t: Ty| node("field", i, t, vec![on.clone()]);
                match (name, args) {
                    ("is_ok", []) => Ok(part("0", Bool)),
                    ("is_err", []) => Ok(node("not", "", Bool, vec![part("0", Bool)])),
                    ("unwrap" | "expect", _) => Ok(node("call", "found", size(), vec![on])),
                    ("ok", []) => Ok(node("call", "maybe_found", Maybe(Box::new(size())), vec![on])),
                    // The place, wherever it comes from.
                    ("unwrap_or_else", [Expr::Closure(c)]) if c.inputs.first().map(|p| p.to_token_stream().to_string()) == Some(c.body.to_token_stream().to_string()) => Ok(part("1", size())),
                    _ => no(format!("{name}() on what a search gives")),
                }
            }
            Var(_) => no(format!("{name}() on a value whose type isn't clear")),
            _ => { let _ = m; no(format!("{name}() on this type")) }
        }
    }

    /// A value of the project's own type as text, by the function that writes it.
    fn told(&mut self, x: Node, how: &str) -> Out<Node> {
        let (Record(of) | Choice(of) | Union(of)) = self.see(&x.t) else { return no("a format of this type") };
        let name = format!("{of}_fmt");
        if self.methods.get(&name).and_then(|m| m.shows) != Some(how) { return no(format!("a format of the type {of}")) }
        Ok(node("own", self.place(&name), Str, vec![x, node("str", "", Str, vec![])]))
    }

    /// What to look for in a string: a text, a character, a list of characters, or a test.
    fn needle(&mut self, e: &Expr) -> Out<Node> {
        if matches!(e, Expr::Closure(_)) || matches!(e, Expr::Path(p) if p.path.segments.len() > 1) { return self.closure(e, &[Char], Some(&Bool)) }
        let n = self.expr(e)?;
        match self.see(&n.t) { Str | Char => Ok(n), List(x) => { self.same(&x, &Char)?; Ok(n) } _ => no("a search for this type") }
    }

    fn on_text(&mut self, on: Node, name: &str, args: &[&Expr], simple: impl Fn(&mut Self, Node, &[Ty], Ty) -> Out<Node>) -> Out<Node> {
        let source = |k: &'static str, t: Ty, on: Node| Ok(node("chain", "", Iter(Box::new(t)), vec![node(k, "", Unit, vec![on])]));
        match (name, args) {
            ("len", []) => simple(self, on, &[], size()),
            ("is_empty" | "is_ascii", []) => simple(self, on, &[], Bool),
            ("chars", []) => source("chars", Char, on),
            ("bytes", []) => source("bytes", Num("u8"), on),
            ("char_indices", []) => source("char_indices", Tuple(vec![size(), Char]), on),
            ("as_bytes" | "into_bytes", []) => Ok(node("method", "as_bytes", List(Box::new(Num("u8"))), vec![on])),
            ("trim" | "trim_start" | "trim_end" | "to_lowercase" | "to_uppercase" | "to_ascii_lowercase" | "to_ascii_uppercase", []) => simple(self, on, &[], Str),
            ("eq_ignore_ascii_case", [_]) => simple(self, on, &[Str], Bool),
            ("repeat", [_]) => simple(self, on, &[size()], Str),
            ("is_char_boundary", [_]) => simple(self, on, &[size()], Bool),
            ("contains" | "starts_with" | "ends_with" | "find" | "rfind" | "split" | "strip_prefix" | "strip_suffix" | "split_once" | "rsplit_once" | "trim_matches" | "trim_start_matches" | "trim_end_matches" | "matches", [p]) => {
                let p = self.needle(p)?;
                let t = match name {
                    "contains" | "starts_with" | "ends_with" => Bool,
                    "find" | "rfind" => Maybe(Box::new(size())),
                    "strip_prefix" | "strip_suffix" => Maybe(Box::new(Str)),
                    "split_once" | "rsplit_once" => Maybe(Box::new(Tuple(vec![Str, Str]))),
                    "split" | "matches" => { let n = node("method", name, List(Box::new(Str)), vec![on, p]); return self.chain(n) }
                    _ => Str,
                };
                Ok(node("method", name, t, vec![on, p]))
            }
            ("split_at", [_]) => simple(self, on, &[size()], Tuple(vec![Str, Str])),
            ("write_str" | "write_char", [_]) => {
                self.changeable(&on)?;
                let x = self.typed(args[0], if name == "write_str" { &Str } else { &Char })?;
                let text = if name == "write_str" { x } else { node("method", "to_string", Str, vec![x]) };
                Ok(node("written", "", Outcome(Box::new(Unit)), vec![on, text]))
            }
            ("split_whitespace" | "lines" | "split_ascii_whitespace", []) => { let n = node("method", name, List(Box::new(Str)), vec![on]); self.chain(n) }
            ("replace", [p, _]) => {
                let p = self.needle(p)?;
                let to = self.typed(args[1], &Str)?;
                Ok(node("method", name, Str, vec![on, p, to]))
            }
            ("push", [_]) => { self.changeable(&on)?; simple(self, on, &[Char], Unit) }
            ("push_str", [_]) => { self.changeable(&on)?; simple(self, on, &[Str], Unit) }
            ("clear", []) => { self.changeable(&on)?; simple(self, on, &[], Unit) }
            ("pop", []) => { self.changeable(&on)?; simple(self, on, &[], Maybe(Box::new(Char))) }
            ("truncate", [_]) => { self.changeable(&on)?; simple(self, on, &[size()], Unit) }
            ("insert", [_, _]) => { self.changeable(&on)?; simple(self, on, &[size(), Char], Unit) }
            ("insert_str", [_, _]) => { self.changeable(&on)?; simple(self, on, &[size(), Str], Unit) }
            ("remove", [_]) => { self.changeable(&on)?; simple(self, on, &[size()], Char) }
            ("shrink_to_fit", []) => Ok(node("block", "", Unit, vec![])),
            // How much is worked out can fail.
            ("reserve" | "reserve_exact", [n]) => { let n = self.typed(n, &size())?; Ok(node("block", "", Unit, vec![node("drop", "", Unit, vec![n])])) }
            ("get", [Expr::Range(r)]) => { let s = self.slice(on, r)?; Ok(node("method", "get_part", Maybe(Box::new(Str)), vec![s])) }
            _ => no(format!("{name}() on a string")),
        }
    }

    fn changeable(&self, n: &Node) -> Out<()> {
        fn place(n: &Node) -> bool { matches!(n.k, "name" | "entry" | "held") || (matches!(n.k, "index" | "field" | "first" | "unbox") && place(&n.a[0])) }
        if place(n) { self.outside(n) } else { no("a change to this place") }
    }

    fn on_list(&mut self, on: Node, x: Ty, name: &str, args: &[&Expr], m: Option<&ExprMethodCall>, simple: impl Fn(&mut Self, Node, &[Ty], Ty) -> Out<Node>) -> Out<Node> {
        let list = List(boxed(&x));
        const CHANGES: [&str; 19] = ["push", "pop", "insert", "remove", "swap_remove", "clear", "truncate", "reverse", "sort", "sort_unstable", "sort_by", "sort_unstable_by", "sort_by_key", "sort_unstable_by_key", "swap", "extend", "extend_from_slice", "fill", "dedup"];
        if CHANGES.contains(&name) || ["resize", "retain", "append", "drain", "rotate_left", "rotate_right", "push_back", "push_front", "pop_front", "pop_back", "copy_from_slice", "clone_from_slice", "clone_from"].contains(&name) { self.changeable(&on)? }
        match (name, args) {
            ("len", []) => simple(self, on, &[], size()),
            ("is_empty", []) => simple(self, on, &[], Bool),
            ("iter" | "into_iter", []) => self.chain(on),
            ("first" | "last" | "pop", []) => simple(self, on, &[], Maybe(Box::new(x))),
            ("get", [Expr::Range(r)]) => { let s = self.slice(on, r)?; Ok(node("method", "get_part", Maybe(Box::new(list)), vec![s])) }
            ("get", [_]) => simple(self, on, &[size()], Maybe(Box::new(x))),
            ("contains", [_]) => simple(self, on, &[x], Bool),
            ("starts_with" | "ends_with", [_]) => simple(self, on, &[list], Bool),
            ("windows" | "chunks" | "chunks_exact", [n]) => {
                let n = self.typed(n, &size())?;
                Ok(node("chain", "", Iter(Box::new(list)), vec![node(match name { "windows" => "windows", "chunks" => "chunks", _ => "chunks_exact" }, "", Unit, vec![on, n])]))
            }
            ("push", [_]) => simple(self, on, &[x], Unit),
            ("push_back", [_]) => { let n = simple(self, on, &[x], Unit)?; Ok(Node { v: "push".into(), ..n }) }
            ("push_front", [_]) => { let n = simple(self, on, &[x], Unit)?; Ok(node("method", "insert", Unit, vec![n.a[0].clone(), node("int", "0", size(), vec![]), n.a[1].clone()])) }
            ("pop_front" | "pop_back" | "front" | "back", []) => { let k = match name { "pop_back" => "pop", "front" => "first", "back" => "last", _ => name }; Ok(node("method", k, Maybe(Box::new(x)), vec![on])) }
            ("append", [Expr::Reference(r)]) if matches!(&*r.expr, Expr::Macro(_) | Expr::Call(_) | Expr::MethodCall(_)) => { let o = self.typed(&r.expr, &list)?; Ok(node("method", "extend_from_slice", Unit, vec![on, o])) }
            ("append", [o]) => { let o = self.target(match o { Expr::Reference(r) => &r.expr, o => o })?; self.same(&o.t, &on.t)?; Ok(node("method", name, Unit, vec![on, o])) }
            ("copy_from_slice" | "clone_from_slice", [_]) => {
                let len = node("method", "len", size(), vec![on.clone()]);
                let y = self.typed(args[0], &list)?;
                Ok(node("method", "copy_into", Unit, vec![on, node("int", "0", size(), vec![]), len, y]))
            }
            ("clone_from", [_]) => { let y = self.typed(args[0], &list)?; Ok(node("set", "", Unit, vec![on, y])) }
            ("drain", [Expr::Range(r)]) => {
                if r.start.is_none() && r.end.is_none() { return self.chain(node("take", "", list, vec![on])) }
                let from = match &r.start { Some(e) => self.typed(e, &size())?, None => node("int", "0", size(), vec![]) };
                let to = match &r.end { Some(e) => self.typed(e, &size())?, None => node("method", "len", size(), vec![on.clone()]) };
                let to = if matches!((&r.limits, &r.end), (RangeLimits::Closed(_), Some(_))) { node("bin", "+", size(), vec![to, node("int", "1", size(), vec![])]) } else { to };
                self.chain(node("method", "drain", list, vec![on, from, to]))
            }
            ("as_chunks", []) => {
                let n = m.and_then(|m| m.turbofish.as_ref()).and_then(|t| t.args.first()).and_then(|a| match a {
                    GenericArgument::Const(e) => self.scope.size(e),
                    GenericArgument::Type(Type::Path(p)) => self.scope.size(&Expr::Path(ExprPath { attrs: vec![], qself: None, path: p.path.clone() })),
                    _ => None,
                }).ok_or("as_chunks() of this size")?;
                Ok(node("method", name, Tuple(vec![List(Box::new(list.clone())), list]), vec![on, node("int", n.to_string(), size(), vec![])]))
            }
            ("map", [_]) => { let m = m_of(name, args); let on = self.chain(on)?; let on = self.step(on, &m)?; let Iter(y) = self.see(&on.t) else { unreachable!() }; Ok(node("end", "collect", List(y), vec![on])) }
            ("insert", [_, _]) => simple(self, on, &[size(), x], Unit),
            ("remove" | "swap_remove", [_]) => simple(self, on, &[size()], x),
            ("shrink_to_fit", []) => Ok(node("block", "", Unit, vec![])),
            // How much is worked out can fail.
            ("reserve" | "reserve_exact", [n]) => { let n = self.typed(n, &size())?; Ok(node("block", "", Unit, vec![node("drop", "", Unit, vec![n])])) }
            ("sort" | "sort_unstable", []) if matches!(self.see(&x), Record(of) if !self.scope.functions.contains(&format!("{of}_cmp"))) => {
                let (a, b) = (node("name", self.unique("a"), x.clone(), vec![]), node("name", self.unique("b"), x.clone(), vec![]));
                let f = node("fn", "", Unit, vec![self.compared(a.clone(), b.clone())?, node("pbind", a.v, x.clone(), vec![]), node("pbind", b.v, x, vec![])]);
                Ok(node("method", format!("{name}_by"), Unit, vec![on, f]))
            }
            ("clear" | "reverse" | "sort" | "sort_unstable" | "dedup", []) => simple(self, on, &[], Unit),
            ("truncate" | "rotate_left" | "rotate_right", [_]) => simple(self, on, &[size()], Unit),
            ("swap", [_, _]) => simple(self, on, &[size(), size()], Unit),
            ("fill", [_]) => simple(self, on, &[x], Unit),
            ("resize", [_, _]) => simple(self, on, &[size(), x], Unit),
            ("extend_from_slice", [_]) => simple(self, on, &[list], Unit),
            ("extend", [e]) => {
                let e = self.expr(e)?;
                let e = self.chain(e)?;
                self.same(&e.t, &Iter(Box::new(x)))?;
                Ok(node("method", "extend", Unit, vec![on, e]))
            }
            ("sort_by" | "sort_unstable_by", [f]) => { let f = self.closure(f, &[x.clone(), x], Some(&Order))?; Ok(node("method", name, Unit, vec![on, f])) }
            ("sort_by_key" | "sort_unstable_by_key", [f]) => { let f = self.closure(f, &[x], None)?; Ok(node("method", name, Unit, vec![on, f])) }
            // As a statement: nothing takes what it gives.
            ("splice", [Expr::Range(ExprRange { start: Some(a), end: Some(b), limits: RangeLimits::HalfOpen(_), .. }), new]) if m.is_some() => {
                let r = &m.unwrap().receiver;
                self.expr(&parse_quote!({
                    let new_items: Vec<_> = (#new).into_iter().collect();
                    let from_here: usize = #a;
                    #r.drain(from_here..#b);
                    let after_it: Vec<_> = #r.drain(from_here..).collect();
                    #r.extend(new_items);
                    #r.extend(after_it);
                }))
            }
            ("retain", [f]) => { let f = self.closure(f, &[x], Some(&Bool))?; Ok(node("method", name, Unit, vec![on, f])) }
            ("concat", []) => match self.see(&x) { Str => simple(self, on, &[], Str), List(_) => simple(self, on, &[], x), _ => no("concat() on this type") },
            ("join", [_]) if self.see(&x) == Str => simple(self, on, &[Str], Str),
            ("repeat", [_]) => simple(self, on, &[size()], list),
            ("split_at", [_]) => simple(self, on, &[size()], Tuple(vec![list.clone(), list])),
            ("split_first" | "split_last", []) => simple(self, on, &[], Maybe(Box::new(Tuple(vec![x, list])))),
            ("binary_search", [_]) => {
                let (a, b) = (self.typed(args[0], &x)?, node("name", self.unique("item"), x.clone(), vec![]));
                let f = node("fn", "", Unit, vec![self.compared(b.clone(), a)?, node("pbind", b.v, x, vec![])]);
                Ok(node("method", "binary_search_by", Search, vec![on, f]))
            }
            ("binary_search_by", [f]) => { let f = self.closure(f, &[x], Some(&Order))?; Ok(node("method", name, Search, vec![on, f])) }
            ("binary_search_by_key", [k, Expr::Closure(f)]) if f.inputs.len() == 1 && Self::quiet(k) => {
                let (p, e) = (&f.inputs[0], &f.body);
                self.on_list(on, x, "binary_search_by", &[&parse_quote!(|#p| (#e).cmp(#k))], m, simple)
            }
            ("partition_point", [f]) => { let f = self.closure(f, &[x], Some(&Bool))?; Ok(node("method", name, size(), vec![on, f])) }
            ("split_off", [_]) => {
                self.changeable(&on)?;
                let from = self.typed(args[0], &size())?;
                let to = node("method", "len", size(), vec![on.clone()]);
                Ok(node("method", "drain", list, vec![on, from, to]))
            }
            _ => no(format!("{name}() on a list")),
        }
    }

    fn on_maybe(&mut self, on: Node, x: Ty, maybe: bool, name: &str, args: &[&Expr], simple: impl Fn(&mut Self, Node, &[Ty], Ty) -> Out<Node>) -> Out<Node> {
        let t = on.t.clone();
        let of = |x: &Ty| if maybe { Maybe(boxed(x)) } else { Outcome(boxed(x)) };
        // What a function for the empty case is given: nothing, or the error.
        let absent: &[Ty] = if maybe { &[] } else { &[Fault] };
        match (name, args) {
            ("is_some" | "is_none", []) if maybe => simple(self, on, &[], Bool),
            ("is_ok" | "is_err", []) if !maybe => Ok(node("method", if name == "is_ok" { "is_some" } else { "is_none" }, Bool, vec![on])),
            ("unwrap", []) => simple(self, on, &[], x),
            ("expect", [m]) => { Self::silent(m)?; Ok(node("method", "unwrap", x, vec![on])) }
            ("unwrap_or", [_]) => simple(self, on, &[x.clone()], x),
            ("unwrap_or_default", []) => simple(self, on, &[], x),
            ("unwrap_or_else", [f]) => { let f = self.closure(f, absent, Some(&x))?; Ok(node("method", name, x, vec![on, f])) }
            ("map", [f]) => { let f = self.closure(f, &[x], None)?; Ok(node("method", name, of(&f.t), vec![on, f])) }
            ("and_then", [f]) => { let y = self.var(Hint::Any); let f = self.closure(f, &[x], Some(&of(&y)))?; Ok(node("method", name, of(&y), vec![on, f])) }
            ("filter", [f]) if maybe => { let f = self.closure(f, &[x], Some(&Bool))?; Ok(node("method", name, t, vec![on, f])) }
            ("is_some_and" | "is_ok_and" | "is_none_or", [f]) => { let f = self.closure(f, &[x], Some(&Bool))?; Ok(node("method", if name == "is_none_or" { name } else { "is_some_and" }, Bool, vec![on, f])) }
            ("map_or", [d, f]) => { let d = self.expr(d)?; let y = d.t.clone(); let f = self.closure(f, &[x], Some(&y))?; Ok(node("method", name, y, vec![on, d, f])) }
            ("map_or_else", [d, f]) => { let d = self.closure(d, absent, None)?; let y = d.t.clone(); let f = self.closure(f, &[x], Some(&y))?; Ok(node("method", name, y, vec![on, d, f])) }
            ("or", [_]) if maybe => simple(self, on, &[t.clone()], t),
            ("or_else", [f]) => { let f = self.closure(f, absent, Some(&t))?; Ok(node("method", name, t, vec![on, f])) }
            ("as_deref", []) if maybe => match self.see(&x) {
                Own(_) => {
                    let v = node("name", self.unique("found"), x.clone(), vec![]);
                    let f = node("fn", "", Unit, vec![self.unboxed(v.clone()), node("pbind", v.v, x, vec![])]);
                    let t = Maybe(boxed(&f.a[0].t));
                    Ok(node("method", "map", t, vec![on, f]))
                }
                _ => Ok(on),
            },
            ("take", []) if maybe => { self.changeable(&on)?; Ok(node("take", "", t, vec![on])) }
            ("replace", [_]) if maybe => { self.changeable(&on)?; let y = self.typed(args[0], &x)?; let y = node("some", "", t.clone(), vec![y]); Ok(node("replace", "", t, vec![on, y])) }
            ("as_ref", []) => Ok(on),
            ("ok", []) if !maybe => Ok(Node { t: Maybe(Box::new(x)), ..node("same", "", Unit, vec![on]) }),
            ("ok_or", [e]) if maybe => { Self::silent(e)?; Ok(Node { t: Outcome(Box::new(x)), ..node("same", "", Unit, vec![on]) }) }
            ("ok_or_else", [f]) if maybe => { Self::silent_closure(f)?; Ok(Node { t: Outcome(Box::new(x)), ..node("same", "", Unit, vec![on]) }) }
            ("map_err", [f]) if !maybe => { Self::silent_closure(f)?; Ok(on) }
            _ => no(format!("{name}() on {}", if maybe { "an Option" } else { "a Result" })),
        }
    }

    // Macros.

    fn mac(&mut self, m: &Macro) -> Out<Node> {
        let name = m.path.segments.last().unwrap().ident.to_string();
        let args = |m: &Macro| m.parse_body_with(punctuated::Punctuated::<Expr, Token![,]>::parse_terminated).map(|a| a.into_iter().collect::<Vec<_>>());
        match name.as_str() {
            "panic" | "unreachable" | "todo" | "unimplemented" => Ok(node("panic", "", Never, vec![])),
            // The original is built with debug assertions, as `cargo test` does it.
            "assert" | "assert_eq" | "assert_ne" | "debug_assert" | "debug_assert_eq" | "debug_assert_ne" => {
                let name = name.trim_start_matches("debug_");
                let Ok(a) = args(m) else { return no(format!("{name}!")) };
                let c = if name == "assert" { self.typed(&a[0], &Bool)? } else {
                    let x = self.expr(&a[0])?;
                    let y = self.typed(&a[1], &x.t.clone())?;
                    if matches!(self.see(&x.t), Fault | Iter(_) | Range(_) | Heap(_)) { return no("a comparison of this type") }
                    node("cmp", if name == "assert_eq" { "==" } else { "!=" }, Bool, vec![x, y])
                };
                Ok(node("assert", "", Unit, vec![c]))
            }
            "vec" => {
                if let Ok(a) = args(m) { return self.list(a.iter()) }
                let Ok((x, n)) = m.parse_body_with(|p: parse::ParseStream| { let x: Expr = p.parse()?; p.parse::<Token![;]>()?; Ok((x, p.parse::<Expr>()?)) }) else { return no("vec!") };
                self.repeat(&x, &n)
            }
            "matches" => {
                let Ok((x, p, g)) = m.parse_body_with(|p: parse::ParseStream| {
                    let x: Expr = p.parse()?;
                    p.parse::<Token![,]>()?;
                    let pat = Pat::parse_multi_with_leading_vert(p)?;
                    let guard = if p.parse::<Option<Token![if]>>()?.is_some() { Some(p.parse::<Expr>()?) } else { None };
                    p.parse::<Option<Token![,]>>()?;
                    Ok((x, pat, guard))
                }) else { return no("matches!") };
                // All that is looked at is worked out first, whatever the first part of it is.
                if let Expr::Tuple(t) = &x { if !t.elems.iter().all(Self::quiet) {
                    let g = g.map(|g| quote::quote!(if #g));
                    return self.expr(&parse_quote!(match #x { #p #g => true, _ => false }));
                } }
                let x = self.expr(&x)?;
                self.within(|w| {
                    let t = x.t.clone();
                    let mut c = node("is", "", Bool, vec![x, w.pattern(&p, &t)?]);
                    if let Some(g) = g { let g = w.condition(&g)?; c = node("and", "", Bool, vec![c, g]) }
                    Ok(c)
                })
            }
            "format" => {
                let Ok(a) = args(m) else { return no("format!") };
                self.format(&a)
            }
            "write" | "writeln" => {
                let Ok(a) = args(m) else { return no(format!("{name}!")) };
                let to = match &a[0] { Expr::Reference(r) => &*r.expr, e => e };
                let to = self.target(to)?;
                self.same(&to.t, &Str)?;
                let mut text = if a.len() > 1 { self.format(&a[1..])? } else { node("format", "", Str, vec![]) };
                if name == "writeln" { text.a.push(node("str", "\n", Str, vec![])) }
                // Writing to a String never fails, so what it gives is only looked at to be dropped.
                Ok(node("written", "", Outcome(Box::new(Unit)), vec![to, text]))
            }
            n => no(format!("the macro {n}!")),
        }
    }

    /// The parts of a format: texts, and values with how they are shown.
    fn format(&mut self, args: &[Expr]) -> Out<Node> {
        let Some(Expr::Lit(ExprLit { lit: Lit::Str(s), .. })) = args.first() else { return no("format! with a text made elsewhere") };
        let text = s.value();
        let mut values: Vec<(Option<String>, Expr)> = vec![];
        for a in &args[1..] {
            match a { Expr::Assign(x) => values.push((Some(x.left.to_token_stream().to_string()), (*x.right).clone())), e => values.push((None, e.clone())) }
        }
        let mut out: Vec<Node> = vec![];
        let mut plain = String::new();
        let mut rest = text.as_str();
        let mut next = 0;
        while let Some(c) = rest.chars().next() {
            if (c == '{' || c == '}') && rest[1..].starts_with(c) { plain.push(c); rest = &rest[2..]; continue }
            if c != '{' { plain.push(c); rest = &rest[c.len_utf8()..]; continue }
            let end = rest.find('}').ok_or("this format")?;
            let hole = &rest[1..end];
            rest = &rest[end + 1..];
            let (which, how) = hole.split_once(':').unwrap_or((hole, ""));
            let which = which.trim();
            let e: Expr = if which.is_empty() { next += 1; values.get(next - 1).ok_or("this format")?.1.clone() }
                else if let Ok(i) = which.parse::<usize>() { values.get(i).ok_or("this format")?.1.clone() }
                else if let Some((_, e)) = values.iter().find(|(n, _)| n.as_deref() == Some(which)) { e.clone() }
                else { parse_str(which).map_err(|_| "this format")? };
            // Shown twice it would be worked out twice.
            if !which.is_empty() && !Self::quiet(&e) { return no("a format that numbers its values") }
            let mut v = self.expr(&e)?;
            let mut how = how;
            // What it writes doesn't look at the width it is asked for.
            if let Record(_) | Choice(_) | Union(_) = self.see(&v.t) { v = self.told(v, if how.ends_with('?') { "{:?}" } else { "{}" })?; how = "" }
            if !plain.is_empty() { out.push(node("str", std::mem::take(&mut plain), Str, vec![])) }
            out.push(node("shown", how, Str, vec![v]));
        }
        if !plain.is_empty() { out.push(node("str", plain, Str, vec![])) }
        Ok(node("format", "", Str, out))
    }
}

/// A constant of the standard library, by its digits: those of an f32 are its value as an f64.
fn written_float(name: &str, wide: bool) -> Option<Node> {
    macro_rules! table { ($($n:ident)*) => { match name {
        $(stringify!($n) => if wide { std::f64::consts::$n } else { std::f32::consts::$n as f64 },)*
        "MIN" => f32::MIN as f64, "MAX" => f32::MAX as f64, "EPSILON" => f32::EPSILON as f64,
        "MIN_POSITIVE" => if wide { f64::MIN_POSITIVE } else { f32::MIN_POSITIVE as f64 },
        _ => return None,
    } } }
    let v = table!(PI E TAU FRAC_PI_2 FRAC_PI_3 FRAC_PI_4 FRAC_PI_6 FRAC_PI_8 FRAC_1_PI FRAC_2_PI FRAC_2_SQRT_PI SQRT_2 FRAC_1_SQRT_2 LN_2 LN_10 LOG2_E LOG10_E LOG2_10 LOG10_2);
    let t = Num(if wide { "f64" } else { "f32" });
    let n = node("float", format!("{:?}", v.abs()), t.clone(), vec![]);
    Some(if v < 0.0 { node("neg", "", t, vec![n]) } else { n })
}

/// Whether a pattern gives a name to something, as far as that can be seen: names of values are small.
fn names_a_value(p: &Pat) -> bool {
    struct Found(bool);
    impl<'a> Visit<'a> for Found { fn visit_pat_ident(&mut self, p: &'a PatIdent) { self.0 |= !p.ident.to_string().starts_with(char::is_uppercase) } }
    let mut found = Found(false);
    found.visit_pat(p);
    found.0
}

/// The tree of a function, and of the parts that it needs.
fn body(m: &Module, s: &Scope, f: &ItemFn) -> Out<(Value, Vec<Value>)> {
    parts::start();
    let name = f.sig.ident.to_string();
    let mut w = Walk { deep: 0, wanted: None, changes: &m.changes, methods: &m.methods, generic: &m.generic, scope: s, file: &m.file, module: &m.name, vars: vec![], locals: vec![HashMap::new()], used: HashSet::new(), returns: Unit, closures: 0, loops: vec![], results: vec![], constants: vec![], opened: vec![], once: HashSet::new(),
        held: HashSet::new(), places: HashSet::new(), handed: m.changes.get(&name).map(|c| c.names.clone()).unwrap_or_default(), writing: vec![], fault: None, root: name.clone(), parts: Default::default(), made: &m.made, special: Default::default(), later: vec![] };
    for i in &m.file.items {
        let Item::Use(u) = i else { continue };
        let mut found = vec![];
        imports(&u.tree, "", &mut found);
        w.opened.extend(found.iter().filter_map(|(n, p)| opened(n, p, s)));
    }
    if !f.sig.generics.params.iter().all(|g| matches!(g, GenericParam::Lifetime(_))) { return no("a generic function") }
    let changes = m.changes.get(&name);
    if let Some(c) = changes { if !c.problem.is_empty() { return no(c.problem.clone()) } }
    let mut f = f.clone();
    w.direct(&mut f);
    w.form_given(&mut f, changes.and_then(|c| c.output.as_ref()));
    let tree = w.whole(&f, changes)?;
    let mut parts = w.types()?;
    parts.extend(w.parts.borrow().iter().map(|p| p.tree.clone()));
    Ok((tree, parts))
}

/// `f.debug_struct("Range").field("start", &a)`, which `finish()` ends, as a `write!`.
fn built(on: &Expr) -> Option<Expr> {
    let (mut on, mut fields) = (on, vec![]);
    while let Expr::MethodCall(m) = on { if m.method != "field" { break } fields.push(m); on = &m.receiver }
    let Expr::MethodCall(m) = on else { return None };
    fields.reverse();
    let text = |e: &Expr| match e { Expr::Lit(ExprLit { lit: Lit::Str(s), .. }) => Some(s.value().replace('{', "{{").replace('}', "}}")), _ => None };
    let (f, first) = (&m.receiver, m.args.first()?);
    let of = text(first);
    let named = match m.method.to_string().as_str() { "debug_struct" => true, "debug_tuple" => false, _ => return None };
    let (mut all, mut values): (Vec<String>, Vec<Expr>) = (vec![], vec![]);
    for x in fields {
        match (named, x.args.iter().collect::<Vec<_>>()[..].as_ref()) {
            (true, [name, v]) => { all.push(format!("{}: {{:?}}", text(name)?)); values.push((*v).clone()) }
            (false, [v]) => { all.push("{:?}".into()); values.push((*v).clone()) }
            _ => return None,
        }
    }
    let all = all.join(", ");
    let none = values.is_empty();
    let of = of.unwrap_or_else(|| { values.insert(0, first.clone()); "{}".into() });
    let whole = if none { of } else if named { format!("{of} {{{{ {all} }}}}") } else { format!("{of}({all})") };
    Some(parse_quote!(write!(#f, #whole, #(#values),*)))
}

/// `it.any(f)` and the like as a loop that asks `it` for one after the other, as it goes on from there afterwards.
fn asks_on(on: &Expr, name: &str, args: &[&Expr]) -> Option<Expr> {
    Some(match (name, args) {
        ("any", [f]) => parse_quote!({ let by_item = #f; let mut any_item = false; while let Some(next_item) = #on.next() { if by_item(next_item) { any_item = true; break; } } any_item }),
        ("all", [f]) => parse_quote!({ let by_item = #f; let mut all_items = true; while let Some(next_item) = #on.next() { if !by_item(next_item) { all_items = false; break; } } all_items }),
        ("find", [f]) => parse_quote!({ let by_item = #f; let mut found_item = None; while let Some(next_item) = #on.next() { if by_item(&next_item) { found_item = Some(next_item); break; } } found_item }),
        ("position", [f]) => parse_quote!({ let by_item = #f; let mut found_item = None; let mut at_item = 0usize; while let Some(next_item) = #on.next() { if by_item(next_item) { found_item = Some(at_item); break; } at_item += 1; } found_item }),
        ("nth", [n]) => parse_quote!({ let mut skipped_items = #n; while skipped_items > 0 && #on.next().is_some() { skipped_items -= 1; } #on.next() }),
        _ => return None,
    })
}

/// `Some(ref mut x) => x`: the arm gives a reference to what is inside.
fn gives_reference(p: &Pat, body: &Expr) -> bool {
    let Pat::TupleStruct(s) = p else { return false };
    matches!((s.elems.first(), body), (Some(Pat::Ident(PatIdent { ident, .. })), Expr::Path(b)) if b.path.is_ident(ident)) && matches!(s.elems.first(), Some(Pat::Ident(i)) if i.by_ref.is_some() && i.mutability.is_some())
}

/// `let mut node = &mut self.root; for c in key { node = node.children.entry(c).or_default(); }` and what comes after it:
/// every node on the way is taken out, and put back when the last one has changed.
fn gone_down(all: &[Stmt], file: &File) -> Option<Vec<Stmt>> {
    let at = all.iter().position(|s| matches!(s, Stmt::Local(syn::Local { pat: Pat::Ident(p), .. }) if p.mutability.is_some()))?;
    let at = (at..all.len()).find(|i| walks(&all[*i..]).is_some())?;
    let (name, from, l, before, map, key, new) = walks(&all[at..])?;
    let (over, p, label, rest) = (&l.expr, &l.pat, &l.label, &all[at + 2..]);
    // What leaves early would put nothing back.
    let leaves = |t: proc_macro2::TokenStream| { let mut names = HashSet::new(); link::words(t.clone(), &mut names); ["return", "break", "continue"].iter().any(|w| names.contains(*w)) || t.to_string().contains('?') };
    if label.is_some() || leaves(l.to_token_stream()) || rest.iter().any(|s| leaves(s.to_token_stream())) { return None }
    let (rest, given): (&[Stmt], Option<&Expr>) = match rest { [rest @ .., Stmt::Expr(e, None)] => (rest, Some(e)), rest => (rest, None) };
    let (keep, give): (Option<Stmt>, Option<Stmt>) = given.map(|e| (parse_quote!(let given_after = #e;), Stmt::Expr(parse_quote!(given_after), None))).unzip();
    // What the map has can be in a box, which the name that goes down isn't.
    let has = file.items.iter().filter_map(|i| if let Item::Struct(s) = i { Some(&s.fields) } else { None })
        .flat_map(|f| f.members().zip(f)).find(|(m, _)| *m == map).and_then(|(_, f)| arguments(&f.ty).get(1).map(|t| (*t).clone()))?;
    let (boxed, has) = if type_name(&has) == "Box" { (true, arguments(&has).first().map(|t| (*t).clone())?) } else { (false, has) };
    let new: Expr = match new { None => parse_quote!(#has::default()), Some(new) if boxed => parse_quote!(*#new), Some(new) => new };
    let found: Expr = if boxed { parse_quote!((**found_node).clone()) } else { parse_quote!(found_node.clone()) };
    let back: Expr = if boxed { parse_quote!(Box::new(#name)) } else { parse_quote!(#name) };
    let new: Block = parse_quote!({
        let mut #name = #from.clone();
        let mut nodes_above = vec![];
        let mut keys_above = vec![];
        for #p in #over {
            #(#before)*
            let next_key = #key;
            let next_node = match #name.#map.get(&next_key) { Some(found_node) => #found, None => #new };
            keys_above.push(next_key);
            nodes_above.push(#name);
            #name = next_node;
        }
        #(#rest)*
        #keep
        while let Some(mut node_above) = nodes_above.pop() {
            node_above.#map.insert(keys_above.pop().unwrap(), #back);
            #name = node_above;
        }
        #from = #name;
        #give
    });
    Some(all[..at].iter().cloned().chain(new.stmts).collect())
}

/// The name that goes down, where it starts, the loop, what that does before the step, the map, the key and a new node when
/// it isn't the default.
fn walks(all: &[Stmt]) -> Option<(&Ident, Expr, &ExprForLoop, &[Stmt], Member, &Expr, Option<Expr>)> {
    let [Stmt::Local(syn::Local { pat: Pat::Ident(PatIdent { ident: name, mutability: Some(_), .. }), init: Some(LocalInit { expr: from, diverge: None, .. }), .. }), Stmt::Expr(Expr::ForLoop(l), _), ..] = all else { return None };
    let from = match &**from {
        Expr::Reference(ExprReference { mutability: Some(_), expr, .. }) => (**expr).clone(),
        Expr::Path(p) if p.path.is_ident("this") => parse_quote!(*this),
        _ => return None,
    };
    let [before @ .., Stmt::Expr(Expr::Assign(step), Some(_))] = &l.body.stmts[..] else { return None };
    let is = |e: &Expr| matches!(e, Expr::Path(p) if p.path.is_ident(name));
    let (true, Expr::MethodCall(new)) = (is(&step.left), &*step.right) else { return None };
    let Expr::MethodCall(entry) = &*new.receiver else { return None };
    let Expr::Field(map) = &*entry.receiver else { return None };
    if entry.method != "entry" || entry.args.len() != 1 || !is(&map.base) { return None }
    let new = match (new.method.to_string().as_str(), new.args.first()) {
        ("or_default", None) => None,
        ("or_insert", Some(x)) => Some(x.clone()),
        ("or_insert_with", Some(Expr::Closure(f))) if f.inputs.is_empty() => Some((*f.body).clone()),
        ("or_insert_with", Some(Expr::Path(f))) => Some(parse_quote!(#f())),
        _ => return None,
    };
    Some((name, from, l, before, map.member.clone(), &entry.args[0], new))
}

fn written_args(all: &[&Expr]) -> String { all.iter().map(|e| e.to_token_stream().to_string()).collect::<Vec<_>>().join(", ") }

/// `let x = match place { None => return, Some(ref mut x) => x };` as a check, and then `let x = place.as_mut().unwrap();`.
fn opened_first(all: &[Stmt]) -> Option<Vec<Stmt>> {
    let (at, x, m) = all.iter().enumerate().find_map(|(i, s)| match s {
        Stmt::Local(syn::Local { pat: Pat::Ident(x), init: Some(LocalInit { expr, diverge: None, .. }), .. }) => match &**expr { Expr::Match(m) => Some((i, x, m)), _ => None },
        _ => None,
    })?;
    let [a, b] = &m.arms[..] else { return None };
    let (none, some) = if matches!(&a.pat, Pat::Ident(_)) { (a, b) } else { (b, a) };
    if !matches!(&none.pat, Pat::Ident(i) if i.ident == "None") || !gives_reference(&some.pat, &some.body) || a.guard.is_some() || b.guard.is_some() { return None }
    let (on, leave) = (&m.expr, &none.body);
    let mut out = all[..at].to_vec();
    out.push(parse_quote!(if #on.is_none() { #leave; }));
    out.push(parse_quote!(let #x = #on.as_mut().unwrap();));
    out.extend_from_slice(&all[at + 1..]);
    Some(out)
}

/// Whether an iterator with this name is asked for one more.
fn asked(b: &Block, name: &str) -> bool {
    struct Asked<'a>(&'a str, bool);
    impl<'a> Visit<'a> for Asked<'_> {
        fn visit_expr_method_call(&mut self, m: &'a ExprMethodCall) {
            self.1 |= ["next", "next_back", "peek", "next_if", "next_if_eq", "any", "all", "find", "position", "nth"].iter().any(|n| m.method == n) && matches!(&*m.receiver, Expr::Path(p) if p.path.is_ident(self.0));
            visit::visit_expr_method_call(self, m);
        }
    }
    let mut a = Asked(name, false);
    a.visit_block(b);
    a.1
}

/// The arguments that a function without loops names once.
fn named_once(f: &ItemFn) -> HashSet<String> {
    #[derive(Default)]
    struct Count(HashMap<String, usize>, bool);
    impl<'a> Visit<'a> for Count {
        fn visit_ident(&mut self, i: &'a Ident) { *self.0.entry(i.to_string()).or_default() += 1 }
        fn visit_expr_for_loop(&mut self, _: &'a ExprForLoop) { self.1 = true }
        fn visit_expr_while(&mut self, _: &'a ExprWhile) { self.1 = true }
        fn visit_expr_loop(&mut self, _: &'a ExprLoop) { self.1 = true }
        fn visit_expr_closure(&mut self, c: &'a ExprClosure) { visit::visit_expr_closure(self, c); visit::visit_expr_closure(self, c) }
        fn visit_macro(&mut self, _: &'a Macro) { self.1 = true }
    }
    let mut c = Count::default();
    c.visit_block(&f.block);
    if c.1 { return HashSet::new() }
    c.0.into_iter().filter(|(_, n)| *n == 1).map(|(n, _)| n).collect()
}

impl<'b> Walk<'b> {
    /// One like this for another function.
    fn another(&self) -> Walk<'b> {
        Walk { deep: self.deep, wanted: None, changes: self.changes, methods: self.methods, generic: self.generic, scope: self.scope, file: self.file, module: self.module, vars: vec![], locals: vec![HashMap::new()], used: HashSet::new(), returns: Unit, closures: 0, loops: vec![], results: vec![], constants: vec![],
            opened: self.opened.clone(), once: HashSet::new(), held: HashSet::new(), places: HashSet::new(), handed: vec![], writing: vec![], fault: None, root: self.root.clone(), parts: self.parts.clone(), made: self.made, special: self.special.clone(), later: vec![] }
    }

    fn whole(&mut self, f: &ItemFn, changes: Option<&crate::plain::Changes>) -> Out<Value> {
        let w = self;
        let output = match (changes, &f.sig.output) { (Some(c), _) => c.output.clone(), (None, ReturnType::Type(_, t)) => Some((**t).clone()), _ => None };
        if let Some(t) = &output { w.returns = w.ty(t)?; w.fault = ok_type(t).and_then(|_| arguments(t).get(1).map(|e| (*e).clone())) }
        w.once = named_once(f);
        let mut first = vec![];
        for (i, a) in f.sig.inputs.iter().enumerate() {
            let FnArg::Typed(a) = a else { return no("a method") };
            let t = w.ty(&a.ty)?;
            let taken = match &*a.pat {
                // One that is asked for its next again and again has a place in its list.
                Pat::Ident(p) if ["IntoIter", "Iter", "Fuse", "Peekable"].contains(&type_name(&a.ty).as_str()) => Some(p.ident.to_string()).filter(|n| asked(&f.block, n) && !w.handed.iter().any(|h| h == n.trim_start_matches("r#"))),
                _ => None,
            };
            if let (Some(name), List(x)) = (taken, &t) {
                let plain = name.trim_start_matches("r#").to_string();
                w.used.insert(plain.clone());
                let place = w.unique(&format!("{plain}_left"));
                let from = w.chain(node("name", plain, t.clone(), vec![]))?;
                first.push(node("let", "", Unit, vec![node("pbind", place.clone(), Iter(x.clone()), vec![]), from]));
                w.locals[0].insert(name, Local { name: place, t: Iter(x.clone()), fixed: false, alias: None, closure: None });
            } else if let Pat::Ident(p) = &*a.pat {
                // It keeps the name that the signature has.
                let (name, plain) = (p.ident.to_string(), p.ident.to_string().trim_start_matches("r#").to_string());
                w.used.insert(plain.clone());
                w.locals[0].insert(name, Local { name: plain, t, fixed: p.mutability.is_none(), alias: None, closure: None });
            } else {
                let name = format!("arg{i}");
                w.used.insert(name.clone());
                let p = w.pattern(&a.pat, &t)?;
                first.push(node("let", "", Unit, vec![p, node("name", name, t, vec![])]));
            }
        }
        let mut b = w.block(&f.block)?;
        let returns = w.returns.clone();
        b = w.ending(b, &returns)?;
        w.same(&b.t, &returns)?;
        for last in [false, false, true] { w.settle(&b, last)? }
        w.settle_later(&mut b)?;
        let constants: Vec<Node> = w.constants.iter().map(|(_, l, v)| node("let", "", Unit, vec![node("pbind", l.name.clone(), l.t.clone(), vec![]), v.clone()])).collect();
        for c in &constants { w.settle(c, false)?; w.settle(c, true)? }
        first.splice(0..0, constants);
        first.append(&mut b.a);
        b.a = first;
        b.t = returns;
        w.json(&b)
    }
}

/// How deep Blood reads JSON, less what is around a tree.
const LEVELS: usize = 124;

fn levels(v: &Value) -> usize {
    match v {
        Value::Array(all) => 1 + all.iter().map(levels).max().unwrap_or(0),
        Value::Object(all) => 1 + all.values().map(levels).max().unwrap_or(0),
        _ => 0,
    }
}

pub fn trees(src: &str) {
    let (modules, _) = load(src);
    for m in modules.iter().filter(|m| !m.guest) {
        let s = guarded(|| scope(m));
        for f in m.functions() {
            let told = match &s { Ok(s) => guarded(|| body(m, s, f)).unwrap_or_else(Err), Err(why) => Err(why.clone()) };
            // One that Blood can't read would keep it from all others.
            let told = told.and_then(|(tree, parts)| if levels(&tree).max(parts.iter().map(levels).max().unwrap_or(0) + 1) > LEVELS { no("code that is nested this deeply") } else { Ok((tree, parts)) });
            let (problem, (tree, parts)) = match told { Ok(v) => (String::new(), v), Err(e) => (e, (json!({"k": "block", "v": "", "t": "", "a": []}), vec![])) };
            println!("{}", json!({"key": format!("{}.{}", m.name, f.sig.ident), "problem": problem, "changes": m.changes.get(&f.sig.ident.to_string()).map(|c| c.names.clone()).unwrap_or_default(), "body": tree, "parts": parts}));
        }
    }
}
