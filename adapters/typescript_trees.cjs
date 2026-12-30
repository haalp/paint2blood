// The `trees` command of the TypeScript adapter: every function's body as a typed tree. See README.md.
//
// Types are those of the port. Beside them there is `text`, a string that may hold half of a surrogate
// pair, `none`, the type of null and undefined, and `?`, one that isn't known yet.
"use strict"
const { counters } = require("./typescript_whole.cjs"), { copies } = require("./typescript_copies.cjs")

class Cannot extends Error {}
const cannot = why => { throw new Cannot(why) }

// The types that bodies are translated with. `Dict<str, V>` is a plain object with any keys: the port's type is that of a Map, but
// it goes over its keys in another order. `R:` stands before the name of an object type, which is only read or given back; when that
// isn't enough, the function is read again with `L:`, see `isObject`.
const SIMPLE = ["f64", "str", "bool"]
/** What texts, lists, numbers and the like have under a name without having it themselves. */
const OF_ITS_OWN = new Set([Object, Function, String, Array, Number, Boolean, Symbol, BigInt, Date, RegExp, Map, Set, Promise, Error, ArrayBuffer, Uint8Array, Object.getPrototypeOf(Uint8Array)].flatMap(x => Object.getOwnPropertyNames(x.prototype)))
for (const x of ["length", "size", "name", "message"]) OF_ITS_OWN.delete(x)
/** What a map or an object used as one can hold, and a tuple. */
const held = t => SIMPLE.includes(t) || isObject(t) || (t.startsWith("Vec<") && (SIMPLE.includes(t.slice(4, -1)) || isObject(t.slice(4, -1))))
/** An object with a place in the list of its type: a value of this type is that place, so two names for one object stay that. */
const isObject = t => t.startsWith("L:")

/** The Blood type for a TypeScript type, or "". */
function kind(c, type) {
  const { ts, checker, kindOfObject } = c
  const F = ts.TypeFlags
  if (type.flags & F.Number) return "f64"
  if (type.flags & (F.Any | F.Unknown | F.NonPrimitive)) return type.intrinsicName === "error" ? "" : "Any"
  if (type.flags & F.String) return "str"
  if (type.flags & F.Boolean) return "bool"
  if (type.flags & F.ESSymbolLike) return "Any"
  if (type.isUnion() && type.types.length === 3 && [F.String, F.Number, F.ESSymbol].every(flag => type.types.some(t => t.flags & flag))) return "str"
  if (type.isUnion()) {
    if (c.mixed(c, type)) return "Any"
    const rest = type.types.filter(t => !(t.flags & (F.Null | F.Undefined)))
    if (rest.length < type.types.length) {
      const inner = kindOfParts(c, rest)
      return inner && !inner.startsWith("Option<") ? `Option<${inner}>` : ""
    }
    return kindOfParts(c, rest)
  }
  if (checker.isArrayType(type)) {
    const inner = kind(c, checker.getTypeArguments(type)[0])
    return inner && `Vec<${inner}>`
  }
  if (checker.isTupleType(type)) {
    const parts = checker.getTypeArguments(type).map(t => kind(c, t))
    return parts.length > 1 && parts.every(t => held(t) || t === "Any") && type.target.elementFlags.every(f => f === ts.ElementFlags.Required) ? `(${parts.join(", ")})` : ""
  }
  if (!(type.flags & F.Object) && !(type.flags & F.Intersection && !checker.getPropertiesOfType(type).length)) return ""
  if (c.mixed(c, type)) return "Any"
  const library = type.symbol?.declarations?.every(d => d.getSourceFile().hasNoDefaultLib || /[\\/]lib\.[^\\/]*\.d\.ts$/.test(d.getSourceFile().fileName))
  if (library && /^(ArrayLike|Iterable)$/.test(type.symbol.name)) {
    const inner = kind(c, checker.getTypeArguments(type)[0])
    return inner && `Vec<${inner}>`
  }
  const [key, value] = library && /^(Readonly)?(Set|Map)$/.test(type.symbol.name) ? checker.getTypeArguments(type).map(t => kind(c, t)) : []
  if (key) return !["f64", "str"].includes(key) ? "" : type.symbol.name.endsWith("Set") ? `Set<${key}>` : held(value) ? `Map<${key}, ${value}>` : ""
  const indexes = c.tableOf(c, type)
  if (indexes.length === 1 && indexes[0].keyType.flags & F.String && !checker.getPropertiesOfType(type).length) {
    const of = kind(c, indexes[0].type)
    return held(of) || of === "Any" ? `Dict<str, ${of}>` : ""
  }
  return kindOfObject?.(type) ?? ""
}

function kindOfParts(c, parts) {
  const F = c.ts.TypeFlags
  if (parts.length === 1) return kind(c, parts[0])
  if (parts.every(t => t.isStringLiteral())) return "str"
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

const node = (k, v = "", t = "", a = []) => ({ k, v, t, a })
const inner = t => t.slice(t.indexOf("<") + 1, -1)
const isVec = t => t.startsWith("Vec<"), isOption = t => t.startsWith("Option<")
const isSet = t => t.startsWith("Set<"), isMap = t => t.startsWith("Map<"), isDict = t => t.startsWith("Dict<"), isTuple = t => t.startsWith("(")
/** The types of the keys and values. */
const pair = t => inner(t).split(", ")
const partsOf = t => t.slice(1, -1).split(", ")
/** An object with any names, and anything under them. */
const ANYTHING = "Dict<str, Any>"
const isString = t => t === "str" || t === "text"
const number = x => node("num", Object.is(x, -0) ? "-0" : String(x), "f64")

/** The smallest type that holds both. */
function join(a, b) {
  if (a === b || b === "?") return a
  if (a === "?") return b
  if (a === "Any" || b === "Any") return "Any"
  if (a === "none") return isOption(b) ? b : `Option<${b}>`
  if (b === "none") return join(b, a)
  if (isString(a) && isString(b)) return "text"
  if (isOption(a) || isOption(b)) return `Option<${join(isOption(a) ? inner(a) : a, isOption(b) ? inner(b) : b)}>`
  if (isVec(a) && isVec(b)) return `Vec<${join(inner(a), inner(b))}>`
  if (SIMPLE.includes(a) && SIMPLE.includes(b)) return "Any"
  cannot(`a value that is ${a} or ${b}`)
}

/** Whether the tree can be worked out twice: it changes nothing and calls no function of the project. */
const any = (name, t, ...a) => node("call", `any ${name}`, t, a)
const plain = n => !["own", "inner", "each", "replace", "valued"].includes(n.k) && n.a.every(plain)
const times = (n, name) => n.a.reduce((sum, x) => sum + times(x, name), n.k === "name" && n.v === name ? 1 : 0)

const FOLDED = new Set(["floor", "ceil", "round", "trunc", "sqrt", "abs", "pow", "min", "max", "sign", "log", "log2", "log10", "exp", "sin", "cos", "tan", "cbrt"])
const CONSTANTS = { Math, Number }
/** How a value becomes one of any type, and what it is taken for again: helpers in anys.blood. */
const WRAPPED = { f64: "of_number", str: "of_text", text: "of_text", bool: "of_flag", "Vec<Any>": "of_items", "Vec<f64>": "of_numbers", "Vec<str>": "of_texts", "Dict<str, Any>": "of_object", "Dict<str, f64>": "of_number_object", "Dict<str, str>": "of_text_object", Proto: "of_proto" }
const UNWRAPPED = { f64: "number", str: "text", text: "text", bool: "flag", "Vec<Any>": "items", "Vec<f64>": "numbers", "Vec<str>": "texts", "Dict<str, Any>": "object", "Dict<str, f64>": "number_object", "Dict<str, str>": "text_object" }
const RESERVED = ["ecma", "anys", "js", "runes", "std", "paint", "self"]
const same = name => name.toLowerCase().replaceAll("_", "")

// The \p{...} that helpers/src/runes.blood has.
const FAMILIES = new Set(["L", "Lu", "Ll", "Nd", "N", "P", "S", "Emoji_Presentation", "Extended_Pictographic"])

/** Refuse a regular expression that the helper doesn't know; say how many groups it has, which may repeat, and
 * whether every match is a string of whole characters, never empty. */
function readRegex(source, flags) {
  const no = why => cannot(`a regular expression with ${why}`)
  if (/[^gimsu]/.test(flags)) no(`the flag ${flags.match(/[^gimsu]/)[0]}`)
  const points = flags.includes("u"), families = new Set()
  if (points && flags.includes("i")) no("both the flags i and u")
  if (flags.includes("i") && /[^\x00-\x7f]/.test(source)) no("the i flag and other letters than ASCII")
  let i = 0, groups = 0, repeats = false, whole = true
  let sure = [] // the groups before this place that surely took something, which \1 can ask for again
  const escape = () => { // after the backslash
    const c = source[i++]
    if (points && (c === "p" || c === "P")) {
      const name = /^\{(\w+)\}/.exec(source.slice(i))
      if (!FAMILIES.has(name?.[1])) no(`\\${c}${source.slice(i, source.indexOf("}", i) + 1)}`)
      // The tables are those of one version.
      if (!/^17\./.test(process.versions.unicode)) no(`\\${c} in this version of Node`)
      families.add(name[1])
      i += name[0].length
      return c
    }
    if (/[1-9ckpP]/.test(c) || (c === "0" && /\d/.test(source[i] ?? ""))) no(`\\${c}`)
    if (c === "u" || c === "x") {
      const n = c === "u" ? 4 : 2, code = source.slice(i, i + n)
      if (!new RegExp(`^[0-9a-fA-F]{${n}}$`).test(code) || (flags.includes("i") && parseInt(code, 16) > 127)) no(`\\${c}`)
      if (parseInt(code, 16) > 0xd7ff) whole = false
      i += n
    } else if (/[a-zA-Z]/.test(c) && !/[bBdDsSwWnrtfv]/.test(c)) no(`\\${c}`)
    if (/[DSW]/.test(c)) whole = false
    return c
  }
  /** Each of these gives the shortest length it can match. */
  const choice = () => {
    const before = sure, one = () => { sure = [...before]; return sequence() }
    let least = one()
    while (source[i] === "|") { i++; least = Math.min(least, one()) }
    sure = before
    return least
  }
  const sequence = () => {
    let total = 0
    while (i < source.length && source[i] !== "|" && source[i] !== ")") {
      const before = groups
      let c = source[i++], least = 1, took = 0
      if (c === "^" || c === "$") { if (/[*+?{]/.test(source[i] ?? "")) no("a repeated edge"); continue }
      if (c === "\\" && /[1-9]/.test(source[i] ?? "")) {
        if (!sure.includes(Number(source[i])) || /\d/.test(source[i + 1] ?? "") || flags.includes("i")) no(`\\${source[i]}`)
        i++
        least = 0
      } else if (c === "\\") { c = escape(); if (c === "b" || c === "B") continue }
      else if (c === "[") {
        const member = () => {
          if (source[i++] !== "\\") { if (source[i - 1] > "\ud7ff") whole = false; return "" }
          const c = escape()
          if (points && /[DSWP]/.test(c)) no(`\\${c} in a class`)
          return c === "p" ? "many" : c === "B" ? no("\\B in a class") : /[dswDSW]/.test(c) ? "many" : ""
        }
        if (source[i] === "^") { i++; whole = false }
        while (source[i] !== "]") {
          const many = member()
          if (source[i] === "-" && source[i + 1] !== "]") { i++; if (member() || many) no("such a range") }
        }
        i++
      } else if (c === "(") {
        const ahead = /^\?[=!]/.test(source.slice(i))
        if (source[i] === "?") { if (source[i + 1] !== ":" && !ahead) no("(?" + source[i + 1]); i += 2 } else took = ++groups
        least = choice()
        i++
        if (ahead) {
          if (groups > before) no("a group in what is only looked at")
          if (/[*+?{]/.test(source[i] ?? "")) no("a repeated look ahead")
          continue
        }
      } else if (c === "{" || c === "}" || c === "]") no(`a bare ${c}`)
      else if (c === "." || c > "\ud7ff") whole = false
      const times = /^(?:[*+?]|\{(\d+)(,(\d*))?\})\??/.exec(source.slice(i))
      if (times) {
        i += times[0].length
        if (least === 0) no("a repeated part that can be empty")
        if (Number(times[1] ?? 0) > 100 || Number(times[3] ?? 0) > 100) no("so many repeats")
        if (groups > before) repeats = true
        least *= times[1] !== undefined ? Number(times[1]) : times[0][0] === "+" ? 1 : 0
      } else if (source[i] === "{") no("a bare {")
      else if (took) sure.push(took)
      total += least
    }
    return total
  }
  const least = choice()
  whole = least > 0 && (points || whole) // the u flag takes no half of a character
  return { groups, repeats, whole, families: [...families] }
}

function lower(p, f, tools, linked = false) {
  const { ts, checker } = p, K = ts.SyntaxKind, F = ts.TypeFlags
  // The object types with a place: their fields and the types of those.
  const lists = new Map()
  const listed = type => {
    const known = p.objects.get(type)
    if (!known) return ""
    const t = `L:${known.name}`
    if (!lists.has(t)) {
      const all = new Map()
      lists.set(t, all)
      for (const x of known.fields) all.set(x, () => kind(p, p.fieldType(p, checker.getPropertyOfType(type, x), f.node)) || p.describeFunction({ p, node: f.node }, p.fieldType(p, checker.getPropertyOfType(type, x), f.node))?.shape.of || "")
    }
    return t
  }
  if (linked) p = { ...p, kindOfObject: listed }
  const fieldOf = (t, name) => { const all = lists.get(t); return all?.has(name) ? all.get(name)() : "" }
  const variables = new Map() // symbol -> { name, type }
  const stands = new Map() // a parameter of a called function -> its argument
  const taken = new Set(RESERVED)
  let temporaries = 0, changed = false
  let pre // statements to run before the current one, or undefined where nothing may be moved there
  let loops = []

  const strip = e => {
    while (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e) || ts.isSatisfiesExpression(e) || ts.isTypeAssertionExpression(e)) e = e.expression
    return e
  }
  const symbolOf = id => {
    let s = checker.getSymbolAtLocation(id)
    if (s && s.flags & ts.SymbolFlags.Alias) s = checker.getAliasedSymbol(s)
    return s
  }
  /** `Buffer` of the global object, which node has. No value of a port is one. */
  const isBuffer = e => {
    e = strip(e)
    if (!ts.isPropertyAccessExpression(e) || e.name.text !== "Buffer") return false
    const d = ts.isIdentifier(strip(e.expression)) && symbolOf(strip(e.expression))?.valueDeclaration
    return !!d && ts.isVariableDeclaration(d) && !!(d.parent.flags & ts.NodeFlags.Const) && d.initializer?.getText() === "globalThis"
  }
  // A value of any type is only one where it is declared. Elsewhere it is what was found to be in it.
  const settledKind = t => (/\bAny\b/.test(t) ? "" : t)
  /** What a value of any type is by the type it has here. A key of an object can be a number too. */
  const foundIn = t => (t.isUnion() && t.types.some(x => x.flags & F.ESSymbolLike) ? "" : resultKind(p, t))
  const kindAt = e => settledKind(resultKind(p, checker.getTypeAtLocation(e)))
  const parts = e => { const t = checker.getTypeAtLocation(e); return t.isUnion() ? t.types : [t] }
  const has = (e, flag) => parts(e).some(t => t.flags & flag)
  const nullable = e => has(e, F.Null | F.Undefined)

  const claim = wanted => {
    let name = wanted
    for (let i = 2; taken.has(same(name)); i++) name = `${wanted}_${i}`
    taken.add(same(name))
    return name
  }
  const declare = (id, type) => {
    const s = checker.getSymbolAtLocation(id)
    let v = variables.get(s)
    if (!v) variables.set(s, v = { name: claim(id.text), type: "?" })
    if (type) widen(v, type)
    return v
  }
  const widen = (v, type) => {
    // What another function changes, or this one for its caller, stays a list of whole texts.
    const wide = v.strings ? join(v.type, type).replace(/\btext\b/g, "str") : join(v.type, type)
    if (wide !== v.type) { v.type = wide; changed = true }
  }
  const temporary = (what, value) => {
    const name = `${what}_${++temporaries}_`
    pre.push(node("let", name, value.t, [settled(value)]))
    return Object.assign(node("name", name, value.t), { hole: maybeHole(value) })
  }

  /** The part of `a?.b.c()` with the last question mark, which all after it waits for. */
  const asks = e => { while (e && ts.isOptionalChain(e) && !e.questionDotToken) e = strip(e.expression); return e?.questionDotToken ? e : undefined }
  const there = new Set() // those whose value is known to be there
  /** `a?.b.c()`: what it gives when `a` is there, and undefined otherwise. Nothing when `a` is something else than a value that may be missing. */
  const whenThere = e => {
    const by = ts.isOptionalChain(e) && asks(e)
    if (!by || there.has(by) || ts.isCallExpression(by)) return
    const before = pre?.length, count = temporaries
    let on = maybe(by.expression)
    if (!isOption(on.t) || isObject(inner(on.t)) || inner(on.t).startsWith("R:")) {
      if (pre) pre.length = before
      temporaries = count
      return
    }
    if (!plain(on)) on = pre ? temporary("kept", on) : cannot("?. on something that may be missing")
    there.add(by)
    const n = sure(apart(() => ex(e, "maybe")))
    there.delete(by)
    if (n.t === "none") cannot("?. on something that may be missing")
    if (n.t === "Any") return node("cond", "", "Any", [node("isnone", "", "bool", [on]), any("nothing", "Any"), n])
    const t = isOption(n.t) ? n.t : `Option<${n.t}>`
    return node("cond", "", t, [node("isnone", "", "bool", [on]), node("none", "", t), fit(n, t)])
  }

  /** The value in another type. What can't be converted surely is refused. */
  const fit = (n, t) => {
    if (n.t === t || t === "?") return n
    if (isFunction(n.t) && t === `Option<${n.t}>`) return node("fit", "", t, [n])
    if (n.k !== "none" && [n.t, t].some(x => isFunction(x) || isOption(x) && isFunction(inner(x)))) cannot("a function of another type")
    if (t === "Any" && isOption(n.t)) {
      // One that comes from a name that isn't there is undefined.
      const s = n.k === "name" && [...variables].find(([, v]) => v.name === n.v)?.[0]?.valueDeclaration
      if (s && ts.isVariableDeclaration(s) && s.parent.flags & ts.NodeFlags.Const && s.initializer && fromKeys(s.initializer) && plain(n)) return node("cond", "", "Any", [node("isnone", "", "bool", [n]), any("nothing", "Any"), wrapped(node("must", "", inner(n.t), [n]))])
      // Whether it is null or undefined isn't known. What asks for that traps.
      if (!plain(n) || inner(n.t) === "f64" && maybeHole(n)) cannot("a value that may be missing as one of any type")
      return node("cond", "", "Any", [node("isnone", "", "bool", [n]), any("unclear", "Any"), wrapped(node("must", "", inner(n.t), [n]))])
    }
    if (t === "Any") return wrapped(n)
    if (n.t === "Any" && isOption(t)) {
      if (!plain(n)) cannot("a value of any type used as one that may be missing")
      return node("cond", "", t, [any("is_nil", "bool", n), node("none", "", t), fit(fit(n, inner(t)), t)])
    }
    if (n.t === "Any") return any(UNWRAPPED[t] ?? cannot(`a value of any type used as ${t}`), t === "text" ? "str" : t, n)
    if (["Vec<Any>", "Dict<str, Any>"].includes(n.t) && isOption(t) && UNWRAPPED[inner(t)] && inner(t) !== n.t) return fit(fit(n, inner(t)), t)
    // Lists and objects one by one.
    if (/<(str, )?Any>$/.test(n.t) !== /<(str, )?Any>$/.test(t) && !isOption(n.t) && WRAPPED[n.t] && UNWRAPPED[t] && inner(n.t) !== "?") return fit(wrapped(n), t)
    if (n.t === "f64" && t === "Option<f64>" && maybeHole(n)) return node("call", "solid", t, [node("fit", "", t, [n])])
    if (n.t === "f64" && isOption(t)) n = sure(n)
    if (n.k === "list" && isVec(t)) return node("list", "", t, n.a.map(x => (x.k === "spread" ? node("spread", "", t, [fit(x.a[0], t)]) : fit(x, inner(t)))))
    if (isVec(n.t) && inner(n.t) === "?") return { ...n, t }
    if (n.k === "none" && isOption(t)) return node("none", "", t)
    if (n.k === "cond") return node("cond", "", t, [n.a[0], fit(n.a[1], t), fit(n.a[2], t)])
    const known = (from, to) => from === to || (isString(from) && isString(to)) || (isVec(from) && isVec(to) && isString(inner(from)) && isString(inner(to))) ||
      (isOption(to) && known(isOption(from) ? inner(from) : from, inner(to)))
    if (isOption(n.t) && !isOption(t)) return fit(node("must", "", inner(n.t), [n]), t)
    if (!known(n.t, t)) cannot(`${n.t || "an unknown type"} used as ${t}`)
    return node("fit", "", t, [n])
  }
  /** A value as one of any type. */
  const wrapped = n => {
    if (n.k === "none") return any(n.v === "null" ? "null" : "nothing", "Any")
    if (n.k === "cond") return node("cond", "", "Any", [n.a[0], wrapped(n.a[1]), wrapped(n.a[2])])
    if (n.k === "list" && n.a.every(x => x.k !== "spread")) return any("of_items", "Any", node("list", "", "Vec<Any>", n.a.map(x => fit(sure(x), "Any"))))
    if (n.t === "Vec<text>") n = node("fit", "", "Vec<str>", [n])
    const how = WRAPPED[n.t] ?? cannot(`${n.t || n.k} as a value of any type`)
    return any(how, "Any", n.t === "text" ? fit(n, "str") : sure(n))
  }
  // A variable that holds `xs[i]` may hold undefined, although its type says number. It is kept as a NaN of
  // its own, which arithmetic and comparisons can't tell from NaN; where they could be told apart it traps.
  const maybeHole = n => n.hole || (n.k === "own" && tools.holey.has(n.v)) || (n.k === "cond" && n.a.slice(1).some(maybeHole))
  const tainted = n => maybeHole(n) || (n.t !== "bool" && n.a.some(tainted))
  const settled = n => (n.t === "f64" && !maybeHole(n) && tainted(n) ? node("call", "plain", "f64", [n]) : n)
  const sure = n => (n.t === "f64" && maybeHole(n) ? node("call", "sure", "f64", [n]) : settled(n))
  const kept = (v, n) => {
    if (n.k === "at" && !n.v && n.t === "f64" && !n.counted) n = { ...n, v: "peek", hole: true }
    // A character is kept as one that may be missing, unless a variable of the function's own points at it.
    if (n.k === "at" && !n.v && n.t === "text" && n.a[0].t === "text" && !n.near) n = { ...n, v: "maybe", t: "Option<text>" }
    if (n.t === "f64" && maybeHole(n) && !v.hole) { v.hole = true; changed = true }
    return settled(n)
  }
  const units = n => fit(n, "text")
  /** A string as it is, or cannot. */
  const string = n => (isOption(n.t) && isString(inner(n.t)) ? node("must", "", inner(n.t), [n]) : isString(n.t) ? n : cannot(`${n.t || n.k} as a string`))
  const num = e => {
    const n = ex(e, "num")
    if (n.t === "Any") return any("to_number", "f64", n)
    if (n.t === "bool") return node("cond", "", "f64", [n, number(1), number(0)])
    return fit(n, "f64")
  }

  const mapData = e => {
    // A constant Map or object: its keys and values.
    e = strip(e)
    if (!ts.isIdentifier(e)) return
    const d = symbolOf(e)?.valueDeclaration
    if (!d || !ts.isVariableDeclaration(d) || !d.initializer || !(d.parent.flags & ts.NodeFlags.Const) || d.parent.parent.parent.kind !== K.SourceFile) return
    const init = strip(d.initializer)
    let pairs, object = false
    if (ts.isNewExpression(init) && init.expression.getText() === "Map" && init.arguments?.length === 1 && ts.isArrayLiteralExpression(strip(init.arguments[0])))
      pairs = strip(init.arguments[0]).elements.map(x => { x = strip(x); return ts.isArrayLiteralExpression(x) && x.elements.length === 2 ? [ex(x.elements[0]), ex(x.elements[1])] : cannot("a Map built like this") })
    else if (ts.isObjectLiteralExpression(init)) {
      object = true
      pairs = init.properties.map(x => ts.isPropertyAssignment(x) && !ts.isComputedPropertyName(x.name) ? [node("str", x.name.text, "str"), ex(x.initializer)] : cannot("an object like this"))
    } else return
    if (!pairs.length) return
    const list = i => { const t = pairs.map(x => x[i].t).reduce(join); return node("list", "", `Vec<${t}>`, pairs.map(x => fit(x[i], t))) }
    return { keys: list(0), values: list(1), object }
  }
  const pick = (data, key) => {
    if (!["str", "f64"].includes(inner(data.keys.t))) cannot("a Map with such keys")
    const of = inner(data.values.t)
    return node("call", data.object ? "pick object" : "pick", isOption(of) ? cannot("a Map of optional values") : `Option<${of}>`, [data.keys, data.values, fit(key, inner(data.keys.t))])
  }

  /** `xs[i]`. `mode`: "num" where a missing one counts as NaN or false, "maybe" to keep that it is
   * missing, "row" where using a missing one throws a TypeError, or "" where that must not happen. */
  const element = (e, mode) => {
    const data = mapData(e.expression)
    if (data) {
      const found = pick(data, ex(e.argumentExpression))
      return mode === "maybe" ? found : node("must", "", inner(found.t), [found])
    }
    const on = receiver(e.expression)
    if (isDict(on.t)) {
      return entry(on, propertyName(e.argumentExpression), mode)
    }
    if (on.t === "Any") {
      const named = /^Symbol\.(isConcatSpreadable|iterator|toStringTag)$/.exec(e.argumentExpression.getText())
      if (named) return any("symbol_of?", "Any", on, node("str", named[1], "str"))
      const key = ex(e.argumentExpression)
      if (key.t === "Any") return any("property?", "Any", on, any("key", "str", key))
      return isString(key.t) ? any("property?", "Any", on, fit(key, "str")) : key.t === "f64" ? any("at?", "Any", on, key) : cannot("an element of any value")
    }
    if (on.t === "Vec<Any>" && kindAt(strip(e.argumentExpression)) === "str") return any("property?", "Any", wrapped(on), propertyName(strip(e.argumentExpression)))
    const at = num(e.argumentExpression)
    if (on.t === "Vec<Any>") return any("item", "Any", on, at)
    if (isTuple(on.t)) return at.k === "num" && [...SIMPLE, "Any"].includes(partsOf(on.t)[at.v]) ? node("part", at.v, partsOf(on.t)[at.v], [on]) : cannot("a tuple at a position that varies")
    if (isString(on.t)) {
      if (mode === "row" || mode === "num") mode = ""
      const i = strip(e.argumentExpression)
      return Object.assign(node("at", mode, mode === "maybe" ? "Option<text>" : "text", [units(on), at]),
        { near: ts.isIdentifier(i) && !ts.isParameter(symbolOf(i)?.valueDeclaration ?? i) })
    }
    if (!isVec(on.t)) cannot(`an element of ${on.t || "an object"}`)
    let of = inner(on.t)
    if (mode === "num" && of !== "f64" && of !== "bool") mode = ""
    // One past the end is seen where it is used.
    if (isObject(of) && mode !== "row") mode = "maybe"
    if (mode === "maybe") return isOption(of) ? cannot("an element that may be missing twice") : node("at", "maybe", `Option<${of}>`, [on, at])
    const n = node("at", mode, of, [on, at])
    // The position of a counting loop is hardly ever outside.
    const i = strip(e.argumentExpression), d = ts.isIdentifier(i) && symbolOf(i)?.valueDeclaration
    n.counted = !!d && ts.isVariableDeclaration(d) && ts.isForStatement(d.parent.parent)
    return n
  }

  /** The key of an object: a number is written out. */
  /** A function of the language, also under the name of a constant. */
  const builtIn = e => {
    const d = ts.isIdentifier(e) && !variables.has(symbolOf(e)) && symbolOf(e)?.valueDeclaration
    return (d && ts.isVariableDeclaration(d) && d.initializer && d.parent.flags & ts.NodeFlags.Const ? strip(d.initializer) : e).getText()
  }
  /** What an object has under a name. A value of any type can say itself that there is none. */
  const entry = (on, name, mode) => {
    const found = node("call", "dict.get", `Option<${pair(on.t)[1]}>`, [on, name])
    return pair(on.t)[1] === "Any" ? any("or_nothing", "Any", found) : mode === "maybe" ? found : must(found)
  }
  /** A key to look for, which is no property's name when it is a symbol. */
  const keyOf = e => { const n = ex(e); return n.t === "Any" ? any("key", "str", n) : fit(shown(sure(n)), "str") }
  /** Whether an object has a property of its own. */
  const hasKey = (n, key) => {
    if (n.t === "Any") return any("has_own?", "bool", n, keyOf(key))
    if (n.t === "Vec<f64>") return node("call", "array.has", "bool", [n, num(key)])
    return isDict(n.t) ? node("call", "dict.has", "bool", [n, propertyName(key)]) : cannot("hasOwnProperty")
  }
  /** `Object(x)`, which is x where only its properties are looked at. */
  const unboxed = e => {
    const s = strip(e)
    return ts.isCallExpression(s) && s.expression.getText() === "Object" && s.arguments.length === 1 ? any("opened", "Any", fit(maybe(s.arguments[0]), "Any")) : maybe(e)
  }
  const propertyName = e => fit(shown(sure(ex(e))), "str")
  /** What a set or a map goes over. */
  const itemsOf = (n, what = "") => {
    if (isSet(n.t)) return node("call", "set.items", `Vec<${inner(n.t)}>`, [n])
    const [key, value] = pair(n.t)
    return node("call", `${isDict(n.t) ? "dict" : "map"}.${what}`, `Vec<${what === "values" ? value : key}>`, [n])
  }
  /** A value for an array: an object that is surely there by its type isn't optional in it. */
  const present = e => { const n = ex(e); return isOption(n.t) && isObject(inner(n.t)) && !nullable(e) ? must(n) : n }
  /** What a method or an element is taken from. */
  /** A value in a template. A missing string is written as what it is. */
  const spelled = (n, e) => {
    if (!isOption(n.t)) return n
    if (!isString(inner(n.t)) || has(e, F.Null) === has(e, F.Undefined)) return must(n)
    return node("orelse", "", inner(n.t), [n, fit(node("str", has(e, F.Null) ? "null" : "undefined", "str"), inner(n.t))])
  }
  const must = n => node("must", "", inner(n.t), [n])
  const receiver = e => {
    const n = ex(e, "row")
    return isOption(n.t) ? node("must", "", inner(n.t), [n]) : n
  }

  /** `whole`: the array that is gone over, which a callback also gets. */
  const callback = (e, given, whole, sorting = false) => {
    e = strip(e)
    if (whole?.k === "name" && (ts.isArrowFunction(e) || ts.isFunctionExpression(e)) && e.parameters.length === given.length + 1 && ts.isIdentifier(e.parameters[given.length].name)) {
      const s = checker.getSymbolAtLocation(e.parameters[given.length].name)
      stands.set(s, whole)
      const g = callback(ts.isArrowFunction(e) ? { ...e, parameters: e.parameters.slice(0, given.length), __proto__: Object.getPrototypeOf(e) } : cannot("a callback that takes more arguments"), given)
      stands.delete(s)
      return g
    }
    if (ts.isIdentifier(e)) {
      const handed = variables.get(symbolOf(e))
      const surely = handed && theFunction(handed)
      if (surely?.k && nullable(e) && !sorting) cannot("a callback that may be missing")
      if (surely) {
        const vars = surely.type.slice(3).split(") -> ")[0].split(", ").map((_, i) => ({ name: `item_${++temporaries}_`, t: given[i] ?? cannot("a function that takes more than it's given") }))
        return { names: vars, body: callGiven(surely, vars.map(v => node("name", v.name, v.t))) }
      }
      const target = ownFunction(e)
      if (target) {
        const n = target.node.parameters.length
        if (n > given.length) cannot("a callback that takes more arguments")
        const vars = given.map(t => ({ name: `item_${++temporaries}_`, t }))
        return { names: vars.slice(0, n), body: own(target, vars.slice(0, n).map(v => node("name", v.name, v.t))) }
      }
      if (["String", "Number", "Boolean"].includes(e.text)) {
        const v = { name: `item_${++temporaries}_`, t: given[0] }, x = node("name", v.name, v.t)
        return { names: [v], body: e.text === "String" ? shown(x) : e.text === "Number" ? toNumber(x) : truth(x) }
      }
    }
    if (!ts.isArrowFunction(e) && !ts.isFunctionExpression(e)) cannot("a callback that isn't written in place")
    if (e.parameters.length > given.length) cannot("a callback that takes more arguments")
    if (e.modifiers?.length || e.asteriskToken) cannot("an async callback")
    const names = e.parameters.map((x, i) => {
      // ([key, value]) => ..: the parts of a tuple by their places.
      if (ts.isArrayBindingPattern(x.name) && isTuple(given[i]) && !x.dotDotDotToken && !x.initializer) {
        const v = { name: `item_${++temporaries}_`, t: given[i] }, parts = partsOf(given[i])
        x.name.elements.forEach((y, k) => {
          if (ts.isOmittedExpression(y)) return
          const s = ts.isIdentifier(y.name) && !y.initializer && !y.dotDotDotToken && parts[k] ? checker.getSymbolAtLocation(y.name) : cannot("a callback with such parameters")
          if (writtenIn(e.body, s)) cannot("a callback that changes its parameters")
          stands.set(s, node("part", String(k), parts[k], [node("name", v.name, v.t)]))
        })
        return v
      }
      if (!ts.isIdentifier(x.name) || x.initializer || x.dotDotDotToken) cannot("a callback with such parameters")
      const v = declare(x.name, given[i])
      return { name: v.name, t: v.type }
    })
    const outer = [pre, loops]
    pre = undefined
    loops = []
    const body = ts.isBlock(e.body) ? valued([...e.body.statements]) : ex(e.body)
    ;[pre, loops] = outer
    return { names, body }
  }
  /** The value a block returns. Every return must come last. */
  const returns = s => {
    if (ts.isReturnStatement(s)) return true
    if (ts.isFunctionLike(s)) return false
    return !!ts.forEachChild(s, returns)
  }
  const valued = list => {
    const out = []
    while (list.length) {
      const s = list.shift()
      if (!returns(s)) { out.push(...statement(s)); continue }
      let last
      if (ts.isReturnStatement(s)) last = s.expression ? ex(s.expression) : node("none", "", "none")
      else if (ts.isIfStatement(s)) {
        const block = x => (ts.isBlock(x) ? [...x.statements] : [x])
        const then = block(s.thenStatement)
        if (!always(then)) cannot("a callback with such returns")
        const a = valued(then), b = valued([...(s.elseStatement ? block(s.elseStatement) : []), ...list])
        const t = join(a.t, b.t)
        last = node("cond", "", t, [condition(s.expression), fit(a, t), fit(b, t)])
      } else cannot("a callback with such returns")
      return out.length ? node("valued", "", last.t, [...out, last]) : last
    }
    return node("valued", "", "none", out)
  }
  const always = list => list.some(s => ts.isReturnStatement(s) || (ts.isBlock(s) && always([...s.statements])) ||
    (ts.isIfStatement(s) && s.elseStatement && always([s.thenStatement]) && always([s.elseStatement])))

  /** Whether there is a call in it to a function that changes what it is given. */
  const changesSome = e => {
    const target = ts.isCallExpression(e) && ownFunction(strip(e.expression))
    return !!target && !!p.changesOf(p).get(target)?.names.length || !ts.isFunctionLike(e) && !!ts.forEachChild(e, changesSome)
  }
  const ownFunction = e => {
    const s = symbolOf(e), d = s && p.declarationOf(s)
    return d && p.functions.find(g => g.whole === d || g.node === d || (ts.isVariableDeclaration(d) && g.node === d.initializer))
  }
  const isFunction = t => t.startsWith("fn(")
  /** Its type, without the names of those that a test hands over. */
  const handed = described => (/^(Option<)?(Vec<)?fn\(/.test(described ?? "") ? described.replace(/\{[^}]*\}/, "") : "")
  /** A function that was handed over, also one that may be missing: calling that throws a TypeError, but the types say it's there. */
  const theFunction = (v, how = "") => (isFunction(v.type) ? v : isOption(v.type) && isFunction(inner(v.type)) ? Object.assign(node("must", how, inner(v.type), [node("name", v.name, v.type)]), { type: inner(v.type) }) : undefined)
  /** A call to a function that was handed over, with no more than it takes. */
  const callGiven = (v, args) => {
    const [takes, gives] = v.type.slice(3).split(") -> "), types = takes.split(", ")
    if (args.length < types.length || !args.slice(types.length).every(plain)) cannot("a call to a function with other arguments than it takes")
    return node("call", "given", gives, [v.k ? v : node("name", v.name, v.type), ...types.map((t, i) => fit(args[i], t))])
  }
  /** What a function of one expression gives, worked out here: a character that is handed over may be half of one, which no string of a port can be. */
  const inPlace = (target, args) => {
    const b = target.node.body, e = !ts.isBlock(b) ? b : b.statements.length === 1 && ts.isReturnStatement(b.statements[0]) ? b.statements[0].expression : undefined
    if (!e || expanding.has(target) || args.length !== target.node.parameters.length || !args.every(plain) || !target.node.parameters.every(x => ts.isIdentifier(x.name) && !x.initializer)) return
    const symbols = target.node.parameters.map(x => checker.getSymbolAtLocation(x.name))
    expanding.add(target)
    symbols.forEach((s, i) => stands.set(s, args[i]))
    const n = apart(() => ex(e))
    symbols.forEach(s => stands.delete(s))
    expanding.delete(target)
    return n
  }
  const expanding = new Set()
  /** `e`: whether it is called for what it does. */
  const own = (target, args, e = false) => {
    // It works on the lists of objects too, or it takes and gives objects by their fields.
    const key = `${target.module}.${target.name}`, changing = linked && tools.changing.has(target)
    // One that changes an object in a copy of its own is written both ways from now on: here the object itself has to change.
    if (changing && !tools.heap.has(key) && !tools.single.has(key)) { tools.both.add(key); tools.heap.set(key, { writes: new Set(), arrays: new Set() }) }
    const shares = linked ? tools.heap.get(key) : undefined
    if (!linked && tools.heap.has(key) && !tools.both.has(key)) cannot(`a call to ${target.name}, which works on objects`)
    if (target.split) cannot(`a call to ${target.name}, which gives back a function`)
    const params = target.node.parameters
    if (args.slice(0, params.at(-1)?.dotDotDotToken ? params.length - 1 : args.length).some(x => x?.k === "spread")) cannot("a call with ...")
    if (params.at(-1)?.dotDotDotToken) {
      const t = kind(p, checker.getTypeAtLocation(params.at(-1))), first = params.length - 1
      if (!isVec(t) || args.length < first && !params.slice(args.length, first).every(x => x.initializer)) cannot(`a call to ${target.name}`)
      while (args.length < first) args.push(undefined)
      args = [...args.slice(0, first), node("list", "", t, args.slice(first).map(n => (n.k === "spread" ? node("spread", "", t, [fit(n.a[0], t)]) : fit(sure(n), inner(t)))))]
    }
    if (args.length > params.length) cannot("a call with too many arguments")
    const here = args.some((x, i) => x?.t === "text" && kind(p, checker.getTypeAtLocation(params[i])) === "str") && inPlace(target, args)
    if (here) return here
    const all = params.map((x, i) => {
      const whole = !linked && args[i]?.t.startsWith("R:") && args[i].t === `R:${p.objects.get(checker.getTypeAtLocation(x))?.name}` ? args[i].t : ""
      const t = whole || (p.sortsKeys(p, target, x) ? "Any" : kind(p, checker.getTypeAtLocation(x))) || handed(p.signatureOf(p, target).params[i].kind)
      if (!t) cannot(`a call to ${target.name}`)
      let given = args[i]
      if (given && x.initializer && (given.k === "none" || isOption(given.t))) cannot("undefined given for a default")
      if (!given && x.initializer) given = apart(() => ex(x.initializer))
      const item = checker.isArrayType(checker.getTypeAtLocation(x)) && checker.getTypeArguments(checker.getTypeAtLocation(x))[0]
      if (given && t === "Vec<str>" && ["Vec<Any>", "Any"].includes(given.t) && item && !(item.flags & F.StringLike)) given = any("keys_of", "Vec<str>", fit(given, "Vec<Any>"))
      // The key of an object is a string here.
      if (given && t === "str" && ["f64", "Any"].includes(given.t) && !(checker.getTypeAtLocation(x).flags & F.StringLike)) given = shown(sure(given))
      if (given?.t === "Vec<text>" && given.k === "name" && t === "Vec<str>" && p.changesOf(p).get(target).names.includes(x.name.text)) {
        const v = [...variables.values()].find(v => v.name === given.v)
        if (v) { v.strings = changed = true; v.type = t; given = { ...given, t } }
      }
      if (given?.t === "Vec<text>" && /^(Option<)?Vec<str>/.test(t)) cannot("characters handed over, which may be halves of one")
      let n = fit(given ? sure(given) : node("none", "", "none"), t)
      if (isObject(n.t) && !shares) {
        // The next time it is read as one that works on the lists as well.
        if (!tools.single.has(key)) tools.both.add(key)
        n = spread(n)
      }
      // Defaults further on can use this one.
      if (i + 1 < params.length && ts.isIdentifier(x.name)) stands.set(checker.getSymbolAtLocation(x.name), n)
      return n
    })
    if (tellsApart(target)) apartFrom(all)
    const c = p.changesOf(p).get(target)
    if (c.trouble) cannot(`a call to ${target.name}, which changes its argument`)
    for (const name of c.names) {
      const i = params.findIndex(x => ts.isIdentifier(x.name) && x.name.text === name)
      if (isObject(bare(all[i].t)) && !c.moved.has(name)) continue
      // A list that is made for the call.
      if (args[i] && pre && isVec(all[i].t) && (all[i].k === "list" || all[i].k === "call" && all[i].v === "array.slice")) all[i] = temporary("made", all[i])
      if (all[i].t === "Any" && all[i].k === "name" && !ofItsOwn([...variables].find(([, v]) => v.name === all[i].v)?.[0])) cannot(`a call to ${target.name}, which changes what may have another name`)
      if (!args[i] || all[i].k !== "name") cannot(`a call to ${target.name}, which changes what has no name here`)
      all[i] = node("lend", "", all[i].t, [all[i]])
    }
    for (const x of params) stands.delete(checker.getSymbolAtLocation(x.name))
    if (shares) all.push(node("heap", [...shares.writes].join(" "), "", [node("reads", [...shares.arrays].join(" "))]))
    const itself = c.gives && !e && pre ? all[params.findIndex(x => ts.isIdentifier(x.name) && x.name.text === c.gives)] : undefined
    if (itself && isObject(itself.t) && itself.k === "name") {
      pre.push(node("run", "", "", [node("own", `${target.module}.${target.name}`, "none", all)]))
      return itself
    }
    const t = c.silent || c.gives ? "none" : resultKind(p, checker.getSignatureFromDeclaration(target.node).getReturnType())
    if (t === "none" && !e) cannot(`a call to ${target.name} for its value`)
    const done = node("own", `${target.module}.${target.name}`, t || cannot(`a call to ${target.name}`), all)
    if (isObject(done.t) && !shares) return gathered(done)
    if (e || !pre || !shares && !all.some(x => x.k === "lend")) return done
    // Before the statement, so that what it changes is seen by what comes after it.
    done.rebinds = target.method ? p.rebinds(p, target) : []
    return temporary("given", done)
  }

  /** An object as a record of its own, for a function that only reads it, and the other way around. */
  const spread = n => {
    const names = [...lists.get(n.t).keys()], on = ready(n)
    return node("record", names.join(" "), `R:${n.t.slice(2)}`, names.map(x => property(on, x)))
  }
  const gathered = n => {
    const names = [...lists.get(n.t).keys()], t = n.t, from = pre ? temporary("given", { ...n, t: `R:${t.slice(2)}` }) : cannot("an object made here")
    return node("make", names.join(" "), t, names.map(x => node("field", x, fieldOf(t, x), [from])))
  }
  /** A new object, from what is written in place. */
  const make = (e, t) => {
    const values = new Map(), all = lists.get(t)
    for (const x of e.properties) {
      if (ts.isSpreadAssignment(x)) {
        const on = ready(ex(x.expression))
        if (on.t !== t) cannot("an object like this")
        for (const name of all.keys()) values.set(name, property(on, name))
      } else if (ts.isShorthandPropertyAssignment(x)) values.set(x.name.text, shorthand(x.name))
      else if (ts.isPropertyAssignment(x) && !ts.isComputedPropertyName(x.name)) values.set(x.name.text, nullable(x.initializer) ? maybe(x.initializer) : ex(x.initializer))
      else cannot("an object like this")
    }
    return filledObject(t, values)
  }
  /** The one object type that has just these fields. */
  const alike = type => {
    const names = checker.getPropertiesOfType(type).map(x => x.name).sort().join(" ")
    const all = [...p.objects].filter(([, known]) => [...known.fields].sort().join(" ") === names).map(([t]) => listed(t))
    const kinds = t => [...lists.get(t).keys()].every(x => { const own = kind(p, checker.getTypeOfSymbolAtLocation(checker.getPropertyOfType(type, x), f.node)), of = fieldOf(t, x); return own && (own === of || `Option<${own}>` === of) })
    const found = [...new Set(all)].filter(kinds)
    return found.length === 1 ? found[0] : ""
  }
  const filledObject = (t, values) => {
    const names = [...lists.get(t).keys()]
    if ([...values.keys()].some(k => !names.includes(k))) cannot("an object like this")
    return node("make", names.join(" "), t, names.map(x => {
      const of = fieldOf(t, x) || cannot(`the property ${x}`)
      return values.has(x) ? fit(sure(values.get(x)), of) : isOption(of) ? node("none", "", of) : cannot("an object like this")
    }))
  }
  /** `new Node()` of a class without a constructor. */
  const initial = (e, t) => {
    const c = checker.getTypeAtLocation(e).symbol?.valueDeclaration
    if (!c || e.arguments?.length || c.members.some(ts.isConstructorDeclaration) || c.heritageClauses?.some(h => h.token === K.ExtendsKeyword)) cannot(`new ${e.expression.getText()}`)
    return filledObject(t, new Map(c.members.filter(m => ts.isPropertyDeclaration(m) && m.initializer).map(m => [m.name.text, apart(() => ex(m.initializer))])))
  }
  /** A function that is handed over where it is written. In a port it stands by itself, so it can't use what is around it. */
  const written = e => {
    const type = checker.getContextualType(e), t = type ? handed(p.describeFunction({ p, node: f.node }, checker.getNonNullableType(type))?.kind) : ""
    if (!t) cannot("a function as a value")
    const [takes, gives] = t.slice(3).split(") -> "), g = callback(e, takes.split(", ")), own = new Set(g.names.map(x => x.name))
    const look = (n, use) => { if (n.k === "let") own.add(n.v); if (n.k === "for" || n.k === "each") for (const x of n.a) if (x.k === "name") own.add(x.v); if (use && n.k === "name" && !own.has(n.v)) cannot("a function that uses what is around it"); n.a.forEach(x => look(x, use)) }
    look(g.body, false)
    look(g.body, true)
    while (g.names.length < takes.split(", ").length) g.names.push({ name: `item_${++temporaries}_`, t: takes.split(", ")[g.names.length] })
    return node("lambda", "", t, [...g.names.map(x => node("name", x.name, x.t)), fit(sure(g.body), gives)])
  }
  const passed = args => args.map(x => {
    if (!ts.isSpreadElement(x)) return nullable(x) ? maybe(x) : ex(x)
    const xs = ex(x.expression)
    return isVec(xs.t) ? node("spread", "", xs.t, [xs]) : cannot("a call with ...")
  })
  /** A call of a method on an object, or of a static one. */
  const methodCall = (e, forEffect = false) => {
    const f = strip(e.expression), g = ts.isPropertyAccessExpression(f) && p.methodOf(p, f)
    if (!g && linked && ts.isPropertyAccessExpression(f) && isObject(bare(kindAt(f.expression))) && isFunction(fieldOf(bare(kindAt(f.expression)), f.name.text))) {
      const held = property(led(f.expression), f.name.text)
      return callGiven({ ...held, type: held.t }, e.arguments.map(x => sure(ex(x))))
    }
    if (!g || g.method.how === "get") return
    if (e.questionDotToken || f.questionDotToken) cannot("?. on a method")
    const object = linked || g.method.how === "static" ? undefined : ts.isIdentifier(strip(f.expression)) && ex(f.expression)
    if (object === false || object && !object.t.startsWith("R:")) cannot("a method of an object")
    return own(g, [...(g.method.how === "static" ? [] : [object ?? led(f.expression)]), ...passed([...e.arguments])], forEffect)
  }

  const shown = n => (isString(n.t) ? n : n.t === "Any" ? any("to_text", "str", n) : ["f64", "bool"].includes(n.t) ? node("concat", "", "str", [n]) : cannot(`${n.t || n.k} as a string`))
  /** A string to read a number from. Half a pair is no digit and no space, whatever stands in for it. */
  const digits = n => (n.t === "text" ? node("call", "str.toWellFormed", "str", [n]) : fit(shown(n), "str"))
  const toNumber = n => (n.t === "f64" ? n : n.t === "Any" ? any("to_number", "f64", n) : n.t === "bool" ? node("cond", "", "f64", [n, number(1), number(0)]) :
    isString(n.t) ? node("call", "Number", "f64", [digits(n)]) : cannot(`Number() of ${n.t}`))
  const concat = list => {
    const all = list.flatMap(n => (n.k === "concat" ? n.a : [n])).map(n => (["str", "text", "f64", "bool"].includes(n.t) ? n : n.t === "Any" ? shown(n) : cannot(`${n.t || n.k} in a string`)))
    return node("concat", "", all.some(n => n.t === "text") ? "text" : "str", all)
  }

  const truth = n => {
    if (n.t === "bool") return n
    if (n.t === "Any") return any("truthy", "bool", n)
    if (isObject(n.t) || isFunction(n.t)) return node("bool", "true", "bool")
    if (isOption(n.t) && isObject(inner(n.t))) return node("not", "", "bool", [node("isnone", "", "bool", [n])])
    if (n.t === "none") return node("bool", "false", "bool")
    if (isVec(n.t) || isDict(n.t) || isMap(n.t) || isSet(n.t)) return node("bool", "true", "bool")
    if (["f64", "str", "text"].includes(n.t)) return node("truth", "", "bool", [n])
    if (isOption(n.t)) return node("and", "", "bool", [node("not", "", "bool", [node("isnone", "", "bool", [n])]), truth(node("must", "", inner(n.t), [n]))])
    cannot(`${n.t || n.k} as a condition`)
  }
  /** match() used only to see whether there is one. */
  const matching = e => {
    if (!ts.isCallExpression(e) || !ts.isPropertyAccessExpression(e.expression) || e.expression.name.text !== "match" || e.arguments.length !== 1) return
    const pattern = regex(e.arguments[0])
    return pattern && node("call", "regex.test", "bool", [...pattern.nodes, units(receiver(e.expression.expression))])
  }
  const isLogic = e => ts.isBinaryExpression(e) && [K.AmpersandAmpersandToken, K.BarBarToken].includes(e.operatorToken.kind)
  /** x === null || x === undefined, in any order. */
  const missingHere = s => {
    const [l, r] = [strip(s.left), strip(s.right)], sides = [l, r].map(e => ts.isBinaryExpression(e) && e.operatorToken.kind === K.EqualsEqualsEqualsToken && ts.isIdentifier(strip(e.left)) && { name: strip(e.left), what: NOTHING(strip(e.right)) })
    if (sides.some(x => !x) || sides[0].name.text !== sides[1].name.text || [...sides.map(x => x.what)].sort().join() !== "null,undefined") return
    const n = maybe(sides[0].name)
    return isOption(n.t) ? node("isnone", "", "bool", [n]) : n.t === "Any" ? any("is_nil", "bool", n) : undefined
  }
  const objectHere = s => {
    const [l, r] = [strip(s.left), strip(s.right)], is = (e, kinds) => ts.isBinaryExpression(e) && kinds.includes(e.operatorToken.kind)
    for (const [a, b] of [[l, r], [r, l]]) {
      if (!is(a, [K.EqualsEqualsEqualsToken, K.EqualsEqualsToken]) || !ts.isTypeOfExpression(strip(a.left)) || strip(a.right).text !== "object") continue
      const x = strip(strip(a.left).expression)
      if (!ts.isIdentifier(x) || !is(b, [K.ExclamationEqualsEqualsToken, K.ExclamationEqualsToken]) || NOTHING(strip(b.right)) !== "null" || strip(b.left).text !== x.text) continue
      const n = maybe(x)
      if (n.t === "Any") return any("is_object", "bool", n)
    }
  }
  /** An expression as a condition. */
  const condition = e => {
    const s = strip(e)
    // typeof x === "object" && x !== null: both of null and undefined are no.
    const whole = isLogic(s) && s.operatorToken.kind === K.AmpersandAmpersandToken && objectHere(s)
    if (whole) return whole
    const missing = isLogic(s) && s.operatorToken.kind === K.BarBarToken && missingHere(s)
    if (missing) return missing
    if (isLogic(s)) {
      const or = s.operatorToken.kind === K.BarBarToken, left = condition(s.left), outer = pre
      if (!outer) return node(or ? "or" : "and", "", "bool", [left, condition(s.right)])
      const own = pre = []
      const right = condition(s.right)
      pre = outer
      if (!own.length) return node(or ? "or" : "and", "", "bool", [left, right])
      // What the right side changes, it changes only when it is asked for.
      const kept = temporary("either", left)
      pre.push(node("if", "", "", [or ? node("not", "", "bool", [kept]) : kept, node("block", "", "", [...own, node("set", "", "bool", [kept, right])]), node("block")]))
      return kept
    }
    if (ts.isPrefixUnaryExpression(s) && s.operator === K.ExclamationToken) return node("not", "", "bool", [condition(s.operand)])
    const match = matching(s)
    if (match) return match
    return truth(ts.isElementAccessExpression(s) ? element(s, ["f64", "bool"].includes(kindAt(s)) ? "num" : "maybe") : ts.isIdentifier(s) ? maybe(s) : ex(s, "num"))
  }
  /** Something that may not run at all, so nothing in it can be moved ahead. */
  const apart = make => {
    const outer = pre
    pre = undefined
    const n = make()
    pre = outer
    return n
  }
  /** A value that may be missing. */
  const maybe = e => {
    const s = under.get(ts.isIdentifier(strip(e)) && symbolOf(strip(e))) ?? strip(e)
    if (ts.isElementAccessExpression(s)) return element(s, "maybe")
    if (ts.isIdentifier(s) && variables.has(symbolOf(s))) { const v = variables.get(symbolOf(s)); return Object.assign(node("name", v.name, v.type), { hole: v.hole }) }
    return ex(s, "maybe")
  }

  /** Two values of any type may be one object, which here would be two. Not when they come from arguments of their own. */
  const apartFrom = all => {
    const seen = new Set()
    // const old = o[key]: what is in an argument.
    const from = v => {
      const s = [...variables].find(([, x]) => x.name === v)?.[0], d = s?.valueDeclaration
      let e = d && ts.isVariableDeclaration(d) && d.initializer && d.parent.flags & ts.NodeFlags.Const && strip(d.initializer)
      if (!e || !ts.isElementAccessExpression(e) && !ts.isPropertyAccessExpression(e)) return v
      while (ts.isElementAccessExpression(e) || ts.isPropertyAccessExpression(e)) e = strip(e.expression)
      return ts.isIdentifier(e) && variables.has(symbolOf(e)) ? from(variables.get(symbolOf(e)).name) : v
    }
    const names = (n, out) => { if (n.k === "name" && n.t === "Any") out.add(from(n.v)); n.a.forEach(x => names(x, out)); return out }
    // A text or a number isn't an object, whatever it was made of.
    const sides = all.filter(n => /\bAny\b/.test(n.t)).map(n => names(n, new Set())).filter(x => x.size)
    if (sides.length < 2) return
    for (const side of sides) for (const x of side) {
      const s = [...variables].find(([, v]) => v.name === x)?.[0], d = s?.valueDeclaration
      if (seen.has(x) || !d || !ts.isParameter(d) || d.parent !== f.node) cannot("two values of any type that may be the same one")
      seen.add(x)
    }
  }
  /** What something is the prototype of is no argument. */
  const isPrototype = e => {
    e = strip(e)
    if (ts.isConditionalExpression(e)) return [e.whenTrue, e.whenFalse].every(isPrototype)
    const d = ts.isIdentifier(e) && symbolOf(e)?.valueDeclaration
    return !!d && ts.isVariableDeclaration(d) && !!d.initializer && !!(d.parent.flags & ts.NodeFlags.Const) && isPrototype(d.initializer) || ts.isPropertyAccessExpression(e) && e.name.text === "prototype"
  }
  /** Whether it matters to a function that two values it gets are one object: it compares them, looks for one, or changes it. */
  const tellsApart = (g, seen = new Set()) => {
    if (seen.has(g)) return false
    seen.add(g)
    if (p.changesOf(p).get(g)?.names.length) return true
    const plainly = x => !!(checker.getTypeAtLocation(x).flags & (F.StringLike | F.NumberLike | F.BooleanLike | F.Undefined | F.Null))
    const visit = n => {
      if (ts.isBinaryExpression(n) && /^[!=]==?$/.test(n.operatorToken.getText()) && !plainly(n.left) && !plainly(n.right) || ts.isSwitchStatement(n) && !plainly(n.expression) || ts.isNewExpression(n)) return true
      if (ts.isIdentifier(n) && ownFunction(n)) return tellsApart(ownFunction(n), seen)
      if (ts.isCallExpression(n)) {
        const on = strip(n.expression)
        if (!(ts.isIdentifier(on) && ownFunction(on)) && (!ts.isPropertyAccessExpression(on) || !/^(isArray|keys|values|entries|hasOwn|concat|slice|push|map|filter|forEach|some|every|join|toString|floor|isInteger|isFinite|isNaN)$/.test(on.name.text))) return true
      }
      return !!ts.forEachChild(n, visit)
    }
    return visit(g.node.body)
  }
  /** What an argument of any type is once a statement of the function itself gave it a value: `x = String(x)`. */
  const settledIn = (s, e) => {
    if (e.parent && ts.isBinaryExpression(e.parent) && e.parent.left === e && e.parent.operatorToken.kind === K.EqualsToken || !ts.isBlock(f.node.body)) return ""
    let count = 0
    const look = n => { if (ts.isBinaryExpression(n) && n.operatorToken.kind >= K.FirstAssignment && n.operatorToken.kind <= K.LastAssignment && ts.isIdentifier(n.left) && symbolOf(n.left) === s) count++; ts.forEachChild(n, look) }
    look(f.node.body)
    const given = count === 1 && f.node.body.statements.find(x => ts.isExpressionStatement(x) && ts.isBinaryExpression(x.expression) && x.expression.operatorToken.kind === K.EqualsToken && ts.isIdentifier(x.expression.left) && symbolOf(x.expression.left) === s)
    const known = given && e.pos >= given.end && kindAt(given.expression.right)
    return known && ["f64", "str"].includes(known) ? known : ""
  }
  const givenNull = s => {
    const look = n => ts.isBinaryExpression(n) && n.operatorToken.kind === K.EqualsToken && ts.isIdentifier(n.left) && symbolOf(n.left) === s && NOTHING(n.right) !== "undefined" && nullable(n.right) || !!ts.forEachChild(n, look)
    return look(f.node)
  }
  const NOTHING = e => { e = strip(e); return e.kind === K.NullKeyword ? "null" : ts.isIdentifier(e) && e.text === "undefined" ? "undefined" : "" }
  const equality = (e, strict) => {
    const l = strip(e.left), r = strip(e.right)
    if (NOTHING(l) || NOTHING(r)) {
      const what = NOTHING(r) || NOTHING(l), x = NOTHING(r) ? l : r
      if (NOTHING(x)) cannot("null compared with undefined")
      const n = maybe(x)
      if (n.t === "Any") return any(!strict ? "is_nil" : what === "null" ? "is_null" : "is_undefined", "bool", n)
      if (n.t === "Proto") return what === "null" ? node("cmp", "==", "bool", [{ ...n, t: "str" }, node("str", "null", "str")]) : cannot("a prototype compared")
      if (n.t === "f64" && maybeHole(n)) cannot("a number compared with undefined")
      if (!isOption(n.t)) return node("bool", "false", "bool")
      if (strict && !ts.isElementAccessExpression(x)) {
        const declared = ts.isIdentifier(x) ? checker.getTypeOfSymbolAtLocation(symbolOf(x), symbolOf(x).valueDeclaration) : checker.getTypeAtLocation(x)
        const all = declared.isUnion() ? declared.types : [declared]
        const nulls = all.some(t => t.flags & F.Null), undefs = all.some(t => t.flags & F.Undefined) ||
          (ts.isIdentifier(x) && !!symbolOf(x).valueDeclaration?.questionToken)
        // `x = undefined as any`, where its type has neither
        const only = !nulls && !undefs && what === "undefined" && ts.isIdentifier(x) && !givenNull(symbolOf(x))
        if (!only && nulls === undefs || (what === "null") !== nulls) cannot("null told apart from undefined")
      } else if (strict && what === "null") cannot("null told apart from undefined")
      return node("isnone", "", "bool", [n])
    }
    for (const [a, b] of [[l, r], [r, l]]) {
      if (ts.isTypeOfExpression(a) && ts.isStringLiteralLike(b)) {
        if (isBuffer(a.expression)) return node("bool", String(b.text === "function"), "bool")
        const n = sure(maybe(a.expression)), t = isOption(n.t) ? inner(n.t) : n.t
        if (b.text === "bigint" && t !== "Any") return node("bool", "false", "bool") // which nothing here is
        if (t === "Any") return any("is_type", "bool", n, node("str", b.text, "str"))
        const name = t === "f64" ? "number" : isString(t) ? "string" : t === "bool" ? "boolean" : isVec(t) ? "object" : isFunction(t) ? "function" : cannot("typeof")
        if (!isOption(n.t)) return node("bool", String(name === b.text), "bool")
        if (b.text === "undefined" && !has(a.expression, F.Null)) return node("isnone", "", "bool", [n])
        if (b.text === name && name !== "object") return node("not", "", "bool", [node("isnone", "", "bool", [n])])
        cannot("typeof")
      }
    }
    // One character of a string, compared without making a string of it.
    const unit = x => {
      if (ts.isElementAccessExpression(x) && isString(kindAt(x.expression)) && !mapData(x.expression)) return "[]"
      return ts.isCallExpression(x) && ts.isPropertyAccessExpression(x.expression) && x.expression.name.text === "charAt" && isString(kindAt(x.expression.expression)) ? "charAt" : ""
    }
    const code = x => {
      if (unit(x) === "[]") return node("unit", "", "f64", [units(receiver(x.expression)), num(x.argumentExpression)])
      return node("unit", "", "f64", [units(receiver(x.expression.expression)), x.arguments.length ? num(x.arguments[0]) : number(0)])
    }
    if (unit(l) && unit(l) === unit(r)) return node("cmp", "==", "bool", [code(l), code(r)])
    for (const [a, b] of [[l, r], [r, l]]) {
      if (!unit(a)) continue
      const other = ex(b)
      if (other.k === "str" && other.v.length === 1) return node("cmp", "==", "bool", [code(a), number(other.v.charCodeAt(0))])
      if (unit(a) === "[]" && isString(other.t)) {
        const c = code(a)
        return node("call", "is unit", "bool", [...c.a, units(other)])
      }
    }
    // A missing number equals nothing but another missing one, as NaN does.
    const side = (x, mode) => (ts.isIdentifier(x) && isOption(variables.get(symbolOf(x))?.type ?? "") ? maybe(x) : ex(x, mode))
    let a = side(l, "num"), b = side(r, a.k === "at" && a.v === "num" ? "" : "num")
    if (isOption(a.t) && isOption(b.t) && !nullable(r)) b = must(b)
    if (maybeHole(a) && maybeHole(b)) a = sure(a)
    if (a.t === "Proto" && b.t === "Proto") return node("cmp", "==", "bool", [{ ...a, t: "str" }, { ...b, t: "str" }])
    if (a.t === "Any" || b.t === "Any") {
      if (a.k === "name" && b.k === "name" && a.v === b.v) return node("not", "", "bool", [any("is_nan", "bool", a)])
      if (!strict || isOption(a.t) || isOption(b.t)) cannot("values of any type compared with ==")
      if (![l, r].some(isPrototype)) apartFrom([a, b])
      return any("strict", "bool", fit(a, "Any"), fit(b, "Any"))
    }
    // Which place it is, or none for both: null and undefined must not be mixed.
    if (isOption(a.t) && a.t === b.t && isObject(inner(a.t)) && (!strict || !has(l, F.Null) && !has(r, F.Null))) return node("cmp", "==", "bool", [a, b])
    if (isOption(a.t) && isOption(b.t)) cannot("two values compared that may both be missing")
    if (isOption(b.t)) [a, b] = [b, a]
    if (isOption(a.t)) return node("call", "holds", "bool", [a, fit(b, inner(a.t))])
    if (isVec(a.t) || isVec(b.t)) cannot("two arrays compared")
    // The type of a variable that says none is known once a value was given to it, in the next round.
    if (a.t === "?" || b.t === "?") return node("cmp", "==", "bool", [a, b])
    const t = a.t === b.t ? a.t : isString(a.t) && isString(b.t) ? "text" : cannot(`${a.t || a.k} compared with ${b.t || b.k}`)
    if (!["f64", "str", "text", "bool"].includes(t) && !isObject(t)) cannot(`a comparison of ${t || a.k}`)
    return node("cmp", "==", "bool", [fit(a, t), fit(b, t)])
  }

  const BINARY = { [K.MinusToken]: "-", [K.AsteriskToken]: "*", [K.SlashToken]: "/", [K.PercentToken]: "%", [K.AsteriskAsteriskToken]: "**",
    [K.AmpersandToken]: "&", [K.BarToken]: "|", [K.CaretToken]: "^", [K.LessThanLessThanToken]: "<<", [K.GreaterThanGreaterThanToken]: ">>", [K.GreaterThanGreaterThanGreaterThanToken]: ">>>" }
  const folded = { "+": (a, b) => a + b, "-": (a, b) => a - b, "*": (a, b) => a * b, "/": (a, b) => a / b, "%": (a, b) => a % b, "**": (a, b) => a ** b,
    "&": (a, b) => a & b, "|": (a, b) => a | b, "^": (a, b) => a ^ b, "<<": (a, b) => a << b, ">>": (a, b) => a >> b, ">>>": (a, b) => a >>> b }
  const binary = (op, a, b) => (a.k === "num" && b.k === "num" ? number(folded[op](Number(a.v), Number(b.v))) : node("bin", op, "f64", [a, b]))
  const added = (a, b) => {
    if (isString(a.t) || isString(b.t)) return a.k === "str" && b.k === "str" ? node("str", a.v + b.v, "str") : concat([a, b])
    if (a.t === "Any" || b.t === "Any") return any("sum", "Any", fit(a, "Any"), fit(b, "Any"))
    if (a.t !== "f64" || b.t !== "f64") cannot(`${a.t || a.k} + ${b.t || b.k}`)
    return binary("+", a, b)
  }
  /** Both sides of `+`: a missing number counts as NaN only when nothing is a string. */
  const addition = (l, r) => {
    const mode = [l, r].some(x => isString(kindAt(x)) || !kindAt(x)) ? "" : "num"
    const one = e => { const n = ex(e, mode); return isOption(n.t) ? node("must", "", inner(n.t), [n]) : n }
    return added(one(l), one(r))
  }
  const COMPOUND = { [K.PlusEqualsToken]: K.PlusToken, [K.MinusEqualsToken]: K.MinusToken, [K.AsteriskEqualsToken]: K.AsteriskToken, [K.SlashEqualsToken]: K.SlashToken,
    [K.PercentEqualsToken]: K.PercentToken, [K.AsteriskAsteriskEqualsToken]: K.AsteriskAsteriskToken, [K.AmpersandEqualsToken]: K.AmpersandToken, [K.BarEqualsToken]: K.BarToken,
    [K.CaretEqualsToken]: K.CaretToken, [K.LessThanLessThanEqualsToken]: K.LessThanLessThanToken, [K.GreaterThanGreaterThanEqualsToken]: K.GreaterThanGreaterThanToken,
    [K.GreaterThanGreaterThanGreaterThanEqualsToken]: K.GreaterThanGreaterThanGreaterThanToken }

  /** Something that can be assigned to. */
  const place = e => {
    e = strip(e)
    if (ts.isIdentifier(e)) {
      const v = variables.get(symbolOf(e))
      if (!v) cannot(`an assignment to ${e.text}`)
      return node("name", v.name, v.type)
    }
    if (ts.isElementAccessExpression(e)) {
      const on = receiver(e.expression)
      if (!isVec(on.t)) cannot(`an assignment inside ${on.t || "an object"}`)
      rooted(on)
      return node("at", "place", inner(on.t), [on, num(e.argumentExpression)])
    }
    if (ts.isPropertyAccessExpression(e)) {
      const on = led(e.expression)
      if (isObject(on.t)) return property(on.k === "name" ? on : temporary("on", on), e.name.text)
      if (held(on)) return node("field", e.name.text, fields.get(on.t).get(e.name.text) || cannot(`the property ${e.name.text}`), [on])
    }
    cannot("an assignment to a property")
  }
  /** An argument that is an object, which a function without the lists changes in its own copy. */
  const held = n => n.k === "name" && n.t.startsWith("R:") && mine.names.some(x => (x === "this_self" ? "this" : x) === n.v)
  /** The object that a property is taken from. A missing one throws. */
  const led = e => { if (aheads.has(e)) return aheads.get(e); const n = ex(e, "row"); return isOption(n.t) ? node("must", "row", inner(n.t), [n]) : n }
  const property = (on, name) => node("get", name, fieldOf(on.t, name) || cannot(`the property ${name}`), [on])
  /** A value that is there before something in an object changes. */
  const ready = n => (["name", "num", "bool", "str", "none"].includes(n.k) ? n : pre ? temporary("next", n) : cannot("a change to an object here"))
  const inObject = n => { while (n.k === "at") n = n.a[0]; return n.k === "get" }
  const rooted = n => { while (n.k === "at" && n.v === "row" || n.k === "part") n = n.a[0]; if (n.k !== "name" && n.k !== "get" && !(n.k === "field" && held(n.a[0]))) cannot("a change to something without a name") }
  /** Make the variable behind a place wide enough for a value of type `t`. */
  const store = (e, t) => {
    e = strip(e)
    let wrap = t
    while (ts.isElementAccessExpression(e)) { wrap = `Vec<${wrap}>`; e = strip(e.expression) }
    if (ts.isIdentifier(e) && variables.has(symbolOf(e)) && !isTuple(variables.get(symbolOf(e)).type)) widen(variables.get(symbolOf(e)), wrap)
  }
  /** Whether a value of any type can only be reached by this name: one that is given or made here, and is only looked into, changed, handed to a function or given back. */
  const ofItsOwn = s => {
    const d = s?.valueDeclaration, made = e => (e = strip(e), ts.isObjectLiteralExpression(e) || ts.isCallExpression(e) && e.expression.getText() === "Object" && e.arguments.length === 1 && symbolOf(strip(e.arguments[0])) === s)
    if (!d || !(ts.isParameter(d) ? d.parent === f.node : ts.isVariableDeclaration(d) && d.initializer && made(d.initializer))) return false
    const other = n => {
      if (ts.isFunctionLike(n) && names(n)) return true
      if (!ts.isIdentifier(n) || symbolOf(n) !== s || n === d.name) return !!ts.forEachChild(n, other)
      let e = n
      while (strip(e.parent) !== e.parent) e = e.parent
      const up = e.parent
      if ((ts.isElementAccessExpression(up) || ts.isPropertyAccessExpression(up)) && up.expression === e || ts.isReturnStatement(up) || ts.isTypeOfExpression(up) || ts.isIfStatement(up) || ts.isPrefixUnaryExpression(up)) return false
      if (ts.isBinaryExpression(up)) return up.operatorToken.kind === K.EqualsToken ? up.left !== e || !made(up.right) : ![K.InKeyword, K.EqualsEqualsToken, K.ExclamationEqualsToken, K.EqualsEqualsEqualsToken, K.ExclamationEqualsEqualsToken].includes(up.operatorToken.kind)
      const g = ts.isCallExpression(up) && ts.isIdentifier(strip(up.expression)) && ownFunction(strip(up.expression))
      // Another function may give it back, or put it into something else.
      if (g) {
        const changes = p.changesOf(p).get(g)?.names ?? [], x = g.node.parameters[up.arguments.indexOf(e)]
        return changes.length > 0 && !changes.every(y => x?.name.getText() === y) || !ts.isExpressionStatement(up.parent) && !(checker.getTypeAtLocation(up).flags & (F.StringLike | F.NumberLike | F.BooleanLike | F.Void))
      }
      return !(ts.isCallExpression(up) && up.expression !== e && (made(up) || /^Object\.(hasOwn|keys)$/.test(up.expression.getText())))
    }
    const names = n => ts.isIdentifier(n) && symbolOf(n) === s || !!ts.forEachChild(n, names)
    return !ts.forEachChild(f.node, other)
  }
  let boxed, boxNames
  const assign = (target, value) => {
    const l = strip(target)
    if (ts.isElementAccessExpression(l)) {
      const on = receiver(l.expression)
      if (isDict(on.t)) {
        if (on.k === "get") return [node("do", "dict.set", "", [on, ready(propertyName(l.argumentExpression)), ready(fit(sure(value), pair(on.t)[1]))])]
        if (on.k !== "name") cannot("a change to something without a name")
        return [node("do", "dict.set", "", [on, propertyName(l.argumentExpression), fit(sure(value), pair(on.t)[1])])]
      }
      if (on.t === "Any" && on.k === "name" && ofItsOwn(symbolOf(strip(l.expression)))) return [node("do", "any.put", "", [on, keyOf(l.argumentExpression), fit(sure(value), "Any")])]
      if (isTuple(on.t)) cannot("a change to a tuple")
      // list[name] = value, where the name is that of a place.
      if (on.t === "Vec<Any>" && on.k === "name" && kindAt(strip(l.argumentExpression)) === "str") return [node("set", "", on.t, [on, any("placed", on.t, on, propertyName(l.argumentExpression), fit(sure(value), "Any"))])]
    }
    // o.name = v
    if (ts.isPropertyAccessExpression(l) && ts.isIdentifier(strip(l.expression)) && isDict(variables.get(symbolOf(strip(l.expression)))?.type ?? "")) {
      const on = ex(l.expression)
      return [node("do", "dict.set", "", [on, node("str", l.name.text, "str"), fit(sure(value), pair(on.t)[1])])]
    }
    store(target, value.t)
    const to = place(target)
    value = to.k === "name" ? kept(variables.get(symbolOf(strip(target))), value) : sure(value)
    if (inObject(to)) value = ready(fit(value, to.t))
    return [node("set", "", to.t, [to, fit(value, to.t)])]
  }
  /** The object that is changed is looked up before the new value is worked out. */
  const aheads = new Map()
  const lookAhead = e => {
    for (e = strip(e); ts.isElementAccessExpression(e); e = strip(e.expression));
    if (!linked || !ts.isPropertyAccessExpression(e) || !isObject(bare(kindAt(e.expression)))) return
    const on = led(e.expression)
    if (on.k !== "name") aheads.set(e.expression, temporary("on", on))
  }
  const bare = t => (isOption(t) ? inner(t) : t)
  const assignment = e => {
    const op = e.operatorToken.kind
    if (!ts.isArrayLiteralExpression(strip(e.left))) lookAhead(e.left)
    if (op === K.EqualsToken) {
      const l = strip(e.left), r = strip(e.right), v = ts.isIdentifier(l) && variables.get(symbolOf(l))
      // x = Object(x), where x also changes: only an object that was given is the caller's own.
      if (v && mine.names.includes(l.text) && ts.isCallExpression(r) && r.expression.getText() === "Object" && r.arguments.length === 1 && symbolOf(strip(r.arguments[0])) === symbolOf(l)) {
        if (isDict(v.type) || isVec(v.type)) return []
        if (v.type !== "Any" || boxed || e.parent.parent !== f.node.body || within) cannot(`another value for ${l.text}, which also changes`)
        const on = node("name", v.name, "Any")
        boxed = { on, was: node("name", (boxNames ??= [claim("was"), claim("given")])[0], "Any") }
        return [node("let", boxed.was.v, "Any", [on]), node("do", "any.box", "", [on])]
      }
      if (ts.isArrayLiteralExpression(l)) {
        const r = strip(e.right)
        if (!ts.isArrayLiteralExpression(r) || r.elements.length !== l.elements.length || [...l.elements, ...r.elements].some(x => ts.isSpreadElement(x) || ts.isOmittedExpression(x))) cannot("such a destructuring")
        const values = r.elements.map(x => sure(ex(x)))
        l.elements.forEach((x, i) => store(x, values[i].t))
        const targets = l.elements.map(place)
        return [node("sets", "", "", [...targets, ...values.map((v, i) => fit(v, targets[i].t))])]
      }
      if (ts.isPropertyAccessExpression(l) && l.name.text === "length" && isVec(kindAt(l.expression))) {
        const on = receiver(l.expression)
        rooted(on)
        return [node("do", "length", "", [on, num(e.right)])]
      }
      return assign(l, ex(e.right))
    }
    const binaryOp = COMPOUND[op]
    if (!binaryOp) cannot(`${e.operatorToken.getText()}`)
    return assign(e.left, binaryOp === K.PlusToken ? addition(e.left, e.right) : binary(BINARY[binaryOp], num(e.left), num(e.right)))
  }
  const isStep = e => (ts.isPrefixUnaryExpression(e) || ts.isPostfixUnaryExpression(e)) && [K.PlusPlusToken, K.MinusMinusToken].includes(e.operator)
  const step = e => { lookAhead(e.operand); return stepped(e) }
  const stepped = e => assign(e.operand, binary(e.operator === K.PlusPlusToken ? "+" : "-", num(e.operand), number(1)))

  const MATH = { floor: 1, ceil: 1, round: 1, trunc: 1, sqrt: 1, abs: 1, sign: 1, fround: 1, clz32: 1, pow: 2, imul: 2, log: 1, log2: 1, log10: 1, exp: 1, sin: 1, cos: 1, tan: 1,
    asin: 1, acos: 1, atan: 1, atan2: 2, cbrt: 1, log1p: 1, expm1: 1, sinh: 1, cosh: 1, tanh: 1 }
  const call = (e, mode) => {
    const f = strip(e.expression), args = [...e.arguments]
    const target = ts.isIdentifier(f) && ownFunction(f), done = methodCall(e)
    if (done) return done
    if (args.some(ts.isSpreadElement) && !target && !(ts.isPropertyAccessExpression(f) && ["max", "min", "push"].includes(f.name.text))) cannot("a call with ...")
    if (ts.isIdentifier(f)) {
      if (target) return own(target, passed(args))
      if (inner_functions.has(symbolOf(f))) return callInner(inner_functions.get(symbolOf(f)), args, e)
      if (variables.has(symbolOf(f))) {
        const v = variables.get(symbolOf(f))
        return theFunction(v) ? callGiven(theFunction(v, nullable(f) ? "called" : ""), args.map(x => sure(ex(x)))) : cannot("a function in a variable")
      }
      const lib = symbolOf(f)?.declarations?.every(d => p.program.isSourceFileDefaultLibrary(d.getSourceFile()) || /node_modules/.test(d.getSourceFile().fileName))
      if (!lib) cannot(`a call to ${f.text}`)
      if (f.text === "Object" && args.length === 1) {
        const n = maybe(args[0])
        if (n.t === "Any") return any("boxed", "Any", n)
        if (isDict(n.t) || isVec(n.t)) return n
      }
      if (f.text === "String" && args.length === 1) return shown(ex(args[0]))
      if (f.text === "Number" && args.length === 1) return toNumber(ex(args[0]))
      if (f.text === "Boolean" && args.length === 1) return condition(args[0])
      if (f.text === "parseInt" && args.length) {
        const n = ex(args[0])
        return node("call", "parseInt", "f64", [digits(n), args[1] ? num(args[1]) : number(0)])
      }
      if (f.text === "parseFloat" && args.length === 1) return node("call", "parseFloat", "f64", [digits(ex(args[0]))])
      if (f.text === "isNaN" && args.length === 1) return node("call", "isNaN", "bool", [num(args[0])])
      if (f.text === "isFinite" && args.length === 1) return node("call", "isFinite", "bool", [num(args[0])])
      if (f.text === "Array") return created(e, args)
      if (f.text === "structuredClone" && args.length === 1) return node("call", "copy", ex(args[0]).t, [ex(args[0])])
      cannot(`a call to ${f.text}`)
    }
    // One out of a list of functions. Past its end there is none to call.
    if (ts.isElementAccessExpression(f) && !e.questionDotToken && !f.questionDotToken && /^(ReadonlyArray|Array)$/.test(checker.getTypeAtLocation(f.expression).symbol?.name)) {
      const n = element(f, "maybe")
      if (isOption(n.t) && isFunction(inner(n.t))) return callGiven(Object.assign(node("must", "called", inner(n.t), [n]), { type: inner(n.t) }), passed([...e.arguments]))
    }
    // Math[how](x), where the type of `how` names all that it can be.
    if (ts.isElementAccessExpression(f) && f.expression.getText() === "Math" && args.length && args.every(x => !ts.isSpreadElement(x))) {
      const all = parts(f.argumentExpression), how = ex(f.argumentExpression)
      if (!all.every(t => t.isStringLiteral() && (MATH[t.value] ?? args.length) === args.length && (MATH[t.value] || /^(min|max)$/.test(t.value))) || !plain(how)) cannot("a call to a computed function")
      return all.map(t => [t.value, library("Math", t.value, args, e)]).reduceRight((other, [name, n]) => (other ? node("cond", "", "f64", [node("cmp", "==", "bool", [how, node("str", name, "str")]), n, other]) : n), undefined)
    }
    if (!ts.isPropertyAccessExpression(f)) cannot("a call to a computed function")
    const name = f.name.text, on = strip(f.expression)
    if (ts.isIdentifier(on) && !variables.has(symbolOf(on)) && ["Math", "Number", "String", "Array", "Object"].includes(on.text)) return library(on.text, name, args, e)
    const data = mapData(on)
    if (data && !data.object && args.length === 1) {
      const found = pick(data, ex(args[0]))
      if (name === "get") return found
      if (name === "has") return node("not", "", "bool", [node("isnone", "", "bool", [found])])
    }
    // x?.valueOf?.() is x, as long as it has none of its own.
    if (name === "valueOf" && !args.length) { const n = maybe(on); if (n.t === "Any") return any("value_of", "Any", n) }
    if (e.questionDotToken || f.questionDotToken) {
      const n = maybe(on)
      if (isOption(n.t) && !there.has(asks(e))) cannot("?. on something that may be missing")
    }
    const pattern = regex(on)
    if (pattern) {
      if (name !== "test" || args.length !== 1) cannot(`.${name}() of a regular expression`)
      if (pattern.flags.includes("g")) cannot("test() with the g flag, which remembers a position")
      return node("call", "regex.test", "bool", [...pattern.nodes, units(shown(ex(args[0])))])
    }
    if (["ArrayBuffer.isView", "Reflect.ownKeys"].includes(f.getText()) && args.length === 1) {
      const n = maybe(args[0])
      if (n.t === "Any") return name === "isView" ? any("instance", "bool", n, node("str", "Uint8Array", "str")) : any("own_keys?", "Vec<str>", n)
    }
    if (name === "isBuffer" && args.length === 1 && isBuffer(on)) return maybe(args[0]).k === "name" ? node("bool", "false", "bool") : cannot("isBuffer")
    const known = name === "call" && builtIn(on)
    if (known === "Object.prototype.propertyIsEnumerable" && args.length === 2) { const n = maybe(args[0]); return n.t === "Any" ? any("enumerable?", "bool", n, keyOf(args[1])) : cannot("propertyIsEnumerable") }
    if (known === "Object.prototype.hasOwnProperty" && args.length === 2) return hasKey(maybe(args[0]), args[1])
    if (known === "Object.prototype.toString" && args.length === 1) { const n = maybe(args[0]); return n.t === "Any" ? any("tag", "str", n) : cannot("the property toString") }
    const it = receiver(f.expression)
    if (it.t === "Any" && name === "toString" && !args.length) return any("told?", "str", it)
    if (isString(it.t)) return stringMethod(it, name, args)
    if (isSet(it.t) || isMap(it.t)) return keyedMethod(it, name, args)
    if (isDict(it.t) && name === "hasOwnProperty" && args.length === 1) return node("call", "dict.has", "bool", [it, propertyName(args[0])])
    if (it.t === "f64") return numberMethod(it, name, args)
    if (it.t === "bool" && name === "toString") return shown(it)
    if (isVec(it.t)) return arrayMethod(it, name, args, e, mode)
    cannot(`the method ${name} of ${it.t || "an object"}`)
  }
  const keyedMethod = (it, name, args) => {
    const kinds = isSet(it.t) ? [inner(it.t)] : pair(it.t)
    const key = () => fit(sure(ex(args[0])), kinds[0])
    if (name === "has" && args.length === 1) return node("call", isSet(it.t) ? "set.has" : "map.has", "bool", [it, key()])
    if (name === "get" && args.length === 1 && isMap(it.t)) return node("call", "map.get", `Option<${kinds[1]}>`, [it, key()])
    if (["keys", "values"].includes(name) && !args.length) return itemsOf(it, name)
    cannot(`the method ${name} of ${isSet(it.t) ? "a Set" : "a Map"} here`)
  }
  /** Statements that change a set, a map or an object. */
  const keyedChange = (it, name, args) => {
    if (it.k !== "name" && !(it.k === "field" && held(it.a[0]))) cannot("a change to something without a name")
    const what = isSet(it.t) ? "set" : isMap(it.t) ? "map" : "dict", kinds = isSet(it.t) ? [inner(it.t)] : pair(it.t)
    const all = args.map((x, i) => (what === "dict" && i === 0 ? propertyName(x) : fit(sure(ex(x)), kinds[i] ?? cannot(`the method ${name}`))))
    if (all.length !== { add: 1, set: 2, delete: 1, clear: 0 }[name] || (name === "add") !== (what === "set" && name === "add") || (name === "set" && what === "set")) cannot(`the method ${name} for its effect`)
    return [node("do", `${what}.${name}`, "", [it, ...all])]
  }
  /** Array(n) and new Array(n), and Array(a, b). */
  const created = (e, args) => {
    const context = kindAt(e)
    const known = context || (e.typeArguments?.length ? `Vec<${settledKind(kind(p, checker.getTypeFromTypeNode(e.typeArguments[0])))}>` : "")
    if (args.length === 0) return node("list", "", known || "Vec<?>")
    if (args.length > 1) return list(args)
    const size = num(args[0])
    // Holes can be told from values only among numbers.
    let up = e.parent
    while (ts.isParenthesizedExpression(up) || ts.isAsExpression(up)) up = up.parent
    if (known === "Vec<f64>" || (ts.isVariableDeclaration(up) && variables.get(checker.getSymbolAtLocation(up.name))?.type === "Vec<f64>") || resultOf(up) === "Vec<f64>") return node("call", "holes", "Vec<f64>", [size])
    if (ts.isBinaryExpression(up) && up.operatorToken.kind === K.EqualsToken && (kindAt(up.left) === "Vec<f64>" || variableAt(up.left) === "Vec<f64>")) return node("call", "holes", "Vec<f64>", [size])
    const how = filledAtOnce(up, args[0]), empty = isVec(known) && isVec(inner(known)) ? node("list", "", inner(known)) : known === "Vec<str>" ? node("str", "", "str") : undefined
    if (how === "size") return node("call", "room", known || "Vec<?>", [size])
    if (how === "length" && empty) return node("call", "filled", known, [size, empty])
    if (ts.isVariableDeclaration(up) && ts.isIdentifier(up.name)) { widen(declare(up.name), "Vec<?>") }
    cannot("an array of holes")
  }
  /** The type a place in an array has by now. */
  const variableAt = e => {
    e = strip(e)
    if (ts.isIdentifier(e)) return variables.get(symbolOf(e))?.type ?? ""
    const t = ts.isElementAccessExpression(e) ? variableAt(e.expression) : ""
    return isVec(t) ? inner(t) : ""
  }
  /**
   * Whether `const x = Array(n)` is followed by a loop that sets every element, one after the other, before anything else looks at it:
   * then it can start empty and grow.
   */
  const filledAtOnce = (d, size) => {
    if (!ts.isVariableDeclaration(d) || !ts.isIdentifier(d.name) || !(d.parent.flags & ts.NodeFlags.Const) || d.parent.declarations.length !== 1) return false
    const x = checker.getSymbolAtLocation(d.name), at = d.parent.parent, list = at.parent.statements
    if (!list) return false
    const uses = (n, s) => (ts.isIdentifier(n) && symbolOf(n) === s ? 1 : 0) + n.getChildren(f.sf).reduce((sum, c) => sum + uses(c, s), 0)
    const loop = list.slice(list.indexOf(at) + 1).find(s => uses(s, x))
    if (!loop || !ts.isForStatement(loop) || !loop.initializer || !ts.isVariableDeclarationList(loop.initializer) || loop.initializer.declarations.length !== 1) return false
    const [i] = loop.initializer.declarations, c = loop.condition && strip(loop.condition), next = loop.incrementor && strip(loop.incrementor)
    const index = checker.getSymbolAtLocation(i.name), is = (e, s) => ts.isIdentifier(strip(e)) && symbolOf(strip(e)) === s
    if (!i.initializer || i.initializer.getText() !== "0" || !c || !ts.isBinaryExpression(c) || c.operatorToken.kind !== K.LessThanToken || !is(c.left, index)) return false
    // Up to its own length: then it can't start empty.
    const own = strip(c.right), long = ts.isPropertyAccessExpression(own) && own.name.text === "length" && is(own.expression, x)
    if (!long && c.right.getText() !== size.getText()) return false
    // The size has to stay what it is: a constant, or the length of an argument.
    const n = strip(size), root = ts.isPropertyAccessExpression(n) && n.name.text === "length" ? strip(n.expression) : n
    if (!long && !ts.isIdentifier(root)) return false
    const sized = !long && symbolOf(root)?.valueDeclaration
    const steady = long || sized && ((ts.isVariableDeclaration(sized) && sized.parent.flags & ts.NodeFlags.Const) || !writtenIn(loop, symbolOf(root)))
    const one = next && ts.isBinaryExpression(next) && next.operatorToken.kind === K.PlusEqualsToken && is(next.left, index) && strip(next.right).getText() === "1"
    if (!steady || !next || !one && (!(ts.isPrefixUnaryExpression(next) || ts.isPostfixUnaryExpression(next)) || next.operator !== K.PlusPlusToken || !is(next.operand, index))) return false
    const does = ts.isBlock(loop.statement) ? [...loop.statement.statements] : [loop.statement]
    if (writtenIn(loop.statement, index)) return false
    const leaves = n => ts.isBreakStatement(n) || ts.isContinueStatement(n) || (!ts.isFunctionLike(n) && !!ts.forEachChild(n, leaves))
    if (leaves(loop.statement)) return false
    const element = e => ts.isElementAccessExpression(e) && is(e.expression, x) && is(e.argumentExpression, index)
    const sets = s => ts.isExpressionStatement(s) && ts.isBinaryExpression(s.expression) && s.expression.operatorToken.kind === K.EqualsToken && element(s.expression.left)
    const first = does.find(s => uses(s, x))
    if (!first || !sets(first) || uses(first, x) !== 1) return false
    const only = n => element(n) ? !uses(n.argumentExpression, x) : !(ts.isIdentifier(n) && symbolOf(n) === x) && !ts.forEachChild(n, c => !only(c))
    return only(loop.statement) && uses(loop.condition, x) + uses(loop.incrementor, x) === (long ? 1 : 0) && (long ? "length" : "size")
  }
  /** Whether a name, or something in the array it holds, is assigned to, or a method that changes it is called. */
  const writtenIn = (n, s) => {
    const root = e => { e = strip(e); while (ts.isElementAccessExpression(e) || ts.isPropertyAccessExpression(e)) e = strip(e.expression); return ts.isIdentifier(e) && symbolOf(e) === s }
    if (ts.isBinaryExpression(n) && n.operatorToken.kind >= K.FirstAssignment && n.operatorToken.kind <= K.LastAssignment && (root(n.left) || ts.isArrayLiteralExpression(strip(n.left)))) return true
    if (isStep(n) && root(n.operand)) return true
    if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && CHANGERS.has(n.expression.name.text) && root(n.expression.expression)) return true
    return !!ts.forEachChild(n, c => writtenIn(c, s))
  }
  /** Whether the first statement after `let x` that has to do with it gives it a value, whichever way it goes. */
  const setNext = (d, s) => {
    const at = d.parent.parent, list = at.parent.statements, uses = n => ts.isIdentifier(n) && symbolOf(n) === s || !!ts.forEachChild(n, uses)
    const first = all => { const n = all?.find(uses); return !!n && sets(n) }
    const sets = n => ts.isBlock(n) ? first(n.statements) : ts.isIfStatement(n) ? !!n.elseStatement && !uses(n.expression) && sets(n.thenStatement) && sets(n.elseStatement)
      : ts.isExpressionStatement(n) && ts.isBinaryExpression(n.expression) && n.expression.operatorToken.kind === K.EqualsToken && ts.isIdentifier(n.expression.left) && symbolOf(n.expression.left) === s && !uses(n.expression.right)
    return first(list?.slice(list.indexOf(at) + 1))
  }
  const CHANGERS = new Set(["push", "pop", "shift", "unshift", "splice", "fill", "sort", "reverse", "copyWithin"])
  const resultOf = up => { // `const x = new Array(n)`, whose type any[] says nothing, by what is put in it or returned
    if (!ts.isVariableDeclaration(up) || !ts.isIdentifier(up.name)) return ""
    const s = checker.getSymbolAtLocation(up.name)
    let found = ""
    const look = n => {
      if (ts.isBinaryExpression(n) && n.operatorToken.kind === K.EqualsToken && ts.isElementAccessExpression(n.left) && ts.isIdentifier(n.left.expression) &&
        symbolOf(n.left.expression) === s && kindAt(n.right) === "f64") found ||= "Vec<f64>"
      if (ts.isReturnStatement(n) && n.expression && ts.isIdentifier(strip(n.expression)) && symbolOf(strip(n.expression)) === s) found = resultKind(p, checker.getSignatureFromDeclaration(f.node).getReturnType())
      ts.forEachChild(n, look)
    }
    look(f.node.body)
    return found
  }
  const hole = e => { // The size in `Array(n)`, for something that fills it at once
    e = strip(e)
    return (ts.isCallExpression(e) || ts.isNewExpression(e)) && ts.isIdentifier(strip(e.expression)) && strip(e.expression).text === "Array" && e.arguments?.length === 1 && !ts.isSpreadElement(e.arguments[0]) ? num(e.arguments[0]) : undefined
  }
  const list = elements => {
    let t = "?"
    const all = elements.map(x => {
      if (ts.isOmittedExpression(x)) cannot("an array with holes")
      if (!ts.isSpreadElement(x)) { const n = sure(nullable(x) ? maybe(x) : present(x)); t = join(t, n.t); return n }
      let n = ex(x.expression)
      if (isString(n.t)) n = node("call", "chars", "Vec<str>", [fit(n, "str")])
      if (isSet(n.t)) n = itemsOf(n)
      if (!isVec(n.t)) cannot(`...${n.t || "something"}`)
      t = join(t, inner(n.t))
      return node("spread", "", n.t, [n])
    })
    return node("list", "", `Vec<${t}>`, all.map(n => (n.k === "spread" ? node("spread", "", `Vec<${t}>`, [fit(n.a[0], `Vec<${t}>`)]) : fit(n, t))))
  }
  const library = (on, name, args, e) => {
    if (on === "Math") {
      if (name === "max" || name === "min") {
        if (args.length === 1 && ts.isSpreadElement(args[0])) return node("call", `Math.${name}...`, "f64", [fit(ex(args[0].expression), "Vec<f64>")])
        if (args.some(ts.isSpreadElement)) return node("call", `Math.${name}...`, "f64", [fit(list(args), "Vec<f64>")])
        const all = args.map(num)
        if (all.every(n => n.k === "num")) return number(Math[name](...all.map(n => Number(n.v))))
        return all.reduce((a, b) => node("call", `Math.${name}`, "f64", [a, b]))
      }
      if (MATH[name] !== args.length) cannot(`Math.${name}`)
      const all = args.map(num)
      if (all.every(n => n.k === "num") && FOLDED.has(name)) return number(Math[name](...all.map(n => Number(n.v))))
      if (name === "pow") return node("bin", "**", "f64", all)
      return node("call", `Math.${name}`, "f64", all)
    }
    if (on === "Object" && name === "is" && args.length === 2) {
      const all = args.map(x => sure(ex(x)))
      if (all.every(n => n.t === "Any")) { apartFrom(all); return any("same", "bool", ...all) }
      // Only a number is a number.
      if (all[0].t === "Any" && all[1].t === "f64") all[0] = any("own_number", "f64", all[0]), all[1].k !== "num" && cannot("Object.is")
      return all.every(n => n.t === "f64") ? node("call", "Object.is", "bool", all) : cannot("Object.is")
    }
    // Only the language itself has properties with a symbol for a name here.
    if (on === "Object" && name === "getOwnPropertyDescriptor" && args.length === 2 && /^Symbol\.\w+$/.test(args[1].getText()) && unboxed(args[0]).t === "Any") return any("described?", "Any", unboxed(args[0]))
    // One without a prototype, which only `__proto__` and the like can tell from {}.
    if (on === "Object" && name === "create" && args.length === 1 && NOTHING(strip(args[0])) === "null") {
      const wanted = checker.getContextualType(e), t = wanted ? kind(p, wanted) : ""
      return node("call", "map.new", isDict(t) ? t : ANYTHING)
    }
    if (on === "Object" && name === "values" && args.length === 1) {
      const n = unboxed(args[0])
      if (n.t === "Any") return any("values?", "Vec<Any>", n)
    }
    // Each name with its value.
    if (on === "Object" && name === "entries" && args.length === 1) {
      let o = unboxed(args[0])
      if (o.t !== "Any" && !isDict(o.t)) cannot("Object.entries")
      if (o.k !== "name") o = pre ? temporary("object", o) : cannot("Object.entries")
      const key = node("name", `key_${++temporaries}_`, "str"), value = o.t === "Any" ? any("property?", "Any", o, key) : entry(o, key), t = `(str, ${value.t})`
      return node("each", "map", `Vec<${t}>`, [o.t === "Any" ? any("keys?", "Vec<str>", o) : itemsOf(o, "keys"), key, node("skip"), node("tuple", "", t, [key, value])])
    }
    if (on === "Object" && name === "fromEntries" && args.length === 1) {
      const m = ex(args[0])
      if (/^Vec<\(str, [^(]+\)>$/.test(m.t)) return node("call", "dict.of", `Dict<str, ${partsOf(inner(m.t))[1]}>`, [m])
      if (isMap(m.t) && pair(m.t)[0] === "str") return node("call", "map.copied", `Dict<str, ${pair(m.t)[1]}>`, [m])
    }
    if (on === "Object" && args.length === 1 && ["keys", "getPrototypeOf", "getOwnPropertySymbols"].includes(name)) {
      const n = unboxed(args[0])
      if (n.t === "Vec<Any>" && name === "keys") return any("keys?", "Vec<str>", wrapped(n))
      if (name === "getOwnPropertySymbols") return n.t === "Any" ? any("symbols?", "Vec<Any>", n) : cannot("getOwnPropertySymbols")
      if (n.t === "Any") return name === "keys" ? any("keys?", "Vec<str>", n) : any("proto?", "Proto", n)
      if (n.t === "Proto" && name !== "keys") return any("proto_of_proto", "Proto", n)
    }
    if (on === "Number" && args.length === 1 && ["isInteger", "isNaN", "isFinite", "isSafeInteger"].includes(name)) {
      const n = maybe(args[0])
      if (n.t === "Any") return name === "isNaN" ? any("is_nan", "bool", n) : node("call", name, "bool", [any("own_number", "f64", n)])
    }
    if (on === "Number") {
      if (["isInteger", "isNaN", "isFinite", "isSafeInteger"].includes(name) && args.length === 1) {
        const n = name === "isNaN" ? sure(ex(args[0])) : ex(args[0], "num")
        return n.t === "f64" ? node("call", name, "bool", [n]) : ["str", "text", "bool"].includes(n.t) ? node("bool", "false", "bool") : cannot(`Number.${name} of ${n.t}`)
      }
      if (name === "parseInt" && args.length) return node("call", "parseInt", "f64", [digits(ex(args[0])), args[1] ? num(args[1]) : number(0)])
      if (name === "parseFloat" && args.length === 1) return node("call", "parseFloat", "f64", [digits(ex(args[0]))])
    }
    if (on === "String") {
      if (name === "fromCharCode") return node("call", "fromCharCode", "text", [node("list", "", "Vec<f64>", args.map(num))])
      if (name === "fromCodePoint" && args.length === 1) return node("call", "fromCodePoint", "text", args.map(num))
    }
    if (on === "Array") {
      if (name === "isArray" && args.length === 1) { const n = maybe(args[0]); if (n.t === "Any") return any("is_array", "bool", n); return isOption(n.t) ? cannot("Array.isArray") : node("bool", String(isVec(n.t)), "bool") }
      if (name === "of") return list(args)
      if (name === "from" && args.length) {
        const from = strip(args[0])
        let xs
        if (ts.isObjectLiteralExpression(from) && from.properties.length === 1 && from.properties[0].name?.getText() === "length" && (ts.isPropertyAssignment(from.properties[0]) || ts.isShorthandPropertyAssignment(from.properties[0]))) {
          const size = ts.isPropertyAssignment(from.properties[0]) ? num(from.properties[0].initializer) : cannot("Array.from like this")
          if (args.length !== 2) cannot("an array of holes")
          return counted(size, args[1])
        }
        xs = ex(from)
        if (isString(xs.t)) xs = node("call", "chars", "Vec<str>", [fit(xs, "str")])
        if (isSet(xs.t)) xs = itemsOf(xs)
        if (xs.t === "Any") xs = any("listed", "Vec<Any>", xs)
        if (!isVec(xs.t)) cannot(`Array.from of ${xs.t || "an object"}`)
        if (args.length === 1) return node("call", "copy", xs.t, [xs])
        const g = callback(args[1], [inner(xs.t), "f64"])
        return each("map", xs, g, `Vec<${g.body.t}>`)
      }
    }
    if (on === "Object" && args.length) {
      const n = maybe(args[0])
      if (name === "hasOwn" && args.length === 2) return hasKey(n, args[1])
      if (isDict(n.t) && ["keys", "values"].includes(name) && args.length === 1) return itemsOf(n, name)
    }
    cannot(`${on}.${name}`)
  }
  const each = (what, xs, g, t, more = []) => node("each", what, t, [xs, ...[0, 1].map(i => (g.names[i] ? node("name", g.names[i].name, g.names[i].t) : node("skip"))), g.body, ...more])
  /** Array.from({ length: n }, (_, i) => ..): the item is undefined, so it can't be used. */
  const counted = (size, fn) => {
    fn = strip(fn)
    if (!ts.isArrowFunction(fn) && !ts.isFunctionExpression(fn)) cannot("a callback that isn't written in place")
    const first = fn.parameters[0]
    if (first && ts.isIdentifier(first.name)) {
      const s = checker.getSymbolAtLocation(first.name)
      const used = n => (ts.isIdentifier(n) && n !== first.name && checker.getSymbolAtLocation(n) === s) || !!ts.forEachChild(n, used)
      if (used(fn.body)) cannot("a callback that uses undefined")
    }
    const g = callback(fn, ["f64", "f64"])
    return node("each", "times", `Vec<${g.body.t}>`, [size, node("skip"), g.names[1] ? node("name", g.names[1].name, "f64") : node("skip"), g.body])
  }

  /** A regular expression written in place, or a constant one. */
  const regex = e => {
    e = strip(e)
    if (ts.isIdentifier(e) && !variables.has(symbolOf(e))) {
      const d = symbolOf(e)?.valueDeclaration
      if (d && ts.isVariableDeclaration(d) && d.initializer && d.parent.flags & ts.NodeFlags.Const && ts.isRegularExpressionLiteral(strip(d.initializer))) e = strip(d.initializer)
    }
    if (!ts.isRegularExpressionLiteral(e)) return
    const end = e.text.lastIndexOf("/"), source = e.text.slice(1, end), flags = e.text.slice(end + 1)
    if (!source.isWellFormed() || /[\ud800-\udfff]/.test(source)) cannot("a regular expression with such characters")
    const known = readRegex(source, flags)
    return { ...known, flags, nodes: [node("str", source, "str"), node("str", flags, "str", known.families.map(x => node("str", x, "str")))] }
  }
  const regexMethod = (it, name, pattern, args) => {
    // What is cut out of text between whole characters is text.
    const t = it.t === "str" && pattern.whole ? "str" : "text"
    const s = fit(it, t)
    if (name === "search" && args.length === 1) return node("call", "regex.search", "f64", [...pattern.nodes, units(it)])
    if (name === "split" && args.length === 1 && !pattern.groups) return node("call", "regex.split", `Vec<${t}>`, [s, ...pattern.nodes])
    if (name === "match" && pattern.flags.includes("g")) return node("call", "regex.match", `Option<Vec<${t}>>`, [...pattern.nodes, s])
    if ((name !== "replace" && name !== "replaceAll") || args.length !== 2) cannot(`.${name}() with a regular expression`)
    if (name === "replaceAll" && !pattern.flags.includes("g")) cannot("replaceAll() without the g flag")
    const whole = node("call", "regex.found", "", [...pattern.nodes])
    const to = strip(args[1])
    const group = (n, strict, of = t) => node("group", strict ? "group" : "group_text", of, [number(n)])
    if (ts.isArrowFunction(to) || ts.isFunctionExpression(to)) {
      const n = to.parameters.length
      if (n > pattern.groups + 1) cannot("a callback that asks where the match is")
      if (n > 1 && pattern.repeats) cannot("a group that repeats")
      const g = callback(to, Array(n).fill(t))
      const body = shown(g.body), of = join(t, body.t)
      return node("replace", "", of, [fit(it, of), whole, fit(body, of), ...g.names.flatMap((x, i) => [node("name", x.name, x.t), fit(group(i, true, of), x.t)])])
    }
    if (ts.isIdentifier(to) && ownFunction(to)) {
      if (ownFunction(to).node.parameters.length !== 1) cannot("a callback that takes more arguments")
      const g = callback(to, ["str"])
      return node("replace", "", t, [s, whole, fit(shown(g.body), t), node("name", g.names[0].name, "str"), fit(group(0, true), "str")])
    }
    let by = string(ex(to))
    if (by.k === "str" && by.v.includes("$")) {
      const all = []
      let rest = by.v
      while (rest) {
        const at = rest.indexOf("$")
        if (at !== 0) { all.push(node("str", at < 0 ? rest : rest.slice(0, at), "str")); rest = at < 0 ? "" : rest.slice(at); continue }
        const m = /^\$(?:(\$)|(&)|([1-9])(?!\d))/.exec(rest)
        if (!m || (m[3] && (Number(m[3]) > pattern.groups || pattern.repeats))) cannot("such a replacement with $")
        all.push(m[1] ? node("str", "$", "str") : group(m[2] ? 0 : Number(m[3]), false))
        rest = rest.slice(m[0].length)
      }
      by = all.length === 1 ? all[0] : concat(all)
    } else if (by.k !== "str") by = node("call", "literal", "str", [fit(by, "str")])
    return node("replace", "", t, [s, whole, fit(by, t)])
  }

  const numberMethod = (it, name, args) => {
    if (name === "toString" && !args.length) return shown(it)
    if (name === "toString" && args.length === 1) return node("call", "toString", "str", [it, num(args[0])])
    if (name === "toFixed" && args.length < 2) return node("call", "toFixed", "str", [it, args.length ? num(args[0]) : number(0)])
    cannot(`the method ${name} of a number`)
  }
  /** A number that may be left out, where undefined says the same as nothing. */
  const orElse = (e, other) => {
    const n = isOption(kindAt(e)) && !has(e, F.Null) ? maybe(e) : undefined
    return n?.t === "Option<f64>" ? node("orelse", "", "f64", [n, number(other)]) : num(e)
  }
  const stringMethod = (it, name, args) => {
    const s = i => fit(string(ex(args[i])), "str"), n = (i, other) => (i < args.length ? orElse(args[i], other) : number(other))
    const pattern = args.length && regex(args[0])
    if (pattern) return regexMethod(it, name, pattern, args)
    if (args.length > 2) cannot(`the string method ${name}`)
    for (const x of args) if (!["str", "f64", "bool"].includes(kindAt(x)) && !isOption(kindAt(x)) && kindAt(x)) cannot(`.${name}() with ${kindAt(x)}`)
    if (args.some(x => isOption(kindAt(x))) && !(/^(slice|substring)$/.test(name) && args.every(x => kindAt(x).includes("f64")))) cannot(`.${name}() with something that may be missing`)
    const method = (t, ...a) => node("call", `str.${name}`, t, a)
    const str = () => fit(it, "str")
    switch (name) {
      case "toString": case "valueOf": if (!args.length) return it; break
      case "charAt": return method("text", units(it), n(0, 0))
      case "charCodeAt": return method("f64", units(it), n(0, 0))
      case "codePointAt": if (args.length === 1) return method("Option<f64>", units(it), n(0, 0)); break
      case "at": if (args.length === 1) return method("Option<text>", units(it), n(0, 0)); break
      case "slice": case "substring": return method("text", units(it), n(0, 0), n(1, Infinity))
      case "substr": return method("text", units(it), n(0, 0), n(1, Infinity))
      case "indexOf": case "includes": case "startsWith": if (args.length) return method(name === "indexOf" ? "f64" : "bool", units(it), units(string(ex(args[0]))), n(1, 0)); break
      case "endsWith": if (args.length) return method("bool", units(it), units(string(ex(args[0]))), n(1, Infinity)); break
      case "lastIndexOf": if (args.length === 1) return method("f64", units(it), units(string(ex(args[0])))); break
      case "trim": case "trimStart": case "trimEnd": case "trimLeft": case "trimRight": if (!args.length) return method("str", str()); break
      case "toUpperCase": case "toLowerCase": if (!args.length) return method(it.t, it); break
      case "toWellFormed": if (!args.length) return method("str", units(it)); break
      case "isWellFormed": if (!args.length) return method("bool", units(it)); break
      case "repeat": if (args.length === 1) return method(it.t, it, num(args[0])); break
      case "padStart": case "padEnd": if (args.length) return method("text", units(it), num(args[0]), units(args[1] ? string(ex(args[1])) : node("str", " ", "str"))); break
      case "concat": return concat([it, ...args.map(x => shown(ex(x)))])
      case "split":
        if (args.length !== 1) break
        if (strip(args[0]).text === "") return method("Vec<text>", units(it))
        return method("Vec<str>", str(), s(0))
      case "replace": case "replaceAll": {
        if (args.length !== 2) break
        // In a replacement $ has a meaning of its own.
        const to = strip(args[1])
        if (ts.isArrowFunction(to)) break
        const by = s(1)
        if (by.k === "str") {
          if (/\$[&`']/.test(by.v.replaceAll("$$", ""))) cannot("a replacement with $")
          by.v = by.v.replaceAll("$$", "$")
        }
        return method("str", str(), s(0), by.k === "str" ? by : node("call", "literal", "str", [by]))
      }
    }
    cannot(`the string method ${name}`)
  }
  const arrayMethod = (it, name, args, e) => {
    const of = inner(it.t), fail = () => cannot(`the array method ${name}`)
    const method = (t, ...a) => node("call", `array.${name}`, t, a), n = (i, other) => (i < args.length ? name === "slice" ? orElse(args[i], other) : num(args[i]) : number(other))
    const basic = ["f64", "str", "text", "bool"].includes(of), same = basic || isObject(of)
    switch (name) {
      case "map": case "filter": case "some": case "every": case "find": case "findIndex": case "flatMap": case "findLast": case "findLastIndex": {
        if (args.length !== 1) fail()
        const g = callback(args[0], [of, "f64"], it)
        g.body = sure(g.body)
        if (name === "map") return each("map", it, g, `Vec<${g.body.t === "none" ? fail() : g.body.t}>`)
        if (name === "flatMap") return isVec(g.body.t) ? each(name, it, g, g.body.t) : each("map", it, g, `Vec<${g.body.t}>`)
        g.body = truth(g.body)
        const t = name === "filter" ? it.t : ["some", "every"].includes(name) ? "bool" : name.endsWith("Index") ? "f64" : isOption(of) ? fail() : `Option<${of}>`
        return each(name, it, g, t)
      }
      case "reduce": case "reduceRight": {
        if (args.length < 1 || args.length > 2) fail()
        const first = args[1] && ex(args[1])
        let t = first ? first.t : of
        const known = kindAt(e)
        if (known && known !== "Vec<?>") t = join(t, known)
        for (;;) {
          const g = callback(args[0], [t, of, "f64"]), wide = join(t, g.body.t)
          if (wide !== t) { t = wide; continue }
          const [acc, x, i] = [0, 1, 2].map(k => (g.names[k] ? node("name", g.names[k].name, g.names[k].t) : node("skip")))
          return node("each", name, t, [it, x, i, fit(sure(g.body), t), acc, ...(first ? [fit(sure(first), t)] : [])])
        }
      }
      case "slice": return method(it.t, it, n(0, 0), n(1, Infinity))
      case "concat": {
        const all = args.map(x => { const v = sure(ex(x)); return isVec(v.t) ? node("spread", "", v.t, [v]) : v })
        let t = of
        for (const v of all) t = join(t, v.k === "spread" ? inner(v.t) : v.t)
        const whole = `Vec<${t}>`
        return node("list", "", whole, [node("spread", "", whole, [fit(it, whole)]), ...all.map(v => (v.k === "spread" ? node("spread", "", whole, [fit(v.a[0], whole)]) : fit(v, t)))])
      }
      case "join": {
        if (of === "Any" && args.length === 1 && isString(kindAt(args[0]))) return any("join", "str", it, fit(ex(args[0]), "str"))
        if (!basic || args.length > 1) fail()
        const comma = node("str", ",", "str"), given = args.length && nullable(args[0]) && !has(args[0], F.Null) ? maybe(args[0]) : undefined
        const gap = given?.t === "Option<str>" ? node("orelse", "", "str", [given, comma]) : given?.t === "none" || !args.length ? comma : string(ex(args[0]))
        const wide = of === "text" || gap.t === "text"
        const x = node("name", `item_${++temporaries}_`, of)
        const strings = isString(of) ? it : node("each", "map", "Vec<str>", [it, x, node("skip"), shown(x)])
        return method(wide ? "text" : "str", fit(strings, wide ? "Vec<text>" : "Vec<str>"), fit(gap, wide ? "text" : "str"))
      }
      case "includes": case "indexOf": case "lastIndexOf": {
        if (!same || args.length !== 1) fail()
        let x = sure(nullable(args[0]) ? maybe(args[0]) : ex(args[0]))
        if (isObject(of) && x.t === `Option<${of}>`) {
          x = ready(x)
          return node("cond", "", name === "includes" ? "bool" : "f64", [node("isnone", "", "bool", [x]), name === "includes" ? node("bool", "false", "bool") : number(-1), method(name === "includes" ? "bool" : "f64", it, must(x))])
        }
        if (isOption(x.t)) x = node("must", "", inner(x.t), [x])
        if (isString(of) && isString(x.t) && (of === "text" || x.t === "text")) return method(name === "includes" ? "bool" : "f64", fit(it, "Vec<text>"), units(x))
        return method(name === "includes" ? "bool" : "f64", it, fit(x, of))
      }
      case "at": if (args.length !== 1 || isOption(of)) fail(); return method(`Option<${of}>`, it, num(args[0]))
      case "toReversed": return method(it.t, it)
      case "toSorted": return sorted(it, args)
      case "flat": if (of === "Any" && args.length < 2) return any("flat", "Vec<Any>", it, args.length ? orElse(args[0], 1) : number(1))
        if (args.length || !isVec(of)) fail(); return method(of, it)
      case "fill": {
        const size = hole(e.expression.expression)
        if (args.length !== 1 || size === undefined) fail()
        break
      }
      case "reverse": case "sort":
        // On a new array, or in place on one with a name.
        if (it.k !== "name" && !(it.k === "at")) return name === "sort" ? sorted(it, args) : node("call", "array.toReversed", it.t, [it])
        if (!pre) break
        rooted(it)
        pre.push(...change(it, name, args, e))
        return it
      case "push": case "unshift": {
        if (!pre || keyedPlace(e)) break
        rooted(it)
        pre.push(...change(it, name, args, e))
        return node("length", "", "f64", [it])
      }
      case "pop": case "shift": {
        if (!pre || args.length || isOption(of)) break
        rooted(it)
        return temporary(name === "pop" ? "last" : "first", node("take", name, `Option<${of}>`, [it]))
      }
    }
    cannot(`the array method ${name} here`)
  }
  const sorted = (it, args, there = false) => {
    const of = inner(it.t)
    if (!args.length) return ["f64", "str", "text"].includes(of) ? node("call", "sorted", it.t, [it]) : cannot(`sort() of ${it.t}`)
    const by = ts.isIdentifier(strip(args[0])) && variables.get(symbolOf(strip(args[0])))
    if (by && isOption(by.type) && isFunction(inner(by.type)) && !there) {
      // Without one it sorts as it does by itself.
      if (!plain(it)) { if (!pre) cannot("such a sort()"); it = temporary("unsorted", it) }
      return node("cond", "", it.t, [node("isnone", "", "bool", [node("name", by.name, by.type)]), sorted(it, []), sorted(it, args, true)])
    }
    // const byNumber = (a, b) => a - b
    const named = ownFunction(strip(args[0]))?.node
    const g = callback(named && ts.isArrowFunction(named) && !ts.isBlock(named.body) && !by ? named : args[0], [of, of], undefined, there)
    if (g.names.length !== 2 || g.body.t !== "f64" || !plainDeep(g.body)) cannot("such a sort()")
    const [a, b] = g.names, x = g.body
    const direct = (l, r) => x.k === "bin" && x.v === "-" && x.a[0].k === "name" && x.a[0].v === l.name && x.a[1].k === "name" && x.a[1].v === r.name
    if (of === "f64" && direct(a, b)) return node("call", "ascending", it.t, [it])
    if (of === "f64" && direct(b, a)) return node("call", "descending", it.t, [it])
    return node("sortby", "", it.t, [it, node("name", a.name, of), node("name", b.name, of), x])
  }
  const plainDeep = n => !["own", "inner", "take", "valued"].includes(n.k) && !(n.k === "at" && n.v === "row") && n.a.every(plainDeep)
  /** `o[k].push(x)`: the object and the key. */
  /** `const items = out[key]; if (items === undefined) out[key] = [x]; else items.push(x)`: there `items` is still what `out` has under that name. */
  const heldUnder = (id, e) => {
    const d = symbolOf(id)?.valueDeclaration, at = d && ts.isVariableDeclaration(d) && d.initializer && d.parent.flags & ts.NodeFlags.Const && d.parent.declarations.length === 1 && strip(d.initializer)
    if (!at || !ts.isElementAccessExpression(at) || !ts.isIdentifier(strip(at.expression)) || !ts.isIdentifier(strip(at.argumentExpression))) return
    const list = d.parent.parent.parent.statements, test = list?.[list.indexOf(d.parent.parent) + 1], key = symbolOf(strip(at.argumentExpression))?.valueDeclaration
    if (!test || !ts.isIfStatement(test) || !key || !(ts.isParameter(key) || ts.isVariableDeclaration(key) && key.parent.flags & ts.NodeFlags.Const)) return
    // Alone in its branch, and nothing is changed by the test.
    const alone = s => s && (s === e.parent || ts.isBlock(s) && s.statements.length === 1 && s.statements[0] === e.parent)
    const calm = strip(test.expression)
    return (alone(test.elseStatement) || alone(test.thenStatement)) && ts.isBinaryExpression(calm) && [calm.left, calm.right].every(x => ts.isIdentifier(strip(x)) || strip(x).kind === K.NullKeyword) ? at : undefined
  }
  const under = new Map() // such names, with where that is
  /** Whether that is all that a name is used for: the test, and adding to the list. */
  const onlyHeld = d => {
    const s = checker.getSymbolAtLocation(d.name), list = d.parent.parent.parent.statements, test = list?.[list.indexOf(d.parent.parent) + 1]
    if (!test || !ts.isIfStatement(test)) return
    let at
    const fine = n => {
      if (!ts.isIdentifier(n) || symbolOf(n) !== s || n === d.name) return !ts.forEachChild(n, c => !fine(c))
      if (n.pos >= test.expression.pos && n.end <= test.expression.end) return true
      const e = n.parent.parent
      return ts.isPropertyAccessExpression(n.parent) && n.parent.name.text === "push" && ts.isCallExpression(e) && e.expression === n.parent && !!(at = heldUnder(n, e))
    }
    return fine(f.node.body) ? at : undefined
  }
  const keyedPlace = e => {
    let on = strip(e.expression.expression)
    if (ts.isIdentifier(on)) on = under.get(symbolOf(on)) ?? on
    if (!ts.isElementAccessExpression(on)) return
    const o = receiver(on.expression)
    return isDict(o.t) ? [o, propertyName(on.argumentExpression)] : undefined
  }
  /** Statements that change an array in place. */
  const change = (it, name, args, e) => {
    const of = inner(it.t), place = keyedPlace(e)
    if (place) {
      if (name !== "push" || place[0].k !== "name" || args.length !== 1 || ts.isSpreadElement(args[0])) cannot(`the array method ${name} on an array in an object`)
      return [node("do", "dict.push", "", [...place, fit(sure(ex(args[0])), of)])]
    }
    if (name === "push" || name === "unshift") {
      const all = args.map(x => (ts.isSpreadElement(x) ? node("spread", "", "", [ex(x.expression)]) : sure(present(x))))
      for (const x of all) store(e.expression.expression, `Vec<${x.k === "spread" ? inner(x.a[0].t) : x.t}>`)
      const now = receiver(e.expression.expression), t = inner(now.t)
      if (inObject(now)) return all.some(x => x.k === "spread") || all.length !== 1 && name === "unshift" ? cannot(`${name}() on an array of an object`) : all.map(x => node("do", name, "", [now, ready(fit(x, t))]))
      return [node("do", name, "", [now, ...all.map(x => (x.k === "spread" ? node("spread", "", now.t, [fit(x.a[0], now.t)]) : fit(x, t)))])]
    }
    if (name === "sort") return [node("set", "", it.t, [it, sorted(it, args)])]
    if (name === "reverse") return [node("do", "reverse", "", [it])]
    if (name === "pop" || name === "shift") return [node("do", name, "", [it])]
    if (name === "fill" && args.length === 1 && !isVec(of)) return [node("do", "fill", "", [it, fit(sure(ex(args[0])), of)])]
    if (name === "splice" && args.length) {
      const all = args.slice(2).map(x => (ts.isSpreadElement(x) ? node("spread", "", it.t, [fit(ex(x.expression), it.t)]) : fit(sure(ex(x)), of)))
      return [node("do", "splice", "", [it, num(args[0]), args[1] ? num(args[1]) : number(Infinity), ...all])]
    }
    cannot(`the array method ${name} for its effect`)
  }

  const kindOf = t => settledKind(resultKind(p, t))
  /** The fields of the object types among the arguments, and of the result. */
  const fields = new Map()
  const tuple = (e, t) => {
    const parts = partsOf(t)
    if (e.elements.length !== parts.length || e.elements.some(x => ts.isSpreadElement(x) || ts.isOmittedExpression(x))) cannot("such a tuple")
    return node("tuple", "", t, e.elements.map((x, i) => fit(sure(ex(x)), parts[i])))
  }
  const ex = (e, mode = "") => {
    if (under.size && ts.isIdentifier(strip(e)) && under.has(symbolOf(strip(e)))) e = under.get(symbolOf(strip(e)))
    const n = whenThere(strip(e)) ?? worked(e, mode)
    if (n.t !== "Any" || strip(e) === e) return n
    // `x as string`
    const known = foundIn(checker.getTypeAtLocation(e))
    return UNWRAPPED[known] && known !== ANYTHING ? fit(n, known) : n
  }
  const worked = (e, mode = "") => {
    e = strip(e)
    if (ts.isNumericLiteral(e)) return number(Number(e.text))
    if (ts.isStringLiteralLike(e)) return e.text.isWellFormed() ? node("str", e.text, "str") : cannot("half a surrogate pair")
    if (e.kind === K.TrueKeyword || e.kind === K.FalseKeyword) return node("bool", String(e.kind === K.TrueKeyword), "bool")
    if (e.kind === K.NullKeyword) return node("none", "null", "none")
    if (ts.isTypeOfExpression(e)) { const n = maybe(e.expression); return n.t === "Any" ? any("type_of", "str", n) : cannot("typeof") }
    if (ts.isIdentifier(e)) {
      if (e.text === "undefined") return node("none", "", "none")
      const s = symbolOf(e), v = variables.get(s)
      if (stands.has(s)) return plain(stands.get(s)) ? stands.get(s) : cannot("a default that is worked out")
      if (v) {
        const n = node("name", v.name, v.type)
        n.hole = v.hole
        const t = checker.getTypeAtLocation(e)
        // One that is missing although its type says otherwise throws only where a property is taken from it.
        if (isOption(v.type) && isObject(inner(v.type))) return n
        // What the type says after a look at it.
        if (v.type === "Any") {
          const known = settledIn(s, e) || foundIn(t)
          // An object with anything in it is read as it is, without a copy.
          return mode !== "whole" && UNWRAPPED[known] && known !== ANYTHING ? fit(n, known) : n
        }
        return isOption(v.type) && mode !== "maybe" && !nullable(e) && !(t.flags & (F.Any | F.Never)) ? node("must", "", inner(v.type), [n]) : n
      }
      const d = s?.valueDeclaration
      if (d && p.program.isSourceFileDefaultLibrary(d.getSourceFile())) {
        if (e.text === "NaN") return number(NaN)
        if (e.text === "Infinity") return number(Infinity)
      }
      if (d && ts.isVariableDeclaration(d) && d.initializer && d.parent.flags & ts.NodeFlags.Const && d.parent.parent.parent.kind === K.SourceFile && !ts.isFunctionLike(strip(d.initializer))) {
        const n = apart(() => ex(d.initializer))
        const data = x => ["num", "str", "bool", "list", "tuple"].includes(x.k) && x.a.every(data)
        return data(n) ? n : cannot(`the constant ${e.text}`)
      }
      cannot(`the name ${e.text}`)
    }
    if (ts.isTemplateExpression(e)) {
      const all = [node("str", e.head.text, "str")]
      for (const s of e.templateSpans) {
        const n = ex(s.expression)
        all.push(spelled(n, s.expression), node("str", s.literal.text, "str"))
      }
      if (all.some(n => n.k === "str" && !n.v.isWellFormed())) cannot("half a surrogate pair")
      return concat(all.filter(n => n.k !== "str" || n.v))
    }
    if (isStep(e)) {
      if (!pre) cannot("a change inside a condition")
      const old = num(e.operand)
      if (ts.isPrefixUnaryExpression(e)) { pre.push(...step(e)); return temporary("now", num(e.operand)) }
      const kept = temporary("old", old)
      pre.push(...step(e))
      return kept
    }
    if (ts.isPrefixUnaryExpression(e)) {
      if (e.operator === K.ExclamationToken) return condition(e)
      if (e.operator === K.PlusToken) return toNumber(ex(e.operand, "num"))
      const x = num(e.operand)
      if (x.k === "num") return number(e.operator === K.MinusToken ? -Number(x.v) : ~Number(x.v))
      return node(e.operator === K.MinusToken ? "neg" : "flip", "", "f64", [x])
    }
    if (ts.isConditionalExpression(e)) {
      // One that is clear from the types, as in a copy for one caller.
      const sure = strip(e.condition).kind
      if (sure === K.TrueKeyword || sure === K.FalseKeyword) { const x = sure === K.TrueKeyword ? e.whenTrue : e.whenFalse; return nullable(x) ? maybe(x) : ex(x) }
      const c = condition(e.condition)
      if (c.k === "bool") { const x = c.v === "true" ? e.whenTrue : e.whenFalse; return nullable(x) ? maybe(x) : ex(x) }
      const [a, b] = apart(() => [e.whenTrue, e.whenFalse].map(x => (nullable(x) ? maybe(x) : ex(x)))), t = join(a.t, b.t)
      return node("cond", "", t, [c, fit(a, t), fit(b, t)])
    }
    if (ts.isBinaryExpression(e)) {
      const op = e.operatorToken.kind
      if (op >= K.FirstAssignment && op <= K.LastAssignment) {
        if (!pre) cannot("an assignment inside a condition")
        pre.push(...assignment(e))
        return temporary("kept", ex(e.left))
      }
      if (isLogic(e)) {
        const isBool = x => kindAt(x) === "bool"
        if (isBool(e.left) && isBool(e.right)) return condition(e)
        const a = maybe(e.left), b = apart(() => (nullable(e.right) ? maybe(e.right) : ex(e.right)))
        if (!plain(a)) cannot("|| or && after a call")
        const or = op === K.BarBarToken
        const kept = isOption(a.t) && or ? node("must", "", inner(a.t), [a]) : a
        const t = join(kept.t, b.t)
        return node("cond", "", t, or ? [truth(a), fit(kept, t), fit(b, t)] : [truth(a), fit(b, t), fit(a, t)])
      }
      if (op === K.QuestionQuestionToken) {
        let a = maybe(e.left)
        if (a.k === "cond" && pre) a = temporary("kept", a)
        const b = apart(() => (nullable(e.right) ? maybe(e.right) : ex(e.right)))
        if (a.t === "Any") {
          if (!plain(a)) a = pre ? temporary("kept", a) : cannot("?? after a value of any type")
          return node("cond", "", "Any", [any("is_nil", "bool", a), fit(sure(b), "Any"), a])
        }
        if (!isOption(a.t)) return a.t === "none" ? b : a
        const t = join(inner(a.t), b.t)
        if (isOption(b.t) || b.t === "none") {
          if (!plain(a)) cannot("?? with something that may be missing on the right")
          return node("cond", "", `Option<${bare(t)}>`, [node("isnone", "", "bool", [a]), fit(b, `Option<${bare(t)}>`), fit(a, `Option<${bare(t)}>`)])
        }
        return node("orelse", "", t, [fit(a, `Option<${t}>`), fit(b, t)])
      }
      if (op === K.InstanceOfKeyword) {
        const n = maybe(e.left), of = strip(e.right), s = ts.isIdentifier(of) && symbolOf(of)
        if (n.t !== "Any" || !s?.valueDeclaration || !p.program.isSourceFileDefaultLibrary(s.valueDeclaration.getSourceFile()) || of.text === "Object") cannot("instanceof")
        return any("instance", "bool", n, node("str", of.text, "str"))
      }
      if (op === K.InKeyword) {
        const on = unboxed(e.right)
        if (on.t === "Any") return any(on.v === "any opened" ? "boxed_has?" : "has?", "bool", on, keyOf(e.left))
        // Every object also has a few properties of its own; the helper stops at those.
        return isDict(on.t) ? node("call", "dict.in", "bool", [on, propertyName(e.left)]) : cannot("in")
      }
      if ([K.EqualsEqualsEqualsToken, K.EqualsEqualsToken].includes(op)) return equality(e, op === K.EqualsEqualsEqualsToken)
      if ([K.ExclamationEqualsEqualsToken, K.ExclamationEqualsToken].includes(op)) return node("not", "", "bool", [equality(e, op === K.ExclamationEqualsEqualsToken)])
      if ([K.LessThanToken, K.LessThanEqualsToken, K.GreaterThanToken, K.GreaterThanEqualsToken].includes(op)) {
        const [a, b] = [e.left, e.right].map(x => { const n = ex(x, "num"); return isOption(n.t) ? node("must", "", inner(n.t), [n]) : n })
        if (a.t === "Any" || b.t === "Any") return node("cmp", e.operatorToken.getText(), "bool", [any("order", "f64", fit(a, "Any"), fit(b, "Any")), number(0)])
        if (isString(a.t) && isString(b.t)) return node("order", e.operatorToken.getText(), "bool", [units(a), units(b)])
        if (a.t !== "f64" || b.t !== "f64") cannot(`${a.t || a.k} ordered against ${b.t || b.k}`)
        return node("cmp", e.operatorToken.getText(), "bool", [a, b])
      }
      if (op === K.PlusToken) return addition(e.left, e.right)
      if (BINARY[op]) return binary(BINARY[op], num(e.left), num(e.right))
      cannot(`the operator ${e.operatorToken.getText()}`)
    }
    if (ts.isElementAccessExpression(e)) {
      if (e.questionDotToken) cannot("?.[]")
      return element(e, mode === "maybe" ? "" : mode)
    }
    if (ts.isPropertyAccessExpression(e)) {
      const on = strip(e.expression)
      if (ts.isIdentifier(on) && CONSTANTS[on.text] && !variables.has(symbolOf(on)) && typeof CONSTANTS[on.text][e.name.text] === "number") return number(CONSTANTS[on.text][e.name.text])
      if (linked && isObject(bare(kindAt(on)))) {
        const g = p.methodOf(p, e)
        if (g) return g.method.how === "get" && !e.questionDotToken ? own(g, [led(on)]) : cannot("a method as a value")
        if (e.questionDotToken) {
          const n = maybe(on)
          if (isOption(n.t)) {
            const x = n.k === "name" ? n : pre ? temporary("on", n) : cannot("?. here")
            const got = property(must(x), e.name.text), t = isOption(got.t) ? got.t : `Option<${got.t}>`
            return node("cond", "", t, [node("isnone", "", "bool", [x]), node("none", "", t), fit(got, t)])
          }
        }
        const got = property(led(on), e.name.text)
        return isOption(got.t) && !isObject(inner(got.t)) && mode !== "maybe" && !nullable(e) ? must(got) : got
      }
      if (e.name.text === "length") {
        const n = e.questionDotToken && !there.has(asks(e)) ? maybe(on) : receiver(on)
        if (isOption(n.t)) cannot("?. on something that may be missing")
        if (n.k === "str") return number(n.v.length)
        if (isVec(n.t) || isString(n.t)) return node("length", "", "f64", [n])
      }
      if (e.getText() === "Object.prototype") return node("str", "Object", "Proto")
      // What is asked of a property that isn't there.
      if (e.questionDotToken && ts.isCallExpression(on) && on.expression.getText() === "Object.getOwnPropertyDescriptor") return ex(on)
      const n = ts.isIdentifier(on) && variables.has(symbolOf(on)) || e.name.text === "size" ? receiver(on) : node("none")
      // x?.name
      if (n.t === "Any" && e.questionDotToken && n.k === "name" && (!OF_ITS_OWN.has(e.name.text) || e.name.text === "constructor")) return node("cond", "", "Any", [any("is_nil", "bool", n), any("nothing", "Any"), any("property?", "Any", n, node("str", e.name.text, "str"))])
      if (n.t === "Any") return e.questionDotToken || OF_ITS_OWN.has(e.name.text) && e.name.text !== "constructor" ? cannot(`the property ${e.name.text} of any value`) : any("property?", "Any", n, node("str", e.name.text, "str"))
      if (e.name.text === "size" && (isSet(n.t) || isMap(n.t))) return node("call", "size", "f64", [n])
      const read = n.t.startsWith("R:") && p.methodOf(p, e)
      if (read) return read.method.how === "get" ? own(read, [n]) : cannot("a method as a value")
      const field = fields.get(n.t)?.get(e.name.text)
      if (field) return node("field", e.name.text, field, [n])
      if (isDict(n.t)) {
        return entry(n, node("str", e.name.text, "str"), mode)
      }
      cannot(`the property ${e.name.text}`)
    }
    if (ts.isObjectLiteralExpression(e)) {
      const t = checker.getContextualType(e), of = t ? kindOf(t) : ""
      if (isObject(bare(of))) return make(e, bare(of))
      const like = linked && alike(checker.getTypeAtLocation(e))
      if (like) return make(e, like)
      if (isDict(of) && !e.properties.length) return node("call", "map.new", of)
      // { ...o, [name]: value } with values of one type.
      if (isDict(of) && of !== ANYTHING && (ts.isSpreadAssignment(e.properties[0]) && e.properties.length > 1 || ts.isPropertyAssignment(e.properties[0])) && e.properties.slice(1).every(ts.isPropertyAssignment)) {
        const whole = ts.isSpreadAssignment(e.properties[0]), x = whole ? ex(e.properties[0].expression) : node("call", "map.new", of), more = e.properties.slice(whole ? 1 : 0), v = pair(of)[1]
        if (x.t === of) return node("call", "dict.with", of, [x, node("list", "", "Vec<str>", more.map(y => (ts.isComputedPropertyName(y.name) ? propertyName(y.name.expression) : node("str", y.name.text, "str")))), node("list", "", `Vec<${v}>`, more.map(y => fit(sure(ex(y.initializer)), v)))])
      }
      // One of anything, by its names.
      const up = e.parent && ts.isPropertyAssignment(e.parent) && e.parent.parent
      if (["Any", ANYTHING].includes(of || (t ? isAnyObject(t) ? "Any" : kind(p, t) : !e.properties.length && ts.isVariableDeclaration(e.parent) ? "Any" : up && anythings.has(up) && "Any"))) {
        anythings.add(e)
        // Several objects in one, each over what was there before it.
        if (e.properties.slice(1).some(ts.isSpreadAssignment)) return e.properties.reduce((to, x) => {
          if (ts.isSpreadAssignment(x)) return any("merged", ANYTHING, to, any("spread", ANYTHING, fit(sure(maybe(x.expression)), "Any")))
          const value = ts.isShorthandPropertyAssignment(x) ? shorthand(x.name) : ts.isPropertyAssignment(x) ? nullable(x.initializer) ? maybe(x.initializer) : whatIsThere(x.initializer) ?? ex(x.initializer) : cannot("an object")
          return any("made", ANYTHING, to, node("list", "", "Vec<str>", [ts.isPropertyAssignment(x) && ts.isComputedPropertyName(x.name) ? propertyName(x.name.expression) : node("str", x.name.text, "str")]), node("list", "", "Vec<Any>", [fit(sure(value), "Any")]))
        }, node("call", "map.new", ANYTHING))
        const [on, ...more] = e.properties, from = on && ts.isSpreadAssignment(on) ? any("spread", ANYTHING, fit(sure(maybe(on.expression)), "Any")) : undefined
        const parts = from ? more : [...e.properties]
        if (!parts.length) return from ?? node("call", "map.new", ANYTHING)
        const names = parts.map(x => ts.isShorthandPropertyAssignment(x) || ts.isPropertyAssignment(x) && !ts.isComputedPropertyName(x.name) ? node("str", x.name.text, "str") : ts.isPropertyAssignment(x) ? propertyName(x.name.expression) : cannot("an object"))
        const values = parts.map(x => (ts.isShorthandPropertyAssignment(x) ? shorthand(x.name) : nullable(x.initializer) ? maybe(x.initializer) : whatIsThere(x.initializer) ?? ex(x.initializer))).map(n => fit(sure(n), "Any"))
        return any("made", ANYTHING, from ?? node("call", "map.new", ANYTHING), node("list", "", "Vec<str>", names), node("list", "", "Vec<Any>", values))
      }
      if ((isDict(of) || !of || !t) && e.properties.length === 1 && ts.isSpreadAssignment(e.properties[0])) {
        const x = ex(e.properties[0].expression)
        if (isDict(x.t) && (!isDict(of) || x.t === of)) return node("call", "map.copied", x.t, [x])
      }
      cannot("an object")
    }
    if (ts.isArrayLiteralExpression(e)) {
      const wanted = checker.getContextualType(e), of = wanted ? kindOf(wanted) : "", pairs = of || !wanted ? "" : kind(p, wanted)
      if (isTuple(of) || isTuple(pairs)) return tuple(e, of || pairs)
      const n = list(e.elements)
      const t = n.t.includes("?") ? kindAt(e) : ""
      return t && !t.includes("never") ? fit(n, t) : n
    }
    if (ts.isNewExpression(e)) {
      if (e.expression.getText() === "Array") return created(e, [...(e.arguments ?? [])])
      const t = kindAt(e), given = [...(e.arguments ?? [])]
      if (isObject(t)) { const g = p.methodOf(p, e); return g ? own(g, passed(given)) : initial(e, t) }
      if ((isSet(t) || isMap(t)) && !given.length) return node("call", "map.new", t)
      // One that doesn't say what is in it, by the first that is added.
      if (checker.getTypeAtLocation(e).symbol?.name === "Set" && !given.length && ts.isVariableDeclaration(e.parent) && ts.isIdentifier(e.parent.name)) {
        const s = checker.getSymbolAtLocation(e.parent.name)
        let of = ""
        const look = n => {
          if (ts.isCallExpression(n) && n.arguments.length === 1 && ts.isPropertyAccessExpression(n.expression) && n.expression.name.text === "add" && ts.isIdentifier(n.expression.expression) && symbolOf(n.expression.expression) === s) of ||= kindAt(n.arguments[0])
          ts.forEachChild(n, look)
        }
        look(f.node.body)
        if (["f64", "str"].includes(of)) return node("call", "map.new", `Set<${of}>`)
      }
      const unsaid = checker.getTypeAtLocation(e).symbol?.name === "Set" && checker.getTypeArguments(checker.getTypeAtLocation(e))[0]?.flags & F.Unknown
      if ((isSet(t) || unsaid) && given.length === 1) {
        let xs = ex(given[0])
        if (isString(xs.t)) xs = node("call", "chars", "Vec<str>", [fit(xs, "str")])
        if (isSet(xs.t)) xs = itemsOf(xs)
        const of = isSet(t) ? inner(t) : isVec(xs.t) && isString(inner(xs.t)) ? "str" : inner(xs.t)
        if (!["f64", "str"].includes(of)) cannot("a Set of such values")
        return node("call", "set.of", `Set<${of}>`, [fit(xs, `Vec<${of}>`)])
      }
      cannot(`new ${e.expression.getText()}`)
    }
    if (ts.isCallExpression(e)) {
      // Array(n).fill(x), which has no holes in the end
      const f = strip(e.expression)
      if (ts.isPropertyAccessExpression(f) && f.name.text === "fill" && e.arguments.length === 1) {
        const size = hole(f.expression)
        if (size) {
          const x = sure(ex(e.arguments[0]))
          return isVec(x.t) || x.t === "none" ? cannot("fill() with an array") : node("call", "filled", `Vec<${x.t}>`, [size, x])
        }
      }
      return call(e, mode)
    }
    if (ts.isFunctionLike(e)) {
      // (x, i) => f(x, i) does what f does.
      const b = ts.isArrowFunction(e) && strip(e.body), f = b && ts.isCallExpression(b) && ts.isIdentifier(strip(b.expression)) && variables.get(symbolOf(strip(b.expression)))
      if (f && theFunction(f) && b.arguments.length === e.parameters.length && e.parameters.every((x, i) => ts.isIdentifier(x.name) && !x.initializer && !x.dotDotDotToken
        && ts.isIdentifier(b.arguments[i]) && b.arguments[i].text === x.name.text)) return node("name", f.name, f.type)
      return written(e)
    }
    if (ts.isRegularExpressionLiteral(e)) cannot("a regular expression")
    cannot(ts.SyntaxKind[e.kind])
  }

  /** One statement, with what has to run before it. Whatever was moved ahead must not matter to the rest. */
  const whole = make => {
    const outer = pre
    pre = []
    const out = make(), before = pre
    pre = outer
    const roots = new Set()
    const root = n => { while (n.k === "at") n = n.a[0]; return n.k === "get" ? fieldName(n) : n.k === "field" && n.a[0].k === "name" ? `${n.a[0].v}.${n.v}` : n.v }
    for (const s of before) {
      if (s.k === "set" || s.k === "do") roots.add(root(s.a[0]))
      if (s.k === "let" && s.a[0].k === "take") roots.add(root(s.a[0].a[0]))
      if (s.k === "let" && s.a[0].k === "own") for (const x of s.a[0].a) {
        if (x.k === "lend") roots.add(root(x.a[0]))
        if (x.k === "heap") for (const name of x.v.split(" ")) if (name) roots.add(name)
      }
    }
    const list = Array.isArray(out) ? out : [out]
    // Where an element is set, its array was looked up before the call.
    for (const s of before) for (const name of s.a?.[0]?.rebinds ?? []) if (list.some(n => n.k === "set" && n.a[0].k === "at" && root(n.a[0]) === name)) cannot(`${name} used and changed in one statement`)
    // What push(), sort() and reverse() give back is read from the changed array itself, once.
    const itself = before.length === 1 && before[0].k !== "let" && isVec(before[0].a[0].t) ? 1 : 0
    // What a statement sets is only named by it, not read.
    const target = name => list.filter(n => (n.k === "set" || n.k === "do") && root(n.a[0]) === name).length
    for (const name of roots) if (seenIn(node("", "", "", list), name) > itself + target(name)) cannot(`${name} used and changed in one statement`)
    // A call that is all of the statement stays in it.
    const call = before.at(-1), one = list.length === 1 && ["let", "return"].includes(list[0].k) && list[0].a[0]
    if (one && one.k === "name" && call?.k === "let" && call.v === one.v && call.a[0].k === "own") { before.pop(); list[0].a[0] = call.a[0] }
    return [before, out]
  }
  const fieldName = n => `${n.a[0].t}.${n.v}`
  /** How often a variable is looked at, or a field of any object: `L:m.Node.next`. */
  const seenIn = (n, name) => (!name.startsWith("L:") && name.includes(".") ? n.a.reduce((sum, x) => sum + seenIn(x, name), n.k === "field" && n.a[0].k === "name" && `${n.a[0].v}.${n.v}` === name || n.k === "name" && n.v === name.split(".")[0] && n.whole ? 1 : 0) : name.startsWith("L:") ? n.a.reduce((sum, x) => sum + seenIn(x, name), n.k === "get" && fieldName(n) === name ? 1 : 0) : times(n, name))
  const simple = make => { const [before, out] = whole(make); return [...before, ...out] }
  const block = s => (ts.isBlock(s) ? s.statements.flatMap(x => statement(x)) : statement(s))
  const body = s => node("block", "", "", block(s))

  const loop = (test, next, inside) => {
    // `continue` runs `next` first.
    loops.push({ next })
    const [before, check] = test ? whole(() => condition(test)) : [[], node("bool", "true", "bool")]
    const does = inside()
    loops.pop()
    if (!before.length) return node("while", "", "", [check, node("block", "", "", does), node("block", "", "", next)])
    return node("while", "", "", [node("bool", "true", "bool"), node("block", "", "", [...before, node("if", "", "", [node("not", "", "bool", [check]), node("block", "", "", [node("break")]), node("block")]), ...does]), node("block", "", "", next)])
  }
  /** `o[k]`, which may be missing although its type doesn't say so. */
  const fromKeys = e => ts.isElementAccessExpression(strip(e)) && isDict(kindAt(strip(e).expression)) && !mapData(strip(e).expression)
  const declaration = d => {
    if (ts.isArrayBindingPattern(d.name)) {
      const from = temporary("parts", ex(d.initializer))
      if (!isVec(from.t) && !(isTuple(from.t) && d.name.elements.length <= partsOf(from.t).length)) cannot("such a destructuring")
      if (isTuple(from.t) && !partsOf(from.t).every(t => SIMPLE.includes(t))) cannot("an array taken out of a tuple")
      // Past the end there is undefined, where something asks for it.
      const asked = x => { const s = x && ts.isIdentifier(x.name) && checker.getSymbolAtLocation(x.name), look = n => ts.isIdentifier(n) && symbolOf(n) === s && n !== x.name && (ts.isBinaryExpression(n.parent) && [K.EqualsEqualsEqualsToken, K.ExclamationEqualsEqualsToken, K.EqualsEqualsToken, K.ExclamationEqualsToken, K.QuestionQuestionToken].includes(n.parent.operatorToken.kind) || n.parent.questionDotToken) || !!ts.forEachChild(n, look); return !!s && look(f.node.body) }
      const part = i => (from.t === "Vec<Any>" ? node("cond", "", "Any", [node("cmp", "<", "bool", [number(i), node("length", "", "f64", [from])]), node("at", "", "Any", [from, number(i)]), any("nothing", "Any")]) : isVec(from.t) ? asked(d.name.elements[i]) && isString(inner(from.t)) ? node("at", "maybe", `Option<${inner(from.t)}>`, [from, number(i)]) : node("at", "", inner(from.t), [from, number(i)]) : node("part", String(i), partsOf(from.t)[i], [from]))
      return d.name.elements.flatMap((x, i) => {
        if (ts.isOmittedExpression(x)) return []
        if (!ts.isIdentifier(x.name)) cannot("such a destructuring")
        if (x.initializer) {
          // const [a, b = 0] = list, where nothing in the list is undefined.
          const other = ex(x.initializer), of = inner(from.t)
          if (!isVec(from.t) || !["f64", "str", "text"].includes(of) || !["num", "str"].includes(other.k)) cannot("such a destructuring")
          const t = isString(of) && isString(other.t) || of === other.t ? of : "Any", at = node("at", "", of, [from, number(i)])
          const v = declare(x.name, t)
          return [node("let", v.name, v.type, [fit(node("cond", "", t, [node("cmp", "<", "bool", [number(i), node("length", "", "f64", [from])]), fit(at, t), fit(other, t)]), v.type)])]
        }
        if (x.dotDotDotToken) {
          if (!isVec(from.t)) cannot("such a destructuring")
          const v = declare(x.name, from.t)
          return [node("let", v.name, v.type, [fit(node("call", "array.slice", from.t, [from, number(i), number(Infinity)]), v.type)])]
        }
        const v = declare(x.name, part(i).t)
        return [node("let", v.name, v.type, [fit(part(i), v.type)])]
      })
    }
    if (!ts.isIdentifier(d.name)) cannot("a destructured object")
    if (d.initializer && ts.isFunctionLike(strip(d.initializer))) return innerFunction(checker.getSymbolAtLocation(d.name))
    const listed = d.initializer && onlyHeld(d)
    if (listed) { under.set(checker.getSymbolAtLocation(d.name), listed); return [] }
    const known = kindAt(d.name)
    const v = declare(d.name, d.type || !d.initializer ? known : "")
    if (!d.initializer && v.type === "Any") return [node("let", v.name, "Any", [any("nothing", "Any")])]
    if (!d.initializer && checker.getTypeAtLocation(d.name).flags & (F.Unknown | F.Any)) {
      // `let x`, when the compiler knows that it has a value wherever it is read
      const s = checker.getSymbolAtLocation(d.name), unset = n => ts.isIdentifier(n) && n !== d.name && symbolOf(n) === s && !(ts.isBinaryExpression(n.parent) && n.parent.left === n && n.parent.operatorToken.kind === K.EqualsToken) && has(n, F.Undefined | F.Any) || !!ts.forEachChild(n, unset)
      if (isVec(v.type) && setNext(d, s)) return [node("let", v.name, v.type, [])]
      if (["bool", "str"].includes(v.type) && !unset(f.node.body)) return [node("let", v.name, v.type, [])]
      if (!["?", "f64"].includes(v.type)) cannot("a variable without a value or a type")
      if (!v.hole) { v.hole = true; changed = true }
      return [node("let", v.name, v.type, [node("call", "hole", v.type)])]
    }
    if (!d.initializer) {
      return [node("let", v.name, v.type, [])]
    }
    const value = kept(v, nullable(d.initializer) || fromKeys(d.initializer) ? maybe(d.initializer) : ex(d.initializer))
    widen(v, value.t)
    if (v.type.includes("?") && known) widen(v, known)
    return [node("let", v.name, v.type, [fit(value, v.type)])]
  }
  const declarations = l => {
    if (!(l.flags & (ts.NodeFlags.Let | ts.NodeFlags.Const))) cannot("var")
    return l.declarations.flatMap(d => simple(() => declaration(d)))
  }

  /** An object written out, to be given back. */
  const object = e => {
    if (!ts.isObjectLiteralExpression(e)) cannot("an object that isn't written where it's returned")
    const values = new Map(e.properties.map(x => {
      if (ts.isShorthandPropertyAssignment(x)) return [x.name.text, x.name]
      return ts.isPropertyAssignment(x) && !ts.isComputedPropertyName(x.name) ? [x.name.text, x.initializer] : cannot("an object like this")
    }))
    const all = fields.get(result)
    if (values.size !== e.properties.length || [...values.keys()].some(k => !all.has(k))) cannot("an object like this")
    return node("record", [...all.keys()].join(" "), result, [...all].map(([name, t]) => {
      if (!values.has(name)) return isOption(t) ? node("none", "", t) : cannot("an object like this")
      const x = values.get(name)
      return fit(sure(ts.isShorthandPropertyAssignment(x.parent) ? shorthand(x) : isOption(t) ? maybe(x) : ex(x)), t)
    }))
  }
  /** o[name] as a value of any type, which is undefined where there is none, whatever the types say. */
  const whatIsThere = e => {
    e = strip(e)
    if (ts.isIdentifier(e)) { const v = variables.get(symbolOf(e)), d = symbolOf(e)?.valueDeclaration; return v && isOption(v.type) && d && ts.isVariableDeclaration(d) && d.initializer && fromKeys(d.initializer) ? maybe(e) : undefined }
    const on = ts.isElementAccessExpression(e) && ex(e.expression)
    if (!on || !isDict(on.t) || pair(on.t)[1] === "Any") return
    const found = node("call", "dict.get", `Option<${pair(on.t)[1]}>`, [on, propertyName(e.argumentExpression)])
    return node("cond", "", "Any", [node("isnone", "", "bool", [found]), any("nothing", "Any"), wrapped(node("must", "", pair(on.t)[1], [found]))])
  }
  /** The type {}, which says nothing of what is in it. */
  const isAnyObject = t => !!(t.flags & F.Object) && !t.symbol?.declarations?.some(ts.isInterfaceDeclaration) && !checker.getPropertiesOfType(t).length && !checker.getIndexInfosOfType(t).length && !t.getCallSignatures().length
  const anythings = new Set() // objects written in place that can have anything in them
  const shorthand = id => {
    const v = variables.get(checker.getShorthandAssignmentValueSymbol(id.parent))
    if (!v) cannot(`the name ${id.text}`)
    return Object.assign(node("name", v.name, v.type), { hole: v.hole })
  }
  const given = e => {
    if (gives.startsWith("R:")) return [node("return", "", "", [object(strip(e))])]
    const n = (isOption(gives) ? n => n : settled)(isOption(gives) || nullable(e) ? maybe(e) : ex(e))
    if (gives === "f64" && maybeHole(n)) {
      if (within) return [node("return", "", "", [sure(n)])]
      tools.holey.add(`${f.module}.${f.name}`)
    }
    if (gives === "none" && !within && mine.gives) return [node("return")]
    if (gives === "none") cannot("a value from a function inside that gives none")
    if (boxed && !within) return [node("let", boxNames[1], gives, [fit(n, gives)]), node("do", "any.unbox", "", [boxed.on, boxed.was]), node("return", "", "", [node("name", boxNames[1], gives)])]
    return [node("return", "", "", [fit(n, gives)])]
  }

  /** The map or object that `m`, `m.entries()` or `Object.entries(o)` goes over in pairs. */
  const entriesOf = e => {
    if (isMap(kindAt(e))) return e
    if (!ts.isCallExpression(e) || !ts.isPropertyAccessExpression(e.expression) || e.expression.name.text !== "entries") return
    const on = strip(e.expression.expression)
    if (isMap(kindAt(on)) && !e.arguments.length) return on
    if (ts.isIdentifier(on) && on.text === "Object" && !variables.has(symbolOf(on)) && e.arguments.length === 1 && isDict(kindAt(strip(e.arguments[0])) || variables.get(symbolOf(strip(e.arguments[0])))?.type || "")) return strip(e.arguments[0])
  }
  const names = (pattern, types) => pattern.elements.map((x, i) => (ts.isOmittedExpression(x) ? undefined :
    ts.isBindingElement(x) && ts.isIdentifier(x.name) && !x.initializer && !x.dotDotDotToken && types[i] ? declare(x.name, types[i]) : cannot("a destructuring loop")))
  const inLoop = make => {
    const outer = pre
    pre = undefined
    loops.push({ next: [] })
    const out = make()
    loops.pop()
    pre = outer
    return out
  }
  const inner_functions = new Map() // symbol -> { name, node, params, t }
  const findInner = n => {
    const fn = ts.isFunctionDeclaration(n) ? n : ts.isVariableDeclaration(n) && n.initializer && ts.isFunctionLike(strip(n.initializer)) ? strip(n.initializer) : undefined
    if (fn && n.name && ts.isIdentifier(n.name) && fn.body) inner_functions.set(checker.getSymbolAtLocation(n.name), { name: claim(n.name.text), node: fn, fixed: !ts.isVariableDeclaration(n) || !!(n.parent.flags & ts.NodeFlags.Const) })
    ts.forEachChild(n, findInner)
  }
  const describeInner = g => {
    if (g.params) return g
    g.changes = new Set()
    if (!g.fixed || g.node.typeParameters || g.node.asteriskToken || g.node.modifiers?.length) cannot("such a function inside")
    const type = checker.getSignatureFromDeclaration(g.node).getReturnType()
    g.t = type.flags & (F.Void | F.Undefined | F.Never) ? "none" : kindOf(type) || cannot("the type of a function inside")
    g.params = g.node.parameters.map(x => {
      const all = kind(p, checker.getTypeAtLocation(x)), t = x.type ? all : settledKind(all)
      if (!t || !ts.isIdentifier(x.name) || x.dotDotDotToken || x.initializer && isOption(t)) cannot("an argument of a function inside")
      return { id: x.name, t, other: x.initializer }
    })
    return g
  }
  /** Whether something changes in an array, or in one inside it. */
  const changesIn = (n, name) => (["do", "take", "lend"].includes(n.k) || n.k === "set" && n.a[0].k === "at" ? n.a.slice(0, 1) : n.k === "sets" ? n.a.slice(0, n.a.length / 2).filter(x => x.k === "at") : [])
    .some(x => { while (x.k === "at") x = x.a[0]; return x.k === "name" && x.v === name }) || n.a.some(x => changesIn(x, name))
  /** A function inside: its body, what it gives back, and its parameters. */
  const innerFunction = symbol => {
    const g = describeInner(inner_functions.get(symbol) ?? cannot("a function inside"))
    const outer = [pre, loops, gives, within]
    pre = undefined
    loops = []
    gives = g.t
    within = true
    const names = g.params.map(x => { const v = declare(x.id, x.t); return v.type === x.t ? node("name", v.name, x.t) : cannot("an argument of a function inside that changes its type") })
    const does = ts.isBlock(g.node.body) ? body(g.node.body) : node("block", "", "", simple(() => (g.t === "none" ? effects(g.node.body) : given(g.node.body))))
    ;[pre, loops, gives, within] = outer
    // An array that it changes is handed to it to be changed.
    names.forEach((x, i) => { if (isVec(x.t) && changesIn(does, x.v) && !g.changes.has(i)) { g.changes.add(i); changed = true } })
    return [node("def", g.name, g.t, [does, ...names.map((x, i) => ({ ...x, a: g.changes.has(i) ? [node("skip")] : [] }))])]
  }
  const callInner = (g, args, e) => {
    describeInner(g)
    // Which array it is can't be told here, so it may only be passed on.
    let up = e.parent
    while (ts.isParenthesizedExpression(up)) up = up.parent
    if (/(Vec|Set|Map|Dict)</.test(g.t) && !ts.isReturnStatement(up) && !ts.isExpressionStatement(up)) cannot("an array from a function inside")
    if (args.length > g.params.length || args.some(ts.isSpreadElement) || args.some((x, i) => g.params[i].other && nullable(x))) cannot("a call to a function inside with other arguments")
    return node("inner", g.name, g.t, g.params.map(({ t, other }, i) => {
      const x = args[i]
      if (!x) return other ? fit(apart(() => ex(other)), t) : isOption(t) ? node("none", "", t) : cannot("a call to a function inside with other arguments")
      return fit(sure(nullable(x) ? maybe(x) : ex(x)), t)
    }).map((n, i) => (g.changes.has(i) ? node("lend", "", n.t, [n.k === "name" ? n : pre ? temporary("list", n) : cannot("a call to a function inside that changes its argument")]) : n)))
  }
  const entryLoop = (over, pattern, inside) => simple(() => {
    const m = receiver(over), [key, value] = pair(m.t)
    if (m.k !== "name") cannot("a loop over a map without a name")
    const [k, v] = names(pattern, [key, value])
    const at = k ?? { name: `key_${++temporaries}_`, type: key }
    const start = v ? [node("let", v.name, v.type, [fit(isDict(m.t) && value === "Any" ? entry(m, node("name", at.name, key)) : node("must", "", value, [node("call", isDict(m.t) ? "dict.get" : "map.get", `Option<${value}>`, [m, node("name", at.name, key)])]), v.type)])] : []
    const does = inLoop(() => body(inside))
    return [node("for", "", "", [itemsOf(m, "keys"), node("name", at.name, at.type), node("skip"), node("block", "", "", [...start, does])])]
  })
  const tupleLoop = (over, pattern, inside) => simple(() => {
    const xs = receiver(over), t = inner(xs.t), item = `item_${++temporaries}_`
    const start = names(pattern, partsOf(t)).flatMap((v, i) => (v ? [node("let", v.name, v.type, [fit(node("part", String(i), partsOf(t)[i], [node("name", item, t)]), v.type)])] : []))
    const does = inLoop(() => body(inside))
    return [node("for", "", "", [xs, node("name", item, t), node("skip"), node("block", "", "", [...start, does])])]
  })
  const never = n => (n.k === "bool" && n.v === "false") || (n.k === "and" && never(n.a[0]))
  /** return e, and of `test ? a : b` only the side that is asked for where the other would change something. */
  const giveBack = e => {
    const c = strip(e)
    if (!ts.isConditionalExpression(c) || ![c.whenTrue, c.whenFalse].some(changesSome)) return simple(() => given(e))
    const [before, check] = whole(() => condition(c.condition))
    return [...before, node("if", "", "", [check, node("block", "", "", giveBack(c.whenTrue)), node("block", "", "", giveBack(c.whenFalse))])]
  }
  const statement = s => {
    if (ts.isEmptyStatement(s) || ts.isInterfaceDeclaration(s) || ts.isTypeAliasDeclaration(s)) return []
    if (ts.isBlock(s)) return block(s)
    if (ts.isVariableStatement(s)) return declarations(s.declarationList)
    if (ts.isReturnStatement(s)) {
      if (!s.expression) return gives === "none" ? [node("return")] : gives.startsWith("Option<") ? [node("return", "", "", [node("none", "", gives)])] : cannot("a return without a value")
      return giveBack(s.expression)
    }
    if (ts.isThrowStatement(s)) {
      const e = strip(s.expression)
      const lib = () => symbolOf(e.expression)?.declarations?.every(d => p.program.isSourceFileDefaultLibrary(d.getSourceFile()))
      if (!(ts.isNewExpression(e) || (ts.isCallExpression(e) && /^\w*Error$/.test(e.expression.getText()) && lib())) || !ts.isIdentifier(e.expression)) cannot("a throw of something else than a new error")
      return [node("throw", e.expression.text)]
    }
    if (ts.isIfStatement(s)) {
      const [before, check] = whole(() => condition(s.expression))
      // With the types this has here, such as in a generic function taken for numbers, some branches can't run.
      if (never(check)) return [...before, ...(s.elseStatement ? block(s.elseStatement) : [])]
      return [...before, node("if", "", "", [check, body(s.thenStatement), s.elseStatement ? body(s.elseStatement) : node("block")])]
    }
    if (ts.isWhileStatement(s)) return [loop(s.expression, [], () => block(s.statement))]
    if (ts.isDoStatement(s)) {
      const [before, check] = whole(() => condition(s.expression))
      const last = [...before, node("if", "", "", [node("not", "", "bool", [check]), node("block", "", "", [node("break")]), node("block")])]
      return [loop(undefined, last, () => block(s.statement))]
    }
    if (ts.isForStatement(s)) {
      const first = !s.initializer ? [] : ts.isVariableDeclarationList(s.initializer) ? declarations(s.initializer) : effects(s.initializer)
      const inside = loop(s.condition, s.incrementor ? effects(s.incrementor) : [], () => block(s.statement))
      return [node("block", "scope", "", [...first, inside])]
    }
    if (ts.isForInStatement(s)) {
      const name = ts.isVariableDeclarationList(s.initializer) && s.initializer.declarations[0].name
      if (!name || !ts.isIdentifier(name)) cannot("such a for loop")
      // Which keys come while the object changes isn't said here.
      const over = strip(s.expression).getText(), touches = n => (ts.isDeleteExpression(n) || ts.isBinaryExpression(n) && n.operatorToken.kind === K.EqualsToken) && strip(n.expression ?? n.left).getText().startsWith(over + "[") || !!ts.forEachChild(n, touches)
      if (touches(s.statement)) cannot("a loop over an object that it changes")
      return simple(() => {
        const n = unboxed(s.expression), xs = n.t === "Any" ? any("keys_in", "Vec<str>", n) : isDict(n.t) ? itemsOf(n, "keys") : cannot("for .. in")
        const x = declare(name, "str"), outer = pre
        pre = undefined
        loops.push({ next: [] })
        const does = body(s.statement)
        loops.pop()
        pre = outer
        return [node("for", "", "", [xs, node("name", x.name, x.type), node("skip"), does])]
      })
    }
    if (ts.isForOfStatement(s)) {
      if (s.awaitModifier || !ts.isVariableDeclarationList(s.initializer)) cannot("such a for loop")
      const name = s.initializer.declarations[0].name
      let over = strip(s.expression), pair = false
      if (ts.isArrayBindingPattern(name)) {
        const keyed = entriesOf(over)
        if (keyed) return entryLoop(keyed, name, s.statement)
        const each = ts.isCallExpression(over) ? "" : kindAt(over) || variables.get(symbolOf(over))?.type || ""
        if (isVec(each) && isTuple(inner(each)) && partsOf(inner(each)).every(t => SIMPLE.includes(t) || t === "Any")) return tupleLoop(over, name, s.statement)
        // for (const [i, x] of xs.entries())
        if (!ts.isCallExpression(over) || !ts.isPropertyAccessExpression(over.expression) || over.expression.name.text !== "entries" || name.elements.length !== 2) cannot("a destructuring loop")
        over = over.expression.expression
        pair = true
      } else if (!ts.isIdentifier(name)) cannot("a destructuring loop")
      return simple(() => {
        let xs = receiver(over)
        if (isString(xs.t) && !pair) xs = node("call", "chars", "Vec<str>", [fit(xs, "str")])
        if (isSet(xs.t) && !pair) xs = itemsOf(xs)
        if (xs.t === "Any" && !pair) xs = any("listed", "Vec<Any>", xs)
        if (!isVec(xs.t)) cannot(`a loop over ${xs.t || "an object"}`)
        const ids = pair ? name.elements.map(x => (ts.isOmittedExpression(x) ? undefined : ts.isIdentifier(x.name) && !x.initializer ? x.name : cannot("a destructuring loop"))) : [undefined, name]
        const at = ids[0] ? declare(ids[0], "f64") : undefined, x = ids[1] ? declare(ids[1], inner(xs.t)) : undefined
        const outer = pre
        pre = undefined
        loops.push({ next: [] })
        const does = body(s.statement)
        loops.pop()
        pre = outer
        return [node("for", "", "", [xs, x ? node("name", x.name, x.type) : node("skip"), at ? node("name", at.name, "f64") : node("skip"), does])]
      })
    }
    if (ts.isSwitchStatement(s)) return choice(s)
    if (ts.isBreakStatement(s)) return s.label ? cannot("a label") : loops.at(-1)?.choice ? cannot("a break in the middle of a case") : [node("break")]
    if (ts.isContinueStatement(s)) {
      if (s.label) cannot("a label")
      const around = loops.findLast(x => !x.choice)
      return [...around.next, node("continue")]
    }
    if (ts.isExpressionStatement(s)) return effects(s.expression)
    if (ts.isFunctionDeclaration(s)) return s.name ? innerFunction(checker.getSymbolAtLocation(s.name)) : []
    if (ts.isTryStatement(s)) cannot("try")
    cannot(ts.SyntaxKind[s.kind])
  }
  /** An expression for what it does. */
  const effects = e => {
    e = strip(e)
    if (ts.isStringLiteral(e)) return [] // "use strict"
    if (ts.isBinaryExpression(e) && e.operatorToken.kind === K.CommaToken) return [...effects(e.left), ...effects(e.right)]
    if (ts.isBinaryExpression(e) && e.operatorToken.kind >= K.FirstAssignment && e.operatorToken.kind <= K.LastAssignment) return simple(() => assignment(e))
    if (isStep(e)) return simple(() => step(e))
    if (ts.isCallExpression(e) && ts.isPropertyAccessExpression(strip(e.expression)) && p.methodOf(p, strip(e.expression))) return simple(() => [node("run", "", "", [methodCall(e, true)])])
    if (ts.isCallExpression(e) && ts.isPropertyAccessExpression(e.expression)) {
      const name = e.expression.name.text
      if (/^Object\.setPrototypeOf$/.test(e.expression.getText()) && e.arguments.length === 2 && (e.arguments[1].getText() === "Object.prototype" || NOTHING(strip(e.arguments[1])) === "null") && isDict(ex(e.arguments[0]).t)) return []
      // An ordinary property, but also under the name __proto__, which an assignment takes for something else.
      if (e.expression.getText() === "Object.defineProperty" && e.arguments.length === 3 && ts.isObjectLiteralExpression(strip(e.arguments[2]))) return simple(() => {
        const to = receiver(e.arguments[0]), all = new Map(strip(e.arguments[2]).properties.map(x => [x.name?.getText(), ts.isShorthandPropertyAssignment(x) ? x.name : x.initializer]))
        if (!isDict(to.t) || to.k !== "name" || all.size !== 4 || !all.get("value") || !["configurable", "enumerable", "writable"].every(x => all.get(x)?.kind === K.TrueKeyword)) cannot("Object.defineProperty")
        return [node("do", "dict.define", "", [to, propertyName(e.arguments[1]), fit(sure(ts.isShorthandPropertyAssignment(all.get("value").parent) ? shorthand(all.get("value")) : ex(all.get("value"))), pair(to.t)[1])])]
      })
      // out[test ? 0 : 1].push(x), where `out` is a tuple of lists.
      const at = strip(e.expression.expression), which = name === "push" && ts.isElementAccessExpression(at) && strip(at.argumentExpression)
      if (which && ts.isConditionalExpression(which) && [which.whenTrue, which.whenFalse].every(x => ts.isNumericLiteral(strip(x))) && ts.isIdentifier(strip(at.expression)) && isTuple(kindAt(at.expression))) return simple(() => {
        const on = ex(at.expression), test = condition(which.condition), [a, b] = [which.whenTrue, which.whenFalse].map(x => {
          const i = strip(x).text, t = partsOf(on.t)[i] ?? cannot("a tuple at a position that varies")
          if (!isVec(t) || on.k !== "name") cannot("a tuple at a position that varies")
          return node("block", "", "", [node("do", "push", "", [node("part", i, t, [on]), ...e.arguments.map(y => (ts.isSpreadElement(y) ? cannot("a tuple at a position that varies") : fit(sure(ex(y)), inner(t))))])])
        })
        return [node("if", "", "", [test, a, b])]
      })
      if (name === "push" && ts.isElementAccessExpression(at) && ts.isNumericLiteral(strip(at.argumentExpression)) && ts.isIdentifier(strip(at.expression)) && isTuple(kindAt(at.expression))) return simple(() => {
        const on = ex(at.expression), i = strip(at.argumentExpression).text, t = partsOf(on.t)[i] ?? ""
        if (!isVec(t) || on.k !== "name" || e.arguments.some(ts.isSpreadElement)) cannot("such a change to a tuple")
        return [node("do", "push", "", [node("part", i, t, [on]), ...e.arguments.map(y => fit(sure(ex(y)), inner(t)))])]
      })
      if (name === "push" && ts.isElementAccessExpression(at) && !ts.isNumericLiteral(strip(at.argumentExpression)) && ts.isIdentifier(strip(at.expression)) && isTuple(kindAt(at.expression)) && kindAt(at.argumentExpression) === "f64") return simple(() => {
        const on = ex(at.expression), parts = partsOf(on.t), i = temporary("place", num(at.argumentExpression))
        if (on.k !== "name" || !parts.every(t => isVec(t) && t === parts[0]) || e.arguments.some(ts.isSpreadElement)) cannot("a tuple at a position that varies")
        const given = e.arguments.map(y => fit(sure(ex(y)), inner(parts[0])))
        return [parts.reduceRight((other, t, k) => node("if", "", "", [node("cmp", "==", "bool", [i, number(k)]), node("block", "", "", [node("do", "push", "", [node("part", String(k), t, [on]), ...given])]), node("block", "", "", [other])]), node("throw", "TypeError"))]
      })
      if (e.expression.getText() === "Object.assign" && e.arguments.length > 1 && !e.arguments.some(ts.isSpreadElement)) return simple(() => {
        const to = receiver(e.arguments[0])
        if (to.t !== ANYTHING || to.k !== "name") cannot("Object.assign")
        return e.arguments.slice(1).map(x => node("do", "dict.merge", "", [to, any("spread", ANYTHING, fit(sure(maybe(x)), "Any"))]))
      })
      const on = kindAt(e.expression.expression) || (ts.isIdentifier(strip(e.expression.expression)) && variables.get(symbolOf(strip(e.expression.expression)))?.type) || ""
      if (isSet(on) || isMap(on)) return simple(() => keyedChange(receiver(e.expression.expression), name, [...e.arguments]))
      if (isVec(on) || !on) {
        if (name === "forEach" && e.arguments.length === 1) return simple(() => {
          const it = receiver(e.expression.expression)
          const fn = strip(e.arguments[0]), inside = ts.isIdentifier(fn) && inner_functions.get(symbolOf(fn))
          if (inside && describeInner(inside).params.length === 1) {
            const x = node("name", `item_${++temporaries}_`, inner(it.t))
            if (inside.changes.size) cannot("such a forEach()")
            return [node("for", "", "", [it, x, node("skip"), node("block", "", "", [node("run", "", "", [node("inner", inside.name, inside.t, [fit(x, inside.params[0].t)])])])])]
          }
          if (!ts.isArrowFunction(fn) || returns(fn.body)) cannot("such a forEach()")
          const names = fn.parameters.map((x, i) => (ts.isIdentifier(x.name) && i < 2 ? declare(x.name, i ? "f64" : inner(it.t)) : cannot("a callback with such parameters")))
          const outer = [pre, loops]
          pre = undefined
          loops = []
          const does = ts.isBlock(fn.body) ? body(fn.body) : node("block", "", "", effects(fn.body))
          ;[pre, loops] = outer
          return [node("for", "", "", [it, ...[0, 1].map(i => (names[i] ? node("name", names[i].name, names[i].type) : node("skip"))), does])]
        })
        return simple(() => {
          const it = receiver(e.expression.expression)
          if (!keyedPlace(e)) rooted(it)
          return change(it, name, [...e.arguments], e)
        })
      }
    }
    if (ts.isCallExpression(e) && ts.isIdentifier(strip(e.expression)) && !variables.has(symbolOf(strip(e.expression)))) {
      const target = ownFunction(strip(e.expression)), args = [...e.arguments]
      if (target && !args.some(ts.isSpreadElement)) return simple(() => [node("run", "", "", [own(target, args.map(x => (nullable(x) ? maybe(x) : ex(x))), true)])])
    }
    if (ts.isCallExpression(e) && ts.isIdentifier(strip(e.expression)) && inner_functions.has(symbolOf(strip(e.expression)))) return simple(() => [node("run", "", "", [ex(e)])])
    if (ts.isDeleteExpression(e) && ts.isElementAccessExpression(strip(e.expression))) {
      const at = strip(e.expression), on = receiver(at.expression)
      if (on.t === "Vec<f64>") return simple(() => { rooted(on); return [node("do", "drop", "", [on, num(at.argumentExpression)])] })
      if (isDict(on.t)) return simple(() => keyedChange(on, "delete", [at.argumentExpression]))
    }
    if (ts.isDeleteExpression(e) && ts.isPropertyAccessExpression(strip(e.expression))) {
      const at = strip(e.expression), on = receiver(at.expression)
      if (isDict(on.t) && on.k === "name") return [node("do", "dict.delete", "", [on, node("str", at.name.text, "str")])]
    }
    cannot("an expression whose value isn't used")
  }
  const choice = s => {
    const [before, on] = whole(() => ex(s.expression))
    if (!["f64", "str", "text", "bool"].includes(on.t)) cannot(`a switch on ${on.t || on.k}`)
    const tag = node("name", `chosen_${++temporaries}_`, on.t)
    const groups = []
    let tests = [], other = false
    s.caseBlock.clauses.forEach((c, i) => {
      if (ts.isDefaultClause(c)) other = true
      else tests.push(c.expression)
      const last = i === s.caseBlock.clauses.length - 1
      if (!c.statements.length && !last) return
      let list = [...c.statements]
      if (list.length === 1 && ts.isBlock(list[0])) list = [...list[0].statements]
      const end = list.at(-1)
      const leaves = x => x && (ts.isReturnStatement(x) || ts.isThrowStatement(x) || ts.isContinueStatement(x) || (ts.isIfStatement(x) && x.elseStatement && leaves(tail(x.thenStatement)) && leaves(tail(x.elseStatement))))
      const tail = x => (ts.isBlock(x) ? x.statements.at(-1) : x)
      if (end && ts.isBreakStatement(end) && !end.label) list.pop()
      else if (!last && !leaves(end)) cannot("a case that falls through")
      loops.push({ choice: true, next: [] })
      const does = node("block", "", "", list.flatMap(x => statement(x)))
      loops.pop()
      groups.push({ tests, other, does })
      tests = []
      other = false
    })
    let out = groups.find(g => g.other)?.does ?? node("block")
    for (const g of groups.filter(g => !g.other).reverse()) {
      const checks = g.tests.map(t => { const n = ex(t); return n.t === on.t || (isString(n.t) && isString(on.t)) ? node("cmp", "==", "bool", [fit(tag, on.t), fit(n, on.t)]) : cannot("a case of another type") })
      out = node("block", "", "", [node("if", "", "", [checks.reduce((a, b) => node("or", "", "bool", [a, b])), g.does, out])])
    }
    return [...before, node("let", tag.v, on.t, [on]), ...(out.a.length ? out.a : [])]
  }

  /** There is no function to start a variable with, so one that holds a function begins where it is set. */
  const functionsWhenSet = n => {
    if (n.k === "block") for (const x of [...n.a]) if (x.k === "let" && !x.a.length && isFunction(x.t)) {
      const at = n.a.findIndex(y => y !== x && times(y, x.v) > 0)
      if (at < 0 || n.a[at].k !== "set" || n.a[at].a[0].k !== "name" || n.a[at].a[0].v !== x.v || times(n.a[at], x.v) !== 1) cannot("a variable for a function without one")
      n.a[at] = node("let", x.v, x.t, [n.a[at].a[1]])
      n.a.splice(n.a.indexOf(x), 1)
    }
    n.a.forEach(functionsWhenSet)
  }
  /** What a function inside changes in objects may not be read in the statement that calls it, except for its arguments. */
  const insideOrder = tree => {
    const defs = new Map(), collect = n => { if (n.k === "def") defs.set(n.v, n); n.a.forEach(collect) }
    collect(tree)
    if (!defs.size) return
    const written = new Set([...defs.values()].flatMap(n => [...touched(n).writes]))
    const calls = n => n.k === "inner" || n.k !== "block" && n.k !== "def" && n.a.some(calls)
    const reads = n => (n.k === "get" && written.has(fieldName(n)) ? 1 : 0) + (n.k === "block" || n.k === "def" || n.k === "inner" && n.a.every(x => !calls(x)) ? 0 : n.a.reduce((sum, x) => sum + reads(x), 0))
    const look = n => {
      if (n.k !== "block" && n.k !== "def" && calls(n) && reads(n)) cannot("an object used in a statement that calls a function inside, which changes it")
      n.a.forEach(x => { if (x.k === "block" || x.k === "def") x.a.forEach(look); else look(x) })
    }
    tree.a.forEach(look)
  }

  // What the function being read gives back, and whether that is one inside.
  let gives = "", within = false
  const signature = p.signatureOf(p, f)
  /** An object that this function changes may only be looked into or handed on: another name for it would be another copy. */
  const oneName = n => {
    const lent = n.k === "own" ? n.a.filter(x => x.k === "lend" && held(x.a[0])).map(x => x.a[0].v) : []
    if (new Set(lent).size < lent.length) cannot(`${lent[0]} handed over twice`)
    if (n.k === "def" && changesHeld(n)) cannot("an object that a function inside changes")
    for (const x of n.a) {
      if (held(x) && !(n.k === "field" || n.k === "lend" || n.k === "own")) cannot(`another name for ${x.v}, which changes`)
      oneName(x)
    }
  }
  const changesHeld = n => {
    const to = n.k === "set" || n.k === "do" || n.k === "take" || n.k === "lend" ? [n.a[0]] : n.k === "sets" ? n.a.slice(0, n.a.length / 2) : []
    return to.some(x => { while (x.k === "at" || x.k === "field") x = x.a[0]; return held(x) }) || n.a.some(changesHeld)
  }
  /** An object type by its name, once all its fields are plain. */
  const objectType = (type, described, allowed) => {
    const end = described?.indexOf("{") ?? -1
    if (end < 0 || /[<(]/.test(described.slice(0, end))) return ""
    const names = p.objects.get(type)?.fields ?? checker.getPropertiesOfType(type).map(s => s.name)
    const all = names.map(x => [x, kind(p, p.fieldType(p, checker.getPropertyOfType(type, x), f.node))])
    if (!all.every(([, t]) => allowed(t))) return ""
    const t = `R:${described.slice(0, end)}`
    fields.set(t, new Map(all))
    return t
  }
  // A function that is handed over: its kind without the names.
  const plainField = t => SIMPLE.includes(isOption(t) ? inner(t) : t)
  const returned = checker.getSignatureFromDeclaration(f.node).getReturnType()
  const mine = p.changesOf(p).get(f)
  if (mine.trouble) cannot(`a change to its argument ${mine.trouble}`)
  const result = (mine.silent || mine.names.length && mine.gives ? "none" : "") || resultKind(p, returned) || objectType(returned, signature.returns?.kind, t => plainField(t) || isVec(t)) || cannot("the type it returns")
  gives = result
  const opened = [] // what { a, b = 1 } takes out of an argument
  const params = f.node.parameters.map((x, i) => {
    const type = checker.getTypeAtLocation(x), t = (p.sortsKeys(p, f, x) ? "Any" : kind(p, type)) || handed(signature.params[i].kind) || i >= p.fieldsOf(f).length && objectType(type, signature.params[i].kind, t => plainField(t) || /^(Option<)?(Vec|Set|Map|Dict)</.test(t))
    if (!t) cannot("a parameter of another type")
    if (x.name.text === "this_self") {
      const v = { name: "this", type: t }
      variables.set(checker.getSymbolAtLocation(x.name), v)
      return { v, t }
    }
    if (ts.isIdentifier(x.name)) {
      const v = declare(x.name, t)
      if (mine.names.includes(x.name.text) && t === "Vec<str>") v.strings = true
      return { v, t }
    }
    if (!ts.isObjectBindingPattern(x.name) || !fields.has(t) && !isObject(t)) cannot("a destructured parameter")
    const v = { name: claim(`arg${i}`), type: t }
    if (v.name !== `arg${i}`) cannot("a destructured parameter")
    opened.push([v, x.name])
    return { v, t }
  })
  const open = ([v, pattern]) => pattern.elements.flatMap(x => {
    if (!ts.isIdentifier(x.name) || x.dotDotDotToken || (x.propertyName && !ts.isIdentifier(x.propertyName))) cannot("a destructured parameter")
    const name = (x.propertyName ?? x.name).text, t = (isObject(v.type) ? fieldOf(v.type, name) : fields.get(v.type).get(name)) || cannot("a destructured parameter")
    let value = node(isObject(v.type) ? "get" : "field", name, t, [node("name", v.name, v.type)])
    const type = checker.getTypeAtLocation(x.name.parent.parent.parent), s = checker.getPropertyOfType(type, name)
    if (x.initializer && [checker.getTypeOfSymbolAtLocation(s, f.node)].flatMap(t => t.types ?? [t]).some(t => t.flags & F.Null)) cannot("a default beside null")
    if (x.initializer) value = isOption(t) ? node("orelse", "", inner(t), [value, fit(apart(() => ex(x.initializer)), inner(t))]) : value
    const to = declare(x.name, value.t)
    return [node("let", to.name, to.type, [fit(value, to.type)])]
  })
  findInner(f.node.body)
  const uninitialised = []
  const look = n => { if (ts.isVariableDeclaration(n) && !n.initializer && !ts.isForOfStatement(n.parent.parent)) uninitialised.push(n); ts.forEachChild(n, look) }
  look(f.node.body)
  // 2454: used before being assigned
  if (uninitialised.length && p.program.getSemanticDiagnostics(f.sf).some(d => d.code === 2454 && d.start >= f.node.pos && d.start < f.node.end)) cannot("a variable used before it is set")
  // A variable's type can grow as its values are seen, so go again until nothing does.
  for (let round = 0; round < 12; round++) {
    changed = false
    temporaries = 0
    aheads.clear()
    loops = []
    pre = undefined
    const start = opened.flatMap(open)
    boxed = undefined
    const out = ts.isBlock(f.node.body) ? block(f.node.body) : giveBack(f.node.body)
    if (gives === "Any" && ts.isBlock(f.node.body) && f.node.flags & ts.NodeFlags.HasImplicitReturn) out.push(node("return", "", "", [any("nothing", "Any")]))
    if (!changed) {
      const writes = (n, name) => (n.k === "set" || n.k === "do" ? n.a.slice(0, 1) : n.k === "sets" ? n.a.slice(0, n.a.length / 2) : n.k === "take" ? n.a : [])
        .some(x => { while (x.k === "at") x = x.a[0]; return x.v === name }) || n.a.some(x => writes(x, name))
      const tree = node("block", "", "", out)
      const starts = params.filter((x, i) => x.v.type !== x.t || (writes(tree, x.v.name) && (!mine.names.includes(x.v.name) || isObject(bare(x.t)) && i >= p.fieldsOf(f).length))).map(x => node("let", x.v.name, x.v.type, [fit(node("name", x.v.name, x.t), x.v.type)]))
      const unclear = n => n.t.includes("?") || n.a.some(unclear)
      if (unclear(tree)) cannot("a value whose type isn't clear")
      // A method's fields, and whether it changes them.
      const own = p.fieldsOf(f).map((_, i) => node("name", params[i].v.name, params[i].t, mine.names.includes(params[i].v.name) && (!isObject(bare(params[i].t)) || mine.moved.has(params[i].v.name)) ? [node("skip")] : []))
      functionsWhenSet(tree)
      const head = own.length ? [node("fields", f.method.apart, "", own)] : []
      if (linked) insideOrder(tree)
      else oneName(tree)
      return node("block", "", result, [...(linked ? [node("heap", "", "", head)] : head), ...counters(node("block", "", "", [...starts, ...start, ...tree.a])).a])
    }
  }
  cannot("a type that keeps growing")
}

/** The fields of objects that a tree changes, and those with arrays that it reads, also through what it calls. */
function touched(tree) {
  const writes = new Set(), arrays = new Set(), name = n => `${n.a[0].t}.${n.v}`
  const visit = n => {
    const to = n.k === "set" || n.k === "do" || n.k === "take" || n.k === "lend" ? [n.a[0]] : n.k === "sets" ? n.a.slice(0, n.a.length / 2) : []
    for (let x of to) { while (x.k === "at") x = x.a[0]; if (x.k === "get") writes.add(name(x)) }
    if (n.k === "get" && /(Vec|Map|Dict|Set)</.test(n.t)) arrays.add(name(n))
    if (n.k === "heap") { n.v.split(" ").filter(Boolean).forEach(x => writes.add(x)); n.a.filter(x => x.k === "reads").forEach(x => x.v.split(" ").filter(Boolean).forEach(y => arrays.add(y))) }
    n.a.forEach(visit)
  }
  visit(tree)
  return { writes, arrays }
}

/** What came of each function, by its key. `only`: of these, where `tools` has what is known of all others. */
const lowered = (p, tools = {}, only) => {
  // The functions that may give back undefined where a number is expected.
  tools.holey ??= new Set()
  // Those that work on lists of objects: which fields they change, and whose arrays they read.
  tools.heap ??= new Map()
  // Those that only read objects, and are written both ways: on an object as it is, and on the lists for others that work there.
  tools.both ??= new Set()
  tools.single ??= new Set()
  // Those that change an object they are given.
  tools.changing = new Set()
  for (const f of p.functions) {
    // One that changes an object can't do that to a copy of it.
    const c = p.changesOf(p).get(f), kinds = p.signatureOf(p, f).params.filter(x => c.names.includes(x.name)).map(x => x.kind ?? "").filter(x => !x.startsWith("js.Value{"))
    // It can when it is the only object there.
    const leads = x => /Box</.test(x) || /[^<("]\{[\w$]+: /.test(x) && !/^[^<("{]+\{[^{]*\}$/.test(x.replace(/(fn\([^)]*\) -> \w+|str)\{[^}]*\}/g, "$1"))
    if (kinds.some(x => /[^<("]\{[\w$]+: /.test(x))) tools.changing.add(f)
    if (kinds.some(leads)) tools.heap.set(`${f.module}.${f.name}`, tools.heap.get(`${f.module}.${f.name}`) ?? { writes: new Set(), arrays: new Set() })
  }
  const attempt = (f, linked) => {
    if (f.failed) return { problem: f.failed }
    try { return { body: lower(p, f, tools, linked), problem: "" } } catch (error) {
      if (error instanceof Cannot) return { problem: error.message }
      return { problem: process.env.PAINT2BLOOD_DEBUG ? String(error.stack) : `the adapter failed on it: ${error?.name ?? "Error"}: ${String(error?.message ?? error).split("\n")[0]}` }
    }
  }
  const state = () => tools.holey.size + tools.both.size * 1e6 + JSON.stringify([...tools.heap].map(([key, x]) => [key, [...x.writes].sort(), [...x.arrays].sort()]))
  let lines, known
  do {
    known = state()
    lines = (only ?? p.functions).map(f => {
      const key = `${f.module}.${f.name}`
      const direct = tools.both.has(key) ? attempt(f, false) : undefined
      let made = direct || tools.heap.has(key) ? { problem: "objects" } : attempt(f, false)
      if (made.problem && p.objects.size) {
        const again = attempt(f, true)
        if (again.body) {
          tools.heap.set(key, touched(again.body))
          made = again
          // Then others can't have it change a copy of theirs either.
          if (direct?.problem && tools.changing.has(f)) tools.both.delete(key)
        }
        else if (direct?.body) { made = direct; tools.both.delete(key); tools.single.add(key); tools.heap.delete(key) }
        else if (tools.changing.has(f) || /object|propert|new |missing|parameter|type it returns/.test(made.problem) || made.problem === "objects") made = again
      }
      if (direct?.body && made.body && made !== direct) made.body.a[0].a.push(node("direct", "", direct.body.t, direct.body.a))
      const clean = n => ({ k: n.k, v: n.v, t: n.t, a: n.a.map(clean) })
      return [key, { problem: made.problem, body: made.problem ? node("block") : clean(made.body) }]
    })
  } while (state() !== known)
  return new Map(lines)
}

/** `whole` loads the project again, with the changes that it is given. */
exports.trees = (first, whole) => {
  const tools = {}, done = lowered(first, tools), keyOf = f => `${f.module}.${f.name}`
  let p = first, now = done
  // Those with a call that doesn't fit get copies of what they call, and these copies again.
  const leads = (key, seen = new Set()) => {
    if (seen.has(key)) return seen
    seen.add(key)
    const look = n => { if (n.k === "own" && p.born.has(n.v)) leads(n.v, seen); n.a.forEach(look) }
    look(now.get(key).body)
    return seen
  }
  const whyNot = key => { for (const x of leads(key)) if (now.get(x).problem) return now.get(x).problem; return "" }
  const left = first.functions.filter(f => done.get(keyOf(f)).problem && !f.method).map(keyOf)
  for (let round = 0; left.length && round < 8; round++) {
    const open = left.filter(whyNot), wanted = new Set(open.flatMap(key => [...leads(key)].filter(x => now.get(x).problem)))
    let next
    try {
      next = copies({ ...p, shared: p.shared }, p.functions.filter(f => wanted.has(keyOf(f))), round === 0)
      if (next) next = whole({ ...p, ...next })
    } catch { break } // then they stay as they were
    if (!next) { if (round === 0) continue; break }
    p = next
    now = lowered(p, tools, p.functions.filter(f => left.includes(keyOf(f)) || p.born.has(keyOf(f))))
  }
  const names = new Map(p.functions.map(f => [keyOf(f), f]))
  for (const key of left) if (now !== done && !whyNot(key)) {
    const all = [...leads(key)].slice(1).map(x => {
      const f = names.get(x), s = p.signatureOf(p, f), c = p.changesOf(p).get(f), { body } = now.get(x)
      return node("copy", f.name, body.t, [body, ...s.params.map(x => node("param", x.name, x.kind, c.names.includes(x.name) ? [node("skip")] : []))])
    })
    if (all.some(n => n.a[0].a[0]?.k === "heap" || n.a.slice(1).some(x => !x.t))) continue
    const { body } = now.get(key)
    done.set(key, { problem: "", body: { ...body, a: [...body.a, ...all] } })
  }
  process.stdout.write([...done].map(([key, x]) => JSON.stringify({ key, ...x }) + "\n").join(""))
}
