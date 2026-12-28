"""Regular expressions, and texts made with % and format(), as trees for `draft`. pyre.blood has what they call."""
import ast, re, string, warnings

try:
    from re import _parser as parser
except ImportError:  # before Python 3.11
    import sre_parse as parser

LETTERS = {"I": "i", "IGNORECASE": "i", "M": "m", "MULTILINE": "m", "S": "s", "DOTALL": "s", "A": "a", "ASCII": "a", "U": "", "UNICODE": ""}
FIRST = ("search", "match", "fullmatch")
# What each function takes after the pattern.
ARGUMENTS = {**{x: ["string", "flags"] for x in (*FIRST, "findall", "finditer")}, "sub": ["repl", "string", "count", "flags"], "split": ["string", "maxsplit", "flags"]}


def described(text):
    """The number of groups in a pattern, their names, and those that every match has. None when it isn't a pattern that pyre.blood reads."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            found = parser.parse(text)
        except (re.error, OverflowError, RecursionError):
            return None
    sure = {0}
    def look(items, always):
        for op, value in items:
            op = str(op)
            if op in ("ATOMIC_GROUP", "POSSESSIVE_REPEAT", "GROUPREF_EXISTS"):
                return False
            if op == "SUBPATTERN":
                if always and value[0]:
                    sure.add(value[0])
                if not look(value[3], always):
                    return False
            elif op in ("MAX_REPEAT", "MIN_REPEAT"):
                if value[1] > 1000 and str(value[1]) != "MAXREPEAT" or not look(value[2], always and value[0] > 0):
                    return False
            elif op == "BRANCH":
                if not all(look(x, False) for x in value[1]):
                    return False
            elif op in ("ASSERT", "ASSERT_NOT"):
                if value[0] < 0 and any(str(x[0]) not in ("LITERAL", "NOT_LITERAL", "IN", "ANY", "AT") for x in value[1]):
                    return False
                if not look(value[1], always and op == "ASSERT"):
                    return False
        return True
    if not look(found, True) or found.state.flags & (re.VERBOSE | re.LOCALE) or "(?#" in text:
        return None
    return found.state.groups - 1, dict(found.state.groupdict), sure


class Regexes:
    """What one function does with the re module. `trees` is the one that turns the rest of it into trees."""

    def __init__(self, trees, tree):
        self.trees, self.tree, self.patterns, self.matches = trees, tree, {}, {}
        stores, node = {}, trees.node
        for n in ast.walk(node):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) or isinstance(n, ast.NamedExpr):
                to = n.target if isinstance(n, ast.NamedExpr) else n.targets[0]
                stores.setdefault(to.id, []).append((to, n.value, FIRST))
            elif isinstance(n, (ast.For, ast.comprehension)) and isinstance(n.target, ast.Name):
                stores.setdefault(n.target.id, []).append((n.target, n.iter, ("finditer",)))
        for name, found in stores.items():
            all_ = {id(x) for x in ast.walk(node) if isinstance(x, ast.Name) and x.id == name and isinstance(x.ctx, ast.Store)}
            if all_ != {id(x[0]) for x in found} or any(isinstance(x, ast.arg) and x.arg == name for x in ast.walk(node)):
                continue
            if len(found) == 1 and self.compiled(found[0][1]):
                self.patterns[name] = found[0][1]
        for name, found in stores.items():
            all_ = [x for x in ast.walk(node) if isinstance(x, ast.Name) and x.id == name and isinstance(x.ctx, ast.Store)]
            calls = [self.parts(value) for _, value, _ in found]
            if len(all_) == len(found) and all(c and c[0] in how for c, (_, _, how) in zip(calls, found)):
                kinds = [c[1] and described(c[1]) for c in calls]
                self.matches[name] = kinds[0] if all(k == kinds[0] for k in kinds) else None

    def compiled(self, n):
        """Whether this is re.compile() of a text that is written out."""
        return isinstance(n, ast.Call) and self.trees.member(n.func, "re") == "compile" and self.pattern(n) and self.pattern(n)[0] is not None

    def flags(self, n):
        """Flags as the letters that a pattern can begin with, or None."""
        if n is None or isinstance(n, ast.Constant) and n.value == 0:
            return ""
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr):
            sides = self.flags(n.left), self.flags(n.right)
            return None if None in sides else "".join(sides)
        return LETTERS.get(self.trees.member(n, "re"))

    def text(self, n, depth=0):
        """A text that the source tells, or None."""
        if isinstance(n, ast.Constant):
            return n.value if isinstance(n.value, str) else None
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            sides = self.text(n.left, depth), self.text(n.right, depth)
            return None if None in sides else "".join(sides)
        if isinstance(n, ast.Name) and n.id not in self.trees.local and n.id in self.trees.constants and depth < 9:
            return self.text(self.trees.constants[n.id], depth + 1)

    def pattern(self, n, flags=None):
        """What a pattern is, as (its text or None, its node, letters for flags), or None when it can't be told."""
        if isinstance(n, ast.Name):
            made = self.patterns.get(n.id) or n.id not in self.trees.local and self.trees.constants.get(n.id)
            if isinstance(made, ast.Call):
                return self.pattern(made) if flags is None else None
        if isinstance(n, ast.Call) and self.trees.member(n.func, "re") == "compile":
            named = {k.arg: k.value for k in n.keywords}
            if len(n.args) not in (1, 2) or set(named) - {"flags"} or flags is not None:
                return None
            return self.pattern(n.args[0], named.get("flags", n.args[1] if len(n.args) > 1 else ast.Constant(0)))
        letters = self.flags(flags)
        return None if letters is None else (self.text(n), n, letters)

    def parts(self, n):
        """A call as (function, the pattern's whole text or None, a tree of that text, its arguments), or None when it isn't one of re's."""
        if not isinstance(n, ast.Call):
            return None
        how, given, over = self.trees.member(n.func, "re"), list(n.args), None
        if how in ARGUMENTS and given:
            over = given.pop(0)
        elif isinstance(n.func, ast.Attribute) and n.func.attr in ARGUMENTS and isinstance(n.func.value, (ast.Name, ast.Call)):
            on = n.func.value
            made = on if isinstance(on, ast.Call) else self.patterns.get(on.id) or on.id not in self.trees.local and self.trees.constants.get(on.id)
            if not isinstance(made, ast.Call) or self.trees.member(made.func, "re") != "compile":
                return None
            how, over = n.func.attr, on
        else:
            return None
        names = ARGUMENTS[how]
        sent = {**dict(zip(names, given)), **{k.arg: k.value for k in n.keywords}}
        if len(given) > len(names) or not set(sent) <= set(names) or any(isinstance(x, ast.Starred) for x in given) or not set(names[:names.index("string") + 1]) <= set(sent):
            return None
        found = self.pattern(over, sent.get("flags"))
        if not found or "flags" in sent and isinstance(n.func.value if isinstance(n.func, ast.Attribute) else None, ast.Name) and over is n.func.value:
            return None  # a compiled pattern takes a place to start from there
        text, node, letters = found
        begin = f"(?{''.join(sorted(set(letters)))})" if letters else ""
        return how, None if text is None else begin + text, node, begin, sent

    def call(self, n):
        """The tree of a call to re, or to what it gives, or None for any other."""
        tree, trees = self.tree, self.trees
        if trees.member(n.func, "re") == "escape" and len(n.args) == 1 and not n.keywords:
            return tree("call", "re.escape", trees.expr(n.args[0]))
        if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id in self.matches and not n.keywords:
            return self.of_match(n, n.func.value, n.func.attr, n.args)
        found = self.parts(n)
        if not found:
            if isinstance(n.func, ast.Attribute) and self.parts(n.func.value) and self.parts(n.func.value)[0] in FIRST and not n.keywords:
                about = self.parts(n.func.value)[1]
                return self.of_match(n, n.func.value, n.func.attr, n.args, about and described(about))
            if trees.member(n.func, "re"):
                trees.no(n, "this use of re." + trees.member(n.func, "re"))
            return None
        how, text, node, begin, sent = found
        about = described(text) if text is not None else None
        if text is not None and not about:
            trees.no(n, "this regular expression")
        pattern = tree("str", text) if text is not None else tree("bin", "+", tree("str", begin), trees.expr(node)) if begin else trees.expr(node)
        over = trees.expr(sent["string"])
        most = trees.expr(sent.get("count") or sent.get("maxsplit") or ast.Constant(0))
        if how in FIRST:
            return tree("call", "re." + how, pattern, over)
        each = tree("call", "re.each", pattern, over, most)
        if how == "finditer":
            return each
        if how == "split":
            return tree("call", "re.split", pattern, over, most)
        if how == "findall":
            if not about or about[0] < 2:
                return tree("call", "re.findall", pattern, over)
            name = trees.unused("found")
            return tree("comp", name, tree("list", "tuple", *(tree("call", "re.text", tree("name", name), tree("int", str(k + 1))) for k in range(about[0]))), each)
        by = sent["repl"]
        if not isinstance(by, ast.Lambda):
            if isinstance(by, ast.Name) and by.id not in trees.local and self.text(by) is None:
                trees.no(n, "re.sub with a function")
            return tree("call", "re.sub", pattern, trees.expr(by), over, most)
        if len(by.args.args) != 1 or by.args.defaults or by.args.vararg or by.args.kwarg or by.args.kwonlyargs or by.args.posonlyargs:
            trees.no(n, "a lambda")
        name = by.args.args[0].arg
        before = self.matches, trees.local
        self.matches, trees.local = {**self.matches, name: about}, trees.local | {name}
        news = trees.expr(by.body)
        self.matches, trees.local = before
        return tree("call", "re.woven", over, each, tree("comp", name, news, each))

    def of_match(self, n, on, how, args, about=None):
        """m.group(1), m.start() and the like."""
        tree, trees = self.tree, self.trees
        about = about or isinstance(on, ast.Name) and self.matches[on.id]
        def group(x):
            """The number of a group."""
            if isinstance(x, ast.Constant) and x.value == 0 and type(x.value) is int:
                return 0
            if about and isinstance(x, ast.Constant):
                number = about[1].get(x.value) if isinstance(x.value, str) else x.value
                if type(number) is int and 0 <= number <= about[0]:
                    return number
            trees.no(n, "a group that isn't in the pattern")
        def text(k):
            return tree("call", "re.text" if k == 0 or k in about[2] else "re.maybe", trees.expr(on), tree("int", str(k)))
        if how in ("group", "__getitem__") and len(args) < 2:
            return text(group(args[0] if args else ast.Constant(0)))
        if how == "group" or how == "groups" and not args and about and about[0] > 1:
            return tree("list", "tuple", *(text(k) for k in (map(group, args) if args else range(1, about[0] + 1))))
        if how in ("start", "end", "span") and len(args) < 2:
            return tree("call", "re." + how, trees.expr(on), tree("int", str(group(args[0] if args else ast.Constant(0)))))
        trees.no(n, f"{how} of a match")


def filled(n, known):
    """`"%s of %d" % (a, b)` or `"{} of {b}".format(a, b=b)` as an f-string, or None. `known` gives the kind of an expression where it can be told."""
    out, used = [], []
    def put(value, spec, conversion=-1):
        used.append(id(value))
        out.append(ast.FormattedValue(value, conversion, ast.JoinedStr([ast.Constant(spec)]) if spec else None))
    if isinstance(n, ast.BinOp):
        if not isinstance(n.op, ast.Mod) or not isinstance(n.left, ast.Constant) or not isinstance(n.left.value, str) or isinstance(n.right, ast.Dict):
            return None
        given = n.right.elts if isinstance(n.right, ast.Tuple) else [n.right]
        if any(isinstance(x, ast.Starred) for x in given) or not isinstance(n.right, ast.Tuple) and (known(n.right) or "?")[0] in "(?" and not isinstance(n.right, (ast.Constant, ast.JoinedStr)):
            return None  # perhaps a tuple
        pieces, rest = re.split(r"(%[-0]?\d*(?:\.\d+)?[sdfrxXo%])", n.left.value), list(given)
        for i, x in enumerate(pieces):
            if i % 2 == 0:
                if "%" in x:
                    return None
                out.append(ast.Constant(x))
                continue
            how, width = x[-1], x[1:-1]
            if x == "%%":
                out.append(ast.Constant("%"))
                continue
            if how == "%" or not rest or "." in width and how != "f" or how in "dxXo" and known(rest[0]) not in ("i64", "bool"):
                return None
            side, width = ("<", width[1:]) if width[:1] == "-" else (">" if how in "sr" and width else "", width)
            put(rest.pop(0), side + width + how if how in "dfxXo" else side + width, 114 if how == "r" else -1)
        if rest:
            return None
    else:
        given, named, at = n.args, {k.arg: k.value for k in n.keywords}, 0
        if None in named or any(isinstance(x, ast.Starred) for x in given):
            return None
        try:
            pieces = list(string.Formatter().parse(n.func.value.value))
        except ValueError:
            return None
        if len({name == "" for _, name, _, _ in pieces if name is not None and (name == "" or name.isdigit())}) > 1:
            return None  # {} next to {0}
        for before, name, spec, conversion in pieces:
            out.append(ast.Constant(before))
            if name is None:
                continue
            if name == "":
                name, at = str(at), at + 1
            value = given[int(name)] if name.isdigit() and int(name) < len(given) else named.get(name)
            if value is None or "{" in spec or conversion not in (None, "r", "s"):
                return None
            put(value, spec, ord(conversion) if conversion else -1)
        if {id(x) for x in [*given, *named.values()]} != set(used):
            return None
    made = [x for x in out if not (isinstance(x, ast.Constant) and not x.value)]
    return ast.fix_missing_locations(ast.copy_location(ast.JoinedStr(made or [ast.Constant("")]), n))
