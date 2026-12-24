// Go adapter for paint2blood. See ../README.md for the protocol. Standard library only.
//
// The originals are called from a generated test file inside their own package, added with
// `go test -overlay`, so unexported functions work and nothing is written to the project.
package main

import (
	"bufio"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
)

type Param struct {
	Name string `json:"name"`
	Kind string `json:"kind"`
}
type Use struct {
	What   string `json:"what"`
	Name   string `json:"name"`
	Origin string `json:"origin"`
}
type Function struct {
	Module  string  `json:"module"`
	Name    string  `json:"name"`
	Line    int     `json:"line"`
	Lines   int     `json:"lines"`
	Trouble string  `json:"trouble"`
	Params  []Param `json:"params"`
	Returns string  `json:"returns"`
	Uses    []Use   `json:"uses"`
}

var scalars = map[string]string{"int": "i64", "int64": "i64", "int32": "i32", "rune": "i32", "int16": "i16", "int8": "i8",
	"uint": "u64", "uint64": "u64", "uint32": "u32", "uint16": "u16", "uint8": "u8", "byte": "u8",
	"float64": "f64", "float32": "f32", "string": "str", "bool": "bool"}

func fail(args ...any) {
	fmt.Fprintln(os.Stderr, args...)
	os.Exit(1)
}

// kind is the Blood type for a Go type, or "" when there is none.
func kind(e ast.Expr) string {
	switch t := e.(type) {
	case *ast.Ident:
		return scalars[t.Name]
	case *ast.ParenExpr:
		return kind(t.X)
	case *ast.ArrayType:
		if inner := kind(t.Elt); inner != "" && t.Len == nil {
			return "Vec<" + inner + ">"
		}
	}
	return ""
}

func isError(e ast.Expr) bool {
	id, ok := e.(*ast.Ident)
	return ok && id.Name == "error"
}

type pkg struct {
	dir, module     string
	functions       map[string]bool
	vars, constants map[string]bool
	files           []*ast.File
}

type project struct {
	root, path string // the directory of go.mod, and its module path
	fset       *token.FileSet
	pkgs       []*pkg
	skipped    []string
}

func findRoot(dir string) (string, string) {
	for d := dir; ; d = filepath.Dir(d) {
		if data, err := os.ReadFile(filepath.Join(d, "go.mod")); err == nil {
			for _, line := range strings.Split(string(data), "\n") {
				if f := strings.Fields(line); len(f) >= 2 && f[0] == "module" {
					return d, strings.Trim(f[1], `"`)
				}
			}
		}
		if d == filepath.Dir(d) {
			fail("no go.mod in", dir, "or above it")
		}
	}
}

func load(src string) *project {
	src, err := filepath.Abs(src)
	if err != nil {
		fail(err)
	}
	info, err := os.Stat(src)
	if err != nil {
		fail(err)
	}
	only := ""
	if !info.IsDir() {
		only, src = src, filepath.Dir(src)
	}
	p := &project{fset: token.NewFileSet()}
	p.root, p.path = findRoot(src)
	byDir := map[string]*pkg{}
	err = filepath.WalkDir(src, func(path string, d os.DirEntry, err error) error {
		if err != nil {
			return err
		}
		name := d.Name()
		if d.IsDir() {
			if path != src && (strings.HasPrefix(name, ".") || strings.HasPrefix(name, "_") || name == "vendor" ||
				name == "testdata" || only != "" || nested(path)) {
				return filepath.SkipDir
			}
			return nil
		}
		if !strings.HasSuffix(name, ".go") || strings.HasSuffix(name, "_test.go") {
			return nil
		}
		f, err := parser.ParseFile(p.fset, path, nil, parser.SkipObjectResolution)
		if err != nil {
			p.skipped = append(p.skipped, err.Error())
			return nil
		}
		dir := filepath.Dir(path)
		if byDir[dir] == nil {
			rel, _ := filepath.Rel(p.root, dir)
			module := filepath.ToSlash(rel)
			if module == "." {
				module = f.Name.Name
			}
			byDir[dir] = &pkg{dir: dir, module: module, functions: map[string]bool{}, vars: map[string]bool{}, constants: map[string]bool{}}
			p.pkgs = append(p.pkgs, byDir[dir])
		}
		byDir[dir].files = append(byDir[dir].files, f)
		return nil
	})
	if err != nil {
		fail(err)
	}
	for _, k := range p.pkgs {
		for _, f := range k.files {
			for _, d := range f.Decls {
				switch d := d.(type) {
				case *ast.FuncDecl:
					if d.Recv == nil {
						k.functions[d.Name.Name] = true
					}
				case *ast.GenDecl:
					for _, s := range d.Specs {
						if v, ok := s.(*ast.ValueSpec); ok {
							for _, n := range v.Names {
								if d.Tok == token.CONST {
									k.constants[n.Name] = true
								} else {
									k.vars[n.Name] = true
								}
							}
						}
					}
				}
			}
		}
	}
	return p
}

func nested(dir string) bool {
	_, err := os.Stat(filepath.Join(dir, "go.mod"))
	return err == nil
}

// uses lists what a body touches outside itself, in reading order.
func (p *project) uses(k *pkg, f *ast.File, d *ast.FuncDecl) []Use {
	imports := map[string]string{}
	for _, i := range f.Imports {
		path, _ := strconv.Unquote(i.Path.Value)
		name := path[strings.LastIndex(path, "/")+1:]
		if i.Name != nil {
			name = i.Name.Name
		}
		imports[name] = path
	}
	local, params := map[string]bool{}, map[string]bool{}
	for _, field := range d.Type.Params.List {
		for _, n := range field.Names {
			params[n.Name], local[n.Name] = true, true
		}
	}
	ast.Inspect(d, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.AssignStmt:
			if n.Tok == token.DEFINE {
				for _, e := range n.Lhs {
					if id, ok := e.(*ast.Ident); ok {
						local[id.Name] = true
					}
				}
			}
		case *ast.ValueSpec:
			for _, id := range n.Names {
				local[id.Name] = true
			}
		case *ast.TypeSpec:
			local[n.Name.Name] = true
		case *ast.RangeStmt:
			if n.Tok == token.DEFINE {
				for _, e := range []ast.Expr{n.Key, n.Value} {
					if id, ok := e.(*ast.Ident); ok {
						local[id.Name] = true
					}
				}
			}
		case *ast.Field:
			for _, id := range n.Names {
				local[id.Name] = true
			}
		}
		return true
	})
	out := []Use{}
	note := func(what, name, origin string) { out = append(out, Use{what, name, origin}) }
	// written reports an assignment to e: to an element of an argument, or to a package variable.
	written := func(e ast.Expr) {
		deep := false
		for {
			switch t := e.(type) {
			case *ast.IndexExpr:
				e, deep = t.X, true
				continue
			case *ast.SliceExpr:
				e, deep = t.X, true
				continue
			case *ast.SelectorExpr:
				e = t.X
				continue
			case *ast.StarExpr:
				e, deep = t.X, true
				continue
			case *ast.ParenExpr:
				e = t.X
				continue
			case *ast.Ident:
				if deep && params[t.Name] {
					note("mutates", t.Name, "")
				} else if !local[t.Name] && k.vars[t.Name] {
					note("outer", "", "")
				}
			}
			return
		}
	}
	var visit func(n ast.Node) bool
	visit = func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.GoStmt, *ast.SendStmt, *ast.SelectStmt, *ast.ChanType:
			note("concurrent", "", "")
		case *ast.UnaryExpr:
			if n.Op == token.ARROW {
				note("concurrent", "", "")
			}
		case *ast.AssignStmt:
			if n.Tok != token.DEFINE {
				for _, e := range n.Lhs {
					written(e)
				}
			}
		case *ast.IncDecStmt:
			written(n.X)
		case *ast.CallExpr:
			target := ""
			switch fun := n.Fun.(type) {
			case *ast.Ident:
				target = fun.Name
			case *ast.SelectorExpr:
				if x, ok := fun.X.(*ast.Ident); ok && !local[x.Name] && (imports[x.Name] == "sort" ||
					imports[x.Name] == "slices" && (strings.HasPrefix(fun.Sel.Name, "Sort") || fun.Sel.Name == "Reverse")) {
					target = "sort"
				}
			}
			if (target == "copy" || target == "clear" || target == "sort") && len(n.Args) > 0 {
				written(&ast.IndexExpr{X: n.Args[0]})
			}
		case *ast.SelectorExpr:
			if x, ok := n.X.(*ast.Ident); ok && !local[x.Name] && imports[x.Name] != "" {
				path := imports[x.Name]
				if path == "unsafe" {
					note("unsafe", "", "")
				} else if path == p.path || strings.HasPrefix(path, p.path+"/") {
					note("function", n.Sel.Name, strings.TrimPrefix(strings.TrimPrefix(path, p.path), "/"))
				} else {
					note("module", n.Sel.Name, path)
				}
				return false
			}
			ast.Inspect(n.X, visit) // the selected name itself isn't a reference
			return false
		case *ast.KeyValueExpr:
			if _, ok := n.Key.(*ast.Ident); !ok {
				ast.Inspect(n.Key, visit)
			} else if id := n.Key.(*ast.Ident); k.constants[id.Name] || k.vars[id.Name] {
				ast.Inspect(n.Key, visit)
			}
			ast.Inspect(n.Value, visit)
			return false
		case *ast.Ident:
			switch {
			case local[n.Name]:
			case k.functions[n.Name]:
				note("function", n.Name, "")
			case k.constants[n.Name]:
				note("constant", n.Name, "")
			case k.vars[n.Name]:
				note("variable", n.Name, "")
			case n.Name == "print" || n.Name == "println" || n.Name == "recover":
				note("builtin", n.Name, "")
			}
		}
		return true
	}
	ast.Inspect(d.Body, visit)
	return out
}

func (p *project) each(do func(k *pkg, f *ast.File, d *ast.FuncDecl)) {
	for _, k := range p.pkgs {
		for _, f := range k.files {
			for _, decl := range f.Decls {
				if d, ok := decl.(*ast.FuncDecl); ok && d.Recv == nil && d.Body != nil && d.Name.Name != "init" && d.Name.Name != "main" && d.Name.Name != "_" {
					do(k, f, d)
				}
			}
		}
	}
}

func facts(src string) {
	p := load(src)
	found := []Function{}
	p.each(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		start, end := p.fset.Position(d.Pos()).Line, p.fset.Position(d.End()).Line
		fn := Function{Module: k.module, Name: d.Name.Name, Line: start, Lines: end - start + 1, Params: []Param{}, Uses: p.uses(k, f, d)}
		if d.Type.TypeParams != nil {
			fn.Trouble = "is generic"
		}
		for i, field := range d.Type.Params.List {
			if _, ok := field.Type.(*ast.Ellipsis); ok {
				fn.Trouble = "takes a variable number of arguments"
			}
			names := field.Names
			if len(names) == 0 {
				names = []*ast.Ident{{Name: "arg" + strconv.Itoa(i)}}
			}
			for _, n := range names {
				name := n.Name
				if name == "_" {
					name = "arg" + strconv.Itoa(len(fn.Params))
				}
				fn.Params = append(fn.Params, Param{name, kind(field.Type)})
			}
		}
		if r := d.Type.Results; r != nil {
			types := []ast.Expr{}
			for _, field := range r.List {
				for range max(1, len(field.Names)) {
					types = append(types, field.Type)
				}
			}
			if len(types) == 1 || len(types) == 2 && isError(types[1]) {
				fn.Returns = kind(types[0])
			}
		}
		found = append(found, fn)
	})
	if p.skipped == nil {
		p.skipped = []string{}
	}
	json.NewEncoder(os.Stdout).Encode(map[string]any{"root": src, "functions": found, "skipped": p.skipped})
}

// The generated file: decodes arguments, calls the function, encodes the reply.
const harness = `
func __p2bDecode(raw []byte, v __reflect.Value) error {
	if v.Kind() != __reflect.Slice {
		return __json.Unmarshal(raw, v.Addr().Interface())
	}
	var items []__json.RawMessage
	if err := __json.Unmarshal(raw, &items); err != nil {
		return err
	}
	v.Set(__reflect.MakeSlice(v.Type(), len(items), len(items)))
	for i := range items {
		if err := __p2bDecode(items[i], v.Index(i)); err != nil {
			return err
		}
	}
	return nil
}

func __p2bEncode(v __reflect.Value) (any, bool) {
	switch v.Kind() {
	case __reflect.Slice:
		out := make([]any, v.Len())
		for i := range out {
			var ok bool
			if out[i], ok = __p2bEncode(v.Index(i)); !ok {
				return nil, false
			}
		}
		return out, true
	case __reflect.String:
		return v.String(), __utf8.ValidString(v.String())
	}
	return v.Interface(), true
}

func __p2bArg[T any](raw []__json.RawMessage, i int) (out T) {
	if err := __p2bDecode(raw[i], __reflect.ValueOf(&out).Elem()); err != nil {
		__fmt.Fprintln(__os.Stderr, err)
		__os.Exit(3)
	}
	return out
}

func __p2bReply(value any, err error) string {
	if err != nil {
		return "{\"error\":\"error\"}"
	}
	if plain, ok := __p2bEncode(__reflect.ValueOf(value)); ok {
		if text, err := __json.Marshal(map[string]any{"ok": plain}); err == nil {
			return string(text)
		}
	}
	return "{\"skip\":\"not JSON\"}"
}

func __p2bSafe(call func() string) (reply string) {
	defer func() {
		if recover() != nil {
			reply = "{\"error\":\"panic\"}"
		}
	}()
	return call()
}

type __p2bRequest struct {
	Name string
	Args []__json.RawMessage
}

func TestMain(__m *__testing.M) {
	out := __os.NewFile(3, "replies")
	in := __bufio.NewReaderSize(__os.Stdin, 1<<20)
	timing := __os.Getenv("PAINT2BLOOD_TIME") != ""
	var batch []__p2bRequest
	for {
		line, err := in.ReadBytes('\n')
		if len(line) > 0 {
			var r __p2bRequest
			if err := __json.Unmarshal(line, &r); err != nil {
				__fmt.Fprintln(__os.Stderr, err)
				__os.Exit(3)
			}
			if timing {
				batch = append(batch, r)
			} else {
				__fmt.Fprintln(out, __p2bCall(r))
			}
		}
		if err != nil {
			break
		}
	}
	if timing {
		__fmt.Fprintf(out, "{\"ns\":%g}\n", __p2bTime(batch))
	}
	__os.Exit(0)
}

// __p2bLoop repeats a pass over all inputs for 200 ms and returns the best pass, in ns per call.
func __p2bLoop(calls int, pass func()) float64 {
	best, began := 1e300, __time.Now()
	for i := 0; i < 5 || __time.Since(began) < 200*__time.Millisecond; i++ {
		t := __time.Now()
		pass()
		if took := float64(__time.Since(t).Nanoseconds()) / float64(calls); took < best { // no min() before Go 1.21
			best = took
		}
	}
	return best
}
`

func readFunctions() []Function {
	var out []Function
	in := json.NewDecoder(bufio.NewReader(os.Stdin))
	for in.More() {
		var f Function
		if err := in.Decode(&f); err != nil {
			fail(err)
		}
		out = append(out, f)
	}
	return out
}

func binary(work, module string) string {
	return filepath.Join(work, fmt.Sprintf("%x.test", sha256.Sum256([]byte(module)))[:24]+".test")
}

func prepare(root, work string) {
	wanted := map[string]bool{}
	for _, f := range readFunctions() {
		wanted[f.Module+"."+f.Name] = true
	}
	p := load(root)
	for _, k := range p.pkgs {
		var calls, times strings.Builder
		print := func(e ast.Expr) string { // the parameter's own type, spelled as in the source
			start, end := p.fset.Position(e.Pos()), p.fset.Position(e.End())
			data, _ := os.ReadFile(start.Filename)
			return string(data[start.Offset:end.Offset])
		}
		n := 0
		for _, f := range k.files {
			for _, decl := range f.Decls {
				d, ok := decl.(*ast.FuncDecl)
				if !ok || d.Recv != nil || !wanted[k.module+"."+d.Name.Name] {
					continue
				}
				n++
				var types []string
				for _, field := range d.Type.Params.List {
					for range max(1, len(field.Names)) {
						types = append(types, print(field.Type))
					}
				}
				args, fields, loads, sent := []string{}, []string{}, []string{}, []string{}
				for i, t := range types {
					args = append(args, fmt.Sprintf("__p2bArg[%s](r.Args, %d)", t, i))
					fields = append(fields, fmt.Sprintf("a%d %s", i, t))
					loads = append(loads, fmt.Sprintf("__p2bArg[%s](r.Args, %d)", t, i))
					sent = append(sent, fmt.Sprintf("x.a%d", i))
				}
				result := d.Type.Results.List
				two := d.Type.Results.NumFields() == 2
				fmt.Fprintf(&calls, "\tcase %q:\n\t\treturn __p2bSafe(func() string {\n", d.Name.Name)
				if two {
					fmt.Fprintf(&calls, "\t\t\tv, err := %s(%s)\n\t\t\treturn __p2bReply(v, err)\n\t\t})\n", d.Name.Name, strings.Join(args, ", "))
				} else {
					fmt.Fprintf(&calls, "\t\t\treturn __p2bReply(%s(%s), nil)\n\t\t})\n", d.Name.Name, strings.Join(args, ", "))
				}
				blank := ""
				if two {
					blank = ", _"
				}
				fmt.Fprintf(&times, `	case %q:
		type input struct{ %s }
		inputs := []input{}
		for _, r := range batch {
			inputs = append(inputs, input{%s})
		}
		kept := make([]%s, len(inputs))
		return __p2bLoop(len(inputs), func() {
			for i := range inputs {
				x := &inputs[i]
				kept[i]%s = %s(%s)
			}
		})
`, d.Name.Name, strings.Join(fields, "; "), strings.Join(loads, ", "), print(result[0].Type), blank, d.Name.Name, strings.Join(sent, ", "))
			}
		}
		if n == 0 {
			continue
		}
		code := "package " + k.files[0].Name.Name + `

import (
	__bufio "bufio"
	__json "encoding/json"
	__fmt "fmt"
	__os "os"
	__reflect "reflect"
	__testing "testing"
	__time "time"
	__utf8 "unicode/utf8"
)
` + harness + "\nfunc __p2bCall(r __p2bRequest) string {\n\tswitch r.Name {\n" + calls.String() + "\t}\n\treturn \"{\\\"skip\\\":\\\"unknown\\\"}\"\n}\n" +
			"\nfunc __p2bTime(batch []__p2bRequest) float64 {\n\tswitch batch[0].Name {\n" + times.String() + "\t}\n\treturn 0\n}\n"
		file := binary(work, k.module) + ".go"
		check(os.WriteFile(file, []byte(code), 0o644))
		// Hide the package's own tests, which may have a TestMain of their own.
		replace := map[string]string{filepath.Join(k.dir, "paint2blood_test.go"): file}
		tests, _ := filepath.Glob(filepath.Join(k.dir, "*_test.go"))
		for _, t := range tests {
			replace[t] = ""
		}
		overlay, _ := json.Marshal(map[string]any{"Replace": replace})
		check(os.WriteFile(file+".json", overlay, 0o644))
		cmd := exec.Command("go", "test", "-c", "-vet=off", "-overlay", file+".json", "-o", binary(work, k.module), ".")
		cmd.Dir = k.dir
		if out, err := cmd.CombinedOutput(); err != nil {
			fail(string(out))
		}
	}
}

func check(err error) {
	if err != nil {
		fail(err)
	}
}

// run passes the requests on to the test binary of their package. All of one call are for one package.
func run(root, work string, timing bool) {
	in := bufio.NewReaderSize(os.Stdin, 1<<20)
	first, err := in.ReadBytes('\n')
	check(err)
	var r struct{ Module string }
	check(json.Unmarshal(first, &r))
	cmd := exec.Command(binary(work, r.Module))
	cmd.Dir = dirOf(root)
	stdin, err := cmd.StdinPipe()
	check(err)
	cmd.Stdout, cmd.Stderr = os.Stderr, os.Stderr
	cmd.ExtraFiles = []*os.File{os.Stdout}
	if timing {
		cmd.Env = append(os.Environ(), "PAINT2BLOOD_TIME=1")
	}
	check(cmd.Start())
	go func() {
		stdin.Write(first)
		in.WriteTo(stdin)
		stdin.Close()
	}()
	if err := cmd.Wait(); err != nil {
		os.Exit(1)
	}
}

func dirOf(path string) string {
	if info, err := os.Stat(path); err == nil && !info.IsDir() {
		return filepath.Dir(path)
	}
	return path
}

func main() {
	args := os.Args[1:]
	switch {
	case len(args) == 2 && args[0] == "facts":
		facts(args[1])
	case len(args) == 2 && args[0] == "trees":
		trees(args[1])
	case len(args) == 3 && args[0] == "prepare":
		prepare(args[1], args[2])
	case len(args) == 3 && (args[0] == "run" || args[0] == "time"):
		run(args[1], args[2], args[0] == "time")
	default:
		fail("usage: main facts SRC | trees SRC | prepare SRC WORK | run SRC WORK | time SRC WORK")
	}
}
