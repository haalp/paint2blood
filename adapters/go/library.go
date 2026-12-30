// The library calls that need more than their name and arguments, and errors that are kept for later.
package main

import (
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"slices"
	"strconv"
	"strings"
)

func itoa(i int) string { return strconv.Itoa(i) }

// moduleOf is how the tree names a package of the project.
func (c *checker) moduleOf(f *types.Func) string {
	path := f.Pkg().Path()
	if path == c.p.path {
		return f.Pkg().Name()
	}
	return strings.TrimPrefix(path, c.p.path+"/")
}

// library is a call of a library function that is known by its name alone.
func (m *maker) library(f *types.Func, t string, given []Node) Node {
	return node("call", f.Pkg().Path()+"."+f.Name(), t, given...)
}

func elementOf(t string) string {
	if of, ok := strings.CutPrefix(t, "Vec<"); ok {
		return of[:len(of)-1]
	}
	no("a list of type %s", t)
	return ""
}

// closure wraps a function value for a helper that calls it with values of these types.
func (m *maker) closure(e ast.Expr, kinds ...string) Node {
	names, given := []string{}, []Node{}
	for range kinds {
		names = append(names, m.fresh("x"))
	}
	for i, k := range kinds {
		given = append(given, node("name", names[i], k))
	}
	made := m.passed(e, given...)
	return node("closure", strings.Join(names, " "), made.T, made)
}

// withFunction are the functions that take one that looks at a character, and where it stands.
var withFunction = map[string]int{"strings.Map": 0, "strings.IndexFunc": 1, "strings.FieldsFunc": 1, "strings.TrimFunc": 1,
	"strings.TrimLeftFunc": 1, "strings.TrimRightFunc": 1, "strings.ContainsFunc": 1, "strings.LastIndexFunc": 1,
	"slices.IndexFunc": 1, "slices.ContainsFunc": 1}

// special translates a library call that isn't only its name and arguments.
func (m *maker) special(e *ast.CallExpr, f *types.Func, t string) (Node, bool) {
	name := f.Pkg().Path() + "." + f.Name()
	if at, ok := withFunction[name]; ok && len(e.Args) == 2 {
		on := m.one(e.Args[1-at])
		kind := "i32"
		if strings.HasPrefix(name, "slices.") {
			kind = elementOf(on.T)
		}
		return node("call", name, t, on, m.closure(e.Args[at], kind)), true
	}
	switch name {
	case "fmt.Sprintf":
		if e.Ellipsis.IsValid() || m.c.info.Types[e.Args[0]].Value != nil {
			break
		}
		if format, first := m.format(e.Args[0]); format != "" && !slices.ContainsFunc(e.Args[1:], func(x ast.Expr) bool { return ownFormat(m.typeOf(x)) }) {
			return node("call", name, t, append(append([]Node{node("const", format, "str")}, first...), m.all(e.Args[1:])...)...), true
		}
	case "math/bits.Mul", "math/bits.Add":
		return node("call", name+"64", t, m.all(e.Args)...), true
	case "unicode/utf8.AppendRune":
		return node("call", "append...", t, m.one(e.Args[0]), node("convert", "", "str", m.one(e.Args[1]))), true
	case "cmp.Less":
		if of := m.c.blood(m.typeOf(e.Args[0])); of == "f64" || of == "f32" || of == "" {
			break
		}
		return node("cmp", "<", "bool", m.one(e.Args[0]), m.one(e.Args[1])), true
	case "encoding/json.Marshal":
		of := e.Args[0]
		if u, ok := ast.Unparen(of).(*ast.UnaryExpr); ok && u.Op == token.AND && asIdent(u.X) != nil {
			of = u.X // it writes what a pointer leads to
		}
		x := m.one(of)
		if (strings.HasPrefix(x.T, "Vec<") || strings.HasPrefix(x.T, "Map<")) && !m.neverNil(of, m.decl) {
			no("JSON of a list or map that may be nil")
		}
		return node("call", name, t, x), true
	case "strconv.AppendInt", "strconv.AppendUint":
		if m.c.info.Types[e.Args[0]].IsNil() {
			no("append to nil")
		}
		text := node("call", strings.Replace(name, "Append", "Format", 1), "str", m.all(e.Args[1:])...)
		return node("call", "append...", t, m.one(e.Args[0]), text), true
	case "slices.Sorted":
		// slices.Sorted(maps.Keys(m))
		if keys, ok := ast.Unparen(e.Args[0]).(*ast.CallExpr); ok {
			if g := m.function(keys); g != nil && g.FullName() == "maps.Keys" {
				return node("call", "sorted keys", t, m.one(keys.Args[0])), true
			}
		}
		no("a call to slices.Sorted")
	case "slices.Insert", "slices.Concat":
		if e.Ellipsis.IsValid() {
			if name == "slices.Insert" {
				return node("call", name, t, m.all(e.Args)...), true
			}
			no("a call with ...")
		}
		first := map[string]int{"slices.Insert": 2, "slices.Concat": 0}[name]
		rest := []Node{}
		k := t
		if name == "slices.Insert" {
			k = elementOf(t)
		}
		for _, x := range e.Args[first:] {
			rest = append(rest, m.value(x, k))
		}
		if name == "slices.Concat" {
			return node("call", name, t, node("list", "", "Vec<"+t+">", rest...)), true
		}
		return node("call", name, t, append(m.all(e.Args[:first]), node("list", "", t, rest...))...), true
	case "fmt.Sprint":
		if len(e.Args) == 1 && !e.Ellipsis.IsValid() && !ownFormat(m.typeOf(e.Args[0])) {
			return node("call", "fmt.Sprintf", t, node("const", "%v", "str"), m.one(e.Args[0])), true
		}
		no("a call to fmt.Sprint")
	}
	return Node{}, false
}

// sorts reads the ways to sort a list in place, for as far as equal elements can't be told apart or stay in order.
func (m *maker) sorts(call *ast.CallExpr, name string) (Node, bool) {
	plain := func(t string) bool { // equal ones are the same
		of := elementOf(t)
		return of == "str" || len(of) < 4 && (of[0] == 'i' || of[0] == 'u')
	}
	switch name {
	case "sort.Ints", "sort.Strings", "slices.Sort", "sort.Float64s":
		on := m.one(call.Args[0])
		if on.T == "Vec<f64>" {
			return node("do", "sort floats", "", on), true
		}
		if !plain(on.T) {
			no("a sort of type %s", on.T)
		}
		return node("do", "sort", "", on), true
	case "slices.Reverse":
		return node("do", "reverse", "", m.one(call.Args[0])), true
	case "sort.Sort", "sort.Stable":
		down, arg := "sort", ast.Unparen(call.Args[0])
		if c, ok := arg.(*ast.CallExpr); ok {
			if g := m.function(c); g != nil && g.FullName() == "sort.Reverse" {
				down, arg = "sort down", ast.Unparen(c.Args[0])
			}
		}
		if c, ok := arg.(*ast.CallExpr); ok && m.c.info.Types[c.Fun].IsType() {
			if t := m.typeOf(c).String(); t == "sort.IntSlice" || t == "sort.StringSlice" {
				return node("do", down, "", m.one(c.Args[0])), true
			}
		}
		no("a sort by the project's own type")
	case "sort.Slice", "sort.SliceStable":
		on := m.one(call.Args[0])
		lit, ok := ast.Unparen(call.Args[1]).(*ast.FuncLit)
		if !ok {
			no("a sort by a function value")
		}
		if down, ok := m.byItself(call.Args[0], lit); ok && plain(on.T) {
			return node("do", down, "", on), true
		}
		if name == "sort.Slice" {
			no("a sort that may change the order of equal elements")
		}
		return node("do", "sort by less", "", on, m.comparing(call.Args[0], lit, elementOf(on.T))), true
	case "slices.SortStableFunc", "slices.SortFunc":
		on := m.one(call.Args[0])
		of := elementOf(on.T)
		if s, ok := ast.Unparen(call.Args[1]).(*ast.SelectorExpr); ok && plain(on.T) {
			if g, ok := m.c.info.Uses[s.Sel].(*types.Func); ok && (g.FullName() == "cmp.Compare" || g.FullName() == "strings.Compare") {
				return node("do", "sort", "", on), true
			}
		}
		if name == "slices.SortFunc" {
			no("a sort that may change the order of equal elements")
		}
		return node("do", "sort by order", "", on, m.closure(call.Args[1], of, of)), true
	}
	return Node{}, false
}

// positions are the two arguments of a comparison for sort.Slice.
func (m *maker) positions(lit *ast.FuncLit) []types.Object {
	out := []types.Object{}
	for _, field := range lit.Type.Params.List {
		for _, n := range field.Names {
			out = append(out, m.c.info.Defs[n])
		}
	}
	if len(out) != 2 {
		no("a comparison without two names")
	}
	return out
}

// element: e is xs[i], for the list that is sorted.
func (m *maker) element(e ast.Expr, xs ast.Expr, i types.Object) bool {
	at, ok := ast.Unparen(e).(*ast.IndexExpr)
	return ok && m.alike(at.X, xs) && asIdent(at.Index) != nil && m.c.info.ObjectOf(asIdent(at.Index)) == i
}

// alike: both are the same variable, or the same field of one.
func (m *maker) alike(a, b ast.Expr) bool {
	a, b = ast.Unparen(a), ast.Unparen(b)
	if x, ok := a.(*ast.Ident); ok {
		y, ok := b.(*ast.Ident)
		return ok && m.c.info.ObjectOf(x) != nil && m.c.info.ObjectOf(x) == m.c.info.ObjectOf(y)
	}
	if x, ok := a.(*ast.CallExpr); ok { // len(x)
		y, is := b.(*ast.CallExpr)
		return is && len(x.Args) == 1 && len(y.Args) == 1 && asIdent(x.Fun) != nil && asIdent(x.Fun).Name == "len" && m.c.info.Types[x.Fun].IsBuiltin() && m.alike(x.Fun, y.Fun) && m.alike(x.Args[0], y.Args[0])
	}
	if x, ok := a.(*ast.BinaryExpr); ok && m.harmless(x) {
		y, is := b.(*ast.BinaryExpr)
		return is && x.Op == y.Op && m.alike(x.X, y.X) && m.alike(x.Y, y.Y)
	}
	if v, w := m.c.info.Types[a].Value, m.c.info.Types[b].Value; v != nil && w != nil {
		return v.ExactString() == w.ExactString()
	}
	x, ok := a.(*ast.SelectorExpr)
	y, is := b.(*ast.SelectorExpr)
	return ok && is && x.Sel.Name == y.Sel.Name && m.alike(x.X, y.X)
}

// byItself: the comparison is xs[i] < xs[j], or > for the other way around.
func (m *maker) byItself(xs ast.Expr, lit *ast.FuncLit) (string, bool) {
	if len(lit.Body.List) != 1 {
		return "", false
	}
	r, ok := lit.Body.List[0].(*ast.ReturnStmt)
	if !ok || len(r.Results) != 1 {
		return "", false
	}
	b, ok := ast.Unparen(r.Results[0]).(*ast.BinaryExpr)
	at := m.positions(lit)
	if !ok || b.Op != token.LSS && b.Op != token.GTR {
		return "", false
	}
	up := b.Op == token.LSS
	if m.element(b.X, xs, at[1]) && m.element(b.Y, xs, at[0]) {
		up = !up
	} else if !m.element(b.X, xs, at[0]) || !m.element(b.Y, xs, at[1]) {
		return "", false
	}
	return map[bool]string{true: "sort", false: "sort down"}[up], true
}

// comparing is the comparison as a function of two elements.
func (m *maker) comparing(xs ast.Expr, lit *ast.FuncLit, of string) Node {
	at := m.positions(lit)
	f := &inner{name: m.fresh("less"), lit: lit}
	m.around(f)
	if len(f.sets) > 0 {
		no("a function that changes what is around it, handed over")
	}
	list := m.variable(xs)
	f.uses = slices.DeleteFunc(f.uses, func(v *types.Var) bool { return v == list })
	names := []string{m.fresh("a"), m.fresh("b")}
	f.given = []Node{node("param", names[0], of), node("param", names[1], of)}
	f.picks = &picks{xs, list, map[types.Object]string{at[0]: names[0], at[1]: names[1]}}
	x, y := m.fresh("x"), m.fresh("x")
	made := m.callInner(f, []Node{node("name", x, of), node("name", y, of)})
	return node("closure", x+" "+y, "bool", made)
}

// picks: inside a comparison for sort.Slice, what xs[i] and xs[j] are called.
type picks struct {
	list  ast.Expr
	root  *types.Var
	names map[types.Object]string
}

// byteOrder reads binary.BigEndian.Uint32 and the like: how many bytes, and whether the lowest comes first.
func byteOrder(f *types.Func) (size, little string) {
	of, method, ok := strings.Cut(f.FullName(), ").")
	if !ok || of != "(encoding/binary.littleEndian" && of != "(encoding/binary.bigEndian" {
		return "", ""
	}
	size = map[string]string{"Uint16": "2", "Uint32": "4", "Uint64": "8"}[strings.TrimPrefix(method, "Put")]
	if size == "" {
		return "", ""
	}
	return size, strconv.FormatBool(of == "(encoding/binary.littleEndian")
}

// flag is an error that is kept: whether it is set.
func (m *maker) flag(e ast.Expr) Node {
	e = ast.Unparen(e)
	if m.c.info.Types[e].IsNil() {
		return node("zero", "", "error")
	}
	if id, ok := e.(*ast.Ident); ok && !m.nonnil[m.c.info.ObjectOf(id)] {
		if v, ok := m.c.info.ObjectOf(id).(*types.Var); ok && !m.c.fixed(e) && isErrorType(v.Type()) && v.Parent() != v.Pkg().Scope() {
			return node("name", m.name(v), "error")
		}
	}
	if m.failure(e) {
		return node("const", "true", "bool")
	}
	return node("const", "false", "bool")
}

// total are the library functions whose value beside an error is known.
var total = map[string]bool{"encoding/json.Marshal": true, "strconv.Atoi": true, "strconv.ParseInt": true, "strconv.ParseUint": true, "strconv.ParseBool": true, "strconv.ParseFloat": true}

// caught reads a call whose error is kept, or thrown away: `v, err = f()`.
func (m *maker) caught(call *ast.CallExpr, values []ast.Expr, failed ast.Expr, tok token.Token) Node {
	f := m.function(call)
	var to Node
	if id, ok := failed.(*ast.Ident); ok && id.Name == "_" {
		to = node("skip", "", "")
	} else {
		to = m.target(failed, tok)
	}
	if f != nil && f.Pkg() != nil && total[f.FullName()] {
		value := m.expr(call)
		value.V += ", both"
		of := value.T
		value.T = "(" + of + ", bool)"
		return node("split", "", value.T, value, m.target(values[0], tok), to)
	}
	value := m.expr(call)
	if value.K != "own" && value.K != "own!" {
		no("a result kept although its error is ignored")
	}
	if strings.HasPrefix(value.T, "(") && value.T != "()" {
		all := node("skip", "", "")
		targets := []Node{}
		for _, x := range values {
			targets = append(targets, m.target(x, tok))
		}
		if slices.ContainsFunc(targets, func(x Node) bool { return x.K != "skip" }) {
			if f == nil || m.c.p.beside(m.c, m.c.bodies[f]) != "0" {
				no("a result kept although its error is ignored")
			}
			all = node("new", m.fresh("got"), value.T)
		}
		made := node("caught", "", value.T, to, all, value)
		if all.K == "skip" {
			return made
		}
		return node("seq", "", "", made, node("split", "", value.T, append([]Node{node("name", all.V, value.T)}, targets...)...))
	}
	into := node("skip", "", "")
	if len(values) > 0 {
		into = m.target(values[0], tok)
		if into.K != "skip" {
			one := ""
			if f != nil {
				one = m.c.p.beside(m.c, m.c.bodies[f])
			}
			switch one {
			case "":
				no("a result kept although its error is ignored")
			case "0":
			case "NaN":
				return node("caught", "", value.T, to, into, value, node("call", "math.NaN", value.T))
			default:
				return node("caught", "", value.T, to, into, value, node("const", one, value.T))
			}
		}
	}
	return node("caught", "", value.T, to, into, value)
}

// unpacked reads `err := json.Unmarshal(data, &list)` for a list of whole numbers that is still nil.
func (m *maker) unpacked(call *ast.CallExpr, s *ast.AssignStmt) Node {
	u, ok := ast.Unparen(call.Args[1]).(*ast.UnaryExpr)
	if !ok || u.Op != token.AND || asIdent(u.X) == nil {
		no("JSON that is read into this")
	}
	v, _ := m.c.info.ObjectOf(asIdent(u.X)).(*types.Var)
	if v == nil || m.c.blood(v.Type()) != "Vec<i64>" {
		no("JSON that is read into a value of type %s", types.TypeString(v.Type(), func(p *types.Package) string { return p.Name() }))
	}
	// Nothing touches the list before, and the call runs once.
	empty, early := false, false
	ast.Inspect(m.decl, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.ValueSpec:
			empty = empty || len(n.Values) == 0 && slices.ContainsFunc(n.Names, func(id *ast.Ident) bool { return m.c.info.Defs[id] == v })
		case *ast.ForStmt, *ast.RangeStmt, *ast.FuncLit, *ast.LabeledStmt:
			early = early || n.Pos() < call.Pos() && call.Pos() < n.End()
		case *ast.Ident:
			early = early || m.c.info.Uses[n] == v && n.Pos() < u.Pos()
		}
		return true
	})
	if !empty || early {
		no("JSON that is read into a list that may hold something")
	}
	value := node("call", "encoding/json.Unmarshal", "(Vec<i64>, bool)", m.expr(call.Args[0]))
	return node("split", "", value.T, value, m.expr(u.X), m.target(s.Lhs[0], s.Tok))
}

// beside is what this function gives beside every error: "0" for nothing, "NaN", or a number. It is "" when that isn't always the same.
func (p *project) beside(c *checker, d *ast.FuncDecl) string {
	if d == nil {
		return ""
	}
	if known, ok := p.besides[d]; ok {
		return known
	}
	p.besides[d] = "" // for recursion
	all := map[string]bool{}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.FuncLit:
			return false
		case *ast.ReturnStmt:
			if len(n.Results) == 1 {
				if call, ok := ast.Unparen(n.Results[0]).(*ast.CallExpr); ok {
					to, _ := (&leads{c: c}).called(call)
					all[p.beside(c, to)] = true
					return true
				}
			}
			if len(n.Results) < 2 {
				all[""] = true
				return true
			}
			if c.info.Types[n.Results[len(n.Results)-1]].IsNil() {
				return true
			}
			for _, x := range n.Results[:len(n.Results)-1] {
				tv := c.info.Types[x]
				made, empty := ast.Unparen(x).(*ast.CompositeLit)
				switch {
				case tv.IsNil() || tv.Value != nil && slices.Contains([]string{"0", `""`, "false"}, tv.Value.ExactString()) || empty && len(made.Elts) == 0:
					all["0"] = true
				case tv.Value != nil && len(n.Results) == 2 && (tv.Value.Kind() == constant.Int || tv.Value.Kind() == constant.Float):
					all[literal(tv.Value, c.blood(tv.Type)).V] = true
				case len(n.Results) == 2 && c.isNaN(x):
					all["NaN"] = true
				default:
					all[""] = true
				}
			}
		}
		return true
	})
	if len(all) == 1 {
		for one := range all {
			p.besides[d] = one
		}
	}
	return p.besides[d]
}

func (c *checker) isNaN(e ast.Expr) bool {
	call, ok := ast.Unparen(e).(*ast.CallExpr)
	if !ok {
		return false
	}
	s, ok := call.Fun.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	f, ok := c.info.Uses[s.Sel].(*types.Func)
	return ok && f.FullName() == "math.NaN"
}

// leavesNil: something that this function makes may hold a map that is nil. Setting a key of that panics.
func (p *project) leavesNil(d *ast.FuncDecl) bool {
	if known, ok := p.nilMaps[d]; ok {
		return known
	}
	p.nilMaps[d] = false
	c, found := p.check(), false
	l := &leads{c: c}
	asked := map[*ast.Ident]bool{}         // the nil of a comparison
	filled := map[*ast.CompositeLit]bool{} // the maps it lacks are made by the next statements
	ast.Inspect(d, func(n ast.Node) bool {
		if b, ok := n.(*ast.BinaryExpr); ok {
			asked[asIdent(b.X)], asked[asIdent(b.Y)] = true, true
		}
		if b, ok := n.(*ast.BlockStmt); ok {
			for i := range b.List {
				if made := c.filledNext(b.List[i:]); made != nil {
					filled[made] = true
				}
			}
		}
		return true
	})
	ast.Inspect(d, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.CompositeLit:
			if filled[n] {
				return true
			}
			t := c.info.TypeOf(n)
			if t == nil {
				return true
			}
			if of, ok := types.Unalias(t).(*types.Pointer); ok {
				t = of.Elem()
			}
			if s, ok := t.Underlying().(*types.Struct); ok && len(n.Elts) < s.NumFields() {
				given := map[string]bool{}
				for _, x := range n.Elts {
					if pair, ok := x.(*ast.KeyValueExpr); ok {
						given[pair.Key.(*ast.Ident).Name] = true
					}
				}
				for i := range s.NumFields() {
					found = found || !given[s.Field(i).Name()] && holdsMap(s.Field(i).Type())
				}
			}
		case *ast.ValueSpec:
			if len(n.Values) == 0 {
				for _, id := range n.Names {
					if o := c.info.Defs[id]; o != nil {
						found = found || holdsMap(o.Type())
					}
				}
			}
		case *ast.Ident:
			if v, ok := c.info.Defs[n].(*types.Var); ok && d.Type.Results != nil && d.Type.Results.Pos() <= v.Pos() && v.Pos() < d.Type.Results.End() && !c.setFirst(d.Body, v) {
				found = found || holdsMap(v.Type())
			}
			found = found || n.Name == "nil" && !asked[n] && c.info.Types[n].IsNil() && d.Type.Results != nil && slices.ContainsFunc(d.Type.Results.List, func(f *ast.Field) bool {
				t := c.info.TypeOf(f.Type)
				return t != nil && holdsMap(t)
			})
		case *ast.CallExpr:
			if to, _ := l.called(n); to != nil {
				found = found || p.leavesNil(to)
			}
			if id, ok := n.Fun.(*ast.Ident); ok && (id.Name == "new" || id.Name == "make") && len(n.Args) > 0 {
				if t := c.info.TypeOf(n.Args[0]); t != nil && c.info.Types[n.Fun].IsBuiltin() {
					if s, ok := t.Underlying().(*types.Slice); ok {
						t = s.Elem()
					} else if id.Name == "make" {
						return true
					}
					found = found || holdsMap(t)
				}
			}
		}
		return true
	})
	p.nilMaps[d] = found
	return found
}

// holdsMap: the zero value of this type has a map in it that is nil.
func holdsMap(t types.Type) bool {
	switch t := t.Underlying().(type) {
	case *types.Map:
		return true
	case *types.Struct:
		for i := range t.NumFields() {
			if holdsMap(t.Field(i).Type()) {
				return true
			}
		}
	case *types.Array:
		return holdsMap(t.Elem())
	}
	return false
}
