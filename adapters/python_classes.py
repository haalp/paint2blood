"""The fields of plain Python classes and what is in them, and their methods as functions, for python.py."""
import ast, copy
from python_changes import FAILED, careful, is_path
from python_without import leave_out

FORBIDDEN = {"__new__", "__setattr__", "__getattr__", "__getattribute__", "__delattr__", "__get__", "__set__", "__init_subclass__", "__del__"}
# Methods of a kind of their own that become functions like any other.
SPECIAL = {"__len__", "__contains__", "__getitem__", "__setitem__", "__bool__", "__eq__", "__lt__", "__str__", "__repr__", "__init__", "__iter__"}
NUMBERS = ("i64", "f64")
# Methods of a text that give another.
SAME = {"upper", "lower", "swapcase", "capitalize", "title", "strip", "lstrip", "rstrip", "replace", "join", "format", "zfill", "ljust", "rjust", "center"}
# Functions of Python's that go over what they are given.
OVER = {"list", "tuple", "set", "sorted", "sum", "min", "max", "any", "all", "enumerate", "zip", "map", "filter"}


def parts(kind):
    """What a kind is made of: `Map` and its two parts, or the kind itself and nothing."""
    if kind.startswith("fn("):
        return kind, []
    if kind.startswith("("):
        head, inner = "()", kind[1:-1]
    elif "<" in kind and kind[:kind.index("<")] in ("Vec", "Map", "Set", "Option", "Box"):
        head, inner = kind[:kind.index("<")], kind[kind.index("<") + 1:-1]
    else:
        return kind, []
    out, deep, start = [], 0, 0
    for i, c in enumerate(inner):
        deep += (c in "<({") - (c in ">)}" and inner[i - 1:i + 1] != "->")
        if c == "," and not deep:
            out.append(inner[start:i].strip())
            start = i + 1
    return head, [*out, inner[start:].strip()]


def whole(head, inner):
    return f"({', '.join(inner)})" if head == "()" else f"{head}<{', '.join(inner)}>"


def merged(a, b):
    """The kind that two values of one name have together, where `?` is anything and `none` is None; "" when there is none."""
    if not a or not b:
        return ""
    if a == b or b == "?":
        return a
    if a == "?":
        return b
    if "none" in (a, b):
        other = b if a == "none" else a
        return other if other.startswith("Option<") else f"Option<{other}>"
    (one, inside), (other, others) = parts(a), parts(b)
    if one == "Option" or other == "Option":
        held = merged(inside[0] if one == "Option" else a, others[0] if other == "Option" else b)
        return held and f"Option<{held}>"
    if one != other or len(inside) != len(others) or not inside:
        return ""
    both = [merged(x, y) for x, y in zip(inside, others)]
    return whole(one, both) if all(both) else ""


def all_merged(kinds):
    """The same for several, without those that nothing is known of."""
    out = "?"
    for k in kinds:
        if k:
            out = merged(out, k)
            if not out:
                return ""
    return "" if out == "?" else out


def clear(kind):
    """Whether a kind leaves nothing open."""
    return bool(kind) and "?" not in kind and kind != "none" and "none" not in parts(kind)[1]


def self_name(method):
    return method.args.args[0].arg if method.args.args and not is_static(method) else ""


def function_name(cls, method):
    """What the function for a method is called. What makes an object is Type_new."""
    return f"{cls}_{'new' if method == '__init__' else method}"


def is_static(method):
    return any(isinstance(d, ast.Name) and d.id == "staticmethod" for d in method.decorator_list)


def assigned(nodes):
    """Every (target, value, annotation) in some statements, in the order they are written. The value is None for a loop."""
    found = []
    for top in nodes:
        for n in ast.walk(top):
            if isinstance(n, ast.Assign):
                for to in n.targets:
                    if isinstance(to, (ast.Tuple, ast.List)):
                        values = n.value.elts if isinstance(n.value, (ast.Tuple, ast.List)) and len(n.value.elts) == len(to.elts) else [None] * len(to.elts)
                        found += [(x, value, None) for x, value in zip(to.elts, values)]
                    else:
                        found.append((to, n.value, None))
            elif isinstance(n, ast.AnnAssign):
                found.append((n.target, n.value, n.annotation))
            elif isinstance(n, ast.AugAssign):
                found.append((n.target, None, None))
    return sorted(found, key=lambda x: (x[0].lineno, x[0].col_offset))


def is_abstract(method):
    return any(ast.unparse(d).split(".")[-1] == "abstractmethod" for d in method.decorator_list)


def with_parent(types, module, node):
    """A class with what it has from its parent, a class of the same module, put into it. The class itself when it has no
    such parent, or does more with it than have its __init__ run."""
    parent = types.classes[module].get(getattr(node.bases[0], "id", "")) if len(node.bases) == 1 else None
    if not parent or parent is node or node.decorator_list or node.keywords:
        return node
    parent = with_parent(types, module, parent)
    if not types.behaves(module, parent) or getattr(parent, "type_params", []) or getattr(node, "type_params", []):
        return node
    made = copy.deepcopy(node)
    own = {n.name for n in made.body if isinstance(n, ast.FunctionDef)}
    above = {n.name: n for n in parent.body if isinstance(n, ast.FunctionDef)}
    for method in made.body:
        if isinstance(method, ast.FunctionDef) and any(isinstance(n, ast.Name) and n.id == "super" for n in ast.walk(method)):
            if method.name != "__init__" or not run_parent(method, above.get("__init__")):
                return node
    abstract = {name for name, n in above.items() if is_abstract(n)}
    made.body = [copy.deepcopy(n) for n in parent.body if getattr(n, "name", "") not in own | abstract] + made.body
    made.bases = []
    return made


def run_parent(method, init):
    """Put the parent's __init__ in the place of `super().__init__(a, b)`. False when that isn't a statement of its own."""
    at = [i for i, n in enumerate(method.body) if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and ast.unparse(n.value.func) == "super().__init__"]
    count = sum(isinstance(n, ast.Name) and n.id == "super" for n in ast.walk(method))
    if len(at) != 1 or count != 1:
        return False
    call, this = method.body[at[0]].value, self_name(method)
    if not init:
        body = []
        if call.args or call.keywords:
            return False
    else:
        a = init.args
        names = [x.arg for x in a.args[1:]]
        given = dict(zip(names, call.args)) | {k.arg: k.value for k in call.keywords}
        for name, value in zip(names[len(names) - len(a.defaults):] if a.defaults else [], a.defaults):
            given.setdefault(name, value)
        if set(given) != set(names) or len(call.args) > len(names) or a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs \
                or any(isinstance(n, (ast.Return, ast.Lambda, ast.FunctionDef)) for x in init.body for n in ast.walk(x)):
            return False
        taken = {n.id for n in ast.walk(method) if isinstance(n, ast.Name)} | {x.arg for x in method.args.args}
        locals_ = {n.id for x in init.body for n in ast.walk(x) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | set(names)
        body = []
        for name in names:
            value = copy.deepcopy(given[name])
            annotation = next(x.annotation for x in a.args if x.arg == name)
            to = ast.Name(name + "_above", ast.Store())
            body.append(ast.AnnAssign(to, copy.deepcopy(annotation), value, 1) if annotation else ast.Assign([to], value))
        if any(name + "_above" in taken for name in locals_):
            return False
        for x in init.body:
            x = Renamed(self_name(init), this).visit(copy.deepcopy(x))
            for name in locals_:
                x = Renamed(name, name + "_above").visit(x)
            body.append(x)
    place = method.body[at[0]]
    method.body[at[0]:at[0] + 1] = [ast.fix_missing_locations(n if hasattr(n, "lineno") else ast.copy_location(n, place)) for n in body]
    return True


class Guess:
    """The kinds of expressions in one function, as far as the source tells; "" where it doesn't."""

    def __init__(self, types, module, node, name, fields=None):
        self.types, self.module, self.fields, self.this, self.open = types, module, fields, self_name(node) if fields else "", set()
        self.args, self.known, self.own = {x.arg: x.annotation for x in node.args.posonlyargs + node.args.args if x.arg != self.this}, {}, name
        self.stores, self.steps = {}, {}
        for to, value, annotation in assigned(node.body):
            if isinstance(to, ast.Name):
                self.stores.setdefault(to.id, []).append((value, annotation))
        for n in ast.walk(node):
            if isinstance(n, (ast.For, ast.comprehension)) and isinstance(n.target, ast.Name):
                self.steps.setdefault(n.target.id, []).append(n.iter)

    def name(self, x):
        if x in self.open:
            return ""
        if x in self.known:
            return self.known[x]
        self.open.add(x)
        found = [self.types.place(self.module, self.own, x, self.args[x])] if x in self.args else []
        if x not in self.args and x not in self.stores and x not in self.steps and x in self.types.constants[self.module]:
            found = [self.of(self.types.constants[self.module][x])]
        for value, annotation in self.stores.get(x, []):
            found.append(self.types.kind(self.module, annotation) if annotation else self.of(value) if value else "")
        found += [self.item(self.of(over)) for over in self.steps.get(x, [])]
        self.open.discard(x)
        if not self.open and not self.types.open:
            self.known[x] = all_merged(found)
        return all_merged(found)

    def item(self, kind):
        """What going over a value gives."""
        found = self.types.class_in(kind) if "{" in kind or "." in kind else None
        if found:
            method = self.types.functions[found[0]].get(function_name(found[1], "__iter__"))
            return parts(self.types.place(*found[:1], method.name, "return", method.returns))[1][0] if method else ""
        head, inner = parts(kind)
        return "str" if kind == "str" else inner[0] if head in ("Vec", "Map", "Set") else inner[0] if head == "()" and len(set(inner)) == 1 else ""

    def of(self, n):
        if isinstance(n, ast.Constant):
            return "none" if n.value is None else {int: "i64", str: "str", bool: "bool", float: "f64"}.get(type(n.value), "")
        if isinstance(n, ast.Name):
            return self.name(n.id)
        if isinstance(n, (ast.List, ast.Set)):
            inner = all_merged(map(self.of, n.elts)) if n.elts else "?"
            return whole("Vec" if isinstance(n, ast.List) else "Set", [inner]) if inner else ""
        if isinstance(n, ast.Tuple):
            inner = [self.of(x) for x in n.elts]
            return whole("()", inner) if len(inner) > 1 and all(inner) else ""
        if isinstance(n, ast.Dict):
            inner = [all_merged(map(self.of, xs)) if xs else "?" for xs in (n.keys, n.values)] if all(n.keys) else [""]
            return whole("Map", inner) if all(inner) else ""
        if isinstance(n, (ast.ListComp, ast.SetComp)):
            inner = self.of(n.elt)
            return whole("Vec" if isinstance(n, ast.ListComp) else "Set", [inner]) if inner else ""
        if isinstance(n, ast.DictComp):
            inner = [self.of(n.key), self.of(n.value)]
            return whole("Map", inner) if all(inner) else ""
        if isinstance(n, (ast.Compare, ast.UnaryOp)) and not (isinstance(n, ast.UnaryOp) and not isinstance(n.op, ast.Not)):
            return "bool"
        if isinstance(n, ast.UnaryOp):
            return self.of(n.operand)
        if isinstance(n, ast.JoinedStr):
            return "str"
        if isinstance(n, (ast.BoolOp, ast.IfExp)):
            return all_merged(map(self.of, n.values if isinstance(n, ast.BoolOp) else [n.body, n.orelse]))
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Mod) and isinstance(n.left, ast.Constant) and isinstance(n.left.value, str):
                return "str"
            a, b = self.of(n.left), self.of(n.right)
            if a in NUMBERS and b in NUMBERS:
                return "f64" if "f64" in (a, b) or isinstance(n.op, ast.Div) else "i64"
            if isinstance(n.op, ast.Mult) and b == "i64":
                return a
            if isinstance(n.op, ast.Mult) and a == "i64":
                return b
            return merged(a, b) if isinstance(n.op, ast.Add) else ""
        if isinstance(n, ast.Subscript):
            on = self.of(n.value)
            if isinstance(n.slice, ast.Slice):
                return on
            head, inner = parts(on)
            if head == "()" and isinstance(n.slice, ast.Constant) and type(n.slice.value) is int and -len(inner) <= n.slice.value < len(inner):
                return inner[n.slice.value]
            return "str" if on == "str" else inner[0] if head == "Vec" else inner[1] if head == "Map" else ""
        if isinstance(n, ast.Attribute):
            if self.this and isinstance(n.value, ast.Name) and n.value.id == self.this:
                return self.fields.kind(n.attr)
            return self.types.field(self.of(n.value), n.attr)
        if isinstance(n, ast.Call):
            return self.call(n)
        return ""

    def call(self, n):
        made = self.types.find(self.module, n.func, self.types.classes)
        if made:
            return self.types.record(*made)
        called = self.types.find(self.module, n.func, self.types.functions)
        if called:
            return self.types.place(*called, "return", self.types.functions[called[0]][called[1]].returns)
        if self.types.comes_from(self.module, n.func, ("collections",), "deque"):
            return (self.over(n.args[0]) if n.args else "Vec<?>") if len(n.args) < 2 and not n.keywords else ""
        if self.types.comes_from(self.module, n.func, ("collections",), "Counter") and not n.args and not n.keywords:
            return "Map<?, i64>"
        if self.types.comes_from(self.module, n.func, ("collections",), "defaultdict") and len(n.args) == 1 and not n.keywords:
            inner = {"int": "i64", "float": "f64", "str": "str", "list": "Vec<?>", "set": "Set<?>", "dict": "Map<?, ?>"}.get(getattr(n.args[0], "id", ""), "")
            return inner and f"Map<?, {inner}>"
        if any(self.types.comes_from(self.module, n.func, ("re",), x) for x in ("sub", "escape")):
            return "str"
        if isinstance(n.func, ast.Attribute) and n.func.attr in SAME and self.of(n.func.value) == "str":
            return "str"
        if isinstance(n.func, ast.Attribute) and n.func.attr in ("copy", "pop", "popleft") and len(n.args) < 2:
            on = self.of(n.func.value)
            return on if n.func.attr == "copy" else self.item(on) if parts(on)[0] == "Vec" else ""
        name = n.func.id if isinstance(n.func, ast.Name) else ""
        if name in ("len", "int", "ord", "hash"):
            return "i64"
        if name in ("str", "float", "bool"):
            return {"str": "str", "float": "f64", "bool": "bool"}[name]
        if name in ("list", "sorted", "set", "dict") and not n.args:
            return {"list": "Vec<?>", "set": "Set<?>", "dict": "Map<?, ?>"}.get(name, "")
        if name in ("list", "sorted", "set"):
            inner = self.item(self.of(n.args[0]))
            return inner and whole("Set" if name == "set" else "Vec", [inner])
        if name == "dict":
            return self.of(n.args[0]) if parts(self.of(n.args[0]))[0] == "Map" else ""
        if name == "range":
            return "Vec<i64>"
        if name in ("abs", "sum", "min", "max") and n.args:
            return self.of(n.args[0]) if name == "abs" or len(n.args) > 1 else self.item(self.of(n.args[0]))
        return ""

    def over(self, n):
        inner = self.item(self.of(n))
        return inner and whole("Vec", [inner])


class Fields:
    """What a class keeps in its objects: the fields that its __init__ sets."""

    def __init__(self, types, module, name):
        self.types, self.module, self.name, self.open = types, module, name, set()
        self.node = node = types.classes[module][name]
        self.known = None  # the kinds of all fields, once they are clear
        self.methods = {n.name: n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        self.written, self.order = {}, []
        for n in node.body:
            if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and not n.value:
                self.written[n.target.id] = n.annotation
        self.fine = "__init__" in self.methods and not FORBIDDEN & set(self.methods) and self.look()

    def look(self):
        """Find where the fields get their values. False when an object can have others than __init__ gives it."""
        self.guesses, self.values, later = [], {}, set()
        if any(map(is_abstract, self.methods.values())):
            return False  # there are no objects of it
        for name, method in self.methods.items():
            this = self_name(method)
            if not this:
                continue
            if any(isinstance(n, (ast.Lambda, ast.FunctionDef)) and any(x.arg == this for x in ast.walk(n.args) if isinstance(x, ast.arg)) for y in method.body for n in ast.walk(y)):
                return False
            guess = Guess(self.types, self.module, method, function_name(self.name, name), self)
            self.guesses.append((this, method, guess))
            for n in ast.walk(method):
                if isinstance(n, ast.Name) and n.id == this and not isinstance(n.ctx, ast.Load) \
                        or isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Del) and isinstance(n.value, ast.Name) and n.value.id == this \
                        or isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("setattr", "delattr", "vars"):
                    return False
            loops = [(n.target, None, None) for n in ast.walk(method) if isinstance(n, ast.For)]
            for to, value, annotation in assigned(method.body) + loops:
                for x in ast.walk(to):
                    if not (isinstance(x, ast.Attribute) and isinstance(x.ctx, ast.Store) and isinstance(x.value, ast.Name) and x.value.id == this):
                        continue
                    later.add(x.attr)
                    if name == "__init__" and x.attr not in self.order:
                        self.order.append(x.attr)
                    if annotation:
                        self.written[x.attr] = annotation
                    self.values.setdefault(x.attr, []).append((guess, value if x is to else None))
        return bool(self.order) and later <= set(self.order) and not later & set(self.methods) \
            and all(x.isascii() and not x.startswith("__") for x in self.order)

    def kinds(self):
        """The kinds of all fields by name, or {} when one isn't clear."""
        if not self.fine:
            return {}
        found = {x: self.kind(x) for x in self.order}
        return found if all(map(clear, found.values())) else {}

    def kind(self, x):
        if self.known:
            return self.known.get(x, "")
        if x not in self.order or x in self.open:
            return ""
        if x in self.written:
            annotated = self.types.place(self.module, self.name, x, self.written[x])
            if annotated:
                return annotated
        seen = self.types.place(self.module, self.name, x, None)
        if seen:
            return seen
        self.open.add(x)
        found = all_merged(guess.of(value) for guess, value in self.values[x] if value)
        if "?" in found:
            found = merged(found, self.filled(x, found)) or found
        if found == "none":
            found = merged(found, self.from_outside(x)) or found
        self.open.discard(x)
        head, inner = parts(found)
        return self.types.built("Optional", inner) if head == "Option" and "?" not in found else found

    def made_by(self, x):
        """The call that gives a field its value, when all that do are the same."""
        calls = {ast.unparse(value): value for _, value in self.values.get(x, []) if isinstance(value, ast.Call)}
        return next(iter(calls.values())) if len(calls) == 1 and all(isinstance(value, ast.Call) for _, value in self.values[x]) else None

    def filled(self, x, kind):
        """What the methods put into a list, dict or set that starts empty."""
        out = kind
        def put(more):
            nonlocal out
            out = merged(out, more) or out
        for this, method, guess in self.guesses:
            def leads(n):
                """The keys on the way from the field to `n`, or None when it doesn't start there."""
                keys = []
                while isinstance(n, ast.Subscript) and not isinstance(n.slice, ast.Slice):
                    keys.append(n.slice)
                    n = n.value
                return keys[::-1] if isinstance(n, ast.Attribute) and n.attr == x and isinstance(n.value, ast.Name) and n.value.id == this else None
            def around(keys, inner):
                """The kind of the field, when what is at `keys` has the kind `inner`."""
                if not inner:
                    return ""
                now, heads = out, []
                for _ in keys:
                    head, held = parts(now)
                    heads.append(head)
                    now = held[-1] if head in ("Vec", "Map") else "?"
                for head, key in zip(heads[::-1], keys[::-1]):
                    if head == "Map":
                        inner = guess.of(key) and whole("Map", [guess.of(key), inner])
                    elif head == "Vec":
                        inner = whole("Vec", [inner])
                    else:
                        return ""
                return inner
            for n in ast.walk(method):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and leads(n.func.value) is not None and n.args:
                    keys, name = leads(n.func.value), n.func.attr
                    if name in ("append", "appendleft", "add") or name == "insert" and len(n.args) == 2:
                        inner = guess.of(n.args[-1])
                        put(around(keys, inner and whole("Set" if name == "add" else "Vec", [inner])))
                    elif name in ("extend", "update"):
                        put(around(keys, guess.of(n.args[0])))
                    elif name == "setdefault" and len(n.args) == 2 and all(map(guess.of, n.args)):
                        put(around(keys, whole("Map", [guess.of(a) for a in n.args])))
                elif isinstance(n, ast.Call) and n.args and leads(n.args[0]) is not None and ast.unparse(n.func).split(".")[-1] == "heappush" and len(n.args) == 2:
                    put(around(leads(n.args[0]), guess.of(n.args[1]) and whole("Vec", [guess.of(n.args[1])])))
                elif isinstance(n, (ast.Assign, ast.AugAssign)):
                    for to in n.targets if isinstance(n, ast.Assign) else [n.target]:
                        if isinstance(to, ast.Subscript) and leads(to):
                            put(around(leads(to), guess.of(n.value)))
        return out

    def from_outside(self, x):
        """The class of what the module's code puts into a field that starts as None."""
        found = []
        for name, node in self.types.functions[self.module].items():
            guess = Guess(self.types, self.module, node, name)
            found += [guess.of(value) for to, value, _ in assigned(node.body) if isinstance(to, ast.Attribute) and to.attr == x and isinstance(value, (ast.Call, ast.Name))]
        for other, made in self.types.classes[self.module].items():
            for n in made.body:
                if isinstance(n, ast.FunctionDef) and other != self.name:
                    guess = Guess(self.types, self.module, n, function_name(other, n.name))
                    found += [guess.of(value) for to, value, _ in assigned(n.body) if isinstance(to, ast.Attribute) and to.attr == x and isinstance(value, (ast.Call, ast.Name))]
        kept = {k for k in found if k and k != "none" and "?" not in k}
        return kept.pop() if len(kept) == 1 else ""


class Renamed(ast.NodeTransformer):
    """`this`, or another name, for a method's first argument."""

    def __init__(self, name, to="this"):
        self.name, self.to = name, to

    def visit_Name(self, n):
        return ast.copy_location(ast.Name(self.to, n.ctx), n) if n.id == self.name else n


class Apart(ast.NodeTransformer):
    """A name for each field of `this`, inside an __init__."""

    def __init__(self, this):
        self.this = this

    def visit_Attribute(self, n):
        if isinstance(n.value, ast.Name) and n.value.id == self.this:
            return ast.copy_location(ast.Name("this_" + n.attr, n.ctx), n)
        return self.generic_visit(n)


class Gathers(ast.NodeTransformer):
    """Puts what a generator yields into a list, `out`, and gives that back."""

    def __init__(self, out):
        self.out, self.fine = out, True

    def visit_Expr(self, n):
        value = n.value
        if isinstance(value, ast.Yield) and value.value:
            return self.put(n, "append", value.value)
        if isinstance(value, ast.YieldFrom):
            over = value.value
            if isinstance(over, ast.BoolOp) and isinstance(over.op, ast.Or) and len(over.values) == 2 and ast.unparse(over.values[1]) in ("[]", "()") and is_path(over.values[0]):
                there = ast.Compare(copy.deepcopy(over.values[0]), [ast.IsNot()], [ast.Constant(None)])
                return ast.fix_missing_locations(ast.copy_location(ast.If(there, [self.put(n, "extend", self.all_of(over.values[0]))], []), n))
            return self.put(n, "extend", self.all_of(over))
        return self.generic_visit(n)

    def all_of(self, n):
        return ast.Call(ast.Name("list", ast.Load()), [n], [])

    def put(self, n, how, value):
        call = ast.Call(ast.Attribute(ast.Name(self.out, ast.Load()), how, ast.Load()), [self.visit(value)], [])
        return ast.fix_missing_locations(ast.copy_location(ast.Expr(call), n))

    def visit_Return(self, n):
        return ast.copy_location(ast.Return(ast.copy_location(ast.Name(self.out, ast.Load()), n)), n)

    def visit_Yield(self, n):
        self.fine = False  # what is sent to it
        return n

    visit_YieldFrom = visit_Lambda = visit_FunctionDef = visit_Yield


def settled(body, last, is_list):
    """Write `yield row` as `yield row[:]` where that is the same: nothing can change `row` afterwards, because it is the end, or because
    `row` is something else from there on. `last` says that nothing runs after these statements."""
    for i, n in enumerate(body):
        after = body[i + 1] if i + 1 < len(body) else None
        end = last and after is None or isinstance(after, ast.Return)
        value = n.value.value if isinstance(n, ast.Expr) and isinstance(n.value, ast.Yield) else None
        if isinstance(value, ast.Name) and is_list(value.id):
            # Those in between may only leave it as it is.
            after = next((x for x in body[i + 1:] if any(isinstance(y, ast.Name) and y.id == value.id for y in ast.walk(x))), None)
            fresh = isinstance(after, ast.Assign) and [ast.unparse(x) for x in after.targets] == [value.id] and not any(isinstance(x, ast.Name) and x.id == value.id for x in ast.walk(after.value))
            if end or fresh:
                n.value.value = ast.copy_location(ast.Subscript(value, ast.Slice(None, None, None), ast.Load()), value)
                ast.fix_missing_locations(n)
        elif isinstance(n, ast.If):
            settled(n.body, end, is_list)
            settled(n.orelse, end, is_list)
        elif isinstance(n, (ast.For, ast.While)):
            settled(n.body, False, is_list)


def yields(method):
    return any(isinstance(n, (ast.Yield, ast.YieldFrom)) for x in method.body for n in ast.walk(x))


# What gives an iterator, by the module that has it.
ITERATORS = {"": ("map", "filter", "zip", "iter", "enumerate", "reversed"),
             "itertools": ("accumulate", "chain", "combinations", "combinations_with_replacement", "compress", "count", "cycle", "dropwhile", "filterfalse", "groupby", "islice",
                           "pairwise", "permutations", "product", "repeat", "starmap", "takewhile", "zip_longest", "batched")}


def is_iterator(types, module, n):
    """Whether an expression always gives an iterator."""
    if isinstance(n, ast.GeneratorExp):
        return True
    if not isinstance(n, ast.Call):
        return False
    if isinstance(n.func, ast.Name) and n.func.id in ITERATORS[""] and n.func.id not in types.functions[module] and n.func.id not in types.homes[module]:
        return True
    return any(types.comes_from(module, n.func, ("itertools",), x) for x in ITERATORS["itertools"]) or ast.unparse(n.func) == "chain.from_iterable" or ast.unparse(n.func) == "itertools.chain.from_iterable"


def rows(types, module, text, inner=False):
    """An annotation with a list for each tuple of any length, and for each iterator inside something else, or None when it has none of those."""
    if not isinstance(text, ast.Subscript):
        return None
    items = text.slice.elts if isinstance(text.slice, ast.Tuple) else [text.slice]
    many = isinstance(text.slice, ast.Tuple) and len(items) == 2 and isinstance(items[1], ast.Constant) and items[1].value is ... \
        and (types.comes_from(module, text.value, ("typing",), "Tuple") or ast.unparse(text.value) == "tuple")
    lazy = inner and any(types.comes_from(module, text.value, ("typing", "collections.abc"), x) for x in ("Iterator", "Iterable"))
    made = [rows(types, module, x, True) for x in (items[:1] if many else items)]
    if not many and not lazy and not any(made):
        return None
    new = [y or x for x, y in zip(items, made)]
    return ast.copy_location(ast.Subscript(ast.Name("list", ast.Load()) if many or lazy else text.value, new[0] if len(new) == 1 else ast.Tuple(new, ast.Load()), ast.Load()), text)


def gather(types, module, node):
    """Make a function that yields, or that returns an iterator, one that gives a list of all of it. Whether it did."""
    if hasattr(node, "method") or getattr(node, "listed", False) or not isinstance(node, ast.FunctionDef) or node.decorator_list or node.args.vararg or node.args.kwarg or node.args.kwonlyargs:
        return False
    if "list" in types.functions[module] or "list" in types.homes[module] or any(isinstance(n, ast.arg) and n.arg == "list" for n in ast.walk(node)):
        return False
    text = rows(types, module, node.returns)
    if text:
        text.stub = getattr(node.returns, "stub", "")
        node.returns, node.rows = text, True
    key, text = f"{module}.{node.name}", node.returns
    learned, source = types.observed.get(key, {}).get("return"), "paint2blood types"
    if not learned:
        learned, source = types.shown(module, node.name).get("yields"), "its doctests"
    learned = types.kind(module, ast.Constant(learned)) if learned else ""
    plain = isinstance(text, ast.Subscript) and any(types.comes_from(module, text.value, ("typing", "collections.abc"), x) for x in ("Iterator", "Iterable", "Generator"))
    known = types.kind(module, text.slice.elts[0] if isinstance(text.slice, ast.Tuple) and not types.comes_from(module, text.value, ("typing", "collections.abc"), "Iterator") else text.slice) if plain else ""
    own, found = list(node.body), []
    while own:
        n = own.pop()
        if isinstance(n, (ast.Yield, ast.YieldFrom)):
            found = None
            break
        if isinstance(n, ast.Return):
            found.append(n)
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            own += ast.iter_child_nodes(n)
    if found is None:
        if not known and learned.startswith("Vec<"):
            node.returns = ast.Subscript(ast.Name("Iterator", ast.Load()), ast.Name("item", ast.Load()), ast.Load())
            node.returns.stub = source
            types.homes[module].setdefault("Iterator", ("typing", "Iterator"))
            node.returns.slice.kind_text = learned[4:-1]
        before = node.returns
        types.enter(module, node)
        node.listed = as_list(types, module, None, node)
        if not node.listed:
            node.returns = text
        elif before is None:
            node.returns.stub = "what it yields"
        return node.listed
    asked = plain and not types.comes_from(module, text.value, ("typing", "collections.abc"), "Iterable")
    if not found or any(n.value is None for n in found) or not (asked or (text is None or plain) and all(is_iterator(types, module, n.value) for n in found)):
        return False
    source = getattr(text, "stub", "") if known else source if learned else "what it returns"
    kind = whole("Vec", [known]) if known else learned
    if not kind:
        types.enter(module, node)
        guess = Guess(types, module, node, node.name)
        kinds = [guess.of(ast.Call(ast.Name("list", ast.Load()), [n.value], [])) for n in found]
        kind = all_merged(kinds) if all(kinds) else ""
        if not clear(kind):
            return False
    for n in found:
        n.value = ast.copy_location(ast.Call(ast.copy_location(ast.Name("list", ast.Load()), n), [n.value], []), n)
    node.returns = ast.Name("list", ast.Load())
    node.returns.kind_text, node.returns.stub, node.listed = kind, source, True
    return True


def as_list(types, module, cls, made):
    """A method that goes over something as one that gives a list of all of it, or False when it isn't that simple."""
    if yields(made):
        names = {n.id for n in ast.walk(made) if isinstance(n, ast.Name)}
        out = next(x for x in ("out", "gathered", "gathered_") if x not in names)
        if any(isinstance(n, ast.While) and isinstance(n.test, ast.Constant) for n in ast.walk(made)):
            return False  # perhaps without an end
        inner = ""
        text = made.returns
        if isinstance(text, ast.Subscript) and any(types.comes_from(module, text.value, ("typing", "collections.abc"), x) for x in ("Iterator", "Iterable", "Generator")):
            inner = types.kind(module, text.slice.elts[0] if isinstance(text.slice, ast.Tuple) else text.slice)
        if not inner:
            guess = Guess(types, module, made, made.name)
            inner = all_merged(guess.of(n.value) for n in ast.walk(made) if isinstance(n, ast.Yield) and n.value)
        own = Guess(types, module, made, made.name)
        settled(made.body, True, lambda x: own.name(x).startswith("Vec<"))
        gathers = Gathers(out)
        body = [gathers.visit(x) for x in made.body]
        if not gathers.fine or not clear(inner):
            return False
        kind = ast.Name("list", ast.Load())
        kind.kind_text = whole("Vec", [inner])
        first = ast.AnnAssign(ast.Name(out, ast.Store()), kind, ast.List([], ast.Load()), 1)
        made.body = [first, *body, ast.Return(ast.Name(out, ast.Load()))]
        for x in (first, made.body[-1]):
            ast.fix_missing_locations(ast.copy_location(x, made.body[1]))
        kind.stub = getattr(text, "stub", "")
        made.returns = kind
        return True
    # return iter(xs)
    if not hasattr(made, "method"):
        return False
    ends = [n for n in ast.walk(made) if isinstance(n, ast.Return)]
    if made.method != "__iter__" or not ends or not all(isinstance(n.value, ast.Call) and ast.unparse(n.value.func) == "iter" and len(n.value.args) == 1 for n in ends):
        return made.method != "__iter__"
    text = made.returns
    inner = types.kind(module, text.slice) if isinstance(text, ast.Subscript) else ""
    if not inner:
        guess = Guess(types, module, made, made.name)
        inner = all_merged(guess.item(guess.of(n.value.args[0])) for n in ends)
    if not clear(inner):
        return False
    for n in ends:
        n.value.func = ast.copy_location(ast.Name("list", ast.Load()), n.value.func)
    made.returns = ast.Name("list", ast.Load())
    made.returns.kind_text = whole("Vec", [inner])
    return True


def only_fields(n, this, order):
    """Whether a statement uses the object only for its fields."""
    held = {id(x.value) for x in ast.walk(n) if isinstance(x, ast.Attribute) and x.attr in order}
    return all(id(x) in held for x in ast.walk(n) if isinstance(x, ast.Name) and x.id == this)


def constructor(types, module, name, method):
    """An __init__ as a function that gives a new object, or None when it does more with that than set its fields."""
    fields = types.fields.get((module, name))
    if not fields or not fields.fine or any(isinstance(n, (ast.Lambda, ast.FunctionDef, ast.Return)) for x in method.body for n in ast.walk(x)):
        return None
    this, made = self_name(method), copy.deepcopy(method)
    # Its own methods are called when all fields are there: from then on there is an object.
    begins = next((i for i, x in enumerate(made.body) if not only_fields(x, this, fields.order)), len(made.body))
    if begins < len(made.body) and not set(fields.order) <= {to.attr for x in made.body[:begins] for to, _, _ in assigned([x]) if isinstance(to, ast.Attribute)}:
        return None
    rest = [Renamed(this).visit(x) for x in made.body[begins:]]
    if rest and any(isinstance(n, ast.Name) and n.id == "this" for x in method.body for n in ast.walk(x)):
        return None
    body = [Apart(this).visit(x) for x in made.body[:begins]]
    names = {n.id for x in body for n in ast.walk(x) if isinstance(n, ast.Name)} | {x.arg for x in ast.walk(method.args) if isinstance(x, ast.arg)}
    if this in {n.id for x in body for n in ast.walk(x) if isinstance(n, ast.Name)} or any("this_" + x in {n.id for y in method.body for n in ast.walk(y) if isinstance(n, ast.Name)} for x in fields.order):
        return None
    known, first = fields.known, set()
    for i, n in enumerate(body):
        to = n.targets[0] if isinstance(n, ast.Assign) and len(n.targets) == 1 else n.target if isinstance(n, ast.AnnAssign) else None
        if isinstance(to, ast.Name) and to.id.startswith("this_") and to.id not in first and n.value:
            kind = ast.copy_location(ast.Name("field", ast.Load()), n)
            kind.kind_text = known.get(to.id[5:], "") if known else ""
            body[i] = ast.copy_location(ast.AnnAssign(to, kind, n.value, 1), n)
            first.add(to.id)
    end = ast.Call(ast.Name(name, ast.Load()), [ast.Name("this_" + x, ast.Load()) for x in fields.order], [])
    end.raw = True
    if rest:
        kind = ast.Name("object", ast.Load())
        kind.kind_text = types.record(module, name)
        body += [ast.AnnAssign(ast.Name("this", ast.Store()), kind, end, 1), *rest]
        end = ast.Name("this", ast.Load())
    made.body = [ast.fix_missing_locations(ast.copy_location(x, method.body[-1]) if not hasattr(x, "lineno") else x) for x in (*body, ast.Return(end))]
    made.args.args = made.args.args[1:]
    made.returns = ast.Name(name, ast.Load())
    return made


def stateless(types, module, node):
    """Whether a class is only a place for its methods: it has no parent, sets no fields and isn't made in a way of its own."""
    return types.behaves(module, node) and not any(isinstance(n, (ast.Assign, ast.AnnAssign)) or isinstance(n, ast.FunctionDef) and is_abstract(n) for n in node.body) \
        and not any(isinstance(n, ast.FunctionDef) and (n.name.startswith("__") or any(isinstance(x, ast.Attribute) and isinstance(x.ctx, ast.Store) and getattr(x.value, "id", "") == self_name(n) for x in ast.walk(n))) for n in node.body)


def loose_methods(functions, node):
    """Put the methods of such a class with the functions, without the object, which is only there to call the others."""
    for n in node.body:
        if not isinstance(n, ast.FunctionDef) or [ast.unparse(d) for d in n.decorator_list] not in ([], ["staticmethod"]) or n.args.posonlyargs or f"{node.name}_{n.name}" in functions:
            continue
        made, this = copy.deepcopy(n), self_name(n)
        if this:
            called = {id(x.value) for x in ast.walk(n) if isinstance(x, ast.Attribute)}
            if any(isinstance(x, ast.Name) and x.id == this and id(x) not in called for x in ast.walk(n)):
                continue
            made.body = [Renamed(this, node.name).visit(x) for x in made.body]
            made.args.args = made.args.args[1:]
        made.first = min([n.lineno, *(d.lineno for d in n.decorator_list)])
        made.name, made.method, made.decorator_list, made.asked = f"{node.name}_{n.name}", n.name, [], False
        functions[made.name] = made


def add_methods(project, types, every=False):
    """Put the methods and properties of classes that have a kind with the functions, named Type_method and with `this` for
    the object, and have the functions call those. With `every`, also of those whose kind may be clear once more is known."""
    for module, _, functions, _, _, _, classes, _ in project:
        for name, node in classes.items():
            if stateless(types, module, node):
                loose_methods(functions, node)
                continue
            if not types.record(module, name) and not every:
                continue
            behaves = (module, name) in types.fields
            for n in list(node.body):
                static = isinstance(n, ast.FunctionDef) and is_static(n)
                if not isinstance(n, ast.FunctionDef) or n.name.startswith("__") and (n.name not in SPECIAL or n.name == "__init__" and not behaves) or not n.args.args and not static or n.args.posonlyargs or function_name(name, n.name) in functions \
                        or [ast.unparse(d) for d in n.decorator_list] not in ([], ["property"], ["staticmethod"]) or any(getattr(x, "id", getattr(x, "arg", "")) == "this" for x in ast.walk(n)):
                    continue
                lost = copy.copy(n)
                made = careful(module, function_name(name, n.name), lost, lambda: as_function(types, module, node, n, static))
                if not made and f"{module}.{function_name(name, n.name)}" in FAILED:
                    made, lost.name, lost.method, lost.decorator_list, lost.asked, lost.first = lost, function_name(name, n.name), n.name, [], False, n.lineno
                if made:
                    functions[made.name] = made
    leave_out(project, types)
    # What one yields may come from another.
    while any([careful(module, node.name, node, lambda: gather(types, module, node)) for module, _, functions, *_ in project for node in functions.values()]):
        types.results.clear()
    for module, imports, functions, _, _, _, _, homes in project:
        for name, node in functions.items():
            careful(module, name, node, lambda: (types.enter(module, node), Direct(types, module, node, name, imports, homes).run(node)))


def as_function(types, module, cls, n, static):
    """A method of a class as a function, or None when it can't be one."""
    if n.name == "__init__":
        made = constructor(types, module, cls.name, n)
        if not made:
            return None
    else:
        made = copy.deepcopy(n)
        if not static:
            made.body = [Renamed(n.args.args[0].arg).visit(x) for x in made.body]
            made.args.args[0] = ast.arg("this", ast.Name(cls.name, ast.Load()))
    made.first = min([n.lineno, *(d.lineno for d in n.decorator_list)])
    made.name, made.method, made.decorator_list = function_name(cls.name, n.name), n.name, []
    made.asked = any(ast.unparse(d) == "property" for d in n.decorator_list)
    made.type_params = [*getattr(cls, "type_params", []), *getattr(n, "type_params", [])]
    types.enter(module, made)
    return made if as_list(types, module, cls.name, made) else None


class Direct(ast.NodeTransformer):
    """Turns `x.push(1)` into `Stack_push(x, 1)`, also for properties, new objects, len(x), x[i], `y in x` and what a condition asks."""

    def __init__(self, types, module, node, name, imports, homes):
        self.types, self.module, self.guess = types, module, Guess(types, module, node, name)
        self.imports, self.homes, self.params = imports, homes, {x.arg for x in ast.walk(node.args) if isinstance(x, ast.arg)}

    def run(self, node):
        node.body = [self.visit(x) for x in node.body]

    def method(self, on, name):
        """The name of the function for a method of what `on` is, or None."""
        found = self.types.class_in(self.guess.of(on))
        return found and self.function(found, name)

    def function(self, found, name):
        module, made = found[0], function_name(found[1], name)
        if getattr(self.types.functions.get(module, {}).get(made), "method", None) != name:
            return None
        if module != self.module:
            self.homes[made], self.imports[made] = (module, made), module
        return made

    def size(self, n, name, on):
        """What len() makes of a __len__: it raises for a number below 0."""
        out = ast.fix_missing_locations(ast.copy_location(ast.Call(ast.Name("len", ast.Load()), [self.call(n, name, on)], []), n))
        out.sized = True
        return out

    def call(self, n, name, *args, named=()):
        return ast.fix_missing_locations(ast.copy_location(ast.Call(ast.copy_location(ast.Name(name, ast.Load()), n), list(args), list(named)), n))

    def over(self, n):
        """What a loop goes over: the list that an object's own __iter__ gives."""
        name = self.method(n, "__iter__")
        return self.call(n, name, self.visit(n)) if name else self.visit(n)

    def visit_For(self, n):
        n.iter, n.body, n.orelse = self.over(n.iter), [self.visit(x) for x in n.body], [self.visit(x) for x in n.orelse]
        return n

    def visit_Call(self, n):
        if getattr(n, "raw", False) or getattr(n, "sized", False):
            return n
        if isinstance(n.func, ast.Attribute):
            on = n.func.value
            made = self.types.find(self.module, on, self.types.classes)
            if isinstance(on, ast.Call) and not on.args and not on.keywords:
                made = self.types.find(self.module, on.func, self.types.classes)  # Solution().solve(x)
                made = made and stateless(self.types, made[0], self.types.classes[made[0]][made[1]]) and made
            name = self.function(made, n.func.attr) if made else self.method(n.func.value, n.func.attr)
            if name:
                node = self.types.functions[(made or self.types.class_in(self.guess.of(n.func.value)))[0]][name]
                args = [self.visit(x) for x in n.args]
                named = [ast.keyword(k.arg, self.visit(k.value)) for k in n.keywords]
                if made or len(node.args.args) == 0 or node.args.args[0].arg != "this":
                    return self.call(n, name, *args, named=named)
                if not node.asked:
                    return self.call(n, name, self.visit(n.func.value), *args, named=named)
        made = self.types.find(self.module, n.func, self.types.classes)
        name = made and self.function(made, "__init__")
        special = {"len": "__len__", "str": "__str__", "repr": "__repr__", "bool": "__bool__"}.get(getattr(n.func, "id", ""))
        if special == "__str__" and n.args and not self.method(n.args[0], "__str__"):
            special = "__repr__"
        if special and len(n.args) == 1 and not n.keywords and self.method(n.args[0], special):
            name = self.method(n.args[0], special)
            return self.size(n, name, self.visit(n.args[0])) if special == "__len__" else self.call(n, name, self.visit(n.args[0]))
        if getattr(n.func, "id", "") in OVER or isinstance(n.func, ast.Attribute) and n.func.attr in ("join", "extend"):
            n.args = [self.over(x) for x in n.args]
            n.func, n.keywords = self.visit(n.func), [ast.keyword(k.arg, self.visit(k.value)) for k in n.keywords]
            return n
        n = self.generic_visit(n)
        return self.call(n, name, *n.args, named=n.keywords) if name else n

    def visit_Attribute(self, n):
        name = self.method(n.value, n.attr) if isinstance(n.ctx, ast.Load) else None
        asked = name and self.types.functions[self.types.class_in(self.guess.of(n.value))[0]][name].asked
        return self.call(n, name, self.visit(n.value)) if asked else self.generic_visit(n)

    def visit_Subscript(self, n):
        name = self.method(n.value, "__getitem__") if isinstance(n.ctx, ast.Load) else None
        return self.call(n, name, self.visit(n.value), self.visit(n.slice)) if name else self.generic_visit(n)

    def visit_Compare(self, n):
        if len(n.ops) == 1:
            a, b, op = n.left, n.comparators[0], n.ops[0]
            if isinstance(op, (ast.In, ast.NotIn)) and self.method(b, "__contains__"):
                found = self.call(n, self.method(b, "__contains__"), self.visit(b), self.visit(a))
                return found if isinstance(op, ast.In) else ast.copy_location(ast.UnaryOp(ast.Not(), found), n)
            special = {ast.Eq: "__eq__", ast.Lt: "__lt__"}.get(type(op))
            if special and self.method(a, special) and self.guess.of(a) == self.guess.of(b):
                return self.call(n, self.method(a, special), self.visit(a), self.visit(b))
        return self.generic_visit(n)

    def asks(self, n):
        """A condition, where an object with a __bool__ or a __len__ says what it is."""
        if isinstance(n, ast.BoolOp):
            n.values = [self.asks(x) for x in n.values]
            return n
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            n.operand = self.asks(n.operand)
            return n
        kind = self.guess.of(n)
        found = self.types.class_in(kind)
        methods = {m.name for m in self.types.classes[found[0]][found[1]].body if isinstance(m, ast.FunctionDef)} if found else set()
        special = next((x for x in ("__bool__", "__len__") if x in methods), None)
        made = self.visit(n)
        if not special:
            return made
        name, perhaps = self.function(found, special), kind.startswith("Option<")
        if perhaps and not is_path(n) or not name:
            made.unclear = "whether an object with a method for that counts as true"
            return made
        called = self.size(n, name, made) if special == "__len__" else self.call(n, name, made)
        if special == "__len__":
            called = ast.Compare(called, [ast.NotEq()], [ast.Constant(0)])
        if perhaps:
            called = ast.BoolOp(ast.And(), [ast.Compare(copy.deepcopy(made), [ast.IsNot()], [ast.Constant(None)]), called])
        return ast.fix_missing_locations(ast.copy_location(called, n))

    def visit_comprehension(self, n):
        n.iter, n.ifs = self.over(n.iter), [self.asks(x) for x in n.ifs]
        return n

    def visit_If(self, n):
        n.test = self.asks(n.test)
        n.body, n.orelse = [self.visit(x) for x in n.body], [self.visit(x) for x in n.orelse]
        return n

    visit_While = visit_If

    def visit_FormattedValue(self, n):
        name = self.method(n.value, "__repr__" if n.conversion == 114 else "__str__") or self.method(n.value, "__repr__")
        if name and not n.format_spec:
            n.value, n.conversion = self.call(n, name, self.visit(n.value)), -1
            return n
        return self.generic_visit(n)

    def visit_IfExp(self, n):
        n.test, n.body, n.orelse = self.asks(n.test), self.visit(n.body), self.visit(n.orelse)
        return n

    def visit_Assert(self, n):
        n.test = self.asks(n.test)
        return n

    def visit_UnaryOp(self, n):
        return self.asks(n) if isinstance(n.op, ast.Not) else self.generic_visit(n)
