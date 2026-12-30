// What a function changes for its caller: which inputs each of its variables may lead into, and what is set through them.
package main

import (
	"go/ast"
	"go/token"
	"go/types"
	"slices"
	"strings"
)

// reach is a set of inputs, one bit for each, and the last for whatever is behind a link of a list or tree.
type reach uint64

const behind reach = 1 << 63

// lead is where a value goes: `is` are the inputs that it may be, or be a part of, and `has` those that something in it may
// be. Setting a field of p changes what p is, and setting an element of p.xs also what p has.
type lead struct{ is, has reach }

func (a lead) or(b lead) lead { return lead{a.is | b.is, a.has | b.has} }
func (a lead) all() reach     { return a.is | a.has }

// leads finds this for every variable of a function. `gives` tells the same for what the project's functions give back,
// as far as that is known. It may find too many, and never minds the order.
type leads struct {
	c     *checker
	to    map[types.Object]lead
	gives map[*ast.FuncDecl]lead
	// What a function keeps in one of its inputs, or behind a link: those of the others.
	keeps map[*ast.FuncDecl]reach
	// What was put into something behind a link.
	behind reach
}

func (p *project) leadsOf(c *checker, d *ast.FuncDecl, gives map[*ast.FuncDecl]lead) *leads {
	return p.leadsFrom(c, d.Body, c.given(d), gives)
}

// given are the names of what a function takes, or nil for one without a name.
func (c *checker) given(d *ast.FuncDecl) []types.Object {
	out, all := []types.Object{}, []*ast.Field{}
	if d.Recv != nil {
		all = append(all, d.Recv.List[0])
	}
	for _, field := range append(all, d.Type.Params.List...) {
		for _, n := range field.Names {
			out = append(out, c.info.Defs[n])
		}
		if len(field.Names) == 0 {
			out = append(out, nil)
		}
	}
	return out
}

// leadsFrom is the same for a body and any variables that it is given.
func (p *project) leadsFrom(c *checker, body *ast.BlockStmt, given []types.Object, gives map[*ast.FuncDecl]lead) *leads {
	l := &leads{c, map[types.Object]lead{}, gives, p.keeps, 0}
	for i, o := range given {
		if o != nil && i < 63 {
			l.to[o] = lead{is: 1 << i}
		}
	}
	for more := true; more; {
		more = false
		add := func(e ast.Expr, r lead) {
			o, deep := l.root(e)
			if o == nil || o.Type() == nil || !refers(o.Type()) {
				return
			}
			if l.crosses(e) {
				l.behind |= r.all()
			}
			if _, whole := ast.Unparen(e).(*ast.Ident); !whole {
				r = lead{has: r.all()}
				if deep == 0 {
					r.is = r.has // in the variable itself
				}
			}
			if now := l.to[o].or(r); now != l.to[o] {
				l.to[o], more = now, true
			}
		}
		ast.Inspect(body, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.AssignStmt:
				for i, x := range n.Lhs {
					add(x, l.of(n.Rhs[min(i, len(n.Rhs)-1)]))
				}
			case *ast.ValueSpec:
				for i, x := range n.Names {
					if len(n.Values) > 0 {
						add(x, l.of(n.Values[min(i, len(n.Values)-1)]))
					}
				}
			case *ast.CallExpr:
				if to, args := l.called(n); to != nil && l.keeps[to] != 0 {
					kept := reach(0)
					for i, x := range args {
						if i < 63 && l.keeps[to]&(1<<i) != 0 {
							kept |= l.of(x).all()
						}
					}
					l.behind |= kept
					for _, x := range args {
						if u, ok := ast.Unparen(x).(*ast.UnaryExpr); ok {
							x = u.X
						}
						if o, _ := l.root(x); o != nil && o.Type() != nil && refers(o.Type()) && kept&^l.to[o].has != 0 {
							l.to[o] = l.to[o].or(lead{has: kept})
							more = true
						}
					}
				}
			case *ast.RangeStmt:
				if n.Value != nil {
					r := l.of(n.X).all()
					add(n.Value, lead{r, r})
				}
			}
			return true
		})
	}
	return l
}

// root is the variable that a place belongs to, and how many times the way there leaves that variable's own memory.
func (l *leads) root(e ast.Expr) (types.Object, int) {
	outside := 0
	pointer := func(x ast.Expr) bool {
		t := l.c.info.TypeOf(x)
		return t == nil || isPointerType(t)
	}
	for {
		switch t := e.(type) {
		case *ast.ParenExpr:
			e = t.X
		case *ast.StarExpr:
			e, outside = t.X, outside+1
		case *ast.SelectorExpr:
			if pointer(t.X) {
				outside++
			}
			e = t.X
		case *ast.SliceExpr:
			e = t.X
		case *ast.IndexExpr:
			if of := l.c.info.TypeOf(t.X); of == nil {
				outside++
			} else if _, ok := of.Underlying().(*types.Array); !ok {
				outside++
			}
			e = t.X
		case *ast.Ident:
			return l.c.info.ObjectOf(t), outside
		default:
			return nil, 0
		}
	}
}

// of is what the value of an expression may lead into.
func (l *leads) of(e ast.Expr) lead {
	if t := l.c.info.TypeOf(e); t != nil {
		if _, several := t.(*types.Tuple); !several && !refers(t) {
			return lead{}
		}
	}
	all := func(es []ast.Expr) (out reach) {
		for _, x := range es {
			out |= l.of(x).all()
		}
		return out
	}
	switch e := e.(type) {
	case *ast.Ident:
		return l.to[l.c.info.ObjectOf(e)]
	case *ast.ParenExpr:
		return l.of(e.X)
	case *ast.SelectorExpr, *ast.IndexExpr, *ast.SliceExpr, *ast.StarExpr:
		return l.anywhere(e)
	case *ast.UnaryExpr:
		if made, ok := ast.Unparen(e.X).(*ast.CompositeLit); ok {
			return lead{has: all(made.Elts)}
		}
		if e.Op != token.AND { // what comes out of a channel
			return l.anywhere(e.X)
		}
		return l.anywhere(e)
	case *ast.KeyValueExpr:
		return l.of(e.Value)
	case *ast.CompositeLit:
		if t := l.c.info.TypeOf(e); t != nil {
			if _, ok := t.Underlying().(*types.Struct); !ok {
				return lead{has: all(e.Elts)}
			}
		}
		return lead{all(e.Elts), all(e.Elts)}
	case *ast.CallExpr:
		if l.c.info.Types[e.Fun].IsType() {
			return l.of(e.Args[0])
		}
		if id, ok := ast.Unparen(e.Fun).(*ast.Ident); ok && l.c.info.Types[e.Fun].IsBuiltin() {
			if id.Name != "append" {
				return lead{}
			}
			out := l.of(e.Args[0])
			t := l.c.info.TypeOf(e)
			if t == nil {
				return lead{all(e.Args), all(e.Args)}
			}
			of, ok := t.Underlying().(*types.Slice)
			if !ok || refers(of.Elem()) {
				out.has |= all(e.Args[1:])
			}
			return out
		}
		d, args := l.called(e)
		if d == nil {
			if s, ok := e.Fun.(*ast.SelectorExpr); ok && len(e.Args) > 0 {
				if f, ok := l.c.info.Uses[s.Sel].(*types.Func); ok && f.Pkg() != nil && f.Pkg().Path() == "slices" && !strings.Contains("Clone Concat Repeat Sorted Collect", f.Name()) {
					return l.of(e.Args[0]) // slices.Insert and the like
				}
			}
			return lead{}
		}
		known := l.gives[d]
		out := lead{known.is & behind, known.has & behind}
		for i, x := range args {
			if i < 63 && known.is&(1<<i) != 0 {
				out = out.or(l.anywhere(x))
			}
			if i < 63 && known.has&(1<<i) != 0 {
				out.has |= l.anywhere(x).all()
			}
		}
		return out
	}
	return lead{}
}

// anywhere is `of` for a part of something, or its address.
func (l *leads) anywhere(e ast.Expr) lead {
	if u, ok := ast.Unparen(e).(*ast.UnaryExpr); ok && u.Op == token.AND {
		// Something new, or a place that is known under another name now.
		if o, _ := l.root(u.X); o != nil {
			return l.to[o].or(l.links(u.X))
		}
		if _, ok := ast.Unparen(u.X).(*ast.CompositeLit); !ok {
			return l.anywhere(u.X)
		}
		return l.of(u)
	}
	if id, ok := ast.Unparen(e).(*ast.Ident); ok {
		return l.to[l.c.info.ObjectOf(id)]
	}
	r := l.links(e)
	if o, _ := l.root(e); o != nil {
		r.is |= l.to[o].all()
		return lead{r.is, r.is}
	}
	for { // a part of what a call gives, say
		switch t := e.(type) {
		case *ast.ParenExpr:
			e = t.X
		case *ast.StarExpr:
			e = t.X
		case *ast.SelectorExpr:
			e = t.X
		case *ast.SliceExpr:
			e = t.X
		case *ast.IndexExpr:
			e = t.X
		default:
			r.is |= l.of(e).all()
			return lead{r.is, r.is}
		}
	}
}

// structs are those whose memory a place is in, up to the pointer that leads there. "any" when it is in something else.
func (l *leads) structs(e ast.Expr, other bool) []string {
	out := []string{}
	for !other {
		s, ok := ast.Unparen(e).(*ast.SelectorExpr)
		if !ok {
			break
		}
		t := l.c.info.TypeOf(s.X)
		if t == nil {
			return []string{"any"}
		}
		p, pointer := types.Unalias(t).(*types.Pointer)
		if pointer {
			t = p.Elem()
		}
		named, ok := types.Unalias(t).(*types.Named)
		if !ok || l.c.record(named) == "" {
			return []string{"any"}
		}
		of := l.c.record(named)
		out = append(out, of[strings.LastIndex(of, " ")+1:])
		if pointer {
			return out
		}
		e = s.X
	}
	return []string{"any"}
}

func (l *leads) links(e ast.Expr) lead {
	if l.crosses(e) {
		return lead{behind, behind}
	}
	return lead{}
}

// crosses: the way to this place follows a link.
func (l *leads) crosses(e ast.Expr) bool {
	link := func(x ast.Expr) bool {
		t := l.c.info.TypeOf(x)
		if t == nil {
			return false
		}
		p, ok := types.Unalias(t).(*types.Pointer)
		return ok && l.c.linkTo(p.Elem())
	}
	switch t := e.(type) {
	case *ast.ParenExpr:
		return l.crosses(t.X)
	case *ast.StarExpr:
		return link(t.X) || l.crosses(t.X)
	case *ast.SelectorExpr:
		return link(t.X) || l.crosses(t.X)
	case *ast.SliceExpr:
		return l.crosses(t.X)
	case *ast.IndexExpr:
		return l.crosses(t.X)
	}
	return false
}

// called is the project's function that a call goes to, with all it is given, the receiver first.
func (l *leads) called(e *ast.CallExpr) (*ast.FuncDecl, []ast.Expr) {
	fun := ast.Unparen(e.Fun)
	id, ok := fun.(*ast.Ident)
	s, selected := fun.(*ast.SelectorExpr)
	if selected {
		id, ok = s.Sel, true
	}
	if !ok {
		return nil, nil
	}
	g, ok := l.c.info.Uses[id].(*types.Func)
	if !ok || l.c.bodies[g.Origin()] == nil {
		return nil, nil
	}
	d, args := l.c.bodies[g.Origin()], e.Args
	if d.Recv != nil && selected {
		args = append([]ast.Expr{s.X}, args...)
	}
	return d, args
}

// handsOn notes the inputs that a call hands on, so that it can be told whether the function there changes them.
func (l *leads) handsOn(e *ast.CallExpr, note func(handed)) {
	d, args := l.called(e)
	if d == nil {
		return
	}
	params := inputs(d)
	for i, x := range args {
		at := min(i, len(params)-1)
		if at < 0 {
			return
		}
		r := l.of(x).all()
		// The address of a variable of its own is nobody else's.
		inner, addressed := ast.Unparen(x).(*ast.UnaryExpr)
		if addressed = addressed && inner.Op == token.AND; addressed {
			x = inner.X
		}
		if t := l.c.info.TypeOf(x); isPointer(params[at].kind) && (addressed || t != nil && !isPointerType(t)) {
			r = 0
			if o, outside := l.root(x); o != nil && outside > 0 {
				r = l.to[o].all()
			}
		}
		for j := range 63 {
			if r&(1<<j) != 0 {
				note(handed{from: j, to: d, as: at, x: x})
			}
		}
	}
}

// kept are the inputs that end up in another one, or in anything that is made here and linked.
func (l *leads) kept(given []types.Object) (out reach) {
	for i, o := range given {
		if o != nil && i < 63 {
			out |= l.to[o].has &^ (1 << i)
		}
	}
	for o, r := range l.to {
		if o != nil && o.Type() != nil && holdsLinks(l.c.blood(o.Type())) {
			has := r.has
			if i := slices.Index(given, o); i >= 0 && i < 63 && !isLink(l.c.blood(o.Type())) {
				has &^= 1 << i &^ l.behind // a part of it kept in itself
			}
			out |= has
		}
	}
	return out &^ behind
}

// returned is what the results of a function may lead into.
func (l *leads) returned(results *ast.FieldList, body *ast.BlockStmt) (out lead) {
	if results != nil {
		for _, field := range results.List {
			for _, n := range field.Names {
				out = out.or(l.to[l.c.info.Defs[n]])
			}
		}
	}
	ast.Inspect(body, func(n ast.Node) bool {
		if _, ok := n.(*ast.FuncLit); ok {
			return false
		}
		if r, ok := n.(*ast.ReturnStmt); ok {
			for _, x := range r.Results {
				out = out.or(l.of(x))
			}
		}
		return true
	})
	return out
}

// sure: the first result, a pointer, is never nil, unless there is an error beside it.
func (p *project) sure(c *checker, d *ast.FuncDecl) bool {
	if known, ok := p.sures[d]; ok {
		return known
	}
	p.sures[d] = false // for recursion
	solid := map[types.Object]bool{}
	var firm func(e ast.Expr) bool
	firm = func(e ast.Expr) bool {
		switch e := ast.Unparen(e).(type) {
		case *ast.UnaryExpr:
			return e.Op == token.AND
		case *ast.Ident:
			return solid[c.info.ObjectOf(e)]
		case *ast.CallExpr:
			if id, ok := ast.Unparen(e.Fun).(*ast.Ident); ok && id.Name == "new" && c.info.Types[e.Fun].IsBuiltin() {
				return true
			}
			to, _ := (&leads{c: c}).called(e)
			return to != nil && !isResultError(to) && p.sure(c, to)
		}
		return false
	}
	// A variable that is only ever set to such a pointer, and an input: those are never nil, but in a list or a tree.
	bad := map[types.Object]bool{}
	for i, o := range c.given(d) {
		if o != nil && isPointer(inputs(d)[i].kind) && isPointerType(o.Type()) && !c.linkTo(types.Unalias(o.Type()).(*types.Pointer).Elem()) {
			solid[o] = true
		}
	}
	for range 3 {
		ast.Inspect(d.Body, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.AssignStmt:
				for i, x := range n.Lhs {
					id, ok := x.(*ast.Ident)
					if !ok {
						continue
					}
					if o := c.info.ObjectOf(id); len(n.Lhs) == len(n.Rhs) && firm(n.Rhs[i]) && !bad[o] {
						solid[o] = true
					} else {
						bad[o] = true
						delete(solid, o)
					}
				}
			case *ast.ValueSpec:
				for i, id := range n.Names {
					if o := c.info.Defs[id]; len(n.Names) == len(n.Values) && firm(n.Values[i]) && !bad[o] {
						solid[o] = true
					} else {
						bad[o] = true
						delete(solid, o)
					}
				}
			}
			return true
		})
	}
	ok, any := true, false
	ast.Inspect(d.Body, func(n ast.Node) bool {
		if _, inner := n.(*ast.FuncLit); inner {
			return false
		}
		if r, is := n.(*ast.ReturnStmt); is {
			any = true
			if len(r.Results) == 0 || !firm(r.Results[0]) && !(isResultError(d) && len(r.Results) > 1 && !c.info.Types[r.Results[len(r.Results)-1]].IsNil()) {
				ok = false
			}
		}
		return true
	})
	p.sures[d] = ok && any
	return ok && any
}

// strict: when this input is nil the function always panics, and before it does anything else that shows.
func (p *project) strict(c *checker, d *ast.FuncDecl, at int) bool {
	key := [2]any{d, at}
	if known, ok := p.stricts[key]; ok {
		return known
	}
	p.stricts[key] = false // for recursion
	o := c.given(d)[at]
	if o == nil {
		return false
	}
	is := func(e ast.Expr) bool { id, ok := ast.Unparen(e).(*ast.Ident); return ok && c.info.ObjectOf(id) == o }
	found := false
	var visit func(n ast.Node) bool
	visit = func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.FuncLit:
			return false
		case *ast.BinaryExpr:
			if n.Op == token.LAND || n.Op == token.LOR {
				ast.Inspect(n.X, visit) // the other half may not be looked at
				return false
			}
		case *ast.StarExpr:
			found = found || is(n.X)
		case *ast.SelectorExpr:
			s := c.info.Selections[n]
			if s == nil || !is(n.X) {
				return true
			}
			g, ok := s.Obj().(*types.Func)
			if !ok {
				found = true
			} else if r := g.Type().(*types.Signature).Recv(); r != nil && !isPointerType(r.Type()) {
				found = true
			}
		case *ast.CallExpr:
			if to, args := (&leads{c: c}).called(n); to != nil {
				for i, x := range args {
					if i < len(inputs(to)) && is(x) && isPointer(inputs(to)[i].kind) {
						found = found || p.strict(c, to, i)
					}
				}
			}
		}
		return true
	}
	first := func(all ...ast.Node) {
		for _, n := range all {
			if n != nil {
				ast.Inspect(n, visit)
			}
		}
	}
	expr := func(e ast.Expr) ast.Node {
		if e == nil {
			return nil
		}
		return e
	}
	stmt := func(s ast.Stmt) ast.Node {
		if s == nil {
			return nil
		}
		return s
	}
	for _, s := range d.Body.List {
		switch s := s.(type) {
		case *ast.IfStmt:
			first(stmt(s.Init), expr(s.Cond))
		case *ast.ForStmt:
			first(stmt(s.Init), expr(s.Cond))
		case *ast.SwitchStmt:
			first(stmt(s.Init), expr(s.Tag))
		case *ast.RangeStmt:
			first(s.X)
		case *ast.AssignStmt, *ast.ExprStmt, *ast.ReturnStmt, *ast.DeclStmt, *ast.IncDecStmt:
			first(s)
		default:
			return false
		}
		if found {
			break
		}
		leaves := false
		ast.Inspect(s, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.ReturnStmt, *ast.BranchStmt:
				leaves = true
			case *ast.AssignStmt:
				for _, x := range n.Lhs {
					leaves = leaves || is(x) // another value from here on
				}
			}
			return !leaves
		})
		if leaves {
			break
		}
	}
	p.stricts[key] = found
	return found
}

// echo is the input that the function gives back as it is, a slice whose inside it changed, or -1.
func (p *project) echo(c *checker, d *ast.FuncDecl) int {
	if known, ok := p.echoes[d]; ok {
		return known
	}
	p.echoes[d] = -1 // for recursion
	given, found, ok := c.given(d), -1, true
	at := func(e ast.Expr) int {
		if id, is := ast.Unparen(e).(*ast.Ident); is {
			for i, o := range given {
				if o != nil && c.info.ObjectOf(id) == o {
					return i
				}
			}
		}
		return -1
	}
	check := func() {
		ast.Inspect(d.Body, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.FuncLit:
				ok = false
			case *ast.ReturnStmt:
				if len(n.Results) != 1 || at(n.Results[0]) < 0 || found >= 0 && at(n.Results[0]) != found {
					ok = false
					return true
				}
				found = at(n.Results[0])
				ok = ok && refers(c.info.TypeOf(n.Results[0])) // a number that is set again is another one
			case *ast.AssignStmt:
				for i, x := range n.Lhs {
					if at(x) >= 0 && !(len(n.Lhs) == len(n.Rhs) && p.echoed(c, x, n.Rhs[i])) {
						ok = ok && refers(c.info.TypeOf(x)) == false
					}
				}
			}
			return true
		})
	}
	check()
	if ok && found >= 0 {
		// Once more, now that a call of itself is known to do the same.
		p.echoes[d] = found
		return found
	}
	// It may only set its input to what it gives back itself.
	p.echoes[d], ok = found, true
	if check(); !ok || found < 0 {
		p.echoes[d] = -1
	}
	return p.echoes[d]
}

// echoed: `xs = f(xs)`, where f gives back what it was given.
func (p *project) echoed(c *checker, x ast.Expr, value ast.Expr) bool {
	call, ok := ast.Unparen(value).(*ast.CallExpr)
	if !ok {
		return false
	}
	to, args := (&leads{c: c}).called(call)
	if to == nil || isResultError(to) {
		return false
	}
	i := p.echo(c, to)
	id, is := ast.Unparen(x).(*ast.Ident)
	if i < 0 || i >= len(args) || !is {
		return false
	}
	other, is := ast.Unparen(args[i]).(*ast.Ident)
	return is && c.info.ObjectOf(other) != nil && c.info.ObjectOf(other) == c.info.ObjectOf(id)
}

func isResultError(d *ast.FuncDecl) bool { _, fails := results(d); return fails }

// replaces: it may put another slice or map in the place of one that it was given, instead of only changing what is inside.
func (p *project) replaces(d *ast.FuncDecl) bool {
	if known, ok := p.replacing[d]; ok {
		return known
	}
	p.replacing[d] = false // for recursion
	l, found := p.leadsOf(p.check(), d, p.gives), false
	set := func(e ast.Expr) {
		if _, inside := ast.Unparen(e).(*ast.IndexExpr); inside {
			return
		}
		if o, outside := l.root(e); o != nil && outside > 0 && l.to[o].all() != 0 {
			t := l.c.info.TypeOf(e)
			found = found || t == nil || refers(t)
		}
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			for _, x := range n.Lhs {
				set(x)
			}
		case *ast.CallExpr:
			if to, _ := l.called(n); to != nil {
				found = found || p.replaces(to)
			}
		}
		return true
	})
	p.replacing[d] = found
	return found
}

// cuts: a slice that the function gives back may be only a part of one that it was given.
func (p *project) cuts(d *ast.FuncDecl) bool {
	if known, ok := p.cutting[d]; ok {
		return known
	}
	p.cutting[d] = false // for recursion
	l, found := &leads{c: p.check()}, false
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.SliceExpr:
			t := l.c.info.TypeOf(n)
			found = found || t == nil || refers(t)
		case *ast.CallExpr:
			if to, _ := l.called(n); to != nil {
				found = found || p.cuts(to)
			} else if s, ok := n.Fun.(*ast.SelectorExpr); ok {
				f, ok := l.c.info.Uses[s.Sel].(*types.Func)
				found = found || ok && f.Pkg() != nil && (f.Pkg().Path() == "slices" || f.Pkg().Path() == "bytes")
			}
		}
		return true
	})
	p.cutting[d] = found
	return found
}

// asksNil: the function looks whether this input is nil.
func asksNil(c *checker, d *ast.FuncDecl) map[int]bool {
	at, out, i := map[types.Object]int{}, map[int]bool{}, 0
	all := d.Type.Params.List
	if d.Recv != nil {
		all = append([]*ast.Field{d.Recv.List[0]}, all...)
	}
	for _, field := range all {
		for _, n := range field.Names {
			at[c.info.Defs[n]] = i
			i++
		}
		if len(field.Names) == 0 {
			i++
		}
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		if b, ok := n.(*ast.BinaryExpr); ok && (b.Op == token.EQL || b.Op == token.NEQ) {
			for _, pair := range [][2]ast.Expr{{b.X, b.Y}, {b.Y, b.X}} {
				if id, ok := ast.Unparen(pair[0]).(*ast.Ident); ok && c.info.Types[pair[1]].IsNil() {
					if j, ok := at[c.info.ObjectOf(id)]; ok {
						out[j] = true
					}
				}
			}
		}
		return true
	})
	return out
}

// links: a pointer to this type is kept somewhere inside the type itself, as in a list or a tree.
func (p *project) links(k *pkg, f *ast.File, e ast.Expr) bool {
	of, start := p.declaredAs(k, f, e)
	if start == nil {
		return false
	}
	if _, ok := start.spec.Type.(*ast.StructType); !ok {
		return false
	}
	if known, ok := p.rounds[start.spec]; ok {
		return known
	}
	seen, found := map[*ast.TypeSpec]bool{}, false
	var visit func(k *pkg, f *ast.File, e ast.Expr)
	visit = func(k *pkg, f *ast.File, e ast.Expr) {
		switch t := e.(type) {
		case *ast.ParenExpr:
			visit(k, f, t.X)
		case *ast.ArrayType:
			visit(k, f, t.Elt)
		case *ast.MapType:
			visit(k, f, t.Value)
		case *ast.StarExpr:
			if _, s := p.declaredAs(k, f, t.X); s != nil && s.spec == start.spec {
				found = true
			}
			visit(k, f, t.X)
		case *ast.StructType:
			for _, x := range fieldsOf(t) {
				visit(k, f, x.kind)
			}
		default:
			if home, s := p.declaredAs(k, f, e); s != nil && !seen[s.spec] {
				seen[s.spec] = true
				visit(home, s.file, s.spec.Type)
			}
		}
	}
	visit(of, start.file, start.spec.Type)
	p.rounds[start.spec] = found
	return found
}

// declaredAs is the project's declaration of a type.
func (p *project) declaredAs(k *pkg, f *ast.File, e ast.Expr) (*pkg, *declared) {
	switch t := ast.Unparen(e).(type) {
	case *ast.Ident:
		return k, k.types[t.Name]
	case *ast.SelectorExpr:
		if x, ok := t.X.(*ast.Ident); ok {
			if of := p.imported(importsOf(f)[x.Name]); of != nil {
				return of, of.types[t.Sel.Name]
			}
		}
	}
	return k, nil
}
