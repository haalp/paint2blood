"""Which arguments the functions of a Python project change, for python.py. A port gives those back, next to its result."""
import ast, builtins, re

MUTATORS = {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse", "update", "setdefault", "popitem", "add", "discard", "popleft", "appendleft", "extendleft", "rotate"}
# Functions of the standard library that change their first argument.
HELPERS = {("heapq", x) for x in ("heappush", "heappop", "heapify", "heapreplace", "heappushpop")} \
    | {("bisect", x) for x in ("insort", "insort_left", "insort_right")} | {("random", "shuffle")}


def owner(n):
    """The name at the start of x[0].y, or None."""
    while isinstance(n, (ast.Subscript, ast.Attribute)):
        n = n.value
    return n.id if isinstance(n, ast.Name) else None


def reached(n):
    """The same, but None after a slice, which is a list of its own."""
    while isinstance(n, (ast.Subscript, ast.Attribute)):
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice):
            return None
        n = n.value
    return n.id if isinstance(n, ast.Name) else None


def named(body):
    """Every name that some statements give a value, with that value."""
    for n in direct(body):
        for to in n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AnnAssign) and n.value else []:
            both = isinstance(to, ast.Tuple) and isinstance(n.value, ast.Tuple) and len(to.elts) == len(n.value.elts)
            for x, value in zip(to.elts, n.value.elts) if both else [(to, n.value)]:
                if isinstance(x, ast.Name):
                    yield x.id, value


def either(n):
    """The values that an expression may be."""
    if isinstance(n, ast.IfExp):
        return either(n.body) + either(n.orelse)
    return [y for x in n.values for y in either(x)] if isinstance(n, ast.BoolOp) else [n]


def is_path(n):
    """Whether this is a name, or a field of one."""
    while isinstance(n, ast.Attribute):
        n = n.value
    return isinstance(n, ast.Name)


def params(node):
    return [x.arg for x in node.args.posonlyargs + node.args.args]


def direct(nodes):
    """Everything in some statements, without the insides of functions defined there."""
    todo = list(nodes)
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            todo.extend(ast.iter_child_nodes(n))


def bound(node):
    """The names that are a function's own."""
    outer = {x for n in direct(node.body) if isinstance(n, ast.Nonlocal) for x in n.names}
    return {x.arg for x in ast.walk(node.args) if isinstance(x, ast.arg)} \
        | {n.id for n in direct(node.body) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} - outer


FAILED = {}  # what went wrong with a function, by its key


def failure_of(error):
    """What to say of a function that this adapter can't read, through a fault of its own."""
    return f"the adapter failed on it: {type(error).__name__}: {error}".replace("\n", " ").rstrip(": ")[:200]


def careful(module, name, node, work, other=None):
    """Do something with one function. When that fails, only this function is lost: it stays, with nothing in it."""
    try:
        return work()
    except Exception as error:
        FAILED.setdefault(f"{module}.{name}", failure_of(error))
        node.body, node.returns = [ast.copy_location(ast.Pass(), node)], None
        return other


def given_to(call, node):
    """The arguments of a call, by the names they have in the function. What goes to its *args is a list, when it has them."""
    rest, named = getattr(node, "spread", ("", []))
    names = params(node)
    first = names[:len(names) - len(named) - bool(rest)]
    out = {**dict(zip(first, call.args)), **{k.arg: k.value for k in call.keywords if k.arg}}
    if rest:
        out[rest] = ast.copy_location(ast.List(call.args[len(first):], ast.Load()), call)
    return out


def defaults_of(node):
    """The defaults of a function's arguments, by name."""
    names = params(node)
    return getattr(node, "values", None) or dict(zip(names[len(names) - len(node.args.defaults):], node.args.defaults))


def level(node):
    """Take *args for an argument with a list, and those that need their name for arguments like any other. `spread` says which they were."""
    a = node.args
    if a.kwarg or not a.vararg and not a.kwonlyargs:
        return
    values = {**defaults_of(node), **{x.arg: value for x, value in zip(a.kwonlyargs, a.kw_defaults) if value}}
    if a.vararg:
        inner = a.vararg.annotation
        if inner:
            a.vararg.annotation = ast.copy_location(ast.Subscript(ast.copy_location(ast.Name("list", ast.Load()), a.vararg), inner, ast.Load()), a.vararg)
            a.vararg.annotation.stub = getattr(inner, "stub", "")
    node.spread, node.values = (a.vararg.arg if a.vararg else "", [x.arg for x in a.kwonlyargs]), values
    node.args = ast.arguments(a.posonlyargs, [*a.args, *([a.vararg] if a.vararg else []), *a.kwonlyargs], None, [], [], None, [])


def ends(body):
    """Whether a function can't run past the end of this block."""
    last = body[-1]
    if isinstance(last, ast.If):
        return bool(last.orelse) and ends(last.body) and ends(last.orelse)
    if isinstance(last, ast.While):
        return isinstance(last.test, ast.Constant) and bool(last.test.value) and not any(isinstance(n, ast.Break) for n in direct(last.body))
    if isinstance(last, ast.With):
        return ends(last.body)
    return isinstance(last, (ast.Return, ast.Raise))


def is_new(n):
    """Whether an expression makes a list, dict or set of its own. What is inside may still be shared."""
    if isinstance(n, ast.Call):
        return isinstance(n.func, ast.Name) and n.func.id in ("list", "sorted", "dict", "set") or isinstance(n.func, ast.Attribute) and n.func.attr == "copy" and not n.args
    return isinstance(n, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp, ast.BinOp)) or isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice)


class Changes:
    """For each function of a project, by its key: `names` are the arguments it changes and gives back, `gives` is the one of
    those that is its result too, or "", `silent` says that it never returns a value, and `problems` says what can't be told apart."""

    def __init__(self, project, types, shape):
        self.types, self.shape, self.nodes, self.kinds, self.found, self.inner = types, shape, {}, {}, {}, {}
        for module, _, functions, *_ in project:
            for name, node in functions.items():
                key = f"{module}.{name}"
                self.nodes[key], self.found[key] = (module, node), set()
                self.kinds[key] = careful(module, name, node, lambda: self.kinds_of(module, name, node)) or {x: "" for x in params(node)}
        self.locals = {key: {x for n in ast.walk(node) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for x in bound(n)} for key, (_, node) in self.nodes.items()}
        self.defined = {key: {n.name: n for n in ast.walk(node) if isinstance(n, ast.FunctionDef) and n is not node} for key, (_, node) in self.nodes.items()}
        self.stores = {key: [n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)] for key, (_, node) in self.nodes.items()}
        moved = True
        while moved:
            moved = False
            for key, (_, node) in self.nodes.items():
                before = (self.found[key], {x: self.inner.get((key, x)) for x in self.defined[key]})
                self.found[key] = careful(*key.rsplit(".", 1), node, lambda: {x for x in self.touched(key, node.body) & set(params(node)) if not self.copied(key, x)}, set())
                moved = moved or before != (self.found[key], {x: self.inner.get((key, x)) for x in self.defined[key]})
        self.names = {key: [x for x in params(node) if x in self.found[key] and (self.kinds[key][x].startswith(("Vec<", "Map<", "Set<")) or re.match(r"[\w.-]+\{", self.kinds[key][x]) or self.leads(key, x))]
                      for key, (_, node) in self.nodes.items()}
        self.returned = {key: [n.value for n in direct(node.body) if isinstance(n, ast.Return) and not (n.value is None or isinstance(n.value, ast.Constant) and n.value.value is None)]
                         for key, (_, node) in self.nodes.items()}
        self.silent = {key: not found for key, found in self.returned.items()}
        self.settle()

    def kinds_of(self, module, name, node):
        self.types.enter(module, node)
        return {x.arg: self.types.place(module, name, x.arg, x.annotation) for x in node.args.posonlyargs + node.args.args}

    def callee(self, key, call):
        """What a call goes to: the key of a function of the project, or (key, name) for one inside this one."""
        func = call.func
        if isinstance(func, ast.Name) and func.id in self.defined[key]:
            return key, func.id
        if owner(func) in self.locals[key]:
            return None
        found = self.types.find(self.nodes[key][0], func, self.types.functions)
        return ".".join(found) if found else None

    def touched(self, key, body):
        """The names whose value some statements change in place."""
        out = set()
        module = self.nodes[key][0]
        for n in direct(body):
            if isinstance(n, ast.FunctionDef):
                inside = self.touched(key, n.body)
                self.inner[key, n.name] = inside & set(params(n))
                out |= inside - bound(n)
            elif isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)):
                out.add(owner(n))
            elif isinstance(n, ast.Subscript) and isinstance(n.value, ast.Attribute) and isinstance(n.value.value, ast.Name) and self.adds(key, n.value):
                out.add(owner(n))
            elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name):
                if self.kinds[key].get(n.target.id, "").startswith(("Vec<", "Map<", "Set<", "Option<Vec<", "Option<Map<", "Option<Set<")) or "{" in self.kinds[key].get(n.target.id, ""):
                    out.add(n.target.id)
            elif isinstance(n, ast.Call):
                if isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS:
                    out.add(reached(n.func.value))
                if n.args and any(self.types.comes_from(module, n.func, (home,), name) for home, name in HELPERS):
                    out.add(reached(n.args[0]))
                to = self.callee(key, n)
                if to:
                    node, changed = (self.nodes[to][1], self.found[to]) if isinstance(to, str) else (self.defined[key][to[1]], self.inner.get(to, set()))
                    out |= {reached(value) for x, value in given_to(n, node).items() if x in changed}
        # `for row in rows` and `row = rows[i]` name what is inside `rows`.
        for n in direct(body):
            to, value = (n.target, n.iter) if isinstance(n, ast.For) else (n.targets[0], n.value) if isinstance(n, ast.Assign) else (None, None)
            if isinstance(to, ast.Name) and to.id in out and self.stores[key].count(to.id) == 1 and reached(value):
                out.add(reached(value))
        # `at = root` or `at = at.next` leads to the same objects, whatever else the name gets.
        set_on = {n.value.id for n in direct(body) if isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del)) and isinstance(n.value, ast.Name)}
        moved = True
        while moved:
            moved = False
            for to, value in named(body):
                if to in set_on:
                    more = {reached(v) for v in either(value)} - {None} - set_on
                    set_on, moved = set_on | more, moved or bool(more)
        out |= {x for x in set_on if self.leads(key, x)}
        return out - {None}

    def leads(self, key, x):
        """Whether an argument is an object that leads to more of its own, or None."""
        return "Box<" in self.kinds[key].get(x, "") and re.match(r"(Option<Box<)?[\w.-]+\{", self.kinds[key][x]) is not None

    def adds(self, key, n):
        """Whether reading this field of an argument adds the key, as a defaultdict does."""
        fields = self.types.fields.get(self.types.class_in(self.kinds[key].get(n.value.id, "")))
        made = fields.made_by(n.attr) if fields else None
        return bool(made) and self.types.comes_from(fields.module, made.func, ("collections",), "defaultdict")

    def flat(self, kind):
        """Whether nothing inside a list, dict or set can be changed itself."""
        return not any(isinstance(part, list) and self.containers(part) for part in self.shape(kind)[1:]) if kind else False

    def containers(self, k, above=()):
        """Every list, dict, set and record in a kind taken apart, as text."""
        parts = [p for _, p in k[2]] if k[0] == "{}" else k[1:]
        if any(k is x for x in above):
            return set()
        inside = {x for p in parts for x in self.containers(p, (*above, k))}
        return inside | {repr(k)} if k[0] in ("Vec", "Map", "Set", "{}") else inside

    def copied(self, key, x):
        """Whether an argument gets a value of its own before anything changes it, as in `xs = list(xs)`."""
        for n in self.nodes[key][1].body:
            value = n.value if isinstance(n, ast.AnnAssign) or isinstance(n, ast.Assign) and len(n.targets) == 1 else None
            to = n.target if isinstance(n, ast.AnnAssign) else n.targets[0] if value else None
            if value and isinstance(to, ast.Name) and to.id == x:
                return is_new(value) and (self.flat(self.kinds[key][x]) or isinstance(value, ast.ListComp) and is_new(value.elt))
            if x in self.touched(key, [n]) or any(isinstance(y, ast.Name) and y.id == x and isinstance(y.ctx, ast.Store) for y in ast.walk(n)):
                return False
        return False

    def itself(self, key, x, value):
        """Whether an expression is the argument `x` itself, perhaps through a function that gives it back."""
        if isinstance(value, ast.Name):
            return value.id == x
        if isinstance(value, ast.IfExp):
            return self.itself(key, x, value.body) and self.itself(key, x, value.orelse)
        to = self.callee(key, value) if isinstance(value, ast.Call) else None
        if not isinstance(to, str) or not self.may_give[to]:
            return False
        args = given_to(value, self.nodes[to][1])
        return any(args.get(y) is not None and self.itself(key, x, args[y]) for y in self.may_give[to])

    def rebound(self, key, x):
        """Whether the name of an argument gets another value."""
        node = self.nodes[key][1]
        kept = {id(t) for n in ast.walk(node) if isinstance(n, ast.Assign) and self.itself(key, x, n.value) for t in n.targets}
        kept |= {id(n.target) for n in ast.walk(node) if isinstance(n, ast.AugAssign)}
        return any(isinstance(n, ast.Name) and n.id == x and isinstance(n.ctx, ast.Store) and id(n) not in kept for n in ast.walk(node))

    def settle(self):
        """Find the results that are an argument itself, and what can't be told apart."""
        self.may_give = {key: list(names) for key, names in self.names.items()}
        moved = True
        while moved:
            moved = False
            for key, (_, node) in self.nodes.items():
                bare = any(isinstance(n, ast.Return) and (n.value is None or isinstance(n.value, ast.Constant) and n.value.value is None) for n in direct(node.body))
                for x in list(self.may_give[key]):
                    if not self.returned[key] or bare or not ends(node.body) or self.rebound(key, x) or not all(self.itself(key, x, v) for v in self.returned[key]):
                        self.may_give[key].remove(x)
                        moved = True
        self.gives = {key: names[0] if names else "" for key, names in self.may_give.items()}
        self.problems = {key: self.problem(key) for key in self.nodes}

    def problem(self, key):
        kinds = {x: self.containers(self.shape(k)) if k else set() for x, k in self.kinds[key].items()}
        for x in self.names[key]:
            for other in kinds:
                if other != x and kinds[x] & kinds[other] and not self.keeps_own(key, x):
                    return f"changes its argument {x}, which could be, or hold, the same value as {other}"
            if self.gives[key] != x and any(self.shared(key, x, value) for value in self.returned[key]):
                return f"changes its argument {x} and gives it back only sometimes, or inside something else"
        return ""

    def fields_changed(self, key, x, seen=()):
        """The fields of an argument that a function changes, "f+" for one that only gets new keys, or {"*"} when that isn't clear."""
        if (key, x) in seen:
            return set()
        module, node = self.nodes[key]
        if any(isinstance(n, (ast.FunctionDef, ast.Lambda)) and any(isinstance(y, ast.Name) and y.id == x for y in ast.walk(n)) for n in direct(node.body)):
            return {"*"}
        def field(n):
            """The field that a path from `x` starts with, "*" for `x` itself, None for anything else."""
            above = None
            while isinstance(n, (ast.Subscript, ast.Attribute)):
                above, n = n, n.value
            return None if not isinstance(n, ast.Name) or n.id != x else above.attr if isinstance(above, ast.Attribute) else "*"
        out, touched = set(), self.touched(key, node.body)
        for n in direct(node.body):
            found = []
            if isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)):
                found = [field(n)]
            elif isinstance(n, ast.Subscript) and isinstance(n.value, ast.Attribute) and isinstance(n.value.value, ast.Name) and self.adds(key, n.value):
                found = [field(n) and field(n) + "+"]
            elif isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name):
                found = [field(n.target)]
            elif isinstance(n, (ast.Assign, ast.For, ast.comprehension)):
                value = n.value if isinstance(n, ast.Assign) else n.iter
                names = {y.id for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) for y in ast.walk(t) if isinstance(y, ast.Name)}
                found = [field(y) for y in ast.walk(value) if isinstance(y, (ast.Name, ast.Attribute, ast.Subscript))] if names & touched - {x} else []
            elif isinstance(n, ast.Call):
                if isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS:
                    found.append(field(n.func.value))
                if n.args and any(self.types.comes_from(module, n.func, (home,), name) for home, name in HELPERS):
                    found.append(field(n.args[0]))
                to = self.callee(key, n)
                for y, value in given_to(n, self.nodes[to][1]).items() if isinstance(to, str) else ():
                    if y in self.found[to] and field(value) == "*":
                        found += self.fields_changed(to, y, (*seen, (key, x)))
                    elif y in self.found[to]:
                        found.append(field(value))
            out |= set(filter(None, found))
        return {"*"} if any("*" in y for y in out) else {y for y in out if y[:-1] not in out or not y.endswith("+")}

    def keeps_own(self, key, x):
        """Whether all that a function changes in an object are lists, dicts and sets that its class made itself, so that no other
        argument can be one of them."""
        fields = self.types.fields.get(self.types.class_in(self.kinds[key][x]))
        changed = self.fields_changed(key, x)
        if not fields or "*" in changed:
            return False
        return all(value is not None and (isinstance(value, ast.Constant) or is_new(value) and (self.flat(fields.kind(f)) or not getattr(value, "elts", True)))
                   for f in {y.rstrip("+") for y in changed} for _, value in fields.values.get(f, [(None, None)]))

    def handed(self, key, call):
        """For a call that changes some of its arguments: the function's key, and the names here of the values it changes, such as
        `x` or `this.x`, or None for one without a name. None for any other call."""
        to = self.callee(key, call) if isinstance(call, ast.Call) else None
        if not isinstance(to, str) or not self.names[to]:
            return None
        args = given_to(call, self.nodes[to][1])
        return to, {x: ast.unparse(args[x]) if x in args and is_path(args[x]) else None for x in self.names[to]}

    def shared(self, key, x, value):
        """Whether a result is, or holds, the argument `x`."""
        if isinstance(value, ast.IfExp):
            return self.shared(key, x, value.body) or self.shared(key, x, value.orelse)
        if isinstance(value, (ast.Tuple, ast.List, ast.BoolOp, ast.Dict)):
            return any(self.shared(key, x, y) for y in (value.values if isinstance(value, (ast.BoolOp, ast.Dict)) else value.elts))
        return self.itself(key, x, value)
