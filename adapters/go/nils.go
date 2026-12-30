// A list that is nil is an empty one in Blood. A field that the project asks for nil is never empty and yet not nil in the port: what
// is put there stops when it's empty, unless it is nil for sure. So whether it is empty says whether it is nil.
package main

import (
	"fmt"
	"go/ast"
	"go/token"
	"go/types"
	"maps"
	"slices"
	"strings"
)

// asked are the fields of structs that are lists and compared with nil somewhere.
func (p *project) asked(c *checker) map[*types.Var]bool {
	if p.nils != nil {
		return p.nils
	}
	p.nils = map[*types.Var]bool{}
	p.every(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		if c.stuck(d, map[*ast.FuncDecl]bool{}) {
			return
		}
		ast.Inspect(d.Body, func(n ast.Node) bool {
			if b, ok := n.(*ast.BinaryExpr); ok && (b.Op == token.EQL || b.Op == token.NEQ) {
				for i, x := range []ast.Expr{b.X, b.Y} {
					if c.info.Types[[]ast.Expr{b.Y, b.X}[i]].IsNil() {
						if v := c.listField(x); v != nil {
							p.nils[v] = true
						}
					}
				}
			}
			return true
		})
	})
	// Where a field gets what the function was handed, an empty one that isn't nil is as good as any: that can't be told.
	p.every(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		given := c.given(d)
		drop := func(v *types.Var, value ast.Expr) {
			if id := asIdent(ast.Unparen(value)); v != nil && id != nil && c.info.Uses[id] != nil && slices.Contains(given, c.info.Uses[id]) {
				delete(p.nils, v.Origin())
			}
		}
		ast.Inspect(d.Body, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.AssignStmt:
				for i := range n.Lhs {
					if len(n.Lhs) == len(n.Rhs) {
						drop(c.listField(n.Lhs[i]), n.Rhs[i])
					}
				}
			case *ast.CompositeLit:
				t := c.info.TypeOf(n)
				if t == nil {
					return true
				}
				s, ok := t.Underlying().(*types.Struct)
				for i, x := range n.Elts {
					if pair, keyed := x.(*ast.KeyValueExpr); keyed {
						if id := asIdent(pair.Key); ok && id != nil {
							v, _ := c.info.Uses[id].(*types.Var)
							drop(v, pair.Value)
						}
					} else if ok {
						drop(s.Field(i), x)
					}
				}
			}
			return true
		})
	})
	return p.nils
}

// stuck: the function can't be in a port, for what it or one that it calls does. What it asks makes no difference to others.
func (c *checker) stuck(d *ast.FuncDecl, seen map[*ast.FuncDecl]bool) bool {
	if seen[d] {
		return false
	}
	seen[d] = true
	found := false
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.GoStmt, *ast.SelectStmt, *ast.SendStmt:
			found = true
		case *ast.Ident:
			found = found || n.Name == "recover" && c.info.Types[n].IsBuiltin()
		case *ast.CallExpr:
			if to, _ := (&leads{c: c}).called(n); to != nil && !found {
				found = c.stuck(to, seen)
			}
		}
		return !found
	})
	return found
}

// listField is the field x.f when that is a list, or nil.
func (c *checker) listField(e ast.Expr) *types.Var {
	s, ok := ast.Unparen(e).(*ast.SelectorExpr)
	if !ok || c.info.Selections[s] == nil || c.info.Selections[s].Kind() != types.FieldVal {
		return nil
	}
	v := c.info.Selections[s].Obj().(*types.Var)
	if _, ok := v.Type().Underlying().(*types.Slice); !ok || v.Pkg() == nil {
		return nil
	}
	return v
}

// asks: x.f may be compared with nil, by its length.
func (m *maker) asks(e ast.Expr) bool {
	v := m.c.listField(e)
	return v != nil && m.c.p.asked(m.c)[v.Origin()]
}

// filled is what is put into such a field.
func (m *maker) filled(to *types.Var, field, value ast.Expr, n Node) Node {
	if to == nil || !m.c.p.asked(m.c)[to.Origin()] {
		return n
	}
	value = ast.Unparen(value)
	if n.K == "zero" || m.asks(value) {
		return n
	}
	switch x := value.(type) {
	case *ast.CompositeLit:
		if len(x.Elts) > 0 {
			return n
		}
	case *ast.CallExpr:
		// append(x.f, ..) to the same one
		if id := asIdent(x.Fun); id != nil && id.Name == "append" && m.c.info.Types[id].IsBuiltin() && (m.asks(x.Args[0]) || field != nil && m.alike(x.Args[0], field)) {
			return n
		}
	}
	return node("call", "golang.some", n.T, n)
}

// nilFields tells the generated file about them.
func (p *project) nilFields() string {
	names := map[string]bool{}
	for _, k := range p.pkgs {
		for name, t := range k.types {
			s, ok := t.spec.Type.(*ast.StructType)
			if !ok || t.inside {
				continue
			}
			for _, x := range s.Fields.List {
				for _, n := range x.Names {
					if v, ok := p.check().info.Defs[n].(*types.Var); ok && p.asked(p.check())[v] {
						names[fmt.Sprintf("%q: true", v.Pkg().Path()+" "+name+"."+n.Name)] = true
					}
				}
			}
		}
	}
	return "\n// __p2bNil are the lists for which an empty one stands for nil.\nvar __p2bNil = map[string]bool{" + strings.Join(slices.Sorted(maps.Keys(names)), ", ") + "}\n"
}
