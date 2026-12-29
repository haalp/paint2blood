// What is known from how a variable is set: formats, regular expressions, buffers, and maps that are only read.
package main

import (
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"regexp/syntax"
	"strconv"
	"strings"
	"unicode"
)

// settled finds the variables that are set once, where they are declared.
func (m *maker) settled(d *ast.FuncDecl) {
	m.once = map[types.Object]ast.Expr{}
	again, read := map[types.Object]bool{}, map[ast.Expr]bool{}
	set := func(e ast.Expr) {
		if id := asIdent(e); id != nil && m.c.info.Defs[id] == nil {
			again[m.c.info.ObjectOf(id)] = true
		}
	}
	ast.Inspect(d, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			for i, x := range n.Lhs {
				set(x)
				if id := asIdent(x); id != nil && m.c.info.Defs[id] != nil && (len(n.Lhs) == len(n.Rhs) || i == 0) {
					m.once[m.c.info.Defs[id]] = n.Rhs[i]
				}
			}
		case *ast.IncDecStmt:
			set(n.X)
		case *ast.RangeStmt:
			set(n.Key)
			set(n.Value)
		case *ast.CallExpr:
			if f := m.function(n); f != nil && f.FullName() == "encoding/json.Marshal" {
				read[n.Args[0]] = true
			}
		case *ast.UnaryExpr:
			if n.Op == token.AND && !read[n] {
				set(n.X)
			}
		}
		return true
	})
	for o := range again {
		delete(m.once, o)
	}
}

// words: this makes an error out of words, which is never nil.
func (m *maker) words(c *ast.CallExpr) bool {
	f := m.function(c)
	return f != nil && (f.FullName() == "errors.New" || f.FullName() == "fmt.Errorf")
}

// buffer: this variable is a pointer to a strings.Builder or bytes.Buffer that is made empty where it is declared.
func (m *maker) buffer(id *ast.Ident) bool {
	o := m.c.info.ObjectOf(id)
	if o == nil || m.once[o] == nil {
		return false
	}
	p, ok := types.Unalias(o.Type()).(*types.Pointer)
	if !ok || m.c.blood(p.Elem()) != "builder" {
		return false
	}
	switch made := ast.Unparen(m.once[o]).(type) {
	case *ast.UnaryExpr:
		empty, ok := made.X.(*ast.CompositeLit)
		return ok && len(empty.Elts) == 0
	case *ast.CallExpr:
		new := asIdent(made.Fun)
		return new != nil && new.Name == "new" && m.c.info.Types[new].IsBuiltin()
	}
	return false
}

func (m *maker) builder(e ast.Expr) bool {
	if id := asIdent(e); id != nil && m.buffer(id) {
		return true
	}
	return m.c.blood(m.typeOf(e)) == "builder"
}

// ends: e is a variable of this function, so nothing is left of it when its address is given back.
func (m *maker) ends(e ast.Expr) bool {
	id := asIdent(ast.Unparen(e))
	if id == nil {
		return false
	}
	v, ok := m.c.info.ObjectOf(id).(*types.Var)
	k := m.kind(id)
	return ok && m.decl.Body.Pos() <= v.Pos() && v.Pos() < m.decl.Body.End() && (strings.HasPrefix(k, "struct") || strings.HasPrefix(k, "linked"))
}

// onlyRead: e declares a map from which only is read, so an empty one is as good as nil.
func (m *maker) onlyRead(e ast.Expr) bool {
	id := asIdent(e)
	if id == nil || m.once[m.c.info.Defs[id]] == nil {
		return false
	}
	o := m.c.info.Defs[id]
	if _, ok := o.Type().Underlying().(*types.Map); !ok {
		return false
	}
	reads, uses := 0, 0
	is := func(e ast.Expr) int {
		if x := asIdent(ast.Unparen(e)); x != nil && m.c.info.Uses[x] == o {
			return 1
		}
		return 0
	}
	set := func(e ast.Expr) {
		if at, ok := ast.Unparen(e).(*ast.IndexExpr); ok {
			reads -= is(at.X)
		}
	}
	ast.Inspect(m.decl.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.Ident:
			uses += is(n)
		case *ast.RangeStmt:
			reads += is(n.X)
		case *ast.IndexExpr:
			reads += is(n.X)
		case *ast.CallExpr:
			if f := asIdent(n.Fun); f != nil && f.Name == "len" && len(n.Args) == 1 {
				reads += is(n.Args[0])
			}
		case *ast.AssignStmt:
			for _, x := range n.Lhs {
				set(x)
			}
		case *ast.IncDecStmt:
			set(n.X)
		}
		return true
	})
	return reads == uses
}

// setFirst: the first statement of the body sets this named result.
func (c *checker) setFirst(body *ast.BlockStmt, v *types.Var) bool {
	if len(body.List) == 0 {
		return false
	}
	set, ok := body.List[0].(*ast.AssignStmt)
	if !ok || set.Tok != token.ASSIGN || len(set.Lhs) != 1 || len(set.Rhs) != 1 || asIdent(set.Lhs[0]) == nil || c.info.ObjectOf(asIdent(set.Lhs[0])) != v {
		return false
	}
	_, isMap := v.Type().Underlying().(*types.Map)
	return isMap && c.makesMap(set.Rhs[0])
}

// makesMap: this is a new map or list, which isn't nil.
func (c *checker) makesMap(e ast.Expr) bool {
	switch e := ast.Unparen(e).(type) {
	case *ast.CompositeLit:
		return true
	case *ast.CallExpr:
		f := asIdent(e.Fun)
		return f != nil && f.Name == "make" && c.info.Types[f].IsBuiltin()
	}
	return false
}

// filledNext is a literal of a struct, `n := &Node{}`, when the statements after it set every map that it lacks.
func (c *checker) filledNext(list []ast.Stmt) *ast.CompositeLit {
	set, ok := list[0].(*ast.AssignStmt)
	if !ok || set.Tok != token.DEFINE || len(set.Lhs) != 1 || len(set.Rhs) != 1 {
		return nil
	}
	e := ast.Unparen(set.Rhs[0])
	if u, ok := e.(*ast.UnaryExpr); ok && u.Op == token.AND {
		e = u.X
	}
	made, ok := e.(*ast.CompositeLit)
	if !ok || c.info.TypeOf(made) == nil {
		return nil
	}
	s, ok := c.info.TypeOf(made).Underlying().(*types.Struct)
	if !ok {
		return nil
	}
	missing := map[string]bool{}
	for i := range s.NumFields() {
		if holdsMap(s.Field(i).Type()) {
			missing[s.Field(i).Name()] = true
		}
	}
	for _, x := range made.Elts {
		pair, ok := x.(*ast.KeyValueExpr)
		if !ok {
			return nil // all of them are given
		}
		delete(missing, pair.Key.(*ast.Ident).Name)
	}
	for _, next := range list[1:] {
		to, ok := next.(*ast.AssignStmt)
		if !ok || len(to.Lhs) != 1 || len(to.Rhs) != 1 {
			break
		}
		field, ok := to.Lhs[0].(*ast.SelectorExpr)
		if !ok || asIdent(field.X) == nil || c.info.ObjectOf(asIdent(field.X)) != c.info.ObjectOf(asIdent(set.Lhs[0])) {
			break
		}
		if c.makesMap(to.Rhs[0]) {
			delete(missing, field.Sel.Name)
		} else if c.info.Types[to.Rhs[0]].Value == nil {
			break
		}
	}
	if len(missing) > 0 {
		return nil
	}
	return made
}

// neverNil: this list or map is made in the function, or by the one that it calls.
func (m *maker) neverNil(e ast.Expr, d *ast.FuncDecl) bool {
	if m.c.makesMap(e) {
		return true
	}
	if call, ok := ast.Unparen(e).(*ast.CallExpr); ok {
		f := m.function(call)
		if f == nil || m.c.bodies[f] == nil || m.c.bodies[f] == d {
			return false
		}
		sub, ok := maker{c: m.c}, true
		sub.settled(m.c.bodies[f])
		ast.Inspect(m.c.bodies[f].Body, func(n ast.Node) bool {
			if r, is := n.(*ast.ReturnStmt); is {
				ok = ok && len(r.Results) == 1 && sub.neverNil(r.Results[0], m.c.bodies[f])
			}
			return ok
		})
		return ok
	}
	id := asIdent(ast.Unparen(e))
	return id != nil && m.once[m.c.info.ObjectOf(id)] != nil && m.c.makesMap(m.once[m.c.info.ObjectOf(id)])
}

// constantly is the text that an expression always is, also by way of a variable.
func (m *maker) constantly(e ast.Expr) (string, bool) {
	if id := asIdent(ast.Unparen(e)); id != nil && m.once[m.c.info.ObjectOf(id)] != nil {
		e = m.once[m.c.info.ObjectOf(id)]
	}
	if v := m.c.info.Types[e].Value; v != nil && v.Kind() == constant.String {
		return constant.StringVal(v), true
	}
	return "", false
}

// format reads one that is itself made by fmt.Sprintf, as in Sprintf("%%.%df %%s", digits): "%.*f %s", and what goes before.
func (m *maker) format(e ast.Expr) (string, []Node) {
	if text, ok := m.constantly(e); ok {
		return text, nil
	}
	if id := asIdent(ast.Unparen(e)); id != nil && m.once[m.c.info.ObjectOf(id)] != nil {
		e = m.once[m.c.info.ObjectOf(id)]
	}
	call, ok := ast.Unparen(e).(*ast.CallExpr)
	if !ok || m.function(call) == nil || m.function(call).FullName() != "fmt.Sprintf" || len(call.Args) != 2 {
		return "", nil
	}
	text, ok := m.constantly(call.Args[0])
	digits := asIdent(ast.Unparen(call.Args[1]))
	if !ok || !strings.HasPrefix(text, "%%.%df") || strings.Contains(strings.ReplaceAll(text[6:], "%%", ""), "%") || digits == nil || !m.neverBelow(digits, call.Pos()) {
		return "", nil
	}
	// The value goes before all others, so the number has to come first.
	return "%.*f" + strings.ReplaceAll(text[6:], "%%", "%"), []Node{m.expr(digits)}
}

// neverBelow: whatever sets this variable is max(.., 0), and stands before `end`.
func (m *maker) neverBelow(id *ast.Ident, end token.Pos) bool {
	o, ok := m.c.info.ObjectOf(id), true
	if o == nil || o.Pos() < m.decl.Body.Pos() {
		return false
	}
	ast.Inspect(m.decl.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			for i, x := range n.Lhs {
				if to := asIdent(x); to == nil || m.c.info.ObjectOf(to) != o {
					continue
				}
				c, is := ast.Unparen(n.Rhs[min(i, len(n.Rhs)-1)]).(*ast.CallExpr)
				if !is || n.Pos() > end || len(n.Lhs) != len(n.Rhs) || asIdent(c.Fun) == nil || asIdent(c.Fun).Name != "max" || !m.c.info.Types[c.Fun].IsBuiltin() ||
					m.c.info.Types[c.Args[len(c.Args)-1]].Value == nil || constant.Sign(m.c.info.Types[c.Args[len(c.Args)-1]].Value) < 0 {
					ok = false
				}
			}
		case *ast.IncDecStmt:
			if to := asIdent(n.X); to != nil && m.c.info.ObjectOf(to) == o {
				ok = false
			}
		case *ast.UnaryExpr:
			if to := asIdent(n.X); n.Op == token.AND && to != nil && m.c.info.ObjectOf(to) == o {
				ok = false
			}
		}
		return ok
	})
	return ok
}

// pattern is the text of a regular expression that is made here from a constant.
func (m *maker) pattern(e ast.Expr) string {
	if id := asIdent(ast.Unparen(e)); id != nil && m.once[m.c.info.ObjectOf(id)] != nil {
		e = m.once[m.c.info.ObjectOf(id)]
	}
	call, ok := ast.Unparen(e).(*ast.CallExpr)
	if !ok || m.function(call) == nil {
		return ""
	}
	if name := m.function(call).FullName(); name != "regexp.MustCompile" && name != "regexp.Compile" {
		return ""
	}
	text, _ := m.constantly(call.Args[0])
	return text
}

// matched translates a call of a regular expression that only looks for characters of one kind.
func (m *maker) matched(e *ast.CallExpr, s *ast.SelectorExpr, f *types.Func) (Node, bool) {
	text := m.pattern(s.X)
	if text == "" {
		return Node{}, false
	}
	read, err := syntax.Parse(text, syntax.Perl)
	if err != nil {
		no("a regular expression with a mistake")
	}
	read = read.Simplify()
	full := false
	if read.Op == syntax.OpConcat && len(read.Sub) == 3 && read.Sub[0].Op == syntax.OpBeginText && read.Sub[1].Op == syntax.OpPlus && read.Sub[2].Op == syntax.OpEndText {
		full, read = true, read.Sub[1]
	}
	runs := read.Op == syntax.OpPlus
	if runs {
		read = read.Sub[0]
	}
	if read.Op == syntax.OpLiteral && len(read.Rune) == 1 && read.Flags&syntax.FoldCase == 0 {
		read = &syntax.Regexp{Op: syntax.OpCharClass, Rune: []rune{read.Rune[0], read.Rune[0]}}
	}
	if read.Op != syntax.OpCharClass {
		no("the regular expression %s", text)
	}
	x := m.fresh("x")
	on, fits := m.one(e.Args[0]), m.oneOf(node("name", x, "i32"), read.Rune, text)
	switch f.Name() {
	case "MatchString":
		if !full {
			return node("call", "strings.ContainsFunc", "bool", on, node("closure", x, "bool", fits)), true
		}
		if on.K != "name" {
			no("the regular expression %s on a value that is worked out here", text)
		}
		other := node("call", "strings.ContainsFunc", "bool", on, node("closure", x, "bool", node("not", "", "bool", fits)))
		return node("and", "&&", "bool", node("cmp", "!=", "bool", on, node("const", "", "str")), node("not", "", "bool", other)), true
	case "ReplaceAllString", "ReplaceAllLiteralString":
		to, ok := m.constantly(e.Args[1])
		if full || !ok || strings.Contains(to, "$") {
			no("this use of the regular expression %s", text)
		}
		return node("call", "regexp.ReplaceAllString", "str", on, node("const", to, "str"), node("const", strconv.FormatBool(runs), "bool"), node("closure", x, "bool", fits)), true
	}
	no("the method %s of a regular expression", f.Name())
	return Node{}, false
}

// oneOf: x is in one of these ranges. Letters and numbers of all scripts go by the tables that Blood has too.
func (m *maker) oneOf(x Node, ranges []rune, text string) Node {
	test := func(ranges []rune) []Node {
		out := []Node{}
		for i := 0; i < len(ranges); i += 2 {
			low, high := ranges[i], ranges[i+1]
			if low == high {
				out = append(out, node("cmp", "==", "bool", x, node("const", itoa(int(low)), "i32")))
				continue
			}
			out = append(out, node("and", "&&", "bool", node("cmp", ">=", "bool", x, node("const", itoa(int(low)), "i32")), node("cmp", "<=", "bool", x, node("const", itoa(int(high)), "i32"))))
		}
		return out
	}
	join := func(all []Node) Node {
		made := all[0]
		for _, y := range all[1:] {
			made = node("or", "||", "bool", made, y)
		}
		return made
	}
	if len(ranges) == 0 {
		no("the regular expression %s", text)
	}
	if len(ranges) <= 24 {
		return join(test(ranges))
	}
	in := make([]bool, unicode.MaxRune+1)
	for i := 0; i < len(ranges); i += 2 {
		for r := ranges[i]; r <= ranges[i+1]; r++ {
			in[r] = true
		}
	}
	tables := []*unicode.RangeTable{unicode.Letter, unicode.Number}
	for _, negated := range []bool{false, true} {
		parts, left := []Node{}, []rune{}
		used := []*unicode.RangeTable{}
		for i, table := range tables {
			all := true
			for r := range rune(len(in)) {
				if unicode.Is(table, r) && in[r] == negated {
					all = false
					break
				}
			}
			if all {
				used = append(used, table)
				parts = append(parts, node("call", []string{"unicode.IsLetter", "unicode.IsNumber"}[i], "bool", x))
			}
		}
		for r := range rune(len(in)) {
			if in[r] != negated && !unicode.In(r, used...) {
				if len(left) > 0 && left[len(left)-1] == r-1 {
					left[len(left)-1] = r
				} else if left = append(left, r, r); len(left) > 24 {
					break
				}
			}
		}
		if len(left) > 24 || len(parts) == 0 {
			continue
		}
		made := join(append(parts, test(left)...))
		if negated {
			return node("not", "", "bool", made)
		}
		return made
	}
	no("the regular expression %s", text)
	return Node{}
}
