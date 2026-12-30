"""What python_plain.py does first with a function: `a.x = a.y = value` in single steps, and names that may not have a value yet."""
import ast


def names(node, kind):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, kind)}


def parsed(text, at):
    out = ast.parse(text).body
    for n in out:
        for x in ast.walk(n):
            if hasattr(x, "lineno"):
                x.lineno, x.end_lineno, x.col_offset, x.end_col_offset = at.lineno, at.end_lineno, at.col_offset, at.end_col_offset
    return out


class Known:
    """`missing`: the statements that read a name which may not have a value there, each with those names. None instead of a set of names: it isn't reached."""

    def __init__(self, node, local):
        self.local, self.missing, self.hard = local, {}, False
        self.block(node.body, set(), [])

    def read(self, part, have, n):
        for name in (names(part, ast.Load) & self.local) - have - {x for y in ast.walk(part) if isinstance(y, ast.comprehension) for x in names(y.target, ast.Store)}:
            self.missing.setdefault(id(n), (n, set()))[1].add(name)

    def block(self, body, have, leave):
        for n in body:
            if have is None:
                break
            have = self.statement(n, have, leave)
        return have

    def both(self, *ways):
        ways = [x for x in ways if x is not None]
        return set.intersection(*ways) if ways else None

    def statement(self, n, have, leave):
        if isinstance(n, ast.If):
            self.read(n.test, have, n)
            return self.both(self.block(n.body, have, leave), self.block(n.orelse, have, leave))
        if isinstance(n, ast.While):
            before, left = len(self.missing), []
            self.read(n.test, have, n)
            self.hard = self.hard or len(self.missing) != before
            self.block(n.body, have, left)
            return self.both(*left, None if isinstance(n.test, ast.Constant) and n.test.value else self.block(n.orelse, have, leave))
        if isinstance(n, ast.For):
            left = []
            self.read(n.iter, have, n)
            self.block(n.body, have | names(n.target, ast.Store), left)
            return self.both(*left, self.block(n.orelse, have, leave))
        if isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.Expr, ast.Return, ast.Raise, ast.Assert, ast.Pass, ast.Break, ast.Continue)):
            self.read(n, have, n)
            if isinstance(n, ast.AugAssign) and (names(n.target, ast.Store) & self.local) - have:
                self.missing.setdefault(id(n), (n, set()))[1].update(names(n.target, ast.Store) & self.local)
            if isinstance(n, ast.Break):
                leave.append(have)
            return None if isinstance(n, (ast.Break, ast.Continue, ast.Return, ast.Raise)) else have if isinstance(n, ast.AnnAssign) and not n.value else have | names(n, ast.Store)
        self.hard = True
        return have | names(n, ast.Store)


def each_block(node, change):
    """Have `change` make the statements of each block, from the inside out."""
    for part in ("body", "orelse", "finalbody"):
        body = getattr(node, part, None)
        if isinstance(body, list):
            for n in body:
                each_block(n, change)
            setattr(node, part, [y for n in body for y in change(n)])
    for h in getattr(node, "handlers", []):
        each_block(h, change)


def with_known(node):
    """Say where a name has no value yet, which raises UnboundLocalError: only a flag can tell when a loop that gives it one may have no steps."""
    inside = [n for n in ast.walk(node) if n is not node]
    if any(isinstance(n, (ast.FunctionDef, ast.Lambda, ast.ClassDef, ast.Global, ast.Nonlocal, ast.NamedExpr, ast.Delete, ast.Yield, ast.YieldFrom)) for n in inside):
        return
    args = {x.arg for x in ast.walk(node.args) if isinstance(x, ast.arg)}
    loops = {x for n in inside if isinstance(n, ast.comprehension) for x in names(n.target, ast.Store)}
    taken = names(node, (ast.Load, ast.Store)) | args
    found = Known(node, names(node, ast.Store) - args - loops)
    wanted = set().union(*(x for _, x in found.missing.values())) if found.missing else set()
    if found.hard or not wanted or any(f"has_{x}" in taken for x in wanted):
        return

    def change(n):
        if id(n) in found.missing:
            above = {id(child): x for x in ast.walk(n) for child in ast.iter_child_nodes(x)}
            for name in sorted(found.missing[id(n)][1]):
                here = [x for x in ast.walk(n.test if isinstance(n, ast.If) else n) if isinstance(x, ast.Name) and x.id == name]
                if all(isinstance(x.ctx, ast.Load) and not isinstance(above[id(x)], (ast.Attribute, ast.keyword)) and not (isinstance(above[id(x)], ast.Subscript) and above[id(x)].value is x)
                       for x in here) and not isinstance(n, ast.For):
                    for x in here:
                        x.known = f"has_{name}"  # looked at where the name is read
                    continue
                yield from parsed(f"if not has_{name}:\n    raise UnboundLocalError()", n)
        given = sorted(wanted & names(n.target if isinstance(n, ast.For) else n, ast.Store)) if isinstance(n, (ast.Assign, ast.AnnAssign, ast.For)) else []
        made = [x for name in given for x in parsed(f"has_{name} = True", n)] if isinstance(n, ast.For) or getattr(n, "value", None) else []
        if isinstance(n, ast.For):
            n.body = made + n.body
            made = []
        yield n
        yield from made

    each_block(node, change)
    first = 1 if isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and len(node.body) > 1 else 0
    node.body[first:first] = [x for name in sorted(wanted) for x in parsed(f"has_{name} = False", node.body[first])]


def in_steps(node):
    """`a.x = a.y = value` as one assignment after the other, from the left as Python does."""
    taken = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {n.arg for n in ast.walk(node) if isinstance(n, ast.arg)}

    def change(n):
        if not isinstance(n, ast.Assign) or len(n.targets) < 2 or all(isinstance(t, ast.Name) for t in n.targets) or any(isinstance(t, (ast.Tuple, ast.List)) for t in n.targets):
            yield n
            return
        value, own = n.value, {t.id for t in n.targets if isinstance(t, ast.Name)}
        if not (isinstance(value, ast.Constant) or isinstance(value, ast.Name) and value.id not in own):
            name = next(x for x in ("made", *(f"made_{i}" for i in range(2, 99))) if x not in taken)
            taken.add(name)
            yield ast.copy_location(ast.Assign([ast.copy_location(ast.Name(name, ast.Store()), n)], value), n)
            value = ast.copy_location(ast.Name(name, ast.Load()), n)
        for t in n.targets:
            yield ast.copy_location(ast.Assign([t], value), n)

    each_block(node, change)


def prepare(node):
    in_steps(node)
    with_known(node)
