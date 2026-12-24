"""Python adapter for paint2blood. See adapters/README.md for the protocol. Standard library only.

facts SRC   describe every top-level function under SRC, as JSON on stdout
trees SRC   the bodies of those functions as plain trees, for `draft`
prepare ROOT WORK   nothing to build for Python
run ROOT WORK       call the original functions: one JSON request per line in, one reply per line out
time ROOT WORK      call one function on all requests, over and over; print its best time per call
"""
import ast, builtins, importlib, json, math, os, pathlib, sys, time

SCALARS = {"int": "i64", "float": "f64", "str": "str", "bool": "bool"}
MUTATORS = {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
SKIP_DIRS = {"tests", "test", "venv", "node_modules", "build", "dist"}


def kind(node):
    """The Blood type for an annotation, or "" when there is none."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            node = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return ""
    if isinstance(node, ast.Name):
        return SCALARS.get(node.id, "")
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        inner = kind(node.slice)
        if inner and node.value.id in ("list", "List"):
            return f"Vec<{inner}>"
        if inner and node.value.id == "Optional":
            return f"Option<{inner}>"
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        for one, other in ((node.left, node.right), (node.right, node.left)):
            if isinstance(other, ast.Constant) and other.value is None:
                inner = kind(one)
                return f"Option<{inner}>" if inner else ""
    return ""


def uses(node, params, imports, variables, functions):
    """What the body touches outside itself, in reading order."""
    stored = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    local, out = set(params) | stored, []
    def note(what, name="", origin=""):
        out.append({"what": what, "name": name, "origin": origin})
    for n in ast.walk(node):
        if isinstance(n, (ast.Global, ast.Nonlocal)):
            note("outer")
        elif isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await)):
            note("generator")
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            note("import")
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS \
                and isinstance(n.func.value, ast.Name) and n.func.value.id in params:
            note("mutates", n.func.value.id)
        elif isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del)) \
                and isinstance(n.value, ast.Name) and n.value.id in params:
            note("mutates", n.value.id)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in local:
            if n.id in functions:
                note("function", n.id)
            elif n.id in imports:
                note("module", n.id, imports[n.id])
            elif n.id in variables:
                note("constant" if n.id.isupper() else "variable", n.id)
            elif hasattr(builtins, n.id):
                note("builtin", n.id)
    return out


class Untranslatable(Exception):
    pass


BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
          ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^", ast.LShift: "<<", ast.RShift: ">>"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=",
           ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}


def tree(kind_, value="", *parts):
    return {"k": kind_, "v": value, "a": list(parts)}


class Trees:
    """Turns one function's body into the trees described in adapters/README.md."""

    def __init__(self, module, imports, functions, constants):
        self.module, self.imports, self.functions, self.constants = module, imports, functions, constants

    def maths(self, n):
        """The name in the math module that this refers to, or None."""
        if isinstance(n, ast.Name) and n.id not in self.local and n.id not in self.functions and self.imports.get(n.id) == "math":
            return n.id if hasattr(math, n.id) else None
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id not in self.local \
                and self.imports.get(n.value.id) == "math" and hasattr(math, n.attr):
            return n.attr

    def no(self, node, what=None):
        raise Untranslatable(what or type(node).__name__)

    def expr(self, n):
        if isinstance(n, ast.Constant):
            v = n.value
            if v is None:
                return tree("none")
            if isinstance(v, (bool, int, str)):
                return tree(type(v).__name__, str(v).lower() if isinstance(v, bool) else str(v))
            if isinstance(v, float) and v == v and abs(v) != float("inf"):
                return tree("float", repr(v))
            self.no(n, "a literal of type " + type(v).__name__)
        if self.maths(n) in ("pi", "e", "tau"):
            return tree("float", repr(getattr(math, self.maths(n))))
        if isinstance(n, ast.Name):
            if n.id not in self.local and n.id in self.constants:
                try:
                    return self.expr(self.constants[n.id])
                except Untranslatable:
                    self.no(n, "the constant " + n.id)
            return tree("name", n.id)
        if isinstance(n, (ast.List, ast.Tuple)):
            if any(isinstance(x, ast.Starred) for x in n.elts):
                self.no(n, "unpacking with *")
            return tree("list", "", *map(self.expr, n.elts))
        if isinstance(n, ast.BinOp) and type(n.op) in BINARY:
            return tree("bin", BINARY[type(n.op)], self.expr(n.left), self.expr(n.right))
        if isinstance(n, ast.UnaryOp):
            if isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant) and type(n.operand.value) in (int, float):
                return self.expr(ast.Constant(-n.operand.value))
            return tree({ast.USub: "neg", ast.Not: "not", ast.UAdd: "pos", ast.Invert: "flip"}[type(n.op)], "", self.expr(n.operand))
        if isinstance(n, ast.BoolOp):
            return tree("and" if isinstance(n.op, ast.And) else "or", "", *map(self.expr, n.values))
        if isinstance(n, ast.Compare):
            sides = list(map(self.expr, [n.left, *n.comparators]))
            pairs = [tree("cmp", COMPARE[type(op)], sides[i], sides[i + 1]) for i, op in enumerate(n.ops)]
            return pairs[0] if len(pairs) == 1 else tree("and", "", *pairs)
        if isinstance(n, ast.IfExp):
            return tree("if", "", self.expr(n.test), self.expr(n.body), self.expr(n.orelse))
        if isinstance(n, ast.JoinedStr):
            parts = []
            for x in n.values:
                if isinstance(x, ast.FormattedValue):
                    if x.conversion != -1 or x.format_spec:
                        self.no(x, "a format specification")
                    parts.append(tree("call", "str", self.expr(x.value)))
                else:
                    parts.append(self.expr(x))
            return tree("concat", "", *parts)
        if isinstance(n, ast.Subscript):
            if not isinstance(n.slice, ast.Slice):
                return tree("index", "", self.expr(n.value), self.expr(n.slice))
            s, whole = n.slice, tree("none")
            step = 1 if s.step is None else s.step
            if isinstance(step, ast.UnaryOp) and isinstance(step.operand, ast.Constant) and step.operand.value == 1 \
                    and s.lower is None and s.upper is None:
                return tree("reversed", "", self.expr(n.value))
            if step != 1:
                self.no(n, "a slice with a step")
            return tree("slice", "", self.expr(n.value), *(self.expr(x) if x else whole for x in (s.lower, s.upper)))
        if isinstance(n, (ast.ListComp, ast.GeneratorExp)):
            if len(n.generators) != 1 or not isinstance(n.generators[0].target, ast.Name):
                self.no(n, "a comprehension over several names")
            g = n.generators[0]
            before, self.local = self.local, self.local | {g.target.id}
            out = tree("comp", g.target.id, self.expr(n.elt), self.expr(g.iter), *map(self.expr, g.ifs))
            self.local = before
            return out
        if isinstance(n, ast.Call):
            if n.keywords:
                self.no(n, "keyword arguments")
            if isinstance(n.func, ast.Name) and n.func.id == "isinstance" and len(n.args) == 2:
                kinds = n.args[1].elts if isinstance(n.args[1], ast.Tuple) else [n.args[1]]
                if all(isinstance(x, ast.Name) and x.id in ("int", "float", "str", "bool", "list") for x in kinds):
                    return tree("isa", " ".join(x.id for x in kinds), self.expr(n.args[0]))
            args = [self.expr(x) for x in n.args]
            if self.maths(n.func):
                return tree("call", "math." + self.maths(n.func), *args)
            if isinstance(n.func, ast.Name) and n.func.id not in self.local:
                if n.func.id in self.functions:
                    return tree("own", f"{self.module}.{n.func.id}", *args)
                if hasattr(builtins, n.func.id):
                    return tree("call", n.func.id, *args)
            if isinstance(n.func, ast.Attribute) and not (isinstance(n.func.value, ast.Name) and n.func.value.id not in self.local):
                return tree("method", n.func.attr, self.expr(n.func.value), *args)
            self.no(n, "a call to " + ast.unparse(n.func))
        self.no(n)

    def name(self, n):
        return tree("name", n.id) if isinstance(n, ast.Name) else self.no(n, "assignment to something other than a name")

    def block(self, body):
        return tree("block", "", *(x for x in map(self.stmt, body) if x))

    def stmt(self, n):
        if isinstance(n, ast.Pass) or isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            return None
        if isinstance(n, ast.Return):
            return tree("return", "", self.expr(n.value) if n.value else tree("none"))
        if isinstance(n, ast.Expr):
            return tree("do", "", self.expr(n.value))
        if isinstance(n, ast.If):
            return tree("if", "", self.expr(n.test), self.block(n.body), self.block(n.orelse))
        if isinstance(n, (ast.While, ast.For)) and n.orelse:
            self.no(n, "a loop with else")
        if isinstance(n, ast.While):
            return tree("while", "", self.expr(n.test), self.block(n.body))
        if isinstance(n, ast.For):
            targets = n.target.elts if isinstance(n.target, ast.Tuple) else [n.target]
            return tree("for", "", self.expr(n.iter), self.block(n.body), *map(self.name, targets))
        if isinstance(n, ast.AnnAssign) and n.value:
            return tree("set", kind(n.annotation), self.name(n.target), self.expr(n.value))
        if isinstance(n, ast.AugAssign) and type(n.op) in BINARY:
            if isinstance(n.target, ast.Subscript) and not isinstance(n.target.slice, ast.Slice):
                to, at = self.name(n.target.value), self.expr(n.target.slice)
                return tree("put", "", to, at, tree("bin", BINARY[type(n.op)], tree("index", "", to, at), self.expr(n.value)))
            return tree("change", BINARY[type(n.op)], self.name(n.target), self.expr(n.value))
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            to, value = n.targets[0], n.value
            if isinstance(to, ast.Subscript) and not isinstance(to.slice, ast.Slice):
                return tree("put", "", self.name(to.value), self.expr(to.slice), self.expr(value))
            if isinstance(to, ast.Tuple) and isinstance(value, ast.Tuple) and len(to.elts) == len(value.elts):
                return tree("swap", "", *map(self.name, to.elts), *map(self.expr, value.elts))
            return tree("set", "", self.name(to), self.expr(value))
        if isinstance(n, ast.Raise) and n.exc:
            made = n.exc.func if isinstance(n.exc, ast.Call) else n.exc
            if isinstance(made, ast.Name):
                return tree("raise", made.id)
        if isinstance(n, ast.Assert):
            return tree("if", "", tree("not", "", self.expr(n.test)), tree("block", "", tree("raise", "AssertionError")), tree("block"))
        if isinstance(n, (ast.Break, ast.Continue)):
            return tree(type(n).__name__.lower())
        self.no(n)


def trees(src):
    for module, imports, functions, _, constants in modules(src, []):
        for name, node in functions.items():
            maker = Trees(module, imports, functions, constants)
            maker.local = {x.arg for x in ast.walk(node.args) if isinstance(x, ast.arg)} \
                | {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            try:
                reply = {"key": f"{module}.{name}", "problem": "", "body": maker.block(node.body)}
            except Untranslatable as error:
                reply = {"key": f"{module}.{name}", "problem": str(error), "body": tree("block")}
            print(json.dumps(reply))


def modules(src, skipped):
    """Each module under SRC: name, imports, functions, variables, and constants with one simple value."""
    src = pathlib.Path(src).resolve()
    root = root_of(src)
    files = [src] if src.is_file() else sorted(
        p for p in src.rglob("*.py")
        if not any(d.startswith(".") or d in SKIP_DIRS for d in p.relative_to(root).parts[:-1])
        and not p.name.startswith("test_") and p.name not in ("setup.py", "conftest.py"))
    for path in files:
        try:
            parsed = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError) as error:
            skipped.append(f"{path.name}: {error}")
            continue
        parts = path.relative_to(root).with_suffix("").parts
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts) or "__init__"
        imports, variables, functions, constants = {}, set(), {}, {}
        for n in parsed.body:
            if isinstance(n, ast.Import):
                imports.update({(x.asname or x.name).split(".")[0]: x.name.split(".")[0] for x in n.names})
            elif isinstance(n, ast.ImportFrom):
                origin = "." * n.level + (n.module or "")
                imports.update({x.asname or x.name: origin.split(".")[0] or origin for x in n.names})
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions[n.name] = n
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                stored = {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
                for x in stored:
                    constants.pop(x, None)
                    if x not in variables and x.isupper() and not isinstance(n, ast.AugAssign) and n.value and len(stored) == 1:
                        constants[x] = n.value
                variables |= stored
        yield module, imports, functions, variables, constants


def root_of(src):
    src = pathlib.Path(src).resolve()
    return src.parent if src.is_file() else src


def facts(src):
    found, skipped = [], []
    for module, imports, functions, variables, _ in modules(src, skipped):
        for name, node in functions.items():
            a = node.args
            trouble = ""
            if isinstance(node, ast.AsyncFunctionDef):
                trouble = "is a generator or coroutine"
            elif node.decorator_list:
                trouble = "has a decorator"
            elif a.vararg or a.kwarg or a.kwonlyargs:
                trouble = "uses *args, **kwargs or keyword-only arguments"
            params = [{"name": x.arg, "kind": kind(x.annotation) if x.annotation else ""} for x in a.posonlyargs + a.args]
            found.append({"module": module, "name": name, "line": node.lineno, "trouble": trouble,
                          "lines": node.end_lineno - node.lineno + 1, "params": params,
                          "returns": kind(node.returns) if node.returns else "",
                          "uses": uses(node, {p["name"] for p in params}, imports, variables, functions)})
    json.dump({"root": str(root_of(src)), "functions": found, "skipped": skipped}, sys.stdout)

def run(root):
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # stray prints in the project must not corrupt replies
    sys.path.insert(0, root)
    for line in sys.stdin.buffer:
        request = json.loads(line)
        try:
            value = getattr(importlib.import_module(request["module"]), request["name"])(*request["args"])
            try:
                reply = json.dumps({"ok": value}, allow_nan=False)
            except (TypeError, ValueError):
                reply = json.dumps({"skip": repr(value)[:80]})
        except Exception as error:
            reply = json.dumps({"error": type(error).__name__})
        channel.write(reply + "\n")
        channel.flush()


def clock(root):
    sys.path.insert(0, root)
    requests = [json.loads(line) for line in sys.stdin.buffer]
    call = getattr(importlib.import_module(requests[0]["module"]), requests[0]["name"])
    inputs, best, began, passes = [r["args"] for r in requests], float("inf"), time.perf_counter(), 0
    while passes < 5 or time.perf_counter() - began < 0.2:
        start = time.perf_counter_ns()
        kept = [call(*args) for args in inputs]
        best, passes = min(best, (time.perf_counter_ns() - start) / len(kept)), passes + 1
    print(json.dumps({"ns": best}))


if __name__ == "__main__":
    {"facts": facts, "trees": trees, "prepare": lambda root: None, "run": run, "time": clock}[sys.argv[1]](sys.argv[2])
