// Structs, pointers and methods in the trees. A pointer that surely points somewhere has the type `pointer T`, one that
// may be nil `maybe T`. Blood has neither: the first is the value itself, the second an Option.
package main

import (
	"go/ast"
	"go/token"
	"go/types"
	"slices"
	"strings"
)

// record is how a tree spells a struct of the project: `struct geo.Point`, or `struct* geo.Bag` when it holds slices or
// maps, which copies of it share. It is "" when the struct has no kind.
func (c *checker) record(t *types.Named) string {
	if t.Obj().Pkg() == nil || t.TypeArgs().Len() > 0 {
		return ""
	}
	k := c.p.imported(t.Obj().Pkg().Path())
	if k == nil || k.types[t.Obj().Name()] == nil || t.Obj().Parent() != t.Obj().Pkg().Scope() {
		return ""
	}
	c.p.at = k
	kind := c.p.named(k, k.types[t.Obj().Name()], nil)
	name := k.module + "." + t.Obj().Name()
	if !strings.HasPrefix(kind, name+"{") {
		return ""
	}
	if strings.Contains(kind, "Vec<") || strings.Contains(kind, "Map<") {
		return "struct* " + name
	}
	return "struct " + name
}

// refers: a value of this type leads to memory elsewhere.
func refers(t types.Type) bool {
	switch t := t.Underlying().(type) {
	case *types.Basic:
		return false
	case *types.Array:
		return refers(t.Elem())
	case *types.Struct:
		for i := range t.NumFields() {
			if refers(t.Field(i).Type()) {
				return true
			}
		}
		return false
	}
	return true
}

func isPointerType(t types.Type) bool {
	_, ok := types.Unalias(t).(*types.Pointer)
	return ok
}

// solid: a pointer that is surely not nil.
func (m *maker) solid(e ast.Expr) bool {
	switch e := ast.Unparen(e).(type) {
	case *ast.Ident:
		return m.firm[m.c.info.ObjectOf(e)]
	case *ast.UnaryExpr:
		return e.Op == token.AND
	case *ast.CallExpr:
		id, ok := ast.Unparen(e.Fun).(*ast.Ident)
		return ok && id.Name == "new" && m.c.info.Types[id].IsBuiltin()
	}
	return false
}

// firmly finds the pointers that are made from something solid. None is ever set again: `target` refuses that.
func (m *maker) firmly(d *ast.FuncDecl) {
	note := func(id ast.Expr, value ast.Expr) {
		if x, ok := id.(*ast.Ident); ok {
			if o := m.c.info.Defs[x]; o != nil && isPointerType(o.Type()) && m.solid(value) {
				m.firm[o] = true
			}
		}
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			for i := range n.Lhs {
				if len(n.Lhs) == len(n.Rhs) {
					note(n.Lhs[i], n.Rhs[i])
				}
			}
		case *ast.ValueSpec:
			for i := range n.Values {
				if len(n.Names) == len(n.Values) {
					note(n.Names[i], n.Values[i])
				}
			}
		}
		return true
	})
}

func pointer(n Node) Node {
	n.T = "pointer " + n.T
	return n
}

// deref is what a pointer points to. A nil one panics.
func deref(n Node) Node {
	if of, ok := strings.CutPrefix(n.T, "maybe "); ok {
		return node("there", "", of, n)
	}
	n.T = strings.TrimPrefix(n.T, "pointer ")
	return n
}

// address is &e outside a call: only of something new, as a variable would be known under two names.
func (m *maker) address(e ast.Expr) Node {
	if made, ok := ast.Unparen(e).(*ast.CompositeLit); ok {
		return pointer(m.expr(made))
	}
	no("the address of a variable")
	return Node{}
}

// path follows fields, also through embedded structs, and gives the type it arrives at.
func (m *maker) path(e ast.Expr, index []int) (Node, types.Type) {
	n, t := m.expr(e), m.typeOf(e)
	for _, i := range index {
		if p, ok := types.Unalias(t).(*types.Pointer); ok {
			n, t = deref(n), p.Elem()
		}
		s, ok := t.Underlying().(*types.Struct)
		if !ok {
			no("a field of type %s", t)
		}
		f := s.Field(i)
		t = f.Type()
		k := m.c.blood(t)
		if k == "" {
			no("the field %s", f.Name())
		}
		n = node("field", f.Name(), k, n)
	}
	return n, t
}

// isPlace: something in memory that can be handed on to be changed.
func isPlace(n Node) bool {
	switch n.K {
	case "name":
		return true
	case "field":
		return isPlace(n.A[0])
	case "index":
		return isPlace(n.A[0]) && !strings.HasPrefix(n.A[0].T, "Map<") && n.A[0].T != "str"
	}
	return false
}

// lent is an argument for a parameter that is a pointer. `lend` when the function changes what it points to.
func (m *maker) lent(n Node, addressed, changes bool) Node {
	if addressed && !isPlace(n) {
		no("the address of a value that is worked out here")
	}
	t := n.T
	if addressed {
		t = "pointer " + t
	}
	if !strings.HasPrefix(t, "pointer ") {
		no("a pointer that may be nil, given to a function")
	}
	if changes {
		if !isPlace(n) {
			no("a function that changes a value nobody keeps")
		}
		return node("lend", "", t, n)
	}
	if addressed {
		return node("addr", "", t, n)
	}
	return n
}

// shared is an argument that isn't a pointer. A function may still change the inside of a slice or a map.
func shared(n Node, changes bool) Node {
	if !changes {
		return n
	}
	if !isPlace(n) {
		no("a function that changes a value nobody keeps, or a part of one")
	}
	return node("lend", "", n.T, n)
}

// notOwn refuses to set a field of an argument, or the argument itself, when the function gives that back for what it
// changes inside: the caller never sees the field, which is of a copy.
func (m *maker) notOwn(e ast.Expr) {
	for {
		switch t := ast.Unparen(e).(type) {
		case *ast.SelectorExpr:
			if !isPointerType(m.typeOf(t.X)) {
				e = t.X
				continue
			}
		case *ast.Ident:
			if m.mixed[m.c.info.ObjectOf(t)] {
				no("an argument that is set, and changed inside")
			}
		}
		return
	}
}

// arguments are what a call of the project's function gives it, the receiver first.
func (m *maker) arguments(e *ast.CallExpr, d *ast.FuncDecl) []Node {
	changed := m.c.p.changed(d)
	params, out := inputs(d), []Node{}
	if d.Recv != nil {
		s, ok := ast.Unparen(e.Fun).(*ast.SelectorExpr)
		if ok && isPointer(params[0].kind) && slices.Contains(changed, 0) {
			m.notOwn(s.X)
		}
		if !ok || m.c.info.Selections[s] == nil || m.c.info.Selections[s].Kind() != types.MethodVal {
			no("a method used as a function")
		}
		index := m.c.info.Selections[s].Index()
		n, t := m.path(s.X, index[:len(index)-1])
		switch {
		case isPointer(params[0].kind):
			n = m.lent(n, !isPointerType(t), slices.Contains(changed, 0))
		case isPointerType(t):
			n = deref(n)
			fallthrough
		default:
			n = shared(n, slices.Contains(changed, 0))
		}
		out = append(out, n)
	}
	for _, x := range e.Args {
		i := len(out)
		if i >= len(params) || !isPointer(params[i].kind) {
			out = append(out, shared(m.one(x), slices.Contains(changed, i)))
			continue
		}
		if m.c.info.Types[x].IsNil() {
			no("nil given to a function")
		}
		if u, ok := ast.Unparen(x).(*ast.UnaryExpr); ok && u.Op == token.AND {
			if _, made := ast.Unparen(u.X).(*ast.CompositeLit); !made {
				if slices.Contains(changed, i) {
					m.notOwn(u.X)
				}
				out = append(out, m.lent(m.expr(u.X), true, slices.Contains(changed, i)))
				continue
			}
		}
		out = append(out, m.lent(m.expr(x), false, slices.Contains(changed, i)))
	}
	return out
}

// known works out a condition that only asks whether a pointer is nil that can't be.
func (m *maker) known(e ast.Expr) (value, ok bool) {
	switch e := ast.Unparen(e).(type) {
	case *ast.UnaryExpr:
		if e.Op == token.NOT {
			value, ok = m.known(e.X)
			return !value, ok
		}
	case *ast.BinaryExpr:
		switch e.Op {
		case token.EQL, token.NEQ:
			x, y := e.X, e.Y
			if m.c.info.Types[x].IsNil() {
				x, y = y, x
			}
			if m.c.info.Types[y].IsNil() && isPointerType(m.typeOf(x)) && m.solid(x) {
				return e.Op == token.NEQ, true
			}
		case token.LAND, token.LOR:
			settles := e.Op == token.LOR
			a, first := m.known(e.X)
			b, second := m.known(e.Y)
			if first && a == settles {
				return settles, true
			}
			return b, first && second
		}
	}
	return false, false
}

// structure is a struct literal: a `part` for every field, those that were left out last.
func (m *maker) structure(e *ast.CompositeLit, k string) Node {
	of := m.typeOf(e).Underlying().(*types.Struct)
	parts, given := []Node{}, map[string]bool{}
	add := func(f *types.Var, value ast.Expr) {
		t := m.c.blood(f.Type())
		if t == "" {
			no("the field %s", f.Name())
		}
		given[f.Name()] = true
		if value == nil || m.c.info.Types[value].IsNil() {
			parts = append(parts, node("part", f.Name(), t, node("zero", "", t)))
			return
		}
		parts = append(parts, node("part", f.Name(), t, m.one(value)))
	}
	for i, x := range e.Elts {
		f, value := (*types.Var)(nil), x
		if pair, ok := x.(*ast.KeyValueExpr); ok {
			value = pair.Value
			for j := range of.NumFields() {
				if of.Field(j).Name() == pair.Key.(*ast.Ident).Name {
					f = of.Field(j)
				}
			}
		} else {
			f = of.Field(i)
		}
		add(f, value)
	}
	for j := range of.NumFields() {
		if !given[of.Field(j).Name()] {
			add(of.Field(j), nil)
		}
	}
	return node("record", "", k, parts...)
}

// ownFormat: fmt calls a method of this type instead of writing its value.
func ownFormat(t types.Type) bool {
	all := types.NewMethodSet(t)
	for _, name := range []string{"String", "Error", "Format", "GoString"} {
		if all.Lookup(nil, name) != nil {
			return true
		}
	}
	return false
}

// failing: the function's last result is an error.
func failing(f *types.Func) bool {
	r := f.Type().(*types.Signature).Results()
	return r.Len() > 0 && isErrorType(r.At(r.Len()-1).Type())
}

// alone is a call of the project's function that gives nothing but an error, or nil.
func (m *maker) alone(e ast.Expr) *ast.CallExpr {
	call, ok := ast.Unparen(e).(*ast.CallExpr)
	if !ok {
		return nil
	}
	f := m.function(call)
	if f == nil || m.c.bodies[f] == nil || !failing(f) || f.Type().(*types.Signature).Results().Len() != 1 {
		return nil
	}
	return call
}
