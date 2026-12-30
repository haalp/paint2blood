// Jumps to a label, breaks out of a switch and fallthrough, written with loops and yes or no variables, which Blood has.
package main

import (
	"go/ast"
	"go/constant"
	"go/token"
	"go/types"
	"slices"
	"strconv"
)

// innermost is the label of a break that leaves the loop around it, also from inside a switch.
const innermost = "^"

// jumping are the reasons that lead here.
var jumping = []string{"a jump to a label", "a label", "a break out of a switch", "fallthrough"}

// frame is a loop, or what is made one so that a break can leave it: `for { ...; break }`.
type frame struct {
	label  string // of the original, or that a goto leads to
	loop   bool   // it is a loop in the original
	choice bool   // it is a switch, which a plain break leaves
	exits  []exit // the jumps that go through it to one further out
}

type exit struct {
	to    *frame
	again bool // continue, not break
	flag  *types.Var
}

type jumps struct {
	m      *maker
	pkg    *types.Package
	frames []*frame
	flags  int
}

// straight is the body of a function that has such jumps.
func (m *maker) straight(d *ast.FuncDecl) (made Node, problem string) {
	defer func() {
		if why := recover(); why != nil {
			text, ok := why.(untranslatable)
			if !ok {
				panic(why)
			}
			made, problem = node("block", "", ""), string(text)
		}
	}()
	d.Body = m.straightened(d)
	return m.body(d)
}

// straightened is the body without such jumps.
func (m *maker) straightened(d *ast.FuncDecl) *ast.BlockStmt {
	j := &jumps{m: m, pkg: m.c.info.Defs[d.Name].Pkg()}
	return &ast.BlockStmt{Lbrace: d.Body.Lbrace, List: j.list(d.Body.List), Rbrace: d.Body.Rbrace}
}

func (j *jumps) word(value bool) ast.Expr {
	id := ast.NewIdent(strconv.FormatBool(value))
	j.m.c.info.Uses[id] = types.Universe.Lookup(id.Name)
	j.m.c.info.Types[id] = types.TypeAndValue{Type: types.Typ[types.Bool], Value: constant.MakeBool(value)}
	return id
}

func (j *jumps) set(v *types.Var, value bool, at token.Pos) ast.Stmt {
	id, tok := &ast.Ident{NamePos: at, Name: v.Name()}, token.ASSIGN
	if value {
		j.m.c.info.Uses[id] = v
	} else {
		j.m.c.info.Defs[id], tok = v, token.DEFINE
	}
	return &ast.AssignStmt{Lhs: []ast.Expr{id}, Tok: tok, TokPos: at, Rhs: []ast.Expr{j.word(value)}}
}

func leave(again bool, at token.Pos) ast.Stmt {
	if again {
		return &ast.BranchStmt{Tok: token.CONTINUE, TokPos: at}
	}
	return &ast.BranchStmt{Tok: token.BREAK, TokPos: at, Label: ast.NewIdent(innermost)}
}

// jump goes to a frame from where the reading is.
func (j *jumps) jump(to *frame, again bool, at token.Pos) []ast.Stmt {
	last := j.frames[len(j.frames)-1]
	if last == to {
		return []ast.Stmt{leave(again, at)}
	}
	i := slices.IndexFunc(last.exits, func(e exit) bool { return e.to == to && e.again == again })
	if i < 0 {
		j.flags++
		last.exits = append(last.exits, exit{to, again, types.NewVar(at, j.pkg, j.m.fresh("jump"), types.Typ[types.Bool])})
		i = len(last.exits) - 1
	}
	return []ast.Stmt{j.set(last.exits[i].flag, true, at), leave(false, at)}
}

// within reads what is inside a frame. made puts it together; what comes around that takes the jumps further out.
func (j *jumps) within(f *frame, at token.Pos, made func() ast.Stmt) []ast.Stmt {
	j.frames = append(j.frames, f)
	s := made()
	j.frames = j.frames[:len(j.frames)-1]
	before, after := []ast.Stmt{}, []ast.Stmt{}
	for _, e := range f.exits {
		on := j.frames[len(j.frames)-1]
		if on == e.to {
			before = append(before, j.set(e.flag, false, at))
		} else {
			on.exits = append(on.exits, e)
		}
		id := &ast.Ident{NamePos: at, Name: e.flag.Name()}
		j.m.c.info.Uses[id] = e.flag
		after = append(after, &ast.IfStmt{If: at, Cond: id, Body: &ast.BlockStmt{List: []ast.Stmt{leave(e.again && on == e.to, at)}}})
	}
	return append(append(before, s), after...)
}

// once is a loop that runs one time.
func once(list []ast.Stmt, at token.Pos) ast.Stmt {
	if len(list) == 0 || !ends(list[len(list)-1]) {
		list = append(list, leave(false, at))
	}
	return &ast.ForStmt{For: at, Body: &ast.BlockStmt{Lbrace: at, List: list}}
}

func ends(s ast.Stmt) bool {
	switch s.(type) {
	case *ast.ReturnStmt, *ast.BranchStmt:
		return true
	}
	return false
}

// goesTo: there is a goto to this label in it.
func goesTo(s ast.Stmt, label string) bool {
	found := false
	ast.Inspect(s, func(n ast.Node) bool {
		if b, ok := n.(*ast.BranchStmt); ok && b.Tok == token.GOTO && b.Label.Name == label {
			found = true
		}
		return !found
	})
	return found
}

func (j *jumps) list(all []ast.Stmt) []ast.Stmt {
	// A goto leads forward, to a label in one of the lists around it: it leaves what stands before the label.
	for k := len(all) - 1; k > 0; k-- {
		l, ok := all[k].(*ast.LabeledStmt)
		if !ok {
			continue
		}
		from := slices.IndexFunc(all[:k], func(s ast.Stmt) bool { return goesTo(s, l.Label.Name) })
		if from < 0 {
			continue
		}
		for i := from; i < k; i++ {
			if other, ok := all[i].(*ast.LabeledStmt); ok {
				if first := slices.IndexFunc(all[:i], func(s ast.Stmt) bool { return goesTo(s, other.Label.Name) }); first >= 0 {
					from = min(from, first)
				}
			}
		}
		out := j.list(all[:from])
		f := &frame{label: l.Label.Name}
		out = append(out, j.within(f, all[from].Pos(), func() ast.Stmt { return once(j.list(all[from:k]), all[from].Pos()) })...)
		return append(out, j.list(append([]ast.Stmt{l}, all[k+1:]...))...)
	}
	out := []ast.Stmt{}
	for _, s := range all {
		out = append(out, j.one(s, "")...)
		if len(out) > 0 && ends(out[len(out)-1]) {
			break // nothing leads to what comes after
		}
	}
	return out
}

func (j *jumps) block(b *ast.BlockStmt) *ast.BlockStmt {
	if b == nil {
		return nil
	}
	return &ast.BlockStmt{Lbrace: b.Lbrace, List: j.list(b.List), Rbrace: b.Rbrace}
}

// one is a statement, which may have this label.
func (j *jumps) one(s ast.Stmt, label string) []ast.Stmt {
	switch s := s.(type) {
	case *ast.LabeledStmt:
		return j.one(s.Stmt, s.Label.Name)
	case *ast.BlockStmt:
		return []ast.Stmt{j.block(s)}
	case *ast.IfStmt:
		made := *s
		made.Body = j.block(s.Body)
		if s.Else != nil {
			if other := j.one(s.Else, ""); len(other) == 1 {
				made.Else = other[0]
			} else {
				made.Else = &ast.BlockStmt{List: other}
			}
		}
		return []ast.Stmt{&made}
	case *ast.ForStmt:
		return j.within(&frame{label: label, loop: true}, s.Pos(), func() ast.Stmt {
			made := *s
			made.Body = j.block(s.Body)
			return &made
		})
	case *ast.RangeStmt:
		return j.within(&frame{label: label, loop: true}, s.Pos(), func() ast.Stmt {
			made := *s
			made.Body = j.block(s.Body)
			return &made
		})
	case *ast.SwitchStmt:
		return j.choice(s, label)
	case *ast.TypeSwitchStmt, *ast.SelectStmt:
		no("a switch over types")
	case *ast.BranchStmt:
		for i := len(j.frames) - 1; i >= 0; i-- {
			f := j.frames[i]
			switch {
			case s.Tok == token.CONTINUE && f.loop && (s.Label == nil || s.Label.Name == f.label):
				return j.jump(f, true, s.Pos())
			case s.Tok == token.BREAK && (s.Label == nil && (f.loop || f.choice) || s.Label != nil && s.Label.Name == f.label && (f.loop || f.choice)):
				return j.jump(f, false, s.Pos())
			case s.Tok == token.GOTO && s.Label.Name == f.label && !f.loop && !f.choice:
				return j.jump(f, false, s.Pos())
			}
		}
		no("a jump to a label")
	}
	return []ast.Stmt{s}
}

// choice is a switch. One that a break leaves becomes a loop that runs once.
func (j *jumps) choice(s *ast.SwitchStmt, label string) []ast.Stmt {
	made := *s
	made.Body = &ast.BlockStmt{Lbrace: s.Body.Lbrace, Rbrace: s.Body.Rbrace}
	bodies := make([][]ast.Stmt, len(s.Body.List))
	left := false
	for i := len(bodies) - 1; i >= 0; i-- {
		list := s.Body.List[i].(*ast.CaseClause).Body
		if n := len(list); n > 0 {
			if b, ok := list[n-1].(*ast.BranchStmt); ok && b.Tok == token.FALLTHROUGH {
				list = append(slices.Clone(list[:n-1]), &ast.BlockStmt{List: bodies[i+1]})
			} else if ok && b.Tok == token.BREAK && b.Label == nil {
				list = list[:n-1]
			}
		}
		bodies[i] = list
		for _, x := range list {
			left = left || breaks(x, label)
		}
	}
	read := func() ast.Stmt {
		for i, c := range s.Body.List {
			one := *c.(*ast.CaseClause)
			one.Body = j.list(bodies[i])
			made.Body.List = append(made.Body.List, &one)
		}
		return &made
	}
	if !left {
		return []ast.Stmt{read()}
	}
	return j.within(&frame{label: label, choice: true}, s.Pos(), func() ast.Stmt { return once([]ast.Stmt{read()}, s.Pos()) })
}

// breaks: there is a break in this statement of a switch that leaves the switch.
func breaks(s ast.Stmt, label string) bool {
	found := false
	var look func(n ast.Node, plain bool)
	look = func(n ast.Node, plain bool) {
		ast.Inspect(n, func(x ast.Node) bool {
			switch x := x.(type) {
			case *ast.ForStmt, *ast.RangeStmt, *ast.SwitchStmt, *ast.TypeSwitchStmt, *ast.SelectStmt:
				if x != n && plain {
					look(x, false)
					return false
				}
			case *ast.FuncLit:
				return false
			case *ast.BranchStmt:
				if x.Tok == token.BREAK && (x.Label == nil && plain || x.Label != nil && x.Label.Name == label) {
					found = true
				}
			}
			return true
		})
	}
	switch s.(type) {
	case *ast.ForStmt, *ast.RangeStmt, *ast.SwitchStmt, *ast.TypeSwitchStmt, *ast.SelectStmt:
		look(s, false)
	default:
		look(s, true)
	}
	return found
}
