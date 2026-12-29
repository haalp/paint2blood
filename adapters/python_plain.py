"""Calls to Python's library in words that `draft` knows: operator, itertools and functions with a name of their own, for python.py."""
import ast, builtins, copy
from python_changes import is_new

BINARY = {"add": ast.Add, "sub": ast.Sub, "mul": ast.Mult, "truediv": ast.Div, "floordiv": ast.FloorDiv, "mod": ast.Mod, "pow": ast.Pow,
          "xor": ast.BitXor, "and_": ast.BitAnd, "or_": ast.BitOr, "lshift": ast.LShift, "rshift": ast.RShift, "concat": ast.Add}
COMPARE = {"lt": ast.Lt, "le": ast.LtE, "gt": ast.Gt, "ge": ast.GtE, "eq": ast.Eq, "ne": ast.NotEq, "is_": ast.Is, "is_not": ast.IsNot}
UNARY = {"neg": ast.USub, "not_": ast.Not, "inv": ast.Invert, "invert": ast.Invert, "pos": ast.UAdd}
# Functions that only go over what they are given, or count it.
READS = {"len", "sum", "min", "max", "sorted", "list", "set", "enumerate", "reversed", "any", "all", "zip", "map", "filter"}


def names_in(node, kind):
    return [n for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, kind)]


class Plain(ast.NodeTransformer):
    """Rewrites one function of a module. `homes` says where the module's imported names come from, and `others` are its own names."""

    def __init__(self, node, homes, others):
        self.homes, self.others, self.count = homes, others, 0
        self.args = {x.arg for x in ast.walk(node) if isinstance(x, ast.arg)}
        self.local = self.args | {n.id for n in names_in(node, (ast.Store, ast.Del))}
        self.taken = self.local | {n.id for n in names_in(node, ast.Load)} | set(homes) | set(others)
        self.stored = {}
        for n in ast.walk(node):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                self.stored.setdefault(n.targets[0].id, []).append(n)
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and isinstance(n.value, ast.GeneratorExp):
                self.stored.setdefault(n.target.id, []).append(n)
        for name in list(self.stored):
            if name in self.args or len(self.stored[name]) != sum(x.id == name for x in names_in(node, (ast.Store, ast.Del))):
                del self.stored[name]
        self.parents = {id(child): n for n in ast.walk(node) for child in ast.iter_child_nodes(n)}
        self.over = {id(n.iter) for n in ast.walk(node) if isinstance(n, (ast.For, ast.comprehension))}
        self.bound = {name: found[0].value for name, found in self.stored.items() if self.is_bound(node, name, found)}
        # error = TypeError("..."), for one place or several that raise it
        self.errors = {name: found[0].value for name, found in self.stored.items() if len(found) == 1 and isinstance(found[0].value, ast.Call) and self.only_raised(node, name)
                       and all(isinstance(x, (ast.Constant, ast.Name)) for x in found[0].value.args) and not found[0].value.keywords}
        self.iterators = {name for name, found in self.stored.items() if any(isinstance(x.value, ast.Call) and getattr(x.value.func, "id", "") == "iter" for x in found)}

    def is_bound(self, node, name, found):
        """Whether a name only stands for a method, as in `add = seen.add`, of something that keeps its name, and is only called."""
        value = found[0].value
        if len(found) != 1 or not isinstance(value, ast.Attribute) or not isinstance(value.value, ast.Name):
            return False
        on = value.value.id
        times = sum(x.id == on for x in names_in(node, (ast.Store, ast.Del))) + (on in self.args)
        used = names_in(node, ast.Load)
        return on in self.local and times == 1 and all(isinstance(self.parents[id(x)], ast.Call) and self.parents[id(x)].func is x for x in used if x.id == name)

    def only_raised(self, node, name):
        """Whether a name stands for one of Python's own exceptions and is only raised."""
        made = self.stored[name][0].value.func
        kind = getattr(builtins, made.id, None) if isinstance(made, ast.Name) and not (made.id in self.local or made.id in self.others or made.id in self.homes) else None
        return isinstance(kind, type) and issubclass(kind, Exception) and all(isinstance(self.parents[id(x)], ast.Raise) for x in names_in(node, ast.Load) if x.id == name)

    def member(self, n, module):
        """The name in one of Python's modules that this is, or ""."""
        if isinstance(n, ast.Name) and n.id not in self.local and n.id not in self.others:
            home, own = self.homes.get(n.id, ("", ""))
            return own if home == module else ""
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id not in self.local and self.homes.get(n.value.id) == (module, ""):
            return n.attr
        return ""

    def builtin(self, n, name):
        return isinstance(n, ast.Name) and n.id == name and not (name in self.local or name in self.others or name in self.homes)

    def reads(self, f):
        return any(self.builtin(f, x) for x in READS)

    def fresh(self, name):
        while name in self.taken:
            self.count += 1
            name = f"{name.rstrip('0123456789')}{self.count}"
        self.taken.add(name)
        return name

    def like(self, new, n):
        return ast.fix_missing_locations(ast.copy_location(new, n))

    def applied(self, f, args):
        """f(*args), for a function of operator or a lambda too."""
        name = self.member(f, "operator")
        if name in BINARY and len(args) == 2:
            return ast.BinOp(args[0], BINARY[name](), args[1])
        if name in COMPARE and len(args) == 2:
            return ast.Compare(args[0], [COMPARE[name]()], [args[1]])
        if name in UNARY and len(args) == 1:
            return ast.UnaryOp(UNARY[name](), args[0])
        if name == "getitem" and len(args) == 2:
            return ast.Subscript(args[0], args[1], ast.Load())
        if isinstance(f, (ast.Name, ast.Attribute)) and not name:
            return ast.Call(copy.deepcopy(f), args, [])
        if isinstance(f, ast.Lambda) and len(f.args.args) == len(args) and not (f.args.defaults or f.args.vararg or f.args.kwarg or f.args.kwonlyargs or f.args.posonlyargs) \
                and all(isinstance(x, ast.Name) for x in args) and not {x.arg for x in ast.walk(f.body) if isinstance(x, ast.arg)} & {x.id for x in args}:
            to = {x.arg: y.id for x, y in zip(f.args.args, args)}
            body = copy.deepcopy(f.body)
            for x in ast.walk(body):
                if isinstance(x, ast.Name) and x.id in to:
                    x.id = to[x.id]
            return body
        return None

    def generator(self, item, targets, over, *conditions):
        target = ast.Name(targets[0], ast.Store()) if len(targets) == 1 else ast.Tuple([ast.Name(x, ast.Store()) for x in targets], ast.Store())
        return ast.GeneratorExp(item, [ast.comprehension(target, over, list(conditions), 0)])

    def each(self, f, over, how):
        """map(f, *over), or one of the functions that ask `f` about each value."""
        if how == "map":
            # map(f, xs, repeat(y))
            same = {i: x.args[0] for i, x in enumerate(over) if isinstance(x, ast.Call) and self.member(x.func, "itertools") == "repeat" and len(x.args) == 1 and isinstance(x.args[0], (ast.Name, ast.Constant))}
            rest = [x for i, x in enumerate(over) if i not in same]
            if not rest:
                return None
            names = [self.fresh("each") for _ in rest]
            left = [ast.Name(x, ast.Load()) for x in names]
            body = self.applied(f, [copy.deepcopy(same[i]) if i in same else left.pop(0) for i in range(len(over))])
            return body and self.generator(body, names, rest[0] if len(rest) == 1 else ast.Call(ast.Name("zip", ast.Load()), rest, []))
        name = self.fresh("each")
        value = ast.Name(name, ast.Load())
        asked = value if isinstance(f, ast.Constant) and f.value is None or self.builtin(f, "bool") else self.applied(f, [value])
        if asked is None:
            return None
        if how == "filterfalse":
            return self.generator(ast.Name(name, ast.Load()), [name], over, ast.UnaryOp(ast.Not(), asked))
        if not isinstance(over, ast.Name) or over.id in self.iterators:
            return None  # it is looked at twice
        # The place of the first that ends it, or that isn't left out.
        at = self.fresh("at")
        places = self.generator(ast.Name(at, ast.Load()), [at, name], ast.Call(ast.Name("enumerate", ast.Load()), [over], []), ast.UnaryOp(ast.Not(), asked))
        first = ast.Call(ast.Name("next", ast.Load()), [places, ast.Call(ast.Name("len", ast.Load()), [copy.deepcopy(over)], [])], [])
        return ast.Subscript(copy.deepcopy(over), ast.Slice(None, first) if how == "takewhile" else ast.Slice(first, None), ast.Load())

    def visit_Raise(self, n):
        n = self.generic_visit(n)
        if isinstance(n.exc, ast.Name) and n.exc.id in self.errors:
            n.exc = self.like(copy.deepcopy(self.errors[n.exc.id]), n)
        return n

    def visit_AnnAssign(self, n):
        n = self.generic_visit(n)
        name = n.target.id if isinstance(n.target, ast.Name) else ""
        if name in self.stored and isinstance(n.value, ast.GeneratorExp) and self.once(name) and self.calm(n.value):
            return self.like(ast.Assign([n.target], ast.ListComp(n.value.elt, n.value.generators)), n)
        return n

    def visit_Assign(self, n):
        n = self.generic_visit(n)
        name = n.targets[0].id if len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) else ""
        if name in self.bound or name in self.errors:
            return self.like(ast.Pass(), n)
        value = n.value
        if name in self.args and isinstance(value, ast.Call) and (self.builtin(value.func, "map") or self.builtin(value.func, "filter")) and self.last_use(name, n):
            n.value = self.like(ast.Call(ast.Name("list", ast.Load()), [value], []), value)  # it is gone over once
        if name in self.stored and isinstance(value, ast.GeneratorExp) and self.once(name) and self.calm(value):
            n.value = ast.copy_location(ast.ListComp(value.elt, value.generators), value)
        if name in self.stored and isinstance(value, ast.Call) and len(value.args) == 1 and not value.keywords:
            if self.builtin(value.func, "tuple") and self.only_read(name) or self.builtin(value.func, "iter") and self.once(name):
                value.func.id = "list"
        return n

    def last_use(self, name, n):
        """Whether an argument that becomes an iterator here is only used once after that, and not in a loop."""
        inside = {id(x) for x in ast.walk(n)}
        used = [x for x in self.loads(name) if id(x) not in inside]
        above, looping = self.parents.get(id(n)), False
        for x in [n, *used]:
            above = self.parents.get(id(x))
            while above is not None:
                looping = looping or isinstance(above, (ast.For, ast.While, ast.Lambda, ast.FunctionDef)) and id(above) in self.parents and not (isinstance(above, ast.For) and above.iter is x)
                above = self.parents.get(id(above))
        return len(used) == 1 and used[0].lineno > n.lineno and not looping

    def loads(self, name):
        return [x for x in self.all_loads if x.id == name]

    def only_read(self, name):
        """Whether it makes no difference that a tuple is a list: it is only gone over, counted, or looked into."""
        def fine(x):
            above = self.parents[id(x)]
            if isinstance(above, ast.Call):
                return above.func is not x and (self.reads(above.func) or self.member(above.func, "itertools") != "")
            return isinstance(above, ast.Subscript) and above.value is x and not isinstance(above.slice, ast.Slice) or id(x) in self.over
        return all(fine(x) for x in self.loads(name))

    def calm(self, n):
        """Whether a generator can't fail or change anything, so that it makes no difference when it runs."""
        first = n.generators[0].iter
        fine = isinstance(first, ast.Name) or isinstance(first, ast.Call) and self.builtin(first.func, "range")
        inside = [n.elt, *n.generators[0].ifs]
        return fine and len(n.generators) == 1 and all(isinstance(x, (ast.Name, ast.Constant, ast.Compare, ast.cmpop, ast.expr_context)) for y in inside for x in ast.walk(y))

    def once(self, name):
        """Whether an iterator is only gone over in one place, which runs once."""
        used = self.loads(name)
        if len(used) != 1 or len(self.stored[name]) != 1:
            return False
        x, home = used[0], self.parents[id(self.stored[name][0])]
        above = self.parents[id(x)]
        while isinstance(above, ast.comprehension) and isinstance(self.parents[id(above)], ast.GeneratorExp) and self.parents[id(above)].generators[0] is above:
            x = self.parents[id(above)]  # a generator over it, which goes over it once too
            above = self.parents[id(x)]
        if not (id(x) in self.over and isinstance(above, ast.For) or isinstance(above, ast.Call) and self.reads(above.func) and above.func.id not in ("len", "map", "filter", "zip", "enumerate")):
            return False
        while id(above) in self.parents and above is not home:
            before, above = above, self.parents[id(above)]
            if above is not home and isinstance(above, (ast.For, ast.While, ast.comprehension, ast.Lambda, ast.FunctionDef, ast.ListComp, ast.GeneratorExp)):
                return False
        return above is home

    def visit_Call(self, n):
        n = self.generic_visit(n)
        if (self.builtin(n.func, "max") or self.builtin(n.func, "min")) and len(n.args) > 1 and [k.arg for k in n.keywords] == ["key"] and not any(isinstance(x, ast.Starred) for x in n.args):
            n.args = [self.like(ast.List(n.args, ast.Load()), n)]  # max(a, b, key=f)
            return n
        if isinstance(n.func, ast.Name) and n.func.id in self.bound:
            n.func = self.like(copy.deepcopy(self.bound[n.func.id]), n.func)
            return n
        if n.keywords or any(isinstance(x, ast.Starred) for x in n.args):
            return n
        made, how = None, self.member(n.func, "itertools")
        if isinstance(n.func, ast.Attribute) and n.func.attr == "translate" and len(n.args) == 1:
            made = self.translated(n.func.value, n.args[0])
        if self.member(n.func, "operator") and self.member(n.func, "operator") not in ("itemgetter", "attrgetter", "methodcaller"):
            made = self.applied(n.func, n.args)
        elif self.builtin(n.func, "map") and (len(n.args) > 2 or len(n.args) == 2 and self.member(n.args[0], "operator") in (*UNARY,)):
            made = self.each(n.args[0], n.args[1:], "map")
        elif how == "starmap" and len(n.args) == 2 and isinstance(n.args[1], ast.Call) and self.builtin(n.args[1].func, "zip") and len(n.args[1].args) > 1 and not n.args[1].keywords:
            made = self.each(n.args[0], n.args[1].args, "map")
        elif how in ("filterfalse", "takewhile", "dropwhile") and len(n.args) == 2:
            made = self.each(n.args[0], n.args[1], how)
        elif how == "islice" and len(n.args) in (2, 3) and isinstance(n.args[0], ast.Name) and n.args[0].id not in self.iterators:
            ends = [self.place(x) for x in n.args[1:]]
            made = ast.Subscript(n.args[0], ast.Slice(*(ends if len(ends) == 2 else [None, *ends])), ast.Load())
        return self.like(made, n) if made else n

    def translated(self, text, table):
        """text.translate(str.maketrans(old, new, gone)) as a comprehension, or None for any other table."""
        if not isinstance(table, ast.Call) or not isinstance(table.func, ast.Attribute) or table.func.attr != "maketrans" or table.keywords or len(table.args) not in (2, 3) \
                or not (self.builtin(table.func.value, "str") or ast.unparse(table.func.value) == ast.unparse(text)):
            return None
        old, new = table.args[0], table.args[1]
        gone = table.args[2] if len(table.args) == 3 else None
        if not all(isinstance(x, ast.Constant) and isinstance(x.value, str) for x in (old, new)) or len(old.value) != len(new.value) or gone is not None and not isinstance(gone, (ast.Constant, ast.Name, ast.Attribute)):
            return None
        name = self.fresh("char")
        one = lambda: ast.Name(name, ast.Load())
        pairs = dict(zip(old.value, new.value))
        item = ast.Call(ast.Attribute(ast.Dict([ast.Constant(x) for x in pairs], [ast.Constant(x) for x in pairs.values()]), "get", ast.Load()), [one(), one()], []) if pairs else one()
        over = ast.ListComp(item, [ast.comprehension(ast.Name(name, ast.Store()), text, [ast.Compare(one(), [ast.NotIn()], [gone])] if gone is not None else [], 0)])
        return ast.Call(ast.Attribute(ast.Constant(""), "join", ast.Load()), [over], [])

    def place(self, x):
        """A place that islice() takes: none below 0."""
        if isinstance(x, ast.Constant) and (x.value is None or type(x.value) is int and x.value >= 0):
            return None if x.value is None else x
        made = ast.Call(ast.Name("p2b_place", ast.Load()), [x], [])
        made.place = True
        return made


class Steps(ast.NodeTransformer):
    """Writes an iterator that is used in several places, `it = iter(xs)`, as a list and how far it has come."""

    def __init__(self, name, taken, inside):
        self.name, self.inside = name, inside
        self.items, self.at = (next(x for x in (f"{name}_{what}", f"{name}_{what}_") if x not in taken) for what in ("items", "at"))
        self.fine = True

    def parse(self, text, n):
        return [ast.fix_missing_locations(ast.copy_location(x, n)) for x in ast.parse(text.replace("ITEMS", self.items).replace("AT", self.at)).body]

    def is_it(self, n):
        return isinstance(n, ast.Name) and n.id == self.name

    def asks(self, n):
        """Whether this is next(it) or next(it, other)."""
        return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "next" and n.args and self.is_it(n.args[0]) and len(n.args) < 3 and not n.keywords

    def rest(self, n):
        """What `list(it)` or `list(islice(it, k))` takes, as (the call, how many or None), or None."""
        found = []
        for x in ast.walk(n):
            if isinstance(x, ast.Call) and len(x.args) == 1 and not x.keywords and isinstance(x.func, ast.Name) and x.func.id in ("list", "tuple", "sum") and self.is_it(x.args[0]):
                found.append(x)
            if isinstance(x, ast.YieldFrom) and self.is_it(x.value):
                found.append(x)
        return found[0] if len(found) == 1 and sum(map(self.is_it, ast.walk(n))) == 1 else None

    def visit_Name(self, n):
        self.fine = self.fine and n.id != self.name
        return n

    def visit_Try(self, n):
        self.fine = self.fine and not any(map(self.is_it, ast.walk(n)))  # what ends it may be caught
        return n

    def visit_While(self, n):
        self.fine = self.fine and not any(map(self.is_it, ast.walk(n.test)))
        return self.generic_visit(n)

    def visit_For(self, n):
        if not self.is_it(n.iter):
            return self.generic_visit(n)
        n = self.generic_visit(ast.copy_location(ast.For(n.target, ast.Constant(0), n.body, n.orelse), n))
        made = self.parse("while AT < len(ITEMS):\n    x = ITEMS[AT]\n    AT += 1", n)[0]
        made.body[0].targets = [n.target]
        made.body, made.orelse = made.body + n.body, n.orelse
        return made

    def simple(self, n):
        value = getattr(n, "value", None)
        if isinstance(n, ast.Assign) and self.asks(value) and not any(map(self.is_it, (x for t in n.targets for x in ast.walk(t)))):
            if len(value.args) == 1:
                error = "RuntimeError" if self.inside else "StopIteration"  # as Python has it inside a generator
                made = self.parse(f"if AT >= len(ITEMS):\n    raise {error}\nx = ITEMS[AT]\nAT += 1", n)
                made[1].targets = n.targets
            else:
                made = self.parse("if AT < len(ITEMS):\n    x = ITEMS[AT]\n    AT += 1\nelse:\n    x = 0", n)
                made[0].body[0].targets = n.targets
                made[0].orelse[0].targets, made[0].orelse[0].value = copy.deepcopy(n.targets), value.args[1]
            return made
        taken = self.rest(n) if any(map(self.is_it, ast.walk(n))) else None
        if taken is None:
            return self.generic_visit(n)
        part = self.parse("ITEMS[AT:]", n)[0].value
        if isinstance(taken, ast.YieldFrom):
            taken.value = part
        else:
            taken.args = [part]
        return n if isinstance(n, ast.Return) else [n, *self.parse("AT = len(ITEMS)", n)]

    visit_Assign = visit_Expr = visit_Return = visit_AugAssign = simple


def with_steps(node, homes, others):
    """Do that for every iterator of a function that is made once, outside of any loop, and only gone over, asked for the next or emptied."""
    for at, n in enumerate(node.body):
        if not isinstance(n, ast.Assign) or len(n.targets) != 1 or not isinstance(n.targets[0], ast.Name) or not isinstance(n.value, ast.Call) or ast.unparse(n.value.func) != "iter" or len(n.value.args) != 1:
            continue
        name, over = n.targets[0].id, n.value.args[0]
        names = {x.id for x in names_in(node, (ast.Load, ast.Store, ast.Del))} | {x.arg for x in ast.walk(node) if isinstance(x, ast.arg)} | set(homes) | set(others)
        if {"iter", "next", "len", "list"} & ({x.id for x in names_in(node, (ast.Store,))} | set(homes) | set(others)) or not isinstance(over, ast.Name) \
                or sum(x.id == name for x in names_in(node, (ast.Store, ast.Del))) != 1 or sum(x.id == name for x in names_in(node, ast.Load)) < 2 \
                or any(isinstance(x, (ast.Lambda, ast.FunctionDef, ast.GeneratorExp)) for y in node.body for x in ast.walk(y)) \
                or any(isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id == over.id for x in ast.walk(node)) or any(x.id == over.id for x in names_in(node, (ast.Store, ast.Del))):
            continue
        steps = Steps(name, names, any(isinstance(x, (ast.Yield, ast.YieldFrom)) for x in ast.walk(node)))
        rest = []
        for x in copy.deepcopy(node.body[at + 1:]):
            made = steps.visit(x)
            rest += made if isinstance(made, list) else [made]
        if steps.fine:
            begin = steps.parse(f"ITEMS = list({over.id})\nAT = 0", n)
            node.body = [*node.body[:at], *begin, *rest]
            return with_steps(node, homes, others)


def let_go(node):
    """Write `rows.append(row)` as `rows.append(row[:])` where `row` is a list that is made, filled and kept in one block, and that no other
    place in the function uses: then nothing changes it afterwards, and a copy is as good."""
    names = names_in(node, (ast.Store, ast.Del, ast.Load))
    args = {x.arg for x in ast.walk(node) if isinstance(x, ast.arg)}
    blocks = [getattr(n, part) for n in ast.walk(node) for part in ("body", "orelse") if isinstance(getattr(n, part, None), list)]
    for block in blocks:
        for at, n in enumerate(block):
            call = n.value if isinstance(n, ast.Expr) else None
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute) or call.func.attr != "append" or len(call.args) != 1 or not isinstance(call.args[0], ast.Name):
                continue
            name = call.args[0].id
            begin = next((i for i, x in enumerate(block[:at]) if isinstance(x, ast.Assign) and [ast.unparse(t) for t in x.targets] == [name]), None)
            if begin is None or not is_new(block[begin].value) or name in args or any(isinstance(x, ast.Name) and x.id == name for x in ast.walk(block[begin].value)) or ast.unparse(call.func.value) == name:
                continue
            here = [x for y in block[begin:at + 1] for x in ast.walk(y) if isinstance(x, ast.Name) and x.id == name]
            stores = [x for x in here if not isinstance(x.ctx, ast.Load)]
            changed = any(isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr in ("append", "extend", "insert", "sort", "reverse") and ast.unparse(x.func.value) == name
                          for y in block[begin:at] for x in ast.walk(y))
            inner = any(isinstance(x, (ast.Lambda, ast.FunctionDef, ast.GeneratorExp)) for y in block[begin:at + 1] for x in ast.walk(y))
            looked = {id(y) for z in block[begin:at + 1] for x in ast.walk(z) for y in
                      ([x.value] if isinstance(x, (ast.Attribute, ast.Subscript)) else [x.left, *x.comparators] if isinstance(x, ast.Compare)
                       else x.args if isinstance(x, ast.Call) and isinstance(x.func, ast.Name) and x.func.id in ("len", "sum", "min", "max", "any", "all") else [])}
            inner = inner or any(id(x) not in looked for x in here if x not in stores and x is not call.args[0])  # another name for it, perhaps
            if changed and not inner and len(stores) == 1 and len(here) == sum(x.id == name for x in names) and sum(x is not call.args[0] for x in here) == len(here) - 1:
                call.args[0] = ast.fix_missing_locations(ast.copy_location(ast.Subscript(call.args[0], ast.Slice(None, None, None), ast.Load()), call.args[0]))


def simplify(node, homes, others):
    """Rewrite a function, before anything else looks at it."""
    let_go(node)
    with_steps(node, homes, others)
    made = Plain(node, homes, others)
    made.all_loads = names_in(node, ast.Load)
    node.body = [made.visit(x) for x in node.body]
