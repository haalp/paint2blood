// Methods and pointers: how a method becomes a function, and what a function changes through the pointers it is given.
package main

import (
	"fmt"
	"go/ast"
	"go/types"
	"slices"
	"strconv"
	"strings"
)

// receiver is the name of the type a method belongs to, and whether that type is generic.
func receiver(d *ast.FuncDecl) (string, bool) {
	switch t := pointed(d.Recv.List[0].Type).(type) {
	case *ast.Ident:
		return t.Name, false
	case *ast.IndexExpr:
		return t.X.(*ast.Ident).Name, true
	case *ast.IndexListExpr:
		return t.X.(*ast.Ident).Name, true
	}
	return "", true
}

// pointed is the type a pointer points to, or the type itself.
func pointed(e ast.Expr) ast.Expr {
	e = ast.Unparen(e)
	if t, ok := e.(*ast.StarExpr); ok {
		return ast.Unparen(t.X)
	}
	return e
}

func isPointer(e ast.Expr) bool { return pointed(e) != ast.Unparen(e) }

// called is the name a function gets: the method Len of Stack is Stack_Len.
func called(d *ast.FuncDecl) string {
	name := d.Name.Name + besides[d]
	if d.Recv == nil {
		return name
	}
	of, _ := receiver(d)
	return of + "_" + name
}

// besides is what comes after the name of a function that would get the same Blood name as an exported one: indexFunc and IndexFunc.
var besides = map[*ast.FuncDecl]string{}

func (k *pkg) tellApart() {
	k.inner = map[string]string{}
	groups := map[string][]*ast.FuncDecl{}
	for _, f := range k.files {
		for _, decl := range f.Decls {
			if d, ok := decl.(*ast.FuncDecl); ok && d.Body != nil {
				groups[squeeze(called(d))] = append(groups[squeeze(called(d))], d)
			}
		}
	}
	for name, all := range groups {
		if len(all) != 2 || all[0].Name.IsExported() == all[1].Name.IsExported() || groups[name+"inner"] != nil {
			continue
		}
		d := all[0]
		if d.Name.IsExported() {
			d = all[1]
		}
		besides[d] = "Inner"
		if d.Recv == nil {
			k.inner[d.Name.Name] = "Inner"
		}
	}
}

type input struct {
	name string
	kind ast.Expr
}

// inputs lists what a function takes. A method takes what it is called on first, as `this`.
func inputs(d *ast.FuncDecl) []input {
	out, taken := []input{}, map[string]bool{}
	add := func(name string, t ast.Expr) {
		if name == "" || name == "_" {
			name = "arg" + strconv.Itoa(len(out))
		}
		out = append(out, input{name, t})
		taken[name] = true
	}
	if d.Recv != nil {
		add("this", d.Recv.List[0].Type)
	}
	for _, field := range d.Type.Params.List {
		if len(field.Names) == 0 {
			add("", field.Type)
		}
		for _, n := range field.Names {
			add(n.Name, field.Type)
		}
	}
	if d.Recv != nil && slices.ContainsFunc(out[1:], func(x input) bool { return x.name == "this" }) {
		out[0].name = "receiver"
		for taken[out[0].name] {
			out[0].name += "_"
		}
	}
	return out
}

// effects is what a function does besides working out its result.
type effects struct {
	uses []Use
	// The inputs that it changes for its caller too: what a pointer points to, or the inside of a slice or map. It gives
	// those back.
	through map[int]bool
	// Its inputs that it hands on: to which function, and as which input there.
	handed []handed
	// The inputs that it compares with nil.
	nils map[int]bool
	// Those of `through` where it doesn't only set fields that lead nowhere else.
	deep map[int]bool
	// By input, the structs that it sets fields of, by name; "any" when it changes something else.
	sets map[int]map[string]bool
	// It sets something behind a link or makes something that is linked, or calls a function that does.
	linked bool
	calls  []*ast.FuncDecl
}
type handed struct {
	from int
	to   *ast.FuncDecl
	as   int
	// It is the input itself, and not something in it.
	whole bool
	x     ast.Expr
}

// effectsOf finds out what every function does, once.
func (p *project) effectsOf(d *ast.FuncDecl) *effects {
	if p.done == nil {
		p.done = map[*ast.FuncDecl]*effects{}
		c := p.check()
		gives := map[*ast.FuncDecl]lead{}
		for more := true; more; {
			more = false
			p.every(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
				l := p.leadsOf(c, d, gives)
				if r := l.returned(d.Type.Results, d.Body).or(gives[d]); r != gives[d] {
					gives[d], more = r, true
				}
				if r := l.kept(c.given(d)) | p.keeps[d]; r != p.keeps[d] {
					p.keeps[d], more = r, true
				}
			})
		}
		p.gives = gives
		p.every(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
			p.done[d] = &effects{uses: []Use{}}
			p.done[d] = p.look(c, k, f, d, gives)
		})
		for more := true; more; {
			more = false
			for _, e := range p.done {
				for _, h := range e.handed {
					if to := p.done[h.to]; to != nil && to.through[h.as] && !e.through[h.from] {
						e.through[h.from], more = true, true
					}
					if to := p.done[h.to]; to != nil {
						for name := range to.sets[h.as] {
							if !e.sets[h.from][name] {
								if e.sets[h.from] == nil {
									e.sets[h.from] = map[string]bool{}
								}
								e.sets[h.from][name], more = true, true
							}
						}
					}
					if to := p.done[h.to]; to != nil && (to.deep[h.as] || to.through[h.as] && !h.whole) && !e.deep[h.from] {
						e.deep[h.from], more = true, true
					}
				}
				for _, d := range e.calls {
					if to := p.done[d]; to != nil && to.linked && !e.linked {
						e.linked, more = true, true
					}
				}
			}
		}
		p.every(func(k *pkg, f *ast.File, d *ast.FuncDecl) { p.splice(k, d, map[*ast.FuncDecl]bool{}) })
	}
	return p.done[d]
}

// changed lists the inputs that a function gives back, in order.
func (p *project) changed(d *ast.FuncDecl) []int {
	out := []int{}
	for i := range p.effectsOf(d).through {
		out = append(out, i)
	}
	slices.Sort(out)
	return out
}

// A method that can't be painted for its types alone doesn't stand in the way of what calls it. What it uses counts there.
const inside = "method"

func (p *project) splice(k *pkg, d *ast.FuncDecl, open map[*ast.FuncDecl]bool) []Use {
	e := p.done[d]
	if open[d] || e == nil {
		return nil
	}
	open[d] = true
	out := []Use{}
	for _, u := range e.uses {
		if u.What != inside {
			out = append(out, u)
			continue
		}
		at := p.methods[u.Name]
		if !p.extra[at.d] && at.home.fits(p, at.file, at.d) {
			out = append(out, Use{"function", called(at.d), at.home.from(k)})
			continue
		}
		for _, v := range p.splice(at.home, at.d, open) {
			if v.What == "function" && v.Origin == "" {
				v.Origin = at.home.from(k)
			} else if v.What == "mutates" {
				continue // what it was called on may be the caller's own; running it tells
			}
			if !slices.Contains(out, v) {
				out = append(out, v)
			}
		}
	}
	delete(open, d)
	if len(open) == 0 {
		e.uses = out
	}
	return out
}

// from is how another package's functions say where this one's are.
func (k *pkg) from(other *pkg) string {
	if k == other {
		return ""
	}
	return k.module
}

type method struct {
	home *pkg
	file *ast.File
	d    *ast.FuncDecl
}

// fits: every type in the signature has a kind.
func (k *pkg) fits(p *project, f *ast.File, d *ast.FuncDecl) bool {
	params, returns, trouble := p.signature(k, f, d, p.changed(d))
	return trouble == "" && returns != "" && !slices.ContainsFunc(params, func(x Param) bool { return x.Kind == "" })
}

// signature describes what a function takes and gives; `changed` are the inputs it gives back.
func (p *project) signature(k *pkg, f *ast.File, d *ast.FuncDecl, changed []int) (params []Param, returns, trouble string) {
	p.at = k
	if d.Type.TypeParams != nil {
		trouble = "is generic"
	}
	if d.Recv != nil {
		if of, generic := receiver(d); generic {
			trouble = "is a method of the generic type " + of
		}
	}
	params = []Param{}
	why := func(e ast.Expr) {
		if trouble == "" {
			trouble = p.lacking(k, f, pointed(e))
		}
	}
	for i, x := range inputs(d) {
		kind := p.kind(k, f, pointed(x.kind))
		if kind == "" {
			why(x.kind)
		} else if p.nilable(k, f, d, i) {
			kind = p.kind(k, f, x.kind)
		}
		params = append(params, Param{x.name, kind})
	}
	kinds := []string{}
	of, fails := results(d)
	for _, t := range of {
		kind := p.kind(k, f, t)
		if kind == "" {
			why(t)
		}
		kinds = append(kinds, kind)
	}
	for _, i := range changed {
		kinds = append(kinds, params[i].Kind)
	}
	switch {
	case len(kinds) == 1:
		returns = kinds[0]
	case slices.Contains(kinds, ""):
	case len(kinds) > 1 || fails || panics(d):
		returns = "(" + strings.Join(kinds, ", ") + ")"
	}
	return
}

// panics: whether it does is all that this function tells.
func panics(d *ast.FuncDecl) bool {
	found := false
	ast.Inspect(d.Body, func(n ast.Node) bool {
		if c, ok := n.(*ast.CallExpr); ok {
			id := asIdent(c.Fun)
			found = found || id != nil && id.Name == "panic"
		}
		return !found
	})
	return found
}

// nilable: nil is one of the inputs here. Only a list or a tree is asked for that, where it means that there is no more.
func (p *project) nilable(k *pkg, f *ast.File, d *ast.FuncDecl, i int) bool {
	x := inputs(d)[i]
	return isPointer(x.kind) && p.effectsOf(d).nils[i] && p.links(k, f, pointed(x.kind))
}

// lacking names the field that keeps a struct from having a kind.
func (p *project) lacking(k *pkg, f *ast.File, e ast.Expr) string {
	if x, ok := e.(*ast.SelectorExpr); ok {
		id, ok := x.X.(*ast.Ident)
		if !ok || p.imported(importsOf(f)[id.Name]) == nil {
			return ""
		}
		k, e = p.imported(importsOf(f)[id.Name]), x.Sel
	}
	id, ok := e.(*ast.Ident)
	if !ok || k.types[id.Name] == nil {
		return ""
	}
	s := k.types[id.Name]
	t, ok := s.spec.Type.(*ast.StructType)
	if !ok || s.spec.TypeParams != nil {
		return ""
	}
	for _, x := range fieldsOf(t) {
		if p.kind(k, s.file, x.kind, s.spec) == "" {
			return fmt.Sprintf("uses %s, whose field %s has an unsupported type", id.Name, x.name)
		}
	}
	return ""
}

// fieldsOf lists a struct's fields; an embedded one has the name of its type.
func fieldsOf(t *ast.StructType) []input {
	out := []input{}
	for _, field := range t.Fields.List {
		for _, n := range field.Names {
			out = append(out, input{n.Name, field.Type})
		}
		if len(field.Names) == 0 {
			name := ""
			switch t := field.Type.(type) {
			case *ast.Ident:
				name = t.Name
			case *ast.SelectorExpr:
				name = t.Sel.Name
			}
			out = append(out, input{name, field.Type})
		}
	}
	return out
}

// noteMethod notes a method of the project that is called or used as a value.
// noteErrorful does the same for a function that is only in the way for the errors it takes or gives, and for a second reading.
func (p *project) noteErrorful(c *checker, id *ast.Ident, note func(what, name, origin string)) bool {
	f, ok := c.info.Uses[id].(*types.Func)
	if !ok || c.bodies[f] == nil || !p.extra[c.bodies[f]] && !c.errorful(f) {
		return false
	}
	at := p.homes[c.bodies[f]]
	key := at.home.dir + " " + called(at.d)
	p.methods[key] = at
	note(inside, key, "")
	return true
}

func (p *project) noteMethod(c *checker, n *ast.SelectorExpr, note func(what, name, origin string)) {
	g, ok := c.info.Uses[n.Sel].(*types.Func)
	if !ok || g.Type().(*types.Signature).Recv() == nil {
		return
	}
	if d := c.bodies[g.Origin()]; d != nil {
		at := p.homes[d]
		key := at.home.dir + " " + called(d)
		p.methods[key] = at
		note(inside, key, "")
	}
}

// setters lets the generated file reach the fields that only their own package can.
func (p *project) setters(k *pkg) string {
	p.at = k
	cases := ""
	names := []string{}
	for name, t := range k.types {
		if t.inside {
			continue
		}
		names = append(names, name)
	}
	slices.Sort(names)
	for _, name := range names {
		s := k.types[name]
		t, ok := s.spec.Type.(*ast.StructType)
		if !ok || s.spec.Assign.IsValid() || p.named(k, s, nil) == "" {
			continue
		}
		fields := []string{}
		for _, x := range fieldsOf(t) {
			fields = append(fields, "&x."+x.name)
		}
		cases += fmt.Sprintf("\tcase *%s:\n\t\treturn []any{%s}\n", name+k.made[name].spelled, strings.Join(fields, ", "))
	}
	if cases != "" {
		cases = "\tswitch x := x.(type) {\n" + cases + "\t}\n"
	}
	return p.nilFields() + "\n// __p2bFields has a pointer to each field of a struct of this package, also of those that reflection can't set.\n" +
		"func __p2bFields(x any) []any {\n" + cases + "\treturn nil\n}\n"
}
