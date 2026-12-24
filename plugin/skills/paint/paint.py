#!/usr/bin/env python3
"""Paint a Python project in Blood: scan, prime, check.

scan  SRC          list the functions that can be painted, and why others can't
prime SRC PORT     write a Blood package with typed stubs and all JSON glue
check PORT         build, fuzz every painted function against the original, draw the map

Python 3.10+, standard library only. Imports the project it checks: trusted code only.
"""
import argparse, ast, html, importlib, json, math, os, pathlib, random, re, subprocess, sys, time

VERSION = "0.0.22"
SCALARS = {"int": "i64", "float": "f64", "str": "str", "bool": "bool"}
PURE = {"math", "string", "re", "itertools", "functools", "collections", "bisect", "heapq",
        "operator", "unicodedata", "typing", "__future__"}
IMPURE_CALLS = {"open", "print", "input", "exec", "eval", "compile", "globals", "locals",
                "setattr", "delattr", "id", "hash", "__import__"}
MUTATORS = {"append", "extend", "insert", "pop", "remove", "clear", "sort", "reverse"}
RESERVED = {"as", "assert", "break", "catch", "const", "continue", "defer", "else", "enum", "errdefer",
            "fail", "fails", "false", "fn", "for", "fork", "if", "impl", "in", "is", "layer", "let",
            "linear", "loop", "match", "move", "mut", "namespace", "needs", "priv", "provide", "pub",
            "requires", "ensures", "return", "scope", "struct", "test", "trait", "true", "try", "type",
            "use", "view", "where", "while"}
I64 = range(-2**63, 2**63)


def fail(message):
    sys.exit(f"paint: {message}")


def safe(name):
    return name + "_" if name in RESERVED else name


# ---------- scan ----------

def blood_type(node):
    """Blood type for an annotation, or None when it isn't supported."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            node = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return None
    if isinstance(node, ast.Name):
        return SCALARS.get(node.id)
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name):
        inner = blood_type(node.slice)
        if inner and node.value.id in ("list", "List"):
            return f"Vec<{inner}>"
        if inner and node.value.id == "Optional":
            return f"Option<{inner}>"
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        for one, other in ((node.left, node.right), (node.right, node.left)):
            if isinstance(other, ast.Constant) and other.value is None:
                inner = blood_type(one)
                return f"Option<{inner}>" if inner else None
    return None


def signature(node):
    """(params, returns, reason): reason is set when the signature can't be painted."""
    a = node.args
    if node.decorator_list:
        return None, None, "has a decorator"
    if a.vararg or a.kwarg or a.kwonlyargs:
        return None, None, "uses *args, **kwargs or keyword-only arguments"
    params = []
    for arg in a.posonlyargs + a.args:
        kind = arg.annotation and blood_type(arg.annotation)
        if not kind:
            return None, None, f"argument {arg.arg} has a missing or unsupported type"
        params.append([arg.arg, kind])
    if not params:
        return None, None, "takes no input"
    returns = node.returns and blood_type(node.returns)
    if not returns:
        return None, None, "return type is missing or unsupported"
    return params, returns, None


def body_problem(node, params, imports, module_names, functions):
    """First reason the body looks impure, plus the sibling functions it calls."""
    names = {p for p, _ in params}
    local = names | {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    calls = set()
    for n in ast.walk(node):
        if isinstance(n, (ast.Global, ast.Nonlocal)):
            return "changes outer variables", calls
        if isinstance(n, (ast.Yield, ast.YieldFrom, ast.Await)):
            return "is a generator or coroutine", calls
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            return "imports inside the function", calls
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS \
                and isinstance(n.func.value, ast.Name) and n.func.value.id in names:
            return f"changes its argument {n.func.value.id}", calls
        if isinstance(n, ast.Subscript) and isinstance(n.ctx, (ast.Store, ast.Del)) \
                and isinstance(n.value, ast.Name) and n.value.id in names:
            return f"changes its argument {n.value.id}", calls
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in local:
            if n.id in IMPURE_CALLS:
                return f"uses {n.id}", calls
            if n.id in imports and imports[n.id] not in PURE:
                return f"depends on {imports[n.id]}", calls
            if n.id in functions:
                calls.add(n.id)
            elif n.id in module_names and not n.id.isupper() and n.id not in imports:
                return f"reads the module variable {n.id}", calls
    return None, calls


def scan(src):
    """Every top-level function under src, callees before callers."""
    src = pathlib.Path(src).resolve()
    if not src.exists():
        fail(f"{src} does not exist")
    root = src.parent if src.is_file() else src
    files = [src] if src.is_file() else sorted(
        p for p in src.rglob("*.py")
        if not any(part.startswith(".") or part in ("tests", "test", "venv", "node_modules", "build", "dist")
                   for part in p.relative_to(root).parts[:-1])
        and not p.name.startswith("test_") and p.name not in ("setup.py", "conftest.py"))
    found = []
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError) as error:
            print(f"paint: skipped {path.name}: {error}", file=sys.stderr)
            continue
        parts = path.relative_to(root).with_suffix("").parts
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts) or "__init__"
        imports, module_names, functions = {}, set(), {}
        for n in tree.body:
            if isinstance(n, ast.Import):
                imports.update({(x.asname or x.name).split(".")[0]: x.name.split(".")[0] for x in n.names})
            elif isinstance(n, ast.ImportFrom):
                origin = "." * n.level + (n.module or "")
                imports.update({x.asname or x.name: origin.split(".")[0] or origin for x in n.names})
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions[n.name] = n
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                module_names |= {x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)}
        local = {}
        for name, node in functions.items():
            params, returns, reason = signature(node)
            calls = set()
            if isinstance(node, ast.AsyncFunctionDef):
                reason = "is a generator or coroutine"
            if not reason:
                reason, calls = body_problem(node, params, imports, module_names, functions)
            local[name] = dict(key=f"{module}.{name}", module=module, name=name, params=params, returns=returns,
                               reason=reason, calls=sorted(calls - {name}), line=node.lineno,
                               lines=node.end_lineno - node.lineno + 1)
        changed = True
        while changed:  # an unpaintable callee makes its callers unpaintable
            changed = False
            for f in local.values():
                bad = next((c for c in f["calls"] if local[c]["reason"]), None)
                if bad and not f["reason"]:
                    f["reason"], changed = f"calls {bad}, which can't be painted", True
        done = []
        def visit(name, trail=()):
            if name in done or name in trail:
                return
            for callee in local[name]["calls"]:
                visit(callee, trail + (name,))
            done.append(name)
        for name in local:
            visit(name)
        found += [local[n] for n in done]
    return found


# ---------- prime ----------

def namespace(module):
    ns = safe(re.sub(r"\W", "_", module).lower())
    return ns + "_" if ns in ("app", "std", "paint") else ns


def stub(f):
    params = ", ".join(f"{safe(p)}: {t}" for p, t in f["params"])
    return (f"\n// {f['key']}, line {f['line']} of the original\n"
            f"pub fn {safe(f['name'])}({params}) -> {f['returns']} fails {{ paint.Raise }} {{\n"
            f"    fail paint.Raise {{ kind: \"Unpainted\" }}\n}}\n")


def glue(functions):
    """app.blood: decode a request, call the port, encode the reply. Always regenerated."""
    out = ["// Generated by paint.py. Edits here are overwritten.", "namespace app", ""]
    for i, f in enumerate(functions):
        fields = ", ".join(f"a{n}: {t}" for n, (_, t) in enumerate(f["params"]))
        out += ["@derive(std.Json)", f"struct Args{i} {{ {fields} }}", ""]
    out += ["fn dispatch(op: str, body: str) -> str fails { paint.Raise, std.json.Bad } {"]
    for i, f in enumerate(functions):
        args = ", ".join(f"a.a{n}" for n in range(len(f["params"])))
        out += [f"    if op == \"{f['key']}\" {{", f"        let a: Args{i} = std.json.decode(body)?",
                f"        return std.json.encode({namespace(f['module'])}.{safe(f['name'])}({args})?)", "    }"]
    out += ["    fail paint.Raise { kind: \"UnknownFunction\" }", "}", "",
            "fn reply(line: str) -> str fails { std.json.Bad } {",
            "    let tab = line.find(\"\\t\") ?? 0",
            "    try {",
            "        let ok = dispatch(line[0..tab], line[tab + 1..line.len()])?",
            "        \"{\\\"ok\\\":$ok}\"",
            "    } catch {",
            "        paint.Raise { kind } => {",
            "            let text = std.json.encode(kind)",
            "            \"{\\\"error\\\":$text}\"",
            "        },",
            "        _ => ?,",
            "    }",
            "}", "",
            "pub fn main() needs { std.sys.Stdio }",
            "    fails { std.sys.IoError, std.Malformed, std.io.TooLong, std.json.Bad } {",
            "    let reader = std.io.StdinLineReader.new(std.io.Options.default())",
            "    while reader.next_line()? is .Some(line) {",
            "        std.sys.Stdio.write_out(\"${reply(line)?}\\n\")?",
            "    }",
            "}", ""]
    return "\n".join(out)


def write_port(port, functions):
    """Write glue and missing stubs. Existing function bodies are never touched."""
    src = port / "src"
    src.mkdir(parents=True, exist_ok=True)
    manifest = port / "package.blood"
    if not manifest.exists():
        manifest.write_text(f'Package {{ name: "painted", entry: "app.main", toolchain: "{VERSION}" }}\n')
    (src / "paint.blood").write_text(
        "// Generated by paint.py. Edits here are overwritten.\nnamespace paint\n\n"
        "// A Python exception: kind is its class name, such as ValueError.\n"
        "pub struct Raise { kind: str }\n")
    added, owners = 0, {}
    for f in functions:
        ns = namespace(f["module"])
        if owners.setdefault(ns, f["module"]) != f["module"]:
            fail(f"modules {owners[ns]} and {f['module']} both map to the Blood namespace {ns}")
        path = src / f"{ns}.blood"
        text = path.read_text(encoding="utf-8") if path.exists() else f"namespace {ns}\n"
        if not re.search(rf"^\s*(pub )?fn {re.escape(safe(f['name']))}\(", text, re.M):
            text += stub(f)
            added += 1
        path.write_text(text, encoding="utf-8")
    (src / "app.blood").write_text(glue(functions), encoding="utf-8")
    return added


# ---------- check ----------

WORDS = ["", " ", "a", "A", "0", "abc", "Hello World", "  two  spaces ", "tab\tand\nline", "a-b_c.d",
         "çğıöşü İ", "straße", "日本語", "🩸", "e\u0301", "\"quoted\\\"", "racecar", "-12", "3.14"]


def sample(kind, rng, domain, n):
    """One value of a Blood type. The first few calls return edge cases."""
    if kind.startswith("Vec<"):
        if domain and "length" in domain:
            low, high = domain["length"]
        else:
            low, high = 0, 8
        size = low if n == 0 else rng.randint(low, high)
        return [sample(kind[4:-1], rng, domain, 99 + rng.randrange(40)) for _ in range(size)]
    if kind.startswith("Option<"):
        return None if n % 5 == 0 else sample(kind[7:-1], rng, domain, n)
    if kind == "bool":
        return rng.random() < 0.5
    if domain and "values" in domain:
        return rng.choice(domain["values"])
    if kind == "i64":
        low, high = (domain or {}).get("range", (-1000, 1000))
        edges = [x for x in (0, 1, -1, 2, low, high) if low <= x <= high]
        return edges[n] if n < len(edges) else rng.randint(low, high)
    if kind == "f64":
        low, high = (domain or {}).get("range", (-1000.0, 1000.0))
        edges = [x for x in (0.0, 1.0, -1.0, 0.5, 0.1, float(low), float(high)) if low <= x <= high]
        return edges[n] if n < len(edges) else rng.uniform(low, high)
    if n < len(WORDS):
        return WORDS[n]
    return "".join(rng.choice("abcXYZ019 -_.,\t\n/çİß語🩸") for _ in range(rng.randint(0, 14)))


def cases(f, domains, count, seed):
    rng = random.Random(f"{seed}:{f['key']}")
    chosen, seen = [], set()
    for n in range(count * 4):
        if len(chosen) == count:
            break
        # Shift edge cases per argument so they meet each other in different pairs.
        args = [sample(t, rng, domains.get(p), n if i == 0 else (n * (i + 2) + i) % (count + 1))
                for i, (p, t) in enumerate(f["params"])]
        text = json.dumps(args)
        if text not in seen:
            seen.add(text)
            chosen.append(args)
    return chosen


def fits(value, kind):
    """Whether the original's own result can be written in the port's type."""
    if kind.startswith("Option<"):
        return value is None or fits(value, kind[7:-1])
    if kind.startswith("Vec<"):
        return isinstance(value, (list, tuple)) and all(fits(x, kind[4:-1]) for x in value)
    if kind == "i64":
        return type(value) is int and value in I64
    if kind == "f64":
        return type(value) in (int, float) and math.isfinite(value)
    return type(value) is {"str": str, "bool": bool}[kind]


def same(a, b, tolerance):
    if isinstance(a, (list, tuple)) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y, tolerance) for x, y in zip(a, b))
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b or (tolerance > 0 and math.isclose(a, b, rel_tol=tolerance, abs_tol=tolerance))
    return type(a) is type(b) and a == b


def oracle():
    """Child process: run the original on each request line."""
    channel = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # stray prints in the project must not corrupt replies
    root, requests = json.load(sys.stdin)
    sys.path.insert(0, root)
    for module, name, kind, args in requests:
        try:
            value = getattr(importlib.import_module(module), name)(*args)
            reply = {"ok": value} if fits(value, kind) else {"skip": repr(value)[:80]}
        except Exception as error:
            reply = {"error": type(error).__name__}
        channel.write(json.dumps(reply) + "\n")
        channel.flush()


def run_port(binary, f, inputs, timeout):
    """Replies from the port. A crash or hang is charged to the input that caused it."""
    replies = []
    while len(replies) < len(inputs):
        payload = "".join(f"{f['key']}\t" + json.dumps({f"a{i}": x for i, x in enumerate(args)},
                          ensure_ascii=False) + "\n" for args in inputs[len(replies):])
        try:
            done = subprocess.run([str(binary)], input=payload.encode(), capture_output=True, timeout=timeout)
            out, problem = done.stdout, "crashed: " + (done.stderr.decode(errors="replace").strip()[:200] or
                                                         f"exit {done.returncode}")
        except subprocess.TimeoutExpired as error:
            out, problem = error.stdout or b"", f"no reply in {timeout:g}s"
        lines = out.split(b"\n")[:-1]
        replies += [json.loads(line) for line in lines]
        if len(replies) < len(inputs):
            replies.append({"crash": problem})
            if sum("crash" in r for r in replies) >= 3:
                break  # enough evidence
    return replies


def judge(f, inputs, originals, replies, tolerance):
    """(status, detail)."""
    compared, outcomes, skipped = 0, set(), 0
    for args, want, got in zip(inputs, originals, replies):
        if got.get("error") == "Unpainted":
            return "bare", "not written yet"
        if "skip" in want:
            skipped += 1
            continue
        agree = "error" in want and want == got or \
            "ok" in want and "ok" in got and same(want["ok"], got["ok"], tolerance)
        if not agree:
            call = f"{f['name']}({', '.join(map(repr, args))})"
            return "wrong", f"{call}: original {json.dumps(want, ensure_ascii=False)}, " \
                            f"Blood {json.dumps(got, ensure_ascii=False)}"
        compared += 1
        outcomes.add(json.dumps(want))
    if compared < 16:
        return "weak", f"only {compared} usable inputs ({skipped} skipped); widen its domain"
    if len(outcomes) < 2:
        return "weak", f"every input gives {outcomes.pop()}; choose a better domain"
    note = f", {skipped} skipped (result doesn't fit the type)" if skipped else ""
    return "painted", f"{compared} inputs, {len(outcomes)} distinct results{note}"


COLORS = {"painted": "#d73441", "wrong": "#e8a33d", "weak": "#8f4a50", "bare": "#4a4442", "no": "#262120"}
INKS = {"painted": "#0d0b0b", "wrong": "#0d0b0b", "weak": "#faf7f5", "bare": "#faf7f5", "no": "#a09a97"}
LABELS = {"painted": "painted", "wrong": "differs", "weak": "too few inputs", "bare": "not written", "no": "can't be painted"}


def draw(rows, path):
    """An SVG wall: one block per function, wider for longer ones."""
    width, x, y, height, blocks = 860, 20, 74, 34, []
    for key, lines, status, detail in rows:
        name = key.rsplit(".", 1)[-1]
        w = max(len(name) * 7 + 14, min(240, lines * 9))
        if x + w > width - 20:
            x, y = 20, y + height + 6
        blocks.append(f'<g><title>{html.escape(f"{key}: {LABELS[status]}. {detail}")}</title>'
                      f'<rect x="{x}" y="{y}" width="{w}" height="{height}" rx="3" fill="{COLORS[status]}"/>'
                      f'<text x="{x + 6}" y="{y + 21}" font-size="11" fill="{INKS[status]}">{html.escape(name)}</text></g>')
        x += w + 6
    total = sum(r[1] for r in rows) or 1
    done = sum(r[1] for r in rows if r[2] == "painted")
    legend, lx = [], 20
    bottom = y + height + 30
    for status in COLORS:
        if any(r[2] == status for r in rows):
            legend.append(f'<rect x="{lx}" y="{bottom - 10}" width="11" height="11" rx="2" fill="{COLORS[status]}"/>'
                          f'<text x="{lx + 17}" y="{bottom}" font-size="12" fill="#a09a97">{LABELS[status]}</text>')
            lx += 40 + len(LABELS[status]) * 7
    path.write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {bottom + 20}" '
        f'font-family="ui-monospace, Menlo, Consolas, monospace" role="img">'
        f'<title>{done * 100 // total}% of function lines painted</title>'
        f'<rect width="100%" height="100%" rx="8" fill="#0d0b0b"/>'
        f'<text x="20" y="46" font-size="24" font-weight="700" fill="#d73441">{done * 100 // total}% painted</text>'
        f'<text x="{width - 20}" y="46" font-size="12" text-anchor="end" fill="#a09a97">'
        f'{done} of {total} function lines</text>' + "".join(blocks + legend) + "</svg>\n", encoding="utf-8")


def check(args):
    port = pathlib.Path(args.port).resolve()
    config_path = port / "paint.json"
    if not config_path.exists():
        fail(f"{config_path} is missing; run prime first")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    source = (port / config["source"]).resolve()
    everything = scan(source)
    functions = [f for f in everything if not f["reason"]]
    if not functions:
        fail("nothing to paint")
    write_port(port, functions)
    blood = os.environ.get("BLOOD", "blood")
    binary = port / "painted"
    binary.unlink(missing_ok=True)
    try:
        built = subprocess.run([blood, "build", "-o", str(binary)], cwd=port)
    except FileNotFoundError:
        fail("blood is not on PATH; see https://github.com/anomalyco/blood")
    if built.returncode or not binary.exists():
        fail("blood build failed")
    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(2**32)
    domains = config.get("domains", {})
    known = {f["key"]: {p for p, _ in f["params"]} for f in functions}
    for key, params in domains.items():
        if key not in known or set(params) - known[key]:
            fail(f"paint.json has a domain for an unknown function or argument: {key}")
    root = str(source.parent if source.is_file() else source)
    start, rows, problems = time.time(), [], 0
    for f in everything:
        if f["reason"]:
            rows.append((f["key"], f["lines"], "no", f["reason"]))
            continue
        inputs = cases(f, domains.get(f["key"], {}), args.cases, seed)
        request = json.dumps([root, [[f["module"], f["name"], f["returns"], x] for x in inputs]])
        try:
            out = subprocess.run([sys.executable, __file__, "_oracle"], input=request, encoding="utf-8",
                                 stdout=subprocess.PIPE, timeout=args.timeout).stdout
        except subprocess.TimeoutExpired:
            fail(f"the original {f['key']} took over {args.timeout:g}s; give it a smaller domain in paint.json")
        originals = [json.loads(line) for line in out.splitlines()]
        if len(originals) != len(inputs):
            fail(f"the original {f['key']} stopped its process")
        replies = run_port(binary, f, inputs, args.timeout)
        status, detail = judge(f, inputs, originals, replies, config.get("tolerance", 0))
        rows.append((f["key"], f["lines"], status, detail))
    marks = {"painted": "█", "wrong": "✗", "weak": "▒", "bare": "░", "no": "·"}
    for key, _, status, detail in rows:
        print(f"{marks[status]} {key:<32} {LABELS[status]:<17} {detail}")
    draw(rows, port / "map.svg")
    count = {s: sum(r[2] == s for r in rows) for s in COLORS}
    print(f"\n{count['painted']} painted, {count['wrong']} differ, {count['weak']} too few inputs, "
          f"{count['bare']} not written, {count['no']} can't be painted. Seed {seed}, {time.time() - start:.1f}s.")
    return 1 if count["wrong"] or count["weak"] or (args.all and count["bare"]) else 0


def main():
    if sys.argv[1:] == ["_oracle"]:
        return oracle()
    parser = argparse.ArgumentParser(prog="paint.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("scan", help="list paintable functions")
    p.add_argument("src")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("prime", help="write typed stubs and glue")
    p.add_argument("src")
    p.add_argument("port")
    p = sub.add_parser("check", help="build and compare with the original")
    p.add_argument("port")
    p.add_argument("--seed", type=int, help="repeat an earlier run")
    p.add_argument("--cases", type=int, default=300, help="inputs per function (default 300)")
    p.add_argument("--timeout", type=float, default=20, help="seconds per function (default 20)")
    p.add_argument("--all", action="store_true", help="also fail when a function isn't written")
    args = parser.parse_args()
    if args.command == "check":
        return check(args)
    found = scan(args.src)
    ready = [f for f in found if not f["reason"]]
    if args.command == "scan":
        if args.json:
            print(json.dumps(found, indent=1))
            return 0
        for f in found:
            kind = ", ".join(t for _, t in f["params"] or [])
            print(f"· {f['key']}: {f['reason']}" if f["reason"] else f"░ {f['key']}({kind}) -> {f['returns']}")
        print(f"\n{len(ready)} of {len(found)} functions can be painted.")
        return 0
    if not ready:
        fail("nothing to paint; scan shows why")
    port = pathlib.Path(args.port).resolve()
    added = write_port(port, ready)
    config = port / "paint.json"
    if not config.exists():
        relative = os.path.relpath(pathlib.Path(args.src).resolve(), port)
        config.write_text(json.dumps({"source": relative, "tolerance": 0, "domains": {}}, indent=2) + "\n")
    ignore = port / ".gitignore"
    if not ignore.exists():
        ignore.write_text(".blood/\npainted\n")
    print(f"Wrote {added} stubs for {len(ready)} functions in {port}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
