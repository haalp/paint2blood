"""Python adapter for paint2blood. See adapters/README.md for the protocol. Standard library only.

facts SRC [TYPES]   describe every top-level function under SRC, as JSON on stdout; TYPES is a file with observed types
trees SRC [TYPES]   the bodies of those functions as plain trees, for `draft`
prepare ROOT WORK   nothing to build for Python; reports the modules that can't be imported
run ROOT WORK       call the original functions: one JSON request per line in, one reply per line out
time ROOT WORK      call one function on all requests, over and over; print its best time per call
run and time with a third argument call through the module `wire` made in that directory, and so through Blood
root SRC            the directory that module names start from
homes ROOT          the file of each module named on stdin
wire                what to write to make the project call Blood, from a plan on stdin
proof ROOT          which of the functions named on stdin don't call Blood when the project is used
profile SRC SCRIPT ARG...   run a script, and print how long the functions under SRC took
observe SRC [SCRIPT ARG...]   run a script, or else the doctests under SRC, and print the types that functions without annotations were used with
"""
import ast, builtins, collections, contextlib, copy, dis, functools, importlib, importlib.util, inspect, itertools, json, math, os, pathlib, re, signal, string, sys, textwrap, time
import python_reach
from python_classes import Fields, Guess, add_methods, all_merged, clear, is_static, with_parent
from python_typed import add_stubs, examples, names_of, results
from python_given import FUNCTIONS, kind_of
from python_plain import simplify
from python_regex import Regexes, filled
from python_changes import FAILED, MUTATORS, Changes, careful, failure_of, defaults_of, direct, level, given_to, is_new, owner

SCALARS = {"int": "i64", "float": "f64", "str": "str", "bool": "bool"}
# A wired project calls Blood. Everything here is about the originals, so its marks do nothing in this process.
os.environ["PAINT2BLOOD"] = "off"
SKIP_DIRS = {"tests", "test", "venv", "node_modules", "build", "dist"}


# What may be inside a value whose annotation only says this much, by how it looks to `meet`.
BARE = {"list": ("list",), "dict": ("dict",), "tuple": ("tuple",), "set": ("set",), "MutableSequence": ("list",), "Sequence": ("list", "tuple", "str"),
        "Collection": ("list", "tuple", "str", "dict", "set"), "Iterable": ("list", "tuple", "str", "dict", "set")}
HEADS = {"list": "Vec", "dict": "Map", "tuple": "()", "set": "Set", "MutableSequence": "Vec", "Sequence": "Vec", "Collection": "Vec", "Iterable": "Vec"}
TYPING = ("typing", "typing_extensions")
# A protocol that asks for nothing else is one that int has.
COMPARING = {"__lt__", "__le__", "__gt__", "__ge__", "__eq__", "__ne__", "__hash__"}

COMPARABLE = ("SupportsDunderLT", "SupportsDunderGT", "SupportsDunderLE", "SupportsDunderGE", "SupportsAllComparisons", "SupportsRichComparison")

# What digits() gets with glibc's functions, on a processor with fused multiplications.
POWERS = "7b563025aca98ebd26cb6f73987f7a11b291cc975676fd4197e1d8a8e75ecd9f"
# The same for logarithms to 2 and 10.
LOGS = "aa0f0605b34c7ef7aca959ba142751dcdddd43700b3958320837358f8e6ad27a"


class Types:
    """The kinds of annotations, with the dicts, tuples, literals and record classes of a whole project,
    and where the names of its modules come from. `observed` has annotations for functions that lack them."""

    def __init__(self, project, observed=None):
        self.observed = observed or {}
        self.sources = []  # where the types of the function being described come from, when its source doesn't have them
        self.examples, self.results = {}, {}  # what docstrings show, and the kinds of what is returned
        self.homes = {module: homes for module, *_, homes in project}
        self.classes = {module: classes for module, *_, classes, _ in project}
        self.functions = {module: functions for module, _, functions, *_ in project}
        self.constants = {module: constants for module, _, _, _, constants, *_ in project}
        self.identity = set()  # records that are only equal to themselves, or say so in code of their own
        self.either = False  # whether a kind since `enter` had `int | float` in it
        self.variables = {}  # of the function being described: its own type variables, and why one can't be an int, or ""
        self.open = []  # the classes being described: one that contains itself has no kind
        self.fields = {}  # of the classes that `Fields` has looked at
        self.whole = {}  # and their kinds
        for module, classes in self.classes.items():
            for name in classes:
                with contextlib.suppress(Exception):
                    classes[name] = with_parent(self, module, classes[name])

    def home(self, module, name, among=None):
        """Where a class, or one of another table's things, is defined, following imports: (module, name), or None."""
        among = self.classes if among is None else among
        for _ in range(9):
            if name in among.get(module, {}):
                return module, name
            if name not in self.homes.get(module, {}) or name in self.homes[module].outside:
                return None
            module, name = self.homes[module][name]

    def module(self, module, node):
        """The module of the project that `node` names inside `module`, as in `shapes` or `kit.shapes`, or None."""
        text = ast.unparse(node) if isinstance(node, (ast.Name, ast.Attribute)) else ""
        if text in self.homes[module].outside:
            return None
        origin, name = self.homes[module].get(text, ("", ""))
        found = ".".join(filter(None, [origin, name]))
        return found if found in self.homes else None

    def find(self, module, node, among):
        """Where the thing that `node` names inside `module` is defined: `Point`, or `shapes.Point`."""
        if isinstance(node, ast.Name):
            return self.home(module, node.id, among)
        text = ast.unparse(node) if among is self.classes and isinstance(node, ast.Attribute) else ""
        if text.rpartition(".")[2] in self.classes.get(text.rpartition(".")[0], {}):
            return text.rpartition(".")[0], text.rpartition(".")[2]  # as `types` writes a class
        inside = isinstance(node, ast.Attribute) and self.module(module, node.value)
        return self.home(inside, node.attr, among) if inside else None

    def comes_from(self, module, node, origins, name):
        """Whether a node is `name` imported from one of the standard modules."""
        homes = self.homes[module]
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            return node.attr == name and homes.get(node.value.id, ("", "x")) in [(o, "") for o in origins]
        return isinstance(node, ast.Name) and homes.get(node.id) in [(o, name) for o in origins]

    def alias(self, module, node):
        """What a name for a type stands for, and the module that says so: `Matrix = list[list[int]]`, or a NewType. None for anything else."""
        found = self.find(module, node, self.constants)
        value = found and self.constants[found[0]][found[1]]
        if isinstance(value, ast.Call):
            value = value.args[1] if self.comes_from(found[0], value.func, TYPING, "NewType") and len(value.args) == 2 else None
        return (found[0], value) if value and not self.holds_itself(found) else None

    def holds_itself(self, start):
        """Whether an alias leads back to itself, as in `Tree = list["Tree"]`."""
        todo, seen = [start], set()
        while todo:
            module, name = todo.pop()
            value = self.constants[module][name]
            for n in ast.walk(value.args[-1] if isinstance(value, ast.Call) and value.args else value):  # not the name in a NewType
                n = written(n)
                found = self.find(module, n, self.constants)
                if found == start:
                    return True
                if found and found not in seen:
                    seen.add(found)
                    todo.append(found)
        return False

    def class_in(self, kind):
        """The class that a kind is an object of, perhaps or None, as (module, name), or None."""
        found = re.match(r"(?:Option<)?(?:Box<)?([\w.-]+)", kind or "")
        module, _, name = found[1].rpartition(".") if found else ("", "", "")
        return (module, name) if name in self.classes.get(module, {}) else None

    def field(self, kind, name):
        """The kind of a field of an object, or ""."""
        found = self.class_in(kind)
        if not found:
            return ""
        if found in self.fields:
            return self.fields[found].kind(name)
        node = self.classes[found[0]][found[1]]
        return next((self.place(*found, name, n.annotation) for n in plain_fields(node) or node.body if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == name), "")

    def kind(self, module, node):
        node = written(node)
        if hasattr(node, "kind_text"):
            return node.kind_text
        if self.find(module, node, self.classes):
            return self.record(*self.find(module, node, self.classes))
        if isinstance(node, ast.Subscript) and self.find(module, node.value, self.classes):
            return self.record(*self.find(module, node.value, self.classes))  # Stack[T], with an int for T
        if self.variable(module, node) == "":
            return "i64"
        if self.alias(module, node):
            return self.kind(*self.alias(module, node))
        if isinstance(node, ast.Name):
            return SCALARS.get(node.id, "")
        if self.is_either(module, node):
            self.either = True
            return "f64"
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr) and self.kind(module, node.left) == self.kind(module, node.right) != "":
            return self.kind(module, node.left)  # T | U
        if isinstance(node, ast.Subscript) and self.named(module, node.value, "Literal"):
            items = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            texts = [x.value for x in items if isinstance(x, ast.Constant) and type(x.value) is str]
            return "str{" + ", ".join(json.dumps(t) for t in texts) + "}" if len(texts) == len(items) else ""
        if isinstance(node, ast.Subscript) and self.comes_from(module, node.value, (*TYPING, "collections.abc"), "Callable"):
            given = node.slice.elts if isinstance(node.slice, ast.Tuple) and len(node.slice.elts) == 2 and isinstance(node.slice.elts[0], ast.List) else None
            back = given and written(given[1])
            # What can be anything only tells yes from no.
            result = "bool" if given and (isinstance(back, ast.Name) and back.id == "object" or self.anything(module, back)) else given and self.kind(module, back)
            return kind_of([self.kind(module, x) for x in given[0].elts], result) if given else ""
        name, items = self.container(module, node)
        return self.built(name, [self.kind(module, x) for x in items or []])

    def new_type(self, module, node):
        """Whether a name is a NewType, which gives back what it is called with."""
        found = self.find(module, node, self.constants)
        value = found and self.constants[found[0]][found[1]]
        return isinstance(value, ast.Call) and self.comes_from(found[0], value.func, TYPING, "NewType")

    def is_either(self, module, node):
        """`int | float`, or the same as a Union."""
        sides = [node.left, node.right] if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr) else \
            node.slice.elts if isinstance(node, ast.Subscript) and self.named(module, node.value, "Union") and isinstance(node.slice, ast.Tuple) else []
        return sorted(self.kind(module, x) for x in sides if not isinstance(x, ast.Constant)) == ["f64", "i64"] and len(sides) == 2

    def named(self, module, node, name):
        return isinstance(node, ast.Name) and node.id == name or self.comes_from(module, node, TYPING, name)

    def container(self, module, node):
        """An annotation such as `Dict[str, int]` or `X | None` as its plain name and what is inside, None when it doesn't
        say; ("", None) for any other."""
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            for one, other in ((node.left, node.right), (node.right, node.left)):
                if isinstance(other, ast.Constant) and other.value is None:
                    return "Optional", [one]
        inside = isinstance(node, ast.Subscript)
        base = node.value if inside else node
        items = (node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]) if inside else None
        if inside and self.named(module, base, "Optional"):
            return "Optional", items
        if inside and self.named(module, base, "Union") and len(items) == 2 and any(isinstance(x, ast.Constant) and x.value is None for x in items):
            return "Optional", [x for x in items if not isinstance(x, ast.Constant)]
        for name in BARE:
            if name[0].isupper():
                found = self.comes_from(module, base, (*TYPING, "collections.abc"), name)
            else:
                found = self.named(module, base, name) or self.named(module, base, name.capitalize())
            if found:
                return name, items
        return "", None

    def built(self, name, inner):
        """The kind of a container, from the kinds inside it."""
        if not inner or not all(inner):
            return ""
        if name == "Optional":
            return self.maybe(inner[0]) if len(inner) == 1 else ""
        head = HEADS.get(name)
        if head == "()":
            return f"({', '.join(inner)})" if len(inner) > 1 else ""
        # Keys and members have to be the same after a way there and back.
        if len(inner) != (2 if head == "Map" else 1) or head in ("Map", "Set") and inner[0] not in ("str", "i64"):
            return ""
        return f"{head}<{', '.join(inner)}>"

    def enter(self, module, node):
        """Know the type variables of a function, as in `def f[T: Comparable](xs: list[T])`, until the next one."""
        self.variables, self.either, self.sources = self.parameters(module, node), False, []

    def parameters(self, module, node):
        """The type variables that a function or class names itself, and why one can't be an int, or ""."""
        out = {}
        for x in getattr(node, "type_params", []):
            bound = getattr(x, "bound", None)
            single = type(x).__name__ == "TypeVar"
            limits = bound.elts if isinstance(bound, ast.Tuple) else []
            out[x.name] = self.stands(module, None if limits else bound, limits) if single else "it isn't a single type"
        return out

    def variable(self, module, node):
        """For a type variable, why it can't be an int, or "" when it can. None for anything else."""
        if isinstance(node, ast.Name) and node.id in self.variables:
            return self.variables[node.id]
        found = self.find(module, node, self.constants)
        value = found and self.constants[found[0]][found[1]]
        if isinstance(value, ast.Call) and self.comes_from(found[0], value.func, TYPING, "TypeVar"):
            bound = [k.value for k in value.keywords if k.arg == "bound"]
            return self.stands(found[0], bound[0] if bound else None, value.args[1:])

    def refused(self, module, node):
        """What is wrong with the type variables in a function's signature, or ""."""
        for kept in filter(None, map(written, [*(x.annotation for x in node.args.posonlyargs + node.args.args), node.returns])):
            for x in ast.walk(kept):
                why = self.variable(module, x) if isinstance(x, (ast.Name, ast.Attribute)) else ""
                if why:
                    return f"its type variable {ast.unparse(x)} can't be an int: {why}"
        return ""

    def stands(self, module, bound, limits):
        """Why a type variable with this bound, or limited to these types, can't be an int, or ""."""
        if limits:
            fits = any(isinstance(x, ast.Name) and x.id == "int" for x in map(written, limits))
            return "" if fits else f"it is one of {', '.join(ast.unparse(x) for x in limits)}"
        return "" if bound is None or self.above_int(module, bound) else f"its bound is {ast.unparse(written(bound))}"

    def above_int(self, module, node):
        """Whether an int is fine where this is asked for."""
        node = written(node)
        found = self.find(module, node, self.classes)
        if found:
            made = self.classes[found[0]][found[1]]
            asked = [getattr(n, "name", "?") for n in made.body if not isinstance(n, (ast.Pass, ast.Expr))]
            return len(made.bases) == 1 and self.comes_from(found[0], made.bases[0], TYPING, "Protocol") and set(asked) <= COMPARING
        if isinstance(node, ast.BinOp):
            return self.above_int(module, node.left) or self.above_int(module, node.right)
        return isinstance(node, ast.Name) and node.id in ("int", "float", "object") \
            or any(self.comes_from(module, node, (*TYPING, "collections.abc"), n) for n in ("Any", "Hashable")) \
            or any(self.comes_from(module, node, ("_typeshed",), n) for n in COMPARABLE)

    def anything(self, module, node):
        return self.comes_from(module, node, TYPING, "Any")

    def lacks(self, module, node):
        """Whether an annotation is missing, or leaves open what is inside: `list`, or `dict[str, Any]`."""
        node = written(node)
        if node is None or self.anything(module, node):
            return True
        if self.kind(module, node):
            return False
        if self.alias(module, node):
            return self.lacks(*self.alias(module, node))
        name, items = self.container(module, node)
        if not name or items is None:
            return bool(name)
        return all(self.kind(module, x) or self.lacks(module, x) for x in items)

    def filled(self, module, node, seen):
        """The kind of an annotation, with an observed one for what it leaves open; "" when that isn't allowed there."""
        node, seen = written(node), written(seen)
        known = self.kind(module, node)
        if known or seen is None:
            return known
        if self.alias(module, node):
            return self.filled(*self.alias(module, node), seen)
        if node is None or self.anything(module, node):
            return self.kind(module, seen)
        name, items = self.container(module, node)
        given, inner = self.container(module, seen)
        if name == "Optional":
            return self.maybe(self.filled(module, items[0], inner[0] if given == name else seen))
        if name and items is None:
            return self.kind(module, seen) if (given or getattr(seen, "id", "")) in BARE[name] else ""
        if not name or HEADS.get(given) != HEADS[name] or len(inner) != len(items):
            return ""
        return self.built(name, [self.filled(module, a, b) for a, b in zip(items, inner)])

    def place(self, module, function, name, node):
        """The kind of an argument, or of the result when `name` is "return": as annotated, and as observed for what that leaves out."""
        source, text = "paint2blood types", self.observed.get(f"{module}.{function}", {}).get(name)
        known = self.kind(module, node)
        if text is None and not known:
            source, text = "its doctests", self.shown(module, function).get(name)
        kind = known or self.filled(module, node, text and ast.Constant(text))
        if not kind and node is None and name == "return":
            source, kind = "what it returns", self.returned(module, function)
        if kind and getattr(node, "stub", ""):
            self.note(node.stub)
        if kind and not known:
            self.note(source)
        return kind

    def note(self, source):
        if source not in self.sources:
            self.sources.append(source)

    def shown(self, module, function):
        """The types in the examples of a function's docstring, by argument. All of them have to agree."""
        key, node = (module, function), self.functions[module].get(function)
        if key not in self.examples:
            self.examples[key] = found = {}
            for x, values in (examples(node, Odd) if node and not hasattr(node, "method") else {}).items():
                mixed = []
                with contextlib.suppress(Unclear):
                    text = meet(values, mixed)
                    if not mixed:
                        found[x] = text
        return self.examples[key]

    def returned(self, module, function):
        """The kind of everything that a function returns, when the source tells for all of it."""
        key, node = (module, function), self.functions[module].get(function)
        if key not in self.results:
            self.results[key] = ""  # while it is looked at, for one that calls itself
            values = results(node) if isinstance(node, ast.FunctionDef) else []
            if any(v is not None and not (isinstance(v, ast.Constant) and v.value is None) for v in values):
                before, noted = (self.variables, self.either), list(self.sources)
                self.enter(module, node)
                guess = Guess(self, module, node, function)
                kinds = ["none" if v is None else guess.of(v) for v in values]
                found = all_merged(kinds) if all(kinds) else ""
                (self.variables, self.either), self.sources = before, noted
                self.results[key] = found if clear(found) else ""
        return self.results[key]

    def maybe(self, inner):
        if linked(inner) or inner and self.open and ".".join(self.open[-1]) == inner:
            inner = f"Box<{inner}>"  # as Blood holds it
        return f"Option<{inner}>" if inner and not inner.startswith("Option<") else ""

    def record(self, module, name):
        """The same as record_of(), and "" when that fails."""
        before = list(self.open)
        try:
            return self.record_of(module, name)
        except Exception:
            self.open = before
            return ""

    def record_of(self, module, name):
        """The kind of a class by its fields, or "" when it is more than those: of a dataclass, NamedTuple or TypedDict, or of
        any other class without a parent that sets the same fields each time it is made."""
        node, key = self.classes[module][name], (module, name)
        if self.open and key == self.open[-1]:
            return f"{module}.{name}"  # inside itself
        if key in self.open or not re.fullmatch(r"[\w.-]+", module + name, re.ASCII):
            return ""
        makers = [d.func if isinstance(d, ast.Call) else d for d in node.decorator_list]
        options = [k.arg for d in node.decorator_list if isinstance(d, ast.Call) for k in d.keywords]
        data = len(makers) == 1 and self.comes_from(module, makers[0], ("dataclasses",), "dataclass") and not node.bases and "init" not in options
        based = not makers and len(node.bases) == 1 and any(
            self.comes_from(module, node.bases[0], ("typing", "typing_extensions"), n) for n in ("NamedTuple", "TypedDict"))
        methods = {n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        plain = not makers and not node.bases and not getattr(node, "type_params", []) and plain_fields(node)
        if plain and any(m.startswith(("__init_", "__new", "__set", "__get", "__del", "__bool", "__len")) and m != "__init__" for m in methods):
            plain = []
        if plain and stored(node) - {n.target.id for n in plain}:
            plain = []
        if self.behaves(module, node) and not plain:
            return self.stateful(module, name)
        if not (data or based or plain) or node.keywords or not plain and "__init__" in methods \
                or any(m.startswith(("__init_", "__new", "__post_init", "__seta", "__geta", "__get__", "__set__", "__del")) and m != "__init__" for m in methods):
            return ""
        if plain or "__eq__" in methods or "eq" in options:
            self.identity.add(f"{module}.{name}")
        fields = []
        before, self.variables = self.variables, self.parameters(module, node)
        self.open.append(key)
        for n in plain or node.body:
            if not isinstance(n, ast.AnnAssign):
                continue
            if isinstance(n.annotation, ast.Subscript) and self.comes_from(module, n.annotation.value, ("typing",), "ClassVar"):
                continue
            inner = self.place(module, name, n.target.id, n.annotation)
            if not inner or apart(inner, f"{module}.{name}") or n.target.id.startswith("__") or not n.target.id.isascii() \
                    or isinstance(n.value, ast.Call) and any(k.arg == "init" for k in n.value.keywords):
                fields = []
                break
            fields.append(f"{n.target.id}: {inner}")
        self.open.pop()
        self.variables = before
        if fields:
            return f"{module}.{name}{{{', '.join(fields)}}}"
        return self.stateful(module, name) if self.behaves(module, node) else ""

    def behaves(self, module, node):
        """Whether a class may be more than its fields: one without a decorator or a parent."""
        return not node.decorator_list and not node.keywords and all(self.is_generic(module, b) for b in node.bases)

    def is_generic(self, module, base):
        """Whether a parent says nothing but `Generic[T]`, `ABC` or `object`."""
        return isinstance(base, ast.Subscript) and self.comes_from(module, base.value, TYPING, "Generic") or isinstance(base, ast.Name) and base.id == "object" \
            or self.comes_from(module, base, ("abc",), "ABC")

    def stateful(self, module, name):
        """The kind of a class with behaviour: the fields that its __init__ sets, when all of them have a type."""
        key, fresh = (module, name), not self.open
        if fresh and key in self.whole:
            return self.whole[key]
        self.open.append(key)
        if key not in self.fields:
            self.fields[key] = Fields(self, module, name)
        self.identity.add(f"{module}.{name}")
        before, self.variables = self.variables, self.parameters(module, self.classes[module][name])
        found = self.fields[key].kinds()
        self.variables = before
        self.open.pop()
        fine = found and not any(apart(k, f"{module}.{name}") for k in found.values())
        out = f"{module}.{name}{{{', '.join(f'{x}: {k}' for x, k in found.items())}}}" if fine else ""
        if fresh:
            self.whole[key], self.fields[key].known = out, found
        return out


def linked(kind):
    """Whether a kind is a record that leads to more of its own, such as a tree's node."""
    return "Box<" in kind and re.match(r"[\w.-]+\{", kind) is not None


def apart(kind, name):
    """Whether a field of the record `name` holds that, or another such record, in any other way than `X | None`. Those have no kind."""
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|[<>(){},:]|[^<>(){},:"\s]+', kind)
    if "fn(" in kind:
        return True
    braces = i = 0
    while i < len(tokens):
        if tokens[i] == "Box":
            if braces:
                return True
            i, deep = i + 2, 1
            while deep:
                deep += {"<": 1, ">": -1}.get(tokens[i], 0)
                i += 1
            continue
        if tokens[i] == name and tokens[i + 1:i + 2] != ["{"]:
            return True
        braces += {"{": 1, "}": -1}.get(tokens[i], 0)
        i += 1
    return False


def stored(node):
    """The names of the fields that the methods of a class set."""
    return {n.attr for m in node.body if isinstance(m, ast.FunctionDef) and m.args.args for n in ast.walk(m)
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) and n.value.id == m.args.args[0].arg}


def plain_fields(node):
    """The fields of a class whose __init__ only keeps each argument, as `given`, and sets others to a constant; or []."""
    made = [n for n in node.body if isinstance(n, ast.FunctionDef) and n.name == "__init__"]
    if len(made) != 1 or made[0].decorator_list or any(isinstance(n, (ast.Assign, ast.AnnAssign)) for n in node.body):
        return []
    a, body = made[0].args, [n for n in made[0].body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    kept, fixed, names = {}, [], [x.arg for x in a.args[1:]]
    for n in body:
        to = n.target if isinstance(n, ast.AnnAssign) else n.targets[0] if isinstance(n, ast.Assign) and len(n.targets) == 1 else None
        if isinstance(n, ast.AnnAssign) and isinstance(n.value, ast.Constant) and isinstance(to, ast.Attribute) and ast.unparse(to.value) == a.args[0].arg:
            fixed.append(ast.AnnAssign(ast.Name(to.attr, ast.Store()), n.annotation, n.value, 1))
            fixed[-1].given = None
            continue
        if not isinstance(to, ast.Attribute) or ast.unparse(to.value) != a.args[0].arg or not isinstance(n.value, ast.Name) or n.value.id in kept \
                or to.attr != n.value.id and to.attr in names:
            return []
        kept[n.value.id] = to.attr
    if len({x.target.id for x in fixed} | set(kept.values())) != len(fixed) + len(kept) or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or set(kept) != set(names) \
            or not all(x.annotation for x in a.args[1:]):
        return []
    values = [None] * (len(a.args) - len(a.defaults)) + a.defaults
    out = [ast.AnnAssign(ast.Name(kept[x.arg], ast.Store()), x.annotation, value, 1) for x, value in list(zip(a.args, values))[1:]]
    for name, x in zip(names, out):
        x.given = name
    return out + fixed


class Known:
    """The kinds of the values in a function, taken apart, where the source tells: for finding the methods of records."""

    def __init__(self, module, node, types):
        self.module, self.types, self.open = module, types, set()
        self.args = {x.arg: types.place(module, node.name, x.arg, x.annotation) for x in node.args.posonlyargs + node.args.args}
        self.stores = {}
        for n in ast.walk(node):
            if isinstance(n, (ast.For, ast.comprehension)):
                self.put(n.target, ast.Subscript(n.iter, ast.Constant(0), ast.Load()))
            elif isinstance(n, ast.Assign):
                for to in n.targets:
                    self.put(to, n.value)
            elif isinstance(n, ast.AnnAssign):
                self.put(n.target, n.annotation, True)
            elif isinstance(n, (ast.NamedExpr, ast.AugAssign)):
                self.put(n.target, None)
            elif isinstance(n, ast.arg) and n not in node.args.args + node.args.posonlyargs:
                self.stores.setdefault(n.arg, []).append((n.annotation, True))

    def put(self, to, value, annotated=False):
        if isinstance(to, ast.Name):
            self.stores.setdefault(to.id, []).append((value, annotated))
        else:
            for x in ast.walk(to):
                if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                    self.stores.setdefault(x.id, []).append((None, False))

    def of(self, n):
        """The kind of an expression taken apart, or None."""
        if isinstance(n, ast.Name):
            if n.id in self.open:
                return None
            self.open.add(n.id)
            found = [shape(self.args[n.id])] if self.args.get(n.id) else [None] if n.id in self.args else []
            for value, annotated in self.stores.get(n.id, []):
                kind = self.types.kind(self.module, value) if annotated else ""
                found.append(shape(kind) if kind else None if annotated or value is None else self.of(value))
            self.open.discard(n.id)
            return found[0] if found and all(x == found[0] for x in found) else None
        if isinstance(n, ast.Attribute):
            on = self.of(n.value)
            on = on[1] if on and on[0] == "Option" else on
            return dict(on[2]).get(n.attr) if on and on[0] == "{}" else None
        if isinstance(n, ast.Subscript) and not isinstance(n.slice, ast.Slice):
            on = self.of(n.value)
            return on[1] if on and on[0] == "Vec" else on[2] if on and on[0] == "Map" else None
        if isinstance(n, ast.Call):
            made = self.types.find(self.module, n.func, self.types.classes)
            kind = self.types.record(*made) if made else ""
            called = self.types.find(self.module, n.func, self.types.functions) or self.method(n.func)
            if called:
                kind = self.types.place(*called, "return", self.types.functions[called[0]][called[1]].returns)
            return shape(kind) if kind else None
        return None

    def method(self, n):
        """The function of a record's method or property that `n` names, as (module, name), or None."""
        on = self.of(n.value) if isinstance(n, ast.Attribute) else None
        if not on or on[0] != "{}":
            return None
        module, _, name = on[1].rpartition(".")
        found = module, f"{name}_{n.attr}"
        return found if hasattr(self.types.functions.get(module, {}).get(found[1]), "method") else None


def written(node):
    """An annotation, also when it is written as a string. None for one that can't be read."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            return written(ast.parse(node.value, mode="eval").body)
        except SyntaxError:
            return None
    return node


def shape(text):
    """A kind taken apart: its name, then what is inside it. A record's fields are pairs, a choice is a str."""
    text = re.sub(r"(fn\([^)]*\) -> \w+)\{[^}]*\}", r'"\1"', text)  # one word for the kind of a function
    tokens, open_now = re.findall(r'"(?:[^"\\]|\\.)*"|[<>(){},:]|[^<>(){},:"\s]+', text), []
    def group(end):
        out = []
        while tokens[0] != end:
            out.append(one())
            if tokens[0] == ",":
                tokens.pop(0)
        tokens.pop(0)
        return out
    def one():
        name = tokens.pop(0)
        if name == "(":
            return ["()", *group(")")]
        if tokens and tokens[0] == "<":
            tokens.pop(0)
            inner = group(">")
            return inner[0] if name == "Box" else [name, *inner]
        if tokens and tokens[0] == "{":
            tokens.pop(0)
            if name == "str":
                while tokens.pop(0) != "}":
                    pass
                return [name]
            fields = []
            whole = ["{}", name, fields]
            open_now.append(whole)
            while tokens[0] != "}":
                field = tokens.pop(0)
                tokens.pop(0)
                fields.append((field, one()))
                if tokens[0] == ",":
                    tokens.pop(0)
            tokens.pop(0)
            open_now.pop()
            # A record that leads to itself is the same one everywhere, so that two of them can be compared.
            return CIRCLES.setdefault((name, repr(fields)), whole) if any(x is whole for x in fields_of(fields)) else whole
        return next((x for x in open_now if x[1] == name), [name])
    return one()


CIRCLES = {}


def fields_of(fields):
    """Everything in the fields of a record taken apart, without going into another one."""
    todo, out = [k for _, k in fields], []
    while todo:
        k = todo.pop()
        out.append(k)
        if k[0] != "{}":
            todo.extend(x for x in k[1:] if isinstance(x, list))
    return out


PACKAGE = ""


def class_of(name):
    module, _, own = name.rpartition(".")
    return getattr(bring(module), own)


def is_typed_dict(made):
    return isinstance(made, type) and issubclass(made, dict)


QUEUES = {}


def held_as(made, name, value):
    """A list or dict as the deque, Counter or defaultdict that a class keeps in this field."""
    if made not in QUEUES:
        sources = [ast.parse(textwrap.dedent(inspect.getsource(x))) for x in made.__mro__[::-1] if x.__module__ == made.__module__]
        QUEUES[made] = {to.attr: n.value for source in sources for n in ast.walk(source) if isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, ast.Call)
                        for to in (n.targets if isinstance(n, ast.Assign) else [n.target]) if isinstance(to, ast.Attribute)}
    call = QUEUES[made].get(name)
    kind = ast.unparse(call.func).split(".")[-1] if call else ""
    if kind == "deque" and isinstance(value, list):
        return collections.deque(value)
    if kind == "Counter" and isinstance(value, dict):
        return collections.Counter(value)
    if kind == "defaultdict" and isinstance(value, dict) and call.args:
        return collections.defaultdict(eval(ast.unparse(call.args[0]), sys.modules[made.__module__].__dict__), value)
    return value


def build(k, v):
    """The Python value for a decoded one: maps come as pairs, tuples as lists, records as objects."""
    if k[0] == "Vec":
        return [build(k[1], x) for x in v]
    if k[0] == "Set":
        return {build(k[1], x) for x in v}
    if k[0] == "Option":
        return None if v is None else build(k[1], v)
    if k[0] == "Map":
        return {build(k[1], a): build(k[2], b) for a, b in v}
    if k[0] == "()":
        return tuple(build(p, x) for p, x in zip(k[1:], v))
    if k[0] == "{}":
        made, fields = class_of(k[1]), {name: build(p, v[name]) for name, p in k[2]}
        if is_typed_dict(made):
            return fields
        if inspect.isfunction(made.__init__) and not hasattr(made, "__dataclass_fields__"):
            new = object.__new__(made)
            for name, x in fields.items():
                setattr(new, name, held_as(made, name, x))
            return new
        return made(**fields)
    return FUNCTIONS[k[0][1:-1]][v] if k[0].startswith('"fn(') else v


def flat(k, v):
    """The reverse of `build`. Raises ValueError for a value that isn't of its kind."""
    if k[0] == "Option":
        return None if v is None else flat(k[1], v)
    if k[0].startswith('"fn('):
        return FUNCTIONS[k[0][1:-1]][getattr(v, "given", None)] and v.given
    if k[0] == "Vec" and isinstance(v, (list, tuple, collections.deque)):
        return [flat(k[1], x) for x in v]
    if k[0] == "Set" and isinstance(v, (set, frozenset)):
        return sorted((flat(k[1], x) for x in v), key=json.dumps)
    if k[0] == "Map" and isinstance(v, dict):
        return [[flat(k[1], a), flat(k[2], b)] for a, b in v.items()]
    if k[0] == "()" and isinstance(v, tuple) and len(v) == len(k) - 1:
        return [flat(p, x) for p, x in zip(k[1:], v)]
    if k[0] == "{}":
        made, names = class_of(k[1]), [name for name, _ in k[2]]
        if is_typed_dict(made):
            if type(v) is dict and set(v) == set(names):
                return {name: flat(p, v[name]) for name, p in k[2]}
        elif type(v) is made and set(getattr(v, "__dict__", names)) == set(names):
            return {name: flat(p, getattr(v, name)) for name, p in k[2]}
    if k[0] in ("Vec", "Set", "Map", "()", "{}") or isinstance(v, (list, tuple, dict, set, frozenset)):
        raise ValueError(v)
    return v


def path(text):
    """`x` or `x.y` as an expression."""
    return ast.parse(text, mode="eval").body


def root_name(n):
    """The name at the start of x[0].y[1], or None."""
    while isinstance(n, (ast.Subscript, ast.Attribute)):
        n = n.value
    return n.id if isinstance(n, ast.Name) else None


def uses(node, params, imports, variables, functions, module, types, changes):
    """What the body touches outside itself, in reading order. Arguments that are given back changed aren't noted."""
    stored = {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    inner = {name for n in ast.walk(node) if n is not node for name in ([n.arg] if isinstance(n, ast.arg) else [n.name] if isinstance(n, ast.FunctionDef) else [])}
    local, out, seen = set(params) | stored | inner, [], set()
    def note(what, name="", origin=""):
        out.append({"what": what, "name": name, "origin": origin})
    def project(n):
        """Whether `n` names a function, a record or a constant of the project that is defined in another module."""
        found = types.find(module, n, types.functions)
        if found:
            note("function", found[1], found[0])
            return True
        record = types.find(module, n, types.classes)
        if record and types.record(*record):
            return True  # making a plain record touches nothing
        if types.find(module, n, types.constants):
            note("constant", ast.unparse(n))
            return True
    def outside(n):
        return owner(n) in variables and owner(n) not in local
    key = f"{module}.{node.name}"
    for x in params:
        if x in changes.found[key] and x not in changes.names[key]:
            note("mutates", x)
    known = Known(module, node, types)
    # Annotations do nothing when the function is called.
    for n in ast.walk(node):
        for kept in (getattr(n, "annotation", None), getattr(n, "returns", None), *getattr(n, "type_params", [])):
            seen |= {id(x) for x in ast.walk(kept)} if kept else set()
    for n in ast.walk(node):
        if getattr(n, "place", False):
            seen.add(id(n.func))
        if id(n) in seen:
            continue
        if isinstance(n, ast.Global):
            note("outer")
        elif isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await)):
            note("generator")
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            note("import")
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS and outside(n.func.value) \
                or isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)) and outside(n):
            note("outer")
        elif isinstance(n, ast.Attribute) and types.comes_from(module, n, ("sys",), "maxsize") and owner(n) not in local:
            seen |= {id(x) for x in ast.walk(n)}
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and known.method(n):
            note("function", *reversed(known.method(n)))
        elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and owner(n) not in local and project(n):
            seen |= {id(x) for x in ast.walk(n)}
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in local and types.new_type(module, n):
            pass
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in local:
            if n.id in functions:
                note("function", n.id)
            elif n.id in imports:
                if not project(n):
                    note("module", n.id, imports[n.id])
            elif n.id in variables:
                note("constant" if n.id.isupper() or n.id in types.constants[module] else "variable", n.id)
            elif hasattr(builtins, n.id):
                note("builtin", n.id)
    return out


class Untranslatable(Exception):
    pass


BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
          ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^", ast.LShift: "<<", ast.RShift: ">>"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=",
           ast.In: "in", ast.NotIn: "not in", ast.Is: "is", ast.IsNot: "is not"}


# The functions of heapq, with how many arguments a draft knows them.
HEAPS = {("heappush", 2), ("heappop", 1), ("heapify", 1), ("heapreplace", 2), ("heappushpop", 2)}

# Functions that see only what is in a tuple.
PASSING = {"len", "sum", "min", "max", "sorted", "list", "set", "enumerate", "reversed", "any", "all"}


def is_tuple_of(n):
    """Whether this is `tuple(xs)`."""
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tuple" and len(n.args) == 1 and not n.keywords


UNKNOWN = {ast.FunctionDef: "a function inside it", ast.Dict: "a dict", ast.DictComp: "a dict", ast.SetComp: "a set", ast.Try: "try",
           ast.Lambda: "a lambda", ast.NamedExpr: ":=", ast.Delete: "del", ast.With: "with", ast.Match: "match"}


def tree(kind_, value="", *parts):
    return {"k": kind_, "v": value, "a": list(parts)}


def replaced(n, old, new):
    """An expression with one part of it replaced."""
    class Put(ast.NodeTransformer):
        def visit(self, x):
            return new if x is old else self.generic_visit(x)
    return Put().visit(n)


class Trees:
    """Turns one function's body into the trees described in adapters/README.md."""

    def __init__(self, module, names, functions, constants, classes, node, types, changes):
        self.module, self.names, self.functions, self.constants, self.classes, self.types = module, names, functions, constants, classes, types
        self.local = {x.arg for x in ast.walk(node.args) if isinstance(x, ast.arg)} \
            | {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        self.known, self.node, self.guess = Known(module, node, types), node, Guess(types, module, node, node.name)
        self.changes, self.key = changes, f"{module}.{node.name}"
        self.frames = 0  # of Python's own around what is translated: a generator is a call too, and before 3.12 a comprehension
        self.whole = None  # the call that is all of a statement's value, so that it may change its arguments
        # Names that only go into an exception's message, which isn't compared.
        messages = {id(x) for n in ast.walk(node) if isinstance(n, ast.Raise) for x in ast.walk(n)}
        reads = [n for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)]
        self.messages = {n.id for n in reads if id(n) in messages} - {n.id for n in reads if id(n) not in messages}
        self.defaults = self.with_defaults(node)
        self.regexes = Regexes(self, tree)
        self.inner = self.inner_functions(node)
        self.counters = {t.id for n in ast.walk(node) if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and self.member(n.value.func, "collections") == "Counter"
                         for t in n.targets if isinstance(t, ast.Name)}

    def with_defaults(self, node):
        """Variables that are always a Counter or a defaultdict, and what a missing key gives in them."""
        found, other = {}, {x.arg for x in ast.walk(node.args) if isinstance(x, ast.arg)}
        for n in ast.walk(node):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, (ast.AnnAssign, ast.AugAssign, ast.For, ast.comprehension, ast.NamedExpr)) else []
            for t in targets:
                for x in ast.walk(t):
                    if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                        made = self.missing(getattr(n, "value", None)) if x is t and isinstance(n, (ast.Assign, ast.AnnAssign)) else None
                        found.setdefault(x.id, made)
                        if made is None or ast.dump(found[x.id] or made) != ast.dump(made):
                            other.add(x.id)
        return {name: value for name, value in found.items() if name not in other}

    def missing(self, value):
        """What a missing key gives in a new Counter or defaultdict, or None for anything else."""
        if not isinstance(value, ast.Call) or value.keywords:
            return None
        made = self.member(value.func, "collections")
        if made == "Counter" and len(value.args) < 2:
            return ast.Constant(0)
        kinds = {"int": ast.Constant(0), "float": ast.Constant(0.0), "str": ast.Constant(""), "list": ast.List([], ast.Load()), "dict": ast.Dict([], []),
                 "set": ast.Call(ast.Name("set", ast.Load()), [], [])}
        if made == "defaultdict" and len(value.args) == 1 and isinstance(value.args[0], ast.Lambda) and not self.can_raise(value.args[0].body) \
                and isinstance(getattr(value.args[0].body, "operand", value.args[0].body), ast.Constant):
            return value.args[0].body
        if made == "defaultdict" and len(value.args) == 1 and isinstance(value.args[0], ast.Name) and value.args[0].id not in {*self.local, *self.functions, *self.names}:
            return kinds.get(value.args[0].id)

    def default_of(self, n):
        """What a missing key gives in a variable or a field that is always a Counter or a defaultdict, or None."""
        if isinstance(n, ast.Name):
            return self.defaults.get(n.id)
        found = self.types.class_in(self.guess.of(n.value)) if isinstance(n, ast.Attribute) else None
        fields = self.types.fields.get(found)
        made = fields.made_by(n.attr) if fields and found[0] == self.module else None
        return made and self.missing(made)

    def counts(self, n):
        """Whether it is a Counter, which reading doesn't change."""
        if isinstance(n, ast.Name):
            return n.id in self.counters
        found = self.types.class_in(self.guess.of(n.value))
        return self.member(self.types.fields[found].made_by(n.attr).func, "collections") == "Counter"

    def lookup(self, n):
        """`d[k]` in a dict that gives something for a missing key. Reading one from a defaultdict would also add it."""
        value = self.default_of(n.value)
        return value and tree("method", "get", self.expr(n.value), self.expr(n.slice), self.expr(value))

    def inner_functions(self, node):
        """The functions defined inside this one, each with what it takes from outside itself."""
        found = {n.name: n for n in ast.walk(node) if isinstance(n, ast.FunctionDef) and n is not node}
        names = lambda n, kind: {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, kind)}
        bound, taken = {}, {}
        for name, n in found.items():
            outer = {x for y in ast.walk(n) if isinstance(y, ast.Nonlocal) for x in y.names}
            bound[name] = {x.arg for x in ast.walk(n) if isinstance(x, ast.arg)} | names(n, ast.Store) - outer
            taken[name] = names(n, ast.Load) | outer
        own = {x.arg for x in ast.walk(node.args) if isinstance(x, ast.arg)} | names(ast.Module([n for n in node.body if not isinstance(n, ast.FunctionDef)], []), ast.Store)
        captures = {name: (taken[name] - bound[name]) & own for name in found}
        for _ in found:  # what a function calls takes things too
            for name in found:
                for other in taken[name] & set(found):
                    captures[name] = captures[name] | captures[other]
        return {name: (n, sorted(captures[name])) for name, n in found.items()}

    def definition(self, n):
        """A function inside this one."""
        a, module = n.args, self.module
        cached = False
        for d in n.decorator_list:
            made = d.func if isinstance(d, ast.Call) else d
            sizes = [*d.args, *(k.value for k in d.keywords)] if isinstance(d, ast.Call) else []
            if self.member(made, "functools") not in ("cache", "lru_cache") or not all(isinstance(x, ast.Constant) for x in sizes):
                self.no(n)
            cached = True
        if a.vararg or a.kwarg or a.posonlyargs or a.kwonlyargs or any(isinstance(x, (ast.FunctionDef, ast.Yield, ast.YieldFrom)) for y in n.body for x in ast.walk(y)):
            self.no(n)
        gives = any(isinstance(x, ast.Return) and x.value and not (isinstance(x.value, ast.Constant) and x.value.value is None) for x in ast.walk(n))
        def kind(annotation):
            return self.types.kind(module, annotation) or ("?" if self.types.lacks(module, annotation) else "")
        returns = kind(n.returns) if gives else ""
        kinds = [kind(x.annotation) for x in a.args]
        if gives and not returns or not all(kinds):
            self.no(n, "a function inside it with types it doesn't know")
        before, self.local = self.local, self.local | {x.arg for x in ast.walk(n) if isinstance(x, ast.arg)}
        body = self.block(n.body)
        self.local = before
        return tree("def", n.name, body, tree("kind", returns), tree("cached" if cached else "plain"),
                    tree("captures", "", *(tree("name", x) for x in self.inner[n.name][1])),
                    tree("params", "", *(tree("param", x.arg, tree("kind", k)) for x, k in zip(a.args, kinds))))

    def member(self, n, module):
        """The name in a standard module that this refers to, or None."""
        if isinstance(n, ast.Name) and n.id not in self.local and n.id not in self.functions:
            home, name = self.names.get(n.id, ("", ""))
            return name if home == module else None
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id not in self.local \
                and self.names.get(n.value.id) == (module, ""):
            return n.attr

    def maths(self, n):
        return self.member(n, "math")

    def project(self, n, among):
        """Where the thing of the project that `n` names is defined: (module, name), or None."""
        return None if owner(n) in self.local or owner(n) in self.inner else self.types.find(self.module, n, among)

    def own_args(self, n, function):
        """The arguments of a call to a function of the project, in order, with its defaults filled in."""
        a = function.args
        names = [x.arg for x in a.posonlyargs + a.args]
        rest, only = getattr(function, "spread", ("", []))
        first = names[:len(names) - len(only) - bool(rest)]
        given = dict(zip(first, n.args))
        if a.vararg or a.kwarg or a.kwonlyargs or not rest and len(n.args) > len(first) or any(isinstance(x, ast.Starred) for x in (n.args[:len(first)] if rest else n.args)):
            self.no(n, "the arguments of a call to " + ast.unparse(n.func))
        if rest:
            given[rest] = ast.copy_location(ast.List(n.args[len(first):], ast.Load()), n)
        for k in n.keywords:
            if k.arg not in names or k.arg in given:
                self.no(n, "the arguments of a call to " + ast.unparse(n.func))
            given[k.arg] = k.value
        out = {name: self.expr(value) for name, value in given.items()}
        for name, value in defaults_of(function).items():
            if name not in out:
                try:
                    ast.literal_eval(value)
                except ValueError:
                    self.no(n, "a default argument of " + ast.unparse(n.func))
                out[name] = self.expr(value)
        if len(out) != len(names):
            self.no(n, "the arguments of a call to " + ast.unparse(n.func))
        return [out[name] for name in names]

    def own_call(self, n, key, function):
        """A call to a function of the project. What it changes has to be a name here, or a value made just for it."""
        args = self.own_args(n, function)
        _, handed = self.changes.handed(self.key, n) or ("", {})
        if not handed or all(is_new(x) for name, x in given_to(n, function).items() if name in handed) and set(handed) <= set(given_to(n, function)):
            return tree("own", key, *args)
        to = self.changes.handed(self.key, n)[0]
        # What gives nothing, or the argument again, is a statement of its own. The value of any other can be used anywhere.
        if n is not self.whole and (self.changes.silent[to] or self.changes.gives[to]) or None in handed.values() or len(set(handed.values())) < len(handed):
            self.no(n, f"a call to {ast.unparse(n.func)}, which changes its argument, in this place")
        names = [x.arg for x in function.args.posonlyargs + function.args.args]
        def fields(name):
            found = self.changes.fields_changed(to, name) if "{" in self.changes.kinds[to][name] else {"*"}
            return "" if "*" in found else " ".join(sorted(found))
        return tree("own", key, *(tree("handed", fields(name), x) if name in handed else x for name, x in zip(names, args)))

    def alone(self, n):
        """The value of a statement, as `expr` gives it. A call in it that changes an argument is all there is."""
        before, self.whole = self.whole, n
        out = self.expr(n)
        self.whole = before
        return out

    def given_back(self, n):
        """The name here of the argument that a call changes and gives back as its result, "" when it gives nothing, None for any other value."""
        to, handed = self.changes.handed(self.key, n) or ("", {})
        if not handed or None in handed.values():
            return None
        return handed.get(self.changes.gives[to], "" if self.changes.silent[to] else None)

    def constant(self, n):
        """The value of a constant of another module, or None. One that depends on that module's names isn't read."""
        found = self.project(n, self.types.constants)
        if not found or found[0] == self.module:
            return None
        value = self.types.constants[found[0]][found[1]]
        if any(isinstance(x, ast.Name) for x in ast.walk(value)):
            self.no(n, "the constant " + ast.unparse(n))
        return self.expr(value)

    def record(self, n, named):
        """A new record of the project with its fields in order, or None when the call makes something else."""
        found = self.project(n.func, self.types.classes)
        if not found or not self.types.record(*found):
            return None
        node = self.types.classes[found[0]][found[1]]
        if getattr(n, "raw", False):
            return tree("record", ".".join(found), *map(self.expr, n.args))
        if found in self.types.fields:
            self.no(n, f"making a {found[1]}, which does more than keep its arguments")
        fields = [x for x in plain_fields(node) or node.body if isinstance(x, ast.AnnAssign) and not (isinstance(x.annotation, ast.Subscript) and "ClassVar" in ast.unparse(x.annotation.value))]
        names = [getattr(x, "given", x.target.id) for x in fields]
        given = dict(zip(filter(None, names), n.args))
        if len(n.args) > len([x for x in names if x]) or any(isinstance(x, ast.Starred) for x in n.args) or any(k not in names or k in given for k in named):
            self.no(n, "the arguments of a call to " + ast.unparse(n.func))
        given.update(named)
        values = []
        for x in fields:
            value = given.get(getattr(x, "given", x.target.id))
            if value is None and (isinstance(x.value, ast.Constant) or isinstance(x.value, ast.UnaryOp) and isinstance(x.value.operand, ast.Constant)):
                value = x.value
            if value is None:
                self.no(n, "the arguments of a call to " + ast.unparse(n.func))
            values.append(self.expr(value))
        return tree("record", ".".join(found), *values)

    def by_key(self, n, known, named):
        """sorted(), max() or min() with a key that is a lambda or the dict's own get."""
        if known not in ("sorted", "max", "min") or "key" not in named or len(n.args) != 1 or not set(named) <= ({"key", "reverse"} if known == "sorted" else {"key", "default"}):
            return None
        if known != "sorted" and set(named) == {"key", "default"} and len(n.args) == 1:
            try:
                other = self.expr(named["default"])
                ast.literal_eval(re.sub(r"float\('-?inf'\)", "0", ast.unparse(named["default"])))
            except ValueError:
                return None
            made = self.by_key(n, known, {"key": named["key"]})
            return made and tree("if", "", tree("cmp", "!=", tree("call", "len", self.expr(n.args[0])), tree("int", "0")), made, other)
        back, key, over = named.get("reverse", ast.Constant(False)), named["key"], n.args[0]
        if isinstance(key, ast.Name) and self.guess.name(key.id).startswith("Option<fn("):
            without = {k: v for k, v in named.items() if k != "key"}
            plain = ast.copy_location(ast.Call(n.func, n.args, [ast.keyword(k, v) for k, v in without.items()]), n)
            sure = ast.copy_location(ast.Name(key.id, ast.Load()), n)
            sure.sure = True
            made = self.by_key(n, known, {**named, "key": sure}) if not getattr(key, "sure", False) else None
            if made:
                return tree("if", "", tree("cmp", "is", self.expr(key), tree("none")), self.expr(plain), made)
        if not isinstance(back, ast.Constant):
            return None
        if isinstance(key, ast.Lambda) and len(key.args.args) == 1 and not (key.args.posonlyargs or key.args.kwonlyargs or key.args.vararg or key.args.kwarg or key.args.defaults):
            name, value = key.args.args[0].arg, key.body
        elif isinstance(key, ast.Attribute) and key.attr == "get" and isinstance(key.value, ast.Name) and ast.unparse(over) == key.value.id:
            name, value = "key", ast.Subscript(key.value, ast.Name("key", ast.Load()), ast.Load())
        elif isinstance(key, ast.Name) and (known == "sorted" and key.id in ("len", "abs") and key.id not in {*self.local, *self.functions, *self.names}
                                            or "fn(" in self.guess.name(key.id) or key.id in self.inner or self.project(key, self.types.functions)):
            name, value = "each", ast.Call(key, [ast.Name("each", ast.Load())], [])
        elif isinstance(key, ast.Attribute) and (owner(key) in self.local or isinstance(key.value, ast.Constant) and isinstance(key.value.value, str)):
            name, value = "each", ast.Call(key, [ast.Name("each", ast.Load())], [])  # sorted(xs, key=order.find)
        elif isinstance(key, ast.Call) and self.member(key.func, "operator") in ("itemgetter", "attrgetter") and len(key.args) == 1 and isinstance(key.args[0], ast.Constant):
            of, by = ast.Name("each", ast.Load()), key.args[0]
            if self.member(key.func, "operator") == "attrgetter" and not str(by.value).isidentifier():
                return None
            name, value = "each", ast.Subscript(of, by, ast.Load()) if self.member(key.func, "operator") == "itemgetter" else ast.Attribute(of, by.value, ast.Load())
        else:
            return None
        if name in self.local:
            # The argument hides a variable of that name, which Blood would refuse.
            given, value = name, copy.deepcopy(value)
            while name in self.local:
                name += "_"
            for x in ast.walk(value):
                if isinstance(x, ast.Name) and x.id == given:
                    x.id = name
        self.local.add(name)
        self.frames += isinstance(key, ast.Lambda)
        if isinstance(over, ast.GeneratorExp):
            over = ast.ListComp(over.elt, over.generators)
        pairs = ast.ListComp(ast.Tuple([value, ast.Name(name, ast.Load())], ast.Load()), [ast.comprehension(ast.Name(name, ast.Store()), over, [], 0)])
        try:
            return tree("call", ("reversed" if back.value else known) + " by", self.expr(pairs))
        finally:
            self.local.discard(name)
            self.frames -= isinstance(key, ast.Lambda)

    def applied(self, f, over, keep=False):
        """map(f, over) as a generator, or filter(f, over) with `keep`; None when `f` isn't something that can be written out."""
        name = "each"
        if isinstance(f, ast.Lambda):
            if len(f.args.args) != 1 or f.args.defaults or f.args.vararg or f.args.kwarg or f.args.kwonlyargs or f.args.posonlyargs:
                return None
            name, body = f.args.args[0].arg, f.body
        elif keep and isinstance(f, ast.Constant) and f.value is None:
            body = ast.Name(name, ast.Load())
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "str" and "str" not in {*self.local, *self.functions, *self.names}:
            body = ast.Call(ast.Attribute(ast.Name(name, ast.Load()), f.attr, ast.Load()), [], [])
        elif isinstance(f, (ast.Name, ast.Attribute)):
            body = ast.Call(f, [ast.Name(name, ast.Load())], [])
            if keep and isinstance(f, ast.Name) and self.guess.name(f.id).startswith("Option<fn("):
                # filter(None, xs) keeps what counts as true.
                body = ast.IfExp(ast.Compare(ast.Name(f.id, ast.Load()), [ast.Is()], [ast.Constant(None)]), ast.Name(name, ast.Load()), body)
        else:
            return None
        return ast.GeneratorExp(ast.Name(name, ast.Load()) if keep else body, [ast.comprehension(ast.Name(name, ast.Store()), over, [body] if keep else [], 0)])

    def listed(self, n, named):
        """A call to itertools, heapq or bisect, map() or filter(), or zip(*rows), or None for any other."""
        known = n.func.id if isinstance(n.func, ast.Name) and n.func.id not in {*self.local, *self.functions, *self.names} else ""
        stars = [isinstance(x, ast.Starred) for x in n.args]
        if known == "zip" and stars == [True] and not named:
            return tree("call", "itertools.columns", self.expr(n.args[0].value))
        if known in ("map", "filter") and len(n.args) == 2 and not any(stars) and not named:
            made = self.applied(*n.args, known == "filter")
            return made and self.expr(made)
        home, name = next(((x, self.member(n.func, x)) for x in ("itertools", "heapq", "bisect") if self.member(n.func, x)), ("", None))
        if isinstance(n.func, ast.Attribute) and self.member(n.func.value, "itertools") == "chain" and n.func.attr == "from_iterable" and len(n.args) == 1:
            return tree("call", "itertools.joined", self.expr(n.args[0]))
        if not name:
            return None
        args = None if any(stars) or named else [self.expr(x) for x in n.args]
        if home == "heapq" and args and (name, len(args)) in HEAPS:
            return tree("method", name, *args)
        if home == "heapq" and args and name in ("nlargest", "nsmallest") and len(args) == 2:
            order = tree("call", "sorted", args[1])
            return tree("slice", "", order if name == "nsmallest" else tree("reversed", "", order), tree("none"), tree("call", "max", args[0], tree("int", "0")))
        if home == "bisect" and args and len(args) == 2:
            at = tree("call", "bisect_left" if name.endswith("_left") else "bisect_right", *args)
            return tree("method", "insert", args[0], at, args[1]) if name.startswith("insort") and isinstance(n.args[1], (ast.Name, ast.Constant)) else at if name.startswith("bisect") else None
        if home != "itertools":
            return None
        if name in ("product", "chain") and stars == [True] and not named:
            return tree("call", "itertools.joined" if name == "chain" else "itertools.product", self.expr(n.args[0].value))
        if any(stars):
            return None
        args = [self.expr(x) for x in n.args]
        if name == "product" and set(named) == {"repeat"} and len(args) == 1:
            return tree("call", "itertools.power", args[0], self.expr(named["repeat"]))
        if named or not args:
            return None
        if name in ("product", "chain"):
            return tree("call", "itertools.product" if name == "product" else "itertools.joined", tree("list", "", *(tree("call", "list", x) for x in args)))
        if name == "permutations" and len(args) == 1:
            return tree("call", "itertools.permutations", args[0], tree("call", "len", args[0]))
        if name == "repeat" and len(args) == 2:
            return tree("bin", "*", tree("list", "", args[0]), args[1])
        if (name, len(args)) in (("permutations", 2), ("combinations", 2), ("pairwise", 1), ("accumulate", 1)):
            return tree("call", "itertools." + name, *args)

    def format(self, n, value, spec):
        """A number or string with a simple format specification."""
        found = re.fullmatch(r"([<>^]?)(0?)(\d*)(,?)(?:\.(\d+))?([bdfoxXs]?)", spec)
        if not found:
            self.no(n, "the format " + spec)
        side, zero, width, comma, digits, how = found.groups()
        if digits and how != "f" or side and zero or comma and (zero or width or how in "boxXs" and how) or int(digits or 0) > 18:
            self.no(n, "the format " + spec)
        out = tree("shown", how + ("6" if how == "f" and digits is None else digits or ""), value)
        if comma:
            out = tree("call", "commas", out)
        return tree("wide", "0" if zero else side, out, tree("int", width)) if width else out

    def no(self, node, what=None):
        raise Untranslatable(what or UNKNOWN.get(type(node)) or f"{type(node).__name__} ({ast.unparse(node)[:40].splitlines()[0]})")

    def expr(self, n):
        if hasattr(n, "unclear"):
            self.no(n, n.unclear)
        if hasattr(n, "grouped"):
            return tree("call", "grouped", *map(self.expr, n.args))
        if hasattr(n, "longest"):
            return tree("call", "longest", *map(self.expr, n.args))
        if hasattr(n, "sumprod"):
            return tree("call", "sumprod", *map(self.expr, n.args))
        if hasattr(n, "strict"):
            return tree("call", "columns_strict", self.expr(n.args[0].value))
        if hasattr(n, "row_text"):
            return tree("call", "row_text", self.expr(ast.copy_location(ast.Call(ast.Name("list", ast.Load()), n.args, []), n)))
        if hasattr(n, "known"):
            return tree("call", "known", tree("name", n.known), tree("name", n.id))
        if hasattr(n, "sized"):
            return tree("call", "sized", self.expr(n.args[0]))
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
        if self.member(n, "sys") == "maxsize":
            return tree("int", str(sys.maxsize))
        if self.maths(n) == "inf":
            return tree("float", "inf")
        if self.member(n, "string") in ("ascii_letters", "ascii_lowercase", "ascii_uppercase", "digits", "hexdigits", "octdigits", "punctuation"):
            return tree("str", getattr(string, self.member(n, "string")))
        if isinstance(n, ast.Name):
            if n.id not in self.local and n.id in self.constants:
                try:
                    return self.expr(self.constants[n.id])
                except Untranslatable:
                    self.no(n, "the constant " + n.id)
            return self.constant(n) or tree("name", n.id)
        if isinstance(n, (ast.List, ast.Tuple)):
            if any(isinstance(x, ast.Starred) for x in n.elts):
                # [a, *b, c] is [a] + list(b) + [c].
                parts = [tree("call", "list", self.expr(x.value)) if isinstance(x, ast.Starred) else tree("list", "", self.expr(x)) for x in n.elts]
                out = parts[0]
                for x in parts[1:]:
                    out = tree("bin", "+", out, x)
                return out
            return tree("list", "tuple" if isinstance(n, ast.Tuple) else "", *map(self.expr, n.elts))
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) and isinstance(n.left, ast.Constant) and isinstance(n.left.value, str):
            made = filled(n, self.guess.of)
            return self.expr(made) if made else self.no(n, "a text with %")
        if isinstance(n, ast.BinOp) and type(n.op) in BINARY:
            return tree("bin", BINARY[type(n.op)], self.expr(n.left), self.expr(n.right))
        if isinstance(n, ast.UnaryOp):
            if isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant) and type(n.operand.value) in (int, float):
                return self.expr(ast.Constant(-n.operand.value))
            return tree({ast.USub: "neg", ast.Not: "not", ast.UAdd: "pos", ast.Invert: "flip"}[type(n.op)], "", self.expr(n.operand))
        if isinstance(n, ast.BoolOp):
            return tree("and" if isinstance(n.op, ast.And) else "or", "", *map(self.expr, n.values))
        if isinstance(n, ast.Compare):
            if isinstance(n.ops[-1], (ast.In, ast.NotIn)) and is_tuple_of(n.comparators[-1]) and "tuple" not in {*self.local, *self.functions, *self.names}:
                n = ast.copy_location(ast.Compare(n.left, n.ops, [*n.comparators[:-1], n.comparators[-1].args[0]]), n)
            sides = list(map(self.expr, [n.left, *n.comparators]))
            pairs = [tree("cmp", COMPARE[type(op)], sides[i], sides[i + 1]) for i, op in enumerate(n.ops)]
            return pairs[0] if len(pairs) == 1 else tree("and", "", *pairs)
        if isinstance(n, ast.IfExp):
            return tree("if", "", self.expr(n.test), self.expr(n.body), self.expr(n.orelse))
        if isinstance(n, ast.JoinedStr):
            parts = []
            for x in n.values:
                if isinstance(x, ast.FormattedValue):
                    spec = x.format_spec.values if x.format_spec else []
                    if x.conversion == -1 and len(spec) in (2, 3) and isinstance(spec[0], ast.Constant) and spec[0].value == "0" and isinstance(spec[1], ast.FormattedValue) \
                            and all(isinstance(v, ast.Constant) and v.value in ("b", "o", "x", "X", "d") for v in spec[2:]):
                        parts.append(tree("method", "zfill", tree("shown", "".join(v.value for v in spec[2:]), self.expr(x.value)), tree("call", "sized", self.expr(spec[1].value))))
                        continue
                    if x.conversion in (114, 115) and not spec:
                        parts.append(self.expr(ast.copy_location(ast.Call(ast.Name("repr" if x.conversion == 114 else "str", ast.Load()), [x.value], []), x)))
                        continue
                    if x.conversion != -1 or any(not isinstance(v, ast.Constant) for v in spec):
                        self.no(x, "a format specification")
                    parts.append(self.format(x, self.expr(x.value), "".join(v.value for v in spec)) if spec
                                 else tree("call", "str", self.expr(x.value)))
                else:
                    parts.append(self.expr(x))
            return tree("concat", "", *parts)
        if isinstance(n, ast.Subscript):
            if isinstance(n.value, ast.Name) and n.value.id in self.regexes.matches:
                return self.regexes.of_match(n, n.value, "__getitem__", [n.slice])
            if not isinstance(n.slice, ast.Slice):
                default = self.default_of(n.value)
                if default is not None:
                    if not self.counts(n.value):
                        return tree("method", "missing", self.expr(n.value), self.expr(n.slice), self.expr(default))
                    return self.lookup(n)
                return tree("index", "", self.expr(n.value), self.expr(n.slice))
            s, whole = n.slice, tree("none")
            step = 1 if s.step is None else s.step
            if isinstance(step, ast.UnaryOp) and isinstance(step.operand, ast.Constant) and step.operand.value == 1 \
                    and s.lower is None and s.upper is None:
                return tree("reversed", "", self.expr(n.value))
            by = [] if step == 1 or isinstance(step, ast.Constant) and step.value in (1, None) else [self.expr(step)]
            return tree("slice", "", self.expr(n.value), *(self.expr(x) if x else whole for x in (s.lower, s.upper)), *by)
        if isinstance(n, ast.SetComp):
            return tree("call", "set", self.expr(ast.ListComp(n.elt, n.generators)))
        if isinstance(n, ast.DictComp):
            return tree("call", "dict", self.expr(ast.ListComp(ast.Tuple([n.key, n.value], ast.Load()), n.generators)))
        if isinstance(n, ast.GeneratorExp):
            self.frames += 1
            made = tree("lazy", "", self.expr(ast.ListComp(n.elt, n.generators)))
            self.frames -= 1
            return made
        if isinstance(n, ast.Call) and self.frames and not getattr(n, "counted", False) and (isinstance(n.func, ast.Name) and n.func.id in self.inner or self.project(n.func, self.types.functions)):
            n.counted = True
            return tree("deeper", str(self.frames), self.expr(n))
        if isinstance(n, ast.ListComp):
            before, loops = self.local, []
            for g in n.generators:
                names = " ".join(self.name(x)["v"] for x in (g.target.elts if isinstance(g.target, ast.Tuple) else [g.target]))
                over = self.expr(g.iter)
                self.local = self.local | set(names.split())
                loops.append(tree("each", names, over, *map(self.expr, g.ifs)))
            item = self.expr(n.elt)
            self.local = before
            return tree("comps", "", item, *loops) if len(loops) > 1 else tree("comp", loops[0]["v"], item, *loops[0]["a"])
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "next" and "next" not in self.local and n.args and isinstance(n.args[0], ast.Call) \
                and ast.unparse(n.args[0].func) == "iter" and len(n.args[0].args) == 1 and not n.keywords:
            first = ast.GeneratorExp(ast.Name("each", ast.Load()), [ast.comprehension(ast.Name("each", ast.Store()), n.args[0].args[0], [], 0)])
            return self.expr(ast.copy_location(ast.Call(n.func, [first, *n.args[1:]], []), n))
        if isinstance(n, ast.Call):
            made = self.regexes.call(n)
            if made:
                return made
            if getattr(n, "place", False):
                return tree("call", "itertools.place", self.expr(n.args[0]))
            if isinstance(n.func, ast.Attribute) and n.func.attr == "format" and isinstance(n.func.value, ast.Constant) and isinstance(n.func.value.value, str):
                made = filled(n, self.guess.of)
                return self.expr(made) if made else self.no(n, "this use of format()")
            named = {k.arg: k.value for k in n.keywords}
            if owner(n.func) not in self.local and self.types.new_type(self.module, n.func) and len(n.args) == 1 and not named:
                return self.expr(n.args[0])
            if isinstance(n.func, ast.Name) and n.func.id in self.inner:
                return tree("inner", n.func.id, *self.own_args(n, self.inner[n.func.id][0]))
            if isinstance(n.func, ast.Attribute) and self.known.method(n.func):
                found = self.known.method(n.func)
                function = self.types.functions[found[0]][found[1]]
                if function.asked:
                    self.no(n, "calling what a property gives")
                return self.own_call(ast.Call(n.func, [n.func.value, *n.args], n.keywords), ".".join(found), function)
            own = self.project(n.func, self.types.functions)
            if own:
                return self.own_call(n, ".".join(own), self.types.functions[own[0]][own[1]])
            if isinstance(n.func, ast.Name) and n.func.id not in self.local:
                known = n.func.id if hasattr(builtins, n.func.id) and n.func.id not in self.names else ""
                if known in PASSING and n.args and is_tuple_of(n.args[0]) and "tuple" not in {*self.local, *self.functions, *self.names}:
                    n = ast.copy_location(ast.Call(n.func, [n.args[0].args[0], *n.args[1:]], n.keywords), n)
                if known == "zip" and [getattr(v, "value", None) for v in named.values()] == [False]:
                    named = {}  # strict=False is the default
                if known == "sorted" and set(named) == {"reverse"} and len(n.args) == 1 and isinstance(named["reverse"], ast.Constant):
                    made = tree("call", "sorted", self.expr(n.args[0]))
                    return tree("reversed", "", made) if named["reverse"].value else made
                if known in ("max", "min") and set(named) == {"default"} and len(n.args) == 1:
                    over = self.expr(n.args[0])
                    if not isinstance(named["default"], (ast.Constant, ast.Name)) and not isinstance(getattr(named["default"], "operand", None), ast.Constant):
                        self.no(n, "a default that is worked out")  # also when it isn't needed
                    return tree("if", "", tree("cmp", "!=", tree("call", "len", over), tree("int", "0")), tree("call", known, over), self.expr(named["default"]))
                by = self.by_key(n, known, named)
                if by:
                    return by
                made = self.record(n, named)
                if made:
                    return made
                if known in ("max", "min") and set(named) == {"key"} and len(n.args) == 1 and ast.unparse(named["key"]) == "len" \
                        and not {"len"} & (self.local | set(self.functions) | set(self.names)):
                    return tree("call", known + "_length", self.expr(n.args[0]))
                if known == "format" and len(n.args) == 2 and isinstance(n.args[1], ast.Constant) and n.args[1].value:
                    return self.format(n, self.expr(n.args[0]), str(n.args[1].value))
                if known == "format" and len(n.args) == 2 and isinstance(n.args[1], ast.JoinedStr):
                    return self.expr(ast.copy_location(ast.JoinedStr([ast.FormattedValue(n.args[0], -1, n.args[1])]), n))
                if known == "round" and set(named) == {"ndigits"} and len(n.args) == 1:
                    return self.expr(ast.copy_location(ast.Call(n.func, [n.args[0], named["ndigits"]], []), n))
                if known == "enumerate" and set(named) == {"start"} and len(n.args) == 1:
                    return tree("call", known, self.expr(n.args[0]), self.expr(named["start"]))
            made = self.listed(n, named)
            if made:
                return made
            if named:
                self.no(n, "keyword arguments of " + ast.unparse(n.func))
            if any(isinstance(x, ast.Starred) for x in n.args):
                self.no(n, "unpacking with *")
            made = self.record(n, {})
            if made:
                return made
            if isinstance(n.func, ast.Name) and n.func.id == "isinstance" and len(n.args) == 2:
                kinds = n.args[1].elts if isinstance(n.args[1], ast.Tuple) else [n.args[1]]
                if all(isinstance(x, ast.Name) and isinstance(getattr(builtins, x.id, None), type) for x in kinds):
                    return tree("isa", " ".join(x.id for x in kinds), self.expr(n.args[0]))
            if self.member(n.func, "collections") in ("Counter", "defaultdict") and len(n.args) < 2 and self.missing(n) and not (n.args and self.member(n.func, "collections") == "Counter"):
                return tree("call", "dict")
            args = [self.expr(x) for x in n.args]
            if isinstance(n.func, ast.Name) and n.func.id not in self.local and known == "float" and len(args) == 1 and args[0]["k"] == "str" \
                    and args[0]["v"].strip().lower().lstrip("+-") in ("inf", "infinity"):
                return tree("neg", "", tree("float", "inf")) if "-" in args[0]["v"] else tree("float", "inf")
            if self.maths(n.func):
                return tree("call", "math." + self.maths(n.func), *args)
            made = self.member(n.func, "collections")
            if made == "deque" and len(args) < 2:  # a list, as far as anything here can tell
                return tree("call", "list", *args)
            if made == "Counter" and len(args) == 1:
                return tree("call", "Counter", *args)
            if isinstance(n.func, ast.Name) and n.func.id not in self.local and known == "divmod" and len(args) == 2:
                return tree("list", "tuple", tree("bin", "//", *args), tree("bin", "%", *args))
            if isinstance(n.func, ast.Name) and n.func.id not in self.local and known:
                return tree("call", known, *args)
            if isinstance(n.func, ast.Attribute) and n.func.attr in ("startswith", "endswith") and len(args) == 1 and isinstance(n.args[0], ast.Tuple) and n.args[0].elts:
                each = [self.expr(ast.Call(n.func, [x], [])) for x in n.args[0].elts]
                return each[0] if len(each) == 1 else tree("or", "", *each)
            if ast.unparse(n.func) == "dict.fromkeys" and "dict" not in {*self.local, *self.functions, *self.names} and len(n.args) == 2 and isinstance(n.args[1], ast.Constant):
                return self.expr(ast.DictComp(ast.Name("each", ast.Load()), n.args[1], [ast.comprehension(ast.Name("each", ast.Store()), n.args[0], [], 0)]))
            if isinstance(n.func, ast.Attribute) and n.func.attr in ("bit_length", "bit_count") and not args and isinstance(n.func.value, (ast.Name, ast.Subscript, ast.Constant)):
                on = self.expr(n.func.value)
                shown = tree("call", "bin", tree("call", "abs", on))
                if n.func.attr == "bit_count":
                    return tree("method", "count", shown, tree("str", "1"))
                return tree("if", "", tree("cmp", "==", on, tree("int", "0")), tree("int", "0"), tree("bin", "-", tree("call", "len", shown), tree("int", "2")))
            if isinstance(n.func, ast.Attribute) and not (isinstance(n.func.value, ast.Name) and n.func.value.id not in self.local | set(self.constants)):
                on = self.expr(n.func.value)
                if n.func.attr == "popleft" and not args:
                    return tree("method", "pop", on, tree("int", "0"))
                if n.func.attr == "appendleft" and len(args) == 1:
                    return tree("method", "insert", on, tree("int", "0"), *args)
                return tree("method", n.func.attr, on, *args)
            if isinstance(n.func, ast.Name) and "fn(" in self.guess.name(n.func.id):
                return tree("given", n.func.id, *args)
            self.no(n, "a call to " + ast.unparse(n.func))
        if isinstance(n, ast.Attribute) and self.known.method(n):
            found = self.known.method(n)
            if not self.types.functions[found[0]][found[1]].asked:
                self.no(n, "a method that isn't called")
            return tree("own", ".".join(found), self.expr(n.value))
        if isinstance(n, ast.Attribute) and n.attr == "__name__":
            # x.__class__.__name__ and type(x).__name__, of an object of this project. A class below it has a kind of its own.
            of = n.value.value if isinstance(n.value, ast.Attribute) and n.value.attr == "__class__" else \
                n.value.args[0] if isinstance(n.value, ast.Call) and ast.unparse(n.value.func) == "type" and len(n.value.args) == 1 and "type" not in {*self.local, *self.functions, *self.names} else None
            kind = self.guess.of(of) if of is not None else ""
            made = self.types.class_in(kind) if kind and not kind.startswith("Option<") else None
            if made:
                return tree("str", made[1])
            if kind in ("i64", "f64", "str", "bool"):
                return tree("str", {"i64": "int", "f64": "float"}.get(kind, kind))
        if isinstance(n, ast.Attribute) and self.constant(n):
            return self.constant(n)
        if isinstance(n, ast.Attribute) and not (isinstance(n.value, ast.Name) and n.value.id not in self.local):
            return tree("field", n.attr, self.expr(n.value))
        if isinstance(n, ast.Dict) and all(n.keys):
            return tree("table", "", tree("list", "", *map(self.expr, n.keys)), tree("list", "", *map(self.expr, n.values)))
        if isinstance(n, ast.Set):
            return tree("set of", "", *map(self.expr, n.elts))
        self.no(n)

    def target(self, n):
        """A name, or a place in a list or a record that has one."""
        if isinstance(n, ast.Subscript) and not isinstance(n.slice, ast.Slice) and root_name(n):
            return tree("index", "", self.expr(n.value), self.expr(n.slice))
        if isinstance(n, ast.Attribute) and owner(n) in self.local:
            return tree("index", "", self.expr(n.value), tree("attr", n.attr))
        return self.name(n)

    def name(self, n):
        return tree("name", n.id) if isinstance(n, ast.Name) else self.no(n, "assignment to something other than a name")

    def unused(self, name):
        """The same name, or a longer one when the function has it already."""
        while name in self.local or name in self.inner:
            name += "_"
        self.local = self.local | {name}
        return name

    def named_first(self, n):
        """The `x := value` in a condition that is worked out before anything else in it, and always; or None."""
        while n is not None and not isinstance(n, ast.NamedExpr):
            n = n.left if isinstance(n, (ast.Compare, ast.BinOp)) else n.values[0] if isinstance(n, ast.BoolOp) else n.operand if isinstance(n, ast.UnaryOp) else None
        return n

    def block(self, body):
        return tree("block", "", *(x for x in map(self.stmt, body) if x))

    def stmt(self, n):
        if isinstance(n, ast.FunctionDef):
            return self.definition(n)
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in self.regexes.patterns:
            return None  # a compiled pattern is read where it is used
        if isinstance(n, ast.If) and self.named_first(n.test):
            found = self.named_first(n.test)
            to, name = ast.copy_location(ast.Name(found.target.id, ast.Store()), n), ast.copy_location(ast.Name(found.target.id, ast.Load()), n)
            seen = ast.copy_location(ast.If(replaced(n.test, found, name), n.body, n.orelse), n)
            return tree("block", "", self.stmt(ast.copy_location(ast.Assign([to], found.value), n)), self.stmt(seen))
        if isinstance(n, ast.Nonlocal):
            return None
        if isinstance(n, ast.Pass) or isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
            return None
        first = n.value.args[0] if isinstance(n, (ast.Return, ast.Assign)) and isinstance(n.value, ast.Call) and n.value.args else None
        if first and isinstance(n.value.func, ast.Name) and self.given_back(first):
            # f(g(xs)), where g changes xs and gives it back.
            call = ast.Call(n.value.func, [path(self.given_back(first)), *n.value.args[1:]], n.value.keywords)
            return tree("block", "", self.stmt(ast.Expr(first)), self.stmt(ast.Return(call) if isinstance(n, ast.Return) else ast.Assign(n.targets, call)))
        if isinstance(n, ast.Return):
            back = self.given_back(n.value)
            if back is not None:
                return tree("block", "", tree("do", "", self.alone(n.value)), tree("return", "", self.expr(path(back)) if back else tree("none")))
            if isinstance(n.value, ast.IfExp) and any(self.changes.handed(self.key, x) for x in ast.walk(n.value)):
                return tree("if", "", self.expr(n.value.test), *(tree("block", "", self.stmt(ast.Return(x))) for x in (n.value.body, n.value.orelse)))
            return tree("return", "", self.alone(n.value) if n.value else tree("none"))
        if isinstance(n, ast.Expr):
            c = n.value
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute):
                on = c.func.value
                # d[k].append(x) on a defaultdict makes the list first.
                default = self.default_of(on.value) if isinstance(on, ast.Subscript) and not c.keywords else None
                if default is not None:
                    made = tree("method", "setdefault", self.expr(on.value), self.expr(on.slice), self.expr(default))
                    return tree("do", "", tree("method", c.func.attr, made, *map(self.expr, c.args)))
                if c.func.attr == "sort" and c.keywords and not c.args and isinstance(on, ast.Name):
                    return tree("refill", "", self.expr(on), self.expr(ast.Call(ast.Name("sorted", ast.Load()), [on], c.keywords)))
            return tree("do", "", self.alone(c))
        if isinstance(n, ast.If):
            return tree("if", "", self.alone(n.test), self.block(n.body), self.block(n.orelse))
        if isinstance(n, (ast.While, ast.For)) and n.orelse:
            alone = type(n)(**{**dict(ast.iter_fields(n)), "orelse": []})
            return tree("else", "", self.stmt(alone), self.block(n.orelse))
        if isinstance(n, ast.While):
            test = ast.Constant(bool(n.test.value)) if isinstance(n.test, ast.Constant) else n.test
            return tree("while", "", self.expr(test), self.block(n.body))
        if isinstance(n, ast.For) and isinstance(n.iter, ast.GeneratorExp):
            made = self.within(n)
            if made:
                return self.stmt(made)
        if isinstance(n, ast.For) and isinstance(n.iter, ast.Call) and self.member(n.iter.func, "itertools") == "count" and len(n.iter.args) < 2 \
                and not n.iter.keywords and isinstance(n.target, ast.Name):
            # A loop without an end.
            next_one = ast.Name(self.unused(n.target.id + "_next"), ast.Store())
            steps = [ast.Assign([n.target], next_one), ast.AugAssign(next_one, ast.Add(), ast.Constant(1))]
            return tree("block", "", *map(self.stmt, [ast.Assign([next_one], *(n.iter.args or [ast.Constant(0)])), ast.While(ast.Constant(True), steps + n.body, [])]))
        if isinstance(n, ast.For):
            targets = n.target.elts if isinstance(n.target, ast.Tuple) else [n.target]
            return tree("for", "", self.expr(n.iter), self.block(n.body), *map(self.name, targets))
        if isinstance(n, ast.AnnAssign) and n.value:
            if self.given_back(n.value):
                return self.stmt(ast.Assign([n.target], n.value))
            return tree("set", self.types.kind(self.module, n.annotation), self.name(n.target), self.alone(n.value))
        if isinstance(n, ast.AnnAssign):
            return None  # only a type, no value
        if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and self.changes.handed(self.key, n.value) and self.changes.handed(self.key, n.value)[1]:
            more = ast.Name(self.unused(n.target.id + "_more"), ast.Store())
            return tree("block", "", *map(self.stmt, [ast.Assign([more], n.value), ast.AugAssign(n.target, n.op, more)]))
        if isinstance(n, ast.AugAssign) and type(n.op) in BINARY:
            to = self.target(n.target)
            if to["k"] == "index":
                was = self.lookup(n.target) or to
                return tree("put", "", *to["a"], tree("bin", BINARY[type(n.op)], was, self.expr(n.value)))
            return tree("change", BINARY[type(n.op)], to, self.expr(n.value))
        if isinstance(n, ast.Assign):
            calls = ["str" if getattr(x.func, "attr", "") == "join" else ast.unparse(x.func) for x in ast.walk(n.value) if isinstance(x, ast.Call)]
            if all(isinstance(x, ast.Name) and x.id in self.messages for x in n.targets) and not self.can_raise(n.value) and set(calls) <= {"type", "str", "repr", "len"}:
                return None
            to = n.targets[0]
            back = self.given_back(n.value)
            if back and len(n.targets) == 1:
                first = tree("do", "", self.alone(n.value))
                if isinstance(to, ast.Name) and to.id == back:
                    return first
                return tree("block", "", first, self.assign(to, path(back)))
            if isinstance(to, ast.Subscript) and isinstance(to.slice, ast.Slice) and isinstance(to.value, ast.Name) and len(n.targets) == 1 \
                    and not to.slice.step:
                return self.refill(to, tree("call", "list", self.expr(n.value)))
            if isinstance(to, ast.Subscript) and isinstance(to.slice, ast.Slice) and isinstance(to.value, (ast.Name, ast.Attribute)) and len(n.targets) == 1 and owner(to.value) in self.local:
                s, none = to.slice, tree("none")
                return tree("do", "", tree("method", "put part", self.expr(to.value), *(self.expr(x) if x else none for x in (s.lower, s.upper)), self.expr(s.step) if s.step else tree("int", "1"),
                                           tree("call", "list", self.expr(n.value))))
            sets = [self.assign(to, n.value)]
            for to in n.targets[1:]:
                # a = b = value: the others take the first one's value.
                sets.append(self.assign(to, n.targets[0] if isinstance(n.targets[0], ast.Name) else self.no(n)))
            return sets[0] if len(sets) == 1 else tree("block", "", *sets)
        if isinstance(n, ast.Try) and n.handlers and not n.orelse and not n.finalbody:
            catches = []
            for h in n.handlers:
                kinds = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type] if h.type else [ast.Name("Exception", ast.Load())]
                caught = [getattr(builtins, k.id, None) if isinstance(k, ast.Name) and k.id not in {*self.local, *self.functions, *self.names, *self.classes} else None for k in kinds]
                if not all(isinstance(k, type) and issubclass(k, BaseException) for k in caught) or h.name and any(isinstance(x, ast.Name) and x.id == h.name \
                        and x.id not in self.messages for y in h.body for x in ast.walk(y) if not isinstance(y, ast.Raise)):
                    self.no(n)
                known = {x.__name__ for x in vars(builtins).values() if isinstance(x, type) and issubclass(x, tuple(caught))}
                catches.append(tree("catch", "" if Exception in caught or BaseException in caught else " ".join(sorted(known)), self.block(h.body)))
            return tree("try", "", self.block(n.body), *catches)
        if isinstance(n, ast.Raise) and not n.exc:
            return tree("raise again")
        if isinstance(n, ast.Raise) and n.exc:
            made = n.exc.func if isinstance(n.exc, ast.Call) else n.exc
            name = ""
            if isinstance(made, ast.Name) and hasattr(builtins, made.id) and made.id not in self.local and made.id not in self.names:
                name = getattr(builtins, made.id).__name__
            if isinstance(made, ast.Name) and made.id in self.classes:
                name = made.id
            if name:
                first = self.can_raise(n.exc)
                return tree("block", "", *(tree("tried", "", x) for x in first), tree("raise", name)) if first else tree("raise", name)
        if isinstance(n, ast.Assert):
            return tree("if", "", tree("not", "", self.expr(n.test)), tree("block", "", tree("raise", "AssertionError")), tree("block"))
        if isinstance(n, ast.Delete) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Subscript) and isinstance(n.targets[0].slice, ast.Slice) \
                and isinstance(n.targets[0].value, ast.Name) and not n.targets[0].slice.step:
            return self.refill(n.targets[0], None)
        if isinstance(n, ast.Delete) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Subscript) and not isinstance(n.targets[0].slice, ast.Slice) \
                and root_name(n.targets[0]):
            return tree("do", "", tree("method", "pop", self.expr(n.targets[0].value), self.expr(n.targets[0].slice)))
        if isinstance(n, ast.Match) and isinstance(n.subject, ast.Name):
            out = tree("block")
            for c in reversed(n.cases):
                test = self.pattern(c.pattern, n.subject)
                if c.guard:
                    test = tree("and", "", test, self.expr(c.guard)) if test else self.expr(c.guard)
                out = tree("block", "", tree("if", "", test, self.block(c.body), out)) if test else self.block(c.body)
            return out["a"][0] if len(out["a"]) == 1 else out
        if isinstance(n, (ast.Break, ast.Continue)):
            return tree(type(n).__name__.lower())
        self.no(n)

    def refill(self, to, value):
        """`xs[a:b] = value`, or `del xs[a:b]`: the list becomes what is before a, the value, and what is after b, or after a when that is later."""
        xs, a, b, none = self.name(to.value), to.slice.lower, to.slice.upper, tree("none")
        before = tree("slice", "", xs, none, self.expr(a)) if a else None
        after = None
        if b:
            ends = [tree("call", "len", x) for x in (before, tree("slice", "", xs, none, self.expr(b))) if x]
            after = tree("slice", "", xs, ends[0] if len(ends) == 1 else tree("call", "max", *ends), none)
        parts = [x for x in (before, value, after) if x]
        if not parts:
            return tree("do", "", tree("method", "clear", xs))
        out = parts[0]
        for x in parts[1:]:
            out = tree("bin", "+", out, x)
        return tree("refill", "", xs, out)

    def within(self, n):
        """A loop over a generator as the generator's own loop, so that nothing is worked out before its turn, or None when it has
        several loops or a name that is used elsewhere."""
        own = {x.id for x in ast.walk(n.iter) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
        if len(n.iter.generators) != 1 or own & self.used_outside(n.iter):
            return None
        g = n.iter.generators[0]
        body = [ast.Assign([n.target], n.iter.elt), *n.body]
        self.local = self.local | own
        return ast.For(g.target, g.iter, [ast.If(ast.BoolOp(ast.And(), g.ifs) if len(g.ifs) > 1 else g.ifs[0], body, [])] if g.ifs else body, [])

    def used_outside(self, part):
        """The names of a function that are used anywhere but in one part of it."""
        inside = {id(x) for x in ast.walk(part)}
        return {x.id for x in ast.walk(self.node) if isinstance(x, ast.Name) and id(x) not in inside} | {x.arg for x in ast.walk(self.node) if isinstance(x, ast.arg)}

    def can_raise(self, n):
        """What is looked up or divided in an exception's message, which can fail before the exception is made. What can't be
        translated is left out."""
        out = []
        for x in ast.iter_child_nodes(n):
            if isinstance(x, ast.Subscript) and not isinstance(x.slice, ast.Slice) or isinstance(x, ast.BinOp) and isinstance(x.op, (ast.Div, ast.FloorDiv, ast.Mod)):
                try:
                    out.append(self.expr(x))
                except Untranslatable:
                    pass
            else:
                out += self.can_raise(x)
        return out

    def pattern(self, p, subject):
        """A pattern of plain values as a condition, or None when it takes anything."""
        if isinstance(p, ast.MatchAs) and p.pattern is None and p.name is None:
            return None
        if isinstance(p, ast.MatchValue):
            return tree("cmp", "==", self.expr(subject), self.expr(p.value))
        if isinstance(p, ast.MatchSingleton):
            return tree("cmp", "is", self.expr(subject), self.expr(ast.Constant(p.value)))
        if isinstance(p, ast.MatchOr):
            tests = [self.pattern(x, subject) for x in p.patterns]
            return tree("or", "", *tests) if all(tests) else None
        self.no(p, "match with this pattern")

    def starred(self, to, value):
        """`a, *rest = xs`: a check of the length, then each name by itself."""
        names, at = to.elts, [isinstance(x, ast.Starred) for x in to.elts].index(True)
        if not isinstance(value, ast.Name) or sum(isinstance(x, ast.Starred) for x in names) != 1 or any(isinstance(x, ast.Name) and x.id == value.id for y in names for x in ast.walk(y)):
            self.no(to, "a starred name in this assignment")
        xs, after = self.expr(value), len(names) - at - 1
        out = [tree("if", "", tree("cmp", "<", tree("call", "len", xs), tree("int", str(len(names) - 1))), tree("block", "", tree("raise", "ValueError")), tree("block"))]
        for i, x in enumerate(names):
            if i == at:
                rest = tree("slice", "", xs, tree("int", str(at)), tree("int", str(-after)) if after else tree("none"))
                out.append(tree("set", "", self.name(x.value), tree("call", "list", rest)))
            else:
                out.append(tree("set", "", self.name(x), tree("index", "", xs, tree("int", str(i if i < at else i - len(names))))))
        return tree("block", "", *out)

    def assign(self, to, value):
        if isinstance(to, (ast.Tuple, ast.List)):
            if any(isinstance(x, ast.Starred) for x in to.elts):
                return self.starred(to, value)
            targets = list(map(self.target, to.elts))
            if isinstance(value, (ast.Tuple, ast.List)) and len(targets) == len(value.elts):
                return tree("swap", "", *targets, *map(self.expr, value.elts))
            if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "divmod" and len(targets) == 2 \
                    and len(value.args) == 2 and not value.keywords and "divmod" not in {*self.local, *self.functions, *self.names}:
                a, b = map(self.expr, value.args)
                return tree("swap", "", *targets, tree("bin", "//", a, b), tree("bin", "%", a, b))
            return tree("unpack", "", self.alone(value), *targets)
        to = self.target(to)
        return tree("put", "", *to["a"], self.expr(value)) if to["k"] == "index" else tree("set", "", to, self.alone(value))


def trees(src, observed=None):
    project = list(modules(src, []))
    types = Types(project, observed and json.loads(pathlib.Path(observed).read_text(encoding="utf-8")))
    add_methods(project, types)
    changes = Changes(project, types, shape)
    for module, _, functions, _, constants, names, classes, _ in project:
        for name, node in functions.items():
            key, problem = f"{module}.{name}", ""
            try:
                types.enter(module, node)
                maker = Trees(module, names, functions, constants, classes, node, types, changes)
                made = {**maker.block(node.body), "v": " ".join(sorted(types.identity))}
                problem = FAILED.get(key, "") or ("statements or expressions that are nested too deeply" if deeper_than(made, DEEPEST) else "")
                text = json.dumps({"key": key, "problem": "", "body": made})
            except Untranslatable as error:
                problem = str(error)
            except Exception as error:
                problem = failure_of(error)
            print(json.dumps({"key": key, "problem": problem, "body": tree("block")}) if problem else text)


# Blood's std.Json reads 128 levels, and a tree has two for each of its own.
DEEPEST = 60


def deeper_than(made, most):
    """Whether a tree has more levels than that."""
    row = [made]
    for _ in range(most):
        row = [x for n in row for x in n["a"]]
        if not row:
            return False
    return True


def like_a_type(n):
    """Whether what a module gives a name may be a type."""
    if isinstance(n, ast.Call):
        return ast.unparse(n.func).split(".")[-1] in ("TypeVar", "NewType")
    return isinstance(n, (ast.Subscript, ast.Name, ast.Attribute)) or isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) \
        or isinstance(n, ast.Constant) and isinstance(n.value, str)


def steady_names(parsed):
    """The names that a module gives a written value once, and that nothing in it could change later."""
    stored, given, touched = [], {}, set()
    for n in ast.walk(parsed):
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            stored.append(n.id)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS:
            touched.add(owner(n.func.value))
        elif isinstance(n, (ast.Subscript, ast.Attribute)) and isinstance(n.ctx, (ast.Store, ast.Del)):
            touched.add(owner(n))
        elif isinstance(n, (ast.Global, ast.Nonlocal)):
            touched |= set(n.names)
    for n in parsed.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                ast.literal_eval(n.value)
                given[n.targets[0].id] = n.value
            except ValueError:
                pass
    return {x for x in given if stored.count(x) == 1 and x not in touched}


def modules(src, skipped, paths=None):
    """Each module under SRC: name, imports, functions, variables, constants with one simple value,
    and what each imported name is (its module, and its name there or ""), its classes by name, and the imported
    names again with relative imports resolved. `paths` gets the file of each module."""
    src = pathlib.Path(src).resolve()
    root = root_of(src)
    files = [src] if src.is_file() else sorted(
        p for p in src.rglob("*.py")
        if not any(d.startswith(".") or d in SKIP_DIRS for d in p.relative_to(root).parts[:-1])
        and not p.name.startswith("test_") and p.name not in ("setup.py", "conftest.py"))
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
            if text.startswith("# Generated by paint2blood."):
                continue
            parsed = ast.parse(text)
        except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError, MemoryError) as error:
            skipped.append(f"{path.name}: {error}")
            continue
        parts = path.relative_to(root).with_suffix("").parts
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts) or "__init__"
        if paths is not None:
            paths[module] = path
        imports, variables, functions, constants, names = {}, set(), {}, {}, names_of(parsed)
        steady = steady_names(parsed)
        for n in parsed.body:
            if isinstance(n, ast.Import):
                imports.update({(x.asname or x.name).split(".")[0]: x.name.split(".")[0] for x in n.names})
            elif isinstance(n, ast.ImportFrom):
                origin = "." * n.level + (n.module or "")
                imports.update({x.asname or x.name: origin.split(".")[0] or origin for x in n.names})
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                n.first = min([n.lineno, *(d.lineno for d in n.decorator_list)])  # where Python says it starts
                # The mark of `wire` isn't part of the original.
                n.decorator_list = [d for d in n.decorator_list if not (isinstance(d, ast.Call) and ast.unparse(d.func) == "_p2b.wired")]
                functions[n.name] = n
            elif type(n).__name__ == "TypeAlias" and not n.type_params:  # type X = ..., since Python 3.12
                constants[n.name.id] = n.value
                variables.add(n.name.id)
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                stored = {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
                target = n.targets[0] if isinstance(n, ast.Assign) else n.target
                # A, B = 1, 2 sets two constants.
                pairs = zip(target.elts, n.value.elts) if isinstance(target, ast.Tuple) and isinstance(n.value, ast.Tuple) \
                    and len(target.elts) == len(n.value.elts) == len(stored) and all(isinstance(x, ast.Name) for x in target.elts) else []
                values = {x.id: value for x, value in pairs} or ({x: n.value for x in stored} if len(stored) == 1 else {})
                for x in stored:
                    constants.pop(x, None)
                    if x not in variables and (x.isupper() or like_a_type(n.value) or x in steady) and not isinstance(n, ast.AugAssign) and values.get(x):
                        constants[x] = values[x]
                variables |= stored
        # A table that the module goes on to fill isn't what it was first set to.
        for n in direct([n for n in parsed.body if not isinstance(n, ast.ClassDef)]):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS or isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del)):
                constants.pop(owner(n.func.value if isinstance(n, ast.Call) else n), None)
        # Nor is one that a function changes: the module may call it while it is loaded.
        for f in [n for n in ast.walk(parsed) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            own = {n.id for n in ast.walk(f) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {n.arg for n in ast.walk(f) if isinstance(n, ast.arg)}
            for n in ast.walk(f):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS or isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    name = owner(n.func.value if isinstance(n, ast.Call) else n)
                    if name not in own:
                        constants.pop(name, None)
                elif isinstance(n, ast.Global):
                    for name in n.names:
                        constants.pop(name, None)
        package = module.split(".") if parts[-1] == "__init__" and len(parts) > 1 else list(parts[:-1])
        homes = homes_of(names, package, package_of(root)[1])
        # nothing_given = object()
        made = [n for n in parsed.body if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and ast.unparse(n.value) == "object()"]
        homes.loaded = parsed.body
        homes.marks = {n.targets[0].id for n in made if sum(isinstance(x, ast.Name) and x.id == n.targets[0].id and not isinstance(x.ctx, ast.Load) for x in ast.walk(parsed)) == 1}
        for n in functions.values():
            # A cache only makes a function faster.
            n.decorator_list = [d for d in n.decorator_list if not (isinstance(d, (ast.Name, ast.Attribute)) or isinstance(d, ast.Call) and all(isinstance(x, ast.Constant) for x in [*d.args, *(k.value for k in d.keywords)]))
                                or not caches(d.func if isinstance(d, ast.Call) else d, homes)]
        classes = {n.name: n for n in parsed.body if isinstance(n, ast.ClassDef)}
        if path.with_suffix(".pyi").is_file():
            try:
                add_stubs(path.with_suffix(".pyi"), lambda names: homes_of(names, package, package_of(root)[1]), functions, classes, constants, homes,
                          {*variables, *functions, *classes})
            except (SyntaxError, UnicodeDecodeError) as error:
                skipped.append(f"{path.with_suffix('.pyi').name}: {error}")
        for name, node in functions.items():
            careful(module, name, node, lambda: (level(node), simplify(node, homes, {*functions, *classes, *variables})))
        for made in classes.values():
            for node in made.body:
                if isinstance(node, ast.FunctionDef):
                    with contextlib.suppress(Exception):
                        simplify(node, homes, {*functions, *classes, *variables})
        yield module, imports, functions, variables, constants, names, classes, homes


def caches(n, homes):
    if isinstance(n, ast.Name):
        return homes.get(n.id) in (("functools", "lru_cache"), ("functools", "cache"))
    return isinstance(n.value, ast.Name) and homes.get(n.value.id) == ("functools", "") and n.attr in ("lru_cache", "cache")


def homes_of(names, package, whole):
    """Where imported names come from, with relative imports resolved."""
    homes = Homes()
    for name, (origin, own) in names.items():
        # A module of the project may say its full name, which starts above ROOT.
        if whole and origin.startswith(whole):
            origin = origin[len(whole):]
        elif whole and origin + "." == whole and own:
            origin, own = own, ""  # a module of ROOT itself
        elif whole and origin.partition(".")[0] in sys.stdlib_module_names:
            homes.outside.add(name)
        level = len(origin) - len(origin.lstrip("."))
        above = package[:len(package) - level + 1] if level else []
        homes[name] = (".".join([*above, *filter(None, [origin[level:]])]), own)
    return homes


def root_of(src):
    src = pathlib.Path(src).resolve()
    return src.parent if src.is_file() else src


def combined(result, key, changes):
    """The kind of everything a port gives back: the result, and then the arguments that changed."""
    back = [changes.kinds[key][x] for x in changes.names[key]]
    if not back:
        return result
    if not changes.gives[key] and not changes.silent[key]:
        back.insert(0, result)
    return "" if not all(back) else back[0] if len(back) == 1 else f"({', '.join(back)})"


def makes_new(node, kind, changed):
    """Whether what a function returns is always a list, dict or set of its own, with only plain values in it."""
    if changed or not re.fullmatch(r"(Vec|Set|Map)<[^<{.]*>", kind):
        return False
    def own(value):
        if not isinstance(value, ast.Name):
            return value is not None and is_new(value)
        stored = [n for n in ast.walk(node) if isinstance(n, ast.Name) and n.id == value.id and isinstance(n.ctx, ast.Store)]
        given = [n for n in ast.walk(node) if isinstance(n, (ast.Assign, ast.AnnAssign)) and n.value for to in (n.targets if isinstance(n, ast.Assign) else [n.target]) if any(to is x for x in stored)]
        return bool(stored) and len(given) == len(stored) and all(is_new(n.value) for n in given)
    return all(map(own, results(node) or [None]))


def described(module, name, node, imports, variables, functions, types, changes):
    """What scan needs to know of one function."""
    a, key = node.args, f"{module}.{name}"
    types.enter(module, node)
    trouble = ""
    if isinstance(node, ast.AsyncFunctionDef):
        trouble = "is a generator or coroutine"
    elif node.decorator_list:
        trouble = "has a decorator"
    elif a.vararg or a.kwarg or a.kwonlyargs:
        trouble = "uses **kwargs"
    elif getattr(node, "spread", ("",))[0] in changes.found[key]:
        trouble = f"changes what is in *{node.spread[0]}"
    else:
        trouble = types.refused(module, node) or changes.problems[key]
    params = [{"name": x.arg, "kind": types.place(module, name, x.arg, x.annotation)} for x in a.posonlyargs + a.args]
    returns = types.place(module, name, "return", node.returns)
    sources = list(types.sources)
    if types.either and not trouble and not any("f64" in p["kind"] for p in params):
        trouble = "its result is an int or a float, and it takes no float that would show whether that matters"
    return {"module": module, "name": name, "line": node.lineno, "trouble": trouble,
                  "lines": node.end_lineno - node.lineno + 1, "params": params,
                  "changes": changes.names[key], "gives": changes.gives[key],
                  "returns": combined(returns, key, changes), "either": types.either, "typed": " and ".join(sources), "method": hasattr(node, "method"), "anew": makes_new(node, returns, changes.names[key]), "listed": getattr(node, "listed", False) or getattr(node, "rows", False), "without": getattr(node, "without", []),
                  "rest": getattr(node, "spread", ("", []))[0], "named": getattr(node, "spread", ("", []))[1],
                  "uses": uses(node, {p["name"]: p["kind"] for p in params}, imports, variables, functions, module, types, changes)}


def facts(src, observed=None):
    found, skipped = [], []
    project = list(modules(src, skipped))
    types = Types(project, observed and json.loads(pathlib.Path(observed).read_text(encoding="utf-8")))
    add_methods(project, types)
    changes, reached = Changes(project, types, shape), python_reach.reaching(project, types)
    for module, imports, functions, variables, *_ in project:
        for name, node in functions.items():
            key, about = f"{module}.{name}", None
            try:
                about = described(module, name, node, imports, variables, functions, types, changes)
                about["trouble"] = FAILED.get(key) or about["trouble"]
            except Exception as error:
                about = {"module": module, "name": name, "line": node.lineno, "trouble": FAILED.get(key) or failure_of(error), "lines": node.end_lineno - node.lineno + 1,
                         "params": [], "returns": "", "uses": [], "method": hasattr(node, "method")}
            if (module, name) in reached:
                about["uses"].insert(0, {"what": "reaches", "name": reached[module, name], "origin": ""})
            found.append(about)
    json.dump({"root": str(root_of(src)), "functions": found, "skipped": skipped}, sys.stdout)

class Homes(dict):
    """What each imported name is. Those in `outside` are Python's own, also when a folder of the project has that name."""

    def __init__(self):
        super().__init__()
        self.outside = set()


def package_of(root):
    """The folder that Python looks for the modules of ROOT in, and what their names start with there."""
    above = pathlib.Path(root)
    while (above / "__init__.py").exists():
        above = above.parent
    return above, "".join(part + "." for part in pathlib.Path(root).relative_to(above).parts)


def find_modules(root):
    """Make the project importable, also when ROOT is itself inside packages that import each other by full name."""
    global PACKAGE
    above, PACKAGE = package_of(root)
    # A folder called `math` in a package must not hide Python's own, so ROOT comes last then.
    sys.path.insert(0, str(above))
    if PACKAGE:
        sys.path.append(root)
    python_reach.guard(root)


def bring(module):
    """A module of the project, by its full name when it is in a package."""
    if PACKAGE:
        try:
            return importlib.import_module(PACKAGE + module)
        except ImportError:
            # Perhaps the package can't be loaded as a whole, while this file can.
            if module.partition(".")[0] in sys.stdlib_module_names:
                raise
    return importlib.import_module(module)


def prepare(root, work):
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    functions, problems = [json.loads(line) for line in sys.stdin], {}
    kinds = {f"{f['module']}.{f['name']}": {"params": [[p["name"], p["kind"]] for p in f["params"]], "returns": f["returns"],
                                              "changes": f.get("changes", []), "gives": f.get("gives", ""), "either": f.get("either", False), "listed": f.get("listed", False),
                                              "rest": f.get("rest", ""), "named": f.get("named", [])} for f in functions}
    pathlib.Path(work, "kinds.json").write_text(json.dumps(kinds))
    find_modules(root)
    for module in dict.fromkeys(f["module"] for f in functions):
        try:
            bring(module)
        except (Exception, SystemExit) as error:
            problems[module] = f"its module can't be imported ({type(error).__name__}: {error})".replace("\n", " ")
    for f in functions:
        if f["module"] in problems:
            channel.write(json.dumps({"key": f"{f['module']}.{f['name']}", "problem": problems[f["module"]]}) + "\n")
    channel.close()


def signature(work, request):
    """The shapes of a function's arguments, by name, and of its result."""
    found = json.loads(pathlib.Path(work, "kinds.json").read_text())[f"{request['module']}.{request['name']}"]
    return [(name, shape(k)) for name, k in found["params"]], shape(found["returns"])


def handed_back(work, request):
    """The names of the arguments that a function gives back changed, the one of them that is its result too, or "", and the
    shape of its own result, None when it has none."""
    found = json.loads(pathlib.Path(work, "kinds.json").read_text())[f"{request['module']}.{request['name']}"]
    names, returns = found["changes"], shape(found["returns"])
    if not names:
        return names, "", returns
    apart = returns[0] == "()" and len(returns) - 1 > len(names)
    return names, found["gives"], returns[1] if apart else None


def inside(v):
    """Every list, dict, set and record in a value."""
    if isinstance(v, (list, tuple, set, dict)):
        more = [y for x in (v.values() if isinstance(v, dict) else v) for y in inside(x)]
        return more if isinstance(v, tuple) else [v, *more]
    return [v, *(y for x in vars(v).values() for y in inside(x))] if hasattr(v, "__dict__") else []


def failure(error):
    """The name of an exception. What re raises is called PatternError since Python 3.13."""
    return "error" if isinstance(error, re.error) else type(error).__name__


def all_of(over):
    """What a generator gives, as a list."""
    out = list(itertools.islice(over, 100001))
    if len(out) > 100000:
        raise MemoryError  # perhaps it has no end
    return out


def all_inside(v):
    """A result with a list for each iterator in it, each read as soon as it is there."""
    if hasattr(v, "__next__"):
        return all_of(map(all_inside, v))
    return type(v)(map(all_inside, v)) if type(v) in (list, tuple) else v


def called(work, request):
    """The original, with all its arguments in order, and with a list of everything for the iterator that some give."""
    found = original(request)
    about = json.loads(pathlib.Path(work, "kinds.json").read_text())[f"{request['module']}.{request['name']}"]
    if about["listed"]:
        given = found
        found = functools.wraps(given)(lambda *args, **named: all_inside(given(*args, **named)))
    if not about["rest"] and not about["named"]:
        return found
    names, apart = [name for name, _ in about["params"]], {about["rest"], *about["named"]}
    def spread(*args):
        sent = dict(zip(names, args))
        return found(*(sent[x] for x in names if x not in apart), *sent.get(about["rest"], ()), **{x: sent[x] for x in about["named"]})
    return functools.wraps(found)(spread)


def original(request):
    """The function as the project wrote it. A wired one would be compared with itself."""
    module, name = bring(request["module"]), request["name"]
    found = getattr(module, name, None)
    for i in range(len(name)):  # Type_method
        made = getattr(module, name[:i], None) if name[i] == "_" and not found else None
        own = next((vars(x) for x in made.__mro__ if name[i + 1:] in vars(x)), {}) if isinstance(made, type) else {}
        if isinstance(made, type) and name[i + 1:] == "new" and not own:
            found = made
        elif own:
            found = own[name[i + 1:]]
            if inspect.isfunction(found) and "__init__" not in vars(made) and made.__base__ is object and not name[i + 1:].startswith("__"):
                found = found.__get__(made())  # a class that is only a place for its methods
            found = found.fget if isinstance(found, property) else found.__func__ if isinstance(found, staticmethod) else found
    if inspect.isgeneratorfunction(found) or inspect.isfunction(found) and found.__name__ == "__iter__":
        return functools.wraps(found)(lambda *args, **named: all_of(found(*args, **named)))
    if hasattr(found, "__paint2blood__"):
        sys.exit(f"{request['module']}.{request['name']} calls Blood here; the original is needed")
    return found


def caller(wired, request, found):
    """The function that calls Blood, from the module that `wire` made, and a list that grows each time it asks the original."""
    os.environ["PAINT2BLOOD"] = "on"
    spec = importlib.util.spec_from_file_location("_paint2blood_tried", os.path.join(wired, "wire.py"))
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    made.load()
    asked, out = [], made.wrap(f"{request['module']}.{request['name']}", found)
    def spy(*args):
        asked.append(True)
        return found(*args)
    out.__closure__[out.__code__.co_freevars.index("p2b_original")].cell_contents = spy
    return out, asked


def lists(v):
    """Every list in a value. The caller can change them."""
    return [v, *(y for x in v for y in lists(x))] if isinstance(v, list) else []


def cross(root, work, wired):
    """Like `run`, through Blood. Also says who answered, and which lists of the original are shared with its caller."""
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    find_modules(root)
    kept, last, blood = [], set(), None
    for line in sys.stdin.buffer:
        request = json.loads(line)
        if blood is None:
            params, returns = signature(work, request)
            found = original(request)
            blood, asked = caller(wired, request, found)
        def args():
            return [build(k, v) for (_, k), v in zip(params, request["args"])]
        def reply(call, sent):
            try:
                value = call(*sent)
            except Exception as error:
                return None, {"error": failure(error)}
            try:
                json.dumps(flat(returns, value), allow_nan=False)
                return value, {"ok": flat(returns, value)}
            except (TypeError, ValueError):
                return value, {"skip": "not of its kind"}
        sent = args()
        value, _ = reply(found, sent)
        made = {id(x) for x in lists(value)}
        kept.append(value)  # so that no later list gets the same id
        asked.clear()
        _, out = reply(blood, args())
        out["by"] = "original" if asked else "blood"
        if made & {id(x) for x in lists(sent)}:
            out = {"shares": "a list it was given"}
        elif made & last:
            out = {"shares": "the same list again"}
        last |= made
        channel.write(json.dumps(out) + "\n")
        channel.flush()


def proof(root):
    """Import the project as it is now, and name the functions that don't lead to Blood."""
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    os.environ["PAINT2BLOOD"] = "on"
    keys = [json.loads(line) for line in sys.stdin]
    find_modules(root)
    for request in keys:
        try:
            found = getattr(bring(request["module"]), request["name"])
            problem = "" if hasattr(found, "__paint2blood__") else "something after its definition replaces it"
        except (Exception, SystemExit) as error:
            problem = f"{type(error).__name__}: {error}".replace("\n", " ")
        if problem:
            channel.write(json.dumps({"key": f"{request['module']}.{request['name']}", "problem": problem}) + "\n")
    channel.close()


def frames():
    """How many calls deep the caller is."""
    count, f = 0, sys._getframe(1)
    while f:
        count, f = count + 1, f.f_back
    return count


def run(root, work, wired=None):
    if wired:
        return cross(root, work, wired)
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # stray prints in the project must not corrupt replies
    find_modules(root)
    params = None
    for line in sys.stdin.buffer:
        request = json.loads(line)
        if params is None:  # all requests are for one function
            params, _ = signature(work, request)
            changed, gives, returns = handed_back(work, request)
            call = called(work, request)
            asked = 0
            either = json.loads(pathlib.Path(work, "kinds.json").read_text())[f"{request['module']}.{request['name']}"]["either"]
        args = [build(k, v) for (_, k), v in zip(params, request["args"])]
        sys.setrecursionlimit(frames() + 1000)  # the usual limit, all of it for this function
        before = [json.dumps(flat(k, v)) for (_, k), v in zip(params, args)]
        python_reach.stopped.clear()
        try:
            value = call(*args)
            back = [(k, v) for (name, k), v in zip(params, args) if name in changed]
            try:
                if gives and value is not dict(zip([name for name, _ in params], args))[gives] or not gives and not returns and value is not None:
                    raise ValueError(value)
                out = ([flat(returns, value)] if returns else []) + [flat(k, v) for k, v in back]
                reply = json.dumps({"ok": out if len(out) > 1 else out[0]}, allow_nan=False)
            except (TypeError, ValueError):
                reply = json.dumps({"skip": repr(value)[:80]})
            except RecursionError:
                reply = json.dumps({"skip": "a value that leads to itself"})
        except MemoryError:
            reply = json.dumps({"skip": "no memory"})  # that says more about this machine than about the function
        except Exception as error:
            reply = json.dumps({"error": failure(error)})
        else:
            of = {id(x) for x in inside(value)} if changed and returns else ()
            for (name, _), v in zip(params, args):
                if name in changed and any(id(x) in of for x in inside(v)):
                    reply = json.dumps({"shares": name})
        if python_reach.stopped:
            reply = json.dumps({"skip": f"it {python_reach.stopped[0]}"})
        for (name, k), v, sent in zip(params, args, before):
            if name not in changed and not same_text(k, v, sent):
                reply = json.dumps({"changes": name})
        if either and asked < 100:
            asked += 1
            shown = told_apart(call, params, request["args"])
            if shown is not None:
                reply = json.dumps({"differs": shown})
        channel.write(reply + "\n")
        channel.flush()


def whole_numbers(k, v, make):
    """A decoded value with a small whole number for every float, as `make` writes it."""
    if v is None:
        return None
    if k[0] == "f64":
        return make(math.fmod(v, 20)) if math.isfinite(v) else v
    if k[0] in ("Vec", "Option"):
        return [whole_numbers(k[1], x, make) for x in v] if k[0] == "Vec" else whole_numbers(k[1], v, make)
    if k[0] == "Map":
        return [[a, whole_numbers(k[2], b, make)] for a, b in v]
    if k[0] == "()":
        return [whole_numbers(p, x, make) for p, x in zip(k[1:], v)]
    if k[0] == "{}":
        return {name: whole_numbers(p, v[name], make) for name, p in k[2]}
    return v


def told_apart(call, params, sent):
    """The arguments, as text, when a function does something else with whole numbers than with the same floats, or None."""
    def outcome(make):
        args = [build(k, whole_numbers(k, v, make)) for (_, k), v in zip(params, sent)]
        shown = ", ".join(map(repr, args))
        try:
            return shown, "", [call(*args), args]
        except Exception as error:
            return shown, failure(error), None
    try:
        with limited(1):
            (shown, *ints), (_, *floats) = outcome(int), outcome(lambda x: float(int(x)))
    except Late:
        return None
    return None if ints[0] == floats[0] and alike(ints[1], floats[1]) else shown[:200]


def same_text(k, v, sent):
    try:
        return json.dumps(flat(k, v)) == sent
    except (TypeError, ValueError):
        return False


def clock(root, work, wired=None):
    find_modules(root)
    requests = [json.loads(line) for line in sys.stdin.buffer]
    call = called(work, requests[0])
    if wired:
        spied, _ = caller(wired, requests[0], call)
        spied.__closure__[spied.__code__.co_freevars.index("p2b_original")].cell_contents = call
        call = spied
    params, _ = signature(work, requests[0])
    changed, *_ = handed_back(work, requests[0])
    def made():
        return [[build(k, v) for (_, k), v in zip(params, r["args"])] for r in requests]
    inputs, best, began, passes = made(), float("inf"), time.perf_counter(), 0
    while passes < 5 or time.perf_counter() - began < 0.2:
        if changed:
            inputs = made()  # the last pass changed them
        start = time.perf_counter_ns()
        kept = [call(*args) for args in inputs]
        best, passes = min(best, (time.perf_counter_ns() - start) / len(kept)), passes + 1
    print(json.dumps({"ns": best}))


def digits():
    """Whether this machine's C library gives the powers, exponentials and logarithms of helpers/src/libm.blood, told by many
    of them at once, and whether this Python's sum() carries along what it rounds off."""
    import hashlib, struct
    seen, logs, state = hashlib.sha256(), hashlib.sha256(), 1
    for _ in range(20000):
        state = state * 6364136223846793005 % 2 ** 64
        x, y = (state >> 32) / 2 ** 22, (state >> 20) % 4096 / 1024 - 2
        seen.update(struct.pack("<5d", math.pow(x, y), math.pow(x, 2.0), math.pow(x / 512, 0.5), math.exp(y * 5), math.log(x)))
        logs.update(struct.pack("<4d", math.log2(x), math.log10(x), math.log2(1 + x / 2 ** 14), math.log10(float(state >> 50) + 1)))
    print(json.dumps({"tolerant": False, "powers": seen.hexdigest() == POWERS, "logs": logs.hexdigest() == LOGS, "carries": sum([1.0, 1e100, 1.0, -1e100]) == 2.0}))


def play(script, args, watching):
    """Run a script as Python would, inside the context `watching`. Whether this is still the process that began it."""
    import traceback, types
    process = os.getpid()
    main = types.ModuleType("__main__")
    main.__file__ = os.path.abspath(script)
    sys.modules["__main__"], sys.argv, sys.path[0] = main, [script, *args], os.path.dirname(os.path.realpath(script))
    try:
        with open(script, "rb") as f:
            code = compile(f.read(), main.__file__, "exec", dont_inherit=True)
        with watching:
            exec(code, main.__dict__)
    except SystemExit as error:
        if isinstance(error.code, int) and error.code:
            print(f"it ended with exit code {int(error.code)}", file=sys.stderr)
        if error.code:
            raise
    except BaseException as error:
        traceback.print_exception(type(error), error, error.__traceback__.tb_next)
        sys.exit(1)
    return os.getpid() == process  # or a copy that the script made of itself


def profile(src, script, *args):
    """Run a script as Python would, without its output, and print the time of each function under SRC that it called."""
    import cProfile
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    paths, top, found = {}, {}, {}
    for module, _, functions, *_ in modules(src, [], paths):
        for name, node in functions.items():
            top[os.path.realpath(paths[module]), node.first, name] = f"{module}.{name}"
    files = {os.path.realpath(path): module for module, path in paths.items()}
    profiler, began = cProfile.Profile(), time.perf_counter()
    if not play(script, args, profiler):
        return
    seconds = time.perf_counter() - began
    for e in profiler.getstats():
        file = "" if isinstance(e.code, str) else os.path.realpath(e.code.co_filename)
        if file not in files or e.code.co_name.startswith("<"):
            continue
        key = top.get((file, e.code.co_firstlineno, e.code.co_name))
        inside = getattr(e.code, "co_qualname", e.code.co_name).replace(".<locals>", "")  # Python 3.10 has only the last part
        one = found.setdefault((file, e.code.co_firstlineno, e.code.co_name),
                               {"key": key or f"{files[file]}.{inside}", "top": bool(key), "calls": 0, "entries": 0, "own": 0.0, "total": 0.0})
        # A call from inside itself is no new entry, and its time is already counted.
        for name, more in (("calls", e.callcount), ("entries", e.callcount - e.reccallcount), ("own", e.inlinetime), ("total", e.totaltime)):
            one[name] += more
    channel.write(json.dumps({"seconds": seconds, "functions": list(found.values())}))
    channel.close()


CALLS = 200  # of one function; the ones after them aren't looked at
ITEMS = 100  # looked at in one list or dict
ROOM = 1000  # values looked at in one argument or result


class Odd:
    """Stands for a value of a class that has no kind."""

    def __init__(self, name):
        self.name = name


class Made:
    """Stands for an object of one of the project's own classes."""

    def __init__(self, name):
        self.name = name


CLASSES = {}  # the project's own, by the name that Python has for them
KEPT = {}  # what is known of those whose fields aren't all clear


def keep(v, room, depth=0):
    """A copy of a value as it is now, with evenly spaced items of a long list. `room` counts down the values in it, and gets
    "part" when something was left out."""
    made = type(v)
    room[0] -= 1
    if v is None or made in (int, float, bool):
        return v
    if made is str:
        if len(v) > ROOM:
            room.append("part")
        return v[:ROOM]
    if made is range:
        v, made = list(v[:ITEMS]), list
    if made is collections.deque:
        v, made = list(v), list
    if made.__module__ + "." + made.__qualname__ in CLASSES:
        name = CLASSES[made.__module__ + "." + made.__qualname__]
        if name in KEPT:
            KEPT[name].meets(v)
        return Made(name)
    if made not in (list, tuple, dict, set) or depth > 8 or made is tuple and len(v) > ITEMS:
        room.append("part")
        return Odd(made.__name__)
    if room[0] < 0 and made is not tuple:
        room.append("part")
        return made()
    if made is tuple:
        return tuple([keep(x, room, depth + 1) for x in v])
    if len(v) > ITEMS:
        room.append("part")
    if made is dict:
        return {k if type(k) in (int, str) else Odd(type(k).__name__): keep(x, room, depth + 1) for k, x in itertools.islice(v.items(), ITEMS)}
    if made is set:
        return {keep(x, room, depth + 1) for x in itertools.islice(v, ITEMS)}
    return [keep(v[i * (len(v) - 1) // (ITEMS - 1)] if len(v) > ITEMS else v[i], room, depth + 1) for i in range(min(len(v), ITEMS))]


class Watched:
    """A function that lacks annotations, or what is inside them: all its arguments, and its calls."""

    def __init__(self, module, name, node, types, changes):
        self.module, self.name, self.key = module, name, f"{module}.{name}"
        self.args = {x.arg: x.annotation for x in node.args.posonlyargs + node.args.args if x.arg != "this"}
        self.node = node
        self.changes = bool(changes.found[self.key])
        types.enter(module, node)
        self.missing = [x for x, annotation in [*self.args.items(), ("return", node.returns)] if types.lacks(module, annotation)]
        if changes.silent[self.key] or len(changes.returned[self.key]) and all(isinstance(v, ast.Name) and v.id in changes.found[self.key] for v in changes.returned[self.key]):
            self.missing = [x for x in self.missing if x != "return"]  # nothing, or an argument again
        self.calls, self.open, self.ends, self.done, self.code, self.globals = [], {}, 0, False, None, None


class Kept:
    """A class whose fields aren't all clear, and what its objects had in them after its methods returned."""

    def __init__(self, module, name, types):
        self.module, self.name, self.key, self.states, self.made = module, name, f"{module}.{name}", [], {}
        node = types.classes[module][name]
        fields = types.fields.get((module, name))
        if fields:
            self.missing = {x: fields.written.get(x) for x in fields.order if not clear(fields.kind(x))} if fields.fine else {}
        else:
            self.missing = {n.target.id: n.annotation for n in node.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and types.lacks(module, n.annotation)}

    def meets(self, made):
        """Remember an object, to look at it in the end: others may set its fields too."""
        if len(self.made) < CALLS:
            self.made.setdefault(id(made), made)

    def look(self, made):
        self.meets(made)
        try:
            have = vars(made)
            self.states.append({x: keep(have[x], [ROOM]) for x in self.missing if x in have})
        except Exception:
            pass

    def learn(self, types):
        found, problems = {}, []
        for x, annotation in self.missing.items():
            values, mixed = [s[x] for s in self.states if x in s], []
            try:
                text = generally(values, mixed) if values else None
                if not text or mixed:
                    problems.append(f"field {x} was {'int and float' if mixed else 'never set'}")
                elif annotation and not types.filled(self.module, annotation, ast.Constant(text)) and not own(text):
                    problems.append(f"field {x} was {text}, which doesn't go with {ast.unparse(written(annotation))}")
                else:
                    found[x] = text
            except Unclear as why:
                problems.append(f"field {x} was {why}")
        return found, problems


class Call:
    """The arguments of one call, whether they are whole, and its result unless it raised."""

    def __init__(self, args, whole):
        self.args, self.whole, self.returned, self.result = args, whole, False, None
        self.yielded = []  # by a generator


class Watch:
    """While this context lasts, the calls of functions are written down. `wanted` has them by file, first line and name.
    Looks and copies, but never calls anything of the script's own."""

    def __init__(self, wanted, classes):
        self.wanted, self.classes, self.seen = wanted, classes, {}

    def find(self, code):
        if id(code) not in self.seen:  # the code is kept too, so that no other gets its id
            place = os.path.realpath(code.co_filename), code.co_firstlineno, code.co_name
            unseen = inspect.CO_GENERATOR if sys.version_info < (3, 12) else 0  # what a generator gives can't be told from its end there
            found, kept = self.wanted.get(place), self.classes.get(place)
            self.seen[id(code)] = code, None if code.co_flags & (unseen | inspect.CO_COROUTINE | inspect.CO_ASYNC_GENERATOR) else found, kept
        return self.seen[id(code)][1]

    def after(self, frame):
        """Look at the object whose method returns. Whether there is more to see."""
        kept = self.seen[id(frame.f_code)][2]
        if not kept or len(kept.states) >= CALLS:
            return False
        if frame.f_code.co_argcount and frame.f_code.co_varnames[0] in frame.f_locals:
            kept.look(frame.f_locals[frame.f_code.co_varnames[0]])
        return True

    def begin(self, f, frame):
        f.code, f.globals, values, room = frame.f_code, frame.f_globals, frame.f_locals, [ROOM]
        try:
            rest = getattr(f.node, "spread", ("",))[0]
            call = Call({x: keep(list(values[x]) if x == rest else values[x], room) for x in f.args}, len(room) == 1)
        except Exception:
            call = Call({x: Odd("value that changed meanwhile") for x in f.args}, False)
        f.calls.append(call)
        f.open[id(frame)] = call  # in place of one that raised, when Python uses the frame again

    def end(self, f, frame, value):
        call, f.ends = f.open.pop(id(frame), None), f.ends + 1
        if call:
            try:
                call.result = call.yielded if frame.f_code.co_flags & inspect.CO_GENERATOR else keep(value, [ROOM])
            except Exception:
                call.result = Odd("value that changed meanwhile")
            call.returned = True
        f.done = len(f.calls) >= CALLS and not f.open or f.ends > 10 * CALLS  # calls that raised stay open

    def gives(self, f, frame, value):
        """Look at what a generator yields."""
        call = f.open.get(id(frame))
        if call and len(call.yielded) < ITEMS:
            try:
                call.yielded.append(keep(value, [ROOM]))
            except Exception:
                call.yielded.append(Odd("value that changed meanwhile"))

    def __enter__(self):
        if sys.version_info < (3, 12):
            import threading
            threading.setprofile(self.slowly)
            sys.setprofile(self.slowly)
            return
        # Python stops telling about a place in the code once that is answered with DISABLE, so the rest runs at full speed.
        tool, off = sys.monitoring, sys.monitoring.DISABLE
        def start(code, _):
            f = self.find(code)
            if not f or len(f.calls) >= CALLS:
                return off
            self.begin(f, sys._getframe(1))
        def back(code, _, value):
            f = self.find(code)
            more = self.after(sys._getframe(1))
            if f and not f.done:
                self.end(f, sys._getframe(1), value)
            elif not more:
                return off
        def give(code, _, value):
            f = self.find(code)
            if not f or f.done:
                return off
            self.gives(f, sys._getframe(1), value)
        tool.use_tool_id(4, "paint2blood")
        tool.register_callback(4, tool.events.PY_YIELD, give)
        tool.register_callback(4, tool.events.PY_START, start)
        tool.register_callback(4, tool.events.PY_RETURN, back)
        tool.set_events(4, tool.events.PY_START | tool.events.PY_RETURN | tool.events.PY_YIELD)

    def slowly(self, frame, event, value):
        """The same before Python 3.12, which tells about every call to the end."""
        f = self.find(frame.f_code) if event in ("call", "return") else None
        if event == "return":
            self.after(frame)
        if not f or f.done:
            return
        if event == "call":
            if len(f.calls) < CALLS:
                self.begin(f, frame)
        elif value is not None or frame.f_code.co_code[frame.f_lasti] == dis.opmap["RETURN_VALUE"]:  # and not an exception
            self.end(f, frame, value)

    def __exit__(self, *_):
        if sys.version_info < (3, 12):
            import threading
            sys.setprofile(None)
            threading.setprofile(None)
        else:
            sys.monitoring.set_events(4, 0)
            sys.monitoring.free_tool_id(4)


class Unclear(Exception):
    """Why some values have no type together."""


def meet(values, mixed):
    """The annotation that all these values fit. `mixed` grows when that takes whole numbers for floats."""
    real = [v for v in values if v is not None]
    if not real:
        raise Unclear("only None")
    for v in real:
        if type(v) is Odd:
            raise Unclear(f"a value of class {v.name}")
    if all(type(v) is Made for v in real):
        if len({v.name for v in real}) > 1:
            raise Unclear(" and ".join(sorted({v.name for v in real})))
        return real[0].name + (" | None" if len(real) < len(values) else "")
    names = sorted({v.name if type(v) is Made else type(v).__name__ for v in real})
    if names == ["float", "int"]:
        mixed.append(out := "float")
    elif len(names) > 1:
        raise Unclear(" and ".join(names))
    elif names[0] in SCALARS:
        out = names[0]
    elif names[0] == "tuple":
        sizes = sorted({len(v) for v in real})
        if len(sizes) > 1 or sizes[0] < 2:
            raise Unclear(f"a tuple of {' and '.join(map(str, sizes))} items")
        out = f"tuple[{', '.join(within('tuple', column, mixed) for column in zip(*real))}]"
    elif not any(real):
        raise Unclear(f"only an empty {names[0]}")
    elif names[0] in ("list", "set"):
        inner = within(names[0], [x for v in real for x in v], mixed)
        if names[0] == "set" and inner not in ("int", "str"):
            raise Unclear(f"a set of {inner}")
        out = f"{names[0]}[{inner}]"
    else:
        keys = within("dict", [k for v in real for k in v], mixed)
        if keys not in ("int", "str"):
            raise Unclear(f"a dict with keys that are {keys}")
        out = f"dict[{keys}, {within('dict', [x for v in real for x in v.values()], mixed)}]"
    return out + " | None" if len(real) < len(values) else out


def generally(values, mixed):
    """The same for a field, and what a method takes or gives. What was used with ints as well as with texts or objects is taken for
    a place for ints, as a type variable is."""
    try:
        return meet(values, mixed)
    except Unclear:
        ints = [v for v in values if v is None or type(v) is int]
        if not any(v is not None for v in ints) or not any(type(v) in (str, Made) for v in values) or any(type(v) not in (int, str, bool, float, Made, type(None)) for v in values):
            raise
        return meet(ints, mixed)


def own(text):
    """Whether an annotation has a class of the project in it, whose own fields may not be known yet."""
    return any(re.search(rf"(?<![\w.]){re.escape(x)}(?!\w)", text) for x in set(CLASSES.values()) if x in text)


def within(what, values, mixed):
    try:
        return meet(values, mixed)
    except Unclear as why:
        raise Unclear(f"a {what} with {why} inside") from None


def as_floats(k, v):
    """A new copy of a value, with floats for the whole numbers where its kind says so."""
    if v is None or k[0] == "Option":
        return None if v is None else as_floats(k[1], v)
    if k[0] == "Vec":
        return [as_floats(k[1], x) for x in v]
    if k[0] == "Map":
        return {a: as_floats(k[2], b) for a, b in v.items()}
    if k[0] == "()":
        return tuple(as_floats(p, x) for p, x in zip(k[1:], v))
    return float(v) if k[0] == "f64" and type(v) is int else v


def alike(a, b):
    """Whether two results are equal, when 2 and 2.0 are."""
    if {type(a), type(b)} <= {int, float}:
        # Past 2 ** 53 a float has no room for every whole number.
        return a == b or a != a and b != b or 2 ** 53 < abs(a) < 1e300 and math.isfinite(b) and math.isclose(a, b)
    if type(a) is not type(b):
        return False
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(map(alike, a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(alike(x, b[k]) for k, x in a.items())
    return a == b


class Late(BaseException):
    pass


@contextlib.contextmanager
def limited(seconds):
    """Raise Late when what is inside takes longer."""
    def late(*_):
        raise Late
    before = signal.signal(signal.SIGALRM, late)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def with_floats(f, kinds):
    """The results when every whole number in the place of a float is a float too, or None when they aren't equal to those
    of the script: then the function doesn't treat the two the same."""
    call, out = f.globals.get(f.name), []
    if getattr(call, "__code__", None) is not f.code or hasattr(f.node, "spread"):
        return None
    try:
        with limited(2):
            for c in f.calls:
                sent = {x: as_floats(kinds[x], v) for x, v in c.args.items()}
                if repr(sent) == repr(c.args):
                    again, returned = c.result, c.returned
                elif not c.whole:
                    return None
                else:
                    try:
                        again, returned = keep(call(*sent.values()), [ROOM]), True
                    except Exception:
                        returned = False
                if returned != c.returned or returned and not alike(again, c.result):
                    return None
                if returned:
                    out.append(again)
    except (SystemExit, Late):
        return None
    return out


def learn(f, types, pure):
    """The annotations that a function's calls show, by argument, and why others are missing."""
    found, problems, kinds, mixed = {}, [], {}, []
    def one(x, what, values):
        among = []
        try:
            text = (generally if hasattr(f.node, "method") else meet)(values, among)
        except Unclear as why:
            problems.append(f"{what} was {why}")
            return
        if among and (x == "return" or f.key not in pure or f.changes):
            problems.append(f"{what} was int and float")
            return
        annotation = f.node.returns if x == "return" else f.args[x]
        if annotation and not types.filled(f.module, annotation, ast.Constant(text)) and not own(text):
            problems.append(f"{what} was {text}, which doesn't go with {ast.unparse(written(annotation))}")
            return
        found[x] = text
        mixed.extend(x for _ in among[:1])
    if not f.calls:
        return found, ["it wasn't called"]
    types.enter(f.module, f.node)
    for x, annotation in f.args.items():
        if x in f.missing:
            one(x, f"argument {x}", [c.args[x] for c in f.calls])
        kind = types.filled(f.module, annotation, ast.Constant(found.get(x)))
        kinds[x] = shape(kind) if kind else [""]
    results = [c.result for c in f.calls if c.returned]
    if any(repr(as_floats(kinds[x], v)) != repr(v) for c in f.calls for x, v in c.args.items()):
        # Only a function whose arguments all have a type, and that touches nothing else, can be asked.
        asked = f.key in pure and not f.changes and all(k != [""] for k in kinds.values())
        results = with_floats(f, kinds) if asked else None
    if results is None:
        for x in mixed:
            del found[x]
            problems.append(f"argument {x} was int and float" + (", and it doesn't treat them the same" if asked else ""))
        if not mixed and "return" in f.missing:
            problems.append("the result for whole numbers isn't the one for floats")
    elif not results:
        problems.append("none of its calls returned")
    elif "return" in f.missing:
        one("return", "the result", results)
    return found, problems


def observe(src, script=None, *args):
    """Run a script, or the doctests under SRC, and print the types that functions without annotations were used with.
    The functions that may be called once more, because they only work on their input, come on stdin."""
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    pure, skipped, paths, wanted = set(sys.stdin.read().split()), [], {}, {}
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    project = list(modules(src, [], paths))
    types, out = Types(project), []
    add_methods(project, types, True)
    changes, whole, looked = Changes(project, types, shape), package_of(root_of(src))[1], {}
    for module, _, functions, _, _, _, classes, _ in project:
        for name, node in classes.items():
            for prefix in {"", whole}:
                CLASSES[f"{prefix}{module}.{name}"] = f"{module}.{name}"
            try:
                kept = Kept(module, name, types)
            except Exception:
                continue
            if kept.missing:
                KEPT[kept.key] = kept
            for n in node.body if kept.missing else []:
                if isinstance(n, ast.FunctionDef) and not is_static(n):
                    looked[os.path.realpath(paths[module]), min([n.lineno, *(d.lineno for d in n.decorator_list)]), n.name] = kept
        for name, node in functions.items():
            f = careful(module, name, node, lambda: Watched(module, name, node, types, changes))
            if f and f.missing:
                wanted[os.path.realpath(paths[module]), node.first, getattr(node, "method", name)] = f
    if script and (wanted or looked):
        if not play(script, args, Watch(wanted, looked)):
            return
    elif wanted or looked:
        import doctest
        find_modules(str(root_of(src)))
        process = os.getpid()
        reached = python_reach.reaching(project, types)
        # An example runs only when no name in it leads outside, also when that is the function of another example.
        methods, away = {name.split(".")[1] for _, name in reached if "." in name}, {}
        for module, _, _, _, _, _, _, homes_ in project:
            brought = {x for x in homes_ if {types.find(module, ast.Name(x), types.functions), types.find(module, ast.Name(x), types.classes)} & set(reached)}
            away[module] = methods | brought | {name for home, name in reached if home == module}
        finder, runner = doctest.DocTestFinder(), doctest.DocTestRunner(verbose=False)
        with Watch(wanted, looked):
            for module in paths:
                try:
                    for test in finder.find(bring(module)):
                        names = {x for e in test.examples for x in re.findall(r"\w+", e.source)}
                        if test.examples and not names & away[module]:
                            runner.run(test)
                except (Exception, SystemExit) as error:
                    skipped.append(f"{module}: {type(error).__name__}: {error}".replace("\n", " "))
                if os.getpid() != process:
                    return
    # The objects themselves lead to more of them.
    calls, done = {name: len(kept.states) for name, kept in KEPT.items()}, set()
    while todo := [(kept, made) for kept in KEPT.values() for made in kept.made.values() if id(made) not in done]:
        for kept, made in todo:
            done.add(id(made))
            kept.look(made)
    for name, kept in KEPT.items():
        try:
            found, problems = kept.learn(types)
        except Exception as error:
            found, problems = {}, [failure_of(error)]
        out.append({"key": kept.key, "calls": calls[name] or len(kept.made), "more": calls[name] >= CALLS, "types": found, "problems": problems})
    for f in wanted.values():
        found, problems = careful(f.module, f.name, f.node, lambda: learn(f, types, pure), None) or ({}, [FAILED[f.key]])
        out.append({"key": f.key, "calls": len(f.calls), "more": len(f.calls) >= CALLS, "types": found, "problems": problems})
    channel.write(json.dumps({"functions": out, "skipped": skipped}))
    channel.close()


def homes(root):
    import python_wire
    for line in sys.stdin:
        print(python_wire.home(root, line.strip()))


def wire():
    import python_wire
    print(json.dumps(python_wire.wire(json.load(sys.stdin))))


if __name__ == "__main__":
    {"facts": facts, "trees": trees, "digits": digits, "prepare": prepare, "run": run, "time": clock, "homes": homes, "root": lambda src: print(root_of(src)), "wire": wire,
     "proof": proof, "profile": profile, "observe": observe}[sys.argv[1]](*sys.argv[2:])
