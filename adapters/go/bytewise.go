// A part of a text may start or end inside a character, and bytes may be no text at all. Go functions that only look at the bytes
// of what they get work with those too, but a str can't hold them: such a function gets a copy that takes the bytes.
package main

import (
	"go/ast"
	"go/token"
	"go/types"
	"maps"
	"slices"
	"strings"
)

const list = "Vec<u8>"

// made of bytes: string(b).
func ofBytes(n Node) bool { return n.K == "convert" && n.T == "str" && n.A[0].T == list }

// uneven is a text that may be no UTF-8: a part of one, or what is made of bytes.
func uneven(n Node) bool {
	return n.T == "str" && n.K == "slice" && (n.A[1].K != "none" || n.A[2].K != "none") || ofBytes(n)
}

// asBytes are the bytes of a text.
func asBytes(n Node) Node {
	if ofBytes(n) {
		return n.A[0]
	}
	return node("convert", "", list, n)
}

func asText(n Node) Node { return node("convert", "", "str", n) }

// sound: no bytes in it have to be a text.
func sound(n Node) bool {
	for i, x := range n.A {
		if ofBytes(x) {
			looks := n.K == "range" && i == 0 || n.K == "do" && n.V == "copy" && i == 1 || n.K == "convert" ||
				n.K == "call" && slices.Contains([]string{"len", "unicode/utf8.DecodeRuneInString", "unicode/utf8.DecodeLastRuneInString", "unicode/utf8.RuneCountInString"}, n.V)
			if !looks {
				return false
			}
		}
		if !sound(x) {
			return false
		}
	}
	return true
}

// bytewise is a call of a copy of the function that takes the bytes of these texts, when it only looks at bytes.
func (m *maker) bytewise(d *ast.FuncDecl, args []Node) (made Node, ok bool) {
	if d.Recv != nil || m.depth >= 3 || len(m.c.p.changed(d)) > 0 || !slices.ContainsFunc(args, uneven) {
		return Node{}, false
	}
	f := m.c.info.Defs[d.Name].Type().(*types.Signature)
	if f.Variadic() || f.Params().Len() != len(args) || f.Results().Len() == 0 || isErrorType(f.Results().At(f.Results().Len()-1).Type()) {
		return Node{}, false
	}
	count := len(*m.lifts)
	defer func() {
		if why := recover(); why != nil {
			if _, is := why.(untranslatable); !is {
				panic(why)
			}
			*m.lifts = (*m.lifts)[:count]
			made, ok = Node{}, false
		}
	}()
	sub := *m
	sub.first, sub.early = nil, nil
	sub.decl, sub.depth, sub.void, sub.split = d, m.depth+1, map[types.Object]bool{}, nil
	sub.inners, sub.late, sub.picks, sub.mixed = map[types.Object]*inner{}, nil, nil, map[types.Object]bool{}
	sub.names, sub.firm, sub.bytes = maps.Clone(m.names), maps.Clone(m.firm), map[types.Object]bool{}
	given := slices.Clone(args)
	for i, v := range slices.Collect(f.Params().Variables()) {
		delete(sub.names, v)
		sub.firm[v] = isPointerType(v.Type()) && !isLink(m.c.blood(v.Type()))
		if uneven(args[i]) {
			sub.bytes[v] = true
			given[i] = asBytes(args[i])
		}
	}
	sub.settled(d)
	sub.firmly(d)
	sub.lifted(d)
	lit := &ast.FuncLit{Type: d.Type, Body: d.Body}
	m.c.info.Types[lit] = types.TypeAndValue{Type: types.NewSignatureType(nil, nil, nil, f.Params(), f.Results(), false)}
	g := &inner{name: m.fresh(d.Name.Name + "_bytes"), lit: lit, sets: map[*types.Var]bool{}}
	made = sub.callInner(g, given)
	for _, x := range (*m.lifts)[count:] {
		if !sound(x) {
			no("bytes that have to be a text")
		}
	}
	return made, true
}

// fitted gives a variable that holds bytes for a text the bytes of its new value.
func (m *maker) fitted(target ast.Expr, to, value Node) (Node, Node) {
	if ofBytes(to) && to.A[0].K == "name" {
		return to.A[0], asBytes(value)
	}
	if id := asIdent(target); m.bytes != nil && id != nil && to.K == "new" && to.T == "str" && uneven(value) {
		m.bytes[m.c.info.ObjectOf(id)] = true
		to.T = list
		return to, asBytes(value)
	}
	return to, value
}

// compared is a comparison of texts, of their bytes where those may be no text.
func compared(op string, a, b Node) (Node, bool) {
	if op != "==" && op != "!=" || !ofBytes(a) && !ofBytes(b) {
		return Node{}, false
	}
	same := node("call", "bytes.Equal", "bool", asBytes(a), asBytes(b))
	if op == "!=" {
		return node("not", "", "bool", same), true
	}
	return same, true
}

// partOf is x[i] or x[i:j] for a text that is made of bytes.
func partOf(n Node) Node {
	if !ofBytes(n.A[0]) || !strings.HasPrefix(n.K, "index") && n.K != "slice" {
		return n
	}
	n.A = slices.Clone(n.A)
	n.A[0] = n.A[0].A[0]
	if n.K == "slice" {
		n.T = list
		return asText(n)
	}
	return n
}

// stripped are the texts among the arguments that a loop takes bytes off, one by one: for .. { s = s[1:] }.
func (m *maker) stripped(d *ast.FuncDecl) []*types.Var {
	out := []*types.Var{}
	given := m.c.given(d)
	look := func(n ast.Node) bool {
		s, ok := n.(*ast.AssignStmt)
		if !ok || len(s.Lhs) != 1 || len(s.Rhs) != 1 || s.Tok != token.ASSIGN || asIdent(s.Lhs[0]) == nil {
			return true
		}
		v, _ := m.c.info.Uses[asIdent(s.Lhs[0])].(*types.Var)
		x, ok := ast.Unparen(s.Rhs[0]).(*ast.SliceExpr)
		if !ok || v == nil || asIdent(x.X) == nil || m.c.info.Uses[asIdent(x.X)] != v || m.c.blood(v.Type()) != "str" || slices.Contains(out, v) || !slices.Contains(given, types.Object(v)) {
			return true
		}
		last, _ := x.High.(*ast.BinaryExpr)
		if x.High == nil && m.c.info.Types[x.Low].Value != nil || x.Low == nil && last != nil && last.Op == token.SUB && m.c.info.Types[last.Y].Value != nil {
			out = append(out, v)
		}
		return true
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.ForStmt:
			ast.Inspect(n.Body, look)
		case *ast.RangeStmt:
			ast.Inspect(n.Body, look)
		}
		return true
	})
	return out
}
