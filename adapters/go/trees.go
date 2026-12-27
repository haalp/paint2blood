// The `trees` command: function bodies as typed trees, for src/draft_go.blood to translate.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/constant"
	"go/importer"
	"go/token"
	"go/types"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"unicode/utf8"
)

// Node is one piece of a body: what it is, its text, its Blood type and its parts.
type Node struct {
	K string `json:"k"`
	V string `json:"v"`
	T string `json:"t"`
	A []Node `json:"a"`
}

type untranslatable string

func no(why string, args ...any) { panic(untranslatable(fmt.Sprintf(why, args...))) }

func node(k, v, t string, a ...Node) Node {
	if a == nil {
		a = []Node{}
	}
	return Node{k, v, t, a}
}

// checker finds the types of the project's packages, and of the ones they import.
type checker struct {
	p    *project
	std  types.Importer
	done map[string]*types.Package
	info *types.Info
	// Every function's declaration, and whether it appends to its arguments once that is known.
	bodies  map[*types.Func]*ast.FuncDecl
	growing map[*types.Func]bool
}

func (c *checker) Import(path string) (*types.Package, error) {
	if path != c.p.path && !strings.HasPrefix(path, c.p.path+"/") {
		return c.std.Import(path)
	}
	if found := c.done[path]; found != nil {
		return found, nil
	}
	if k := c.p.imported(path); k != nil {
		return c.check(path, k.files), nil
	}
	return nil, fmt.Errorf("no package %s", path)
}

func (c *checker) check(path string, files []*ast.File) *types.Package {
	// What has an error has no usable type, and is refused where it is used.
	config := types.Config{Importer: c, Error: func(error) {}}
	made, _ := config.Check(path, c.p.fset, files, c.info)
	c.done[path] = made
	return made
}

// grows tells whether a function of the project appends to memory it was given.
func (c *checker) grows(f *types.Func) bool {
	if known, ok := c.growing[f]; ok {
		return known
	}
	c.growing[f] = false // for recursion; the outer call finds it
	d := c.bodies[f]
	if d == nil {
		c.growing[f] = true
		return true
	}
	given := map[types.Object]bool{}
	params := f.Type().(*types.Signature).Params()
	for i := range params.Len() {
		given[params.At(i)] = true
	}
	if of := f.Type().(*types.Signature).Recv(); of != nil {
		given[of] = true
	}
	var from func(e ast.Expr) bool
	from = func(e ast.Expr) bool {
		if t := c.info.TypeOf(e); t != nil && !refers(t) {
			return false
		}
		switch e := e.(type) {
		case *ast.Ident:
			return given[c.info.ObjectOf(e)]
		case *ast.ParenExpr:
			return from(e.X)
		case *ast.SliceExpr:
			return from(e.X)
		case *ast.IndexExpr:
			return from(e.X)
		case *ast.SelectorExpr:
			return from(e.X)
		case *ast.StarExpr:
			return from(e.X)
		case *ast.UnaryExpr:
			return from(e.X)
		case *ast.KeyValueExpr:
			return from(e.Value)
		case *ast.CompositeLit:
			return slices.ContainsFunc(e.Elts, from)
		case *ast.CallExpr:
			if s, ok := e.Fun.(*ast.SelectorExpr); ok && c.info.Selections[s] != nil && from(s.X) {
				return true
			}
			for _, x := range e.Args {
				if from(x) {
					return true
				}
			}
		}
		return false
	}
	found := false
	for range 3 { // names given on to other names
		ast.Inspect(d, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.AssignStmt:
				for i, to := range n.Lhs {
					for { // a field that holds it makes the whole variable one of these
						s, ok := to.(*ast.SelectorExpr)
						if !ok {
							break
						}
						to = s.X
					}
					if id, ok := to.(*ast.Ident); ok && from(n.Rhs[min(i, len(n.Rhs)-1)]) {
						given[c.info.ObjectOf(id)] = true
					}
				}
			case *ast.ValueSpec:
				for i, id := range n.Names {
					if len(n.Values) > 0 && from(n.Values[min(i, len(n.Values)-1)]) {
						given[c.info.ObjectOf(id)] = true
					}
				}
			case *ast.RangeStmt:
				if id, ok := n.Value.(*ast.Ident); ok && from(n.X) {
					given[c.info.ObjectOf(id)] = true
				}
			case *ast.CallExpr:
				if id, ok := n.Fun.(*ast.Ident); ok && c.info.Types[id].IsBuiltin() {
					found = found || id.Name == "append" && from(n.Args[0])
				} else if ok {
					if g, ok := c.info.Uses[id].(*types.Func); ok && from(n) && c.grows(g) {
						found = true
					}
				} else if s, ok := n.Fun.(*ast.SelectorExpr); ok {
					if g, ok := c.info.Uses[s.Sel].(*types.Func); ok && g.Pkg() != nil && strings.HasPrefix(g.Pkg().Path(), c.p.path) && from(n) && c.grows(g) {
						found = true
					}
				}
			}
			return true
		})
	}
	c.growing[f] = found
	return found
}

// fixed: e names a variable that always holds the same error, of the project or of the standard library.
func (c *checker) fixed(e ast.Expr) bool {
	id, ok := e.(*ast.Ident)
	if s, is := e.(*ast.SelectorExpr); is {
		id, ok = s.Sel, true
	}
	if !ok {
		return false
	}
	v, ok := c.info.Uses[id].(*types.Var)
	if !ok || v.Pkg() == nil || v.Parent() != v.Pkg().Scope() || !isErrorType(v.Type()) {
		return false
	}
	path := v.Pkg().Path()
	if path != c.p.path && !strings.HasPrefix(path, c.p.path+"/") {
		return !strings.Contains(path, ".") // only the standard library's
	}
	of := c.p.imported(path)
	return of != nil && of.errors[v.Name()]
}

type maker struct {
	c       *checker
	names   map[types.Object]string
	taken   map[string]bool
	results []*types.Var
	fails   bool                  // the function also returns an error
	nonnil  map[types.Object]bool // errors known to be set here
	mixed   map[types.Object]bool // arguments that aren't pointers and are given back
	firm    map[types.Object]bool // pointers that are never nil
	breaks  []string              // what an unlabelled break would leave
}

// blood is the Blood type for a Go type, or "". Arrays keep their length, because Go copies them.
func (c *checker) blood(t types.Type) string {
	t = types.Unalias(t)
	if p, ok := t.(*types.Pointer); ok {
		if of := c.blood(p.Elem()); of != "" && of != "builder" && of != "error" && !isPointerType(p.Elem()) {
			return "maybe " + of
		}
		return ""
	}
	if named, ok := t.(*types.Named); ok {
		if named.String() == "strings.Builder" {
			return "builder"
		}
		if named.String() == "error" {
			return "error"
		}
		if _, ok := named.Underlying().(*types.Struct); ok {
			return c.record(named)
		}
	}
	inner := func(t types.Type) string {
		if k := c.blood(t); k != "builder" && k != "error" && !isPointerType(t) {
			return k
		}
		return ""
	}
	switch t := t.Underlying().(type) {
	case *types.Basic:
		if t.Info()&types.IsUntyped != 0 {
			t = types.Default(t).(*types.Basic)
		}
		return scalars[t.Name()]
	case *types.Slice:
		if of := inner(t.Elem()); of != "" {
			return "Vec<" + of + ">"
		}
	case *types.Array:
		if of := inner(t.Elem()); of != "" {
			return fmt.Sprintf("Array<%d,%s>", t.Len(), of)
		}
	case *types.Map:
		key, of := inner(t.Key()), inner(t.Elem())
		if of != "" && (key == "str" || key == "bool" || len(key) < 4 && (strings.HasPrefix(key, "i") || strings.HasPrefix(key, "u"))) {
			return "Map<" + key + "," + of + ">"
		}
	}
	return ""
}

func (m *maker) typeOf(e ast.Expr) types.Type {
	if t := m.c.info.TypeOf(e); t != nil {
		return t
	}
	no("something without a known type")
	return nil
}

func (m *maker) kind(e ast.Expr) string {
	t := m.typeOf(e)
	if k := m.c.blood(t); k != "" {
		return k
	}
	no("a value of type %s", types.TypeString(t, func(p *types.Package) string { return p.Name() }))
	return ""
}

func squeeze(name string) string { return strings.ToLower(strings.ReplaceAll(name, "_", "")) }

// name gives every variable its own name, so that Go's shadowing can't be misread.
func (m *maker) name(o types.Object) string {
	if name, ok := m.names[o]; ok {
		return name
	}
	name := o.Name()
	for _, c := range name {
		if c > 127 {
			no("the name %s", name)
		}
	}
	for i := 2; m.taken[squeeze(name)]; i++ {
		name = o.Name() + "_" + strconv.Itoa(i)
	}
	m.taken[squeeze(name)] = true
	m.names[o] = name
	return name
}

func literal(v constant.Value, t string) Node {
	switch {
	case t == "bool":
		return node("const", v.ExactString(), t)
	case t == "str":
		text := constant.StringVal(v)
		if !utf8.ValidString(text) {
			no("a string that isn't UTF-8")
		}
		return node("const", text, t)
	case t == "f64" || t == "f32":
		bits := 64
		x, _ := constant.Float64Val(constant.ToFloat(v))
		if t == "f32" {
			bits = 32
			y, _ := constant.Float32Val(constant.ToFloat(v))
			x = float64(y)
		}
		text := strconv.FormatFloat(x, 'f', -1, bits)
		if len(text) > 25 {
			text = strings.Replace(strconv.FormatFloat(x, 'e', -1, bits), "e+", "e", 1)
		}
		if !strings.ContainsAny(text, ".") {
			if at := strings.Index(text, "e"); at >= 0 {
				text = text[:at] + ".0" + text[at:]
			} else {
				text += ".0"
			}
		}
		return node("const", text, t)
	case strings.HasPrefix(t, "i") || strings.HasPrefix(t, "u"):
		return node("const", constant.ToInt(v).ExactString(), t)
	}
	no("a constant of an unknown type")
	return Node{}
}

func (m *maker) expr(e ast.Expr) Node {
	if tv, ok := m.c.info.Types[e]; ok && tv.Value != nil {
		return literal(tv.Value, m.kind(e))
	}
	if value, ok := m.known(e); ok {
		return node("const", strconv.FormatBool(value), "bool")
	}
	switch e := e.(type) {
	case *ast.ParenExpr:
		return m.expr(e.X)
	case *ast.Ident:
		o := m.c.info.ObjectOf(e)
		if v, ok := o.(*types.Var); ok {
			if v.Pkg() != nil && v.Parent() == v.Pkg().Scope() {
				no("the module variable %s", e.Name)
			}
			k := m.kind(e)
			if k == "error" {
				no("an error used as a value")
			}
			if m.firm[o] {
				k = "pointer " + strings.TrimPrefix(k, "maybe ")
			}
			return node("name", m.name(o), k)
		}
		if _, ok := o.(*types.Nil); ok {
			no("nil")
		}
		no("%s used as a value", e.Name)
	case *ast.UnaryExpr:
		if e.Op == token.AND {
			return m.address(e.X)
		}
		k := map[token.Token]string{token.SUB: "neg", token.XOR: "flip", token.NOT: "not", token.ADD: "pos"}[e.Op]
		if k == "" {
			no("the operator %s", e.Op)
		}
		return node(k, "", m.kind(e), m.expr(e.X))
	case *ast.BinaryExpr:
		for i, x := range []ast.Expr{e.X, e.Y} {
			if other := []ast.Expr{e.Y, e.X}[i]; m.c.info.Types[x].IsNil() {
				if isPointerType(m.typeOf(other)) {
					return node("isnil", e.Op.String(), "bool", m.expr(other))
				}
				no("a comparison with nil")
			}
			// `v == nil || ..`, where v can't be nil.
			if value, ok := m.known(x); ok && (e.Op == token.LAND && value || e.Op == token.LOR && !value) {
				return m.expr([]ast.Expr{e.Y, e.X}[i])
			}
		}
		if isPointerType(m.typeOf(e.X)) {
			no("a comparison of pointers")
		}
		k := "bin"
		switch e.Op {
		case token.LAND:
			k = "and"
		case token.LOR:
			k = "or"
		case token.EQL, token.NEQ, token.LSS, token.LEQ, token.GTR, token.GEQ:
			k = "cmp"
		}
		return node(k, e.Op.String(), m.kind(e), m.expr(e.X), m.expr(e.Y))
	case *ast.IndexExpr:
		return node("index", "", m.kind(e), m.expr(e.X), m.expr(e.Index))
	case *ast.SliceExpr:
		if e.Slice3 {
			no("a slice with a capacity")
		}
		return node("slice", "", m.kind(e), m.expr(e.X), m.maybe(e.Low), m.maybe(e.High))
	case *ast.CompositeLit:
		return m.composite(e)
	case *ast.CallExpr:
		return m.call(e)
	case *ast.FuncLit:
		no("a function value")
	case *ast.StarExpr:
		return deref(m.expr(e.X))
	case *ast.SelectorExpr:
		if s := m.c.info.Selections[e]; s != nil && s.Kind() == types.FieldVal {
			n, _ := m.path(e.X, s.Index())
			return n
		}
		if v, ok := m.c.info.Uses[e.Sel].(*types.Var); ok {
			no("the module variable %s", v.Name())
		}
		no("a method used as a value")
	}
	no("%T", e)
	return Node{}
}

func (m *maker) maybe(e ast.Expr) Node {
	if e == nil {
		return node("none", "", "")
	}
	return m.expr(e)
}

func (m *maker) composite(e *ast.CompositeLit) Node {
	k := m.kind(e)
	if strings.HasPrefix(k, "struct") {
		return m.structure(e, k)
	}
	parts := []Node{}
	for _, x := range e.Elts {
		pair, keyed := x.(*ast.KeyValueExpr)
		if keyed != strings.HasPrefix(k, "Map<") {
			no("a literal with positions")
		}
		if keyed {
			parts = append(parts, m.expr(pair.Key), m.expr(pair.Value))
		} else {
			parts = append(parts, m.expr(x))
		}
	}
	if strings.HasPrefix(k, "Map<") {
		return node("map", "", k, parts...)
	}
	if strings.HasPrefix(k, "Array<") && !strings.HasPrefix(k, fmt.Sprintf("Array<%d,", len(parts))) {
		if len(parts) == 0 {
			return node("zero", "", k)
		}
		no("an array literal with values left out")
	}
	return node("list", "", k, parts...)
}

func (m *maker) all(es []ast.Expr) []Node {
	out := []Node{}
	for _, e := range es {
		out = append(out, m.one(e))
	}
	return out
}

// function is the declared function a call goes to, or nil.
func (m *maker) function(e *ast.CallExpr) *types.Func {
	f := ast.Unparen(e.Fun)
	if s, ok := f.(*ast.SelectorExpr); ok {
		f = s.Sel
	}
	if id, ok := f.(*ast.Ident); ok {
		found, _ := m.c.info.Uses[id].(*types.Func)
		return found
	}
	return nil
}

func (m *maker) call(e *ast.CallExpr) Node {
	if m.c.info.Types[e.Fun].IsType() {
		if len(e.Args) == 1 && m.c.info.Types[e.Args[0]].IsNil() {
			return node("zero", "", m.kind(e))
		}
		return node("convert", "", m.kind(e), m.expr(e.Args[0]))
	}
	if m.c.info.Types[e.Fun].IsBuiltin() {
		name := ast.Unparen(e.Fun).(*ast.Ident).Name
		switch name {
		case "new":
			k := strings.TrimPrefix(m.kind(e), "maybe ")
			return pointer(node("zero", "", k))
		case "make":
			return node("make", "", m.kind(e), m.all(e.Args[1:])...)
		case "panic", "copy", "delete", "clear":
			no("%s() inside an expression", name)
		case "append":
			if e.Ellipsis.IsValid() {
				name = "append..."
			}
			if m.c.info.Types[e.Args[0]].IsNil() {
				no("append to nil")
			}
		}
		return node("call", name, m.kind(e), m.all(e.Args)...)
	}
	f := m.function(e)
	if f == nil {
		no("a call to a function value")
	}
	signature := f.Type().(*types.Signature)
	d := m.c.bodies[f]
	if signature.Recv() != nil && d == nil {
		s, ok := ast.Unparen(e.Fun).(*ast.SelectorExpr)
		if !ok || m.c.blood(m.typeOf(s.X)) != "builder" {
			no("the method %s", f.Name())
		}
		t := ""
		if signature.Results().Len() == 1 {
			t = m.kind(e)
		}
		return node("method", f.Name(), t, append([]Node{m.expr(s.X)}, m.all(e.Args)...)...)
	}
	t := m.c.together(signature.Results())
	if t == "" || t == "()" && d == nil {
		no("a call to %s", f.Name())
	}
	path := f.Pkg().Path()
	if path == m.c.p.path || strings.HasPrefix(path, m.c.p.path+"/") {
		module := strings.TrimPrefix(strings.TrimPrefix(path, m.c.p.path), "/")
		if module == "" {
			module = f.Pkg().Name()
		}
		kind := "own"
		if m.c.grows(f) {
			kind = "own!" // it may write past the end of an argument
		}
		if d == nil {
			no("a call to %s", f.Name())
		}
		args := m.arguments(e, d)
		if last := len(inputs(d)) - 1; signature.Variadic() && !e.Ellipsis.IsValid() {
			of := m.c.blood(signature.Params().At(signature.Params().Len() - 1).Type())
			if of == "" {
				no("a call to %s", f.Name())
			}
			args = append(args[:last:last], node("list", "", of, args[last:]...))
		}
		return node(kind, module+"."+called(d), t, args...)
	}
	if e.Ellipsis.IsValid() {
		no("a call with ...")
	}
	if path == "fmt" && slices.ContainsFunc(e.Args, func(x ast.Expr) bool { return ownFormat(m.typeOf(x)) }) {
		no("a value that formats itself")
	}
	if name := path + "." + f.Name(); name == "strconv.AppendInt" || name == "strconv.AppendUint" {
		if m.c.info.Types[e.Args[0]].IsNil() {
			no("append to nil")
		}
		text := node("call", strings.Replace(name, "Append", "Format", 1), "str", m.all(e.Args[1:])...)
		return node("call", "append...", t, m.one(e.Args[0]), text)
	}
	return node("call", path+"."+f.Name(), t, m.all(e.Args)...)
}

// together is the type of what a call gives besides an error: a tuple when there are several values.
func (c *checker) together(results *types.Tuple) string {
	all := []string{}
	for i := range results.Len() {
		if i == results.Len()-1 && isErrorType(results.At(i).Type()) {
			break
		}
		t := c.blood(results.At(i).Type())
		if t == "" || t == "error" || t == "builder" {
			return ""
		}
		all = append(all, t)
	}
	if len(all) == 1 {
		return all[0]
	}
	return "(" + strings.Join(all, ", ") + ")"
}

// fresh is a name that nothing else in the function has.
func (m *maker) fresh(name string) string {
	out := name
	for i := 2; m.taken[squeeze(out)]; i++ {
		out = name + "_" + strconv.Itoa(i)
	}
	m.taken[squeeze(out)] = true
	return out
}

// one is a call for a single value; the second result of others needs handling.
func (m *maker) one(e ast.Expr) Node {
	if t, ok := m.typeOf(e).(*types.Tuple); ok || isErrorType(m.typeOf(e)) {
		if !ok {
			no("an error used as a value")
		}
		no("%d results used at once", t.Len())
	}
	return m.expr(e)
}

func isErrorType(t types.Type) bool { return t != nil && t.String() == "error" }

// harmless: working this out can't panic, so leaving it out changes nothing.
func (m *maker) harmless(e ast.Expr) bool {
	ok := true
	ast.Inspect(e, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.IndexExpr, *ast.SliceExpr, *ast.StarExpr, *ast.FuncLit, *ast.TypeAssertExpr:
			ok = false
		case *ast.SelectorExpr:
			if isPointerType(m.c.info.TypeOf(n.X)) && !m.solid(n.X) {
				ok = false
			}
		case *ast.BinaryExpr:
			if n.Op == token.QUO || n.Op == token.REM || n.Op == token.SHL || n.Op == token.SHR {
				ok = ok && m.c.info.Types[n.Y].Value != nil
			}
		case *ast.CallExpr:
			if m.c.info.Types[n.Fun].IsType() {
				return true
			}
			if id, is := n.Fun.(*ast.Ident); is && id.Name == "len" {
				return true
			}
			f := m.function(n)
			ok = ok && f != nil && (f.FullName() == "errors.New" || f.FullName() == "fmt.Errorf" ||
				f.FullName() == "strconv.Itoa" || f.FullName() == "fmt.Sprintf" || f.FullName() == "(error).Error")
		}
		return ok
	})
	return ok
}

// failure tells whether an error result is surely set (true) or surely nil (false).
func (m *maker) failure(e ast.Expr) bool {
	e = ast.Unparen(e)
	if m.c.info.Types[e].IsNil() {
		return false
	}
	if id, ok := e.(*ast.Ident); ok && m.nonnil[m.c.info.ObjectOf(id)] {
		return true
	}
	if m.c.fixed(e) {
		return true
	}
	made := e
	if u, ok := e.(*ast.UnaryExpr); ok && u.Op == token.AND {
		made = u.X
	}
	if _, ok := made.(*ast.CompositeLit); ok && m.harmless(e) {
		return true // a value of the project's own error type
	}
	if c, ok := e.(*ast.CallExpr); ok {
		if f := m.function(c); f != nil && (f.FullName() == "errors.New" || f.FullName() == "fmt.Errorf") && m.harmless(e) {
			return true
		}
	}
	no("an error that may or may not be set")
	return false
}

func (m *maker) block(list []ast.Stmt) Node {
	out := []Node{}
	for i := 0; i < len(list); i++ {
		if i+1 < len(list) {
			if check, ok := list[i+1].(*ast.IfStmt); ok && check.Init == nil {
				if made, ok := m.attempt(list[i], check); ok {
					out = append(out, made)
					i++
					continue
				}
			}
		}
		out = append(out, m.statement(list[i]))
	}
	return node("block", "", "", out...)
}

// attempt reads `v, err := f(); if err != nil { .. }`.
func (m *maker) attempt(first ast.Stmt, check *ast.IfStmt) (Node, bool) {
	set, ok := first.(*ast.AssignStmt)
	if !ok || len(set.Rhs) != 1 || len(set.Lhs) < 2 && m.alone(set.Rhs[0]) == nil || !isErrorType(m.lhsType(set.Lhs[len(set.Lhs)-1])) {
		return Node{}, false
	}
	values := set.Lhs[:len(set.Lhs)-1]
	id, _ := set.Lhs[len(values)].(*ast.Ident)
	test, _ := ast.Unparen(check.Cond).(*ast.BinaryExpr)
	call, _ := set.Rhs[0].(*ast.CallExpr)
	if id == nil || id.Name == "_" || test == nil || test.Op != token.NEQ || call == nil || !m.c.info.Types[test.Y].IsNil() {
		return Node{}, false
	}
	failed := m.c.info.ObjectOf(id)
	if seen, ok := test.X.(*ast.Ident); !ok || m.c.info.ObjectOf(seen) != failed {
		return Node{}, false
	}
	if !m.leaves(check.Body.List) {
		no("an error that is handled and then forgotten")
	}
	for _, x := range values {
		if to, ok := x.(*ast.Ident); !ok {
			no("a result with an error put into an element")
		} else if o := m.c.info.ObjectOf(to); o != nil && to.Name != "_" {
			ast.Inspect(check.Body, func(n ast.Node) bool {
				if x, ok := n.(*ast.Ident); ok && m.c.info.ObjectOf(x) == o && !m.onlyReturned(check.Body, x) {
					no("a result used although there was an error")
				}
				return true
			})
		}
	}
	value := m.expr(call)
	var to Node
	targets := []Node{}
	if len(values) == 0 {
		to = node("skip", "", "")
	} else if len(values) == 1 {
		to = m.target(values[0], set.Tok)
	} else {
		to = node("new", m.fresh("got"), value.T)
		targets = append(targets, node("name", to.V, value.T))
		for _, x := range values {
			targets = append(targets, m.target(x, set.Tok))
		}
	}
	m.nonnil[failed] = true
	handler := m.block(check.Body.List)
	delete(m.nonnil, failed)
	made := node("try", "", value.T, to, value, handler)
	if len(values) > 1 {
		if check.Else != nil {
			no("several results with an else")
		}
		return node("seq", "", "", made, node("split", "", value.T, targets...)), true
	}
	if check.Else != nil {
		return node("seq", "", "", made, m.statement(check.Else)), true
	}
	return made, true
}

// onlyReturned: x is the value beside an error in a return, which the caller never sees.
func (m *maker) onlyReturned(body *ast.BlockStmt, x *ast.Ident) bool {
	found := false
	ast.Inspect(body, func(n ast.Node) bool {
		if r, ok := n.(*ast.ReturnStmt); ok && len(r.Results) >= 2 && !m.c.info.Types[r.Results[len(r.Results)-1]].IsNil() {
			for _, y := range r.Results[:len(r.Results)-1] {
				if y == x {
					found = true
				}
			}
		}
		return true
	})
	return found
}

// leaves: the statements never run on into what follows them.
func (m *maker) leaves(list []ast.Stmt) bool {
	if len(list) == 0 {
		return false
	}
	switch s := list[len(list)-1].(type) {
	case *ast.ReturnStmt:
		return true
	case *ast.BranchStmt:
		return s.Tok == token.CONTINUE || s.Tok == token.BREAK
	case *ast.ExprStmt:
		if c, ok := s.X.(*ast.CallExpr); ok {
			id, ok := c.Fun.(*ast.Ident)
			return ok && id.Name == "panic" && m.c.info.Types[c.Fun].IsBuiltin()
		}
	case *ast.IfStmt:
		other, ok := s.Else.(*ast.BlockStmt)
		return ok && m.leaves(s.Body.List) && m.leaves(other.List)
	}
	return false
}

func (m *maker) lhsType(e ast.Expr) types.Type {
	if id, ok := e.(*ast.Ident); ok {
		if o := m.c.info.ObjectOf(id); o != nil {
			return o.Type()
		}
		return nil
	}
	return m.typeOf(e)
}

// target is what an assignment sets: `new` declares, `skip` is the blank name.
func (m *maker) target(e ast.Expr, tok token.Token) Node {
	if id, ok := ast.Unparen(e).(*ast.Ident); ok {
		if id.Name == "_" {
			return node("skip", "", "")
		}
		if o := m.c.info.Defs[id]; o != nil && tok == token.DEFINE {
			k := m.c.blood(o.Type())
			if m.firm[o] {
				k = "pointer " + strings.TrimPrefix(k, "maybe ")
			}
			if k == "" || k == "error" {
				no("a variable of type %s", types.TypeString(o.Type(), func(p *types.Package) string { return p.Name() }))
			}
			return node("new", m.name(o), k)
		}
		if isPointerType(m.typeOf(id)) {
			no("a pointer that is set again")
		}
	}
	m.notOwn(e)
	return m.expr(e)
}

func (m *maker) returned(s *ast.ReturnStmt) Node {
	count := len(m.results)
	if m.fails {
		count--
	}
	give := func(values []Node) Node {
		if len(values) == 1 {
			return node("return", "", "", values[0])
		}
		return node("return", "several", "", values...)
	}
	if len(s.Results) == 0 {
		if len(m.results) == 0 {
			return node("return", "", "")
		}
		values := []Node{}
		for _, v := range m.results {
			if m.fails || v.Name() == "" || v.Name() == "_" {
				no("a bare return")
			}
			values = append(values, node("name", m.name(v), m.c.blood(v.Type())))
		}
		if len(values) == 0 {
			no("a bare return")
		}
		return give(values)
	}
	if m.fails && count == 0 {
		if call := m.alone(s.Results[0]); call != nil {
			return node("block", "", "", node("run", "", "", m.expr(call)), node("return", "", ""))
		}
	}
	if len(s.Results) == 1 && len(m.results) > 1 { // return f(), which has the same results
		return node("return", map[bool]string{true: "error"}[m.fails], "", m.expr(s.Results[0]))
	}
	if m.fails && m.failure(s.Results[count]) {
		for _, x := range s.Results[:count] {
			if !m.harmless(x) {
				no("a value that may panic beside an error")
			}
		}
		return node("fail", "error", "")
	}
	if count == 0 {
		return node("return", "", "")
	}
	values := []Node{}
	for i, x := range s.Results[:count] {
		if isPointerType(m.results[i].Type()) {
			values = append(values, m.optional(x, m.c.blood(m.results[i].Type())))
		} else if t := m.c.blood(m.results[i].Type()); m.c.info.Types[x].IsNil() && strings.HasPrefix(t, "Vec<") {
			values = append(values, node("zero", "", t)) // JSON has no nil slices, only empty ones
		} else {
			values = append(values, m.one(x))
		}
	}
	return give(values)
}

// optional is a pointer that is given back, which may be nil.
func (m *maker) optional(e ast.Expr, t string) Node {
	if m.c.info.Types[e].IsNil() {
		return node("zero", "", t)
	}
	n := m.one(e)
	if strings.HasPrefix(n.T, "pointer ") {
		return node("some", "", t, n)
	}
	return n
}

func (m *maker) statement(s ast.Stmt) Node {
	switch s := s.(type) {
	case *ast.BlockStmt:
		return m.block(s.List)
	case *ast.EmptyStmt:
		return node("seq", "", "")
	case *ast.ReturnStmt:
		return m.returned(s)
	case *ast.DeclStmt:
		return m.declared(s)
	case *ast.AssignStmt:
		return m.assigned(s)
	case *ast.IncDecStmt:
		m.notOwn(s.X)
		to := m.expr(s.X)
		one := "1"
		if to.T == "f64" || to.T == "f32" {
			one = "1.0"
		}
		return node("change", s.Tok.String()[:1], "", to, node("const", one, to.T))
	case *ast.ExprStmt:
		return m.effect(s)
	case *ast.BranchStmt:
		if s.Label != nil || s.Tok != token.BREAK && s.Tok != token.CONTINUE {
			no("a jump to a label")
		}
		if s.Tok == token.BREAK && m.breaks[len(m.breaks)-1] == "switch" {
			no("a break out of a switch")
		}
		return node(s.Tok.String(), "", "")
	case *ast.IfStmt:
		if s.Init != nil {
			bare := *s
			bare.Init = nil
			if made, ok := m.attempt(s.Init, &bare); ok {
				return node("block", "", "", made)
			}
			return node("block", "", "", m.statement(s.Init), m.statement(&bare))
		}
		if value, ok := m.known(s.Cond); ok {
			if value {
				return m.block(s.Body.List)
			}
			if s.Else == nil {
				return node("seq", "", "")
			}
			return m.statement(s.Else)
		}
		test, body, other := m.expr(s.Cond), m.block(s.Body.List), node("block", "", "")
		if s.Else != nil {
			other = m.statement(s.Else)
			if other.K != "block" {
				other = node("block", "", "", other)
			}
		}
		return node("if", "", "", test, body, other)
	case *ast.ForStmt:
		return m.loop(s)
	case *ast.RangeStmt:
		return m.ranged(s)
	case *ast.SwitchStmt:
		return m.choice(s)
	case *ast.LabeledStmt:
		no("a label")
	case *ast.DeferStmt:
		no("defer")
	case *ast.TypeSwitchStmt:
		no("a type switch")
	}
	no("%T", s)
	return Node{}
}

func (m *maker) declared(s *ast.DeclStmt) Node {
	d := s.Decl.(*ast.GenDecl)
	out := []Node{}
	if d.Tok == token.CONST {
		return node("seq", "", "") // every use has its value
	}
	if d.Tok != token.VAR {
		no("a type declared inside")
	}
	for _, one := range d.Specs {
		v := one.(*ast.ValueSpec)
		if len(v.Values) > 0 && len(v.Values) != len(v.Names) {
			no("several results at once")
		}
		for i, id := range v.Names {
			if id.Name == "_" {
				no("a blank variable")
			}
			to := m.target(id, token.DEFINE)
			value := node("zero", "", to.T)
			if len(v.Values) > 0 && !m.c.info.Types[v.Values[i]].IsNil() {
				value = m.one(v.Values[i])
			}
			out = append(out, node("set", "", "", to, value))
		}
	}
	return node("seq", "", "", out...)
}

func (m *maker) assigned(s *ast.AssignStmt) Node {
	if s.Tok != token.ASSIGN && s.Tok != token.DEFINE {
		op := strings.TrimSuffix(s.Tok.String(), "=")
		return node("change", op, "", m.target(s.Lhs[0], s.Tok), m.one(s.Rhs[0]))
	}
	if call, ok := ast.Unparen(s.Rhs[0]).(*ast.CallExpr); ok && len(s.Rhs) == 1 && len(s.Lhs) > 1 {
		if results, ok := m.typeOf(call).(*types.Tuple); ok && !isErrorType(results.At(results.Len()-1).Type()) {
			parts := []Node{m.expr(call)}
			for _, x := range s.Lhs {
				parts = append(parts, m.target(x, s.Tok))
			}
			return node("split", "", parts[0].T, parts...)
		}
	}
	if len(s.Lhs) == 2 && len(s.Rhs) == 1 {
		return m.pair(s)
	}
	if len(s.Lhs) != len(s.Rhs) {
		no("several results at once")
	}
	targets, values := []Node{}, []Node{}
	for i := range s.Lhs {
		if m.c.info.Types[s.Rhs[i]].IsNil() {
			values = append(values, node("zero", "", m.kind(s.Lhs[i])))
		} else {
			values = append(values, m.one(s.Rhs[i]))
		}
	}
	for i := range s.Lhs {
		targets = append(targets, m.target(s.Lhs[i], s.Tok))
	}
	if len(targets) == 1 {
		return node("set", "", "", targets[0], values[0])
	}
	return node("sets", "", "", append(targets, values...)...)
}

// pair reads the two-valued forms that aren't followed by an error check.
func (m *maker) pair(s *ast.AssignStmt) Node {
	if at, ok := ast.Unparen(s.Rhs[0]).(*ast.IndexExpr); ok {
		on := m.expr(at.X)
		return node("lookup", "", "", m.target(s.Lhs[0], s.Tok), m.target(s.Lhs[1], s.Tok), on, m.expr(at.Index))
	}
	call, ok := s.Rhs[0].(*ast.CallExpr)
	blank, is := s.Lhs[1].(*ast.Ident)
	if ok && is && blank.Name == "_" {
		if f := m.function(call); f != nil && f.FullName() == "strconv.Atoi" {
			return node("set", "", "", m.target(s.Lhs[0], s.Tok), node("call", "strconv.Atoi, _", "i64", m.all(call.Args)...))
		}
		no("a result kept although its error is ignored")
	}
	no("a second result that isn't checked at once")
	return Node{}
}

// effect is a call made for what it does.
func (m *maker) effect(s *ast.ExprStmt) Node {
	call, ok := s.X.(*ast.CallExpr)
	if !ok {
		no("a value without a use")
	}
	if id, ok := ast.Unparen(call.Fun).(*ast.Ident); ok && m.c.info.Types[call.Fun].IsBuiltin() {
		switch id.Name {
		case "panic":
			if !m.harmless(call.Args[0]) || m.c.info.Types[call.Args[0]].IsNil() {
				no("a panic with a value that may itself fail")
			}
			return node("fail", "panic", "")
		case "copy", "delete":
			return node("do", id.Name, "", m.all(call.Args)...)
		}
		no("%s() for its effect", id.Name)
	}
	f := m.function(call)
	if f != nil && m.c.bodies[f] != nil {
		if failing(f) {
			no("an error that is ignored")
		}
		return node("run", "", "", m.expr(call))
	}
	if f != nil {
		switch f.FullName() {
		case "sort.Ints", "sort.Strings", "slices.Sort":
			return node("do", "sort", "", m.all(call.Args)...)
		}
		if f.Type().(*types.Signature).Recv() != nil {
			x := ast.Unparen(call.Fun).(*ast.SelectorExpr).X
			if m.c.blood(m.typeOf(x)) == "builder" {
				return node("do", f.Name(), "", append([]Node{m.expr(x)}, m.all(call.Args)...)...)
			}
		}
	}
	no("a call used for its effect")
	return Node{}
}

func (m *maker) inside(what string, list []ast.Stmt) Node {
	m.breaks = append(m.breaks, what)
	made := m.block(list)
	m.breaks = m.breaks[:len(m.breaks)-1]
	return made
}

func (m *maker) loop(s *ast.ForStmt) Node {
	first, last := node("seq", "", ""), node("seq", "", "")
	if s.Init != nil {
		first = m.statement(s.Init)
	}
	test := m.maybe(s.Cond)
	if s.Post != nil {
		last = m.statement(s.Post)
	}
	return node("for", "", "", first, test, last, m.inside("loop", s.Body.List))
}

func (m *maker) ranged(s *ast.RangeStmt) Node {
	step := func(e ast.Expr) Node {
		if e == nil {
			return node("skip", "", "")
		}
		if id, ok := e.(*ast.Ident); s.Tok != token.DEFINE && !(ok && id.Name == "_") {
			no("a loop that sets a variable from outside")
		}
		return m.target(e, token.DEFINE)
	}
	over := m.expr(s.X)
	if strings.HasPrefix(over.T, "Map<") {
		no("a loop over a map, whose order varies")
	}
	return node("range", "", "", over, step(s.Key), step(s.Value), m.inside("loop", s.Body.List))
}

func (m *maker) choice(s *ast.SwitchStmt) Node {
	out := []Node{node("none", "", "")}
	if s.Tag != nil {
		out[0] = m.expr(s.Tag)
	}
	for _, c := range s.Body.List {
		c := c.(*ast.CaseClause)
		if len(c.Body) > 0 {
			if b, ok := c.Body[len(c.Body)-1].(*ast.BranchStmt); ok && b.Tok == token.FALLTHROUGH {
				no("fallthrough")
			}
		}
		what := "case"
		if c.List == nil {
			what = "default"
		}
		out = append(out, node(what, "", "", node("list", "", "", m.all(c.List)...), m.inside("switch", c.Body)))
	}
	made := node("switch", "", "", out...)
	if s.Init != nil {
		return node("block", "", "", m.statement(s.Init), made)
	}
	return made
}

func (m *maker) body(d *ast.FuncDecl) (made Node, problem string) {
	defer func() {
		if why := recover(); why != nil {
			text, ok := why.(untranslatable)
			if !ok {
				panic(why)
			}
			made, problem = node("block", "", ""), string(text)
		}
	}()
	f, ok := m.c.info.Defs[d.Name].(*types.Func)
	if !ok {
		no("a function without a known type")
	}
	signature := f.Type().(*types.Signature)
	vars := []*types.Var{}
	if signature.Recv() != nil {
		vars = append(vars, signature.Recv())
	}
	for i := range signature.Params().Len() {
		vars = append(vars, signature.Params().At(i))
	}
	for i, x := range inputs(d) {
		m.names[vars[i]] = x.name
		m.taken[squeeze(x.name)] = true
		m.taken["arg"+strconv.Itoa(i)] = true
		m.firm[vars[i]] = isPointer(x.kind)
		m.mixed[vars[i]] = !isPointer(x.kind) && slices.Contains(m.c.p.changed(d), i)
	}
	m.firmly(d)
	first := []Node{}
	for i := range signature.Results().Len() {
		v := signature.Results().At(i)
		m.results = append(m.results, v)
		if i == signature.Results().Len()-1 {
			m.fails = isErrorType(v.Type())
		}
		if k := m.c.blood(v.Type()); v.Name() != "" && v.Name() != "_" && k != "error" {
			if k == "" {
				no("a result of an unknown type")
			}
			first = append(first, node("set", "", "", node("new", m.name(v), k), node("zero", "", k)))
		}
	}
	made = m.block(d.Body.List)
	made.A = append(first, made.A...)
	return made, ""
}

// check finds the types of the whole project, once.
func (p *project) check() *checker {
	if p.checked != nil {
		return p.checked
	}
	c := &checker{p: p, std: importer.Default(), done: map[string]*types.Package{},
		bodies: map[*types.Func]*ast.FuncDecl{}, growing: map[*types.Func]bool{}, info: &types.Info{
			Types: map[ast.Expr]types.TypeAndValue{}, Selections: map[*ast.SelectorExpr]*types.Selection{}, Defs: map[*ast.Ident]types.Object{}, Uses: map[*ast.Ident]types.Object{}}}
	for _, k := range p.pkgs {
		rel, _ := filepath.Rel(p.root, k.dir)
		path := p.path
		if rel != "." {
			path += "/" + filepath.ToSlash(rel)
		}
		c.Import(path)
	}
	p.each(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		if o, ok := c.info.Defs[d.Name].(*types.Func); ok {
			c.bodies[o] = d
		}
	})
	p.checked = c
	return c
}

func trees(src string) {
	p := load(src)
	c := p.check()
	reserved := []string{"golang", "std", "paint", "app"}
	for _, k := range p.pkgs {
		reserved = append(reserved, squeeze(k.module))
	}
	out := json.NewEncoder(os.Stdout)
	out.SetEscapeHTML(false)
	p.each(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		m := &maker{c: c, names: map[types.Object]string{}, taken: map[string]bool{}, nonnil: map[types.Object]bool{}, firm: map[types.Object]bool{}, mixed: map[types.Object]bool{}, breaks: []string{""}}
		for _, name := range reserved {
			m.taken[name] = true
		}
		made, problem := m.body(d)
		changes := []string{}
		for _, i := range p.changed(d) {
			changes = append(changes, inputs(d)[i].name)
		}
		gives := ""
		if f, ok := c.info.Defs[d.Name].(*types.Func); ok {
			gives = c.together(f.Type().(*types.Signature).Results())
		}
		out.Encode(map[string]any{"key": k.module + "." + called(d), "problem": problem, "gives": gives, "changes": changes, "body": made})
	})
}
