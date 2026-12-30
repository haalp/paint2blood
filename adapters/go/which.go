// Which error it is. An error is a yes or no elsewhere: a function fails or it doesn't. Where a function compares errors, or gets one
// handed, they are numbers instead: 0 for nil, one for each of the project's fixed errors, and -1 for one that is made here,
// which is like no other. What such a function calls gets a copy that gives those numbers back, and what it gives beside an error.
package main

import (
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"maps"
	"slices"
	"strconv"
	"strings"
)

// coded: errors are numbers now.
var coded bool

func rawError(t types.Type) bool { return t != nil && t.String() == "error" }

// failure types: *NumError, or a struct or number with a method Error.
func (c *checker) makesError(t types.Type) bool {
	if t == nil || rawError(t) || types.IsInterface(t) {
		return false
	}
	return types.Implements(t, types.Universe.Lookup("error").Type().Underlying().(*types.Interface))
}

// errorful: a function that no kind describes only because it gets an error or gives back one of a type of its own.
func (c *checker) errorful(f *types.Func) bool {
	s := f.Type().(*types.Signature)
	for v := range s.Params().Variables() {
		if rawError(v.Type()) {
			return true
		}
	}
	return s.Results().Len() == 1 && c.makesError(s.Results().At(0).Type())
}

// decided reads the body again with errors as numbers.
func (m *maker) decided(d *ast.FuncDecl, jumps bool) (made Node, problem string) {
	coded = true
	m.c.wraps, m.c.unwraps = false, false
	defer func() { coded = false }()
	m.outer = true
	if jumps {
		made, problem = m.straight(d)
	} else {
		made, problem = m.body(d)
	}
	if problem == "" && m.c.wraps && m.c.unwraps {
		return node("block", "", ""), "an error that may hold another one"
	}
	return made, problem
}

// compares: this function has to know which error it got.
func (m *maker) tellsErrors(d *ast.FuncDecl) bool {
	found := false
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.BinaryExpr:
			found = found || rawError(m.c.info.TypeOf(n.X)) && !m.c.info.Types[n.Y].IsNil() || rawError(m.c.info.TypeOf(n.Y)) && !m.c.info.Types[n.X].IsNil()
		case *ast.SwitchStmt:
			found = found || n.Tag != nil && rawError(m.c.info.TypeOf(n.Tag))
		case *ast.CallExpr:
			f := m.function(n)
			found = found || f != nil && (f.FullName() == "errors.Is" || m.c.bodies[f] != nil && (m.c.errorful(f) || failing(f)))
		}
		return !found
	})
	return found
}

// sentinel is the number of an error that is always the same one, or 0.
func (m *maker) sentinel(e ast.Expr) int64 {
	e = ast.Unparen(e)
	key := ""
	if tv := m.c.info.Types[e]; tv.Value != nil && m.c.makesError(tv.Type) {
		key = tv.Type.String() + " " + tv.Value.ExactString()
	} else if id := named(e); id != nil {
		v, ok := m.c.info.Uses[id].(*types.Var)
		if !ok || !m.c.fixed(e) {
			return 0
		}
		key = m.c.p.origin(m.c, v)
	}
	if key == "" {
		return 0
	}
	if m.c.codes[key] == 0 {
		if m.c.codes == nil {
			m.c.codes = map[string]int64{}
		}
		m.c.codes[key] = int64(len(m.c.codes) + 1)
	}
	return m.c.codes[key]
}

// origin names the variable whose error this one holds. "" when it may be like an error made elsewhere, as structs are that
// hold the same.
func (p *project) origin(c *checker, v *types.Var) string {
	path := v.Pkg().Path()
	if path != p.path && !strings.HasPrefix(path, p.path+"/") {
		return path + "." + v.Name()
	}
	for _, f := range p.imported(path).files {
		for _, decl := range f.Decls {
			g, ok := decl.(*ast.GenDecl)
			if !ok || g.Tok != token.VAR {
				continue
			}
			for _, s := range g.Specs {
				s := s.(*ast.ValueSpec)
				for i, n := range s.Names {
					if c.info.Defs[n] != v || len(s.Values) != len(s.Names) {
						continue
					}
					switch x := ast.Unparen(s.Values[i]).(type) {
					case *ast.Ident, *ast.SelectorExpr:
						if to, ok := c.info.Uses[named(x)].(*types.Var); ok {
							return p.origin(c, to)
						}
					case *ast.UnaryExpr:
						return path + "." + v.Name()
					case *ast.CallExpr:
						if s, ok := x.Fun.(*ast.SelectorExpr); ok && s.Sel.Name == "New" {
							return path + "." + v.Name()
						}
					}
				}
			}
		}
	}
	return ""
}

func number(n int64) Node { return node("const", strconv.FormatInt(n, 10), "i64") }

// code is the number of an error.
func (m *maker) code(e ast.Expr) Node {
	e = ast.Unparen(e)
	if m.c.info.Types[e].IsNil() {
		return number(0)
	}
	if n := m.sentinel(e); n != 0 {
		return number(n)
	}
	t := m.c.info.TypeOf(e)
	switch x := e.(type) {
	case *ast.Ident:
		if v, ok := m.c.info.ObjectOf(x).(*types.Var); ok && rawError(t) && v.Parent() != v.Pkg().Scope() {
			return node("name", m.name(v), "i64")
		}
	case *ast.UnaryExpr, *ast.CompositeLit:
		if parts := fields(e); parts != nil && m.c.makesError(t) {
			m.c.holds(t, &m.c.wraps)
			return m.madeHere(parts)
		}
	case *ast.CallExpr:
		f := m.function(x)
		if f == nil {
			break
		}
		if m.c.bodies[f] != nil {
			return m.call(x)
		}
		switch f.FullName() {
		case "errors.New":
			return m.madeHere(x.Args)
		case "fmt.Errorf":
			if v := m.c.info.Types[x.Args[0]].Value; v != nil && !strings.Contains(constant.StringVal(v), "%w") {
				return m.madeHere(x.Args[1:])
			}
		}
	}
	no("an error whose origin isn't known")
	return Node{}
}

// holds notes that an error of this type may hold another one.
func (c *checker) holds(t types.Type, into *bool) {
	all := types.NewMethodSet(t)
	*into = *into || all.Lookup(nil, "Unwrap") != nil || all.Lookup(nil, "Is") != nil
}

// madeHere is an error that is made here of these, which are worked out before when they may panic.
func (m *maker) madeHere(parts []ast.Expr) Node {
	for _, x := range parts {
		if m.harmless(x) {
			continue
		}
		if m.early == nil {
			no("an error whose origin isn't known")
		}
		if rawError(m.c.info.TypeOf(x)) || m.c.makesError(m.c.info.TypeOf(x)) {
			if m.sentinel(x) == 0 {
				m.code(x) // that one is made too
			}
			continue
		}
		*m.early = append(*m.early, node("run", "", "", m.one(x)))
	}
	return number(-1)
}

// told is a comparison of errors.
func (m *maker) told(e *ast.BinaryExpr) Node {
	x, y := m.code(e.X), m.code(e.Y)
	if known := func(n Node) bool { return n.K == "const" && n.V != "-1" }; !known(x) && !known(y) {
		no("a comparison of two errors that are made somewhere")
	}
	return node("cmp", e.Op.String(), "bool", x, y)
}

// gave is a return of a function that fails, when the error is a number.
func (m *maker) gave(s *ast.ReturnStmt, give func([]Node) Node) Node {
	count := len(m.results) - 1
	values, back := []Node{}, Node{}
	if len(s.Results) == 0 {
		for _, v := range m.results {
			if v.Name() == "" || v.Name() == "_" {
				no("a bare return")
			}
			values = append(values, node("name", m.name(v), m.c.blood(v.Type())))
		}
		values, back = values[:count], values[count]
	} else if len(s.Results) == 1 && count > 0 { // return f()
		call := m.expr(s.Results[0])
		parts := []Node{call}
		for _, v := range m.results {
			name := m.fresh("got")
			parts = append(parts, node("new", name, m.c.blood(v.Type())))
			values = append(values, node("name", name, m.c.blood(v.Type())))
		}
		*m.early = append(*m.early, node("split", "", call.T, parts...))
		values, back = values[:count], values[count]
	} else {
		for i, x := range s.Results[:count] {
			t := m.c.blood(m.results[i].Type())
			if isPointerType(m.results[i].Type()) {
				values = append(values, m.optional(x, t))
			} else if m.c.info.Types[x].IsNil() {
				values = append(values, node("zero", "", t))
			} else {
				values = append(values, m.one(x))
			}
			// It is worked out also when the error is set.
			if !m.harmless(x) {
				name := m.fresh("kept")
				*m.early = append(*m.early, node("set", "", "", node("new", name, values[i].T), values[i]))
				values[i] = node("name", name, values[i].T)
			}
		}
		back = m.code(s.Results[count])
	}
	last := node("return", "", "")
	if count > 0 {
		last = give(values)
	}
	if back.K == "const" {
		if back.V == "0" {
			return last
		}
		return node("fail", "error", "")
	}
	if back.K != "name" {
		name := m.fresh("which")
		*m.early = append(*m.early, node("set", "", "", node("new", name, "i64"), back))
		back = node("name", name, "i64")
	}
	return node("block", "", "", node("if", "", "", node("cmp", "!=", "bool", back, number(0)), node("block", "", "", node("fail", "error", "")), node("block", "", "")), last)
}

// read reads `x, err := strconv.Atoi(s)`: an error of the library that is like none of the fixed ones.
func (m *maker) read(call *ast.CallExpr, s *ast.AssignStmt) (Node, bool) {
	f := m.function(call)
	if f == nil || m.c.bodies[f] != nil || !total[f.FullName()] || len(s.Lhs) != 2 {
		return Node{}, false
	}
	m.c.wraps = true
	coded = false
	value := m.expr(call)
	coded = true
	value.V += ", both"
	value.T = "(" + value.T + ", bool)"
	failed := m.fresh("failed")
	made := []Node{node("split", "", value.T, value, m.target(s.Lhs[0], s.Tok), node("new", failed, "bool"))}
	if id := asIdent(s.Lhs[1]); id != nil && id.Name == "_" {
		return node("seq", "", "", made...), true
	}
	to := m.target(s.Lhs[1], s.Tok)
	made = append(made, node("set", "", "", to, number(0)))
	to.K = "name"
	made = append(made, node("if", "", "", node("name", failed, "bool"), node("block", "", "", node("set", "", "", to, number(-1))), node("block", "", "")))
	return node("seq", "", "", made...), true
}

// asked are the library functions about errors.
func (m *maker) asked(e *ast.CallExpr, f *types.Func) (Node, bool) {
	if f.FullName() != "errors.Is" {
		return Node{}, false
	}
	of := m.sentinel(e.Args[1])
	if of == 0 {
		no("errors.Is with an error that isn't always the same")
	}
	m.c.unwraps = true
	return node("cmp", "==", "bool", m.code(e.Args[0]), number(of)), true
}

// copied is a call of a copy of a function, read in the way that everything is read now.
func (m *maker) copied(d *ast.FuncDecl, e *ast.CallExpr, how string) Node {
	f := m.c.info.Defs[d.Name].(*types.Func)
	s := f.Type().(*types.Signature)
	if m.depth >= 8 || s.Variadic() || len(m.c.p.changed(d)) > 0 || m.c.inHeap(f) || s.Results().Len() == 0 || slices.Contains(m.copying, d) {
		no("a call to %s, whose error has to be known", f.Name())
	}
	before := m.split
	m.split = nil
	given := m.arguments(e, d)
	apart := m.split
	m.split = before
	if apart != nil {
		no("a pointer that may be nil, given to a function")
	}
	vars := []*types.Var{}
	if s.Recv() != nil {
		vars = append(vars, s.Recv())
	}
	vars = append(vars, slices.Collect(s.Params().Variables())...)
	sub := *m
	sub.first, sub.early, sub.bytes = nil, nil, nil
	sub.decl, sub.depth, sub.void, sub.split = d, m.depth+1, map[types.Object]bool{}, nil
	sub.inners, sub.late, sub.picks, sub.mixed = map[types.Object]*inner{}, nil, nil, map[types.Object]bool{}
	sub.names, sub.firm, sub.copying = maps.Clone(m.names), maps.Clone(m.firm), append(slices.Clone(m.copying), d)
	for _, v := range vars {
		delete(sub.names, v)
		sub.firm[v] = isPointerType(v.Type()) && !isLink(m.c.blood(v.Type()))
	}
	sub.settled(d)
	sub.firmly(d)
	sub.lifted(d)
	lit := &ast.FuncLit{Type: d.Type, Body: d.Body}
	m.c.info.Types[lit] = types.TypeAndValue{Type: types.NewSignatureType(nil, nil, nil, types.NewTuple(vars...), s.Results(), false)}
	made, why := Node{}, ""
	try := func() {
		defer func() {
			if x := recover(); x != nil {
				text, ok := x.(untranslatable)
				if !ok {
					panic(x)
				}
				why = string(text)
			}
		}()
		made = sub.callInner(&inner{name: m.fresh(d.Name.Name + how), lit: lit, sets: map[*types.Var]bool{}}, given)
	}
	count := len(*m.lifts)
	if try(); slices.Contains(jumping, why) {
		*m.lifts, why = (*m.lifts)[:count], ""
		straight := &ast.FuncLit{Type: d.Type, Body: sub.straightened(d)}
		m.c.info.Types[straight] = m.c.info.Types[lit]
		lit = straight
		try()
	}
	if why != "" {
		no("%s", why)
	}
	return made
}
