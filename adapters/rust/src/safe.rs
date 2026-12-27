//! Writes unsafe code that only leaves out a check as the code with it, in the parsed copy only: the original keeps its
//! own, and is built with debug assertions, so the standard library stops it when that check would have failed.
use crate::*;
use syn::visit_mut::{self, VisitMut};

struct Checks { own: HashSet<String> }

/// What is about places in memory, which nothing else can stand for.
struct Memory(bool);

impl<'a> Visit<'a> for Memory {
    fn visit_type_ptr(&mut self, _: &'a TypePtr) { self.0 = true }
    fn visit_expr_raw_addr(&mut self, _: &'a ExprRawAddr) { self.0 = true }
    fn visit_expr_unsafe(&mut self, _: &'a ExprUnsafe) { self.0 = true }
    fn visit_ident(&mut self, i: &'a Ident) {
        let i = i.to_string();
        if ["ptr", "arch", "intrinsics", "alloc", "mem", "transmute", "MaybeUninit", "NonNull", "ManuallyDrop"].contains(&i.as_str())
            || ["as_ptr", "as_mut_ptr", "from_raw_parts", "assume_init", "get_unchecked", "from_ptr", "cast_mut", "_mm"].iter().any(|n| i.starts_with(n)) { self.0 = true }
    }
}

fn memory(visit: impl FnOnce(&mut Memory)) -> bool {
    let mut all = Memory(false);
    visit(&mut all);
    all.0
}

/// The safe form of one call that skips a check.
fn checked(e: &Expr, own: &HashSet<String>) -> Option<Expr> {
    match e {
        Expr::MethodCall(m) if !own.contains(&m.method.to_string()) => {
            let (on, args) = (&m.receiver, m.args.iter().collect::<Vec<_>>());
            Some(match (m.method.to_string().as_str(), &args[..]) {
                ("get_unchecked", [i]) => parse_quote!(&#on[#i]),
                ("get_unchecked_mut", [i]) => parse_quote!(&mut #on[#i]),
                ("unwrap_unchecked", []) => parse_quote!(#on.unwrap()),
                ("unchecked_add", [x]) => parse_quote!((#on + #x)),
                ("unchecked_sub", [x]) => parse_quote!((#on - #x)),
                ("unchecked_mul", [x]) => parse_quote!((#on * #x)),
                ("split_at_unchecked", [x]) => parse_quote!(#on.split_at(#x)),
                _ => return None,
            })
        }
        Expr::Call(c) => {
            let Expr::Path(p) = &*c.func else { return None };
            let last = p.path.segments.last()?;
            let args = c.args.iter().collect::<Vec<_>>();
            Some(match (last.ident.to_string().as_str(), &args[..]) {
                ("read_volatile", [Expr::Reference(r)]) => (*r.expr).clone(),
                ("unreachable_unchecked", []) => parse_quote!(unreachable!()),
                ("from_u32_unchecked", [n]) => parse_quote!(char::from_u32(#n).unwrap()),
                ("transmute", [x]) => {
                    let PathArguments::AngleBracketed(a) = &last.arguments else { return None };
                    let of: Vec<String> = a.args.iter().map(|a| a.to_token_stream().to_string()).collect();
                    match of.iter().map(String::as_str).collect::<Vec<_>>()[..] {
                        ["u32", "f32"] => parse_quote!(f32::from_bits(#x)),
                        ["u64", "f64"] => parse_quote!(f64::from_bits(#x)),
                        ["f32", "u32"] | ["f64", "u64"] => parse_quote!((#x).to_bits()),
                        _ => return None,
                    }
                }
                _ => return None,
            })
        }
        _ => None,
    }
}

impl VisitMut for Checks {
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        visit_mut::visit_expr_mut(self, e);
        if let Some(new) = checked(e, &self.own) { *e = new; return }
        // `*&x[i]` is `x[i]`.
        if let Expr::Unary(ExprUnary { op: UnOp::Deref(_), expr, .. }) = e {
            if let Expr::Reference(r) = &**expr { if let Expr::Index(_) = &*r.expr { *e = (*r.expr).clone(); return } }
        }
        let Expr::Unsafe(u) = e else { return };
        if memory(|m| m.visit_block(&u.block)) { return }
        *e = match &u.block.stmts[..] {
            [Stmt::Expr(one, None)] => Expr::Paren(ExprParen { attrs: vec![], paren_token: Default::default(), expr: Box::new(one.clone()) }),
            _ => Expr::Block(ExprBlock { attrs: vec![], label: None, block: u.block.clone() }),
        };
    }
}

pub fn check(file: &mut File) {
    let own = file.items.iter().filter_map(|i| if let Item::Impl(i) = i { Some(&i.items) } else { None }).flatten().filter_map(|x| if let ImplItem::Fn(f) = x { Some(f.sig.ident.to_string()) } else { None }).collect();
    Checks { own }.visit_file_mut(file);
}

/// Whether a function that is called unsafe has more to it than left out checks.
pub fn truly(f: &ItemFn) -> bool { f.sig.unsafety.is_some() && memory(|m| { m.visit_signature(&f.sig); m.visit_block(&f.block) }) }
