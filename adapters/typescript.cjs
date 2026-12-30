// TypeScript adapter for paint2blood. See README.md for the protocol. Needs Node 20+.
//
// Uses the project's own `typescript` package, or fetches one into the work directory. The originals
// are compiled to CommonJS in the work directory, with a line added that exposes each function.
"use strict"
const fs = require("node:fs"), path = require("node:path"), os = require("node:os")
const { execFileSync } = require("node:child_process")
const Module = require("node:module")
const { uncurry } = require("./typescript_curried.cjs"), { uniter } = require("./typescript_iterators.cjs"), { lister } = require("./typescript_lists.cjs"), { either } = require("./typescript_either.cjs"), { unclass, namesOf } = require("./typescript_classes.cjs")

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
      else if (/\.[cm]?tsx?$/.test(e.name) && !/\.d\.[cm]?ts$|\.(test|spec|config|bench)(-\w+)?\.[cm]?tsx?$/.test(e.name)) out.push(at)
    }
  }
  walk(src)
  return out
}

/** The file with a pattern for what `new RegExp` makes of fixed text, an array for the type of a list that has something in it or may be empty, and the global object by its name where a constant looks for it in several places. */
function withConstants(ts, sf, version) {
  const edits = [], bare = e => (ts.isParenthesizedExpression(e) || ts.isAsExpression(e) ? bare(e.expression) : e)
  const isGlobal = e => ts.isBinaryExpression(e) && e.operatorToken.kind === ts.SyntaxKind.BarBarToken
    ? isGlobal(bare(e.left)) : /^typeof globalThis === (['"])object\1 && globalThis$/.test(e.getText(sf))
  /** What names a pattern gives to parts of `on`, as declarations, and what is left for `...rest`; nothing when one has a default or a pattern in it. */
  const parts = (pattern, on, type) => {
    const out = [], said = x => x.getText(sf), gone = []
    for (const [i, x] of pattern.elements.entries()) {
      if (ts.isOmittedExpression(x)) continue
      if (!ts.isIdentifier(x.name) || x.initializer) return
      if (ts.isArrayBindingPattern(pattern)) { out.push(`${said(x.name)} = ${on}${x.dotDotDotToken ? `.slice(${i})` : `[${i}]`}`); continue }
      if (x.dotDotDotToken) { out.push(`${said(x.name)}${type ? `: ${type}` : ""} = { ...${on} }`); gone.push(...pattern.elements.filter(y => y !== x).map(y => `delete ${said(x.name)}${place(y)}`)); continue }
      if (x.propertyName && ts.isComputedPropertyName(x.propertyName) && !ts.isIdentifier(x.propertyName.expression) && !ts.isStringLiteralLike(x.propertyName.expression)) return
      out.push(`${said(x.name)} = ${on}${place(x)}`)
    }
    return out.length ? `const ${out.join(", ")};${gone.map(x => ` ${x};`).join("")}` : undefined
  }
  const place = x => (!x.propertyName ? `.${x.name.text}` : ts.isComputedPropertyName(x.propertyName) ? `[${x.propertyName.expression.getText(sf)}]` : ts.isIdentifier(x.propertyName) ? `.${x.propertyName.text}` : `[${x.propertyName.getText(sf)}]`)
  const visit = n => {
    let by
    // const { [key]: value, ...rest } = data
    if (ts.isVariableStatement(n) && n.declarationList.flags & ts.NodeFlags.Const && n.declarationList.declarations.length === 1) {
      const d = n.declarationList.declarations[0]
      const from = d.initializer && bare(d.initializer)
      if (ts.isObjectBindingPattern(d.name) && !d.type && from && ts.isIdentifier(from) && (from === d.initializer || d.name.elements.length > 1) && d.name.elements.some(x => x.dotDotDotToken || x.propertyName && ts.isComputedPropertyName(x.propertyName))) by = parts(d.name, from === d.initializer ? from.text : `(${d.initializer.getText(sf).replace(/\s+/g, " ")})`, ts.isAsExpression(d.initializer) && d.initializer.type.getText(sf).replace(/\s+/g, " "))
    }
    // A function that takes its list apart where it gets it.
    if (ts.isFunctionLike(n) && n.body && !n.parameters.some(x => /^arg\d/.test(x.name.getText(sf))) && n.parameters.some(x => ts.isArrayBindingPattern(x.name) && x.type && !x.initializer && !x.dotDotDotToken)) {
      const all = n.parameters.map((x, i) => (ts.isArrayBindingPattern(x.name) && x.type && !x.initializer && !x.dotDotDotToken ? [x, i, parts(x.name, `arg${i}`)] : [])).filter(x => x.length)
      if (all.every(x => x[2])) {
        for (const [x, i] of all) edits.push([x.name.getStart(sf), x.name.end, `arg${i}`])
        const first = all.map(x => x[2]).join(" "), start = n.body.getStart(sf)
        if (ts.isBlock(n.body)) edits.push([start + 1, start + 1, ` ${first}`])
        else edits.push([start, start, `{ ${first} return `], [n.body.end, n.body.end, " }"])
      }
    }
    if (ts.isNewExpression(n) && n.expression.getText(sf) === "RegExp" && [1, 2].includes(n.arguments?.length) && n.arguments.every(ts.isStringLiteralLike)) {
      try { by = String(new RegExp(...n.arguments.map(x => x.text))) } catch {}
    }
    // [T, ...T[]] and `T[] | []`: the port has no type for a list that is never empty.
    const text = x => x.getText(sf).replace(/\s+/g, " "), only = x => (ts.isParenthesizedTypeNode(x) || ts.isTypeOperatorNode(x) && x.operator === ts.SyntaxKind.ReadonlyKeyword ? only(x.type) : x)
    if (ts.isTupleTypeNode(n) && n.elements.length === 2 && n.elements.filter(ts.isRestTypeNode).length === 1) {
      const rest = n.elements.find(ts.isRestTypeNode), one = n.elements.find(x => x !== rest)
      if (ts.isArrayTypeNode(rest.type) && text(only(rest.type.elementType)) === text(only(one))) by = `(${text(one)})[]`
    }
    // Where it asks whether it has an array, a text is the other thing with a length and places.
    if (ts.isTypeReferenceNode(n) && ts.isParameter(n.parent) && /^ArrayLike<(any|unknown)>$/.test(text(n)) && n.parent.parent.body && new RegExp(`\\bisArray\\(${n.parent.name.getText(sf)}\\)`).test(n.parent.parent.body.getText(sf))) by = `string | readonly ${text(n.typeArguments[0])}[]`
    if (ts.isUnionTypeNode(n)) {
      const some = n.types.filter(x => !(ts.isTupleTypeNode(only(x)) && !only(x).elements.length))
      if (some.length === 1 && n.types.length > 1 && ts.isArrayTypeNode(only(some[0]))) by = text(some[0])
    }
    // What is under a name that an object doesn't have is undefined anyway. Not for an argument, where that could be there.
    // A bigint isn't taken, so of `number | bigint` the number is, and of lists of either those of numbers.
    if (ts.isUnionTypeNode(n) && !by && /\bbigint\b/.test(text(n))) {
      const rest = n.types.filter(x => !/\bbigint\b/.test(text(x))), big = n.types.filter(x => !rest.includes(x))
      if (big.every(x => rest.some(y => text(y) === text(x).replace(/\bbigint\b/g, "number")))) by = rest.map(text).join(" | ")
    }
    const isParameter = x => ts.isParameter(x) || !!x.parent && ts.isTypeNode(x.parent) && isParameter(x.parent) || ts.isTypeNode(x) && !!x.parent && ts.isParameter(x.parent)
    if (ts.isTypeReferenceNode(n) && n.typeName.getText(sf) === "Partial" && n.typeArguments?.length === 1 && /^Record<(PropertyKey|string|(keyof )?[A-Z]\w*)\s*,/.test(n.typeArguments[0].getText(sf)) && !isParameter(n)) by = text(n.typeArguments[0])
    if (ts.isVariableDeclaration(n) && n.initializer && ts.isBinaryExpression(bare(n.initializer)) && isGlobal(bare(n.initializer))) by = "globalThis"
    if (!by) return ts.forEachChild(n, visit)
    const at = ts.isVariableDeclaration(n) ? n.initializer : n, start = at.getStart(sf)
    edits.push([start, at.end, by + sf.text.slice(start, at.end).replace(/[^\n]/g, "")])
  }
  visit(sf)
  if (!edits.length) return sf
  let text = sf.text
  for (const [from, to, by] of edits.sort((a, b) => b[0] - a[0] || b[1] - a[1])) text = text.slice(0, from) + by + text.slice(to)
  return ts.createSourceFile(sf.fileName, text, version, true)
}

/** The function that a top-level statement declares, or each one that a `const` holds: [name, node]. */
function declaredIn(ts, s) {
  if (ts.isFunctionDeclaration(s) && s.name && s.body) return [[s.name.text, s]]
  if (!ts.isVariableStatement(s) || !(s.declarationList.flags & ts.NodeFlags.Const)) return []
  return s.declarationList.declarations.filter(d => ts.isIdentifier(d.name) && d.initializer && (ts.isArrowFunction(d.initializer) || ts.isFunctionExpression(d.initializer)))
    .map(d => [d.name.text, d.initializer])
}

/**
 * The file as the compiler should see it: a generic function is taken for one type, `number` when its constraints allow that, and
 * `string` for what a Set or Map has as its key, as numbers can't be one in a port.
 * The project's file stays as it is, and so does the code that runs.
 */
function withTypes(ts, sf, version, parsed, taken) {
  /** The declaration of a type of the project by its name, with its file. */
  const typeOf = (name, from = sf) => {
    for (const s of from.statements) {
      if (ts.isTypeAliasDeclaration(s) && s.name.text === name) return [s, from]
      const x = ts.isImportDeclaration(s) && s.moduleSpecifier.text.startsWith(".") && s.importClause?.namedBindings?.elements?.find(x => x.name.text === name)
      const next = x && parsed(path.resolve(path.dirname(from.fileName), s.moduleSpecifier.text.replace(/\.[cm]?js$/, "")))
      if (next) return typeOf((x.propertyName ?? x.name).text, next)
    }
    return []
  }
  // An interface of the project that is a list with lists like itself in it.
  const isNested = (name, from = sf) => {
    for (const s of from.statements) {
      if (ts.isInterfaceDeclaration(s) && s.name.text === name) return !s.members.length && !!s.heritageClauses?.some(h => /^extends (Array|ArrayLike)</.test(h.getText(from)))
      const x = ts.isImportDeclaration(s) && s.moduleSpecifier.text.startsWith(".") && s.importClause?.namedBindings?.elements?.find(x => x.name.text === name)
      const next = x && parsed(path.resolve(path.dirname(from.fileName), s.moduleSpecifier.text.replace(/\.[cm]?js$/, "")))
      if (next) return isNested((x.propertyName ?? x.name).text, next)
    }
    return false
  }
  const edits = [], K = ts.SyntaxKind, OBJECT = "Record<string, number>"
  const named = (n, name) => ts.isTypeReferenceNode(n) && ts.isIdentifier(n.typeName) && (name instanceof RegExp ? name.test(n.typeName.text) : n.typeName.text === name)
  const isKey = n => ts.isTypeOperatorNode(n) && n.operator === K.KeyOfKeyword || named(n, "ObjectKeys")
  const choose = (node, chosen) => {
    // Any object: one with any keys, and numbers in it.
    if (node && (node.kind === K.ObjectKeyword || named(node, "Record") && node.typeArguments?.length === 2 && choose(node.typeArguments[0], chosen) && choose(node.typeArguments[1], chosen) === "number")) return OBJECT
    if (node && isKey(node)) return chosen.get((node.type ?? node.typeArguments?.[0])?.typeName?.text) === OBJECT ? "string" : undefined
    if (!node || [K.UnknownKeyword, K.AnyKeyword, K.NumberKeyword].includes(node.kind)) return "number"
    if (node.kind === K.StringKeyword) return "string"
    if (node.kind === K.BooleanKeyword) return "boolean"
    if (ts.isTypeLiteralNode(node) && !node.members.length) return "number"
    if (ts.isParenthesizedTypeNode(node)) return choose(node.type, chosen)
    if (ts.isUnionTypeNode(node)) {
      const kinds = node.types.map(t => t.kind)
      if (kinds.includes(K.StringKeyword) && kinds.includes(K.SymbolKeyword)) return "string" // the key of an object
      return node.types.map(t => choose(t, chosen)).find(t => t === "number" || t === "string")
    }
    if (ts.isTypeOperatorNode(node) && node.operator === K.ReadonlyKeyword) return choose(node.type, chosen)
    const list = of => { const inner = choose(of, chosen); return inner && `${inner}[]` }
    if (ts.isArrayTypeNode(node)) return list(node.elementType)
    if (ts.isTypeReferenceNode(node) && ts.isIdentifier(node.typeName)) {
      const name = node.typeName.text
      if (["Array", "ReadonlyArray"].includes(name) && node.typeArguments?.length === 1) return list(node.typeArguments[0])
      if (name === "PropertyKey") return "string"
      if (chosen.has(name)) return chosen.get(name)
      // The project's own name for a list.
      const [d, from] = typeOf(name), of = d && (ts.isUnionTypeNode(d.type) ? d.type.types : [d.type]).map(n => (ts.isTypeOperatorNode(n) ? n.type : n)).filter(n => !(ts.isTupleTypeNode(n) && !n.elements.length))
      if (of?.length !== 1 || !ts.isArrayTypeNode(of[0])) return
      const item = of[0].elementType, i = (d.typeParameters ?? []).findIndex(t => t.name.text === item.getText(from))
      return list(i < 0 ? item : node.typeArguments?.[i])
    }
  }
  const settle = (name, f) => {
    const chosen = new Map(), keys = new Set()
    const look = n => {
      if (ts.isTypeReferenceNode(n) && /^(Readonly)?(Set|Map)$/.test(n.typeName.getText(sf)) && n.typeArguments?.[0]) keys.add(n.typeArguments[0].getText(sf))
      ts.forEachChild(n, look)
    }
    f.parameters.forEach(x => x.type && look(x.type))
    if (f.type) look(f.type)
    for (const t of f.typeParameters) if (keys.has(t.name.text) && !t.constraint) chosen.set(t.name.text, "string")
    for (let i = 0; i < f.typeParameters.length; i++) // one may ask for another that comes later
      for (const t of f.typeParameters) if (!chosen.get(t.name.text)) chosen.set(t.name.text, choose(t.constraint, chosen))
    // One whose keys or values the types of the function name is an object.
    const written = [...f.parameters.map(x => x.type), f.type, ...f.typeParameters.map(t => t.constraint)].filter(Boolean)
    // (T & S)[] is a list of what is in both lists.
    const inBoth = n => { let up = n.parent; while (ts.isParenthesizedTypeNode(up)) up = up.parent; return ts.isArrayTypeNode(up) && n.types.every(x => f.typeParameters.some(t => named(x, t.name.text))) }
    for (const t of f.typeParameters) {
      const name = t.name.text, is = n => named(n, name), says = n => ts.isTypeOperatorNode(n) && n.operator === K.KeyOfKeyword && is(n.type) || named(n, /^(Partial|Pick|Omit)$/) && is(n.typeArguments?.[0]) || ts.isIntersectionTypeNode(n) && n.types.some(is) && !inBoth(n) || !!ts.forEachChild(n, says)
      if (!["number", "unknown"].includes(chosen.get(name)) || t.constraint && !(ts.isTypeLiteralNode(t.constraint) && !t.constraint.members.length) || !written.some(says)) continue
      chosen.set(name, OBJECT)
      for (const k of f.typeParameters) if (k !== t && k.constraint && says(k.constraint)) chosen.set(k.name.text, "string")
    }
    if ([...chosen.values()].includes(undefined)) return
    // An argument or a result that is all of its type, and nothing else, can be anything.
    const spots = new Map()
    const count = n => { if (ts.isTypeReferenceNode(n) && ts.isIdentifier(n.typeName)) spots.set(n.typeName.text, (spots.get(n.typeName.text) ?? 0) + 1); ts.forEachChild(n, count) }
    for (const x of [...f.parameters.map(x => x.type), f.type]) if (x) count(x)
    const free = t => !t.constraint || ts.isTypeLiteralNode(t.constraint) && !t.constraint.members.length
    for (const t of f.typeParameters) if (chosen.get(t.name.text) !== OBJECT && free(t) && spots.get(t.name.text) === 1 && [...f.parameters.map(x => x.type), f.type && ts.isParenthesizedTypeNode(f.type) ? f.type.type : f.type].some(x => x && named(x, t.name.text))) chosen.set(t.name.text, "unknown")
    // The same goes for one that is asked what it is.
    const asked = n => {
      const x = ts.isTypeOfExpression(n) ? n.expression : ts.isCallExpression(n) && n.arguments.length === 1 && /^((Array\.)?isArray|isPlainObject)$/.test(n.expression.getText(sf)) ? n.arguments[0] : undefined
      const type = x && ts.isIdentifier(x) && f.parameters.find(y => y.name.getText(sf) === x.text)?.type
      return !!type && f.typeParameters.some(t => free(t) && named(type, t.name.text) && chosen.set(t.name.text, "unknown")) || !!ts.forEachChild(n, asked)
    }
    if (f.body) asked(f.body)
    // What is in a list with lists in it can be a list too.
    const nested = n => { if (named(n, /./) && n.typeArguments && isNested(n.typeName.text)) n.typeArguments.forEach(a => { if (chosen.has(a.typeName?.text)) chosen.set(a.typeName.text, "unknown") }); ts.forEachChild(n, nested) }
    f.parameters.forEach(x => x.type && nested(x.type))
    taken.set(`${path.resolve(sf.fileName)} ${name}`, chosen)
    const end = sf.text.indexOf(">", f.typeParameters.end) + 1, start = f.typeParameters.pos - 1
    edits.push([start, end, sf.text.slice(start, end).replace(/[^\n]/g, "")])
    const isObject = n => chosen.get(n?.typeName?.text) === OBJECT || !!n && named(n, /^(Partial|Readonly|Required|Pick|Omit)$/) && isObject(n.typeArguments?.[0])
    const visit = n => {
      const by = n.getStart() < end ? undefined : ts.isTypeReferenceNode(n) && ts.isIdentifier(n.typeName) && !n.typeArguments ? chosen.get(n.typeName.text)
        // What is made of such an object is one too, and T[K] is a number in it.
        : ts.isIndexedAccessTypeNode(n) && isObject(n.objectType) ? "number"
        : named(n, /^(Partial|Readonly|Required|Pick|Omit)$/) && isObject(n.typeArguments?.[0]) ? OBJECT
        : (ts.isTypeOperatorNode(n) && isObject(n.type) || named(n, "ObjectKeys") && isObject(n.typeArguments?.[0])) && isKey(n) ? "string"
        : [...chosen.values()].includes(OBJECT) && named(n, "Record") && n.typeArguments?.[1]?.kind === K.AnyKeyword ? OBJECT : undefined
      if (by) return void edits.push([n.getStart(), n.end, by])
      ts.forEachChild(n, visit)
    }
    visit(f)
  }
  /** Whether a name stands for a list, `IterableContainer`. */
  const isList = name => { const d = typeOf(name)[0]; return !!d && (ts.isUnionTypeNode(d.type) ? d.type.types : [d.type]).every(n => ts.isArrayTypeNode(ts.isTypeOperatorNode(n) ? n.type : n) || ts.isTupleTypeNode(ts.isTypeOperatorNode(n) ? n.type : n)) }
  const flat = n => n.getText().replace(/\s+/g, " ")
  const numbers = text => text.replace(/\b([A-Z]\w*)\b(?!\s*<)/g, (name, x) => (isList(x) ? "readonly number[]" : name)).replace(/\bunknown\b/g, "number")
  /** A function that hands what it doesn't know to one that it is given is taken for numbers, as a generic one is, unless it asks what it has. */
  const loosen = f => {
    const given = new Map()
    for (const x of f.parameters) {
      let type = x.type
      while (type && ts.isParenthesizedTypeNode(type)) type = type.type
      if (!type) continue
      // A list of anything that the function changes in place.
      if (ts.isArrayTypeNode(type) && type.elementType.kind === K.UnknownKeyword) given.set(type, "number[]")
      let text = "", made = type
      if (ts.isFunctionTypeNode(type)) text = flat(type)
      else if (ts.isTypeReferenceNode(type) && ts.isIdentifier(type.typeName)) {
        const [d] = typeOf(type.typeName.text)
        made = d?.type
        while (made && ts.isParenthesizedTypeNode(made)) made = made.type
        if (!made || !ts.isFunctionTypeNode(made)) continue
        const by = new Map((d.typeParameters ?? []).map((t, i) => [t.name.text, type.typeArguments?.[i] ? flat(type.typeArguments[i]) : t.default ? flat(t.default) : "unknown"]))
        text = flat(made).replace(/\b[A-Z]\w*\b/g, name => (by.has(name) ? `(${by.get(name)})` : name))
      } else continue
      if (made.parameters.length && numbers(text.slice(0, text.lastIndexOf("=>"))) !== text.slice(0, text.lastIndexOf("=>"))) given.set(type, numbers(text))
    }
    if (!given.size) return
    const asks = n => ts.isTypeOfExpression(n) || ts.isBinaryExpression(n) && n.operatorToken.kind === K.InstanceOfKeyword || ts.isCallExpression(n) && /^(Array\.)?is[A-Z]/.test(n.expression.getText()) && !f.parameters.some(x => x.name.getText() === n.expression.getText()) || !!ts.forEachChild(n, asks)
    if (asks(f.body)) return
    const visit = n => {
      // One that may also find nothing.
      if (n === f.type && n.kind === K.UnknownKeyword) return void edits.push([n.getStart(), n.end, ts.isArrowFunction(f) ? "(number | undefined)" : "number | undefined"])
      if (given.has(n)) return void edits.push([n.getStart(), n.end, given.get(n)])
      if (n.kind === K.UnknownKeyword) return void edits.push([n.getStart(), n.end, "number"])
      if (ts.isTypeReferenceNode(n) && ts.isIdentifier(n.typeName) && !n.typeArguments && isList(n.typeName.text)) return void edits.push([n.getStart(), n.end, "readonly number[]"])
      ts.forEachChild(n, visit)
    }
    visit(f)
  }
  for (const [name, f] of sf.statements.flatMap(s => declaredIn(ts, s))) {
    const before = edits.length
    attempt(() => (f.typeParameters ? settle(name, f) : loosen(f)), () => { edits.length = before })
  }
  if (!edits.length) return sf
  let text = sf.text
  for (const [from, to, by] of edits.sort((a, b) => b[0] - a[0])) text = text.slice(0, from) + by + text.slice(to)
  return ts.createSourceFile(sf.fileName, text, version, true)
}

/** What `make` gives, or `other()` when it fails, as with an expression that is too deep to go through. */
function attempt(make, other) {
  try { return make() } catch { return other() }
}

/** The compiled project, with every top-level function in it. `again`: the same project with other texts, as `copies` makes them. */
function load(src, again) {
  src = path.resolve(src)
  const ts = loadCompiler(fs.statSync(src).isFile() ? path.dirname(src) : src)
  const root = fs.statSync(src).isFile() ? path.dirname(src) : src
  const files = sources(src)
  let options = {}
  const config = ts.findConfigFile(root, ts.sys.fileExists)
  if (config) options = ts.parseJsonConfigFileContent(ts.readConfigFile(config, ts.sys.readFile).config, ts.sys, path.dirname(config)).options
  options = { ...options, strict: true, noEmit: true, skipLibCheck: true, allowJs: false,
    target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.Preserve, moduleResolution: ts.ModuleResolutionKind.Bundler,
    allowImportingTsExtensions: true, composite: false, incremental: false, declaration: false }
  const host = ts.createCompilerHost(options, true), read = host.readFile, given = new Set(files.map(f => path.resolve(f)))
  const unread = new Set(again?.unread)
  const parse = (name, text, version) => attempt(() => ts.createSourceFile(name, text, version, true), () => { unread.add(path.resolve(name)); return ts.createSourceFile(name, "", version, true) })
  const written = new Map(), split = new Map(), iterators = new Map(), listed = new Map(), eithers = new Map(), classes = new Map()
  /** A file of the project as it is written, also for its path without the ending. */
  const parsed = name => {
    const file = [name, name + ".ts", name + ".tsx", name + ".mts", name + ".cts", path.join(name, "index.ts")].find(f => given.has(f))
    if (file && !written.has(file)) written.set(file, parse(file, read(file), options.target))
    return written.get(file)
  }
  // The classes that a type or a `new` names. Their objects are handed around, so their methods take them whole.
  const used = new Map()
  if (files.some(f => /\bclass\s/.test(read(f) ?? ""))) for (const f of files) attempt(() => namesOf(ts, parsed(path.resolve(f)), used), () => {})
  const generic = new Map(), chosen = new Map()
  if (again) for (const [all, before] of [[split, again.split], [iterators, again.iterators], [listed, again.listed], [eithers, again.eithers], [classes, again.classes], [generic, again.generic], [chosen, again.chosen]]) before.forEach((v, k) => all.set(k, v))
  host.getSourceFile = (name, version) => {
    if (again) {
      const old = again.program.getSourceFile(name), text = again.texts.get(path.resolve(name))
      return text === undefined || text === old?.text ? old ?? ts.createSourceFile(name, read(name) ?? "", version, true) : ts.createSourceFile(name, text, version, true)
    }
    const text = read(name)
    if (text === undefined) return
    const first = parse(name, text, version), sf = given.has(path.resolve(name)) && /\bRegExp\(|\bglobalThis\b|\[\s*\]|\[[^\]]*\.\.\.|\bPartial<Record<|\bbigint\b|\bconst\s*\{|[(,]\s*\[/.test(text) ? attempt(() => withConstants(ts, first, version), () => first) : first
    if (!given.has(path.resolve(name))) return sf
    // As it stands when it can't be read any more after a change.
    const changed = (from, to) => { const next = ts.createSourceFile(name, to, version, true); return next.parseDiagnostics.length ? from : next }
    const loose = attempt(() => unclass(ts, sf, used, parsed), () => ({ methods: new Map(), left: [] })), free = loose.methods.size ? changed(sf, loose.text) : sf
    classes.set(path.resolve(name), free === sf ? { ...loose, methods: new Map() } : loose)
    // Not methods: a function that one gives back sees what happens to its object later.
    const both = attempt(() => either(ts, free, declaredIn, parsed), () => ({ found: new Set() })), taken = both.found.size ? changed(free, both.text) : free
    eithers.set(path.resolve(name), taken === free ? new Set() : both.found)
    const one = attempt(() => uncurry(ts, taken, (ts, s) => declaredIn(ts, s).filter(([x]) => !loose.methods.has(x)), parsed), () => ({ split: new Map() })), flat = one.split.size ? changed(taken, one.text) : taken
    split.set(path.resolve(name), flat === taken ? new Map() : one.split)
    const whole = attempt(() => lister(ts, flat, declaredIn, parsed), () => ({ found: new Set() })), full = whole.found.size ? changed(flat, whole.text) : flat
    listed.set(path.resolve(name), full === flat ? new Set() : whole.found)
    const plain = attempt(() => uniter(ts, full, declaredIn), () => ({ found: new Map() })), last = plain.found.size ? changed(full, plain.text) : full
    iterators.set(path.resolve(name), last === full ? new Map() : plain.found)
    generic.set(path.resolve(name), last)
    return withTypes(ts, last, version, parsed, chosen)
  }
  const program = ts.createProgram(files, options, host, again?.program)
  const checker = program.getTypeChecker()
  const functions = [], left = []
  const own = new Set(files.map(f => path.resolve(f)))
  for (const file of files) {
    const sf = program.getSourceFile(file)
    const module = moduleOf(root, file)
    left.push(...classes.get(path.resolve(file)).left.map(x => ({ module, ...x })))
    for (const s of sf.statements) {
      for (const [name, node] of declaredIn(ts, s)) functions.push({ module, name, node, whole: s, sf, split: split.get(path.resolve(file)).get(name), iterators: iterators.get(path.resolve(file)).get(name), listed: listed.get(path.resolve(file)).has(name), either: eithers.get(path.resolve(file)).has(name), method: classes.get(path.resolve(file)).methods.get(name) })
    }
  }
  const p = { ts, root, files, program, checker, functions, left, own, classes, unread, split, iterators, listed, eithers, generic, chosen, declaredIn, texts: again?.texts ?? new Map(), born: again?.born ?? new Map(), shared: again?.shared ?? new Set(), objects: new Map(), named: new Map(), shapes: {} }
  // Types get their names in the same order each time.
  functions.forEach(f => signatureOf(p, f))
  return p
}

/**
 * What a function is handed where it takes one: the same as in helpers/src/given.blood. None makes a string from a string, since Blood
 * can't tell that such a function in a field doesn't give back its argument.
 */
const GIVEN = {
  "fn(f64) -> f64": { half: x => x / 2, bowl: x => x * x - 2, down: x => 3 - x, tens: x => Math.floor(x / 10), place: x => x >= 0 && x < 5 ? Math.floor(x) : 0 },
  "fn(f64) -> str": { size: x => x < 0 ? "b" : x < 10 ? "10" : "2", part: x => Math.floor(x) === x ? "whole" : "part" },
  "fn(f64) -> bool": { above: x => x > 3, whole: x => Math.floor(x) === x, below: x => x < 20 },
  "fn(str) -> f64": { length: x => x.length, marked: x => x.includes("a") ? 1 : -1 },
  "fn(str) -> bool": { some: x => x !== "", marked: x => x.includes("a") },
  "fn(bool) -> f64": { one: x => x ? 1 : 0 },
  "fn(bool) -> str": { word: x => x ? "yes" : "no" },
  "fn(bool) -> bool": { not: x => !x, same: x => x },
  "fn(f64, f64) -> f64": { sum: (x, y) => x + y, least: (x, y) => x < y ? x : y, after: (x, y) => x - y, half: (x, y) => x / 2, before: (x, y) => y - x, tens: (x, y) => Math.floor(x / 10) - Math.floor(y / 10) },
  "fn(f64, f64) -> str": { size: (x, y) => x < 0 ? "b" : x < 10 ? "10" : "2", later: (x, y) => y > 2 ? "1" : "a" },
  "fn(f64, f64) -> bool": { less: (x, y) => x < y, near: (x, y) => x - y < 5 && y - x < 5, above: (x, y) => x > 3 },
  "fn(str, f64) -> f64": { length: (x, y) => x.length, place: (x, y) => y },
  "fn(str, f64) -> bool": { marked: (x, y) => x.includes("a"), early: (x, y) => y < 2 },
  "fn(f64, str) -> f64": { more: (x, y) => x + y.length, half: (x, y) => x / 2 },
  "fn(f64, str) -> bool": { above: (x, y) => x > 3, marked: (x, y) => y.includes("a") },
  "fn(str, str) -> f64": { lengths: (x, y) => x.length - y.length },
  "fn(str, str) -> bool": { same: (x, y) => x === y, marked: (x, y) => x.includes("a") },
  "fn(f64, f64, f64) -> f64": { sum: (x, y, z) => x + y - z, least: (x, y, z) => x < y ? x : y },
  "fn(f64, f64, f64) -> bool": { less: (x, y, z) => x < y, near: (x, y, z) => x - y < 5 && z < 9 },
  "fn(f64, f64, f64) -> str": { size: (x, y, z) => x < z ? "b" : "2" },
}

/** Those that a sort can go by, and which of them nothing else gets. */
const ORDERS = { "fn(f64, f64) -> f64": ["after", "before", "tens"], "fn(str, str) -> f64": ["lengths"] }, ONLY = new Set(["before", "tens"])

const isKey = (ts, type) => type.types.length === 3 && [ts.TypeFlags.String, ts.TypeFlags.Number, ts.TypeFlags.ESSymbol].every(flag => type.types.some(t => t.flags & flag))

/**
 * A function that is handed over. The last arguments may be more than it can take, such as the array that is gone over: a function in
 * JavaScript may leave those out.
 */
function describeFunction(c, type) {
  const { ts, checker } = c.p, F = ts.TypeFlags, calls = type.getCallSignatures()
  if (calls.length !== 1 || type.getConstructSignatures().length || checker.getPropertiesOfType(type).length || calls[0].typeParameters?.length) return
  const simple = (t, result) => {
    // One that may give undefined can be one that never does.
    if (result && t.isUnion() && t.types.some(x => x.flags & F.Undefined)) t = checker.getNonNullableType(t)
    const parts = t.isUnion() ? t.types : [t]
    // Not one that gives nothing: no result shows whether it was called with the right values.
    if (t.flags & F.Unknown) return "f64"
    if (parts.every(x => x.flags & F.NumberLike)) return "f64"
    if (parts.every(x => x.flags & F.BooleanLike)) return "bool"
    // The key of an object
    if (parts.every(x => x.flags & F.StringLike) || (t.isUnion() && isKey(ts, t))) return "str"
  }
  const params = calls[0].parameters.map(s => (s.valueDeclaration?.dotDotDotToken ? undefined : simple(checker.getTypeOfSymbolAtLocation(s, c.node))))
  const end = params.includes(undefined) ? params.indexOf(undefined) : params.length, back = simple(calls[0].getReturnType(), true)
  // Not by leaving out what comes before something it could take.
  if (!back || params.slice(end).some(Boolean)) return
  for (let n = Math.min(end, 3); n > 0; n--) {
    const kind = `fn(${params.slice(0, n).join(", ")}) -> ${back}`
    if (GIVEN[kind]) return { kind: `${kind}{${Object.keys(GIVEN[kind]).filter(x => !ORDERS[kind]?.includes(x) || !ONLY.has(x)).map(x => JSON.stringify(x)).join(", ")}}`, shape: { is: "function", of: kind } }
  }
}

/** What else a value of any type can be here: one of these, told only by what it is. */
const OTHERS = { function: () => () => {}, symbol: () => Symbol(), Map: () => new Map(), Set: () => new Set(), WeakMap: () => new WeakMap(), WeakSet: () => new WeakSet(), Date: () => new Date(0), RegExp: () => /x/,
  Error: () => new Error(), Promise: () => Promise.resolve(), ArrayBuffer: () => new ArrayBuffer(0), Uint8Array: () => new Uint8Array() }
/** `unknown` and `any`, as a union in the port. */
const ANY = { shape: { is: "any" }, kind: `js.Value{Undefined{}, Null{}, Flag{f0: bool}, Number{f0: f64}, Text{f0: str}, Items{f0: Vec<js.Value>}, Object{f0: Map<str, js.Value>}, Other{f0: str{${Object.keys(OTHERS).map(x => JSON.stringify(x)).join(", ")}}}}` }

/** What a union of different types can be, such as `string | string[]`: a value of any type that is one of these. Nothing for any other type. */
function mixed(p, type, given = false) {
  const { ts, checker } = p, F = ts.TypeFlags
  // `object`, with or without null: what is in it can be anything.
  if ([type, ...(type.types ?? [])].some(t => t.flags & F.NonPrimitive)) return ANY
  // A list with lists like itself in it, as lodash writes one: an interface with nothing but a length and places.
  const nested = t => t.flags & F.Object && t.symbol?.flags & ts.SymbolFlags.Interface && p.own.has(path.resolve(t.symbol.declarations[0].getSourceFile().fileName)) &&
    checker.getIndexInfosOfType(t).some(x => x.keyType.flags & F.Number) && checker.getPropertiesOfType(t).every(x => x.name === "length")
  const all = type.types ?? [type]
  if (all.some(nested)) return { ...ANY, kind: `js.Value{${[...(all.some(t => t.flags & F.Undefined) ? ["Undefined{}"] : []), ...(all.some(t => t.flags & F.Null) ? ["Null{}"] : []), "Items{f0: Vec<js.Value>}"].join(", ")}}` }
  if (!type.isUnion() || isKey(ts, type)) return
  const kinds = new Set(type.types.filter(t => !(t.flags & (F.Null | F.Undefined))).map(t => (t.flags & F.BooleanLike ? "b" : t.flags & F.NumberLike ? "n" : t.flags & F.StringLike ? "s" : t.flags & F.ESSymbolLike ? "y" : t)))
  const kind = kinds.size > 1 && someOf(p, [type], 0, given)
  return kind ? { ...ANY, kind } : undefined
}
const SIMPLEST = { Undefined: "Undefined{}", Null: "Null{}", Flag: "Flag{f0: bool}", Number: "Number{f0: f64}", Text: "Text{f0: str}" }
/** The kind of a value that is of one of these types, or "". Types that go on for ever, such as `type Deep = string | Deep[]`, have none. */
function someOf(p, types, depth = 0, given = false) {
  if (depth > 6) return ""
  const { ts, checker } = p, F = ts.TypeFlags, found = new Set(), others = new Set(), items = [], values = []
  // number | { end: number; step: number }: an argument has all of them, as whoever calls it has to give them.
  let whole = ""
  const lib = t => t.symbol?.declarations?.some(d => p.program.isSourceFileDefaultLibrary(d.getSourceFile()) && ts.isInterfaceDeclaration(d))
  const add = t => {
    if (t.isUnion()) return t.types.every(add)
    if (t.flags & (F.Any | F.Unknown | F.NonPrimitive)) { found.add("everything"); return t.intrinsicName !== "error" }
    const is = t.flags & F.Undefined ? "Undefined" : t.flags & F.Null ? "Null" : t.flags & F.BooleanLike ? "Flag" : t.flags & F.NumberLike ? "Number" : t.flags & F.StringLike ? "Text" : ""
    if (is) return !!found.add(is)
    if (t.flags & F.ESSymbolLike) return !!others.add("symbol")
    if (!(t.flags & F.Object)) return false
    if (t.getCallSignatures().length) return !checker.getPropertiesOfType(t).length && !!others.add("function")
    if (checker.isArrayType(t) || t.symbol?.name === "ArrayLike" && lib(t)) return items.push(checker.getTypeArguments(t)[0]) > 0
    if (checker.isTupleType(t)) return items.push(...checker.getTypeArguments(t)) > 0
    const table = checker.getIndexInfosOfType(t)
    if (table.length && !checker.getPropertiesOfType(t).length) return values.push(...table.map(x => x.type)) > 0
    const kinds = checker.getPropertiesOfType(t).map(x => [x.name, checker.getTypeOfSymbol(x).flags & F.Number ? "Number" : checker.getTypeOfSymbol(x).flags & F.String ? "Text" : ""])
    if (given && !depth && !values.length && kinds.length && kinds.every(x => x[1])) whole = `Object{f0: (${kinds.map(([name, is]) => `(str{${JSON.stringify(name)}}, js.Value{${SIMPLEST[is]}})`).join(", ")})}`
    // Any other object: what is in it is left open.
    return !lib(t) && values.push(undefined) > 0
  }
  if (!types.every(t => t && add(t))) return types.includes(undefined) ? ANY.kind : ""
  if (found.has("everything")) return ANY.kind
  const [item, value] = [items, values].map(all => (all.length ? someOf(p, all, depth + 1) : "-"))
  if (!item || !value) return ""
  return `js.Value{${[...Object.keys(SIMPLEST).filter(x => found.has(x)).map(x => SIMPLEST[x]), ...(items.length ? [`Items{f0: Vec<${item}>}`] : []), ...(values.length ? [values.length === 1 && whole || `Object{f0: Map<str, ${value}>}`] : []),
    ...(others.size ? [`Other{f0: str{${[...others].sort().map(x => JSON.stringify(x)).join(", ")}}}`] : [])].join(", ")}}`
}
/** What an object has under any name. `Record<PropertyKey, T>` says that for texts, numbers and symbols, which are all texts in a port. */
function tableOf({ ts, checker }, type) {
  const all = checker.getIndexInfosOfType(type), text = all.find(x => x.keyType.flags & ts.TypeFlags.String)
  return text && all.every(x => x.type === text.type) ? [text] : all
}
/** Whether all that a function does with an argument is to sort by it, also in one that it hands it to. What a sort gives by a function that contradicts itself is left open. */
function sorts(p, f, x, seen = new Set()) {
  const { ts, checker } = p, s = ts.isIdentifier(x.name) && checker.getSymbolAtLocation(x.name)
  if (!s || seen.has(x) || !checker.getNonNullableType(checker.getTypeAtLocation(x)).getCallSignatures().length) return false
  seen.add(x)
  let uses = 0, by = 0
  const look = n => {
    if (ts.isIdentifier(n) && n !== x.name && checker.getSymbolAtLocation(n) === s) {
      uses++
      const call = n.parent
      if (ts.isCallExpression(call) && call.arguments.includes(n)) {
        if (ts.isPropertyAccessExpression(call.expression) && /^(sort|toSorted)$/.test(call.expression.name.text)) by++
        else if (ts.isIdentifier(call.expression)) {
          const to = checker.getSymbolAtLocation(call.expression), d = to && declarationOf(to.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(to) : to), g = d && p.functions.find(g => g.whole === d || g.node === d || ts.isVariableDeclaration(d) && g.node === d.initializer), y = g?.node.parameters[call.arguments.indexOf(n)]
          if (y && attempt(() => sorts(p, g, y, seen), () => false)) by++
        }
      }
    }
    ts.forEachChild(n, look)
  }
  look(f.node.body)
  return uses > 0 && uses === by
}
/** Whether an argument is a key of an object and the function asks which type it has. Any other key is a string in a port. */
function sortsKeys({ ts, checker }, f, x) {
  const type = checker.getTypeAtLocation(x)
  let asks = false
  const look = n => { if (ts.isTypeOfExpression(n) && n.expression.getText() === x.name.getText()) asks = true; ts.forEachChild(n, look) }
  if (type.isUnion() && isKey(ts, type)) look(f.node.body)
  return asks
}

const PLAIN = /^[\w./$-]+$/

/**
 * What a TypeScript type is: its `kind`, as README.md spells it, and a `shape` that `build` and `flat` follow.
 * Undefined when nothing fits. `c` has the compiler, the project, the function's module, whether this is a
 * result, and the types being described, because one that contains itself has no kind. `name` is for an object type without one.
 */
function describeType(c, type, name) {
  const { ts, checker } = c.p, F = ts.TypeFlags, leaf = kind => ({ kind, shape: { is: "leaf" } })
  // The key of an object, taken for a string.
  if (type.isUnion() && isKey(ts, type)) return leaf("str")
  // Not a type that couldn't be found.
  if (type.flags & (F.Any | F.Unknown)) return type.intrinsicName === "error" ? undefined : ANY
  const several = mixed(c.p, type, !c.result)
  if (several) return several
  const all = type.isUnion() ? type.types : [type], parts = all.filter(t => !(t.flags & (F.Null | F.Undefined)))
  if (!parts.length) return
  if (parts.length < all.length) {
    const inner = describeParts(c, parts, name)
    // Inside itself a type is only named, behind a pointer.
    if (inner?.shape.is === "again") inner.kind = `Box<${inner.kind}>`
    const none = all.some(t => t.flags & F.Null) ? null : undefined
    return inner && inner.shape.is !== "maybe" ? { kind: `Option<${inner.kind}>`, shape: { is: "maybe", of: inner.shape, undefined: none === undefined } } : undefined
  }
  if (type.isUnion()) return describeParts(c, parts, name)
  if (type.flags & F.Number) return leaf("f64")
  if (type.flags & F.String) return leaf("str")
  if (type.flags & F.Boolean) return leaf("bool")
  if (type.flags & F.ESSymbolLike) return { ...ANY, kind: someOf(c.p, [type]) }
  const both = type.flags & F.Intersection && !checker.getPropertiesOfType(type).length && tableOf(c.p, type)
  if (!(type.flags & F.Object) && both?.length !== 1) return
  if (c.open.includes(type)) { const known = c.p.objects.get(type); return known && { kind: known.name, shape: { is: "again", name: known.name } } }
  c = { ...c, open: [...c.open, type] }
  if (checker.isArrayType(type)) {
    const inner = describeType(c, checker.getTypeArguments(type)[0], name + "Item")
    return inner && { kind: `Vec<${inner.kind}>`, shape: { is: "list", of: inner.shape } }
  }
  if (checker.isTupleType(type)) {
    const inner = checker.getTypeArguments(type).map((t, i) => describeType(c, t, name + i))
    if (inner.length < 2 || !inner.every(Boolean) || type.target.elementFlags.some(f => f !== ts.ElementFlags.Required)) return
    return { kind: `(${inner.map(x => x.kind).join(", ")})`, shape: { is: "tuple", parts: inner.map(x => x.shape) } }
  }
  const table = (is, key, value) => {
    const inner = key.flags & F.String ? describeType(c, value, name + "Value") : undefined
    return inner && { kind: `Map<str, ${inner.kind}>`, shape: { is, of: inner.shape } }
  }
  const declared = s => s?.declarations?.some(d => c.p.own.has(path.resolve(d.getSourceFile().fileName)))
  if (/^(ArrayLike|Iterable)$/.test(type.symbol?.name) && !declared(type.symbol) && !(c.result && type.symbol.name === "Iterable")) {
    const inner = describeType(c, checker.getTypeArguments(type)[0], name + "Item")
    return inner && { kind: `Vec<${inner.kind}>`, shape: { is: "list", of: inner.shape } }
  }
  if (["Set", "ReadonlySet"].includes(type.symbol?.name) && !declared(type.symbol)) return checker.getTypeArguments(type)[0].flags & F.String ? { kind: "Set<str>", shape: { is: "set" } } : undefined
  if (["Map", "ReadonlyMap"].includes(type.symbol?.name) && !declared(type.symbol)) return table("map", ...checker.getTypeArguments(type))
  if (type.getCallSignatures().length && (!c.result || c.field)) return describeFunction(c, type)
  const isClass = type.symbol?.flags & ts.SymbolFlags.Class && declared(type.symbol)
  const own = isClass ? c.p.classes.get(path.resolve(type.symbol.declarations[0].getSourceFile().fileName))?.known.get(type.symbol.name) : undefined
  const fields = own ? own.map(x => checker.getPropertyOfType(type, x)) : checker.getPropertiesOfType(type), indexes = tableOf(c.p, type)
  if (indexes.length === 1 && !fields.length) return table("dict", indexes[0].keyType, indexes[0].type)
  if (indexes.length || !fields.length || !fields.every(Boolean) || type.symbol?.flags & ts.SymbolFlags.Class && !own) return
  if (type.getCallSignatures().length || type.getConstructSignatures().length) return
  // Types such as Error and Date have only simple fields, but aren't only their fields.
  if (fields.some(s => s.declarations?.length && !declared(s) || !/^[A-Za-z_$][\w$]*$/.test(s.name) || s.name === "__proto__")) return
  let module = c.module
  const given = !type.aliasTypeArguments && declared(type.aliasSymbol) ? type.aliasSymbol
    : type.symbol?.flags & ts.SymbolFlags.Interface && !checker.getTypeArguments(type).length ? type.symbol : own ? type.symbol : undefined
  // A generic one that contains itself needs one name everywhere: that of the first type it is taken for.
  const known = given ?? [type.aliasSymbol, type.symbol].find(s => declared(s) && s.flags & (ts.SymbolFlags.Interface | ts.SymbolFlags.TypeAlias))
  if (known && (given || recursive(c, type))) {
    name = known.name
    module = moduleOf(c.p.root, known.declarations.find(d => c.p.own.has(path.resolve(d.getSourceFile().fileName))).getSourceFile().fileName)
    const full = `${module}.${name}`
    if (!c.p.named.has(full)) c.p.named.set(full, type)
    if (c.p.named.get(full) !== type && (own || !given)) return
  }
  if (!PLAIN.test(module + name)) return
  const before = c.p.objects.get(type)
  c.p.objects.set(type, { name: `${module}.${name}`, fields: fields.map(s => s.name) })
  const inner = fields.map(s => describeType(own ? { ...c, field: true } : c, fieldType(c.p, s, c.node), name + capital(s.name)))
  if (!inner.every(x => x && x.shape.is !== "again")) { if (!before) c.p.objects.delete(type); return }
  const shape = { is: "record", ...(own ? { type: name, module } : {}),
    fields: fields.map((s, i) => ({ name: s.name, optional: !!(s.flags & ts.SymbolFlags.Optional), of: inner[i].shape })) }
  c.p.shapes[`${module}.${name}`] = shape
  return { shape, kind: `${module}.${name}{${fields.map((s, i) => `${s.name}: ${inner[i].kind}`).join(", ")}}` }
}

/** What a field can hold: `readonly n = 1` isn't only 1 in a port. */
const fieldType = ({ checker }, s, node) => { const t = checker.getTypeOfSymbolAtLocation(s, node); return t.isUnion() ? t : checker.getBaseTypeOfLiteralType(t) }

/** Whether a type leads back to itself. */
function recursive({ p: { ts, checker }, node }, type) {
  const seen = new Set()
  const reach = t => {
    if (t.isUnion()) return t.types.some(reach)
    if (!(t.flags & ts.TypeFlags.Object)) return false
    if (checker.isArrayType(t) || checker.isTupleType(t)) return checker.getTypeArguments(t).some(reach)
    if (seen.has(t)) return t === type
    seen.add(t)
    const s = t.symbol
    if (s?.declarations?.some(d => /[\\/]lib\.[^\\/]*\.d\.ts$/.test(d.getSourceFile().fileName))) return (checker.getTypeArguments(t) ?? []).some(reach)
    return checker.getIndexInfosOfType(t).some(x => reach(x.type)) || checker.getPropertiesOfType(t).some(x => reach(checker.getTypeOfSymbolAtLocation(x, node)))
  }
  return reach(type)
}

/** The kind of a union without null and undefined. */
function describeParts(c, parts, name) {
  const F = c.p.ts.TypeFlags, leaf = kind => ({ kind, shape: { is: "leaf" } })
  if (c.result) {
    // A result may be a narrower type than an input: a union of literals is still a string or a number.
    if (parts.every(t => t.flags & F.StringLike)) return leaf("str")
    if (parts.every(t => t.flags & F.NumberLike)) return leaf("f64")
  }
  if (parts.every(t => t.flags & F.BooleanLike) && (c.result || parts.length === 2)) return leaf("bool")
  if (parts.every(t => t.isStringLiteral())) return leaf(`str{${parts.map(t => JSON.stringify(t.value)).join(", ")}}`)
  return parts.length === 1 ? describeType(c, parts[0], name) : undefined
}

const capital = name => name[0].toUpperCase() + name.slice(1)
const moduleOf = (root, file) => path.relative(root, file).replace(/\.[cm]?tsx?$/, "").split(path.sep).join("/")

/** The fields of a class as one record. */
function ofClass(f, fields) {
  if (!fields.every(x => x.kind)) return
  return { kind: `${f.module}.${f.method.type}{${fields.map(x => `${x.name}: ${x.kind}`).join(", ")}}`,
    shape: { is: "record", type: f.method.type, module: f.module, fields: fields.map(x => ({ name: x.name, optional: false, of: x.shape })) } }
}

/** The arguments as a port has them: the fields that a method takes first are one, `this`. */
function outside(f, params) {
  if (params[0]?.name === "this_self") return [{ ...params[0], name: "this" }, ...params.slice(1)]
  const n = fieldsOf(f).length
  if (!n) return params
  return [{ name: "this", ...ofClass(f, params.slice(0, n).map((x, i) => ({ ...x, name: f.method.fields[i] }))) }, ...params.slice(n)]
}
/** The arguments of a class's methods, `this_x`, that one of them gives another array or value. */
const rebinds = (p, method) => p.functions.filter(f => f.sf === method.sf && f.method?.type === method.method.type && f.method.how !== "new")
  .flatMap(f => [...rebound(p, f)]).filter(x => isField(method, x))

/** The fields that a method takes first. */
const fieldsOf = f => (["method", "get"].includes(f.method?.how) && !f.method.whole ? f.method.fields : [])
const isField = (f, name) => fieldsOf(f).some(x => `this_${x}` === name)

/** What `make` gives for a function, or `other` when something goes wrong: then only this function is left out, and not the whole project. */
function safely(f, make, other) {
  if (f.failed) return other
  try { return make() } catch (error) {
    f.failed = `the adapter failed on it: ${error?.name ?? "Error"}: ${String(error?.message ?? error).split("\n")[0]}`
    return other
  }
}

/** The described arguments and result of a function. */
function signatureOf(p, f) {
  f.signature ??= safely(f, () => readSignature(p, f), { params: f.node.parameters.map((x, i) => ({ name: p.ts.isIdentifier(x.name) ? x.name.text : `arg${i}` })) })
  return f.signature
}
function readSignature(p, f) {
  const { checker } = p, c = { p, module: f.module, node: f.node, open: [], result: false }
  const names = f.node.parameters.map((x, i) => (p.ts.isIdentifier(x.name) ? x.name.text : `arg${i}`))
  const params = f.node.parameters.map((x, i) => {
    const found = sortsKeys(p, f, x) ? { ...ANY, kind: 'js.Value{Number{f0: f64}, Text{f0: str}, Other{f0: str{"symbol"}}}' } : describeType(c, checker.getTypeAtLocation(x), capital(f.name) + capital(names[i]))
    const orders = found?.shape.is === "function" && ORDERS[found.shape.of]
    if (orders && sorts(p, f, x)) found.kind = `${found.shape.of}{${orders.map(x => JSON.stringify(x)).join(", ")}}`
    // An argument with a default or a question mark is left out, not null.
    if (found && x.questionToken && found.shape.is === "maybe") found.shape.undefined = true
    // The original gets an iterator over the list.
    if (found?.shape.is === "list" && f.iterators?.has(names[i])) found.shape = { is: "iterator", of: found.shape.of }
    return { name: names[i], ...found }
  })
  const type = checker.getSignatureFromDeclaration(f.node).getReturnType()
  if (f.method?.how === "new") return { params, returns: describeType(c, type) }
  // One that gives nothing back can still throw.
  if (type.flags & p.ts.TypeFlags.Void) return { params, returns: { kind: "()", shape: { is: "nothing" } } }
  const result = { ...c, result: true }, returns = type.isUnion() ? describeType(result, type, capital(f.name) + "Result")
    : describeParts(result, [type], capital(f.name) + "Result")
  return { params, returns }
}

/**
 * What a function changes of what it is handed, for each function: `names` are its arguments, in order, and `gives` the one that is also
 * its result. `trouble` when only the original can tell what happened.
 */
function changesOf(p) {
  if (p.changes) return p.changes
  const { ts, checker } = p, found = new Map(p.functions.map(f => [f, new Set(safely(f, () => uses(p, f, true), []).filter(u => u.what === "mutates").map(u => u.name))]))
  const strip = e => { while (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e)) e = e.expression; return e }
  const target = e => {
    let s = checker.getSymbolAtLocation(e)
    if (s && s.flags & ts.SymbolFlags.Alias) s = checker.getAliasedSymbol(s)
    const d = s && declarationOf(s)
    return d && p.functions.find(g => g.whole === d || g.node === d || (ts.isVariableDeclaration(d) && g.node === d.initializer))
  }
  // What a call hands on is changed as well.
  for (let more = true; more;) {
    more = false
    for (const f of p.functions) {
      const own = new Set(f.node.parameters.filter(x => ts.isIdentifier(x.name)).map(x => checker.getSymbolAtLocation(x.name)))
      const visit = n => {
        const g = ts.isCallExpression(n) && ts.isIdentifier(strip(n.expression)) ? target(strip(n.expression)) : undefined
        if (g) n.arguments.forEach((a, i) => {
          a = strip(a)
          while (ts.isElementAccessExpression(a) || ts.isPropertyAccessExpression(a)) a = strip(a.expression)
          const x = g.node.parameters[i]
          if (ts.isIdentifier(a) && own.has(checker.getSymbolAtLocation(a)) && x && ts.isIdentifier(x.name) && found.get(g).has(x.name.text) && !found.get(f).has(a.text)) { found.get(f).add(a.text); more = true }
        })
        ts.forEachChild(n, visit)
      }
      safely(f, () => visit(f.node.body))
    }
  }
  // An object can be changed through any name for it: then everything given that leads to one of its type counts.
  const written = new Map(p.functions.map(f => [f, safely(f, () => writtenTypes(p, f), new Set())]))
  for (let more = true; more;) {
    more = false
    for (const [f, types] of written) for (const g of safely(f, () => callsOf(p, f), [])) for (const t of written.get(g)) if (!types.has(t)) { types.add(t); more = true }
  }
  // The fields that get another value, also in the methods that a method calls on its own object.
  const moved = new Map(p.functions.map(f => [f, safely(f, () => new Set([...rebound(p, f)].filter(x => isField(f, x))), new Set())]))
  for (let more = true; more;) {
    more = false
    for (const [f, names] of moved) for (const g of safely(f, () => callsOf(p, f), [])) for (const x of moved.get(g)) if (isField(f, x) && !names.has(x)) { names.add(x); more = true }
  }
  p.changes = new Map()
  for (const f of p.functions) safely(f, () => {
    for (const x of signatureOf(p, f).params) if ([...written.get(f)].some(t => leadsTo(x.kind ?? "", t))) found.get(f).add(x.name)
    const { params, returns } = signatureOf(p, f)
    const names = params.filter(x => found.get(f).has(x.name)).map(x => x.name), given = []
    const look = n => {
      if (ts.isReturnStatement(n) && n.expression) given.push(strip(n.expression))
      if (!ts.isFunctionLike(n)) ts.forEachChild(n, look)
    }
    if (ts.isBlock(f.node.body)) ts.forEachChild(f.node.body, look)
    else given.push(strip(f.node.body))
    const again = rebound(p, f)
    const itself = given.map(e => (ts.isIdentifier(e) && !again.has(e.text) && names.includes(e.text) && !isField(f, e.text) ? e.text : ""))
    const gives = itself.length && itself.every(x => x && x === itself[0]) ? itself[0] : ""
    const known = params.every(x => !names.includes(x.name) || (isField(f, x.name) ? x.kind : /^(Vec|Map|Set|Option<Box)</.test(x.kind ?? "") || /^(Option<)?[^<("]+\{/.test(x.kind ?? ""))) && [...found.get(f)].every(x => names.includes(x))
    const type = checker.getSignatureFromDeclaration(f.node).getReturnType(), silent = !!(type.flags & (ts.TypeFlags.Void | ts.TypeFlags.Undefined))
    const bad = names.length > 0 && (!known || (!gives && itself.some(x => x && !/^(Option<)?[^<("]+\{/.test(params.find(y => y.name === x)?.kind ?? ""))) || (!silent && !gives && !returns?.kind))
    p.changes.set(f, { names, moved: moved.get(f), gives, silent, trouble: bad ? names[0] : "" })
  })
  for (const f of p.functions) if (f.failed) p.changes.set(f, { names: [], moved: new Set(), gives: "", silent: false, trouble: "" })
  return p.changes
}

const outsideNames = (f, names) => [...new Set(names.map(x => (isField(f, x) || x === "this_self" ? "this" : x)))]

/** Whether a kind has a type in it, by its name. */
const leadsTo = (kind, name) => kind.split(/[^\w./$-]+/).includes(name)

/** The function that a method is called, a getter is read or an object is made by: `s.push`, `s.size`, `new Stack`. */
function methodOf(p, e) {
  const { ts, checker } = p, made = ts.isNewExpression(e)
  let s = checker.getSymbolAtLocation(made ? e.expression : e.name)
  if (s && s.flags & ts.SymbolFlags.Alias) s = checker.getAliasedSymbol(s)
  const d = s && declarationOf(s)
  let c = made ? d : d?.parent
  if (!c || !ts.isClassDeclaration(c) || !c.name || !(made || ts.isMethodDeclaration(d) || ts.isGetAccessor(d))) return
  // An object of a class that extends this one has the method of its own class.
  const on = !made && checker.getNonNullableType(checker.getTypeAtLocation(e.expression)).symbol?.valueDeclaration
  if (on && on !== c && ts.isClassDeclaration(on) && on.name) c = on
  const still = !made && d.modifiers?.some(m => m.kind === ts.SyntaxKind.StaticKeyword)
  return p.functions.find(g => g.sf === c.getSourceFile() && g.method?.type === c.name.text && (made ? g.method.how === "new" : g.method.member === s.name && g.method.how !== "super" && (g.method.how === "static") === !!still))
}

/** The functions of the project that a function calls. */
function callsOf(p, f) {
  const { ts, checker } = p, out = new Set()
  const visit = n => {
    let g
    if (ts.isPropertyAccessExpression(n) || ts.isNewExpression(n)) g = methodOf(p, n)
    else if (ts.isIdentifier(n)) {
      let s = checker.getSymbolAtLocation(n)
      if (s && s.flags & ts.SymbolFlags.Alias) s = checker.getAliasedSymbol(s)
      const d = s && declarationOf(s)
      g = d && p.functions.find(g => g.whole === d || g.node === d || ts.isVariableDeclaration(d) && g.node === d.initializer)
    }
    if (g && g !== f) out.add(g)
    ts.forEachChild(n, visit)
  }
  f.node.parameters.forEach(visit)
  visit(f.node.body)
  return out
}

/** The object types that a function changes, whichever name leads to them. */
function writtenTypes(p, f) {
  const { ts, checker } = p, out = new Set()
  const objectOf = e => { const t = checker.getNonNullableType(checker.getTypeAtLocation(e)); return p.objects.get(t)?.name }
  const target = e => {
    if (ts.isArrayLiteralExpression(e)) return e.elements.forEach(target)
    if (ts.isObjectLiteralExpression(e)) return e.properties.forEach(x => target(ts.isPropertyAssignment(x) ? x.initializer : x.name ?? x.expression))
    while (e) {
      if (ts.isPropertyAccessExpression(e)) { const name = objectOf(e.expression); if (name) out.add(name) }
      e = ts.isIdentifier(e) ? undefined : e.expression
    }
  }
  const visit = n => {
    if (ts.isBinaryExpression(n) && n.operatorToken.kind >= ts.SyntaxKind.FirstAssignment && n.operatorToken.kind <= ts.SyntaxKind.LastAssignment) target(n.left)
    if ((ts.isPrefixUnaryExpression(n) || ts.isPostfixUnaryExpression(n)) && [ts.SyntaxKind.PlusPlusToken, ts.SyntaxKind.MinusMinusToken].includes(n.operator)) target(n.operand)
    if (ts.isDeleteExpression(n)) target(n.expression)
    if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && MUTATORS.has(n.expression.name.text) && !methodOf(p, n.expression)) target(n.expression.expression)
    ts.forEachChild(n, visit)
  }
  visit(f.node.body)
  return out
}

/** The arguments that get another value. */
function rebound(p, f) {
  const { ts } = p, out = new Set()
  const visit = n => {
    if (ts.isBinaryExpression(n) && n.operatorToken.kind >= ts.SyntaxKind.FirstAssignment && n.operatorToken.kind <= ts.SyntaxKind.LastAssignment) {
      const look = x => { if (ts.isIdentifier(x)) out.add(x.text); if (ts.isArrayLiteralExpression(x) || ts.isParenthesizedExpression(x) || ts.isObjectLiteralExpression(x)) ts.forEachChild(x, look) }
      look(n.left)
    }
    ts.forEachChild(n, visit)
  }
  visit(f.node.body)
  return out
}

/** A result with what the function changed after it. */
function withChanges(p, f, signature) {
  const c = changesOf(p).get(f)
  if (!c.names.length || c.trouble) return signature.returns
  const given = outside(f, signature.params)
  const all = [...(c.silent || c.gives ? [] : [signature.returns]), ...outsideNames(f, c.names).map(name => given.find(x => x.name === name))]
  if (!all.every(x => x?.kind)) return
  return all.length === 1 ? all[0] : { kind: `(${all.map(x => x.kind).join(", ")})`, shape: { is: "tuple", parts: all.map(x => x.shape) } }
}

const MUTATORS = new Set(["add", "push", "pop", "shift", "unshift", "splice", "sort", "reverse", "fill", "copyWithin", "set", "delete", "clear"])

/** Where something is declared; for a function with several signatures, the one with the body. */
const declarationOf = symbol => symbol.declarations?.find(d => d.body && d.parameters) ?? symbol.valueDeclaration ?? symbol.declarations?.[0]

/** What a body touches outside itself, in reading order. */
function uses(p, f, all = false) {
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
    // [a[i], a[j]] = [a[j], a[i]] writes to every place on its left side.
    if (ts.isParenthesizedExpression(target) || ts.isSpreadElement(target) || ts.isSpreadAssignment(target)) return written(target.expression)
    if (ts.isArrayLiteralExpression(target)) return target.elements.forEach(written)
    if (ts.isObjectLiteralExpression(target)) return target.properties.forEach(x => written(ts.isPropertyAssignment(x) ? x.initializer : x.name ?? x))
    if (ts.isBinaryExpression(target) && target.operatorToken.kind === ts.SyntaxKind.EqualsToken) return written(target.left)
    const [e, deep] = base(target)
    if (!ts.isIdentifier(e)) return
    const d = symbolOf(e)?.declarations?.[0]
    if (!d) return
    if (inside(d)) {
      let from = d // a name taken out of an argument with { } or [ ] still shares its contents
      while (ts.isBindingElement(from)) from = from.parent.parent
      if ((deep || isField(f, e.text)) && ts.isParameter(from) && from.parent === f.node) {
        const c = all ? undefined : changesOf(p).get(f)
        if (!c || c.trouble || !c.names.includes(e.text)) note("mutates", e.text)
      }
    }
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
    if (ts.isPropertyAccessExpression(up) && up.name === id) {
      const g = methodOf(p, up)
      if (g) note("function", g.name, g.sf === f.sf ? "" : g.module)
      return
    }
    if ((ts.isPropertyAssignment(up) || ts.isMethodDeclaration(up) || ts.isBindingElement(up)) && (up.name === id || up.propertyName === id)) return
    if (id.text === "undefined") return
    const symbol = symbolOf(id), d = symbol && declarationOf(symbol)
    if (!d) return note("module", id.text, "an unknown name " + id.text)
    if (inside(d)) return
    const file = d.getSourceFile()
    if (p.program.isSourceFileDefaultLibrary(file) || /[\\/]node_modules[\\/]@types[\\/]node[\\/]/.test(file.fileName)) {
      const member = ts.isPropertyAccessExpression(up) && up.expression === id && GLOBALS_BY_MEMBER.has(id.text)
      return note("builtin", member ? `${id.text}.${up.name.text}` : id.text)
    }
    if (ts.isClassDeclaration(d)) {
      const g = ts.isNewExpression(up) && up.expression === id ? methodOf(p, up) : undefined
      if (g) return note("function", g.name, g.sf === f.sf ? "" : g.module)
      if (ts.isNewExpression(up) && p.objects.has(checker.getTypeAtLocation(up)) || ts.isPropertyAccessExpression(up) && methodOf(p, up)?.method.how === "static") return
    }
    const target = p.functions.find(g => g.sf === file && (g.whole === d || g.node === d.initializer || g.node === d))
    if (target) return note("function", target.name, target.sf === f.sf ? "" : target.module)
    const fixed = ts.isVariableDeclaration(d) && d.parent.flags & ts.NodeFlags.Const && d.parent.parent.parent.kind === ts.SyntaxKind.SourceFile && d.initializer
    // One of another file is data too, when all of it is written there.
    if (file !== f.sf && p.own.has(path.resolve(file.fileName)) && fixed && frozen(fixed)) return note("constant", id.text)
    if (file !== f.sf) return note("module", id.text, p.own.has(path.resolve(file.fileName)) ? path.relative(p.root, file.fileName) : packageOf(file.fileName))
    // A pattern with the g flag keeps a position, but these start at 0 and leave it there.
    const pattern = ts.isVariableDeclaration(d) && d.parent.flags & ts.NodeFlags.Const && d.initializer && ts.isRegularExpressionLiteral(d.initializer) && !/y[a-z]*$/.test(d.initializer.text)
    const from = ts.isCallExpression(up) && up.arguments[0] === id && ts.isPropertyAccessExpression(up.expression) && /^(match|replace|replaceAll|split)$/.test(up.expression.name.text)
    const constant = pattern && from || ts.isEnumDeclaration(d) || ts.isVariableDeclaration(d) && d.parent.flags & ts.NodeFlags.Const && d.initializer && frozen(d.initializer)
    note(constant ? "constant" : "variable", id.text)
  }
  // A constant whose initializer is data. Nothing in the function writes to it, or `written` says so.
  const frozen = e => {
    if (ts.isIdentifier(e) && e.text === "globalThis") return true
    if (ts.isAsExpression(e) || ts.isSatisfiesExpression(e) || ts.isParenthesizedExpression(e)) return frozen(e.expression)
    if (ts.isArrayLiteralExpression(e)) return e.elements.every(frozen)
    if (ts.isObjectLiteralExpression(e)) return e.properties.every(x => ts.isPropertyAssignment(x) && frozen(x.initializer))
    if (ts.isPrefixUnaryExpression(e)) return frozen(e.operand)
    if (ts.isBinaryExpression(e)) return frozen(e.left) && frozen(e.right)
    if (ts.isNewExpression(e)) return ["Set", "Map"].includes(e.expression.getText()) && (e.arguments ?? []).every(frozen)
    if (ts.isRegularExpressionLiteral(e)) return !/[gy][a-z]*$/.test(e.text) // those keep a position
    if (ts.isIdentifier(e)) {
      const d = symbolOf(e)?.valueDeclaration
      return !!d && ts.isVariableDeclaration(d) && !!(d.parent.flags & ts.NodeFlags.Const) && !!d.initializer && !ts.isIdentifier(d.initializer) && p.own.has(path.resolve(d.getSourceFile().fileName)) && d.parent.parent.parent.kind === ts.SyntaxKind.SourceFile && frozen(d.initializer)
    }
    // A function of the language under another name.
    if (/^Object\.prototype\.(hasOwnProperty|toString)$|^(Number|Math)\.[A-Z_0-9]+$/.test(e.getText())) return true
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

/** Whether only the functions of its own file can call it. */
function isLocal(p, f) {
  const { ts, checker } = p, file = checker.getSymbolAtLocation(f.sf)
  if (!file) return false
  const own = checker.getSymbolAtLocation(ts.isFunctionDeclaration(f.node) ? f.node.name : f.node.parent.name)
  return !checker.getExportsOfModule(file).some(s => s === own || s.flags & ts.SymbolFlags.Alias && checker.getAliasedSymbol(s) === own || s.valueDeclaration && s.valueDeclaration === own?.valueDeclaration)
}

/** A function's facts. One that the adapter fails on has a line and that as its trouble. */
function describe(p, f) {
  const facts = safely(f, () => described(p, f))
  if (!f.failed) return facts
  const line = f.sf.getLineAndCharacterOfPosition(f.whole.getStart()).line
  return { module: f.module, name: f.name, line: f.method?.line ?? line + 1, lines: f.method?.lines ?? f.sf.getLineAndCharacterOfPosition(f.whole.end).line - line + 1,
    trouble: f.failed, params: signatureOf(p, f).params.map(x => ({ name: x.name, kind: "" })), returns: "", uses: [] }
}

/** The type of an argument, or of what a function gives, for a reason: as it is written, or as the compiler says it, on one line and not too long. */
function typeText({ ts, checker }, node) {
  if (!node) return ""
  const text = (node.type?.getText() ?? checker.typeToString(ts.isParameter(node) ? checker.getTypeAtLocation(node) : checker.getSignatureFromDeclaration(node).getReturnType())).replace(/\s+/g, " ")
  return text.length > 60 ? text.slice(0, 57) + "..." : text
}

/** What a stub says of how its original is taken. */
function notesOf(p, f) {
  const by = f.node.parameters.filter(x => sorts(p, f, x)).map(x => x.name.text)
  return [...(f.either ? ["the form that takes its data last is left out"] : []), ...(by.length ? [`${by.join(" and ")} only tried with functions that don't contradict themselves`] : [])]
}

function described(p, f) {
  const { ts } = p, node = f.node
  const signature = signatureOf(p, f)
  let trouble = ""
  if (node.typeParameters) trouble = "is generic"
  if (node.asteriskToken || node.modifiers?.some(m => m.kind === ts.SyntaxKind.AsyncKeyword)) trouble = "is a generator or coroutine"
  const line = f.sf.getLineAndCharacterOfPosition(f.whole.getStart()).line
  const params = outside(f, signature.params).map((x, i) => ({ name: x.name, kind: x.kind ?? "", ...(x.kind ? {} : { written: typeText(p, node.parameters.find(y => y.name.getText() === x.name) ?? node.parameters[i]) }) }))
  const c = changesOf(p).get(f), back = c.names.length && !c.trouble ? { changes: outsideNames(f, c.names), gives: c.gives } : {}
  const returns = withChanges(p, f, signature)?.kind ?? ""
  return { module: f.module, name: f.name, line: f.method?.line ?? line + 1, lines: f.method?.lines ?? f.sf.getLineAndCharacterOfPosition(f.whole.end).line - line + 1,
    trouble, params, returns, ...(returns ? {} : { written: typeText(p, node) }), uses: uses(p, f), ...back, ...(notesOf(p, f).length ? { note: notesOf(p, f).join("; ") } : {}), ...(f.listed ? { listed: true } : {}), ...(f.method ? { method: true, inside: f.method.inside } : isLocal(p, f) ? { local: true } : {}) }
}

function facts(src) {
  const p = load(src)
  const skipped = p.files.flatMap(f => (p.unread.has(path.resolve(f)) ? [": too deep to be read"] : p.program.getSyntacticDiagnostics(p.program.getSourceFile(f)).length ? [": syntax error"] : []).map(why => path.relative(p.root, f) + why))
  process.stdout.write(JSON.stringify({ root: path.resolve(src), functions: [...p.functions.map(f => describe(p, f)), ...p.left], skipped }))
}

function prepare(src, work) {
  const wanted = new Set(fs.readFileSync(0, "utf8").split("\n").filter(Boolean).map(l => { const f = JSON.parse(l); return f.module + "." + f.name }))
  const p = load(src), { ts } = p, out = path.join(work, "js")
  fs.rmSync(out, { recursive: true, force: true })
  fs.mkdirSync(out, { recursive: true })
  const shapes = {}
  for (const file of p.files) {
    const module = moduleOf(p.root, file)
    if (p.unread.has(path.resolve(file))) continue
    const mine = p.functions.filter(f => f.module === module && wanted.has(f.module + "." + f.name))
    for (const f of mine) {
      const signature = signatureOf(p, f), params = outside(f, signature.params), returns = withChanges(p, f, signature), c = changesOf(p).get(f)
      shapes[f.module + "." + f.name] = { method: f.method, changes: c.trouble ? [] : outsideNames(f, c.names), own: !c.silent && !c.gives, rest: !!f.node.parameters.at(-1)?.dotDotDotToken, split: f.split, listed: f.listed, names: params.map(x => x.name), params: params.map(x => x.shape), returns: returns.shape }
    }
    const text = attempt(() => ts.transpileModule(fs.readFileSync(file, "utf8"), { fileName: file, compilerOptions: { module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022, esModuleInterop: true, jsx: ts.JsxEmit.ReactJSX } }).outputText, () => undefined)
    if (text === undefined) {
      for (const f of mine) {
        delete shapes[f.module + "." + f.name]
        process.stdout.write(JSON.stringify({ key: f.module + "." + f.name, problem: "is in a file that is too deep for TypeScript to write out" }) + "\n")
      }
      continue
    }
    const to = path.join(out, module + ".js")
    fs.mkdirSync(path.dirname(to), { recursive: true })
    fs.writeFileSync(to, `${text}\nexports.__paint2blood = { ${[...new Set([...mine.flatMap(f => (f.method ? [f.method.type] : [f.name])), ...Object.values(p.shapes).filter(x => x.type && x.module === module).map(x => x.type)])].join(", ")} };\n`)
  }
  fs.writeFileSync(path.join(out, "package.json"), '{"type":"commonjs"}\n')
  fs.writeFileSync(path.join(work, "shapes.json"), JSON.stringify({ functions: shapes, records: p.shapes }))
}

/** What `opener` finds: the shapes of the project's types by name, and its classes. */
let records, classOf
const within = new Set()
/** Whether functions are written by the names that they have in `GIVEN`, as in a request. */
let named = false

/** The JavaScript value for a decoded one: maps come as lists of pairs, and null can mean undefined. */
function build(shape, v) {
  switch (shape.is) {
    case "again": return build(records[shape.name], v)
    case "function": return GIVEN[shape.of][v]
    case "any": {
      const [[is, { f0 }]] = Object.entries(v)
      return is === "Undefined" ? undefined : is === "Null" ? null : is === "Items" ? f0.map(x => build(shape, x)) : is === "Object" ? Object.fromEntries(f0.map(([key, x]) => [key, build(shape, x)]))
        : is === "Other" ? OTHERS[f0]() : f0
    }
    case "maybe": return v !== null ? build(shape.of, v) : shape.undefined ? undefined : null
    case "list": return v.map(x => build(shape.of, x))
    case "iterator": return v.map(x => build(shape.of, x)).values()
    case "tuple": return v.map((x, i) => build(shape.parts[i], x))
    case "dict": return Object.fromEntries(v.map(([key, x]) => [key, build(shape.of, x)]))
    case "set": return new Set(v)
    case "map": return new Map(v.map(([key, x]) => [key, build(shape.of, x)]))
    case "record": {
      const out = shape.type ? Object.create(classOf(shape).prototype) : {}
      for (const f of shape.fields) if (v[f.name] !== null || !f.optional) out[f.name] = build(f.of, v[f.name])
      return out
    }
  }
  return v
}

/** A function in a result: what it gives for a few numbers, as src/prime.blood writes it. */
function told(kind, f) {
  const tried = [-7, 0, 1, 2, 40], takes = kind.slice(3, kind.indexOf(")")).split(", ")
  if (takes.length > 2 || takes.some(x => x !== "f64")) return undefined
  return takes.length === 1 ? tried.map(x => f(x)) : tried.flatMap(x => tried.map(y => f(x, y)))
}

/** The reverse of `build`, or undefined for a value that isn't of its shape. */
function flat(shape, v) {
  const every = list => (list.includes(undefined) ? undefined : list)
  const pairs = (entries, of = shape.of) => every(entries.map(([key, x]) => every([flat({ is: "leaf" }, key), flat(of, x)])))
  const object = v => typeof v === "object" && v !== null && (shape.type ? [classOf(shape).prototype] : [Object.prototype, null]).includes(Object.getPrototypeOf(v))
  if (shape.is === "nothing" || shape.is === "iterator") return []
  if (shape.is === "any") {
    const as = (is, f0) => (f0 === undefined ? undefined : { [is]: { f0 } })
    if (v === undefined || v === null) return { [v === null ? "Null" : "Undefined"]: {} }
    if (typeof v === "object" && within.has(v)) return undefined
    if (["boolean", "number", "string"].includes(typeof v)) return as({ boolean: "Flag", number: "Number", string: "Text" }[typeof v], flat({ is: "leaf" }, v))
    // A list with a name of its own, as `list["a"] = 1` gives it, isn't only a list.
    if (Array.isArray(v) && Object.keys(v).some(x => !/^(\d+|index|input|groups|indices)$/.test(x))) return undefined
    within.add(v)
    const items = Array.isArray(v) ? as("Items", every(Array.from(v, x => flat(shape, x)))) : object(v) && !Object.getOwnPropertySymbols(v).length ? as("Object", pairs(Object.entries(v), shape)) : undefined
    within.delete(v)
    return items
  }
  if (v === null || v === undefined) return null // whether nothing is allowed here is checked later
  switch (shape.is) {
    case "maybe": return flat(shape.of, v)
    case "again": return flat(records[shape.name], v)
    case "function": return typeof v !== "function" ? undefined : named ? Object.keys(GIVEN[shape.of]).find(x => GIVEN[shape.of][x] === v) : told(shape.of, v)
    case "list": return Array.isArray(v) ? every(Array.from(v, x => flat(shape.of, x))) : undefined
    case "tuple": return Array.isArray(v) && v.length === shape.parts.length ? every(shape.parts.map((s, i) => flat(s, v[i]))) : undefined
    case "dict": return object(v) ? pairs(Object.entries(v)) : undefined
    case "set": return v instanceof Set ? every(Array.from(v, x => flat({ is: "leaf" }, x))) : undefined
    case "map": return v instanceof Map ? pairs([...v]) : undefined
    case "record": {
      // One that leads back to itself has no end.
      if (!object(v) || within.has(v) || Reflect.ownKeys(v).some(key => !shape.fields.some(f => f.name === key))) return undefined
      within.add(v)
      const values = every(shape.fields.map(f => flat(f.of, v[f.name])))
      within.delete(v)
      return values && Object.fromEntries(shape.fields.map((f, i) => [f.name, values[i]]))
    }
  }
  if (typeof v === "number") return Number.isFinite(v) ? v : undefined
  if (typeof v === "string") return v.isWellFormed && !v.isWellFormed() ? undefined : v
  return typeof v === "boolean" ? v : undefined
}

class Endless extends Error {}

/** What an iterator gives, as a list. */
function allOf(iterator) {
  const out = []
  for (let step = iterator.next(); !step.done; step = iterator.next()) if (out.push(step.value) > 100000) throw new Endless()
  return out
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
  const { functions: shapes, records: all } = JSON.parse(fs.readFileSync(path.join(work, "shapes.json"), "utf8"))
  records = all
  classOf = shape => shape.made ?? Object.defineProperty(shape, "made", { value: require(path.join(out, shape.module + ".js")).__paint2blood[shape.type] }).made
  return r => {
    const shape = shapes[r.module + "." + r.name], split = shape.split, { how, member, type, up = 0 } = shape.method ?? {}
    const held = require(path.join(out, r.module + ".js")).__paint2blood, made = held[type]
    let on = made?.prototype
    for (let i = 0; i < up; i++) on = Object.getPrototypeOf(on)
    const original = !how ? held[r.name] : how === "new" ? (...args) => new made(...args) : how === "static" ? (...args) => made[member](...args)
      : how === "super" ? (it, ...args) => on[member].call(it, ...args) : how === "get" ? it => it[member] : (it, ...args) => it[member](...args)
    const call = !split ? original : (...args) => {
      const first = args.slice(0, split.at)
      return original(...(split.rest ? [...first.slice(0, -1), ...first.at(-1)] : first))(...args.slice(split.at))
    }
    const whole = !shape.listed ? call : (...args) => allOf(call(...args))
    // Where a method is, for one that is watched.
    const from = made && { of: made.prototype, on }
    return { from, call: shape.rest ? (...args) => whole(...args.slice(0, -1), ...args.at(-1)) : whole, ...shape, build: args => args.map((a, i) => build(shape.params[i], a)) }
  }
}

function run(src, work) {
  const open = opener(src, work)
  console.log = console.info = console.debug = console.error
  for (const line of fs.readFileSync(0, "utf8").split("\n")) {
    if (!line) continue
    const r = JSON.parse(line)
    let reply, check = () => {}
    try {
      const f = open(r), args = f.build(r.args), text = (a, i) => JSON.stringify(flat(f.params[i], a)), before = args.map(text)
      check = () => {
        const at = args.findIndex((a, i) => !f.changes.includes(f.names[i]) && text(a, i) !== before[i])
        if (at >= 0) reply = { changes: f.names[at] }
      }
      const given = f.call(...args), changed = f.changes.map(name => args[f.names.indexOf(name)])
      const value = flat(f.returns, !changed.length ? given : f.own || changed.length > 1 ? [...(f.own ? [given] : []), ...changed] : changed[0])
      reply = value === undefined ? { skip: "not JSON" } : { ok: value }
    } catch (error) { reply = error instanceof Endless ? { skip: "perhaps it has no end" } : { error: error?.constructor?.name ?? "thrown" } }
    check()
    fs.writeSync(1, JSON.stringify(reply) + "\n")
  }
}

/** A state that is longer as text than this says no more than a short one. */
const LONG = 5000

/** Objects as the program makes them: a constructor, then methods. What the object is after each, and what the watched methods were called with. */
function lives(src, work) {
  const open = opener(src, work), put = value => (value === undefined ? undefined : JSON.stringify(value))
  let calls = {}
  named = true
  console.log = console.info = console.debug = console.error
  const watched = new Set()
  const watch = r => {
    const { from, params, rest, method: { member, defaults } } = open(r), key = r.module + "." + r.name
    if (watched.has(key)) return
    watched.add(key)
    let on = from.on
    while (on && !Object.hasOwn(on, member)) on = Object.getPrototypeOf(on)
    const old = on && Object.getOwnPropertyDescriptor(on, member).value
    if (typeof old !== "function") return
    on[member] = function (...args) {
      if (Object.getPrototypeOf(this) === from.of && (calls[key] ??= []).length < 40) {
        const all = [this, ...args]
        if (rest) all.splice(params.length - 1, Infinity, all.slice(params.length - 1))
        try {
          for (let i = 1; i < params.length; i++) if (all[i] === undefined && defaults[i - 1]) all[i] = (0, eval)(defaults[i - 1]).apply(this, all.slice(1, i))
          const texts = params.map((shape, i) => put(flat(shape, all[i])))
          if (!texts.includes(undefined) && texts[0].length < LONG) calls[key].push(texts)
        } catch {} // a default that needs more than its class
      }
      return old.apply(this, args)
    }
  }
  for (const line of fs.readFileSync(0, "utf8").split("\n")) {
    if (!line) continue
    const r = JSON.parse(line), states = []
    calls = {}
    r.watch.forEach(watch)
    try {
      const f = open(r.make), it = f.call(...f.build(r.make.args)), add = () => { const text = put(flat(f.returns, it)); if (text?.length < LONG) states.push(text) }
      add()
      for (const x of r.then) {
        const step = open(x)
        // One that fails may have changed something before it did.
        try { step.call(it, ...x.args.map((a, i) => build(step.params[i + 1], a))) } catch {}
        add()
      }
    } catch {} // no object, no states
    fs.writeSync(1, `{"states":[${states.join(",")}],"calls":{${Object.entries(calls).map(([key, all]) => `${JSON.stringify(key)}:[${all.map(x => `[${x.join(",")}]`).join(",")}]`).join(",")}}}\n`)
  }
}

function time(src, work) {
  const open = opener(src, work), requests = fs.readFileSync(0, "utf8").split("\n").filter(Boolean).map(l => JSON.parse(l))
  const { call, build, changes, params } = open(requests[0]), again = changes.length || params.some(x => x.is === "iterator")
  let inputs = requests.map(r => build(r.args)), kept = new Array(inputs.length)
  let best = Infinity
  const began = process.hrtime.bigint()
  for (let i = 0; i < 5 || process.hrtime.bigint() - began < 200_000_000n; i++) {
    if (again) inputs = requests.map(r => build(r.args))
    const t = process.hrtime.bigint()
    for (let k = 0; k < inputs.length; k++) kept[k] = call(...inputs[k])
    best = Math.min(best, Number(process.hrtime.bigint() - t) / inputs.length)
  }
  fs.writeSync(1, JSON.stringify({ ns: best }) + "\n")
}

const trees = src => {
  const whole = again => ({ ...load(src, again), signatureOf, changesOf, declarationOf, fieldsOf, rebinds, methodOf, describeFunction, fieldType, mixed, sortsKeys, tableOf })
  require("./typescript_trees.cjs").trees(whole(), whole)
}

const commands = { facts, prepare, run, lives, time, trees }
const [command, ...args] = process.argv.slice(2)
if (!Object.hasOwn(commands, command)) fail("usage: facts SRC | prepare SRC WORK | run SRC WORK | lives SRC WORK | time SRC WORK | trees SRC")
commands[command](...args)
