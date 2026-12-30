//! What `#[cfg(..)]` leaves in a file when the crate is built as Cargo would by default, on this machine.
use crate::*;
use syn::visit_mut::{self, VisitMut};

pub struct Build { pub features: HashSet<String> }

/// The source of a crate from where Cargo keeps what it fetched: the version in the project's Cargo.lock, or without one
/// the newest that fits what is asked for. `Some(None)` is one that is there and can't be read here.
fn registered(name: &str, asked: &str, dir: &Path) -> Option<Option<PathBuf>> {
    let home = std::env::var_os("CARGO_HOME").map(PathBuf::from).or_else(|| std::env::var_os("HOME").map(|h| Path::new(&h).join(".cargo")))?;
    let numbers = |v: &str| -> Vec<u64> { v.split(['.', '-', '+']).map_while(|n| n.trim().parse().ok()).take(3).collect() };
    let locked: Vec<String> = dir.ancestors().find_map(|d| std::fs::read_to_string(d.join("Cargo.lock")).ok()).map(|t| t.split("[[package]]").filter(|p| p.contains(&format!("name = \"{name}\"\n")))
        .filter_map(|p| p.split("version = \"").nth(1)?.split('"').next().map(String::from)).collect()).unwrap_or_default();
    let want = numbers(asked.trim_start_matches(['^', '=', '~', ' ']));
    // `0.25.8` fits 0.25.10 and not 0.26.0: the first number that isn't 0 stays.
    let stays = want.iter().position(|n| *n > 0).map_or(want.len(), |i| i + 1);
    let fits = |v: &[u64]| v.len() == 3 && v[..stays.min(3)] == want[..stays] && *v >= want[..];
    let mut all: Vec<(Vec<u64>, PathBuf)> = std::fs::read_dir(home.join("registry/src")).ok()?.flatten().filter_map(|r| std::fs::read_dir(r.path()).ok()).flatten().flatten().filter_map(|e| {
        let file = e.file_name().into_string().ok()?;
        let version = file.strip_prefix(name)?.strip_prefix('-')?.to_string();
        let v = numbers(&version);
        (version.starts_with(|c: char| c.is_ascii_digit()) && fits(&v) && !version.contains('-') && (locked.is_empty() || locked.contains(&version))).then(|| (v, e.path()))
    }).collect();
    all.sort();
    let (_, path) = all.pop()?;
    // What a build script decides isn't known, and a macro that is a program isn't run.
    let text = std::fs::read_to_string(path.join("Cargo.toml")).ok()?;
    if path.join("build.rs").exists() || text.contains("proc-macro = true") || !path.join("src/lib.rs").exists() { return Some(None) }
    // One on top of something that can only be there once, such as a library of the system or a pool of threads, isn't pure.
    let folder = path.parent()?;
    let linked = text.split("\n[dependencies.").skip(1).map(|t| t.split("\n[").next().unwrap_or("")).filter(|t| !t.contains("optional = true")).filter_map(|t| t.split(']').next()).any(|name| {
        std::fs::read_dir(folder).is_ok_and(|all| all.flatten().any(|e| {
            e.file_name().to_str().and_then(|f| f.strip_prefix(name)).and_then(|f| f.strip_prefix('-')).is_some_and(|v| v.starts_with(|c: char| c.is_ascii_digit()))
                && std::fs::read_to_string(e.path().join("Cargo.toml")).is_ok_and(|t| t.contains("\nlinks = "))
        }))
    });
    Some((!linked).then(|| path.join("src")))
}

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

    /// The crates that the one that `src` belongs to depends on: how they are called here, where they are, and the features
    /// that they have then. Those next to it are read, and those that Cargo has on this machine; nothing is fetched. The
    /// names of those that aren't there go to `absent`, with that of the package.
    pub fn neighbours(&self, src: &Path, absent: &mut HashMap<String, String>) -> Vec<(String, PathBuf, Vec<String>)> {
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
            let path = after("path").and_then(|p| quoted(&p).first().map(|p| dir.join(p).join("src")));
            let given = |key: &str| after(key).and_then(|r| quoted(&r).first().cloned());
            // One that is only there with a feature that this build doesn't have.
            if path.is_none() && after("optional").is_some_and(|r| r.trim_start().starts_with("true")) && !self.features.contains(&name) && !self.features.contains(&format!("dep:{name}")) { return None }
            let path = path.or_else(|| {
                let package = given("package").unwrap_or(name.clone());
                let found = registered(&package, &given("version").or_else(|| quoted(&says).first().cloned().filter(|_| !says.contains('{'))).unwrap_or_default(), dir);
                if found.is_none() { absent.insert(name.replace('-', "_"), package); }
                found.flatten()
            })?;
            let mut features = if after("default-features").is_some_and(|r| r.trim_start().starts_with("false")) { vec![] } else { vec!["default".to_string()] };
            if let Some(all) = after(" features").or_else(|| after(",features")) { features.extend(quoted(all.split(']').next()?)) }
            features.extend(self.features.iter().filter_map(|f| f.split_once('/').filter(|(n, _)| n.trim_end_matches('?') == name).map(|(_, f)| f.to_string())));
            Some((name.replace('-', "_"), path, features))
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
