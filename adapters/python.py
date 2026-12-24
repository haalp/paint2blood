"""Python adapter for paint2blood. See ADAPTERS.md for the protocol. Standard library only.

facts SRC   describe every top-level function under SRC, as JSON on stdout
prepare ROOT WORK   nothing to build for Python
run ROOT WORK       call the original functions: one JSON request per line in, one reply per line out
time ROOT WORK      call one function on all requests, over and over; print its best time per call
"""
import ast, builtins, importlib, json, os, pathlib, sys, time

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


def facts(src):
    src = pathlib.Path(src).resolve()
    root = src.parent if src.is_file() else src
    files = [src] if src.is_file() else sorted(
        p for p in src.rglob("*.py")
        if not any(d.startswith(".") or d in SKIP_DIRS for d in p.relative_to(root).parts[:-1])
        and not p.name.startswith("test_") and p.name not in ("setup.py", "conftest.py"))
    found, skipped = [], []
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError) as error:
            skipped.append(f"{path.name}: {error}")
            continue
        parts = path.relative_to(root).with_suffix("").parts
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts) or "__init__"
        imports, variables, functions = {}, set(), {}
        for n in tree.body:
            if isinstance(n, ast.Import):
                imports.update({(x.asname or x.name).split(".")[0]: x.name.split(".")[0] for x in n.names})
            elif isinstance(n, ast.ImportFrom):
                origin = "." * n.level + (n.module or "")
                imports.update({x.asname or x.name: origin.split(".")[0] or origin for x in n.names})
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions[n.name] = n
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                variables |= {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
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
    json.dump({"root": str(root), "functions": found, "skipped": skipped}, sys.stdout)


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
    {"facts": facts, "prepare": lambda root: None, "run": run, "time": clock}[sys.argv[1]](sys.argv[2])
