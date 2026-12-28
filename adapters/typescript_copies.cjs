// Copies of functions for one caller: with the types it calls them with, and with the function it hands over written in, which then can use what
// is around it. Blood's functions are for one type, and what it hands over can't hold on to anything. Only the text that the compiler sees is changed:
// a copy is one more function at the end of the caller's file.
"use strict"
const path = require("path")

/** How deep a copy may lead to another. */
const DEEP = 6

/**
 * The changed text of files, by path, for the calls in `wanted` functions. `first`: only show the compiler which types go in and out of the generic
 * functions that they call, so that the next round knows the types of everything.
 */
function copies(p, wanted, first) {
  const { ts, checker } = p, K = ts.SyntaxKind, F = ts.TypeFlags, printer = ts.createPrinter({ removeComments: true })
  const edits = new Map(), tails = new Map(), born = new Map(p.born), names = new Set(p.functions.map(f => f.name))
  const at = sf => path.resolve(sf.fileName)
  const edit = (sf, from, to, by) => { if (!edits.has(at(sf))) edits.set(at(sf), []); edits.get(at(sf)).push([from, to, by]) }
  const tail = (sf, text) => { if (!tails.has(at(sf))) tails.set(at(sf), new Set()); tails.get(at(sf)).add(text) }
  const strip = e => (ts.isParenthesizedExpression(e) || ts.isAsExpression(e) || ts.isNonNullExpression(e) || ts.isSatisfiesExpression(e) ? strip(e.expression) : e)
  const flat = (n, sf) => printer.printNode(ts.EmitHint.Unspecified, n, sf).replace(/\s*\n\s*/g, " ")
  const each = (n, look) => { if (look(n) !== false) ts.forEachChild(n, c => { each(c, look) }) }
  const isFunction = e => ts.isArrowFunction(e) || ts.isFunctionExpression(e)
  const symbolOf = id => { const s = ts.isShorthandPropertyAssignment(id.parent) ? checker.getShorthandAssignmentValueSymbol(id.parent) : checker.getSymbolAtLocation(id); return s && s.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(s) : s }
  const ownFunction = e => {
    const d = ts.isIdentifier(e) && symbolOf(e) && p.declarationOf(symbolOf(e))
    return d ? p.functions.find(g => g.whole === d || g.node === d || ts.isVariableDeclaration(d) && g.node === d.initializer) : undefined
  }
  /** Not the name of a property or the like. */
  const isUse = n => ts.isIdentifier(n) && !(ts.isPropertyAccessExpression(n.parent) && n.parent.name === n) && !(ts.isPropertyAssignment(n.parent) && n.parent.name === n) && !(ts.isBindingElement(n.parent) && n.parent.propertyName === n) &&
    !(ts.isMethodDeclaration(n.parent) && n.parent.name === n) && !ts.isPropertySignature(n.parent) && !ts.isNamedTupleMember(n.parent)
  class No extends Error {}
  const no = () => { throw new No() }

  /** A type as text, when it needs no names. */
  const spelled = type => {
    const text = checker.typeToString(checker.getBaseTypeOfLiteralType(checker.getWidenedType(type)), undefined, ts.TypeFormatFlags.NoTruncation | ts.TypeFormatFlags.UseAliasDefinedOutsideCurrentScope)
    const bare = text.replace(/\b\w+\??: /g, "").replace(/=>|\b(number|string|boolean|unknown|any|undefined|null|readonly|void|Record|Map|Set|ArrayLike|symbol|bigint|object)\b/g, "")
    return /^[\s()[\]|,<>]*$/.test(bare) ? text : no()
  }
  /** What the types of a function stand for, from the types of its arguments. */
  const unify = (n, type, types) => {
    if (!n || !type || type.flags & F.Any && !(ts.isTypeReferenceNode(n) && types.has(n.typeName.text))) return
    if (ts.isParenthesizedTypeNode(n) || ts.isTypeOperatorNode(n) && n.operator === K.ReadonlyKeyword) return unify(n.type, type, types)
    if (ts.isUnionTypeNode(n)) {
      const rest = n.types.filter(t => !(ts.isLiteralTypeNode(t) && t.literal.kind === K.NullKeyword) && t.kind !== K.UndefinedKeyword)
      if (rest.length === 1) unify(rest[0], checker.getNonNullableType(type), types)
      return
    }
    if (ts.isArrayTypeNode(n)) return unify(n.elementType, checker.getIndexTypeOfType(type, ts.IndexKind.Number), types)
    if (ts.isFunctionTypeNode(n)) { const s = type.getCallSignatures()[0]; return s && unify(n.type, s.getReturnType(), types) }
    if (!ts.isTypeReferenceNode(n) || !ts.isIdentifier(n.typeName)) return
    const name = n.typeName.text
    if (types.has(name)) {
      const text = spelled(type), known = types.get(name)
      if (known && known !== text) no()
      types.set(name, text)
    } else if (/^(Array|ReadonlyArray|ArrayLike|Iterable)$/.test(name) && n.typeArguments) unify(n.typeArguments[0], checker.getIndexTypeOfType(type, ts.IndexKind.Number), types)
    else if (name === "Record" && n.typeArguments?.length === 2) unify(n.typeArguments[1], checker.getIndexTypeOfType(type, ts.IndexKind.String), types)
  }

  /** The names at the top of a file. */
  const tops = new Map()
  const topOf = sf => {
    if (!tops.has(sf)) {
      const out = new Set()
      for (const s of sf.statements) {
        if (ts.isImportDeclaration(s)) { const c = s.importClause; if (c?.name) out.add(c.name.text); const b = c?.namedBindings; if (b) (ts.isNamedImports(b) ? b.elements : [b]).forEach(x => out.add(x.name.text)) }
        else if (ts.isVariableStatement(s)) s.declarationList.declarations.forEach(d => ts.isIdentifier(d.name) && out.add(d.name.text))
        else if (s.name) out.add(s.name.text)
      }
      tops.set(sf, out)
    }
    return tops.get(sf)
  }
  /** The names that something declares itself. */
  const declares = n => {
    const out = new Set()
    each(n, x => { if ((ts.isVariableDeclaration(x) || ts.isParameter(x) || ts.isBindingElement(x) || ts.isFunctionDeclaration(x) && x !== n) && x.name && ts.isIdentifier(x.name)) out.add(x.name.text) })
    return out
  }
  /** A name at the top of `from`, as the file `to` can say it. */
  const brought = (name, from, to) => {
    if (at(from) === at(to)) return name
    const alias = `${name}_from_${p.files.findIndex(x => path.resolve(x) === at(from))}`
    if (!p.shared.has(`${at(from)} ${name}`)) { p.shared.add(`${at(from)} ${name}`); tail(from, `export { ${name} as ${name}_shared };`) }
    if (!p.shared.has(`${at(to)} ${alias}`)) {
      p.shared.add(`${at(to)} ${alias}`)
      const way = path.relative(path.dirname(at(to)), at(from)).split(path.sep).join("/")
      tail(to, `import { ${name}_shared as ${alias} } from ${JSON.stringify(way.startsWith(".") ? way : "./" + way)};`)
    }
    return alias
  }
  const fresh = name => { let out = name; for (let i = 2; names.has(out); i++) out = `${name}_${i}`; names.add(out); return out }

  /** What is called for a function that is handed over: its name, how many arguments it takes, and what else it gets. */
  const given = (e, f, root) => {
    const own = ownFunction(e)
    if (own) return own.split || own.method || own.node.parameters.some(x => x.dotDotDotToken) ? no() : { name: e.text, takes: own.node.parameters.length, more: [] }
    if (ts.isIdentifier(e) && /^(String|Number|Boolean)$/.test(e.text)) return { name: e.text, takes: 1, more: [] }
    if (!isFunction(e) || e.modifiers?.length || e.asteriskToken || e.parameters.some(x => x.dotDotDotToken || !ts.isIdentifier(x.name) || x.initializer)) no()
    const more = new Map(), inside = n => n.pos >= e.pos && n.end <= e.end
    each(e.body, n => {
      if (n.kind === K.ThisKeyword) no()
      if (ts.isTypeNode(n)) return false
      if (!isUse(n)) return
      const s = symbolOf(n), d = s?.valueDeclaration
      if (n.text === "arguments") no()
      if (!d || inside(d) || !(d.pos >= f.node.pos && d.end <= f.node.end)) return
      if (ts.isFunctionDeclaration(d) || ts.isVariableDeclaration(d) && d.initializer && isFunction(strip(d.initializer))) no()
      const up = n.parent
      if (ts.isBinaryExpression(up) && up.left === n && up.operatorToken.kind >= K.FirstAssignment && up.operatorToken.kind <= K.LastAssignment || (ts.isPrefixUnaryExpression(up) || ts.isPostfixUnaryExpression(up)) && [K.PlusPlusToken, K.MinusMinusToken].includes(up.operator)) no()
      if (!more.has(n.text)) more.set(n.text, spelled(checker.getTypeAtLocation(n)))
    })
    const name = fresh(`${root}_does`), takes = e.parameters.map(x => `${x.name.text}: ${x.type ? flat(x.type, f.sf) : spelled(checker.getTypeAtLocation(x))}`)
    const does = ts.isBlock(e.body) ? e.body.getText(f.sf) : `{ return ${e.body.getText(f.sf)} }`
    tail(f.sf, `function ${name}(${[...takes, ...[...more].map(([x, t]) => `${x}: ${t}`)].join(", ")}) ${does}`)
    return { name, takes: e.parameters.length, more: [...more].map(([x, t]) => ({ name: x, t })), types: e.parameters.map(x => (x.type ? flat(x.type, f.sf) : spelled(checker.getTypeAtLocation(x)))) }
  }

  /** Call a copy instead. `item`: the type of what is in the array, for a function that one of its methods is handed by name. */
  const change = (call, g, f, item) => {
    const sf = p.generic.get(at(g.sf)), node = sf?.statements.flatMap(s => p.declaredIn(ts, s)).find(([x]) => x === g.name)?.[1]
    if (!node || !ts.isBlock(node.body) || node.asteriskToken || !item && call.arguments.some(ts.isSpreadElement) || node.parameters.some(x => x.dotDotDotToken || !ts.isIdentifier(x.name))) return
    const self = born.get(`${f.module}.${f.name}`), before = self?.from ?? []
    if (before.includes(`${g.module}.${g.name}`) || before.length >= DEEP || g === f) return
    const root = self?.root ?? f.name, types = new Map((node.typeParameters ?? []).map(t => [t.name.text, ""])), chosen = p.chosen.get(`${at(g.sf)} ${g.name}`)
    const over = new Map(), kept = [], takes = []
    if (item) {
      if (node.parameters.length !== 1) no()
      unify(node.parameters[0].type, item, types)
      takes.push([node.parameters[0], ""])
    } else node.parameters.forEach((x, i) => {
      const a = call.arguments[i] && strip(call.arguments[i]), type = a && checker.getTypeAtLocation(a)
      const calls = type?.getCallSignatures().length
      unify(x.type, type, types)
      if (a && calls && (isFunction(a) || ownFunction(a) || ts.isIdentifier(a) && /^(String|Number|Boolean)$/.test(a.text))) return void over.set(x.name.text, a)
      if (a) kept.push([i, call.arguments[i].getText(f.sf)])
      takes.push([x, calls ? spelled(type) : ""])
    })
    for (const t of node.typeParameters ?? []) if (!types.get(t.name.text)) types.set(t.name.text, chosen?.get(t.name.text) ?? "number")
    // Nothing would be different.
    const same = [...types].every(([name, t]) => chosen?.get(name) === t)
    if (same && !over.size && !takes.some(([, t]) => t)) return
    for (const [name, a] of over) over.set(name, given(a, f, root))
    const own = declares(node), top = topOf(sf), here = topOf(f.sf)
    let inner = []
    if ([...top].some(x => own.has(x))) no()
    each(node.body, x => { if (ts.isVariableDeclaration(x) || ts.isParameter(x) || ts.isBindingElement(x)) if (over.has(x.name.getText(sf))) no() })
    const put = (n, by) => { inner.push([n.getStart(sf), n.end, by]) }
    const extra = [...over].flatMap(([name, g]) => g.more.map(x => ({ ...x, as: `${x.name}_for_${name}` })).map(x => (own.has(x.as) ? no() : x)))
    const added = name => { const g = over.get(name); return g.more.map(x => `${x.name}_for_${name}`) }
    const isTypeof = n => ts.isTypeOfExpression(n) && ts.isIdentifier(strip(n.expression)) && over.has(strip(n.expression).text)
    const visit = n => {
      if (ts.isTypeReferenceNode(n) && ts.isIdentifier(n.typeName)) {
        if (types.has(n.typeName.text) && !n.typeArguments) return put(n, `(${types.get(n.typeName.text)})`)
      }
      if (ts.isBinaryExpression(n) && isTypeof(n.left) && ts.isStringLiteralLike(n.right)) return put(n, String(/^!/.test(n.operatorToken.getText(sf)) !== (n.right.text === "function")))
      const by = ts.isCallExpression(n) && ts.isIdentifier(strip(n.expression)) && over.get(strip(n.expression).text)
      if (by) {
        const all = [...n.arguments]
        if (all.length < by.takes || all.some(ts.isSpreadElement) || !all.slice(by.takes).every(a => ts.isIdentifier(strip(a)) || ts.isLiteralExpression(strip(a)))) no()
        put(n.expression, by.name)
        const more = added(strip(n.expression).text)
        // What it doesn't take goes, and what it uses from outside comes.
        if (all.length > by.takes) inner.push([by.takes ? all[by.takes - 1].end : all[0].getStart(sf), all.at(-1).end, ""])
        if (more.length) inner.push([n.end - 1, n.end - 1, `${by.takes ? ", " : ""}${more.join(", ")}`])
        return all.slice(0, by.takes).forEach(visit)
      }
      if (ts.isIdentifier(n) && isUse(n)) {
        const g = over.get(n.text)
        if (g) {
          let up = n
          while (strip(up.parent) !== up.parent && !ts.isCallExpression(up.parent)) up = up.parent
          if (ts.isCallExpression(up.parent) && up.parent.arguments.includes(up)) {
            const takes = Array.from({ length: g.takes }, (_, i) => `given_${i + 1}`)
            return put(n, g.more.length ? `((${takes.map((x, i) => `${x}: ${g.types[i]}`).join(", ")}) => ${g.name}(${[...takes, ...added(n.text)].join(", ")}))` : g.name)
          }
          if (ts.isIfStatement(up.parent) || ts.isConditionalExpression(up.parent) && up.parent.condition === up) return put(up, "true")
          no()
        }
        if (own.has(n.text)) return
        if (top.has(n.text)) { if (at(sf) !== at(f.sf)) put(n, ts.isShorthandPropertyAssignment(n.parent) ? `${n.text}: ${brought(n.text, sf, f.sf)}` : brought(n.text, sf, f.sf)); return }
        if (here.has(n.text) && at(sf) !== at(f.sf)) no()
      }
      ts.forEachChild(n, visit)
    }
    /** A part of the function, as the copy has it. */
    const part = n => { inner = []; visit(n); return changed(n, inner, sf) }
    const params = takes.map(([x, t]) => `${x.name.text}${x.questionToken ? "?" : ""}${t || x.type ? `: ${t || part(x.type)}` : ""}${x.initializer ? ` = ${part(x.initializer)}` : ""}`)
    const back = node.type ? `: ${part(node.type)}` : ""
    const name = fresh(`${root}_${g.name}`)
    tail(f.sf, `function ${name}(${[...params, ...extra.map(x => `${x.as}: ${x.t}`)].join(", ")})${back} ${part(node.body)}`)
    born.set(`${f.module}.${name}`, { root, from: [...before, `${g.module}.${g.name}`] })
    for (const g of over.values()) if (g.types) born.set(`${f.module}.${g.name}`, { root, from: [...before, `${g.module}.${g.name}`] })
    edit(f.sf, call.getStart(f.sf), call.end, item ? name : `${name}(${[...kept.map(x => x[1]), ...[...over.values()].flatMap(g => g.more.map(x => x.name))].join(", ")})`)
    return true
  }
  /** The text of a node after some edits inside it. */
  const changed = (n, list, sf) => {
    let text = sf.text.slice(n.getStart(sf), n.end)
    const from = n.getStart(sf)
    for (const [a, b, by] of [...list].sort((x, y) => y[0] - x[0] || y[1] - x[1])) text = text.slice(0, a - from) + by + text.slice(b - from)
    return text
  }

  let some = false
  for (const f of wanted) {
    const calls = []
    // One call at a time where one is in another, from the inside out.
    const look = n => {
      const before = calls.length
      if (ts.isCallExpression(n)) {
        n.arguments.forEach(a => { if (!isFunction(strip(a))) look(a) })
        look(n.expression)
        const g = ownFunction(n.expression)
        if (g && !g.method && !g.split && !born.has(`${g.module}.${g.name}`) && calls.length === before) calls.push([n, g])
        const on = ts.isPropertyAccessExpression(n.expression) && /^(map|filter|some|every|find|findIndex|flatMap|forEach)$/.test(n.expression.name.text) && n.expression.expression
        const by = on && n.arguments.length === 1 && ownFunction(strip(n.arguments[0]))
        if (by && !by.method && !by.split && calls.length === before) calls.push([n.arguments[0], by, on])
      } else ts.forEachChild(n, c => { look(c) })
    }
    look(f.node.body)
    for (const [call, g, on] of calls) {
      if (first) {
        // A line that says what goes in and out, for one that has none.
        const sf = p.generic.get(at(g.sf)), node = sf?.statements.flatMap(s => p.declaredIn(ts, s)).find(([x]) => x === g.name)?.[1], key = `${at(g.sf)} ${g.name}`
        if (!node?.typeParameters || !node.type || !ts.isFunctionDeclaration(node) || p.shared.has(key) || g.sf.statements.some(s => ts.isFunctionDeclaration(s) && s.name?.text === g.name && !s.body)) continue
        p.shared.add(key)
        some = true
        const takes = node.parameters.map(x => `${x.dotDotDotToken ? "..." : ""}${ts.isIdentifier(x.name) ? x.name.text : `given_${x.pos}`}${x.questionToken || x.initializer ? "?" : ""}${x.type ? `: ${flat(x.type, sf)}` : ""}`)
        const start = g.whole.getStart(g.sf)
        edit(g.sf, start, start, `${g.whole.modifiers?.map(m => m.getText(g.sf) + " ").join("") ?? ""}function ${g.name}<${node.typeParameters.map(t => flat(t, sf)).join(", ")}>(${takes.join(", ")}): ${flat(node.type, sf)}; `)
        continue
      }
      const kept = [new Map([...tails].map(([k, v]) => [k, new Set(v)])), new Set(p.shared)]
      try { if (change(call, g, f, on && checker.getIndexTypeOfType(checker.getTypeAtLocation(on), ts.IndexKind.Number))) some = true } catch (error) {
        if (!(error instanceof No)) throw error
        p.shared = kept[1]
        tails.clear()
        kept[0].forEach((v, k) => tails.set(k, v))
      }
    }
  }
  if (!some) return
  const texts = new Map(p.texts)
  for (const file of new Set([...edits.keys(), ...tails.keys()])) {
    const sf = p.program.getSourceFile(file)
    let text = sf.text
    for (const [from, to, by] of (edits.get(file) ?? []).sort((a, b) => b[0] - a[0] || b[1] - a[1])) text = text.slice(0, from) + by + text.slice(to)
    texts.set(file, `${text}\n${[...(tails.get(file) ?? [])].join("\n")}`)
  }
  return { texts, born }
}

module.exports = { copies }
