// A generic function is taken for one type. Where the project calls it with another one, it is read once more for that:
// such a second reading is no function of the port, only part of those that call it.
package main

import (
	"go/ast"
	"go/parser"
	"go/types"
	"strings"
)

// seconds finds calls that don't fit the type that was chosen, and leads each to a reading that fits. It tells whether there are any.
func (p *project) seconds(c *checker) bool {
	found := false
	for _, k := range p.pkgs {
		for _, f := range k.files {
			ast.Inspect(f, func(n ast.Node) bool {
				call, ok := n.(*ast.CallExpr)
				if !ok {
					return true
				}
				x, spelled := indexed(ast.Unparen(call.Fun))
				id := named(x)
				if id == nil {
					return true
				}
				g, ok := c.info.Uses[id].(*types.Func)
				if !ok || c.bodies[g] == nil {
					return true
				}
				s := g.Type().(*types.Signature)
				at := p.homes[c.bodies[g]]
				if s.Variadic() || s.Params().Len() != len(call.Args) || at.home == nil || at.home.chosen[at.d] == "" {
					return true
				}
				fits, given, first := spelled == nil, []types.Type{}, []types.Type{}
				for _, e := range spelled { // F[int](x), for a type that wasn't chosen
					t := c.spelled(e)
					if t == nil {
						return true
					}
					first = append(first, t)
				}
				for i, a := range call.Args {
					t := c.info.TypeOf(a)
					if t == nil {
						return true
					}
					given = append(given, types.Default(t))
					fits = fits && types.AssignableTo(t, s.Params().At(i).Type())
				}
				if fits {
					return true
				}
				if name := p.second(c, k, at, first, given); name != "" {
					id.Name, call.Fun, found = name, x, true
				}
				return true
			})
		}
	}
	return found
}

// spelled is the type that an expression names, also where a call that doesn't fit kept the checker from noting it.
func (c *checker) spelled(e ast.Expr) types.Type {
	if tv := c.info.Types[e]; tv.IsType() {
		return types.Unalias(tv.Type)
	}
	switch e := e.(type) {
	case *ast.Ident:
		if o, ok := c.info.Uses[e].(*types.TypeName); ok {
			return types.Unalias(o.Type())
		}
		if o, ok := types.Universe.Lookup(e.Name).(*types.TypeName); ok {
			return o.Type()
		}
	case *ast.ArrayType:
		if of := c.spelled(e.Elt); of != nil && e.Len == nil {
			return types.NewSlice(of)
		}
	}
	return nil
}

// second is the name of the function for these arguments, or "".
func (p *project) second(c *checker, from *pkg, at method, first, given []types.Type) string {
	file, err := parser.ParseFile(p.fset, p.fset.Position(at.d.Pos()).Filename, nil, parser.SkipObjectResolution)
	if err != nil {
		return ""
	}
	d := (*ast.FuncDecl)(nil)
	for _, x := range file.Decls {
		if x, ok := x.(*ast.FuncDecl); ok && x.Recv == nil && x.Name.Name == at.d.Name.Name {
			d = x
		}
	}
	if d == nil || d.Type.TypeParams == nil {
		return ""
	}
	to := map[string]types.Type{}
	ok := true
	set := func(e ast.Expr, t types.Type) {
		if id := asIdent(e); id != nil {
			for _, f := range d.Type.TypeParams.List {
				for _, n := range f.Names {
					if n.Name == id.Name {
						ok = ok && (to[n.Name] == nil || types.Identical(to[n.Name], t))
						to[n.Name] = t
					}
				}
			}
		}
	}
	i := 0
	for _, f := range d.Type.TypeParams.List {
		for _, n := range f.Names {
			if i < len(first) {
				to[n.Name] = first[i]
			}
			i++
		}
	}
	i = 0
	for _, x := range d.Type.Params.List {
		for range max(1, len(x.Names)) {
			set(x.Type, given[i])
			if a, is := x.Type.(*ast.ArrayType); is && a.Len == nil {
				if t, is := given[i].Underlying().(*types.Slice); is {
					set(a.Elt, t.Elem())
				}
			}
			i++
		}
	}
	name, exprs := at.d.Name.Name+"For", map[string]ast.Expr{}
	for _, f := range d.Type.TypeParams.List {
		for _, n := range f.Names {
			// S ~[]E: what is in it is known too.
			if u, is := f.Type.(*ast.UnaryExpr); is && to[n.Name] != nil {
				if a, is := u.X.(*ast.ArrayType); is {
					if t, is := to[n.Name].Underlying().(*types.Slice); is {
						set(a.Elt, t.Elem())
					}
				}
			}
		}
	}
	for _, f := range d.Type.TypeParams.List {
		for _, n := range f.Names {
			if to[n.Name] == nil || !ok {
				return ""
			}
			text := types.TypeString(to[n.Name], func(p *types.Package) string {
				if from == at.home {
					return ""
				}
				return "elsewhere"
			})
			if strings.Contains(text, ".") {
				return "" // a type that isn't known there
			}
			e, err := parser.ParseExpr(text)
			if err != nil || !simply(e) {
				return ""
			}
			exprs[n.Name] = e
			for _, r := range text {
				if r >= 'a' && r <= 'z' || r >= 'A' && r <= 'Z' || r >= '0' && r <= '9' {
					name += string(r)
				} else {
					name += "_"
				}
			}
		}
	}
	k := at.home
	if k.functions[name] {
		return name
	}
	d.Type.TypeParams = nil
	swap(d.Type, exprs)
	swap(d.Body, exprs)
	d.Name.Name = name
	at.file.Decls = append(at.file.Decls, d)
	k.functions[name] = true
	if p.extra == nil {
		p.extra = map[*ast.FuncDecl]bool{}
	}
	p.extra[d] = true
	p.homes[d] = method{k, at.file, d}
	k.chosen[d] = "" // it is read as it is
	return name
}
