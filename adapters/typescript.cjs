// TypeScript adapter for paint2blood. See README.md for the protocol. Needs Node 20+.
//
// Uses the project's own `typescript` package, or fetches one into the work directory. The originals
// are compiled to CommonJS in the work directory, with a line added that exposes each function.
"use strict"
const fs = require("node:fs"), path = require("node:path"), os = require("node:os")
const { execFileSync } = require("node:child_process")
const Module = require("node:module")

const SKIP = new Set(["node_modules", "dist", "build", "coverage", "test", "tests", "__tests__", "vendor"])
const GLOBALS_BY_MEMBER = new Set(["Math", "Object", "Array", "Number", "String", "JSON", "Symbol", "Reflect"])

function fail(message) {
  console.error(message)
  process.exit(1)
}

function loadCompiler(src) {
  const cache = path.join(process.env.PAINT2BLOOD_CACHE ?? path.join(os.tmpdir(), "paint2blood"), "typescript")
  const usable = from => {
    try {
      const ts = require(require.resolve("typescript", { paths: [from] }))
      return ts.createProgram ? ts : undefined // TypeScript 7 has no JavaScript API
    } catch { return undefined }
  }
  const found = usable(src) ?? usable(cache)
  if (found) return found
  fs.mkdirSync(cache, { recursive: true })
  fs.writeFileSync(path.join(cache, "package.json"), '{"private":true}\n')
  try {
    execFileSync("npm", ["install", "--silent", "--no-audit", "--no-fund", "typescript@5.9"], { cwd: cache, stdio: ["ignore", 2, 2] })
  } catch { fail("couldn't install typescript 5.9; run npm install --save-dev typescript@5.9 in the project") }
  return usable(cache) ?? fail("typescript 5.9 was installed but can't be loaded")
}

function sources(src) {
  if (fs.statSync(src).isFile()) return [src]
  const out = []
  const walk = dir => {
    for (const e of fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => (a.name < b.name ? -1 : 1))) {
      const at = path.join(dir, e.name)
      if (e.isDirectory()) { if (!e.name.startsWith(".") && !SKIP.has(e.name)) walk(at) }
      else if (/\.[cm]?tsx?$/.test(e.name) && !/\.d\.[cm]?ts$|\.(test|spec|config)\.[cm]?tsx?$/.test(e.name)) out.push(at)
    }
  }
  walk(src)
  return out
}

/** The compiled project, with every top-level function in it. */
function load(src) {
  src = path.resolve(src)
  const ts = loadCompiler(fs.statSync(src).isFile() ? path.dirname(src) : src)
  const root = fs.statSync(src).isFile() ? path.dirname(src) : src
  const files = sources(src)
  let options = {}
  const config = ts.findConfigFile(root, ts.sys.fileExists)
  if (config) options = ts.parseJsonConfigFileContent(ts.readConfigFile(config, ts.sys.readFile).config, ts.sys, path.dirname(config)).options
  const program = ts.createProgram(files, { ...options, strict: true, noEmit: true, skipLibCheck: true, allowJs: false,
    target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.Preserve, moduleResolution: ts.ModuleResolutionKind.Bundler,
    allowImportingTsExtensions: true, composite: false, incremental: false, declaration: false })
  const checker = program.getTypeChecker()
  const functions = []
  const own = new Set(files.map(f => path.resolve(f)))
  for (const file of files) {
    const sf = program.getSourceFile(file)
    const module = path.relative(root, file).replace(/\.[cm]?tsx?$/, "").split(path.sep).join("/")
    for (const s of sf.statements) {
      if (ts.isFunctionDeclaration(s) && s.name && s.body) functions.push({ module, name: s.name.text, node: s, whole: s, sf })
      if (ts.isVariableStatement(s) && s.declarationList.flags & ts.NodeFlags.Const) {
        for (const d of s.declarationList.declarations) {
          if (ts.isIdentifier(d.name) && d.initializer && (ts.isArrowFunction(d.initializer) || ts.isFunctionExpression(d.initializer)))
            functions.push({ module, name: d.name.text, node: d.initializer, whole: s, sf })
        }
      }
    }
  }
  return { ts, root, files, program, checker, functions, own }
}

/** The Blood type for a TypeScript type, or "". */
function kind({ ts, checker }, type) {
  const F = ts.TypeFlags
  if (type.flags & F.Number) return "f64"
  if (type.flags & F.String) return "str"
  if (type.flags & F.Boolean) return "bool"
  if (type.isUnion()) {
    const rest = type.types.filter(t => !(t.flags & (F.Null | F.Undefined)))
    if (rest.length < type.types.length) {
      const inner = kindOfParts({ ts, checker }, rest)
      return inner && !inner.startsWith("Option<") ? `Option<${inner}>` : ""
    }
    return kindOfParts({ ts, checker }, rest)
  }
  if (checker.isArrayType(type)) {
    const inner = kind({ ts, checker }, checker.getTypeArguments(type)[0])
    return inner && `Vec<${inner}>`
  }
  return ""
}

function kindOfParts(c, parts) {
  const F = c.ts.TypeFlags
  if (parts.length === 1) return kind(c, parts[0])
  return parts.length === 2 && parts.every(t => t.flags & F.BooleanLiteral) ? "bool" : ""
}

/** A result may be a narrower type than an input: a union of literals is still a string or a number. */
function resultKind(c, type) {
  const F = c.ts.TypeFlags, parts = type.isUnion() ? type.types : [type]
  if (parts.every(t => t.flags & (F.StringLike))) return "str"
  if (parts.every(t => t.flags & (F.NumberLike))) return "f64"
  if (parts.every(t => t.flags & (F.BooleanLike))) return "bool"
  return kind(c, type)
}

const MUTATORS = new Set(["push", "pop", "shift", "unshift", "splice", "sort", "reverse", "fill", "copyWithin"])

/** What a body touches outside itself, in reading order. */
function uses(p, f) {
  const { ts, checker } = p, out = []
  const note = (what, name = "", origin = "") => out.push({ what, name, origin })
  const symbolOf = id => {
    let s = ts.isShorthandPropertyAssignment(id.parent) ? checker.getShorthandAssignmentValueSymbol(id.parent) : checker.getSymbolAtLocation(id)
    if (s && s.flags & ts.SymbolFlags.Alias) s = checker.getAliasedSymbol(s)
    return s
  }
  const inside = d => d.getSourceFile() === f.sf && d.pos >= f.node.pos && d.end <= f.node.end
  const base = e => {
    let deep = false
    while (ts.isPropertyAccessExpression(e) || ts.isElementAccessExpression(e) || ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e)) {
      if (ts.isPropertyAccessExpression(e) || ts.isElementAccessExpression(e)) deep = true
      e = e.expression
    }
    return [e, deep]
  }
  const written = target => {
    const [e, deep] = base(target)
    if (!ts.isIdentifier(e)) return
    const d = symbolOf(e)?.declarations?.[0]
    if (!d) return
    if (inside(d)) { if (deep && ts.isParameter(d) && d.parent === f.node) note("mutates", e.text) }
    else note("outer")
  }
  const visit = n => {
    if (ts.isTypeNode(n) && !ts.isExpressionWithTypeArguments(n)) return
    if (ts.isYieldExpression(n) || ts.isAwaitExpression(n)) note("generator")
    if (n.kind === ts.SyntaxKind.ThisKeyword) note("outer")
    if (n.kind === ts.SyntaxKind.ImportKeyword) note("import")
    if (ts.isBinaryExpression(n) && n.operatorToken.kind >= ts.SyntaxKind.FirstAssignment && n.operatorToken.kind <= ts.SyntaxKind.LastAssignment) written(n.left)
    if ((ts.isPrefixUnaryExpression(n) || ts.isPostfixUnaryExpression(n)) &&
      (n.operator === ts.SyntaxKind.PlusPlusToken || n.operator === ts.SyntaxKind.MinusMinusToken)) written(n.operand)
    if (ts.isDeleteExpression(n)) written(n.expression)
    if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && MUTATORS.has(n.expression.name.text)) written(n.expression)
    if (ts.isIdentifier(n)) reference(n)
    ts.forEachChild(n, visit)
  }
  const reference = id => {
    const up = id.parent
    if (ts.isPropertyAccessExpression(up) && up.name === id) return
    if ((ts.isPropertyAssignment(up) || ts.isMethodDeclaration(up) || ts.isBindingElement(up)) && (up.name === id || up.propertyName === id)) return
    if (id.text === "undefined") return
    const symbol = symbolOf(id), d = symbol?.valueDeclaration ?? symbol?.declarations?.[0]
    if (!d) return note("module", id.text, "an unknown name " + id.text)
    if (inside(d)) return
    const file = d.getSourceFile()
    if (p.program.isSourceFileDefaultLibrary(file) || /[\\/]node_modules[\\/]@types[\\/]node[\\/]/.test(file.fileName)) {
      const member = ts.isPropertyAccessExpression(up) && up.expression === id && GLOBALS_BY_MEMBER.has(id.text)
      return note("builtin", member ? `${id.text}.${up.name.text}` : id.text)
    }
    const target = p.functions.find(g => g.sf === file && (g.whole === d || g.node === d.initializer || g.node === d))
    if (target) return note("function", target.name, target.sf === f.sf ? "" : target.module)
    if (file !== f.sf) return note("module", id.text, p.own.has(path.resolve(file.fileName)) ? path.relative(p.root, file.fileName) : packageOf(file.fileName))
    const constant = ts.isVariableDeclaration(d) && d.parent.flags & ts.NodeFlags.Const && d.initializer && frozen(d.initializer)
    note(constant ? "constant" : "variable", id.text)
  }
  // A constant whose initializer is data. Nothing in the function writes to it, or `written` says so.
  const frozen = e => {
    if (ts.isAsExpression(e) || ts.isSatisfiesExpression(e) || ts.isParenthesizedExpression(e)) return frozen(e.expression)
    if (ts.isArrayLiteralExpression(e)) return e.elements.every(frozen)
    if (ts.isObjectLiteralExpression(e)) return e.properties.every(x => ts.isPropertyAssignment(x) && frozen(x.initializer))
    if (ts.isPrefixUnaryExpression(e)) return frozen(e.operand)
    if (ts.isBinaryExpression(e)) return frozen(e.left) && frozen(e.right)
    if (ts.isNewExpression(e)) return ["Set", "Map"].includes(e.expression.getText()) && (e.arguments ?? []).every(frozen)
    if (ts.isRegularExpressionLiteral(e)) return !/[gy][a-z]*$/.test(e.text) // those keep a position
    return ts.isLiteralExpression(e) || [ts.SyntaxKind.TrueKeyword, ts.SyntaxKind.FalseKeyword, ts.SyntaxKind.NullKeyword].includes(e.kind)
  }
  f.node.parameters.forEach(visit)
  visit(f.node.body)
  return out
}

function packageOf(file) {
  const at = file.lastIndexOf("node_modules/")
  if (at < 0) return path.basename(file)
  const parts = file.slice(at + 13).split("/")
  return parts[0].startsWith("@") ? parts.slice(0, 2).join("/") : parts[0]
}

function describe(p, f) {
  const { ts, checker } = p, node = f.node
  const signature = checker.getSignatureFromDeclaration(node)
  let trouble = ""
  if (node.typeParameters) trouble = "is generic"
  if (node.parameters.some(x => x.dotDotDotToken)) trouble = "takes a variable number of arguments"
  if (node.parameters.some(x => !ts.isIdentifier(x.name))) trouble = "takes a destructured argument"
  if (node.asteriskToken || node.modifiers?.some(m => m.kind === ts.SyntaxKind.AsyncKeyword)) trouble = "is a generator or coroutine"
  const line = f.sf.getLineAndCharacterOfPosition(f.whole.getStart()).line
  const params = node.parameters.map((x, i) => ({
    name: ts.isIdentifier(x.name) ? x.name.text : `arg${i}`, kind: kind(p, checker.getTypeAtLocation(x)) }))
  return { module: f.module, name: f.name, line: line + 1, lines: f.sf.getLineAndCharacterOfPosition(f.whole.end).line - line + 1,
    trouble, params, returns: resultKind(p, signature.getReturnType()), uses: uses(p, f) }
}

function facts(src) {
  const p = load(src)
  const skipped = p.files.filter(f => p.program.getSyntacticDiagnostics(p.program.getSourceFile(f)).length).map(f => path.relative(p.root, f) + ": syntax error")
  process.stdout.write(JSON.stringify({ root: path.resolve(src), functions: p.functions.map(f => describe(p, f)), skipped }))
}

function prepare(src, work) {
  const wanted = new Set(fs.readFileSync(0, "utf8").split("\n").filter(Boolean).map(l => { const f = JSON.parse(l); return f.module + "." + f.name }))
  const p = load(src), { ts, checker } = p, out = path.join(work, "js")
  fs.rmSync(out, { recursive: true, force: true })
  fs.mkdirSync(out, { recursive: true })
  const undefs = {} // which arguments spell "nothing" as undefined, not null
  for (const file of p.files) {
    const module = path.relative(p.root, file).replace(/\.[cm]?tsx?$/, "").split(path.sep).join("/")
    const mine = p.functions.filter(f => f.module === module && wanted.has(f.module + "." + f.name))
    for (const f of mine) {
      undefs[f.module + "." + f.name] = f.node.parameters.map(x => {
        const t = checker.getTypeAtLocation(x), parts = t.isUnion() ? t.types : [t]
        return !!x.questionToken || (parts.some(q => q.flags & ts.TypeFlags.Undefined) && !parts.some(q => q.flags & ts.TypeFlags.Null))
      })
    }
    const text = ts.transpileModule(fs.readFileSync(file, "utf8"), { fileName: file, compilerOptions: { module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022, esModuleInterop: true, jsx: ts.JsxEmit.ReactJSX } }).outputText
    const to = path.join(out, module + ".js")
    fs.mkdirSync(path.dirname(to), { recursive: true })
    fs.writeFileSync(to, `${text}\nexports.__paint2blood = { ${mine.map(f => f.name).join(", ")} };\n`)
  }
  fs.writeFileSync(path.join(out, "package.json"), '{"type":"commonjs"}\n')
  fs.writeFileSync(path.join(work, "undefs.json"), JSON.stringify(undefs))
}

function plain(v) {
  if (v === null || v === undefined || typeof v === "boolean") return true
  if (typeof v === "number") return Number.isFinite(v)
  if (typeof v === "string") return v.isWellFormed ? v.isWellFormed() : true
  return Array.isArray(v) && v.every(plain)
}

function opener(src, work) {
  const root = fs.statSync(src).isFile() ? path.dirname(path.resolve(src)) : path.resolve(src), out = path.join(work, "js")
  const resolve = Module._resolveFilename
  Module._resolveFilename = function (request, parent, ...rest) {
    if (request.startsWith(".")) request = request.replace(/\.[cm]?[jt]sx?$/, "")
    try { return resolve.call(this, request, parent, ...rest) } catch (error) {
      if (request.startsWith(".")) throw error
      return resolve.call(this, request, parent, false, { paths: [root] }) // packages come from the project
    }
  }
  const undefs = JSON.parse(fs.readFileSync(path.join(work, "undefs.json"), "utf8"))
  return r => {
    const call = require(path.join(out, r.module + ".js")).__paint2blood[r.name], none = undefs[r.module + "." + r.name]
    return [call, args => args.map((a, i) => (a === null && none[i] ? undefined : a))]
  }
}

function run(src, work) {
  const open = opener(src, work)
  console.log = console.info = console.debug = console.error
  for (const line of fs.readFileSync(0, "utf8").split("\n")) {
    if (!line) continue
    const r = JSON.parse(line)
    let reply
    try {
      const [call, shape] = open(r), value = call(...shape(r.args))
      reply = plain(value) ? { ok: value ?? null } : { skip: "not JSON" }
    } catch (error) { reply = { error: error?.constructor?.name ?? "thrown" } }
    fs.writeSync(1, JSON.stringify(reply) + "\n")
  }
}

function time(src, work) {
  const open = opener(src, work), requests = fs.readFileSync(0, "utf8").split("\n").filter(Boolean).map(l => JSON.parse(l))
  const [call, shape] = open(requests[0]), inputs = requests.map(r => shape(r.args)), kept = new Array(inputs.length)
  let best = Infinity
  const began = process.hrtime.bigint()
  for (let i = 0; i < 5 || process.hrtime.bigint() - began < 200_000_000n; i++) {
    const t = process.hrtime.bigint()
    for (let k = 0; k < inputs.length; k++) kept[k] = call(...inputs[k])
    best = Math.min(best, Number(process.hrtime.bigint() - t) / inputs.length)
  }
  fs.writeSync(1, JSON.stringify({ ns: best }) + "\n")
}

const trees = src => require("./typescript_trees.cjs").trees(load(src), { kind, resultKind })

const commands = { facts, prepare, run, time, trees }
const [command, ...args] = process.argv.slice(2)
if (!Object.hasOwn(commands, command)) fail("usage: facts SRC | prepare SRC WORK | run SRC WORK | time SRC WORK | trees SRC")
commands[command](...args)
