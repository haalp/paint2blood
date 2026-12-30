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
	"maps"
	"os"
	"path/filepath"
	"reflect"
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
	S string `json:"s,omitempty"`
}

type untranslatable string

// nilValue stands for a nil that isn't in the source.
var nilValue = func() types.TypeAndValue {
	set := token.NewFileSet()
	tv, _ := types.Eval(set, nil, token.NoPos, "nil")
	return tv
}()

func no(why string, args ...any) { panic(untranslatable(fmt.Sprintf(why, args...))) }

func node(k, v, t string, a ...Node) Node {
	if a == nil {
		a = []Node{}
	}
	return Node{K: k, V: v, T: t, A: a}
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
	readers map[*types.Var]bool // see onlyRead
	// The numbers of errors, see which.go, and whether one may hold another and something looks into that.
	codes          map[string]int64
	wraps, unwraps bool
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
	if !ok || v.Pkg() == nil || v.Parent() != v.Pkg().Scope() {
		return false
	}
	path := v.Pkg().Path()
	if path != c.p.path && !strings.HasPrefix(path, c.p.path+"/") {
		return rawError(v.Type()) && !strings.Contains(path, ".") // only the standard library's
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
	inners  map[types.Object]*inner
	lifts   *[]Node
	picks   *picks
	mixed   map[types.Object]bool // arguments that aren't pointers and are given back
	firm    map[types.Object]bool // pointers that are never nil
	breaks  []string              // what an unlabelled break would leave
	decl    *ast.FuncDecl
	void    map[types.Object]bool // pointers that are nil, in what a function does with those
	split   *split
	depth   int
	late    *types.Var                // a named result that the first statement sets
	first   *[]Node                   // the package's tables that the function reads, or nil in one that is written inside
	strip   []*types.Var              // the arguments to hold as bytes, see stripped
	outer   bool                      // it is the function itself that is read, not one inside or a copy
	copying []*ast.FuncDecl           // the functions that are being copied, one for the other
	bytes   map[types.Object]bool     // texts that are held as bytes, in the copy of a function that takes those
	early   *[]Node                   // what goes before the statement that is being read
	counted ast.Expr                  // the first thing that the statement works out: n = copy(xs, ys)
	once    map[types.Object]ast.Expr // what a variable is set to that is never set again
}

// blood is the Blood type for a Go type, or "". Arrays keep their length, because Go copies them.
func (c *checker) blood(t types.Type) string {
	t = types.Unalias(t)
	if coded && (rawError(t) || isPointerType(t) && c.makesError(t)) {
		return "i64"
	}
	if p, ok := t.(*types.Pointer); ok {
		if c.linkTo(p.Elem()) {
			if of := c.record(types.Unalias(p.Elem()).(*types.Named)); of != "" {
				return "link " + of[strings.Index(of, " ")+1:]
			}
			return ""
		}
		if of := c.blood(p.Elem()); of != "" && of != "builder" && of != "error" && !isPointerType(p.Elem()) {
			return "maybe " + of
		}
		return ""
	}
	if named, ok := t.(*types.Named); ok {
		if named.String() == "strings.Builder" || named.String() == "bytes.Buffer" {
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
		if rawError(t) || coded && c.makesError(t) {
			return ""
		}
		if k := c.blood(t); k != "builder" && k != "error" {
			return k
		}
		return ""
	}
	switch t := t.Underlying().(type) {
	case *types.Signature:
		return function(t)
	case *types.Interface:
		if isAny(t) {
			return "i64"
		}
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
		if s, ok := t.Elem().(*types.Struct); ok && s.NumFields() == 0 && (key == "str" || len(key) < 4 && (strings.HasPrefix(key, "i") || strings.HasPrefix(key, "u"))) {
			return "Set<" + key + ">"
		}
		if of != "" && (key == "str" || key == "bool" || len(key) < 4 && (strings.HasPrefix(key, "i") || strings.HasPrefix(key, "u"))) {
			return "Map<" + key + "," + of + ">"
		}
	}
	return ""
}

// isAny: a type for values of every type. An int stands for those.
func isAny(t types.Type) bool {
	i, ok := t.Underlying().(*types.Interface)
	return ok && i.NumMethods() == 0 && i.NumEmbeddeds() == 0
}

// function is the type of a function that can be a value: see given in main.go.
func function(t *types.Signature) string {
	if t.Results().Len() != 1 || t.Variadic() || t.Recv() != nil {
		return ""
	}
	all := []string{}
	for x := range t.Params().Variables() {
		all = append(all, scalars[x.Type().String()])
	}
	name := "fn(" + strings.Join(all, ", ") + ") -> " + scalars[t.Results().At(0).Type().String()]
	if given[name] == "" {
		return ""
	}
	return name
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
	if b, ok := t.Underlying().(*types.Basic); ok && b.Kind() == types.Uintptr {
		return "u64" // the size of something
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
	if coded && rawError(m.c.info.TypeOf(e)) {
		return m.code(e)
	}
	if tv, ok := m.c.info.Types[e]; ok && tv.Value != nil {
		return literal(tv.Value, m.kind(e))
	}
	if value, ok := m.known(e); ok {
		return node("const", strconv.FormatBool(value), "bool")
	}
	if m.compares(e) {
		return node("fn", "golang.compared", "fn(i64, i64) -> i64")
	}
	switch e := e.(type) {
	case *ast.ParenExpr:
		return m.expr(e.X)
	case *ast.Ident:
		o := m.c.info.ObjectOf(e)
		if m.picks != nil && (m.picks.names[o] != "" || o == m.picks.root) {
			no("a comparison that uses positions or the whole list")
		}
		if v, ok := o.(*types.Var); ok {
			if v.Pkg() != nil && v.Parent() == v.Pkg().Scope() {
				return m.table(e, v)
			}
			if m.buffer(e) {
				return node("name", m.name(o), "builder")
			}
			if m.void[o] {
				return node("zero", "", m.kind(e))
			}
			k := m.kind(e)
			if m.bytes[o] {
				return asText(node("name", m.name(o), list))
			}
			if k == "error" {
				no("an error used as a value")
			}
			if of, ok := strings.CutPrefix(k, "maybe "); ok && m.firm[o] {
				k = "pointer " + of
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
		if coded && (rawError(m.c.info.TypeOf(e.X)) || rawError(m.c.info.TypeOf(e.Y))) {
			return m.told(e)
		}
		if isErrorType(m.c.info.TypeOf(e.X)) && !m.c.info.Types[e.Y].IsNil() || isErrorType(m.c.info.TypeOf(e.Y)) && !m.c.info.Types[e.X].IsNil() {
			no("a comparison of errors")
		}
		if a, b := m.bytesOf(e.X), m.bytesOf(e.Y); (a != nil || b != nil) && (e.Op == token.EQL || e.Op == token.NEQ) { // string(a) == string(b)
			side := func(list, text ast.Expr) Node {
				if list == nil {
					return node("convert", "", "Vec<u8>", m.one(text))
				}
				return m.one(list)
			}
			same := node("call", "bytes.Equal", "bool", side(a, e.X), side(b, e.Y))
			if e.Op == token.NEQ {
				return node("not", "", "bool", same)
			}
			return same
		}
		if e.Op == token.EQL || e.Op == token.NEQ {
			if made, ok := m.isTable(e); ok {
				return made
			}
		}
		for i, x := range []ast.Expr{e.X, e.Y} {
			if other := []ast.Expr{e.Y, e.X}[i]; m.c.info.Types[x].IsNil() {
				if t := m.c.blood(m.typeOf(other)); isLink(t) {
					return node("cmp", e.Op.String(), "bool", m.expr(other), node("zero", "", t))
				}
				if isErrorType(m.typeOf(other)) {
					set := m.flag(other)
					if e.Op == token.NEQ {
						set.T = "bool"
						return set
					}
					return node("not", "", "bool", set)
				}
				if isPointerType(m.typeOf(other)) {
					return node("isnil", e.Op.String(), "bool", m.expr(other))
				}
				if at, ok := ast.Unparen(other).(*ast.IndexExpr); ok && strings.HasPrefix(m.kind(at.X), "Map<") && !m.c.p.leavesNil(m.decl) {
					if _, isMap := m.typeOf(other).Underlying().(*types.Map); isMap { // what is there isn't nil
						there := node("has key", "", "bool", m.expr(at.X), m.expr(at.Index))
						if e.Op == token.NEQ {
							return there
						}
						return node("not", "", "bool", there)
					}
				}
				if m.asks(other) {
					return node("cmp", e.Op.String(), "bool", node("call", "len", "i64", m.expr(other)), number(0))
				}
				no("a comparison with nil")
			}
			// `v == nil || ..`, where v can't be nil.
			if value, ok := m.known(x); ok && (e.Op == token.LAND && value || e.Op == token.LOR && !value) {
				return m.expr([]ast.Expr{e.Y, e.X}[i])
			}
		}
		if isPointerType(m.typeOf(e.X)) && !isLink(m.c.blood(m.typeOf(e.X))) {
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
		x, y := m.expr(e.X), m.expr(e.Y)
		if same, ok := compared(e.Op.String(), x, y); ok {
			return same
		}
		return node(k, e.Op.String(), m.kind(e), x, y)
	case *ast.IndexExpr:
		if m.picks != nil && m.alike(e.X, m.picks.list) {
			if id := asIdent(e.Index); id != nil && m.picks.names[m.c.info.ObjectOf(id)] != "" {
				return node("name", m.picks.names[m.c.info.ObjectOf(id)], m.kind(e))
			}
		}
		if strings.HasPrefix(m.kind(e.X), "Set<") {
			no("a value of a set")
		}
		return partOf(node("index", "", m.kind(e), m.expr(e.X), m.expr(e.Index)))
	case *ast.SliceExpr:
		if e.Slice3 && !m.alike(e.Max, e.High) {
			if v := m.c.info.Types[e.Max].Value; v != nil && v.ExactString() == "0" && refers(m.typeOf(e.X)) {
				return node("zero", "", m.kind(e)) // xs[:0:0] has no memory of its own
			}
			// An append to it never writes into xs, but one to a part of a list is refused anyway.
			if v, w := m.c.info.Types[e.Max].Value, m.c.info.Types[e.High].Value; v == nil || w == nil || v.ExactString() != w.ExactString() {
				no("a slice with a capacity")
			}
		}
		how := ""
		if e.Slice3 {
			how = "capped"
		}
		return partOf(node("slice", how, m.kind(e), m.expr(e.X), m.maybe(e.Low), m.maybe(e.High)))
	case *ast.CompositeLit:
		return m.composite(e)
	case *ast.CallExpr:
		return m.call(e)
	case *ast.FuncLit:
		no("a function value")
	case *ast.TypeAssertExpr:
		if e.Type != nil && isAny(m.typeOf(e.X)) && m.typeOf(e.Type).String() == "int" {
			return m.expr(e.X)
		}
	case *ast.StarExpr:
		return m.deref(m.expr(e.X), m.typeOf(e))
	case *ast.SelectorExpr:
		if s := m.c.info.Selections[e]; s != nil && s.Kind() == types.FieldVal {
			n, _ := m.path(e.X, s.Index())
			return n
		}
		if v, ok := m.c.info.Uses[e.Sel].(*types.Var); ok {
			return m.table(e, v)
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
	if p, ok := types.Unalias(m.typeOf(e)).(*types.Pointer); ok { // in a list of pointers & is left out
		return m.pointTo(m.structure(e, m.c.blood(p.Elem())), p.Elem())
	}
	if strings.HasPrefix(k, "struct") || strings.HasPrefix(k, "linked") {
		return m.structure(e, k)
	}
	inner := ""
	switch t := m.typeOf(e).Underlying().(type) {
	case *types.Slice:
		inner = m.c.blood(t.Elem())
	case *types.Array:
		inner = m.c.blood(t.Elem())
	case *types.Map:
		inner = m.c.blood(t.Elem())
	}
	if k == "builder" && len(e.Elts) == 0 {
		return node("zero", "", k)
	}
	parts := []Node{}
	if strings.HasPrefix(k, "Set<") {
		for _, x := range e.Elts {
			parts = append(parts, m.expr(x.(*ast.KeyValueExpr).Key))
		}
		return node("set of", "", k, parts...)
	}
	if len(e.Elts) > 0 && !strings.HasPrefix(k, "Map<") && slices.ContainsFunc(e.Elts, func(x ast.Expr) bool { _, keyed := x.(*ast.KeyValueExpr); return keyed }) {
		return node("list", "", k, m.placed(e, inner)...)
	}
	for _, x := range e.Elts {
		pair, keyed := x.(*ast.KeyValueExpr)
		if keyed != strings.HasPrefix(k, "Map<") {
			no("a literal with positions")
		}
		if keyed {
			parts = append(parts, m.expr(pair.Key), m.value(pair.Value, inner))
		} else {
			parts = append(parts, m.value(x, inner))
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

// placed are the values of a list that says where they are, as in [8]int{2: 1, 4}.
func (m *maker) placed(e *ast.CompositeLit, inner string) []Node {
	out := []Node{}
	if a, ok := m.typeOf(e).Underlying().(*types.Array); ok {
		if a.Len() > 512 {
			no("a literal with positions")
		}
		out = make([]Node, a.Len())
	}
	at := 0
	for _, x := range e.Elts {
		if pair, ok := x.(*ast.KeyValueExpr); ok {
			v := m.c.info.Types[pair.Key].Value
			n, exact := int64(0), false
			if v != nil {
				n, exact = constant.Int64Val(constant.ToInt(v))
			}
			if !exact || n > 512 {
				no("a literal with positions")
			}
			at, x = int(n), pair.Value
		}
		for at >= len(out) {
			out = append(out, Node{})
		}
		out[at] = m.value(x, inner)
		at++
	}
	for i := range out {
		if out[i].K == "" {
			out[i] = node("zero", "", inner)
		}
	}
	return out
}

func (m *maker) all(es []ast.Expr) []Node {
	out := []Node{}
	for _, e := range es {
		out = append(out, m.one(e))
	}
	return out
}

// bytesOf is the list of bytes in string(bytes), or nil.
func (m *maker) bytesOf(e ast.Expr) ast.Expr {
	c, ok := ast.Unparen(e).(*ast.CallExpr)
	if !ok || len(c.Args) != 1 || m.c.info.Types[e].Value != nil || !m.c.info.Types[c.Fun].IsType() || m.c.blood(m.typeOf(c)) != "str" || m.c.blood(m.typeOf(c.Args[0])) != "Vec<u8>" {
		return nil
	}
	return c.Args[0]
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

// inPassing: how much room a list has only says here whether to make some, which a list here does by itself. Nothing is given
// back and no number is kept that it is in, so that nobody can tell that there is never more than is used.
func (m *maker) inPassing() bool {
	return m.decl != nil && m.passes(m.decl, map[types.Object]bool{}, 0)
}

// passes: the same for a function that is handed such numbers, those in `from`.
func (m *maker) passes(d *ast.FuncDecl, from map[types.Object]bool, depth int) bool {
	if d == nil || d.Type.Results != nil || depth > 3 {
		return false
	}
	has := func(e ast.Node) bool {
		found := false
		ast.Inspect(e, func(n ast.Node) bool {
			if id, is := n.(*ast.Ident); is {
				found = found || from[m.c.info.ObjectOf(id)] || id.Name == "cap" && m.c.info.Types[id].IsBuiltin()
			}
			return !found
		})
		return found
	}
	number := func(e ast.Expr) bool { t := m.c.info.TypeOf(e); return has(e) && (t == nil || !refers(t)) }
	ok := true
	for range 3 { // names given on to other names
		ast.Inspect(d.Body, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.AssignStmt:
				for i, to := range n.Lhs {
					if !number(n.Rhs[min(i, len(n.Rhs)-1)]) {
						continue
					}
					id, plain := ast.Unparen(to).(*ast.Ident)
					if !plain || m.c.info.ObjectOf(id) == nil {
						ok = false
						continue
					}
					from[m.c.info.ObjectOf(id)] = true
				}
			case *ast.SliceExpr:
				if call, is := ast.Unparen(n.X).(*ast.CallExpr); is && n.Low == nil && n.High != nil && !has(n.High) && m.room(call) {
					return false // room(2*cap(xs) + n)[:len(xs)]
				}
			case *ast.CompositeLit, *ast.SendStmt, *ast.FuncLit:
				ok = ok && !has(n)
			case *ast.CallExpr:
				if m.c.info.Types[n.Fun].IsType() || m.c.info.Types[n.Fun].IsBuiltin() {
					return true
				}
				to, args := (&leads{c: m.c}).called(n)
				given := map[types.Object]bool{}
				for i, x := range args {
					if number(x) {
						if to == nil || i >= len(m.c.given(to)) || m.c.given(to)[i] == nil {
							ok = false
							return true
						}
						given[m.c.given(to)[i]] = true
					}
				}
				if to == nil && slices.ContainsFunc(n.Args, number) || len(given) > 0 && !m.passes(to, given, depth+1) {
					ok = false
				}
			}
			return true
		})
	}
	return ok
}

// regrows reads `if cap(x)-len(x) < n { y := make([]T, len(x), ..); copy(y, x); x = y }`, which leaves what is in x as it is.
func (m *maker) regrows(s *ast.IfStmt) bool {
	if s.Init != nil || s.Else != nil || len(s.Body.List) != 3 || !m.harmless2(s.Cond) {
		return false
	}
	made, ok := s.Body.List[0].(*ast.AssignStmt)
	if !ok || made.Tok != token.DEFINE || len(made.Lhs) != 1 {
		return false
	}
	call, ok := made.Rhs[0].(*ast.CallExpr)
	if !ok || asIdent(call.Fun) == nil || asIdent(call.Fun).Name != "make" || !m.c.info.Types[call.Fun].IsBuiltin() || len(call.Args) != 3 {
		return false
	}
	size, ok := call.Args[1].(*ast.CallExpr)
	if !ok || asIdent(size.Fun) == nil || asIdent(size.Fun).Name != "len" || !m.c.info.Types[size.Fun].IsBuiltin() {
		return false
	}
	x, y := size.Args[0], made.Lhs[0]
	does, ok := s.Body.List[1].(*ast.ExprStmt)
	if !ok {
		return false
	}
	copies, ok := does.X.(*ast.CallExpr)
	if !ok || asIdent(copies.Fun) == nil || asIdent(copies.Fun).Name != "copy" || !m.alike(copies.Args[0], y) || !m.alike(copies.Args[1], x) {
		return false
	}
	back, ok := s.Body.List[2].(*ast.AssignStmt)
	return ok && back.Tok == token.ASSIGN && len(back.Lhs) == 1 && m.alike(back.Lhs[0], x) && m.alike(back.Rhs[0], y)
}

// harmless2: the same as harmless, where cap() is asked too.
func (m *maker) harmless2(e ast.Expr) bool {
	b, ok := ast.Unparen(e).(*ast.BinaryExpr)
	if ok {
		return b.Op != token.QUO && b.Op != token.REM && m.harmless2(b.X) && m.harmless2(b.Y)
	}
	if c, ok := ast.Unparen(e).(*ast.CallExpr); ok && asIdent(c.Fun) != nil && asIdent(c.Fun).Name == "cap" && m.c.info.Types[c.Fun].IsBuiltin() {
		return m.harmless(c.Args[0])
	}
	return m.harmless(e)
}

// room: the function only makes a list of this length.
func (m *maker) room(e *ast.CallExpr) bool {
	f := m.function(e)
	if f == nil || m.c.bodies[f] == nil || m.c.bodies[f].Recv != nil || len(m.c.bodies[f].Body.List) != 1 || len(e.Args) != 1 {
		return false
	}
	back, ok := m.c.bodies[f].Body.List[0].(*ast.ReturnStmt)
	if !ok || len(back.Results) != 1 {
		return false
	}
	made, ok := back.Results[0].(*ast.CallExpr)
	return ok && asIdent(made.Fun) != nil && asIdent(made.Fun).Name == "make" && m.c.info.Types[made.Fun].IsBuiltin() && len(made.Args) == 2 && asIdent(made.Args[1]) != nil
}

// spread is f(g()), where g gives several numbers or texts: those get names.
func (m *maker) spread(e *ast.CallExpr, several *types.Tuple) Node {
	call, names := *e, []string{}
	call.Args = nil
	for i := range several.Len() {
		t := several.At(i).Type()
		if m.c.blood(t) == "" || isErrorType(t) || refers(t) {
			no("%d results used at once", several.Len())
		}
		id, v := ast.NewIdent("given"), types.NewVar(e.Pos(), nil, "given", t)
		m.c.info.Uses[id], m.c.info.Types[id] = v, types.TypeAndValue{Type: t}
		call.Args = append(call.Args, id)
		names = append(names, m.name(v))
	}
	given := m.expr(e.Args[0])
	made := m.call(&call)
	return node("spread", strings.Join(names, " "), made.T, given, made)
}

// compares: e is cmp.Compare for int, as a value.
func (m *maker) compares(e ast.Expr) bool {
	x, _ := indexed(ast.Unparen(e))
	s, ok := x.(*ast.SelectorExpr)
	if !ok {
		return false
	}
	g, ok := m.c.info.Uses[s.Sel].(*types.Func)
	return ok && g.FullName() == "cmp.Compare" && m.c.blood(m.typeOf(e)) == "fn(i64, i64) -> i64"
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
			to := types.Unalias(m.typeOf(e)).(*types.Pointer).Elem()
			if m.c.blood(to) == "" {
				no("a value of type %s", to)
			}
			return m.pointTo(node("zero", "", m.c.blood(to)), to)
		case "make":
			return node("make", "", m.kind(e), m.all(e.Args[1:])...)
		case "cap":
			if !m.inPassing() {
				no("cap()")
			}
			name = "len"
		case "copy":
			if m.early == nil || m.counted != e {
				no("copy() inside an expression")
			}
			to, from := m.one(e.Args[0]), m.one(e.Args[1])
			if changing(to) || changing(from) {
				no("copy() inside an expression")
			}
			count := m.fresh("count")
			*m.early = append(*m.early, node("set", "", "", node("new", count, "i64"), node("call", "min", "i64", node("call", "len", "i64", to), node("call", "len", "i64", from))), node("do", "copy", "", to, from))
			return node("name", count, "i64")
		case "panic", "delete", "clear":
			no("%s() inside an expression", name)
		case "append":
			if e.Ellipsis.IsValid() {
				name = "append..."
			}
			if m.c.info.Types[e.Args[0]].IsNil() {
				no("append to nil")
			}
			if s, ok := m.typeOf(e).Underlying().(*types.Slice); ok && !e.Ellipsis.IsValid() {
				out := []Node{m.one(e.Args[0])}
				for _, x := range e.Args[1:] {
					out = append(out, m.value(x, m.c.blood(s.Elem())))
				}
				return node("call", name, m.kind(e), out...)
			}
		}
		return node("call", name, m.kind(e), m.all(e.Args)...)
	}
	if len(e.Args) == 1 {
		if several, ok := m.typeOf(e.Args[0]).(*types.Tuple); ok {
			return m.spread(e, several)
		}
	}
	f := m.function(e)
	if f == nil {
		if id := asIdent(ast.Unparen(e.Fun)); id != nil {
			if g := m.inners[m.c.info.ObjectOf(id)]; g != nil {
				return m.callInner(g, m.givenTo(g, e.Args))
			}
		}
		if strings.HasPrefix(m.c.blood(m.typeOf(e.Fun)), "fn(") {
			return node("apply", "", m.kind(e), append([]Node{m.expr(e.Fun)}, m.all(e.Args)...)...)
		}
		no("a call to a function value")
	}
	signature := f.Type().(*types.Signature)
	d := m.c.bodies[f]
	if coded && d == nil {
		if made, ok := m.asked(e, f); ok {
			return made
		}
		if n := signature.Results().Len(); n > 0 && rawError(signature.Results().At(n-1).Type()) {
			no("an error of %s", f.Name())
		}
	}
	if signature.Recv() != nil && d == nil {
		s, ok := ast.Unparen(e.Fun).(*ast.SelectorExpr)
		if ok {
			if made, ok := m.matched(e, s, f); ok {
				return made
			}
			if size, little := byteOrder(f); size != "" && len(e.Args) == 1 {
				return node("call", "binary.read", m.kind(e), m.one(e.Args[0]), node("const", size, "i64"), node("const", little, "bool"))
			}
		}
		if !ok || !m.builder(s.X) {
			no("the method %s", f.Name())
		}
		t := ""
		if signature.Results().Len() == 1 {
			t = m.kind(e)
		}
		return node("method", f.Name(), t, append([]Node{m.expr(s.X)}, m.all(e.Args)...)...)
	}
	if made, ok := m.typeOf(e.Fun).(*types.Signature); ok {
		signature = made // with the types it is called for
	}
	t := m.c.together(signature.Results())
	if t == "" || t == "()" && d == nil {
		no("a call to %s", f.Name())
	}
	path := f.Pkg().Path()
	if path == m.c.p.path || strings.HasPrefix(path, m.c.p.path+"/") {
		module := m.c.moduleOf(f)
		kind := "own"
		if m.c.grows(f) {
			kind = "own!" // it may write past the end of an argument
		}
		if d == nil {
			no("a call to %s", f.Name())
		}
		before := m.split
		m.split = nil
		if m.c.p.extra[d] {
			if failing(f) {
				no("a call to %s", f.Name())
			}
			m.split = before
			return m.copied(d, e, "")
		}
		if coded && (m.c.errorful(f) || signature.Results().Len() > 0 && rawError(signature.Results().At(signature.Results().Len()-1).Type())) {
			m.split = before
			return m.copied(d, e, "_which")
		}
		if made, ok := m.carried(d, e); ok {
			m.split = before
			return made
		}
		args := m.arguments(e, d)
		apart := m.split
		m.split = before
		if made, ok := m.bytewise(d, args); ok && apart == nil {
			return made
		}
		if last := len(inputs(d)) - 1; signature.Variadic() && !e.Ellipsis.IsValid() {
			of := m.c.blood(signature.Params().At(signature.Params().Len() - 1).Type())
			if of == "" {
				no("a call to %s", f.Name())
			}
			args = append(args[:last:last], node("list", "", of, args[last:]...))
		}
		if m.c.inHeap(f) {
			how := "r"
			if m.c.p.effectsOf(d).linked || len(m.c.p.effectsOf(d).deep) > 0 {
				how = "w"
			}
			what := ""
			if m.c.plainLinks(f) {
				what = "plain"
			}
			args = append(args, node("heap", how, what))
		}
		made := node(kind, module+"."+called(d), t, args...)
		// Which of its arguments the result may share memory with, and whether what is behind links.
		for i := range args {
			if i > 62 || m.c.p.gives[d].all()&(1<<i) != 0 {
				made.S += fmt.Sprintf(" %d ", i)
			}
		}
		for i := range args {
			if i < 63 && m.c.p.keeps[d]&(1<<i) == 0 {
				made.S += fmt.Sprintf("-%d-", i) // it isn't kept in any other
			}
		}
		for _, i := range m.c.p.changed(d) {
			if !m.c.p.effectsOf(d).deep[i] {
				made.S += fmt.Sprintf("~%d~", i) // it only sets plain fields of it
			}
		}
		for _, i := range m.c.p.changed(d) {
			if all := m.c.p.effectsOf(d).sets[i]; len(all) > 0 && !all["any"] {
				made.S += fmt.Sprintf("=%d:%s=", i, strings.Join(slices.Sorted(maps.Keys(all)), "|")) // it only sets fields of these
			}
		}
		if m.c.p.gives[d].all()&behind != 0 {
			made.S += "links"
		}
		if m.c.inserts(d) {
			made.S += "inserts"
		}
		if !m.c.p.replaces(d) {
			made.S += "inplace"
		}
		if !m.c.p.cuts(d) {
			made.S += "whole"
		}
		if m.c.p.leavesNil(d) {
			made.S += "nilmap"
		}
		if apart != nil {
			made = m.either(apart, d, args, made)
		} else if slices.ContainsFunc(args, func(x Node) bool { return x.K == "lend" && x.A[0].K == "there" && x.A[0].A[0].K == "zero" }) {
			made = node("there", "", t, node("zero", "", "maybe "+t)) // it looks at what a nil pointer leads to
		}
		if of, ok := strings.CutPrefix(t, "maybe "); ok && m.c.p.sure(m.c, d) {
			return node("there", "", "pointer "+of, made)
		}
		return made
	}
	if made, ok := m.special(e, f, t); ok {
		return made
	}
	if e.Ellipsis.IsValid() {
		no("a call with ...")
	}
	if path == "fmt" && slices.ContainsFunc(e.Args, func(x ast.Expr) bool { return ownFormat(m.typeOf(x)) }) {
		no("a value that formats itself")
	}
	return m.library(f, t, m.all(e.Args))
}

// givenTo are the arguments of a call of a function written inside this one.
func (m *maker) givenTo(f *inner, args []ast.Expr) []Node {
	s, out := m.typeOf(f.lit).(*types.Signature), []Node{}
	for i, x := range args {
		if i >= s.Params().Len() {
			no("a function inside with any number of arguments")
		}
		t := m.c.blood(s.Params().At(i).Type())
		if t != "" && isPointerType(s.Params().At(i).Type()) && !isLink(t) {
			no("a pointer given to a function inside")
		}
		out = append(out, m.value(x, t))
	}
	return out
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

func isErrorType(t types.Type) bool { return !coded && rawError(t) }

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

// fields are what an error of the project's own type is made of, or nil for another error.
func fields(e ast.Expr) []ast.Expr {
	if u, ok := e.(*ast.UnaryExpr); ok && u.Op == token.AND {
		e = u.X
	}
	made, ok := e.(*ast.CompositeLit)
	if !ok {
		return nil
	}
	out := []ast.Expr{}
	for _, x := range made.Elts {
		if pair, ok := x.(*ast.KeyValueExpr); ok {
			x = pair.Value
		}
		out = append(out, x)
	}
	return out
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
	if t := m.c.info.TypeOf(e); t != nil && !types.IsInterface(t) && m.c.info.Types[e].Value != nil {
		return true // a constant of a type of its own
	}
	made := e
	if u, ok := e.(*ast.UnaryExpr); ok && u.Op == token.AND {
		made = u.X
	}
	if _, ok := made.(*ast.CompositeLit); ok && m.harmless(e) {
		return true // a value of the project's own error type
	}
	if c, ok := e.(*ast.CallExpr); ok {
		if m.words(c) && m.harmless(e) {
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
				if made, ok := m.tried(list[i], check); ok {
					out = append(out, made)
					i++
					continue
				}
			}
		}
		made := m.statement(list[i])
		if (made.K == "set" || made.K == "change") && nowhere(made.A[0]) || made.K == "sets" && slices.ContainsFunc(made.A[:len(made.A)/2], nowhere) {
			// Setting something in what a nil pointer leads to panics, and nothing comes after that.
			return node("block", "", "", append(out, node("fail", "panic", ""))...)
		}
		out = append(out, made)
	}
	return node("block", "", "", out...)
}

func nowhere(n Node) bool {
	return n.K == "there" && n.A[0].K == "zero" || (n.K == "field" || n.K == "index") && nowhere(n.A[0])
}

// tried is attempt where that is certain. Otherwise the error may still be kept as a value.
func (m *maker) tried(first ast.Stmt, check *ast.IfStmt) (made Node, ok bool) {
	count := len(*m.lifts)
	defer func() {
		if why := recover(); why != nil {
			if _, is := why.(untranslatable); !is {
				panic(why)
			}
			if set := first.(*ast.AssignStmt); m.c.info.Types[set.Rhs[0]].Type == nil {
				panic(why)
			}
			*m.lifts = (*m.lifts)[:count]
			for _, f := range m.inners {
				f.node, f.busy = nil, false
			}
			made, ok = Node{}, false
		}
	}()
	return m.attempt(first, check)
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
			if of, ok := strings.CutPrefix(k, "maybe "); ok && m.firm[o] {
				k = "pointer " + of
			}
			if m.buffer(id) {
				k = "builder"
			}
			if k == "" {
				no("a variable of type %s", types.TypeString(o.Type(), func(p *types.Package) string { return p.Name() }))
			}
			return node("new", m.name(o), k)
		}
		if m.firm[m.c.info.ObjectOf(id)] && !isLink(m.c.blood(m.typeOf(id))) {
			no("a pointer that is set again")
		}
		if v, ok := m.c.info.ObjectOf(id).(*types.Var); ok && isErrorType(v.Type()) && v.Pkg() != nil && v.Parent() != v.Pkg().Scope() {
			return node("name", m.name(v), "error")
		}
	}
	if id := asIdent(e); id != nil && m.late != nil && m.c.info.ObjectOf(id) == m.late {
		m.late = nil
		return node("new", m.name(m.c.info.ObjectOf(id)), m.kind(id))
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
	if coded && m.fails {
		return m.gave(s, give)
	}
	if len(s.Results) == 0 {
		if len(m.results) == 0 {
			return node("return", "", "")
		}
		values := []Node{}
		for _, v := range m.results {
			if v.Name() == "" || v.Name() == "_" {
				no("a bare return")
			}
			values = append(values, node("name", m.name(v), m.c.blood(v.Type())))
		}
		if m.fails {
			test := values[len(values)-1]
			test.T = "bool"
			values = values[:len(values)-1]
			last := node("return", "", "")
			if len(values) > 0 {
				last = give(values)
			}
			return node("block", "", "", node("if", "", "", test, node("block", "", "", node("fail", "error", "")), node("block", "", "")), last)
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
	if b, ok := ast.Unparen(s.Results[0]).(*ast.BinaryExpr); ok && (b.Op == token.EQL || b.Op == token.NEQ) && m.c.info.Types[b.Y].IsNil() {
		if call := m.alone(b.X); call != nil { // return f() == nil, for an error
			name := m.fresh("wrong")
			set := node("name", name, "bool")
			if b.Op == token.EQL {
				set = node("not", "", "bool", set)
			}
			return node("block", "", "", node("caught", "", "()", node("new", name, "error"), node("skip", "", ""), m.expr(call)), give([]Node{set}))
		}
	}
	if len(s.Results) == 1 && len(m.results) > 1 { // return f(), which has the same results
		return node("return", map[bool]string{true: "error"}[m.fails], "", m.expr(s.Results[0]))
	}
	if m.fails && !m.sureError(s.Results[count]) {
		// The error is only known when this runs.
		test := m.flag(s.Results[count])
		test.T = "bool"
		plain := *s
		plain.Results = append(slices.Clone(s.Results[:count]), ast.NewIdent("nil"))
		for i, x := range s.Results[:count] {
			if m.harmless(x) {
				continue
			}
			// It is worked out before, also when there is an error.
			t := m.c.blood(m.results[i].Type())
			if m.early == nil || refers(m.results[i].Type()) || t == "" {
				no("a value that may panic beside an error")
			}
			id, v := ast.NewIdent("kept"), types.NewVar(x.Pos(), nil, "kept", m.results[i].Type())
			m.c.info.Uses[id], m.c.info.Types[id] = v, types.TypeAndValue{Type: v.Type()}
			value := m.one(x)
			*m.early = append(*m.early, node("set", "", "", node("new", m.name(v), t), value))
			plain.Results[i] = id
		}
		m.c.info.Types[plain.Results[count]] = nilValue
		return node("block", "", "", node("if", "", "", test, node("block", "", "", node("fail", "error", "")), node("block", "", "")), m.returned(&plain))
	}
	if m.fails {
		// What is given beside an error, or put into its words, is only looked at when it may panic.
		risky, last := slices.Clone(s.Results[:count]), ast.Unparen(s.Results[count])
		if c, ok := last.(*ast.CallExpr); ok && m.words(c) {
			risky = append(risky, c.Args...)
		} else if parts := fields(last); parts != nil {
			risky = append(risky, parts...)
		} else if !m.failure(last) {
			risky = nil
			last = nil
		}
		if last != nil {
			out := []Node{}
			for _, x := range risky {
				if !m.harmless(x) {
					out = append(out, node("run", "", "", m.one(x)))
				}
			}
			if len(out) == 0 {
				return node("fail", "error", "")
			}
			return node("seq", "", "", append(out, node("fail", "error", ""))...)
		}
	}
	if count == 0 {
		return node("return", "", "")
	}
	values := []Node{}
	for i, x := range s.Results[:count] {
		if isPointerType(m.results[i].Type()) && !(coded && m.c.makesError(m.results[i].Type())) {
			values = append(values, m.optional(x, m.c.blood(m.results[i].Type())))
		} else if t := m.c.blood(m.results[i].Type()); m.c.info.Types[x].IsNil() && (strings.HasPrefix(t, "Vec<") || strings.HasPrefix(t, "Map<") || strings.HasPrefix(t, "Set<")) {
			nothing := node("zero", "", t) // JSON has no nil slices and maps, only empty ones
			nothing.S = "read"
			values = append(values, nothing)
		} else if coded && (rawError(m.results[i].Type()) || m.c.makesError(m.results[i].Type())) {
			values = append(values, m.code(x))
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
	if u, ok := ast.Unparen(e).(*ast.UnaryExpr); ok && u.Op == token.AND && m.ends(u.X) {
		n := m.pointTo(m.expr(u.X), m.typeOf(u.X)) // nothing can reach it by its own name any more
		if strings.HasPrefix(t, "maybe ") {
			return node("some", "", t, n)
		}
		return n
	}
	return m.value(e, t)
}

// statement is one statement, after what it needs worked out before.
func (m *maker) statement(s ast.Stmt) Node {
	before := m.early
	defer func() { m.early = before }()
	m.early = nil
	switch s := s.(type) {
	case *ast.ExprStmt:
		m.early = &[]Node{}
	case *ast.AssignStmt:
		m.early = &[]Node{}
		if len(s.Rhs) == 1 && (asIdent(s.Lhs[0]) != nil || m.harmless(s.Lhs[0])) {
			m.counted = s.Rhs[0]
		}
	case *ast.ReturnStmt:
		m.early = &[]Node{}
		if len(s.Results) > 0 && !slices.ContainsFunc(s.Results[1:], func(x ast.Expr) bool { return !m.c.info.Types[x].IsNil() && m.c.info.Types[x].Value == nil }) {
			m.counted = s.Results[0]
		}
	}
	made := m.stated(s)
	if m.early == nil {
		return made
	}
	made = m.apart(made)
	if len(*m.early) == 0 {
		return made
	}
	return node("seq", "", "", append(*m.early, made)...)
}

// apart works out the numbers and texts for a call before it, when they read what the call changes: x.Remove(x.Size() - 1).
func (m *maker) apart(n Node) Node {
	at := map[string]int{"run": 0, "return": 0, "split": 0, "set": 1, "try": 1, "caught": 2}
	i, ok := at[n.K]
	if !ok || i >= len(n.A) || n.K == "return" && len(n.A) > 1 {
		return n
	}
	call, other := n.A[i], Node{}
	if call.K == "or nil" && len(call.A) == 2 { // the same call for a pointer that is nil
		call, other = call.A[0], call.A[1]
	}
	if !strings.HasPrefix(call.K, "own") || !slices.ContainsFunc(call.A, func(x Node) bool { return x.K == "lend" }) {
		return n
	}
	for _, x := range call.A {
		if x.K == "heap" || x.K != "lend" && changing(x) || x.K == "lend" && len(x.A) > 0 && changing(x.A[0]) {
			return n
		}
	}
	args, others := slices.Clone(call.A), slices.Clone(other.A)
	for j, x := range args {
		if x.K == "lend" || x.K == "const" || x.K == "name" || !slices.Contains([]string{"i64", "i32", "u64", "u8", "f64", "bool", "str"}, x.T) {
			continue
		}
		name := m.fresh("first")
		*m.early = append(*m.early, node("set", "", "", node("new", name, x.T), x))
		args[j] = node("name", name, x.T)
		for k := range others {
			if reflect.DeepEqual(others[k], x) {
				others[k] = args[j]
			}
		}
	}
	n.A = slices.Clone(n.A)
	call.A, other.A = args, others
	if other.K != "" {
		call = node("or nil", n.A[i].V, n.A[i].T, call, other)
	}
	n.A[i] = call
	return n
}

// changing: working this out may change something.
func changing(n Node) bool {
	return n.K == "lend" || n.K == "heap" || n.K == "closure" || n.K == "apply" || n.K == "new of" || slices.ContainsFunc(n.A, changing)
}

func (m *maker) stated(s ast.Stmt) Node {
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
		if s.Tok == token.GOTO {
			return m.block(m.ending(s))
		}
		if s.Label != nil && s.Label.Name == innermost {
			return node("break", "", "")
		}
		if s.Label != nil || s.Tok != token.BREAK && s.Tok != token.CONTINUE {
			no("a jump to a label")
		}
		if s.Tok == token.BREAK && m.breaks[len(m.breaks)-1] == "switch" {
			no("a break out of a switch")
		}
		return node(s.Tok.String(), "", "")
	case *ast.IfStmt:
		if m.fillsNil(s) || m.regrows(s) {
			return node("seq", "", "")
		}
		if s.Init != nil {
			bare := *s
			bare.Init = nil
			if made, ok := m.tried(s.Init, &bare); ok {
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
		if !m.jumpedTo(s) {
			no("a label")
		}
		return m.statement(s.Stmt)
	case *ast.DeferStmt:
		no("defer")
	case *ast.TypeSwitchStmt:
		no("a type switch")
	}
	no("%T", s)
	return Node{}
}

// ending is what stands from a label further down to where the function ends, for a goto. It is written out where the jump is.
func (m *maker) ending(s *ast.BranchStmt) []ast.Stmt {
	if m.decl == nil || m.decl.Body == nil {
		no("a jump to a label")
	}
	all := m.decl.Body.List
	for i := range all {
		l, ok := all[i].(*ast.LabeledStmt)
		if !ok || l.Label.Name != s.Label.Name || l.Pos() < s.Pos() {
			continue
		}
		out := []ast.Stmt{l.Stmt}
		for _, x := range all[i+1:] {
			if _, ended := out[len(out)-1].(*ast.ReturnStmt); ended {
				break
			}
			if l, ok := x.(*ast.LabeledStmt); ok {
				x = l.Stmt
			}
			out = append(out, x)
		}
		_, ended := out[len(out)-1].(*ast.ReturnStmt)
		for _, x := range out {
			ast.Inspect(x, func(n ast.Node) bool {
				switch n := n.(type) {
				case *ast.BranchStmt, *ast.DeclStmt, *ast.FuncLit:
					ended = false // a name can't be declared twice
				case *ast.AssignStmt:
					ended = ended && n.Tok != token.DEFINE
				}
				return true
			})
		}
		if ended && len(out) < 6 {
			return out
		}
	}
	no("a jump to a label")
	return nil
}

// jumpedTo: a label that only has a goto lead to it.
func (m *maker) jumpedTo(s *ast.LabeledStmt) bool {
	found, only := false, true
	if m.decl != nil {
		ast.Inspect(m.decl.Body, func(n ast.Node) bool {
			if b, ok := n.(*ast.BranchStmt); ok && b.Label != nil && b.Label.Name == s.Label.Name {
				found, only = true, only && b.Tok == token.GOTO
			}
			return true
		})
	}
	return found && only
}

func (m *maker) declared(s *ast.DeclStmt) Node {
	d := s.Decl.(*ast.GenDecl)
	out := []Node{}
	if d.Tok == token.CONST {
		return node("seq", "", "") // every use has its value
	}
	if d.Tok == token.TYPE {
		return node("seq", "", "") // a value of it says what it is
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
			if m.inners[m.c.info.Defs[id]] != nil {
				continue
			}
			to := m.target(id, token.DEFINE)
			value := node("zero", "", to.T)
			if to.T == "error" && len(v.Values) > 0 {
				out = append(out, node("set", "", "", to, m.flag(v.Values[i])))
				continue
			}
			if len(v.Values) > 0 && !m.c.info.Types[v.Values[i]].IsNil() {
				value = m.value(v.Values[i], to.T)
			}
			out = append(out, node("set", "", "", to, value))
		}
	}
	return node("seq", "", "", out...)
}

func (m *maker) assigned(s *ast.AssignStmt) Node {
	if at, ok := ast.Unparen(s.Lhs[0]).(*ast.IndexExpr); ok && len(s.Lhs) == 1 && strings.HasPrefix(m.kind(at.X), "Set<") {
		return node("do", "add", "", m.expr(at.X), m.expr(at.Index))
	}
	if len(s.Lhs) == 1 && isErrorType(m.lhsType(s.Lhs[0])) {
		if call := m.alone(s.Rhs[0]); call != nil {
			return m.caught(call, nil, s.Lhs[0], s.Tok)
		}
		if call, ok := ast.Unparen(s.Rhs[0]).(*ast.CallExpr); ok && m.function(call) != nil && m.function(call).FullName() == "encoding/json.Unmarshal" {
			return m.unpacked(call, s)
		}
		value := m.flag(s.Rhs[0])
		return node("set", "", "", m.target(s.Lhs[0], s.Tok), value)
	}
	if id := asIdent(s.Lhs[0]); id != nil && m.buffer(id) {
		return node("set", "", "", m.target(id, s.Tok), node("zero", "", "builder"))
	}
	if m.pattern(s.Rhs[0]) != "" && s.Tok == token.DEFINE && (len(s.Lhs) == 1 || asIdent(s.Lhs[1]) != nil && asIdent(s.Lhs[1]).Name == "_") && m.once[m.c.info.ObjectOf(asIdent(s.Lhs[0]))] != nil {
		return node("seq", "", "") // it is read where it is used
	}
	if id := asIdent(s.Lhs[0]); id != nil && len(s.Lhs) == 1 && m.inners[m.c.info.ObjectOf(id)] != nil {
		return node("seq", "", "") // it is translated where it is called
	}
	if s.Tok == token.ASSIGN && len(s.Lhs) == 1 && m.c.p.echoed(m.c, s.Lhs[0], s.Rhs[0]) {
		return node("run", "", "", m.expr(s.Rhs[0])) // it is what it was, changed in place
	}
	if s.Tok != token.ASSIGN && s.Tok != token.DEFINE {
		op := strings.TrimSuffix(s.Tok.String(), "=")
		return node("change", op, "", m.target(s.Lhs[0], s.Tok), m.one(s.Rhs[0]))
	}
	if call, ok := ast.Unparen(s.Rhs[0]).(*ast.CallExpr); ok && len(s.Rhs) == 1 && len(s.Lhs) > 1 {
		if coded {
			if made, ok := m.read(call, s); ok {
				return made
			}
		}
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
	if call, ok := ast.Unparen(s.Rhs[0]).(*ast.CallExpr); ok && len(s.Rhs) == 1 && isErrorType(m.lhsType(s.Lhs[len(s.Lhs)-1])) {
		return m.caught(call, s.Lhs[:len(s.Lhs)-1], s.Lhs[len(s.Lhs)-1], s.Tok)
	}
	if len(s.Lhs) != len(s.Rhs) {
		no("several results at once")
	}
	targets, values := []Node{}, []Node{}
	for i := range s.Lhs {
		if coded && rawError(m.lhsType(s.Lhs[i])) {
			values = append(values, m.code(s.Rhs[i]))
		} else if m.c.info.Types[s.Rhs[i]].IsNil() {
			values = append(values, node("zero", "", m.kind(s.Lhs[i])))
		} else {
			want := ""
			if t := m.lhsType(s.Lhs[i]); t != nil && isPointerType(t) {
				want = m.c.blood(t)
				if id, ok := s.Lhs[i].(*ast.Ident); ok && m.firm[m.c.info.ObjectOf(id)] {
					want = ""
				}
			}
			value := m.value(s.Rhs[i], want)
			if value.K == "index" && m.onlyRead(s.Lhs[i]) {
				value.S = "read"
			}
			values = append(values, value)
		}
	}
	for i := range s.Lhs {
		targets = append(targets, m.target(s.Lhs[i], s.Tok))
	}
	for i := range targets {
		if v := m.c.listField(s.Lhs[i]); v != nil {
			values[i] = m.filled(v, s.Lhs[i], s.Rhs[i], values[i])
		}
		targets[i], values[i] = m.fitted(s.Lhs[i], targets[i], values[i])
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
	if call, ok := s.Rhs[0].(*ast.CallExpr); ok {
		return m.caught(call, s.Lhs[:1], s.Lhs[1], s.Tok)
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
		case "copy", "delete", "clear":
			return node("do", id.Name, "", m.all(call.Args)...)
		}
		no("%s() for its effect", id.Name)
	}
	f := m.function(call)
	if id := asIdent(ast.Unparen(call.Fun)); f == nil && id != nil && m.inners[m.c.info.ObjectOf(id)] != nil {
		if r := m.typeOf(call.Fun).(*types.Signature).Results(); r.Len() > 0 && isErrorType(r.At(r.Len()-1).Type()) {
			no("an error that is ignored")
		}
		return node("run", "", "", m.expr(call))
	}
	if f != nil && m.c.bodies[f] != nil {
		value := m.expr(call)
		if !failing(f) {
			return node("run", "", "", value)
		}
		if value.K != "own" && value.K != "own!" {
			no("an error that is ignored")
		}
		return node("caught", "", value.T, node("skip", "", ""), node("skip", "", ""), value)
	}
	if f != nil {
		if made, ok := m.sorts(call, f.FullName()); ok {
			return made
		}
		if name := f.FullName(); (name == "fmt.Fprintf" || name == "fmt.Fprint" && len(call.Args) == 2) && !call.Ellipsis.IsValid() {
			// Into a strings.Builder.
			if to, ok := ast.Unparen(call.Args[0]).(*ast.UnaryExpr); ok && to.Op == token.AND && m.c.blood(m.typeOf(to.X)) == "builder" {
				if slices.ContainsFunc(call.Args[1:], func(x ast.Expr) bool { return ownFormat(m.typeOf(x)) }) {
					no("a value that formats itself")
				}
				given := m.all(call.Args[1:])
				if name == "fmt.Fprint" {
					given = append([]Node{node("const", "%v", "str")}, given...)
				}
				return node("do", "WriteString", "", m.expr(to.X), node("call", "fmt.Sprintf", "str", given...))
			}
		}
		if size, little := byteOrder(f); size != "" && len(call.Args) == 2 {
			return node("do", "write number", "", m.one(call.Args[0]), m.one(call.Args[1]), node("const", size, "i64"), node("const", little, "bool"))
		}
		if f.Type().(*types.Signature).Recv() != nil {
			x := ast.Unparen(call.Fun).(*ast.SelectorExpr).X
			if m.builder(x) {
				return node("do", f.Name(), "", append([]Node{m.expr(x)}, m.all(call.Args)...)...)
			}
		}
	}
	if m.function(call) == nil && strings.HasPrefix(m.c.blood(m.typeOf(call.Fun)), "fn(") {
		return node("run", "", "", m.call(call))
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
		given := []Node{}
		for _, x := range c.List {
			if coded && s.Tag != nil && rawError(m.c.info.TypeOf(s.Tag)) {
				if given = append(given, m.code(x)); given[len(given)-1].V == "-1" {
					no("a comparison of two errors that are made somewhere")
				}
			} else {
				given = append(given, m.one(x))
			}
		}
		out = append(out, node(what, "", "", node("list", "", "", given...), m.inside("switch", c.Body)))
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
		m.firm[vars[i]] = isPointer(x.kind) && !isLink(m.c.blood(vars[i].Type()))
		m.mixed[vars[i]] = !isPointer(x.kind) && slices.Contains(m.c.p.changed(d), i)
	}
	m.decl = d
	m.settled(d)
	m.firmly(d)
	m.lifted(d)
	held := []Node{}
	for _, v := range m.strip {
		name := m.fresh(v.Name() + "_bytes")
		held = append(held, node("set", "", "", node("new", name, list), asBytes(node("name", m.name(v), "str"))))
		m.names[v] = name
		if m.bytes == nil {
			m.bytes = map[types.Object]bool{}
		}
		m.bytes[v] = true
	}
	made = m.whole(signature, d.Body)
	made.A = append(append(*m.first, held...), made.A...)
	return made, ""
}

// whole is a body with what its named results start as.
func (m *maker) whole(signature *types.Signature, body *ast.BlockStmt) Node {
	first := []Node{}
	for i := range signature.Results().Len() {
		v := signature.Results().At(i)
		m.results = append(m.results, v)
		if i == signature.Results().Len()-1 {
			m.fails = isErrorType(v.Type()) || coded && m.outer && rawError(v.Type())
		}
		if k := m.c.blood(v.Type()); v.Name() != "" && v.Name() != "_" {
			if k == "" {
				no("a result of an unknown type")
			}
			if m.c.setFirst(body, v) {
				m.late = v
				continue
			}
			first = append(first, node("set", "", "", node("new", m.name(v), k), node("zero", "", k)))
		}
	}
	made := m.block(body.List)
	made.A = append(first, made.A...)
	return made
}

// sureError: whether this error is set is known without running it.
func (m *maker) sureError(e ast.Expr) bool {
	id, ok := ast.Unparen(e).(*ast.Ident)
	if !ok || m.c.info.Types[id].IsNil() || m.nonnil[m.c.info.ObjectOf(id)] {
		return true
	}
	v, ok := m.c.info.ObjectOf(id).(*types.Var)
	return !ok || v.Pkg() == nil || v.Parent() == v.Pkg().Scope()
}

// fillsNil reads `if m == nil { m = make(..) }`. A map or slice that is nil is an empty one here already.
func (m *maker) fillsNil(s *ast.IfStmt) bool {
	test, ok := ast.Unparen(s.Cond).(*ast.BinaryExpr)
	if !ok || s.Init != nil || s.Else != nil || test.Op != token.EQL || !m.c.info.Types[test.Y].IsNil() || len(s.Body.List) != 1 {
		return false
	}
	set, ok := s.Body.List[0].(*ast.AssignStmt)
	if !ok || set.Tok != token.ASSIGN || len(set.Lhs) != 1 || len(set.Rhs) != 1 || !m.alike(set.Lhs[0], test.X) {
		return false
	}
	switch m.typeOf(test.X).Underlying().(type) {
	case *types.Map, *types.Slice:
	default:
		return false
	}
	if made, ok := set.Rhs[0].(*ast.CompositeLit); ok {
		return len(made.Elts) == 0
	}
	call, ok := set.Rhs[0].(*ast.CallExpr)
	if !ok || !m.c.info.Types[call.Fun].IsBuiltin() || ast.Unparen(call.Fun).(*ast.Ident).Name != "make" {
		return false
	}
	_, isMap := m.typeOf(test.X).Underlying().(*types.Map)
	return isMap && len(call.Args) == 1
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
	p.every(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		if o, ok := c.info.Defs[d.Name].(*types.Func); ok {
			c.bodies[o] = d
		}
	})
	if p.homes != nil && p.looked < 4 && p.seconds(c) {
		p.looked++
		return p.check() // once more, with those in it
	}
	p.checked = c
	return c
}

func trees(src string) {
	p := load(src)
	c := p.check()
	reserved := []string{"golang", "gomath", "std", "paint", "app", "heap", "linked", "runes"}
	for _, k := range p.pkgs {
		reserved = append(reserved, squeeze(k.module))
	}
	out := json.NewEncoder(os.Stdout)
	out.SetEscapeHTML(false)
	p.each(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		start := func() *maker {
			m := &maker{c: c, names: map[types.Object]string{}, taken: map[string]bool{}, nonnil: map[types.Object]bool{}, firm: map[types.Object]bool{}, mixed: map[types.Object]bool{}, breaks: []string{""},
				inners: map[types.Object]*inner{}, lifts: &[]Node{}, first: &[]Node{}}
			for _, name := range reserved {
				m.taken[name] = true
			}
			return m
		}
		m := start()
		made, problem, changes, gives, takes := node("block", "", ""), "", []string{}, "", []string{}
		p.try(d, func() {
			if all := m.stripped(d); len(all) > 0 {
				m.strip = all
				made, problem = m.body(d)
			}
			if len(m.strip) == 0 || problem != "" {
				m = start()
				made, problem = m.body(d)
			}
			as := d.Body
			if slices.Contains(jumping, problem) {
				m = start()
				made, problem = m.straight(d)
				d.Body = as
			}
			if problem != "" && m.tellsErrors(d) {
				m = start()
				again, why := m.decided(d, false)
				if slices.Contains(jumping, why) {
					m = start()
					again, why = m.decided(d, true)
					d.Body = as
				}
				if why == "" {
					made, problem = again, ""
				} else if slices.Contains([]string{"an error that may or may not be set", "an error used as a value", "a comparison of errors", "a result kept although its error is ignored"}, problem) {
					problem = why
				}
			}
			for _, i := range p.changed(d) {
				changes = append(changes, inputs(d)[i].name)
			}
			if f, ok := c.info.Defs[d.Name].(*types.Func); ok {
				s := f.Type().(*types.Signature)
				gives = c.together(s.Results())
				if s.Recv() != nil {
					takes = append(takes, c.blood(s.Recv().Type()))
				}
				for i := range s.Params().Len() {
					takes = append(takes, c.blood(s.Params().At(i).Type()))
				}
			}
		})
		if why := p.failed[d]; why != "" {
			problem = "it: " + why
		}
		if problem != "" {
			m.lifts = &[]Node{}
		}
		out.Encode(map[string]any{"key": k.module + "." + called(d), "problem": problem, "gives": gives, "changes": changes, "takes": takes, "inner": *m.lifts, "body": made})
	})
}
