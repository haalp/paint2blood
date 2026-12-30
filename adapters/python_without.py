"""Arguments that a port does without: optional ones whose type has no counterpart, such as `too_short: Exception | None = None`, for python_classes.py."""
import ast, copy
from python_changes import careful, defaults_of


class Fixed(ast.NodeTransformer):
    """Writes a function as it is when these arguments keep their defaults."""

    def __init__(self, values):
        self.values = values

    def visit_Name(self, n):
        return ast.copy_location(copy.deepcopy(self.values[n.id]), n) if n.id in self.values and isinstance(n.ctx, ast.Load) else n

    def known(self, n):
        """Whether a condition holds, or None when only a call tells."""
        if isinstance(n, ast.Constant):
            return bool(n.value)
        return None

    def visit_Compare(self, n):
        n = self.generic_visit(n)
        if len(n.ops) == 1 and isinstance(n.ops[0], (ast.Is, ast.IsNot)):
            a, b = n.left, n.comparators[0]
            nothing = isinstance(a, ast.Constant) and isinstance(b, ast.Constant) and a.value is None and b.value is None
            mark = isinstance(a, ast.Name) and isinstance(b, ast.Name) and a.id == b.id and any(isinstance(v, ast.Name) and v.id == a.id for v in self.values.values())
            if nothing or mark:
                return ast.copy_location(ast.Constant(isinstance(n.ops[0], ast.Is)), n)
        return n

    def visit_UnaryOp(self, n):
        n = self.generic_visit(n)
        known = self.known(n.operand) if isinstance(n.op, ast.Not) else None
        return n if known is None else ast.copy_location(ast.Constant(not known), n)

    def visit_BoolOp(self, n):
        n = self.generic_visit(n)
        stop = isinstance(n.op, ast.Or)
        left = []
        for x in n.values:
            if self.known(x) is None:
                left.append(x)
            elif self.known(x) == stop:
                left.append(x)
                break
        if not left:
            return n.values[-1]
        n.values = left
        return left[0] if len(left) == 1 else n

    def visit_IfExp(self, n):
        n = self.generic_visit(n)
        known = self.known(n.test)
        return n if known is None else n.body if known else n.orelse

    def visit_If(self, n):
        n = self.generic_visit(n)
        known = self.known(n.test)
        if known is None:
            n.body = n.body or [ast.copy_location(ast.Pass(), n)]
            return n
        return (n.body if known else n.orelse) or None


def ended(body):
    """The statements up to the first that nothing comes after."""
    for i, n in enumerate(body):
        if isinstance(n, (ast.Return, ast.Raise)):
            return body[:i + 1]
    return body


def is_mark(n, module, homes):
    """Whether a default is an object() of the project's own, which only says that nothing was given."""
    if not isinstance(n, ast.Name):
        return False
    home, own = homes[module].get(n.id, ("", ""))
    return n.id in homes[module].marks or bool(own) and any(own in found.marks for name, found in homes.items() if name.split(".")[-1] == home.split(".")[-1])


def leave_out(project, types):
    """Fix the arguments that no other function of the project gives and that have no kind, and keep their names as `without`."""
    homes = {p[0]: p[7] for p in project}
    calls = [(n, n.func.id if isinstance(n.func, ast.Name) else getattr(n.func, "attr", "")) for p in project
             for f in [*p[2].values(), *p[6].values()] for n in ast.walk(f) if isinstance(n, ast.Call)]
    for module, _, functions, *_ in project:
        for name, node in functions.items():
            careful(module, name, node, lambda: leave_out_of(types, module, name, node, homes, calls))


def leave_out_of(types, module, name, node, homes, calls):
    """Do that for one function."""
    if not isinstance(node, ast.FunctionDef) or hasattr(node, "method") or node.args.posonlyargs or node.args.kwarg or node.decorator_list:
        return
    a, defaults = node.args, defaults_of(node)
    rest, named = getattr(node, "spread", ("", []))
    types.enter(module, node)
    every = {x.arg: x for x in a.args}
    stored = {x.id for x in ast.walk(node) if isinstance(x, ast.Name) and not isinstance(x.ctx, ast.Load)} | {x.arg for n in ast.walk(node) if n is not node and isinstance(n, (ast.Lambda, ast.FunctionDef)) for x in ast.walk(n.args) if isinstance(x, ast.arg)}
    out = {}
    for x, d in defaults.items():
        mark = is_mark(d, module, homes)
        nothing = isinstance(d, ast.Constant) and d.value is None and every[x].annotation is not None and not types.lacks(module, every[x].annotation) \
            and not types.place(module, name, x, every[x].annotation)
        if (mark or nothing) and x not in stored:
            out[x] = d
    if not out or a.vararg or a.kwonlyargs or rest and any(x not in named for x in out):
        return
    mine = [n for n, called in calls if called == name]
    first = min([i for i, x in enumerate(a.args) if x.arg in out and x.arg not in named], default=len(a.args)) if set(out) - set(named) else len(a.args)
    if any(isinstance(y, ast.Starred) for n in mine for y in n.args) or any(len(n.args) > first or any(k.arg is None or k.arg in out for k in n.keywords) for n in mine):
        return
    made = copy.deepcopy(node)
    fixed = Fixed(out)
    made.body = ended([y for x in made.body for y in (lambda z: z if isinstance(z, list) else [z] if z else [])(fixed.visit(x))]) or [ast.copy_location(ast.Pass(), node)]
    marks = {d.id for d in out.values() if isinstance(d, ast.Name)}
    if any(isinstance(x, ast.Name) and x.id in marks for y in made.body for x in ast.walk(y)):
        return
    node.body = [ast.fix_missing_locations(x) for x in made.body]
    # The original gets what comes after one of these by its name.
    left = [x for x in a.args if x.arg not in out]
    node.spread = (rest, [x.arg for x in a.args[first:] if x.arg not in out and x.arg not in named] + [x for x in named if x not in out])
    node.values = {x: d for x, d in defaults.items() if x not in out}
    node.args = ast.arguments([], left, None, [], [], None, [])
    node.without = list(out)
