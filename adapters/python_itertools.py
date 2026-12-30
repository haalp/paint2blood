"""tee, groupby, deque(maxlen=), itemgetter and the like in words that python_plain.py and `draft` know, for python_plain.py."""
import ast, copy
from python_before import each_block, names, parsed


def filled(text, at, **parts):
    """Statements from text, with these expressions for the names in it."""
    class Put(ast.NodeTransformer):
        def visit_Name(self, n):
            return copy.deepcopy(parts[n.id]) if n.id in parts else n
    out = []
    for n in parsed(text, at):
        out.append(ast.fix_missing_locations(Put().visit(n)))
    return out


def one(text, at, **parts):
    return filled(text, at, **parts)[0].value


class Library(ast.NodeTransformer):
    def __init__(self, node, homes, others):
        self.homes, self.node = homes, node
        self.args = [x.arg for x in ast.walk(node) if isinstance(x, ast.arg)]
        self.own = names(node, (ast.Store, ast.Del)) | set(self.args)
        self.taken = self.own | names(node, ast.Load) | set(homes) | set(others)
        self.others = set(others)
        a = node.args
        given = dict(zip([x.arg for x in a.args][len(a.args) - len(a.defaults):], a.defaults)) | {x.arg: d for x, d in zip(a.kwonlyargs, a.kw_defaults) if d}
        self.optional = {x for x, d in given.items() if isinstance(d, ast.Constant) and d.value is None and x not in names(node, ast.Store)}
        self.whole = {x for x in self.args if x not in names(node, ast.Store)}  # arguments that stay what they are

    def of(self, n, module="itertools"):
        """The name in a module of Python's library that this is, or ""."""
        if isinstance(n, ast.Name) and n.id not in self.own and n.id not in self.others:
            home, own = self.homes.get(n.id, ("", ""))
            return own if home == module else ""
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id not in self.own and self.homes.get(n.value.id) == (module, ""):
            return n.attr
        return ""

    def is_call(self, n, name, module="itertools"):
        return isinstance(n, ast.Call) and self.of(n.func, module) == name

    def built(self, n, name):
        return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name and not (name in self.own or name in self.others or name in self.homes)

    def fresh(self, word):
        name = next(x for x in (word, *(f"{word}_{i}" for i in range(2, 99))) if x not in self.taken)
        self.taken.add(name)
        return name

    def groups(self, n):
        """groupby(xs, key) as a list of pairs, or None."""
        named = {k.arg: k.value for k in n.keywords}
        key = n.args[1] if len(n.args) == 2 else named.get("key")
        over = n.args[0] if n.args else None
        plain = isinstance(over, ast.Name) or self.built(over, "enumerate") and isinstance(over.args[0], ast.Name) and len(over.args) == 1
        if not plain or len(n.args) > 2 or not set(named) <= {"key"}:
            return None
        x = self.fresh("each")
        sure = any(isinstance(y, ast.If) and isinstance(key, ast.Name) and ast.unparse(y.test) == f"{key.id} is None" and isinstance(y.body[-1], ast.Return) for y in self.node.body)
        if key is None or isinstance(key, ast.Constant) and key.value is None:
            keys = one("list(OVER)", n, OVER=over)
        elif isinstance(key, ast.Name) and key.id in self.optional and not sure:
            keys = one(f"list(OVER) if KEY is None else [KEY({x}) for {x} in OVER]", n, OVER=over, KEY=key)
        elif isinstance(key, ast.Lambda) and len(key.args.args) == 1 and not key.args.defaults:
            keys = one(f"[KEY for {key.args.args[0].arg} in OVER]", n, OVER=over, KEY=key.body)
        else:
            keys = one(f"[KEY({x}) for {x} in OVER]", n, OVER=over, KEY=key)
        made = one("list(list(OVER), KEYS)", n, OVER=over, KEYS=keys)
        made.grouped = True
        return made

    def visit_Call(self, n):
        n = self.generic_visit(n)
        named = {k.arg: k.value for k in n.keywords}
        if self.of(n.func, "operator") == "itemgetter" and len(n.args) == 1 and not named and isinstance(n.args[0], ast.Constant):
            x = self.fresh("item")
            return one(f"lambda {x}: {x}[AT]", n, AT=n.args[0])
        if self.built(n, "map") and len(n.args) == 2 and not named and isinstance(n.args[1], ast.Call) and self.is_call(n.args[1], "groupby") and isinstance(n.args[0], ast.Lambda):
            made, x = self.groups(n.args[1]), n.args[0].args.args[0].arg
            return ast.copy_location(ast.ListComp(n.args[0].body, [ast.comprehension(ast.Name(x, ast.Store()), made, [], 0)]), n) if made else n
        if self.built(n, "map") and len(n.args) == 2 and not named and isinstance(n.args[0], ast.Name) and n.args[0].id == "next" and "next" not in self.taken - names(self.node, ast.Load) \
                and isinstance(n.args[1], ast.ListComp) and hasattr(n.args[1].generators[0].iter, "grouped"):
            n.args[1].elt = one("EACH[0]", n, EACH=n.args[1].elt)  # a group has at least one item
            return n.args[1]
        if self.is_call(n, "compress") and len(n.args) == 2 and self.is_call(n.args[0], "repeat") and len(n.args[0].args) == 1 and self.built(n.args[1], "zip") and len(n.args[1].args) == 1 \
                and not n.args[1].keywords and isinstance(n.args[0].args[0], ast.Constant):
            x = self.fresh("each")
            return one(f"[VALUE for {x} in OVER]", n, VALUE=n.args[0].args[0], OVER=n.args[1].args[0])  # as a tuple of one is always true
        if self.built(n, "iter") and len(n.args) == 1 and isinstance(n.args[0], (ast.List, ast.Tuple)) and not n.args[0].elts:
            return ast.copy_location(ast.List([], ast.Load()), n)
        if self.built(n, "iter") and len(n.args) == 1 and isinstance(n.args[0], ast.Subscript) and isinstance(n.args[0].slice, ast.Slice) and self.node.returns \
                and ast.unparse(self.node.returns).startswith("list["):
            return n.args[0]  # one of the iterators in the result
        if isinstance(n.func, ast.Name) and n.func.id == "next" and "next" not in self.own | self.others and len(n.args) == 2 and self.is_call(n.args[0], "islice") and len(n.args[0].args) == 3 \
                and isinstance(n.args[0].args[0], ast.Name) and n.args[0].args[0].id in self.whole and isinstance(n.args[0].args[2], ast.Constant) and n.args[0].args[2].value is None \
                and isinstance(n.args[0].args[1], ast.Name):
            at = ast.Call(ast.Name("p2b_place", ast.Load()), [n.args[0].args[1]], [])
            at.place = True
            return one("OVER[AT] if FIRST < len(OVER) else OTHER", n, OVER=n.args[0].args[0], AT=n.args[0].args[1], FIRST=at, OTHER=n.args[1])
        if self.built(n, "map") and len(n.args) == 3 and self.of(n.args[0], "operator") == "getitem" and self.is_call(n.args[1], "repeat") and len(n.args[1].args) == 1 and isinstance(n.args[2], ast.Name):
            cut = self.slices.get(n.args[2].id)
            if cut is not None:
                i, j = self.fresh("i"), self.fresh("j")
                made = one(f"[OVER[{i}:{j}] for {i}, {j} in PAIRS]", n, OVER=n.args[1].args[0], PAIRS=cut)
                made.cut = True
                return made
        if self.built(n, "map") and len(n.args) == 2 and isinstance(n.args[0], ast.Name) and n.args[0].id in ("any", "all") and n.args[0].id not in self.own | self.others:
            x = self.fresh("each")
            return one(f"[{n.args[0].id}({x}) for {x} in OVER]", n, OVER=n.args[1])
        if self.is_call(n, "zip_longest") and len(n.args) == 2 and set(named) <= {"fillvalue"} and not any(isinstance(x, ast.Starred) for x in n.args):
            made = one("list(list(A), list(B), OTHER)", n, A=n.args[0], B=n.args[1], OTHER=named.get("fillvalue", ast.Constant(None)))
            made.longest = True
            return made
        if self.built(n, "zip") and len(n.args) == 2 and not named:
            for k in (0, 1):
                over, rest = n.args[k], n.args[1 - k]
                if self.is_call(over, "cycle") and len(over.args) == 1 and isinstance(over.args[0], ast.Name) and isinstance(rest, ast.Name):
                    # zip(cycle(key), text)
                    i = self.fresh("i")
                    n.args[k] = one(f"[OVER[{i} % len(OVER)] for {i} in range(len(REST) if OVER else 0)]", n, OVER=over.args[0], REST=rest)
                    return n
        if self.of(n.func, "math") == "sumprod" and not named and (len(n.args) == 2 and not any(isinstance(x, ast.Starred) for x in n.args)
                                                                   or len(n.args) == 1 and isinstance(n.args[0], ast.Starred) and self.is_call(n.args[0].value, "tee") and len(n.args[0].value.args) == 1):
            both = n.args if len(n.args) == 2 else [n.args[0].value.args[0]] * 2
            made = one("list(list(FIRST), list(SECOND))", n, FIRST=both[0], SECOND=both[1])
            made.sumprod = True
            return made
        if self.is_call(n, "starmap") and len(n.args) == 2 and self.of(n.args[0], "math") == "sumprod":
            x = self.fresh("pair")
            made = one(f"[list({x}[0], {x}[1]) for {x} in OVER]", n, OVER=n.args[1])
            made.elt.sumprod = True
            return made
        if self.is_call(n, "tee") and len(n.args) == 2 and not named:
            return one("[list(OVER)] * COUNT", n, OVER=n.args[0], COUNT=n.args[1])
        if self.built(n, "zip") and len(n.args) == 1 and isinstance(n.args[0], ast.Starred) and set(named) == {"strict"} and isinstance(named["strict"], ast.Constant):
            n.keywords = []
            if named["strict"].value:
                n.strict = True
            return n
        if self.built(n, "sorted") and len(n.args) == 1 and (isinstance(n.args[0], ast.Name)):
            key, back = named.get("key"), named.get("reverse")
            if isinstance(key, ast.Name) and key.id in self.optional:
                without = ast.copy_location(ast.Call(n.func, n.args, [k for k in n.keywords if k.arg != "key"]), n)
                return one("(WITHOUT) if KEY is None else (WITH)", n, KEY=key, WITHOUT=self.either_way(without), WITH=self.either_way(n))
            return self.either_way(n)
        return n

    def either_way(self, n):
        """sorted(xs, reverse=back), where only the function's caller knows which."""
        back = next((k.value for k in n.keywords if k.arg == "reverse"), None)
        if not isinstance(back, ast.Name) or back.id not in self.whole:
            return n
        rest = [k for k in n.keywords if k.arg != "reverse"]
        turned = ast.Call(n.func, n.args, [*rest, ast.keyword("reverse", ast.Constant(True))])
        return one("DOWN if BACK else UP", n, BACK=back, DOWN=turned, UP=ast.Call(n.func, n.args, rest))

    def visit_IfExp(self, n):
        n = self.generic_visit(n)
        for part in ("body", "orelse"):
            x = getattr(n, part)
            if self.built(x, "map") or self.built(x, "filter"):
                setattr(n, part, one("list(OVER)", n, OVER=x))
        return n

    def visit_BinOp(self, n):
        n = self.generic_visit(n)
        for part in ("left", "right"):  # (x,) * n, next to rows that are lists
            x = getattr(n, part)
            if isinstance(x, ast.Tuple) and len(x.elts) == 1 and not isinstance(x.elts[0], ast.Starred):
                setattr(n, part, ast.copy_location(ast.List(x.elts, ast.Load()), x))
        return n

    def visit_List(self, n):
        n = self.generic_visit(n)
        if len(n.elts) > 1 and isinstance(n.elts[-1], ast.Starred) and isinstance(n.elts[-1].value, ast.Name) and not any(isinstance(x, ast.Starred) for x in n.elts[:-1]):
            return one("FIRST + list(REST)", n, FIRST=ast.List(n.elts[:-1], ast.Load()), REST=n.elts[-1].value)
        return n

    def group_loop(self, target, body):
        """Whether each group is gone over at most once, before the next one."""
        if not isinstance(target, ast.Tuple) or len(target.elts) != 2 or not all(isinstance(x, ast.Name) for x in target.elts):
            return False
        name = target.elts[1].id
        inside = [x for y in body for x in ast.walk(y)]
        used = [x for x in inside if isinstance(x, ast.Name) and x.id == name]
        loops = [y for x in inside if isinstance(x, (ast.For, ast.While, ast.Lambda, ast.FunctionDef)) for part in (x.body if isinstance(x.body, list) else [x.body]) for y in ast.walk(part)]
        everywhere = [x for x in ast.walk(self.node) if isinstance(x, ast.Name) and x.id == name]
        return len(used) < 2 and not any(x is y for x in used for y in loops) and len(everywhere) == len(used) + 1

    def visit_ListComp(self, n):
        first = n.generators[0]
        if self.is_call(first.iter, "groupby") and len(n.generators) == 1 and self.group_loop(first.target, [n.elt, *first.ifs]):
            first.iter = self.groups(first.iter) or first.iter
        return self.generic_visit(n)

    visit_GeneratorExp = visit_DictComp = visit_ListComp

    def statement(self, n):
        """The statements for one."""
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id in self.slices:
            return []
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            return [n]
        if isinstance(n, ast.While) and isinstance(n.test, ast.NamedExpr) and not n.orelse:
            # while part := f():
            name = ast.Name(n.test.target.id, ast.Load())
            if not any(isinstance(x, ast.Continue) for y in n.body for x in ast.walk(y)):
                once = ast.copy_location(ast.Assign([ast.copy_location(ast.Name(name.id, ast.Store()), n)], n.test.value), n)
                n.test = ast.copy_location(name, n)
                n.body.append(copy.deepcopy(once))
                return [once, n]
            first = filled("NAME = 0\nif not NAME:\n    break", n, NAME=name)
            first[0].targets, first[0].value = [ast.copy_location(ast.Name(name.id, ast.Store()), n)], n.test.value
            return [ast.copy_location(ast.While(ast.copy_location(ast.Constant(True), n), first + n.body, []), n)]
        if isinstance(n, ast.If) and isinstance(n.test, ast.NamedExpr):
            made = ast.copy_location(ast.Assign([ast.Name(n.test.target.id, ast.Store())], n.test.value), n)
            n.test = ast.copy_location(ast.Name(n.test.target.id, ast.Load()), n)
            return [ast.fix_missing_locations(made), n]
        if isinstance(n, ast.For) and self.is_call(n.iter, "groupby") and self.group_loop(n.target, n.body):
            n.iter = self.groups(n.iter) or n.iter
        if isinstance(n, ast.For) and self.is_call(n.iter, "filterfalse") and len(n.iter.args) == 2 and isinstance(n.iter.args[0], ast.Attribute) and n.iter.args[0].attr == "__contains__" \
                and isinstance(n.target, ast.Name):
            # The set may grow on the way.
            n.body = [*filled("if ITEM in SET:\n    continue", n, ITEM=ast.Name(n.target.id, ast.Load()), SET=n.iter.args[0].value), *n.body]
            n.iter = n.iter.args[1]
        if isinstance(n, (ast.Assign, ast.Return)) and n.value:
            # What takewhile() looks at twice gets a name.
            found = [x for x in ast.walk(n.value) if (self.is_call(x, "takewhile") or self.is_call(x, "dropwhile")) and len(x.args) == 2]
            inner = {id(y) for x in ast.walk(n.value) if isinstance(x, (ast.Lambda, ast.IfExp, ast.BoolOp)) for y in ast.walk(x)} \
                | {id(y) for x in ast.walk(n.value) if isinstance(x, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)) for y in ast.walk(x) if not any(y is z for z in ast.walk(x.generators[0].iter))}
            if len(found) == 1 and id(found[0]) not in inner and isinstance(found[0].args[1], ast.Call) and self.built(found[0].args[1], "zip") | self.built(found[0].args[1], "map") | self.built(found[0].args[1], "range"):
                name = self.fresh("items")
                before = filled(f"{name} = list(OVER)", n, OVER=found[0].args[1])
                found[0].args[1] = ast.copy_location(ast.Name(name, ast.Load()), n)
                return [*before, n]
        if isinstance(n, ast.For):
            made = self.fed(n)
            if made:
                return made
        if isinstance(n, ast.Try) and len(n.handlers) == 1 and isinstance(n.handlers[0].type, ast.Name) and not n.finalbody:
            return self.tried(n)
        if isinstance(n, ast.Assign) and len(n.targets) == 1:
            return self.assigned(n)
        if isinstance(n, ast.Return) and n.value and isinstance(n.value, ast.Call) and len(n.value.args) == 1 and (self.built(n.value, "tuple") or self.built(n.value, "list")):
            inner = n.value.args[0]
            if self.built(inner, "map") and len(inner.args) == 2 and isinstance(inner.args[0], ast.Attribute) and inner.args[0].attr == "pop" and isinstance(inner.args[0].value, ast.Name):
                out, x = self.fresh("taken"), self.fresh("at")
                return filled(f"{out} = []\nfor {x} in OVER:\n    {out}.append(ON.pop({x}))\nreturn {out}", n, OVER=inner.args[1], ON=inner.args[0].value)
        return [n]

    def tried(self, n):
        kind = n.handlers[0].type.id
        first = n.body[0]
        if kind == "TypeError":
            # What is annotated as something to go over comes as a list here, which has a length and can be cut, and its items fit in a set.
            calls = [x for x in ast.walk(first) if isinstance(x, ast.Call)]
            sized = isinstance(first, (ast.Assign, ast.Expr)) and all(self.built(x, "len") and isinstance(x.args[0], ast.Name) for x in calls) \
                and all(isinstance(x, (ast.Assign, ast.Expr, ast.Call, ast.Name, ast.Constant, ast.Subscript, ast.Slice, ast.expr_context)) for x in ast.walk(first))
            asked = False
            if len(n.body) == 1:
                asked = isinstance(first, ast.If) and isinstance(first.test, ast.Compare) and isinstance(first.test.ops[0], (ast.In, ast.NotIn)) \
                    and all(isinstance(x, ast.Name) for x in (first.test.left, *first.test.comparators))
            if len(n.body) == 1 and sized and {x.id for x in ast.walk(first) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Load)} <= {"len", *self.whole}:
                return ([] if isinstance(first, ast.Expr) else [first]) + n.orelse
            if asked and names(first.test.comparators[0], ast.Load) <= self.sets:
                return [first, *n.orelse]
            adds = {x for x, found in self.stored.items() if isinstance(found[0], ast.Attribute) and found[0].attr == "add" and ast.unparse(found[0].value) in self.sets}
            if all(isinstance(x, ast.If) and isinstance(x.test, ast.Compare) and isinstance(x.test.ops[0], (ast.In, ast.NotIn)) and names(x.test.comparators[0], ast.Load) <= self.sets
                   or isinstance(x, ast.Expr) and isinstance(x.value, ast.Call) and getattr(x.value.func, "id", "") in adds for x in n.body):
                return [*n.body, *n.orelse]
        if kind == "StopIteration" and len(n.body) == 1 and isinstance(first, ast.Assign) and isinstance(first.value, ast.List) and len(first.value.elts) == 1 and self.built(first.value.elts[0], "next") and not n.orelse \
                and isinstance(n.handlers[0].body[-1], (ast.Return, ast.Raise)):
            name = self.fresh("item")
            taken = ast.copy_location(ast.Assign([ast.Name(name, ast.Store())], first.value.elts[0]), n)
            first.value = one("[ITEM]", n, ITEM=ast.Name(name, ast.Load()))
            n.body = [ast.fix_missing_locations(taken)]
            return [n, first]
        return [n]

    def fed(self, n):
        """`for _ in islice(map(window.append, xs), start, None, step)`: the list grows as the loop asks for the next step."""
        over = n.iter
        if not self.is_call(over, "islice") or len(over.args) != 4 or over.keywords or not self.built(over.args[0], "map") or len(over.args[0].args) != 2 or n.orelse \
                or not (isinstance(over.args[2], ast.Constant) and over.args[2].value is None) or not isinstance(n.target, ast.Name):
            return None
        put, items = over.args[0].args
        if not isinstance(put, ast.Attribute) or put.attr != "append" or not isinstance(put.value, ast.Name) \
                or any(isinstance(x, (ast.Break, ast.Continue, ast.Return)) for y in n.body for x in ast.walk(y)) or any(x.id == n.target.id for y in n.body for x in ast.walk(y) if isinstance(x, ast.Name)):
            return None
        more, x, at, start, step = (self.fresh(w) for w in ("more", "item", "at", "start", "step"))
        if self.is_call(items, "chain") and items.args and not items.keywords:
            parts = [one("list(OVER)", n, OVER=y) for y in items.args]
            before = [y for i, p in enumerate(parts) for y in filled(f"{more}_{i} = PART", n, PART=p)]
            before += filled(f"{more} = " + " + ".join(f"{more}_{i}" for i in range(len(parts))), n)
        else:
            before = filled(f"{more} = list(OVER)", n, OVER=items)
        made = filled(f"{start} = START\n{step} = STEP\nif {start} < 0 or {step} < 1:\n    raise ValueError()\nfor {at}, {x} in enumerate({more}):\n    LIST.append({x})\n"
                      f"    if {at} >= {start} and ({at} - {start}) % {step} == 0:\n        pass", n, START=over.args[1], STEP=over.args[3], LIST=put.value)
        made[-1].body[-1].body = n.body
        made[-1].body[0:1] = self.kept(made[-1].body[0])
        return before + made

    def kept(self, n):
        """An append() to a deque with a longest length, which drops the first item then."""
        call = n.value if isinstance(n, ast.Expr) else None
        name = call.func.value.id if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "append" and isinstance(call.func.value, ast.Name) else ""
        most = self.longest.get(name)
        return [n, *filled("if len(LIST) > MOST:\n    LIST.pop(0)", n, LIST=call.func.value, MOST=most)] if most else [n]

    def assigned(self, n):
        to, value = n.targets[0], n.value
        if isinstance(to, ast.Tuple) and self.is_call(value, "tee") and all(isinstance(x, ast.Name) for x in to.elts) and not value.keywords \
                and (len(value.args) == 1 and len(to.elts) == 2 or len(value.args) == 2 and isinstance(value.args[1], ast.Constant) and value.args[1].value == len(to.elts)):
            items = self.fresh("items")
            return filled(f"{items} = list(OVER)\n" + "\n".join(f"{x.id} = {'list' if self.used_once(x.id) else 'iter'}({items})" for x in to.elts), n, OVER=value.args[0])
        if isinstance(to, ast.Name) and (self.built(value, "filter") or self.built(value, "map")) and len(value.args) == 2 and not value.keywords and isinstance(value.args[0], ast.Name) \
                and value.args[0].id in self.whole and to.id not in self.args and not self.used_once(to.id) and self.stored.get(to.id) == [value]:
            items = self.fresh("items")
            return filled(f"{items} = list(OVER)\n{to.id} = iter({items})", n, OVER=value)
        if isinstance(to, ast.Name) and self.is_call(value, "groupby"):
            made, items = self.groups(value), self.fresh("groups")
            return filled(f"{items} = GROUPS\n{to.id} = iter({items})", n, GROUPS=made) if made else [n]
        if isinstance(to, ast.Name) and to.id in self.longest:
            times = value.right if isinstance(value, ast.BinOp) else None
            made = value.left if times else value
            most, given = self.longest[to.id], made.args[0] if made.args else None
            out = filled("if MOST < 0:\n    raise ValueError()", n, MOST=most) + filled(f"{to.id} = []" if given is None else f"{to.id} = list(GIVEN)", n, GIVEN=given)
            if given is not None:
                out += (filled(f"{to.id} = {to.id} * TIMES", n, TIMES=times) if times else []) + filled(f"{to.id} = {to.id}[max(0, len({to.id}) - MOST):]", n, MOST=most)
            return out
        return [n]

    def used_once(self, name):
        """Whether a name is read in one place that is reached at most once."""
        used = [x for x in ast.walk(self.node) if isinstance(x, ast.Name) and x.id == name and isinstance(x.ctx, ast.Load)]
        again = [y for x in ast.walk(self.node) if isinstance(x, (ast.For, ast.While, ast.Lambda, ast.FunctionDef)) and x is not self.node
                 for part in (x.body if isinstance(x.body, list) else [x.body]) for y in ast.walk(part)]
        again += [y for x in ast.walk(self.node) if isinstance(x, (ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)) for y in ast.walk(x) if y not in list(ast.walk(x.generators[0].iter))]
        return len(used) == 1 and not any(used[0] is y for y in again) and not any(isinstance(x, ast.Call) and getattr(x.func, "id", "") == "next" and used[0] in x.args for x in ast.walk(self.node))

    def look(self):
        """The names of deques with a longest length, with that, and of sets."""
        stored = {}
        for n in ast.walk(self.node):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                stored.setdefault(n.targets[0].id, []).append(n.value)
        times = {}
        for x in ast.walk(self.node):
            if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                times[x.id] = times.get(x.id, 0) + 1
        self.stored = {x: found for x, found in stored.items() if times[x] == len(found) == 1}
        self.sets = {x for x, found in stored.items() if times[x] == 1 and self.built(found[0], "set") and not found[0].args}
        # slices = map(slice, starts, ends), used once as what to cut out of a list
        self.slices = {}
        for x, found in self.stored.items():
            made = found[0]
            if self.used_once(x) or self.built(made, "map") and sum(isinstance(y, ast.Name) and y.id == x for y in ast.walk(self.node)) == 2:
                if self.built(made, "map") and len(made.args) == 3 and isinstance(made.args[0], ast.Name) and made.args[0].id == "slice":
                    self.slices[x] = one("zip(A, B)", made, A=made.args[1], B=made.args[2])
                if self.is_call(made, "starmap") and len(made.args) == 2 and isinstance(made.args[0], ast.Name) and made.args[0].id == "slice":
                    self.slices[x] = made.args[1]
        self.longest = {}
        above = {id(c): x for x in ast.walk(self.node) for c in ast.iter_child_nodes(x)}
        for name, found in stored.items():
            made = found[0].left if isinstance(found[0], ast.BinOp) and isinstance(found[0].op, ast.Mult) else found[0]
            if times[name] != 1 or not self.is_call(made, "deque", "collections"):
                continue
            named = {k.arg: k.value for k in made.keywords}
            most = made.args[1] if len(made.args) == 2 else named.get("maxlen")
            if not isinstance(most, (ast.Name, ast.Constant)) or isinstance(most, ast.Constant) and type(most.value) is not int or isinstance(most, ast.Name) and times.get(most.id, 0) > (most.id not in self.args):
                continue
            def fine(x):
                up = above[id(x)]
                if isinstance(up, ast.Attribute):
                    call = above[id(up)]
                    return up.attr in ("append", "popleft", "clear") and isinstance(call, ast.Call) and (call.func is up and (up.attr != "append" or isinstance(above[id(call)], ast.Expr))
                                                                                                       or self.built(call, "map") and self.is_call(above[id(call)], "islice"))
                return not isinstance(up, (ast.Assign, ast.Return, ast.Yield))
            if all(fine(x) for x in ast.walk(self.node) if isinstance(x, ast.Name) and x.id == name and isinstance(x.ctx, ast.Load)):
                self.longest[name] = most


def spread(n):
    """`yield from [seq[i:j] for i, j in pairs]` as a loop."""
    over = n.value.value if isinstance(n, ast.Expr) and isinstance(n.value, ast.YieldFrom) else None
    if not isinstance(over, ast.ListComp) or len(over.generators) != 1 or not getattr(over, "cut", False):
        return [n]
    first = over.generators[0]
    return [ast.fix_missing_locations(ast.copy_location(ast.For(first.target, first.iter, [ast.copy_location(ast.Expr(ast.Yield(over.elt)), n)], []), n))]


def in_words(node, homes, others):
    made = Library(node, homes, others)
    made.look()
    def lone(n):
        """filler = map(window.append, xs), which only the loop after it asks for."""
        return isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and made.built(n.value, "map") and len(n.value.args) == 2 \
            and isinstance(n.value.args[0], ast.Attribute) and n.value.args[0].attr == "append"
    for i, n in enumerate(node.body[:-1]):
        after = node.body[i + 1]
        if lone(n) and isinstance(after, ast.For) and made.is_call(after.iter, "islice") and after.iter.args and isinstance(after.iter.args[0], ast.Name) and after.iter.args[0].id == n.targets[0].id \
                and sum(isinstance(x, ast.Name) and x.id == n.targets[0].id for x in ast.walk(node)) == 2:
            after.iter.args[0] = n.value
            del node.body[i]
            break
    made.look()
    each_block(node, lambda n: [y for x in made.statement(n) for y in made.kept(x)])
    node.body = [made.visit(x) for x in node.body]
    each_block(node, spread)
    # seen_list = [], for what can't happen here
    for _ in range(2):
        read = names(node, ast.Load)
        each_block(node, lambda n: [] if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and n.targets[0].id not in read and n.targets[0].id in made.stored
                   and isinstance(n.value, (ast.List, ast.Attribute)) and not getattr(n.value, "elts", []) else [n])
    ast.fix_missing_locations(node)
