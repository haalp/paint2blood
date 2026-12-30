// Variables of a package that nothing changes: tables and other constants that Go has no constants for.
package main

import (
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"strings"
)

// steady finds those of the project's packages, and what each is set to.
func (p *project) steady(c *checker) map[types.Object]ast.Expr {
	if p.tables != nil {
		return p.tables
	}
	p.tables = map[types.Object]ast.Expr{}
	for _, k := range p.pkgs {
		for _, f := range k.files {
			for _, d := range f.Decls {
				g, ok := d.(*ast.GenDecl)
				if !ok || g.Tok != token.VAR {
					continue
				}
				for _, s := range g.Specs {
					v := s.(*ast.ValueSpec)
					for i, n := range v.Names {
						if o := c.info.Defs[n]; o != nil && len(v.Values) == 0 {
							if zero := c.nothing(o.Type()); zero != nil {
								p.tables[o] = zero
							}
						}
						if len(v.Names) == len(v.Values) && c.written(v.Values[i]) && c.info.Defs[n] != nil {
							p.tables[c.info.Defs[n]] = v.Values[i]
						}
					}
				}
			}
		}
	}
	for _, k := range p.pkgs {
		for _, f := range k.files {
			above := []ast.Node{}
			ast.Inspect(f, func(n ast.Node) bool {
				if n == nil {
					above = above[:len(above)-1]
					return true
				}
				if id, ok := n.(*ast.Ident); ok {
					if o := c.info.Uses[id]; o != nil && p.tables[o] != nil && !c.reads(id, above) {
						delete(p.tables, o)
					}
				}
				above = append(above, n)
				return true
			})
		}
	}
	return p.tables
}

// nothing is what a number, text or bool is without a value, or nil for another type.
func (c *checker) nothing(t types.Type) ast.Expr {
	b, ok := t.Underlying().(*types.Basic)
	if !ok {
		return nil
	}
	e, v := &ast.BasicLit{Kind: token.INT, Value: "0"}, constant.Value(nil)
	switch {
	case b.Info()&types.IsInteger != 0:
		v = constant.MakeInt64(0)
	case b.Info()&types.IsFloat != 0:
		v = constant.MakeFloat64(0)
	case b.Info()&types.IsString != 0:
		v = constant.MakeString("")
	case b.Info()&types.IsBoolean != 0:
		v = constant.MakeBool(false)
	default:
		return nil
	}
	c.info.Types[e] = types.TypeAndValue{Type: t, Value: v}
	return e
}

// written: a value that is all there in the source.
func (c *checker) written(e ast.Expr) bool {
	switch e := e.(type) {
	case *ast.BasicLit:
		return true
	case *ast.Ident:
		_, fixed := c.info.Uses[e].(*types.Const)
		return fixed || c.info.Types[e].IsNil()
	case *ast.SelectorExpr:
		_, fixed := c.info.Uses[e.Sel].(*types.Const)
		return fixed
	case *ast.ParenExpr:
		return c.written(e.X)
	case *ast.UnaryExpr:
		return e.Op != token.AND && c.written(e.X)
	case *ast.BinaryExpr:
		return c.written(e.X) && c.written(e.Y)
	case *ast.KeyValueExpr:
		_, field := e.Key.(*ast.Ident)
		return (field || c.written(e.Key)) && c.written(e.Value)
	case *ast.CompositeLit:
		for _, x := range e.Elts {
			if !c.written(x) {
				return false
			}
		}
		return true
	case *ast.CallExpr:
		return len(e.Args) == 1 && c.info.Types[e.Fun].IsType() && c.written(e.Args[0])
	}
	return false
}

// reads: this use of a variable leaves it as it is, and nothing keeps what it leads to. `above` is what the use is in.
func (c *checker) reads(e ast.Expr, above []ast.Node) bool {
	for i := len(above) - 1; i >= 0; i-- {
		whole := c.info.TypeOf(e)
		if whole == nil {
			return false
		}
		switch n := above[i].(type) {
		case *ast.ParenExpr:
			e = n
			continue
		case *ast.IndexExpr:
			if n.X == e {
				e = n
				continue
			}
			return true
		case *ast.SelectorExpr:
			if n.Sel == e {
				e = n // of another package
				continue
			}
			if s := c.info.Selections[n]; s != nil && s.Kind() == types.FieldVal {
				e = n
				continue
			}
			g, ok := c.info.Uses[n.Sel].(*types.Func)
			return ok && !isPointerType(g.Type().(*types.Signature).Recv().Type()) && !refers(whole)
		case *ast.AssignStmt:
			for i, x := range n.Lhs {
				if x == e {
					return false
				}
				// Another name for it, which is only read too.
				if len(n.Lhs) == len(n.Rhs) && n.Rhs[i] == e && n.Tok == token.DEFINE && asIdent(x) != nil && refers(whole) {
					v, _ := c.info.Defs[asIdent(x)].(*types.Var)
					return v != nil && c.onlyRead(above[0], v)
				}
			}
			return !refers(whole)
		case *ast.IncDecStmt, *ast.SliceExpr:
			return false
		case *ast.UnaryExpr:
			if n.Op != token.AND || i == 0 {
				return n.Op != token.AND
			}
			switch up := above[i-1].(type) {
			case *ast.CallExpr: // a function that only looks at what it points to
				return c.handedToRead(up, n)
			case *ast.BinaryExpr:
				return up.Op == token.EQL || up.Op == token.NEQ
			}
			return false
		case *ast.BinaryExpr:
			return n.Op == token.EQL || n.Op == token.NEQ || !refers(whole)
		case *ast.RangeStmt:
			if n.X != e {
				return false
			}
			switch t := whole.Underlying().(type) {
			case *types.Slice:
				return !refers(t.Elem())
			case *types.Array:
				return !refers(t.Elem())
			case *types.Map:
				return !refers(t.Elem())
			}
			return true
		case *ast.CallExpr:
			if id, ok := ast.Unparen(n.Fun).(*ast.Ident); ok && c.info.Types[id].IsBuiltin() && (id.Name == "len" || id.Name == "cap") {
				return true
			}
			return !refers(whole) || c.handedToRead(n, e)
		}
		return !refers(whole)
	}
	return false
}

// handedToRead: this argument goes to a function of the project that only reads it.
func (c *checker) handedToRead(call *ast.CallExpr, e ast.Expr) bool {
	to, args := (&leads{c: c}).called(call)
	if to == nil {
		return false
	}
	given := c.given(to)
	for i, x := range args {
		if x == e && i < len(given) {
			v, _ := given[i].(*types.Var)
			return v != nil && c.onlyRead(to, v)
		}
	}
	return false
}

// onlyRead: nothing in there changes the variable or what it leads to, or keeps it.
func (c *checker) onlyRead(where ast.Node, v *types.Var) bool {
	if known, ok := c.readers[v]; ok {
		return known
	}
	if c.readers == nil {
		c.readers = map[*types.Var]bool{}
	}
	c.readers[v] = true // for recursion
	ok, above := true, []ast.Node{}
	ast.Inspect(where, func(n ast.Node) bool {
		if n == nil {
			above = above[:len(above)-1]
			return true
		}
		if id, is := n.(*ast.Ident); is && c.info.Uses[id] == v && !c.reads(id, above) {
			ok = false
		}
		above = append(above, n)
		return true
	})
	c.readers[v] = ok
	return ok
}

// isTable reads p == &table, where every pointer of that type leads to a table: then it's the same one when it holds the same.
func (m *maker) isTable(e *ast.BinaryExpr) (Node, bool) {
	for i, x := range []ast.Expr{e.X, e.Y} {
		u, ok := ast.Unparen(x).(*ast.UnaryExpr)
		if !ok || u.Op != token.AND || asIdent(u.X) == nil {
			continue
		}
		v, _ := m.c.info.Uses[asIdent(u.X)].(*types.Var)
		if v == nil || m.c.p.steady(m.c)[v] == nil || !m.c.onlyTables(v.Type()) {
			continue
		}
		other := m.expr([]ast.Expr{e.Y, e.X}[i])
		if !strings.HasPrefix(other.T, "pointer struct") {
			return Node{}, false
		}
		return node("cmp", e.Op.String(), "bool", other, m.expr(u.X)), true
	}
	return Node{}, false
}

// onlyTables: a type of the package's own, of which nothing but tables that all differ is ever pointed to.
func (c *checker) onlyTables(t types.Type) bool {
	named, ok := types.Unalias(t).(*types.Named)
	if !ok || named.Obj().Exported() {
		return false
	}
	fine, seen := true, map[string]bool{}
	for v, value := range c.p.steady(c) {
		if types.Identical(v.Type(), named) {
			parts := ""
			if made, ok := value.(*ast.CompositeLit); ok {
				for _, x := range made.Elts {
					if at := c.info.Types[x].Value; at != nil {
						parts += at.ExactString() + " "
					} else {
						fine = false
					}
				}
			}
			fine = fine && parts != "" && !seen[parts]
			seen[parts] = true
		}
	}
	for _, k := range c.p.pkgs {
		for _, f := range k.files {
			ast.Inspect(f, func(n ast.Node) bool {
				switch n := n.(type) {
				case *ast.UnaryExpr:
					if n.Op == token.AND && c.info.TypeOf(n.X) != nil && types.Identical(c.info.TypeOf(n.X), named) {
						id := asIdent(ast.Unparen(n.X))
						fine = fine && id != nil && c.info.Uses[id] != nil && c.p.steady(c)[c.info.Uses[id]] != nil
					}
				case *ast.CallExpr:
					if id := asIdent(n.Fun); id != nil && id.Name == "new" && len(n.Args) == 1 && c.info.TypeOf(n.Args[0]) != nil && types.Identical(c.info.TypeOf(n.Args[0]), named) {
						fine = false
					}
				}
				return fine
			})
		}
	}
	return fine
}

// inserts: all that this method does is to set the keys that it is given to one fixed value, so that the order of such
// calls makes no difference.
func (c *checker) inserts(d *ast.FuncDecl) bool {
	if d.Recv == nil || d.Type.Results != nil || d.Body == nil || len(d.Body.List) != 1 {
		return false
	}
	list, s := d.Body.List, ast.Stmt(nil)
	given := c.given(d)
	key := types.Object(nil)
	if r, ok := list[0].(*ast.RangeStmt); ok {
		over, value := asIdent(r.X), asIdent(r.Value)
		if over == nil || value == nil || len(r.Body.List) != 1 || c.info.ObjectOf(over) != given[len(given)-1] {
			return false
		}
		s, key = r.Body.List[0], c.info.ObjectOf(value)
	} else {
		s, key = list[0], given[len(given)-1]
	}
	set, ok := s.(*ast.AssignStmt)
	if !ok || len(set.Lhs) != 1 || set.Tok != token.ASSIGN || key == nil {
		return false
	}
	at, ok := set.Lhs[0].(*ast.IndexExpr)
	if !ok || asIdent(at.Index) == nil || c.info.ObjectOf(asIdent(at.Index)) != key {
		return false
	}
	f, ok := at.X.(*ast.SelectorExpr)
	if !ok || asIdent(f.X) == nil || c.info.ObjectOf(asIdent(f.X)) != given[0] {
		return false
	}
	if t := c.info.TypeOf(at.X); t == nil {
		return false
	} else if _, ok := t.Underlying().(*types.Map); !ok {
		return false
	}
	id := asIdent(set.Rhs[0])
	return c.written(set.Rhs[0]) || id != nil && c.info.ObjectOf(id) != nil && c.p.steady(c)[c.info.ObjectOf(id)] != nil
}

// table is the variable of a package that nothing changes: a value of its own, or a name that stands for it from the start.
func (m *maker) table(e ast.Expr, v *types.Var) Node {
	value := m.c.p.steady(m.c)[v]
	k := m.c.blood(v.Type())
	if value == nil || k == "" || k == "error" {
		no("the module variable %s", v.Name())
	}
	if _, plain := v.Type().Underlying().(*types.Basic); plain {
		return m.expr(value)
	}
	if name := m.names[v]; name != "" && m.first != nil {
		return node("name", name, k)
	}
	if m.first == nil {
		no("the module variable %s in a function inside", v.Name())
	}
	made := m.value(value, k)
	*m.first = append(*m.first, node("set", "", "", node("new", m.name(v), k), made))
	return node("name", m.names[v], k)
}

// steadily: e names one of those, for the facts.
func (p *project) steadily(c *checker, id *ast.Ident) bool {
	o := c.info.Uses[id]
	return o != nil && p.steady(c)[o] != nil
}
