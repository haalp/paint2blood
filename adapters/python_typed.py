"""Types that the source itself leaves out, for python.py: from a .pyi file next to a module, and from the examples in docstrings."""
import ast, math, doctest
from python_changes import defaults_of, given_to

ALIKE = ("typing", "typing_extensions", "collections.abc")
LIMIT = 200  # values that one example may have


def names_of(parsed):
    """What each imported name is: its module, and its name there or ""."""
    names = {}
    for n in parsed.body:
        if isinstance(n, ast.Import):
            names.update({x.asname or x.name: (x.name, "") for x in n.names})
        elif isinstance(n, ast.ImportFrom):
            names.update({x.asname or x.name: ("." * n.level + (n.module or ""), x.name) for x in n.names})
        elif isinstance(n, ast.Try) and len(n.body) == 1 and isinstance(n.body[0], ast.ImportFrom) and n.body[0].module == "math" and hasattr(math, n.body[0].names[0].name):
            # try: from math import sumprod, with something else for an older Python
            names.update({x.asname or x.name: ("math", x.name) for x in n.body[0].names[:1]})
    return names


def arguments(node):
    return [*node.args.posonlyargs, *node.args.args]


def signature(found, node):
    """The definition in a .pyi file that goes with a function. Of several with @overload, the last that has all of its arguments."""
    wanted = {x.arg for x in arguments(node) + node.args.kwonlyargs}
    full = [n for n in found if wanted <= {x.arg for x in arguments(n) + n.args.kwonlyargs}]
    return full[-1] if full else None


def add_stubs(path, resolve, functions, classes, constants, homes, taken):
    """Give the functions and methods of a module the annotations that they lack and that the .pyi file `path` has. `resolve` turns what a file
    imports into homes, and `taken` has every other name of the module. A name that means something else there can't be used."""
    parsed = ast.parse(path.read_text(encoding="utf-8"))
    theirs, given, made = resolve(names_of(parsed)), {}, {}
    for n in parsed.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            given[n.targets[0].id] = n.value
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value:
            given[n.target.id] = n.value
        elif type(n).__name__ == "TypeAlias" and not n.type_params:
            given[n.name.id] = n.value
        elif isinstance(n, ast.ClassDef):
            made[n.name] = n
    odd = set()
    for name, home in theirs.items():
        own = homes.get(name)
        if own is None and name not in taken:
            homes[name] = home
            if name in theirs.outside:
                homes.outside.add(name)
        elif own != home and not (own and own[1] == home[1] and own[0] in ALIKE and home[0] in ALIKE):
            odd.add(name)
    for name, value in given.items():
        if name not in taken and name not in homes:
            constants[name] = value
        elif name not in constants or ast.dump(constants[name]) != ast.dump(value):
            odd.add(name)
    odd |= {name for name in made if name not in classes}

    def fill(own, found):
        n = signature(found, own)
        if not n or isinstance(n, ast.AsyncFunctionDef) != isinstance(own, ast.AsyncFunctionDef):
            return
        there = {x.arg: x.annotation for x in arguments(n) + n.args.kwonlyargs}
        def usable(annotation):
            return annotation is not None and not any(isinstance(x, ast.Name) and x.id in odd for x in ast.walk(plain(annotation)))
        if own.args.vararg and n.args.vararg and own.args.vararg.annotation is None and usable(n.args.vararg.annotation):
            own.args.vararg.annotation = n.args.vararg.annotation
            own.args.vararg.annotation.stub = path.name
        for x in arguments(own) + own.args.kwonlyargs:
            if x.annotation is None and usable(there[x.arg]):
                x.annotation = there[x.arg]
                x.annotation.stub = path.name
        if own.returns is None and usable(n.returns):
            own.returns = n.returns
            own.returns.stub = path.name
        if not getattr(own, "type_params", []) and getattr(n, "type_params", []):
            own.type_params = n.type_params

    def defined(body, name):
        return [n for n in body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name]
    for name, node in functions.items():
        fill(node, defined(parsed.body, name))
    for name, node in classes.items():
        for n in node.body if name in made else []:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fill(n, defined(made[name].body, n.name))


def plain(annotation):
    """An annotation, also when it is written as a string."""
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            return ast.parse(annotation.value, mode="eval").body
        except SyntaxError:
            pass
    return annotation


class Unread(Exception):
    """An example has something that isn't written out."""


def value_of(n, known):
    """The value of an expression that is written out, without running anything."""
    if isinstance(n, ast.Constant) and type(n.value) in (int, float, str, bool, type(None)):
        return n.value
    if isinstance(n, ast.Name) and n.id in known:
        return known[n.id]
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        value = value_of(n.operand, known)
        if type(value) in (int, float):
            return -value
    try:
        if isinstance(n, (ast.List, ast.Tuple, ast.Set)):
            items = [value_of(x, known) for x in n.elts]
            return items if isinstance(n, ast.List) else tuple(items) if isinstance(n, ast.Tuple) else set(items)
        if isinstance(n, ast.Dict) and all(n.keys):
            return {value_of(k, known): value_of(v, known) for k, v in zip(n.keys, n.values)}
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords and n.func.id not in known:
            given = [value_of(x, known) for x in n.args]
            if n.func.id == "range" and given and all(type(x) is int for x in given):
                return list(range(*given)[:LIMIT])
            if n.func.id in ("list", "tuple", "set", "iter") and len(given) == 1 and type(given[0]) in (str, list, tuple, set, dict):
                return {"tuple": tuple, "set": set}.get(n.func.id, list)(given[0])
    except (TypeError, ValueError):
        pass  # range(1, 2, 0), or a list in a set
    raise Unread


def examples(node, odd):
    """What the examples in a function's docstring give each argument, and "return": what they say that it returns, and "yields": what list() makes of that. `odd` makes a value
    that stands for one that isn't written out. {} when no example calls it as it can be called."""
    try:
        found = doctest.DocTestParser().get_examples(ast.get_docstring(node) or "")
    except ValueError:
        return {}
    names, given = [x.arg for x in arguments(node)], defaults_of(node)
    rest, only = getattr(node, "spread", ("", []))
    out, known, called = {x: [] for x in [*names, "return", "yields"]}, {}, False
    def read(n):
        try:
            return value_of(n, known)
        except Unread:
            return odd("one that isn't written out")
    for example in found:
        try:
            body = ast.parse(example.source).body
        except SyntaxError:
            continue
        for n in body:
            for call in ast.walk(n):
                if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name) or call.func.id != node.name:
                    continue
                sent = given_to(call, node)
                if any(isinstance(x, ast.Starred) for x in call.args) or any(k.arg is None for k in call.keywords) or not rest and len(call.args) > len(names) - len(only) \
                        or not set(names) - set(given) <= set(sent) or not set(sent) <= set(names):
                    continue
                called = True
                for x in names:
                    out[x].append(read(sent.get(x, given.get(x))))
                over = isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and ast.unparse(n.value.func) == "list" and len(n.value.args) == 1 and n.value.args[0] is call
                if isinstance(n, ast.Expr) and (n.value is call or over) and not example.exc_msg:
                    back = out["yields" if over else "return"]
                    try:
                        back.append(value_of(ast.parse(example.want.strip(), mode="eval").body, {}) if example.want.strip() else None)
                    except (SyntaxError, Unread, ValueError):
                        back.append(odd("one that isn't written out"))
            # What a name stands for from here on.
            stored = {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
            value = read(n.value) if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) else None
            for x in stored:
                known.pop(x, None)
            if value is not None and not isinstance(value, odd):
                known[n.targets[0].id] = value
    return {x: values for x, values in out.items() if values} if called else {}


def ends(body):
    """Whether the end of these statements is never reached."""
    last = body[-1] if body else None
    if isinstance(last, (ast.Return, ast.Raise)):
        return True
    if isinstance(last, ast.If):
        return ends(last.body) and ends(last.orelse)
    if isinstance(last, ast.With):
        return False  # what it enters may swallow an exception
    if isinstance(last, ast.Try):
        return ends(last.finalbody) or (ends(last.orelse) if last.orelse else ends(last.body)) and all(ends(h.body) for h in last.handlers)
    if isinstance(last, ast.While):
        return isinstance(last.test, ast.Constant) and bool(last.test.value) and not any(isinstance(n, ast.Break) for n in ast.walk(last))
    return False


def results(node):
    """The expressions that a function returns, None for a bare return or its end, or [] when it yields or never returns."""
    found, todo = [], list(node.body)
    while todo:
        n = todo.pop()
        if isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await)):
            return []
        if isinstance(n, ast.Return):
            found.append(n.value)
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            todo += ast.iter_child_nodes(n)
    return found + ([] if ends(node.body) else [None])
