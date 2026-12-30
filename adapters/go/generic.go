// Generic types and functions are taken for one type each. Only the parsed copy changes: what is read then has no type
// parameters left, and the generated file spells them out.
package main

import (
	"go/ast"
	"go/token"
	"reflect"
	"strings"
)

// settle takes each generic type for one type, and its methods too.
func (p *project) settle() {
	for _, k := range p.pkgs {
		for name, s := range k.types {
			if _, constraint := s.spec.Type.(*ast.InterfaceType); s.spec.TypeParams == nil || constraint {
				continue
			}
			if one, ok := p.choose(k, s.file, s.spec.TypeParams, &s.spec.Type); ok {
				s.spec.TypeParams = nil
				k.made[name] = one
			}
		}
	}
	for _, k := range p.pkgs {
		for _, f := range k.files {
			for _, decl := range f.Decls {
				d, ok := decl.(*ast.FuncDecl)
				if !ok || d.Recv == nil {
					continue
				}
				x, given := indexed(pointed(d.Recv.List[0].Type))
				of, ok := x.(*ast.Ident)
				if !ok || len(given) == 0 || len(k.made[of.Name].of) != len(given) {
					continue
				}
				to := map[string]ast.Expr{}
				for i, g := range given {
					if id, ok := g.(*ast.Ident); ok && id.Name != "_" {
						to[id.Name] = k.made[of.Name].of[i]
					}
				}
				if t, ok := ast.Unparen(d.Recv.List[0].Type).(*ast.StarExpr); ok {
					t.X = of
				} else {
					d.Recv.List[0].Type = of
				}
				swap(d.Type, to)
				swap(d.Body, to)
			}
		}
	}
}

// raise moves a struct that is declared inside a function next to it, when nothing else in the package has its name.
func (p *project) raise() {
	for _, k := range p.pkgs {
		for _, f := range k.files {
			for _, decl := range f.Decls {
				d, ok := decl.(*ast.FuncDecl)
				if !ok || d.Body == nil || d.Type.TypeParams != nil {
					continue
				}
				for i, s := range d.Body.List {
					one, ok := s.(*ast.DeclStmt)
					if !ok {
						continue
					}
					g := one.Decl.(*ast.GenDecl)
					if g.Tok != token.TYPE || len(g.Specs) != 1 {
						continue
					}
					spec := g.Specs[0].(*ast.TypeSpec)
					name := spec.Name.Name
					if _, ok := spec.Type.(*ast.StructType); !ok || spec.TypeParams != nil || k.types[name] != nil || k.functions[name] || k.vars[name] || k.constants[name] || k.errors[name] {
						continue
					}
					k.types[name] = &declared{spec: spec, file: f, inside: true}
					f.Decls = append(f.Decls, g)
					d.Body.List[i] = &ast.EmptyStmt{Semicolon: s.Pos()}
				}
			}
		}
	}
}

// indexed takes X[A, B] apart.
func indexed(e ast.Expr) (ast.Expr, []ast.Expr) {
	switch t := e.(type) {
	case *ast.IndexExpr:
		return t.X, []ast.Expr{t.Index}
	case *ast.IndexListExpr:
		return t.X, t.Indices
	}
	return e, nil
}

// plain writes List[int] as List and f[int](x) as f(x), now that those are taken for an int. What names another type
// stays, and has no type then.
func (p *project) plain() {
	for _, k := range p.pkgs {
		for _, f := range k.files {
			rewrite(reflect.ValueOf(f), func(e ast.Expr) ast.Expr {
				x, given := indexed(e)
				if given == nil {
					return e
				}
				of, name := k, ""
				switch t := x.(type) {
				case *ast.Ident:
					name = t.Name
				case *ast.SelectorExpr:
					if id, ok := t.X.(*ast.Ident); ok {
						of, name = p.imported(importsOf(f)[id.Name]), t.Sel.Name
					}
				}
				if of == nil || name == "" {
					return e
				}
				spelled := of.made[name].spelled
				for d, types := range of.chosen {
					if d.Name.Name == name && d.Recv == nil {
						spelled = types
					}
				}
				here := ""
				for i, g := range given {
					if !simply(g) {
						return e
					}
					if i > 0 {
						here += ", "
					}
					here += p.spell(k, f, g, map[string]string{})
				}
				// The last ones can be left out: Grow[S](s, n) for a Grow[S, E].
				if "["+here+"]" != spelled && !strings.HasPrefix(spelled, "["+here+", ") {
					return e
				}
				return x
			})
		}
	}
}

// simply: a type that can be spelled.
func simply(e ast.Expr) bool {
	switch t := e.(type) {
	case *ast.Ident:
		return true
	case *ast.ArrayType:
		return t.Len == nil && simply(t.Elt)
	case *ast.MapType:
		return simply(t.Key) && simply(t.Value)
	}
	return false
}

// swap puts the chosen types where the names of type parameters stand.
func swap(where any, to map[string]ast.Expr) {
	rewrite(reflect.ValueOf(where), func(e ast.Expr) ast.Expr {
		if id, ok := e.(*ast.Ident); ok && to[id.Name] != nil {
			return to[id.Name]
		}
		return e
	})
}

// rewrite changes the expressions in a tree, the inner ones first.
func rewrite(v reflect.Value, change func(ast.Expr) ast.Expr) {
	switch v.Kind() {
	case reflect.Pointer:
		if !v.IsNil() {
			rewrite(v.Elem(), change)
		}
	case reflect.Interface:
		if v.IsNil() {
			return
		}
		rewrite(v.Elem(), change)
		if e, ok := v.Interface().(ast.Expr); ok {
			v.Set(reflect.ValueOf(change(e)))
		}
	case reflect.Slice:
		for i := range v.Len() {
			rewrite(v.Index(i), change)
		}
	case reflect.Struct:
		pair, _ := v.Interface().(ast.KeyValueExpr)
		for i := range v.NumField() {
			if asIdent(pair.Key) != nil && v.Type().Field(i).Name == "Key" {
				continue // a field, which may have the name of a type parameter
			}
			rewrite(v.Field(i), change)
		}
	}
}
