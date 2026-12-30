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
	"go/build"
	"go/constant"
	"go/parser"
	"go/token"
	"go/types"
	"maps"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"unicode/utf8"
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
	// Inputs that are worth a try, each as JSON.
	Hints []string `json:"hints,omitempty"`
	// Small whole numbers and characters that the body compares with something or sets something to.
	Numbers []int64 `json:"numbers,omitempty"`
	// The structs that only the body has a value of.
	Within []string `json:"within,omitempty"`
}

var scalars = map[string]string{"int": "i64", "int64": "i64", "int32": "i32", "rune": "i32", "int16": "i16", "int8": "i8",
	"uint": "u64", "uint64": "u64", "uint32": "u32", "uint16": "u16", "uint8": "u8", "byte": "u8",
	"float64": "f64", "float32": "f32", "string": "str", "bool": "bool"}

func fail(args ...any) {
	fmt.Fprintln(os.Stderr, args...)
	os.Exit(1)
}

var plainName = regexp.MustCompile(`^[\w./-]+$`)

// kind describes a Go type as ../README.md says, or "" when nothing fits. The type is read as file f of package k
// spells it; open holds the named types being described: inside those their name is enough.
func (p *project) kind(k *pkg, f *ast.File, e ast.Expr, open ...*ast.TypeSpec) string {
	switch t := e.(type) {
	case *ast.Ident:
		if k.types[t.Name] != nil {
			return p.named(k, k.types[t.Name], open)
		}
		if t.Name == "any" {
			return "i64" // taken for an int, as a type parameter would be
		}
		return scalars[t.Name]
	case *ast.InterfaceType:
		if len(t.Methods.List) == 0 {
			return "i64"
		}
	case *ast.SelectorExpr:
		if x, ok := t.X.(*ast.Ident); ok {
			if of := p.imported(importsOf(f)[x.Name]); of != nil && of.types[t.Sel.Name] != nil {
				return p.named(of, of.types[t.Sel.Name], open)
			}
		}
	case *ast.ParenExpr:
		return p.kind(k, f, t.X, open...)
	case *ast.StarExpr:
		inner := p.kind(k, f, t.X, open...)
		if inner == "" || strings.HasPrefix(inner, "Option<") {
			return ""
		}
		// In a type that contains itself Blood needs a box there.
		if p.links(k, f, t.X) {
			inner = "Box<" + inner + ">"
		}
		return "Option<" + inner + ">"
	case *ast.ArrayType:
		if inner := p.kind(k, f, t.Elt, open...); inner != "" && t.Len == nil {
			return "Vec<" + inner + ">"
		} else if n := k.length(t.Len); inner != "" && n > 0 {
			return fmt.Sprintf("[%s; %d]", inner, n)
		}
	case *ast.Ellipsis:
		return p.kind(k, f, &ast.ArrayType{Elt: t.Elt}, open...)
	case *ast.FuncType:
		return p.function(k, f, t)
	case *ast.MapType:
		key, inner := p.kind(k, f, t.Key, open...), p.kind(k, f, t.Value, open...)
		if s, ok := t.Value.(*ast.StructType); ok && len(s.Fields.List) == 0 && key != "" {
			inner = "()"
		}
		if inner != "" && (key == "str" || len(key) > 1 && len(key) < 4 && (key[0] == 'i' || key[0] == 'u')) {
			if inner == "()" {
				return "Set<" + key + ">"
			}
			return "Map<" + key + ", " + inner + ">"
		}
	}
	return ""
}

// length is that of an array, when it is a number or a constant that is one, or 0.
func (k *pkg) length(e ast.Expr) int {
	switch t := e.(type) {
	case *ast.BasicLit:
		n, _ := strconv.ParseInt(t.Value, 0, 32)
		return int(n)
	case *ast.Ident:
		return k.sizes[t.Name]
	}
	return 0
}

// The functions that both sides have, by what they take and give. See helpers/src/given.blood, and __p2bGiven below.
var given = map[string]string{
	"fn(i64, i64) -> i64":  `"up", "down", "sum", "least"`,
	"fn(i64, i64) -> bool": `"less", "more"`,
	"fn(i64) -> bool":      `"even", "above"`,
	"fn(i64) -> i64":       `"half", "bowl", "down"`,
	"fn(i32) -> bool":      `"letter", "space", "low"`,
	"fn(i32) -> i32":       `"upper", "next", "drop"`,
	"fn(f64) -> f64":       `"half", "bowl", "down", "hill"`,
}

// function is the kind of a function type, of int, float64 and bool as they are.
func (p *project) function(k *pkg, f *ast.File, t *ast.FuncType) string {
	all := []string{}
	add := func(list *ast.FieldList) bool {
		for _, x := range list.List {
			id, ok := x.Type.(*ast.Ident)
			if !ok || k.types[id.Name] != nil || id.Name != "int" && id.Name != "float64" && id.Name != "bool" && id.Name != "rune" {
				return false
			}
			for range max(1, len(x.Names)) {
				all = append(all, scalars[id.Name])
			}
		}
		return true
	}
	if t.TypeParams != nil || t.Results == nil || !add(t.Params) || !add(t.Results) || t.Results.NumFields() != 1 {
		return ""
	}
	name := "fn(" + strings.Join(all[:len(all)-1], ", ") + ") -> " + all[len(all)-1]
	if given[name] == "" {
		return ""
	}
	return name + "{" + given[name] + "}"
}

// told: a function of this kind can be in a result, where it is known by what it gives.
func told(kind string) bool {
	return !strings.Contains(kind, "fn(i64) ->")
}

// named is the kind of a type the project declares: a struct whose fields all have one, or what else it stands for.
func (p *project) named(k *pkg, s *declared, open []*ast.TypeSpec) string {
	if s.spec.TypeParams != nil {
		return ""
	}
	if slices.Contains(open, s.spec) {
		if _, ok := s.spec.Type.(*ast.StructType); ok {
			return k.module + "." + s.spec.Name.Name // inside itself its name stands for it
		}
		return ""
	}
	open = append(slices.Clone(open), s.spec)
	t, ok := s.spec.Type.(*ast.StructType)
	if !ok {
		return p.kind(k, s.file, s.spec.Type, open...)
	}
	fields := []string{}
	for _, x := range fieldsOf(t) {
		inner := p.kind(k, s.file, x.kind, open...)
		if inner == "" || !told(inner) || x.name == "_" || !plainName.MatchString(x.name) {
			return ""
		}
		fields = append(fields, x.name+": "+inner)
	}
	name := k.module + "." + s.spec.Name.Name
	if len(fields) == 0 || !plainName.MatchString(name) {
		return ""
	}
	return name + "{" + strings.Join(fields, ", ") + "}"
}

// imported is the project's package with an import path, or nil.
func (p *project) imported(path string) *pkg {
	for _, k := range p.pkgs {
		if rel, err := filepath.Rel(p.root, k.dir); err == nil && path != "" && path == strings.TrimSuffix(p.path+"/"+filepath.ToSlash(rel), "/.") {
			return k
		}
	}
	inside, ok := strings.CutPrefix(path, p.path)
	if !ok || path == "" || inside != "" && inside[0] != '/' {
		return nil
	}
	if k, known := p.others[path]; known {
		return k
	}
	// One outside of what is ported still says what its types and constraints are.
	p.others[path] = nil
	dir := filepath.Join(p.root, inside)
	names, _ := filepath.Glob(filepath.Join(dir, "*.go"))
	for _, name := range names {
		if fits, err := build.Default.MatchFile(dir, filepath.Base(name)); err != nil || !fits || strings.HasSuffix(name, "_test.go") || inside != "" && nested(dir) {
			continue
		}
		if f, err := parser.ParseFile(p.fset, name, nil, parser.SkipObjectResolution); err == nil {
			if p.others[path] == nil {
				p.others[path] = p.newPkg(dir, f)
			}
			p.others[path].files = append(p.others[path].files, f)
		}
	}
	if k := p.others[path]; k != nil {
		k.declare()
	}
	return p.others[path]
}

func (p *project) newPkg(dir string, f *ast.File) *pkg {
	rel, _ := filepath.Rel(p.root, dir)
	module := filepath.ToSlash(rel)
	if module == "." {
		module = f.Name.Name
	}
	return &pkg{dir: dir, module: module, types: map[string]*declared{}, functions: map[string]bool{}, sizes: map[string]int{}, vars: map[string]bool{}, constants: map[string]bool{},
		errors: map[string]bool{}, chosen: map[*ast.FuncDecl]string{}, made: map[string]made{}}
}

func importsOf(f *ast.File) map[string]string {
	imports := map[string]string{}
	for _, i := range f.Imports {
		path, _ := strconv.Unquote(i.Path.Value)
		name := path[strings.LastIndex(path, "/")+1:]
		if i.Name != nil {
			name = i.Name.Name
		}
		imports[name] = path
	}
	return imports
}

// spell writes a type for the generated file, which imports each package under a name of its own.
func (p *project) spell(k *pkg, f *ast.File, e ast.Expr, imports map[string]string) string {
	switch t := e.(type) {
	case *ast.StarExpr:
		return "*" + p.spell(k, f, t.X, imports)
	case *ast.SelectorExpr:
		path := importsOf(f)[t.X.(*ast.Ident).Name]
		if imports[path] == "" {
			imports[path] = "__p2bPkg" + strconv.Itoa(len(imports))
		}
		made := ""
		if of := p.imported(path); of != nil {
			made = of.made[t.Sel.Name].spelled
		}
		return imports[path] + "." + t.Sel.Name + made
	case *ast.ParenExpr:
		return p.spell(k, f, t.X, imports)
	case *ast.ArrayType:
		if t.Len != nil {
			return fmt.Sprintf("[%d]", k.length(t.Len)) + p.spell(k, f, t.Elt, imports)
		}
		return "[]" + p.spell(k, f, t.Elt, imports)
	case *ast.Ellipsis:
		return "[]" + p.spell(k, f, t.Elt, imports)
	case *ast.StructType:
		return "struct{}" // in a set
	case *ast.InterfaceType:
		return "interface{}"
	case *ast.FuncType:
		all := []string{}
		for _, x := range t.Params.List {
			for range max(1, len(x.Names)) {
				all = append(all, p.spell(k, f, x.Type, imports))
			}
		}
		return "func(" + strings.Join(all, ", ") + ") " + p.spell(k, f, t.Results.List[0].Type, imports)
	case *ast.MapType:
		return "map[" + p.spell(k, f, t.Key, imports) + "]" + p.spell(k, f, t.Value, imports)
	}
	return e.(*ast.Ident).Name + k.made[e.(*ast.Ident).Name].spelled
}

// results lists a function's result types without a trailing error, and says whether there was one.
func results(d *ast.FuncDecl) ([]ast.Expr, bool) {
	out := []ast.Expr{}
	if d.Type.Results != nil {
		for _, field := range d.Type.Results.List {
			for range max(1, len(field.Names)) {
				out = append(out, field.Type)
			}
		}
	}
	if len(out) > 0 && isError(out[len(out)-1]) {
		return out[:len(out)-1], true
	}
	return out, false
}

func isError(e ast.Expr) bool {
	id, ok := e.(*ast.Ident)
	return ok && id.Name == "error"
}

type declared struct {
	spec   *ast.TypeSpec
	file   *ast.File
	inside bool // a function declares it
}

type pkg struct {
	inner           map[string]string // what the names of some functions have after them, see tellApart
	types           map[string]*declared
	dir, module     string
	functions       map[string]bool
	sizes           map[string]int // the constants that are a plain number
	vars, constants map[string]bool
	errors          map[string]bool          // variables that always hold the same error
	chosen          map[*ast.FuncDecl]string // the types a generic function is ported for, as in [int, string]
	made            map[string]made          // the same for a generic type
	files           []*ast.File
}

type made struct {
	of      []ast.Expr
	spelled string
}

type project struct {
	root, path string // the directory of go.mod, and its module path
	fset       *token.FileSet
	pkgs       []*pkg
	others     map[string]*pkg // those outside of what is ported, by import path
	skipped    []string
	at         *pkg // the package whose functions are described: only it sees its own fields
	homes      map[*ast.FuncDecl]method
	methods    map[string]method // those that something uses, by place and name
	done       map[*ast.FuncDecl]*effects
	nilMaps    map[*ast.FuncDecl]bool
	stricts    map[[2]any]bool
	echoes     map[*ast.FuncDecl]int
	sures      map[*ast.FuncDecl]bool
	replacing  map[*ast.FuncDecl]bool
	cutting    map[*ast.FuncDecl]bool
	keeps      map[*ast.FuncDecl]reach
	gives      map[*ast.FuncDecl]lead // what the results may lead into
	rounds     map[*ast.TypeSpec]bool // whether a type is linked to itself by pointers
	checked    *checker
	besides    map[*ast.FuncDecl]string
	tables     map[types.Object]ast.Expr // the variables that nothing changes
	nils       map[*types.Var]bool       // the lists in structs that are compared with nil, see nils.go
	looked     int                       // how often those were looked for
	extra      map[*ast.FuncDecl]bool    // generic functions for a second type, see second.go
	failed     map[*ast.FuncDecl]string  // what this adapter can't handle, and why
}

// try does something for one function. When that fails, the others go on.
func (p *project) try(d *ast.FuncDecl, do func()) {
	defer func() {
		if why := recover(); why != nil {
			if p.failed == nil {
				p.failed = map[*ast.FuncDecl]string{}
			}
			p.failed[d] = fmt.Sprintf("the adapter failed on it: %v", why)
		}
	}()
	do()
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
	p := &project{fset: token.NewFileSet(), others: map[string]*pkg{}, rounds: map[*ast.TypeSpec]bool{}, cutting: map[*ast.FuncDecl]bool{}, replacing: map[*ast.FuncDecl]bool{}, sures: map[*ast.FuncDecl]bool{}, echoes: map[*ast.FuncDecl]int{}, stricts: map[[2]any]bool{}, nilMaps: map[*ast.FuncDecl]bool{}, besides: map[*ast.FuncDecl]string{}, keeps: map[*ast.FuncDecl]reach{}}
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
		// A file for another system, or behind a build tag, isn't in the program that gets built.
		if fits, err := build.Default.MatchFile(filepath.Dir(path), name); err == nil && !fits {
			return nil
		}
		f, err := parser.ParseFile(p.fset, path, nil, parser.SkipObjectResolution)
		if err != nil {
			p.skipped = append(p.skipped, err.Error())
			return nil
		}
		dir := filepath.Dir(path)
		if byDir[dir] == nil {
			byDir[dir] = p.newPkg(dir, f)
			p.pkgs = append(p.pkgs, byDir[dir])
		}
		byDir[dir].files = append(byDir[dir].files, f)
		return nil
	})
	if err != nil {
		fail(err)
	}
	slices.SortFunc(p.pkgs, func(a, b *pkg) int { return strings.Compare(a.dir, b.dir) })
	for _, k := range p.pkgs {
		k.declare()
		k.tellApart()
	}
	p.settle()
	p.raise()
	p.homes, p.methods = map[*ast.FuncDecl]method{}, map[string]method{}
	p.each(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		p.homes[d] = method{k, f, d}
		if d.Type.TypeParams != nil && d.Recv == nil {
			if one, ok := p.choose(k, f, d.Type.TypeParams, d); ok {
				d.Type.TypeParams = nil
				k.chosen[d] = one.spelled
			}
		}
	})
	p.plain()
	return p
}

// declare notes what the package has under which name.
func (k *pkg) declare() {
	for _, f := range k.files {
		for _, d := range f.Decls {
			switch d := d.(type) {
			case *ast.FuncDecl:
				if d.Recv == nil {
					k.functions[d.Name.Name] = true
				}
			case *ast.GenDecl:
				for _, s := range d.Specs {
					if t, ok := s.(*ast.TypeSpec); ok {
						k.types[t.Name.Name] = &declared{spec: t, file: f}
					}
					if v, ok := s.(*ast.ValueSpec); ok {
						for i, n := range v.Names {
							if d.Tok == token.CONST {
								k.constants[n.Name] = true
								if i < len(v.Values) {
									if x, ok := v.Values[i].(*ast.BasicLit); ok && x.Kind == token.INT {
										k.sizes[n.Name] = k.length(x)
									}
								}
							} else {
								k.vars[n.Name] = true
							}
						}
					}
				}
			}
		}
	}
	k.findErrors()
}

// findErrors notes the variables made with errors.New or fmt.Errorf that nothing in the package sets again.
func (k *pkg) findErrors() {
	// The package's own types of errors.
	own := map[string]bool{}
	for _, f := range k.files {
		for _, d := range f.Decls {
			if d, ok := d.(*ast.FuncDecl); ok && d.Recv != nil && d.Name.Name == "Error" {
				of, _ := receiver(d)
				own[of] = true
			}
		}
	}
	for name, s := range k.types {
		if t, ok := s.spec.Type.(*ast.StructType); ok {
			for _, x := range t.Fields.List {
				if id, ok := x.Type.(*ast.Ident); ok && len(x.Names) == 0 && own[id.Name] {
					own[name] = true
				}
			}
		}
	}
	for _, f := range k.files {
		for _, d := range f.Decls {
			g, ok := d.(*ast.GenDecl)
			if !ok || g.Tok != token.VAR {
				continue
			}
			for _, s := range g.Specs {
				v := s.(*ast.ValueSpec)
				for i, n := range v.Names {
					if len(v.Values) != len(v.Names) {
						break
					}
					value := v.Values[i]
					if x, ok := value.(*ast.UnaryExpr); ok && x.Op == token.AND {
						value = x.X
					}
					if x, ok := value.(*ast.CompositeLit); ok {
						if id, ok := x.Type.(*ast.Ident); ok && own[id.Name] {
							k.errors[n.Name] = true
						}
					}
					if id, ok := value.(*ast.Ident); ok && k.errors[id.Name] {
						k.errors[n.Name] = true
					}
					if c, ok := v.Values[i].(*ast.CallExpr); ok {
						if s, ok := c.Fun.(*ast.SelectorExpr); ok {
							x, _ := s.X.(*ast.Ident)
							k.errors[n.Name] = x != nil && (x.Name == "errors" && s.Sel.Name == "New" || x.Name == "fmt" && s.Sel.Name == "Errorf")
						}
					}
				}
			}
		}
	}
	for _, f := range k.files {
		ast.Inspect(f, func(n ast.Node) bool {
			switch n := n.(type) {
			case *ast.AssignStmt:
				for _, e := range n.Lhs {
					if id, ok := e.(*ast.Ident); ok && n.Tok != token.DEFINE {
						delete(k.errors, id.Name)
					}
				}
			case *ast.UnaryExpr:
				if id, ok := n.X.(*ast.Ident); ok && n.Op == token.AND {
					delete(k.errors, id.Name)
				}
			}
			return true
		})
	}
}

// choose writes one type in the place of each type parameter in `where`, the first of these that its constraint allows.
func (p *project) choose(k *pkg, f *ast.File, params *ast.FieldList, where any) (made, bool) {
	open, names := map[string]ast.Expr{}, []string{}
	for _, field := range params.List {
		for _, n := range field.Names {
			open[n.Name] = nil
			names = append(names, n.Name)
		}
	}
	for range names { // a constraint may name another parameter
		for _, field := range params.List {
			for _, n := range field.Names {
				if open[n.Name] == nil {
					open[n.Name] = p.allowed(k, f, field.Type, open)
				}
			}
		}
	}
	out, spelled := made{}, []string{}
	for _, name := range names {
		if open[name] == nil {
			return made{}, false
		}
		out.of = append(out.of, open[name])
		spelled = append(spelled, p.spell(k, f, open[name], map[string]string{}))
	}
	out.spelled = "[" + strings.Join(spelled, ", ") + "]"
	swap(where, open)
	return out, true
}

var candidates = []string{"int", "float64", "string", "uint", "int64", "uint64", "int32", "uint32", "uint8", "bool"}

// allowed is a type that fits a constraint, or nil when that can't be told.
func (p *project) allowed(k *pkg, f *ast.File, e ast.Expr, open map[string]ast.Expr) ast.Expr {
	if one := p.members(k, f, e); one != nil {
		for _, name := range candidates {
			if one(name) {
				return ast.NewIdent(name)
			}
		}
		return nil
	}
	if i, ok := e.(*ast.InterfaceType); ok && len(i.Methods.List) == 1 && len(i.Methods.List[0].Names) == 0 {
		e = i.Methods.List[0].Type
	}
	if t, ok := e.(*ast.UnaryExpr); ok && t.Op == token.TILDE {
		e = t.X
	}
	// ~[]E and ~map[K]V, once E, K and V are known.
	fill := func(e ast.Expr) ast.Expr {
		if id, ok := e.(*ast.Ident); ok {
			if t, is := open[id.Name]; is {
				return t
			}
			if scalars[id.Name] != "" {
				return e
			}
		}
		return nil
	}
	switch t := e.(type) {
	case *ast.ArrayType:
		if of := fill(t.Elt); of != nil && t.Len == nil {
			return &ast.ArrayType{Elt: of}
		}
	case *ast.MapType:
		if key, of := fill(t.Key), fill(t.Value); key != nil && of != nil {
			return &ast.MapType{Key: key, Value: of}
		}
	}
	return nil
}

// members tells which plain types a constraint allows, or is nil when it asks for more than being one of them.
func (p *project) members(k *pkg, f *ast.File, e ast.Expr) func(name string) bool {
	switch t := e.(type) {
	case *ast.ParenExpr:
		return p.members(k, f, t.X)
	case *ast.UnaryExpr:
		if t.Op == token.TILDE {
			return p.members(k, f, t.X)
		}
	case *ast.BinaryExpr:
		a, b := p.members(k, f, t.X), p.members(k, f, t.Y)
		if a == nil {
			return b // the other half, such as ~[]byte, is never chosen
		}
		if b == nil {
			return a
		}
		return func(name string) bool { return a(name) || b(name) }
	case *ast.InterfaceType:
		every := []func(string) bool{}
		for _, m := range t.Methods.List {
			one := p.members(k, f, m.Type)
			if len(m.Names) > 0 || one == nil {
				return nil
			}
			every = append(every, one)
		}
		return func(name string) bool {
			return !slices.ContainsFunc(every, func(one func(string) bool) bool { return !one(name) })
		}
	case *ast.Ident:
		if s := k.types[t.Name]; s != nil {
			if s.spec.TypeParams != nil {
				return nil
			}
			if _, ok := s.spec.Type.(*ast.InterfaceType); !ok && !s.spec.Assign.IsValid() {
				return nil
			}
			return p.members(k, s.file, s.spec.Type)
		}
		if t.Name == "any" || t.Name == "comparable" {
			return func(string) bool { return true }
		}
		if scalars[t.Name] != "" {
			return func(name string) bool { return name == t.Name }
		}
	case *ast.SelectorExpr:
		x, ok := t.X.(*ast.Ident)
		if !ok {
			return nil
		}
		path := importsOf(f)[x.Name]
		if of := p.imported(path); of != nil {
			return p.members(of, f, t.Sel)
		}
		if path == "cmp" || path == "golang.org/x/exp/constraints" {
			whole, unsigned, float := regexp.MustCompile(`^int`), regexp.MustCompile(`^uint`), regexp.MustCompile(`^float`)
			switch t.Sel.Name {
			case "Ordered":
				return func(name string) bool { return name != "bool" }
			case "Signed":
				return whole.MatchString
			case "Unsigned":
				return unsigned.MatchString
			case "Integer":
				return func(name string) bool { return whole.MatchString(name) || unsigned.MatchString(name) }
			case "Float":
				return float.MatchString
			}
		}
	}
	return nil
}

func nested(dir string) bool {
	_, err := os.Stat(filepath.Join(dir, "go.mod"))
	return err == nil
}

// look lists what a body touches outside itself, in reading order, and what it changes through pointers.
func (p *project) look(c *checker, k *pkg, f *ast.File, d *ast.FuncDecl, gives map[*ast.FuncDecl]lead) *effects {
	found := &effects{uses: []Use{}, through: map[int]bool{}, deep: map[int]bool{}, sets: map[int]map[string]bool{}, nils: asksNil(c, d)}
	imports := importsOf(f)
	local, given := map[string]bool{}, inputs(d)
	texts := map[string]bool{} // builders of text made here: printing into one touches nothing else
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
				if t, ok := n.Type.(*ast.SelectorExpr); ok {
					texts[id.Name] = t.Sel.Name == "Builder" || t.Sel.Name == "Buffer"
				}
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
	note := func(what, name, origin string) { found.uses = append(found.uses, Use{what, name, origin}) }
	at := p.leadsOf(c, d, gives)
	// written reports an assignment to e: to an element of an argument, or to a package variable.
	objects := c.given(d)
	// The own memory of what input i points to, or a pointer to it.
	own := func(i int, e ast.Expr) bool {
		o, outside := at.root(e)
		t := c.info.TypeOf(e)
		return o != nil && t != nil && i < len(objects) && o == objects[i] && outside <= 1 && (outside == 0 || !isPointerType(t)) && !at.crosses(e)
	}
	written := func(e ast.Expr) {
		o, outside := at.root(e)
		found.linked = found.linked || at.crosses(e)
		if o == nil {
			return
		}
		r := reach(0)
		if outside > 0 {
			r = at.to[o].is
		}
		if outside > 1 {
			r = at.to[o].all()
		}
		if !local[o.Name()] && k.vars[o.Name()] {
			note("outer", "", "")
		}
		for i, x := range given {
			if _, many := x.kind.(*ast.Ellipsis); i > 62 || r&(1<<i) == 0 {
				continue
			} else if many {
				note("mutates", x.name, "")
			} else {
				found.through[i] = true
				t := c.info.TypeOf(e)
				p, link := t, false
				if t != nil && isPointerType(t) {
					p = types.Unalias(t).(*types.Pointer).Elem()
					link = c.linkTo(p)
				}
				if found.sets[i] == nil {
					found.sets[i] = map[string]bool{}
				}
				for _, name := range at.structs(e, t == nil || refers(t) && !link) {
					found.sets[i][name] = true
				}
				if o != objects[i] || outside != 1 || t == nil || refers(t) && !link {
					found.deep[i] = true
				}
			}
		}
	}
	var visit func(n ast.Node) bool
	visit = func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.GoStmt, *ast.SendStmt, *ast.SelectStmt, *ast.ChanType:
			note("concurrent", "", "")
		case *ast.UnaryExpr:
			if n.Op == token.AND && c.info.TypeOf(n.X) != nil && c.linkTo(c.info.TypeOf(n.X)) {
				found.linked = true
			}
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
			if c.info.Types[n].Value != nil {
				return false // a constant, such as unsafe.Sizeof(x)
			}
			at.handsOn(n, func(h handed) {
				h.whole = own(h.from, h.x)
				found.handed = append(found.handed, h)
			})
			if to, _ := at.called(n); to != nil {
				found.calls = append(found.calls, to)
			}
			if id, ok := ast.Unparen(n.Fun).(*ast.Ident); ok && id.Name == "new" && c.info.Types[id].IsBuiltin() && c.linkTo(c.info.TypeOf(n.Args[0])) {
				found.linked = true
			}
			target := ""
			switch fun := n.Fun.(type) {
			case *ast.Ident:
				target = fun.Name
			case *ast.SelectorExpr:
				if x, ok := fun.X.(*ast.Ident); ok && !local[x.Name] && imports[x.Name] == "fmt" && strings.HasPrefix(fun.Sel.Name, "Fprint") && len(n.Args) > 0 {
					if to, ok := n.Args[0].(*ast.UnaryExpr); ok && to.Op == token.AND {
						if id, ok := to.X.(*ast.Ident); ok && texts[id.Name] {
							for _, e := range n.Args[1:] {
								ast.Inspect(e, visit)
							}
							return false
						}
					}
				}
				if x, ok := fun.X.(*ast.Ident); ok && !local[x.Name] && (imports[x.Name] == "sort" ||
					imports[x.Name] == "slices" && (strings.HasPrefix(fun.Sel.Name, "Sort") || fun.Sel.Name == "Reverse")) {
					target = "sort"
				} else if ok && !local[x.Name] && imports[x.Name] == "maps" && (fun.Sel.Name == "Copy" || fun.Sel.Name == "DeleteFunc") {
					target = "copy"
				}
			}
			if s, ok := n.Fun.(*ast.SelectorExpr); ok && len(n.Args) == 2 && strings.HasPrefix(s.Sel.Name, "PutUint") {
				target = "copy" // binary.BigEndian.PutUint64
			}
			if (target == "copy" || target == "clear" || target == "delete" || target == "sort") && len(n.Args) > 0 {
				written(&ast.IndexExpr{X: n.Args[0]})
			}
		case *ast.SelectorExpr:
			if x, ok := n.X.(*ast.Ident); ok && !local[x.Name] && imports[x.Name] != "" {
				path := imports[x.Name]
				if of := p.imported(path); of != nil && (of.types[n.Sel.Name] != nil || of.constants[n.Sel.Name] || of.errors[n.Sel.Name] || p.steadily(c, n.Sel)) {
					return false // a type or constant touches nothing, and an error only says that something failed
				}
				if path == "unsafe" {
					note("unsafe", "", "")
				} else if path == p.path || strings.HasPrefix(path, p.path+"/") {
					if p.noteErrorful(c, n.Sel, note) {
						return false
					}
					origin := strings.TrimPrefix(strings.TrimPrefix(path, p.path), "/")
					if of := p.imported(path); of != nil {
						origin = of.from(k)
					}
					note("function", n.Sel.Name, origin)
				} else {
					note("module", n.Sel.Name, path)
				}
				return false
			}
			p.noteMethod(c, n, note)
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
			case k.functions[n.Name] && p.noteErrorful(c, n, note):
			case k.functions[n.Name]:
				note("function", n.Name+k.inner[n.Name], "")
			case k.constants[n.Name]:
				note("constant", n.Name, "")
			case k.errors[n.Name] || p.steadily(c, n):
			case k.vars[n.Name]:
				note("variable", n.Name, "")
			case n.Name == "print" || n.Name == "println" || n.Name == "recover":
				note("builtin", n.Name, "")
			}
		}
		return true
	}
	ast.Inspect(d.Body, visit)
	return found
}

func (p *project) each(do func(k *pkg, f *ast.File, d *ast.FuncDecl)) {
	p.every(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		if !p.extra[d] {
			do(k, f, d)
		}
	})
}

// every goes over the second readings of generic functions too.
func (p *project) every(do func(k *pkg, f *ast.File, d *ast.FuncDecl)) {
	for _, k := range p.pkgs {
		taken := maps.Clone(k.functions)
		for _, f := range k.files {
			for _, decl := range f.Decls {
				d, ok := decl.(*ast.FuncDecl)
				if !ok || d.Body == nil || d.Name.Name == "_" || d.Recv == nil && (d.Name.Name == "init" || d.Name.Name == "main") {
					continue
				}
				if d.Recv != nil {
					if taken[called(d)] {
						continue // a function has that name already
					}
					taken[called(d)] = true
				}
				p.try(d, func() { do(k, f, d) })
			}
		}
	}
}

// hints are the texts and characters that the function compares with something and the lengths that it asks for, and lists
// written as JSON for one that reads those: bytes by chance are hardly ever JSON.
func hints(c *checker, d *ast.FuncDecl) []string {
	texts, out := written(c, d), []string{}
	ast.Inspect(d, func(n ast.Node) bool {
		if s, ok := n.(*ast.SelectorExpr); !ok || s.Sel.Name != "Unmarshal" || asIdent(s.X) == nil || asIdent(s.X).Name != "json" || len(out) > 0 {
			return true
		}
		texts := []string{"[]", " [ 7 ]\n", "null", "[null, 4]", "[1.5]", "[1, \"2\"]", "{\"1\": 2}", "[3, 4", "5"}
		for i := 0; i < 21; i++ {
			list := []int{}
			for j := 0; j <= i%6; j++ {
				list = append(list, (i*37+j*j*11)%50-9)
			}
			text, _ := json.Marshal(list)
			texts = append(texts, string(text))
		}
		for _, text := range texts {
			numbers := []int{}
			for _, b := range []byte(text) {
				numbers = append(numbers, int(b))
			}
			hint, _ := json.Marshal(numbers)
			out = append(out, string(hint))
		}
		return true
	})
	return append(out, texts...)
}

func numbers(c *checker, d *ast.FuncDecl) []int64 {
	out := []int64{}
	add := func(e ast.Expr) {
		v := c.info.Types[ast.Unparen(e)].Value
		if v == nil || v.Kind() != constant.Int || len(out) > 24 {
			return
		}
		if n, exact := constant.Int64Val(v); exact && n > -4096 && n < 4096 && !slices.Contains(out, n) {
			out = append(out, n)
		}
	}
	ast.Inspect(d, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.BinaryExpr:
			if n.Op.Precedence() == token.EQL.Precedence() {
				add(n.X)
				add(n.Y)
			}
		case *ast.CaseClause:
			for _, x := range n.List {
				add(x)
			}
		case *ast.AssignStmt:
			for _, x := range n.Rhs {
				add(x)
			}
		}
		return true
	})
	return out
}

// quoted is a short text as JSON, or "" for one that is no hint.
func quoted(text string) string {
	if text == "" || len(text) > 40 || !utf8.ValidString(text) {
		return ""
	}
	made, _ := json.Marshal(text)
	return string(made)
}

func written(c *checker, d *ast.FuncDecl) []string {
	out := []string{}
	add := func(e ast.Expr, size bool) {
		e = ast.Unparen(e)
		v := c.info.Types[e].Value
		if v == nil || len(out) > 20 {
			return
		}
		b, _ := e.(*ast.BasicLit)
		hint := ""
		switch {
		case size && v.Kind() == constant.Int:
			n, exact := constant.Int64Val(v)
			if !exact || n < 2 {
				return
			}
			hint = strconv.FormatInt(n, 10)
		case !size && v.Kind() == constant.String:
			hint = quoted(constant.StringVal(v))
		case !size && b != nil && b.Kind == token.CHAR:
			n, _ := constant.Int64Val(v)
			hint = quoted(string(rune(n)))
		}
		if hint != "" && !slices.Contains(out, hint) {
			out = append(out, hint)
		}
	}
	length := func(e ast.Expr) bool {
		c, ok := ast.Unparen(e).(*ast.CallExpr)
		return ok && asIdent(c.Fun) != nil && asIdent(c.Fun).Name == "len"
	}
	ast.Inspect(d, func(n ast.Node) bool {
		switch n := n.(type) {
		case *ast.BinaryExpr:
			if n.Op.Precedence() == token.EQL.Precedence() {
				add(n.Y, length(n.X))
				add(n.X, length(n.Y))
			}
		case *ast.SwitchStmt:
			for _, c := range n.Body.List {
				for _, x := range c.(*ast.CaseClause).List {
					add(x, n.Tag != nil && length(n.Tag))
				}
			}
		case *ast.CallExpr:
			if s, ok := n.Fun.(*ast.SelectorExpr); ok && asIdent(s.X) != nil && asIdent(s.X).Name == "strings" {
				for _, x := range n.Args {
					add(x, false)
				}
			}
		}
		return true
	})
	return out
}

// within are the kinds of the structs that the body has values of.
func (p *project) within(c *checker, d *ast.FuncDecl) []string {
	out := []string{}
	var add func(t types.Type, deep int)
	add = func(t types.Type, deep int) {
		if t == nil || deep > 4 {
			return
		}
		switch t := types.Unalias(t).(type) {
		case *types.Pointer:
			add(t.Elem(), deep+1)
		case *types.Slice:
			add(t.Elem(), deep+1)
		case *types.Array:
			add(t.Elem(), deep+1)
		case *types.Map:
			add(t.Elem(), deep+1)
		case *types.Named:
			if t.Obj().Pkg() == nil || !strings.HasPrefix(c.blood(t), "struct ") {
				return
			}
			k := p.imported(t.Obj().Pkg().Path())
			if k == nil || k.types[t.Obj().Name()] == nil {
				return
			}
			kind := p.named(k, k.types[t.Obj().Name()], nil)
			if kind != "" && !slices.Contains(out, kind) {
				out = append(out, kind)
			}
		}
	}
	ast.Inspect(d.Body, func(n ast.Node) bool {
		if e, ok := n.(ast.Expr); ok {
			if t := c.info.TypeOf(e); t != nil {
				add(t, 0)
			}
		}
		return true
	})
	return out
}

func facts(src string) {
	p := load(src)
	found := []Function{}
	p.each(func(k *pkg, f *ast.File, d *ast.FuncDecl) {
		start, end := p.fset.Position(d.Pos()).Line, p.fset.Position(d.End()).Line
		fn := Function{Module: k.module, Name: called(d), Line: start, Lines: end - start + 1, Params: []Param{}, Uses: []Use{}}
		p.try(d, func() {
			fn.Uses = p.effectsOf(d).uses
			fn.Params, fn.Returns, fn.Trouble = p.signature(k, f, d, p.changed(d))
		})
		if why := p.failed[d]; why != "" {
			fn.Trouble = why
		}
		p.try(d, func() {
			fn.Hints, fn.Numbers, fn.Within = hints(p.check(), d), numbers(p.check(), d), p.within(p.check(), d)
		})
		found = append(found, fn)
	})
	if p.skipped == nil {
		p.skipped = []string{}
	}
	json.NewEncoder(os.Stdout).Encode(map[string]any{"root": src, "functions": found, "skipped": p.skipped})
}

// The generated file: decodes arguments, calls the function, encodes the reply.
const harness = `
// Tuples come as lists, maps as lists of pairs and structs as objects. Only leaves go through encoding/json, as
// plain values, so that methods such as MarshalJSON are never called.
func __p2bDecode(raw []byte, v __reflect.Value) error {
	var items []__json.RawMessage
	switch v.Kind() {
	case __reflect.Pointer:
		if string(raw) == "null" {
			return nil
		}
		v.Set(__reflect.New(v.Type().Elem()))
		return __p2bDecode(raw, v.Elem())
	case __reflect.Slice, __reflect.Map, __reflect.Array:
		if err := __json.Unmarshal(raw, &items); err != nil {
			return err
		}
	case __reflect.Struct:
		fields := map[string]__json.RawMessage{}
		if err := __json.Unmarshal(raw, &fields); err != nil {
			return err
		}
		own := __p2bFields(v.Addr().Interface())
		for i := 0; i < v.NumField(); i++ {
			field := v.Field(i)
			if own != nil {
				field = __reflect.ValueOf(own[i]).Elem()
			} else if !field.CanSet() { // of another package, which doesn't export it
				field = __reflect.NewAt(field.Type(), __unsafe.Pointer(field.UnsafeAddr())).Elem()
			}
			name, _, _ := __strings.Cut(v.Type().Name(), "[")
			if string(fields[v.Type().Field(i).Name]) == "[]" && __p2bNil[v.Type().PkgPath()+" "+name+"."+v.Type().Field(i).Name] {
				continue
			}
			if err := __p2bDecode(fields[v.Type().Field(i).Name], field); err != nil {
				return err
			}
		}
		return nil
	case __reflect.Interface: // for anything there is an int
		x, err := __strconv.Atoi(string(raw))
		v.Set(__reflect.ValueOf(x))
		return err
	case __reflect.Func:
		for _, f := range __p2bGiven[string(raw)] {
			if __reflect.TypeOf(f).ConvertibleTo(v.Type()) {
				v.Set(__reflect.ValueOf(f).Convert(v.Type()))
				return nil
			}
		}
		return __fmt.Errorf("no function %s", raw)
	case __reflect.String:
		var x string
		err := __json.Unmarshal(raw, &x)
		v.SetString(x)
		return err
	case __reflect.Bool:
		v.SetBool(string(raw) == "true")
		return nil
	case __reflect.Float32, __reflect.Float64:
		x, err := __strconv.ParseFloat(string(raw), v.Type().Bits())
		v.SetFloat(x)
		return err
	case __reflect.Uint, __reflect.Uint8, __reflect.Uint16, __reflect.Uint32, __reflect.Uint64:
		x, err := __strconv.ParseUint(string(raw), 10, v.Type().Bits())
		v.SetUint(x)
		return err
	default:
		x, err := __strconv.ParseInt(string(raw), 10, v.Type().Bits())
		v.SetInt(x)
		return err
	}
	if v.Kind() == __reflect.Slice || v.Kind() == __reflect.Array {
		if v.Kind() == __reflect.Slice {
			v.Set(__reflect.MakeSlice(v.Type(), len(items), len(items)))
		}
		for i := range items {
			if err := __p2bDecode(items[i], v.Index(i)); err != nil {
				return err
			}
		}
		return nil
	}
	v.Set(__reflect.MakeMap(v.Type()))
	for i := range items {
		if v.Type().Elem().Kind() == __reflect.Struct && v.Type().Elem().NumField() == 0 { // a set
			key := __reflect.New(v.Type().Key()).Elem()
			if err := __p2bDecode(items[i], key); err != nil {
				return err
			}
			v.SetMapIndex(key, __reflect.New(v.Type().Elem()).Elem())
			continue
		}
		var pair []__json.RawMessage
		if err := __json.Unmarshal(items[i], &pair); err != nil {
			return err
		}
		key, value := __reflect.New(v.Type().Key()).Elem(), __reflect.New(v.Type().Elem()).Elem()
		if err := __p2bDecode(pair[0], key); err != nil {
			return err
		}
		if err := __p2bDecode(pair[1], value); err != nil {
			return err
		}
		v.SetMapIndex(key, value)
	}
	return nil
}

// Functions for those that take one, the same as in helpers/src/given.blood.
var __p2bGiven = map[string][]any{
	"\"up\"": {func(x, y int) int { if x < y { return -1 } else if x > y { return 1 }; return 0 }},
	"\"sum\"": {func(x, y int) int { return x + y }},
	"\"least\"": {func(x, y int) int { if x < y { return x }; return y }},
	"\"less\"": {func(x, y int) bool { return x < y }},
	"\"more\"": {func(x, y int) bool { return x > y }},
	"\"even\"": {func(x int) bool { return x%2 == 0 }},
	"\"above\"": {func(x int) bool { return x > 3 }},
	"\"letter\"": {func(x rune) bool { return x >= 'a' && x <= 'z' || x >= 'A' && x <= 'Z' }},
	"\"space\"": {func(x rune) bool { return x == ' ' || x == '\t' || x == '\n' }},
	"\"low\"": {func(x rune) bool { return x < 100 }},
	"\"upper\"": {func(x rune) rune { if x >= 'a' && x <= 'z' { return x - 32 }; return x }},
	"\"next\"": {func(x rune) rune { if x == 0x10FFFF || x == 0xD7FF { return x }; return x + 1 }},
	"\"drop\"": {func(x rune) rune { if x < 'n' { return -1 }; return x }},
	"\"half\"": {func(x int) int { return x / 2 }, func(x float64) float64 { return x / 2 }},
	"\"bowl\"": {func(x int) int { return x*x - 2 }, func(x float64) float64 { return float64(x*x) - 2 }},
	"\"hill\"": {func(x float64) float64 { return 1.5 - float64((x-1)*(x-1)) }},
	"\"down\"": {func(x, y int) int { if x > y { return -1 } else if x < y { return 1 }; return 0 },
		func(x int) int { return 3 - x }, func(x float64) float64 { return 3 - x }},
}

type __p2bPlace struct {
	of __reflect.Type
	at uintptr
}

var __p2bInside = map[__p2bPlace]bool{}
var __p2bSize = 0
var __p2bDeep = 0

// Something that can be anything was nil, or no int: a port, which only has ints there, can't be right then.
var __p2bOdd = false

func __p2bEncode(v __reflect.Value) (string, bool) {
	// JSON is read up to 128 levels.
	if v.Kind() != __reflect.Pointer {
		__p2bDeep++
		defer func() { __p2bDeep-- }()
		if __p2bDeep > 120 {
			return "", false
		}
	}
	list := func(n int, item func(i int) (string, bool)) (string, bool) {
		out := make([]string, n)
		for i := range out {
			var ok bool
			if out[i], ok = item(i); !ok {
				return "", false
			}
		}
		return __strings.Join(out, ","), true
	}
	var leaf any
	switch v.Kind() {
	case __reflect.Pointer:
		if v.IsNil() {
			return "null", true
		}
		// What leads back to itself can't be written, nor what grows too large because parts of it are shared.
		at := __p2bPlace{v.Type(), v.Pointer()}
		if __p2bSize++; __p2bInside[at] || __p2bSize > 100000 {
			return "", false
		}
		__p2bInside[at] = true
		defer delete(__p2bInside, at)
		return __p2bEncode(v.Elem())
	case __reflect.Slice, __reflect.Array:
		if v.Kind() == __reflect.Array && !v.CanAddr() {
			own := __reflect.New(v.Type()).Elem()
			own.Set(v)
			v = own
		}
		text, ok := list(v.Len(), func(i int) (string, bool) { return __p2bEncode(v.Index(i)) })
		return "[" + text + "]", ok
	case __reflect.Map:
		pairs := []string{}
		for _, key := range v.MapKeys() {
			a, ok := __p2bEncode(key)
			b, fine := __p2bEncode(v.MapIndex(key))
			if !ok || !fine {
				return "", false
			}
			if b == "{}" {
				pairs = append(pairs, a)
				continue
			}
			pairs = append(pairs, "["+a+","+b+"]")
		}
		__sort.Strings(pairs) // Go gives them in a different order each time
		return "[" + __strings.Join(pairs, ",") + "]", true
	case __reflect.Struct:
		if !v.CanAddr() { // so that a function in it can be called
			own := __reflect.New(v.Type()).Elem()
			own.Set(v)
			v = own
		}
		text, ok := list(v.NumField(), func(i int) (string, bool) {
			field := v.Field(i)
			if !field.CanSet() {
				field = __reflect.NewAt(field.Type(), __unsafe.Pointer(field.UnsafeAddr())).Elem()
			}
			text, ok := __p2bEncode(field)
			return __strconv.Quote(v.Type().Field(i).Name) + ":" + text, ok
		})
		return "{" + text + "}", ok
	case __reflect.Interface:
		if x, ok := v.Interface().(int); ok {
			return __strconv.Itoa(x), true
		}
		__p2bOdd = true
		return "0", true
	case __reflect.Func:
		// It is told by what it gives for a few numbers.
		if v.IsNil() {
			return "", false
		}
		if v.Type().In(0).Kind() == __reflect.Float64 {
			tried := []float64{-7, 0, 1, 2, 40}
			text, ok := list(5, func(i int) (string, bool) { return __p2bEncode(v.Call([]__reflect.Value{__reflect.ValueOf(tried[i])})[0]) })
			return "[" + text + "]", ok
		}
		if v.Type().NumIn() == 1 { // only ever an argument
			return "null", true
		}
		tried := []int{-7, 0, 1, 2, 40}
		text, ok := list(25, func(i int) (string, bool) {
			return __p2bEncode(v.Call([]__reflect.Value{__reflect.ValueOf(tried[i/5]), __reflect.ValueOf(tried[i%5])})[0])
		})
		return "[" + text + "]", ok
	case __reflect.String:
		if !__utf8.ValidString(v.String()) {
			return "", false
		}
		leaf = v.String()
	case __reflect.Bool:
		leaf = v.Bool()
	case __reflect.Float32:
		leaf = float32(v.Float())
	case __reflect.Float64:
		leaf = v.Float()
	case __reflect.Uint, __reflect.Uint8, __reflect.Uint16, __reflect.Uint32, __reflect.Uint64:
		leaf = v.Uint()
	default:
		leaf = v.Int()
	}
	text, err := __json.Marshal(leaf)
	return string(text), err == nil
}

func __p2bArg[T any](raw []__json.RawMessage, i int) (out T) {
	if err := __p2bDecode(raw[i], __reflect.ValueOf(&out).Elem()); err != nil {
		__fmt.Fprintln(__os.Stderr, err)
		__os.Exit(3)
	}
	return out
}

func __p2bReply(err error, values ...any) string {
	if err != nil {
		return "{\"error\":\"error\"}"
	}
	__p2bOdd = false
	out := make([]string, len(values))
	for i, v := range values {
		var ok bool
		__p2bSize = 0
		if out[i], ok = __p2bEncode(__reflect.ValueOf(v)); !ok {
			return "{\"skip\":\"not JSON\"}"
		}
	}
	if __p2bOdd {
		return "{\"error\":\"a value that is no int\"}"
	}
	if len(out) == 1 {
		return "{\"ok\":" + out[0] + "}"
	}
	return "{\"ok\":[" + __strings.Join(out, ",") + "]}"
}

// __p2bWatch makes a call, and reports the argument it changed, if it did.
func __p2bWatch(names string, call func() string, args ...any) string {
	before := make([]string, len(args))
	for i, a := range args {
		__p2bSize = 0
		before[i], _ = __p2bEncode(__reflect.ValueOf(a))
	}
	reply := __p2bSafe(call)
	for i, a := range args {
		__p2bSize = 0
		if after, ok := __p2bEncode(__reflect.ValueOf(a)); !ok || after != before[i] {
			return "{\"changes\":" + __strconv.Quote(__strings.Fields(names)[i]) + "}"
		}
	}
	return reply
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
// What comes before a pass, which is not timed, makes the inputs new when the function changes them.
func __p2bLoop(calls int, before, pass func()) float64 {
	best, began := 1e300, __time.Now()
	for i := 0; i < 5 || __time.Since(began) < 200*__time.Millisecond; i++ {
		before()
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
		imports := map[string]string{}
		n := 0
		p.each(func(of *pkg, f *ast.File, d *ast.FuncDecl) {
			if of != k || !wanted[k.module+"."+called(d)] {
				return
			}
			n++
			var args, sent, names, watched, fields, loads, lets []string
			changed := p.changed(d)
			for i, x := range inputs(d) {
				t, by := p.spell(k, f, pointed(x.kind), imports), ""
				if p.nilable(k, f, d, i) {
					t = "*" + t
				} else if isPointer(x.kind) {
					by = "&"
				}
				args = append(args, fmt.Sprintf("%s__p2bA%d", by, i))
				sent = append(sent, fmt.Sprintf("%s__p2bX.a%d", by, i))
				fields = append(fields, fmt.Sprintf("a%d %s", i, t))
				loads = append(loads, fmt.Sprintf("__p2bArg[%s](r.Args, %d)", t, i))
				lets = append(lets, fmt.Sprintf("\t\t__p2bA%d := %s\n", i, loads[i]))
				if !slices.Contains(changed, i) {
					names, watched = append(names, x.name), append(watched, args[i])
				}
			}
			call := func(args []string) string {
				name := d.Name.Name + k.chosen[d]
				if d.Recv != nil {
					name, args = strings.TrimPrefix(args[0], "&")+"."+name, args[1:]
				}
				spread := ""
				if list := d.Type.Params.List; len(list) > 0 {
					if _, ok := list[len(list)-1].Type.(*ast.Ellipsis); ok {
						spread = "..."
					}
				}
				return name + "(" + strings.Join(args, ", ") + spread + ")"
			}
			returned, fails := results(d)
			var values, outputs, kept []string
			for i, t := range returned {
				values = append(values, fmt.Sprintf("__p2bV%d", i))
				outputs = append(outputs, fmt.Sprintf("r%d %s", i, p.spell(k, f, t, imports)))
				kept = append(kept, fmt.Sprintf("__p2bKept[__p2bI].r%d", i))
			}
			taken, failure := values, "nil"
			if fails {
				taken, failure = append(slices.Clone(values), "__p2bErr"), "__p2bErr"
				kept = append(kept, "_")
			}
			into, keep := "", ""
			if len(taken) > 0 {
				into, keep = strings.Join(taken, ", ")+" := ", strings.Join(kept, ", ")+" = "
			}
			gives, again := append([]string{failure}, values...), ""
			for _, i := range changed {
				gives = append(gives, args[i])
				again += fmt.Sprintf("\t\t\t\t__p2bInputs[__p2bI].a%d = %s\n", i, loads[i])
			}
			if again != "" {
				again = "\t\t\tfor __p2bI, r := range batch {\n" + again + "\t\t\t}\n"
			}
			fmt.Fprintf(&calls, "\tcase %q:\n%s\t\treturn __p2bWatch(%q, func() string {\n\t\t\t%s%s\n\t\t\treturn __p2bReply(%s)\n\t\t}, %s)\n",
				called(d), strings.Join(lets, ""), strings.Join(names, " "), into, call(args), strings.Join(gives, ", "), strings.Join(watched, ", "))
			fmt.Fprintf(&times, `	case %q:
		type __p2bIn struct{ %s }
		type __p2bOut struct{ %s }
		__p2bInputs := []__p2bIn{}
		for _, r := range batch {
			_ = r
			__p2bInputs = append(__p2bInputs, __p2bIn{%s})
		}
		__p2bKept := make([]__p2bOut, len(__p2bInputs))
		_ = __p2bKept
		return __p2bLoop(len(__p2bInputs), func() {
%s		}, func() {
			for __p2bI := range __p2bInputs {
				__p2bX := &__p2bInputs[__p2bI]
				_ = __p2bX
				%s%s
			}
		})
`, called(d), strings.Join(fields, "; "), strings.Join(outputs, "; "), strings.Join(loads, ", "), again, keep, call(sent))
		})
		if n == 0 {
			continue
		}
		var extra strings.Builder
		for path, name := range imports {
			fmt.Fprintf(&extra, "\t%s %q\n", name, path)
		}
		// The build tag lets this file use generics in a module that names an older Go.
		code := "//go:build go1.21\n\npackage " + k.files[0].Name.Name + `

import (
	__bufio "bufio"
	__json "encoding/json"
	__fmt "fmt"
	__os "os"
	__reflect "reflect"
	__sort "sort"
	__strconv "strconv"
	__strings "strings"
	__testing "testing"
	__time "time"
	__utf8 "unicode/utf8"
	__unsafe "unsafe"
` + extra.String() + `)
` + harness + p.setters(k) + "\nfunc __p2bCall(r __p2bRequest) string {\n\tswitch r.Name {\n" + calls.String() + "\t}\n\treturn \"{\\\"skip\\\":\\\"unknown\\\"}\"\n}\n" +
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
