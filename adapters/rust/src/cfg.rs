//! What `#[cfg(..)]` leaves in a file when the crate is built as Cargo would by default, on this machine.
use crate::*;
use syn::visit_mut::{self, VisitMut};

pub struct Build { pub features: HashSet<String> }

impl Build {
    /// The default features of the crate that `src` belongs to.
    pub fn of(src: &Path) -> Build { Build::with(src, vec!["default".to_string()]) }

    /// The same for the features that something else asks for.
    pub fn with(src: &Path, mut left: Vec<String>) -> Build {
        let mut features = HashSet::new();
        let text = src.ancestors().find_map(|d| std::fs::read_to_string(d.join("Cargo.toml")).ok()).unwrap_or_default();
        let mut table: HashMap<String, Vec<String>> = HashMap::new();
        let mut inside = false;
        let mut open: Option<String> = None;
        for line in text.lines() {
            let line = line.split('#').next().unwrap().trim();
            if open.is_none() && line.starts_with('[') { inside = line == "[features]"; continue }
            if !inside || line.is_empty() { continue }
            let rest = match (&open, line.split_once('=')) {
                (None, Some((name, rest))) => { open = Some(name.trim().trim_matches('"').to_string()); rest }
                _ => line,
            };
            let name = open.clone().unwrap_or_default();
            table.entry(name).or_default().extend(rest.split(['"', '\'']).skip(1).step_by(2).map(String::from));
            if rest.contains(']') { open = None }
        }
        while let Some(f) = left.pop() {
            if features.insert(f.clone()) { left.extend(table.get(&f).cloned().unwrap_or_default()) }
        }
        Build { features }
    }

    /// The crates next to the one that `src` belongs to that it depends on: how they are called here, where they are, and
    /// the features that they have then.
    pub fn neighbours(&self, src: &Path) -> Vec<(String, PathBuf, Vec<String>)> {
        let Some((dir, text)) = src.ancestors().find_map(|d| std::fs::read_to_string(d.join("Cargo.toml")).ok().map(|t| (d, t))) else { return vec![] };
        let quoted = |s: &str| s.split('"').skip(1).step_by(2).map(String::from).collect::<Vec<_>>();
        let mut found: Vec<(String, String)> = vec![];
        let mut table = String::new();
        for line in text.lines().map(str::trim).filter(|l| !l.starts_with('#')) {
            if line.starts_with('[') { table = line.trim_matches(['[', ']']).to_string(); continue }
            if table == "dependencies" { if let Some((name, rest)) = line.split_once('=') { found.push((name.trim().to_string(), rest.to_string())) } }
            if let Some(name) = table.strip_prefix("dependencies.") {
                match found.iter_mut().find(|f| f.0 == name) { Some(f) => { f.1.push(','); f.1.push_str(line) } None => found.push((name.to_string(), line.to_string())) }
            }
        }
        found.into_iter().filter_map(|(name, says)| {
            let after = |key: &str| says.split(key).nth(1).and_then(|r| r.trim_start().strip_prefix('=')).map(str::to_string);
            let path = quoted(&after("path")?).first()?.clone();
            let mut features = if after("default-features").is_some_and(|r| r.trim_start().starts_with("false")) { vec![] } else { vec!["default".to_string()] };
            if let Some(all) = after(" features").or_else(|| after(",features")) { features.extend(quoted(all.split(']').next()?)) }
            features.extend(self.features.iter().filter_map(|f| f.split_once('/').filter(|(n, _)| n.trim_end_matches('?') == name).map(|(_, f)| f.to_string())));
            Some((name.replace('-', "_"), dir.join(path).join("src"), features))
        }).filter(|(_, dir, _)| dir.is_dir()).collect()
    }

    /// Whether a condition holds, when that can be told.
    fn holds(&self, m: &Meta) -> Option<bool> {
        let name = m.path().get_ident()?.to_string();
        match m {
            Meta::List(l) => {
                let all = l.parse_args_with(punctuated::Punctuated::<Meta, Token![,]>::parse_terminated).ok()?;
                let all: Vec<Option<bool>> = all.iter().map(|m| self.holds(m)).collect();
                match name.as_str() {
                    "not" => all.first()?.map(|x| !x),
                    "all" => if all.contains(&Some(false)) { Some(false) } else if all.contains(&None) { None } else { Some(true) },
                    "any" => if all.contains(&Some(true)) { Some(true) } else if all.contains(&None) { None } else { Some(false) },
                    _ => None,
                }
            }
            Meta::NameValue(v) => {
                let Expr::Lit(ExprLit { lit: Lit::Str(s), .. }) = &v.value else { return None };
                let s = s.value();
                match name.as_str() {
                    "feature" => Some(self.features.contains(&s)),
                    "target_arch" => Some(s == std::env::consts::ARCH),
                    "target_os" => Some(s == std::env::consts::OS),
                    "target_family" => Some(s == std::env::consts::FAMILY),
                    "target_pointer_width" => Some(s == usize::BITS.to_string()),
                    "target_endian" => Some((s == "little") == cfg!(target_endian = "little")),
                    "target_feature" if cfg!(target_arch = "x86_64") => Some(["fxsr", "sse", "sse2"].contains(&s.as_str())),
                    _ => None,
                }
            }
            Meta::Path(_) => match name.as_str() {
                "test" | "doc" | "doctest" | "miri" | "docsrs" => Some(false),
                "debug_assertions" => Some(true),
                "unix" | "windows" => Some(name == std::env::consts::FAMILY),
                // A flag that only a build script sets, and none runs here.
                _ => Some(false),
            },
        }
    }

    /// Whether something with these attributes is there. Settled conditions are taken off.
    fn keeps(&self, attrs: &mut Vec<Attribute>) -> bool {
        let mut there = true;
        // `#[cfg_attr(unix, inline)]` is `#[inline]` where it holds.
        *attrs = std::mem::take(attrs).into_iter().flat_map(|a| {
            let all = if a.path().is_ident("cfg_attr") { a.parse_args_with(punctuated::Punctuated::<Meta, Token![,]>::parse_terminated).ok() } else { None };
            match all { Some(all) if all.first().and_then(|m| self.holds(m)) == Some(true) => all.iter().skip(1).map(|m| parse_quote!(#[#m])).collect(), _ => vec![a] }
        }).collect();
        attrs.retain(|a| {
            // Tests are told apart by theirs.
            if is_test(std::slice::from_ref(a)) { return true }
            if a.path().is_ident("cfg_attr") {
                let Meta::List(l) = &a.meta else { return true };
                let Ok(all) = l.parse_args_with(punctuated::Punctuated::<Meta, Token![,]>::parse_terminated) else { return true };
                return all.first().and_then(|m| self.holds(m)) != Some(false);
            }
            if !a.path().is_ident("cfg") { return true }
            match a.parse_args::<Meta>().ok().and_then(|m| self.holds(&m)) {
                Some(yes) => { there &= yes; false }
                None => true,
            }
        });
        there
    }
}

fn attributes(i: &mut Item) -> Option<&mut Vec<Attribute>> {
    Some(match i {
        Item::Const(x) => &mut x.attrs, Item::Enum(x) => &mut x.attrs, Item::Fn(x) => &mut x.attrs, Item::Impl(x) => &mut x.attrs, Item::Macro(x) => &mut x.attrs,
        Item::Mod(x) => &mut x.attrs, Item::Static(x) => &mut x.attrs, Item::Struct(x) => &mut x.attrs, Item::Trait(x) => &mut x.attrs, Item::Type(x) => &mut x.attrs,
        Item::Use(x) => &mut x.attrs,
        _ => return None,
    })
}

pub struct Only<'a>(pub &'a Build);

impl VisitMut for Only<'_> {
    fn visit_expr_mut(&mut self, e: &mut Expr) {
        if let Expr::Macro(m) = e {
            let said = if m.mac.path.is_ident("cfg") { m.mac.parse_body::<Meta>().ok().and_then(|m| self.0.holds(&m)) } else { None };
            if let Some(yes) = said { *e = parse_quote!(#yes) }
        }
        visit_mut::visit_expr_mut(self, e);
    }
    fn visit_file_mut(&mut self, f: &mut File) {
        f.items.retain_mut(|i| attributes(i).is_none_or(|a| self.0.keeps(a)));
        visit_mut::visit_file_mut(self, f);
    }
    fn visit_item_impl_mut(&mut self, i: &mut ItemImpl) {
        i.items.retain_mut(|x| match x {
            ImplItem::Fn(f) => self.0.keeps(&mut f.attrs),
            ImplItem::Const(c) => self.0.keeps(&mut c.attrs),
            _ => true,
        });
        visit_mut::visit_item_impl_mut(self, i);
    }
    fn visit_block_mut(&mut self, b: &mut Block) {
        b.stmts.retain_mut(|s| match s {
            Stmt::Local(l) => self.0.keeps(&mut l.attrs),
            Stmt::Item(i) => attributes(i).is_none_or(|a| self.0.keeps(a)),
            Stmt::Macro(m) => self.0.keeps(&mut m.attrs),
            Stmt::Expr(Expr::Block(ExprBlock { attrs, .. }) | Expr::Group(ExprGroup { attrs, .. }) | Expr::If(ExprIf { attrs, .. }) | Expr::Assign(ExprAssign { attrs, .. }) | Expr::Call(ExprCall { attrs, .. })
                | Expr::MethodCall(ExprMethodCall { attrs, .. }) | Expr::Return(ExprReturn { attrs, .. }) | Expr::Match(ExprMatch { attrs, .. }), _) => self.0.keeps(attrs),
            _ => true,
        });
        visit_mut::visit_block_mut(self, b);
    }
    fn visit_item_enum_mut(&mut self, e: &mut ItemEnum) {
        e.variants = std::mem::take(&mut e.variants).into_iter().filter_map(|mut v| self.0.keeps(&mut v.attrs).then_some(v)).collect();
    }
    fn visit_fields_unnamed_mut(&mut self, f: &mut FieldsUnnamed) {
        f.unnamed = std::mem::take(&mut f.unnamed).into_iter().filter_map(|mut x| (!is_test(&x.attrs) && self.0.keeps(&mut x.attrs)).then_some(x)).collect();
    }
    fn visit_expr_struct_mut(&mut self, s: &mut ExprStruct) {
        s.fields = std::mem::take(&mut s.fields).into_iter().filter_map(|mut x| (!is_test(&x.attrs) && self.0.keeps(&mut x.attrs)).then_some(x)).collect();
        // `..self` comes after a comma.
        if s.rest.is_some() && !s.fields.empty_or_trailing() { s.fields.push_punct(Default::default()) }
        visit_mut::visit_expr_struct_mut(self, s);
    }
    fn visit_expr_match_mut(&mut self, m: &mut ExprMatch) {
        m.arms.retain_mut(|a| self.0.keeps(&mut a.attrs));
        visit_mut::visit_expr_match_mut(self, m);
    }
    fn visit_fields_named_mut(&mut self, f: &mut FieldsNamed) {
        f.named = std::mem::take(&mut f.named).into_iter().filter_map(|mut x| (!is_test(&x.attrs) && self.0.keeps(&mut x.attrs)).then_some(x)).collect();
    }
}
