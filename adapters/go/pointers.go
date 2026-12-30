// Structs, pointers and methods in the trees. A pointer that surely points somewhere has the type `pointer T`, one that
// may be nil `maybe T`. Blood has neither: the first is the value itself, the second an Option.
//
// Where a type is linked to itself, as in a list or a tree, sharing is what its pointers are for. There a pointer has the
// type `link T`: it is a place in a list of all the T, and 0 for nil. Structs that hold those are `linked m.T`.
package main

import (
	"go/ast"
	"go/token"
	"go/types"
	"maps"
	"slices"
	"strings"
)

// record is how a tree spells a struct of the project: `struct geo.Point`, or `struct* geo.Bag` when it holds slices or
// maps, which copies of it share, and `struct^ geo.Bag` when it holds pointers. It is "" when the struct has no kind.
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
	if of, _, ok := strings.Cut(kind, "{"); ok && plainName.MatchString(of) {
		name = of // type Hex Color
	}
	if !strings.HasPrefix(kind, name+"{") {
		return ""
	}
	what := "struct"
	if strings.Contains(kind, "Option<Box<") {
		what = "linked"
	}
	kind = unlinked(kind)
	if pointed := pointersIn(kind); len(pointed) > 0 {
		what += "^" + strings.Join(pointed, "|")
	} else if strings.Contains(kind, "Vec<") || strings.Contains(kind, "Map<") || strings.Contains(kind, "Set<") {
		what += "*"
	}
	return what + " " + name
}

// until is the end of a type that starts at the beginning of a text.
func until(text string) int {
	deep := 0
	for i, c := range text {
		if c == '>' && i > 0 && text[i-1] == '-' {
			continue // fn(i64) -> i64
		}
		switch c {
		case '<', '{', '(':
			deep++
		case '>', '}', ')':
			if deep == 0 {
				return i
			}
			deep--
		case ',':
			if deep == 0 {
				return i
			}
		}
	}
	return len(text)
}

// unlinked leaves out what is behind links.
func unlinked(kind string) string {
	const link = "Option<Box<"
	for {
		at := strings.Index(kind, link)
		if at < 0 {
			return kind
		}
		end := at + len(link) + until(kind[at+len(link):])
		kind = kind[:at] + "u64" + kind[end+2:]
	}
}

// pointersIn lists the types that the pointers in a kind point to.
func pointersIn(kind string) []string {
	out := []string{}
	for from := 0; ; {
		at := strings.Index(kind[from:], "Option<")
		if at < 0 {
			return out
		}
		from += at + len("Option<")
		of := kind[from : from+until(kind[from:])]
		name, _, _ := strings.Cut(of, "{")
		if name = strings.ReplaceAll(name, " ", ""); !slices.Contains(out, name) {
			out = append(out, name)
		}
	}
}

// linkTo: pointers to this type are links.
func (c *checker) linkTo(t types.Type) bool {
	named, ok := types.Unalias(t).(*types.Named)
	if !ok || named.Obj().Pkg() == nil {
		return false
	}
	k := c.p.imported(named.Obj().Pkg().Path())
	if k == nil || k.types[named.Obj().Name()] == nil {
		return false
	}
	return c.p.links(k, k.types[named.Obj().Name()].file, ast.NewIdent(named.Obj().Name()))
}

func isLink(t string) bool { return strings.HasPrefix(t, "link ") }

// holdsLinks: values of this type lead into the lists of linked structs.
func holdsLinks(t string) bool { return strings.Contains(t, "link ") || strings.Contains(t, "linked") }

// plainLinks: what is behind the links that this function is handed or gives holds no list or map, which others could see
// change. The links themselves are only numbers here.
func (c *checker) plainLinks(f *types.Func) bool {
	s := f.Type().(*types.Signature)
	all := append(slices.Collect(s.Params().Variables()), slices.Collect(s.Results().Variables())...)
	if s.Recv() != nil {
		all = append(all, s.Recv())
	}
	for _, v := range all {
		if !holdsLinks(c.blood(v.Type())) {
			continue
		}
		t := types.Unalias(v.Type())
		if p, ok := t.(*types.Pointer); ok {
			t = types.Unalias(p.Elem())
		}
		named, ok := t.(*types.Named)
		if !ok {
			return false
		}
		k := c.p.imported(named.Obj().Pkg().Path())
		if k == nil || k.types[named.Obj().Name()] == nil {
			return false
		}
		c.p.at = k
		kind := c.p.named(k, k.types[named.Obj().Name()], nil)
		if c.linkTo(t) {
			kind = "Option<Box<" + kind + ">>"
		}
		for {
			_, rest, more := strings.Cut(kind, "Option<Box<")
			if !more {
				break
			}
			inside := rest[:until(rest)]
			if strings.Contains(inside, "Vec<") || strings.Contains(inside, "Map<") || strings.Contains(inside, "Set<") || strings.Contains(unlinked(inside), "Option<") {
				return false
			}
			kind = rest[len(inside):]
		}
	}
	return true
}

// inHeap: calling the function takes the lists of linked structs along.
func (c *checker) inHeap(f *types.Func) bool {
	s := f.Type().(*types.Signature)
	if s.Recv() != nil && holdsLinks(c.blood(s.Recv().Type())) {
		return true
	}
	for i := range s.Params().Len() {
		if holdsLinks(c.blood(s.Params().At(i).Type())) {
			return true
		}
	}
	for i := range s.Results().Len() {
		if holdsLinks(c.blood(s.Results().At(i).Type())) {
			return true
		}
	}
	return false
}

// refers: a value of this type leads to memory elsewhere.
func refers(t types.Type) bool {
	if t.String() == "error" {
		return false
	}
	switch t := t.Underlying().(type) {
	case *types.Basic, *types.Signature:
		return false
	case *types.Interface:
		return !isAny(t)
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
		if id, ok := ast.Unparen(e.Fun).(*ast.Ident); ok && id.Name == "new" && m.c.info.Types[id].IsBuiltin() {
			return true
		}
		to, _ := (&leads{c: m.c}).called(e)
		return to != nil && m.c.p.sure(m.c, to)
	}
	return false
}

// firmly finds the pointers that are made from something solid and never set again.
func (m *maker) firmly(d *ast.FuncDecl) {
	again := map[types.Object]bool{}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		if s, ok := n.(*ast.AssignStmt); ok {
			for _, x := range s.Lhs {
				if id, ok := x.(*ast.Ident); ok && m.c.info.Defs[id] == nil {
					again[m.c.info.ObjectOf(id)] = true
				}
			}
		}
		return true
	})
	note := func(id ast.Expr, value ast.Expr) {
		if x, ok := id.(*ast.Ident); ok {
			if o := m.c.info.Defs[x]; o != nil && !again[o] && isPointerType(o.Type()) && m.solid(value) {
				m.firm[o] = true
			}
		}
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			for i := range n.Lhs {
				if len(n.Lhs) == len(n.Rhs) || i == 0 {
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

// pointTo is a pointer to a new value.
func (m *maker) pointTo(n Node, t types.Type) Node {
	if m.c.linkTo(t) {
		name := n.T[strings.Index(n.T, " ")+1:]
		return node("new of", name, "link "+name, n)
	}
	return pointer(n)
}

// value is an expression where something of a known type is wanted, which matters for pointers and nil.
func (m *maker) value(e ast.Expr, t string) Node {
	if m.c.info.Types[e].IsNil() {
		if t == "i64" {
			no("nil where any value can be")
		}
		return node("zero", "", t)
	}
	n := m.one(e)
	if strings.HasPrefix(t, "maybe ") && strings.HasPrefix(n.T, "pointer ") {
		return node("some", "", t, n)
	}
	return n
}

func pointer(n Node) Node {
	n.T = "pointer " + n.T
	return n
}

// deref is what a pointer to `to` points to. A nil one panics.
func (m *maker) deref(n Node, to types.Type) Node {
	if of, ok := strings.CutPrefix(n.T, "link "); ok {
		t := m.c.blood(to)
		if t == "" {
			no("a value of type %s", to)
		}
		return node("deref", of, t, n)
	}
	if of, ok := strings.CutPrefix(n.T, "maybe "); ok {
		return node("there", "", of, n)
	}
	n.T = strings.TrimPrefix(n.T, "pointer ")
	return n
}

// address is &e outside a call: only of something new, as a variable would be known under two names.
func (m *maker) address(e ast.Expr) Node {
	if made, ok := ast.Unparen(e).(*ast.CompositeLit); ok {
		return m.pointTo(m.expr(made), m.typeOf(made))
	}
	no("the address of a variable")
	return Node{}
}

// path follows fields, also through embedded structs, and gives the type it arrives at.
func (m *maker) path(e ast.Expr, index []int) (Node, types.Type) {
	n, t := m.expr(e), m.typeOf(e)
	for _, i := range index {
		if p, ok := types.Unalias(t).(*types.Pointer); ok {
			n, t = m.deref(n, p.Elem()), p.Elem()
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
	case "name", "deref":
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
		if !isPlace(n) && !(n.K == "there" && (isPlace(n.A[0]) || n.A[0].K == "zero")) {
			if m.early != nil && n.K == "zero" { // new(T).Init()
				name := m.fresh("made")
				*m.early = append(*m.early, node("set", "", "", node("new", name, n.T), n))
				return node("lend", "", t, node("name", name, n.T))
			}
			no("a function that changes a value nobody keeps")
		}
		return node("lend", "", t, n)
	}
	if addressed {
		return node("addr", "", t, n)
	}
	return n
}

// calls: there is a function in a struct that is spelled like this.
func (c *checker) calls(of string) bool {
	name := of[strings.LastIndex(of, " ")+1:]
	dot := strings.LastIndex(name, ".")
	for _, k := range c.p.pkgs {
		if dot > 0 && k.module == name[:dot] && k.types[name[dot+1:]] != nil {
			c.p.at = k
			return strings.Contains(c.p.named(k, k.types[name[dot+1:]], nil), "fn(")
		}
	}
	return false
}

// certain takes the nil out of a pointer for a function that would panic with it.
func (m *maker) certain(n Node, d *ast.FuncDecl, at int) Node {
	changes := slices.Contains(m.c.p.changed(d), at)
	of, ok := strings.CutPrefix(n.T, "maybe ")
	how := ""
	if ok && m.c.calls(of) {
		how = "fn"
	}
	if ok && m.c.p.strict(m.c, d, at) {
		return node("there", how, "pointer "+of, n)
	} else if ok && changes && m.split == nil && m.depth < 3 && (isPlace(n) || n.K == "zero") {
		m.split = &split{at, n, ""}
		return node("there", how, "pointer "+of, n)
	} else if ok && m.split == nil && m.depth < 3 && len(m.c.p.changed(d)) == 0 {
		m.split = &split{at, n, m.fresh("known")}
		return node("name", m.split.name, "pointer "+of)
	}
	return n
}

// split is an argument that may be nil, for a function that may not look at what it points to.
type split struct {
	at   int
	n    Node
	name string
}

// either is a call where this argument isn't nil, and what the function does when it is.
func (m *maker) either(s *split, d *ast.FuncDecl, args []Node, made Node) Node {
	f, _ := m.c.info.Defs[d.Name].Type().(*types.Signature)
	vars := []*types.Var{}
	if f.Recv() != nil {
		vars = append(vars, f.Recv())
	}
	vars = append(vars, slices.Collect(f.Params().Variables())...)
	if s.at >= len(vars) || len(vars) != len(inputs(d)) {
		no("a pointer that may be nil, given to a function")
	}
	sub := *m
	sub.first = nil
	sub.decl, sub.depth, sub.void, sub.split = d, m.depth+1, map[types.Object]bool{vars[s.at]: true}, nil
	sub.inners, sub.late, sub.picks, sub.mixed = map[types.Object]*inner{}, nil, nil, map[types.Object]bool{}
	sub.names, sub.firm = maps.Clone(m.names), maps.Clone(m.firm)
	for _, v := range vars {
		delete(sub.names, v)
		sub.firm[v] = isPointerType(v.Type()) && !isLink(m.c.blood(v.Type())) && v != vars[s.at]
	}
	sub.settled(d)
	sub.firmly(d)
	sub.lifted(d)
	lit := &ast.FuncLit{Type: d.Type, Body: d.Body}
	left := slices.Delete(slices.Clone(vars), s.at, s.at+1)
	m.c.info.Types[lit] = types.TypeAndValue{Type: types.NewSignatureType(nil, nil, nil, types.NewTuple(left...), f.Results(), false)}
	g := &inner{name: m.fresh(d.Name.Name + "_nil"), lit: lit}
	g.sets = map[*types.Var]bool{}
	given := slices.Delete(slices.Clone(args), s.at, s.at+1)
	if n := len(given); n > 0 && given[n-1].K == "heap" {
		given = given[:n-1]
	}
	other := sub.callInner(g, given)
	if s.n.K == "zero" {
		return other
	}
	if s.name == "" {
		return node("or nil", "", made.T, made, other)
	}
	return node("either", s.name, made.T, s.n, made, other)
}

// shared is an argument that isn't a pointer. A function may still change the inside of a slice or a map.
func shared(n Node, changes bool) Node {
	if !changes {
		return n
	}
	if n.K == "slice" && isPlace(n.A[0]) && strings.HasPrefix(n.T, "Vec<") {
		return node("lend", "part", n.T, n)
	}
	if !isPlace(n) {
		no("a function that changes a value nobody keeps")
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
	sort := m.c.info.Defs[d.Name].Type().(*types.Signature)
	wanted := []string{}
	if d.Recv != nil {
		wanted = append(wanted, m.c.blood(sort.Recv().Type()))
	}
	for i := range sort.Params().Len() {
		wanted = append(wanted, m.c.blood(sort.Params().At(i).Type()))
	}
	if d.Recv != nil {
		s, ok := ast.Unparen(e.Fun).(*ast.SelectorExpr)
		if ok && isPointer(params[0].kind) && !isLink(wanted[0]) && slices.Contains(changed, 0) {
			m.notOwn(s.X)
		}
		if !ok || m.c.info.Selections[s] == nil || m.c.info.Selections[s].Kind() != types.MethodVal {
			no("a method used as a function")
		}
		index := m.c.info.Selections[s].Index()
		n, t := m.path(s.X, index[:len(index)-1])
		switch {
		case isLink(wanted[0]):
			if !isPointerType(t) {
				no("the address of a variable")
			}
		case isPointer(params[0].kind):
			n = m.certain(n, d, 0)
			n = m.lent(n, !isPointerType(t), slices.Contains(changed, 0))
		case isPointerType(t):
			n = m.deref(n, types.Unalias(t).(*types.Pointer).Elem())
			fallthrough
		default:
			n = shared(n, slices.Contains(changed, 0))
		}
		out = append(out, n)
	}
	for _, x := range e.Args {
		i := len(out)
		if i < len(wanted) && strings.HasPrefix(wanted[i], "fn(") {
			if made, ok := m.handed(x); ok {
				out = append(out, made)
				continue
			}
		}
		if at := i - (len(wanted) - sort.Params().Len()); coded && at >= 0 && at < sort.Params().Len() && rawError(sort.Params().At(at).Type()) {
			out = append(out, m.code(x))
			continue
		}
		if i < len(wanted) && isLink(wanted[i]) {
			out = append(out, m.value(x, wanted[i]))
			continue
		}
		if i < len(wanted) && m.c.info.Types[x].IsNil() && strings.HasPrefix(wanted[i], "Vec<") && !m.c.p.effectsOf(d).nils[i] {
			out = append(out, shared(node("zero", "", wanted[i]), slices.Contains(changed, i))) // it never asks whether that is nil
			continue
		}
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
		out = append(out, m.lent(m.certain(m.expr(x), d, i), false, slices.Contains(changed, i)))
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
			if m.c.info.Types[y].IsNil() && isPointerType(m.typeOf(x)) && m.solid(x) && !isLink(m.c.blood(m.typeOf(x))) {
				return e.Op == token.NEQ, true
			}
			if id := asIdent(ast.Unparen(x)); id != nil && m.c.info.Types[y].IsNil() && m.void[m.c.info.ObjectOf(id)] {
				return e.Op == token.EQL, true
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
	whole := m.typeOf(e)
	if p, ok := types.Unalias(whole).(*types.Pointer); ok {
		whole = p.Elem()
	}
	of := whole.Underlying().(*types.Struct)
	parts, given := []Node{}, map[string]bool{}
	add := func(f *types.Var, value ast.Expr) {
		t := m.c.blood(f.Type())
		if t == "" {
			no("the field %s", f.Name())
		}
		given[f.Name()] = true
		if value == nil || m.c.info.Types[value].IsNil() {
			if isAny(f.Type()) {
				no("nil where any value can be")
			}
			parts = append(parts, node("part", f.Name(), t, node("zero", "", t)))
			return
		}
		parts = append(parts, node("part", f.Name(), t, m.filled(f, nil, value, m.value(value, t))))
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
