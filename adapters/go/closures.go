// Functions as values. One that is written inside another becomes a function next to it, which gets what it uses from
// around it as further arguments; Blood's own closures only pass values on to those.
package main

import (
	"go/ast"
	"go/token"
	"go/types"
	"maps"
	"slices"
	"strings"
)

// inner is a function written inside another. The ones it sets of what it `uses` are in `sets`.
type inner struct {
	name string
	lit  *ast.FuncLit
	uses []*types.Var
	sets map[*types.Var]bool
	node *Node
	busy bool
	// It calls other functions written inside, or itself; it may give what it uses another value as a whole.
	calls, resets bool
	// For a comparison of elements, which has them as its arguments.
	given []Node
	picks *picks
}

// variable is the name that an expression sets, or a part of what it stands for.
func (m *maker) variable(e ast.Expr) *types.Var {
	l := &leads{c: m.c}
	o, _ := l.root(e)
	v, _ := o.(*types.Var)
	return v
}

// lifted finds the functions written inside this one that are kept in a variable and never replaced.
func (m *maker) lifted(d *ast.FuncDecl) {
	sets := map[types.Object]int{}
	keep := func(to ast.Expr, value ast.Expr) {
		id, ok := to.(*ast.Ident)
		if !ok {
			return
		}
		o := m.c.info.ObjectOf(id)
		sets[o]++
		if lit, ok := ast.Unparen(value).(*ast.FuncLit); ok && o != nil {
			m.inners[o] = &inner{name: id.Name, lit: lit}
		}
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			for i := range n.Lhs {
				if len(n.Lhs) == len(n.Rhs) {
					keep(n.Lhs[i], n.Rhs[i])
				}
			}
		case *ast.ValueSpec:
			for i := range n.Values {
				if len(n.Values) == len(n.Names) {
					keep(n.Names[i], n.Values[i])
				}
			}
		}
		return true
	})
	for o := range m.inners {
		if sets[o] != 1 {
			delete(m.inners, o)
		}
	}
	for _, f := range m.inners {
		m.around(f)
	}
	for more := true; more; { // what the inner functions it calls use
		more = false
		for _, f := range m.inners {
			ast.Inspect(f.lit.Body, func(n ast.Node) bool {
				id, ok := n.(*ast.Ident)
				if !ok {
					return true
				}
				if g := m.inners[m.c.info.Uses[id]]; g != nil {
					for _, v := range g.uses {
						if f.local(v) {
							continue
						}
						if !slices.Contains(f.uses, v) {
							f.uses, more = append(f.uses, v), true
						}
						if g.sets[v] && !f.sets[v] {
							f.sets[v], more = true, true
						}
					}
				}
				return true
			})
		}
	}
}

func (f *inner) local(v types.Object) bool { return f.lit.Pos() <= v.Pos() && v.Pos() < f.lit.End() }

// around notes what a function uses and sets of what is around it.
func (m *maker) around(f *inner) {
	f.sets = map[*types.Var]bool{}
	set := func(e ast.Expr) {
		if v := m.variable(e); v != nil && !f.local(v) {
			f.sets[v] = true
			if _, inside := ast.Unparen(e).(*ast.IndexExpr); !inside {
				f.resets = true
			}
		}
	}
	ast.Inspect(f.lit.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.Ident:
			v, ok := m.c.info.Uses[n].(*types.Var)
			if ok && !v.IsField() && !f.local(v) && m.inners[v] == nil && (v.Pkg() == nil || v.Parent() != v.Pkg().Scope()) && !slices.Contains(f.uses, v) {
				f.uses = append(f.uses, v)
			}
		case *ast.AssignStmt:
			for _, x := range n.Lhs {
				if n.Tok != token.DEFINE || m.c.info.Defs[asIdent(x)] == nil {
					set(x)
				}
			}
		case *ast.IncDecStmt:
			set(n.X)
		case *ast.UnaryExpr:
			if n.Op == token.AND {
				set(n.X)
			}
		case *ast.CallExpr:
			if id, ok := ast.Unparen(n.Fun).(*ast.Ident); ok && m.c.info.Types[n.Fun].IsBuiltin() {
				if len(n.Args) > 0 && (id.Name == "copy" || id.Name == "delete" || id.Name == "clear") {
					set(n.Args[0])
				}
				return true
			}
			if id := asIdent(ast.Unparen(n.Fun)); id != nil && m.inners[m.c.info.Uses[id]] != nil && m.inners[m.c.info.Uses[id]] != f {
				f.calls, f.resets = true, true
			}
			l := &leads{c: m.c}
			if d, args := l.called(n); d != nil {
				for _, i := range m.c.p.changed(d) {
					if i < len(args) {
						set(args[i])
					}
				}
				return true
			}
			if s, ok := n.Fun.(*ast.SelectorExpr); ok {
				if g, ok := m.c.info.Uses[s.Sel].(*types.Func); ok {
					if _, little := byteOrder(g); little != "" && len(n.Args) == 2 {
						set(n.Args[0])
					} else if g.Type().(*types.Signature).Recv() != nil {
						set(s.X) // a strings.Builder
					} else if path := g.Pkg().Path(); len(n.Args) > 0 && (path == "sort" || path == "slices") {
						set(n.Args[0])
					}
				}
			}
		}
		return true
	})
}

// handed is a function value for a function of the project: one that only gives a value, or one of the library.
func (m *maker) handed(e ast.Expr) (Node, bool) {
	e = ast.Unparen(e)
	s, ok := m.typeOf(e).Underlying().(*types.Signature)
	if !ok {
		return Node{}, false
	}
	names, given := []string{}, []Node{}
	for v := range s.Params().Variables() {
		names = append(names, m.fresh("x"))
		given = append(given, node("name", names[len(names)-1], m.c.blood(v.Type())))
	}
	made := Node{}
	if lit, ok := e.(*ast.FuncLit); ok {
		back := (*ast.ReturnStmt)(nil)
		if len(lit.Body.List) == 1 {
			back, _ = lit.Body.List[0].(*ast.ReturnStmt)
		}
		if back == nil || len(back.Results) != 1 {
			return Node{}, false
		}
		if (&inner{lit: lit}).holds(m) { // a fn(T) -> R of Blood can't
			no("a function value that uses what is around it")
		}
		for i, v := 0, 0; i < len(lit.Type.Params.List); i++ {
			for _, id := range lit.Type.Params.List[i].Names {
				if o := m.c.info.Defs[id]; o != nil {
					m.names[o] = names[v]
				}
				v++
			}
		}
		early := m.early
		m.early = nil
		made = m.one(back.Results[0])
		m.early = early
	} else if g, ok := m.c.info.Uses[named(e)].(*types.Func); ok && g.Type().(*types.Signature).Recv() == nil && m.c.bodies[g] == nil {
		made = m.passed(e, given...)
	} else {
		return Node{}, false
	}
	if works(made) {
		no("a function value")
	}
	return node("closure", strings.Join(names, " "), made.T, made), true
}

// possible does something that may turn out to have no translation.
func (m *maker) possible(do func()) (ok bool) {
	count := len(*m.lifts)
	defer func() {
		if why := recover(); why != nil {
			if _, is := why.(untranslatable); !is {
				panic(why)
			}
			*m.lifts = (*m.lifts)[:count]
			ok = false
		}
	}()
	do()
	return true
}

// carried is a call of a copy of the function that has the functions in it that it is handed, when those use what is around them
// or are the project's own: sort.Search(n, func(i int) bool { return xs[i] >= x }).
func (m *maker) carried(d *ast.FuncDecl, e *ast.CallExpr) (Node, bool) {
	f := m.c.info.Defs[d.Name].Type().(*types.Signature)
	if d.Recv != nil || m.depth >= 3 || f.Variadic() || f.Params().Len() != len(e.Args) || len(m.c.p.changed(d)) > 0 || f.Results().Len() == 0 || failing(m.function(e)) {
		return Node{}, false
	}
	inside := map[int]*inner{}
	for i, x := range e.Args {
		x = ast.Unparen(x)
		if _, ok := m.typeOf(x).Underlying().(*types.Signature); !ok {
			continue
		}
		plain := false
		if m.possible(func() { _, plain = m.handed(x) }) && plain {
			continue
		}
		if id := asIdent(x); id != nil && m.inners[m.c.info.ObjectOf(id)] != nil {
			inside[i] = m.inners[m.c.info.ObjectOf(id)]
		} else if lit, ok := x.(*ast.FuncLit); ok {
			inside[i] = &inner{name: m.fresh("part"), lit: lit}
			m.around(inside[i])
		} else if id := named(x); id != nil {
			g, ok := m.c.info.Uses[id].(*types.Func)
			if !ok || m.c.bodies[g] == nil || m.c.bodies[g].Recv != nil || failing(g) || len(m.c.p.changed(m.c.bodies[g])) > 0 {
				continue
			}
			lit := &ast.FuncLit{Type: m.c.bodies[g].Type, Body: m.c.bodies[g].Body}
			m.c.info.Types[lit] = types.TypeAndValue{Type: g.Type()}
			inside[i] = &inner{name: m.fresh(g.Name()), lit: lit, sets: map[*types.Var]bool{}}
		}
		if inside[i] != nil && len(inside[i].sets) > 0 {
			return Node{}, false
		}
	}
	if len(inside) == 0 {
		return Node{}, false
	}
	made := Node{}
	return made, m.possible(func() {
		sub := *m
		sub.first, sub.early = nil, nil
		sub.decl, sub.depth, sub.void, sub.split = d, m.depth+1, map[types.Object]bool{}, nil
		sub.late, sub.picks, sub.mixed, sub.bytes = nil, nil, map[types.Object]bool{}, nil
		sub.inners = map[types.Object]*inner{}
		sub.names, sub.firm = maps.Clone(m.names), maps.Clone(m.firm)
		vars, given, uses, called := []*types.Var{}, []Node{}, []*types.Var{}, map[types.Object]*inner{}
		for i := range f.Params().Len() {
			v := f.Params().At(i)
			delete(sub.names, v)
			if inside[i] != nil {
				called[v] = inside[i]
				for _, x := range inside[i].uses {
					if !slices.Contains(uses, x) {
						uses = append(uses, x)
					}
				}
				continue
			}
			if isPointerType(v.Type()) {
				no("a function value beside a pointer")
			}
			vars, given = append(vars, v), append(given, m.one(e.Args[i]))
		}
		sub.settled(d)
		sub.firmly(d)
		sub.lifted(d)
		for v, g := range called {
			sub.inners[v] = g
		}
		lit := &ast.FuncLit{Type: d.Type, Body: d.Body}
		m.c.info.Types[lit] = types.TypeAndValue{Type: types.NewSignatureType(nil, nil, nil, types.NewTuple(vars...), f.Results(), false)}
		made = sub.callInner(&inner{name: m.fresh(d.Name.Name + "_with"), lit: lit, sets: map[*types.Var]bool{}, uses: uses}, given)
	})
}

// named is the name at the end of a.b.c, or nil.
func named(e ast.Expr) *ast.Ident {
	if s, ok := e.(*ast.SelectorExpr); ok {
		return s.Sel
	}
	return asIdent(e)
}

// works: this calls a function of the project, which may fail, or changes something.
func works(n Node) bool {
	return strings.HasPrefix(n.K, "own") || changing(n) || slices.ContainsFunc(n.A, works)
}

// holds: it uses a variable of the function around it.
func (f *inner) holds(m *maker) bool {
	m.around(f)
	return len(f.uses) > 0 || len(f.sets) > 0
}

func asIdent(e ast.Expr) *ast.Ident {
	id, _ := e.(*ast.Ident)
	return id
}

// callInner is a call of one of them.
func (m *maker) callInner(f *inner, given []Node) Node {
	m.lift(f)
	made := node("own", "inner:"+f.name, m.c.together(m.typeOf(f.lit).(*types.Signature).Results()), given...)
	for _, v := range f.uses {
		k := m.c.blood(v.Type())
		if of, ok := strings.CutPrefix(k, "maybe "); ok && m.firm[v] {
			k = "pointer " + of
		}
		x := node("name", m.name(v), k)
		if f.sets[v] && !isLink(k) {
			x = node("lend", "", k, x)
		}
		made.A = append(made.A, x)
	}
	// The same is told of its arguments as for other functions.
	seeds := []types.Object{}
	if f.given == nil {
		s := m.typeOf(f.lit).(*types.Signature)
		for i := range s.Params().Len() {
			seeds = append(seeds, s.Params().At(i))
		}
	} else {
		seeds = append(seeds, nil, nil)
	}
	for _, v := range f.uses {
		seeds = append(seeds, v)
	}
	p := m.c.p
	l := p.leadsFrom(m.c, f.lit.Body, seeds, p.gives)
	gives, kept := l.returned(f.lit.Type.Results, f.lit.Body).all(), l.kept(seeds)
	for i := range made.A {
		if i > 62 || gives&(1<<i) != 0 || f.calls {
			made.S += " " + itoa(i) + " "
		}
		if i < 63 && kept&(1<<i) == 0 && !f.calls {
			made.S += "-" + itoa(i) + "-"
		}
	}
	if !f.resets {
		made.S += "inplace"
	}
	if f.heap(m) {
		made.A = append(made.A, node("heap", "w", ""))
		made.S += "links"
	}
	return made
}

// heap: it works on linked structs.
func (f *inner) heap(m *maker) bool {
	found := false
	ast.Inspect(f.lit, func(n ast.Node) bool {
		if e, ok := n.(ast.Expr); ok && !found {
			if tv, ok := m.c.info.Types[e]; ok && tv.Type != nil && tv.Value == nil && !tv.IsType() {
				if _, several := tv.Type.(*types.Tuple); !several {
					found = holdsLinks(m.c.blood(tv.Type))
				}
			} else if id, ok := e.(*ast.Ident); ok {
				if v, ok := m.c.info.ObjectOf(id).(*types.Var); ok {
					found = holdsLinks(m.c.blood(v.Type()))
				}
			}
		}
		return !found
	})
	return found
}

// lift translates it, once.
func (m *maker) lift(f *inner) {
	if f.node != nil || f.busy {
		return
	}
	f.busy = true
	sub := *m
	sub.outer = false
	sub.results, sub.fails, sub.breaks, sub.nonnil = nil, false, []string{""}, map[types.Object]bool{}
	s := m.typeOf(f.lit).(*types.Signature)
	params, sets := []Node{}, []Node{}
	param := func(v *types.Var, name string) {
		k := m.c.blood(v.Type())
		if of, ok := strings.CutPrefix(k, "maybe "); ok && m.firm[v] {
			k = "pointer " + of
		}
		if k == "" || k == "error" {
			no("a function inside with something of type %s", v.Type())
		}
		if m.bytes[v] {
			k = list
		}
		params = append(params, node("param", name, k))
	}
	params = append(params, f.given...)
	sub.picks = f.picks
	for i := range s.Params().Len() {
		if f.given != nil {
			break
		}
		v := s.Params().At(i)
		name := v.Name()
		if name == "" || name == "_" {
			name = m.fresh("unused")
		} else {
			name = m.name(v)
		}
		param(v, name)
	}
	if s.Variadic() {
		no("a function inside with any number of arguments")
	}
	for _, v := range f.uses {
		param(v, m.name(v))
		if f.sets[v] {
			sets = append(sets, node("name", m.name(v), params[len(params)-1].T))
		}
	}
	gives := m.c.together(s.Results())
	if gives == "" {
		no("a function inside whose result has no known type")
	}
	sub.first, sub.names = &[]Node{}, maps.Clone(m.names)
	for v := range m.c.p.steady(m.c) { // it has its own tables
		delete(sub.names, v)
	}
	body := sub.whole(s, f.lit.Body)
	body.A = append(*sub.first, body.A...)
	heap := ""
	if f.heap(m) {
		heap = "heap"
	}
	made := node("inner", f.name, gives, node("list", "", "", params...), node("list", "", "", sets...), body)
	made.S = heap
	f.node = &made
	*m.lifts = append(*m.lifts, made)
}

// function value for the library: something that calls it with these arguments.
func (m *maker) passed(e ast.Expr, given ...Node) Node {
	e = ast.Unparen(e)
	if lit, ok := e.(*ast.FuncLit); ok {
		f := &inner{name: m.fresh("part"), lit: lit}
		m.around(f)
		if len(f.sets) > 0 {
			no("a function that changes what is around it, handed over")
		}
		return m.callInner(f, given)
	}
	if id, ok := e.(*ast.Ident); ok {
		if f := m.inners[m.c.info.ObjectOf(id)]; f != nil {
			if len(f.sets) > 0 {
				no("a function that changes what is around it, handed over")
			}
			return m.callInner(f, given)
		}
	}
	id := asIdent(e)
	if s, ok := e.(*ast.SelectorExpr); ok {
		id = s.Sel
	}
	if id == nil {
		no("a function value")
	}
	g, ok := m.c.info.Uses[id].(*types.Func)
	if !ok || g.Type().(*types.Signature).Recv() != nil {
		no("a function value")
	}
	t := m.c.together(g.Type().(*types.Signature).Results())
	if d := m.c.bodies[g]; d != nil {
		if len(m.c.p.changed(d)) > 0 || m.c.inHeap(g) || failing(g) || t == "" || t == "()" {
			no("a function value")
		}
		made := node("own", m.c.moduleOf(g)+"."+called(d), t, given...)
		for i := range given {
			made.S += " " + itoa(i) + " "
		}
		return made
	}
	if t == "" || t == "()" {
		no("a function value")
	}
	return m.library(g, t, given)
}
