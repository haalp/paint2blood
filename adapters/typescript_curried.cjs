// A function that gives back a function, `add = a => b => a + b`, as one that takes the arguments of both: `add(a, b)`. Only the text
// that the compiler sees is changed. The original is called twice, with its part of the arguments each time.
"use strict"
const path = require("node:path")

/**
 * The file with such functions written as one, and for each how many arguments the first of the two takes, and whether the last of those stands for any number. Lines keep their numbers.
 * One that keeps something between two calls of its result stays as it is. `declared` gives the functions of a statement, `read` a file's source
 * for a path without its ending.
 */
function uncurry(ts, sf, declared, read) {
  const K = ts.SyntaxKind, edits = [], split = new Map()
  const strip = e => { while (ts.isParenthesizedExpression(e) || ts.isAsExpression(e) || ts.isSatisfiesExpression(e)) e = e.expression; return e }
  const isFunction = e => (ts.isArrowFunction(e) || ts.isFunctionExpression(e) || ts.isFunctionDeclaration(e)) && e.body && !e.asteriskToken
    && !e.modifiers?.some(m => m.kind === K.AsyncKeyword)
  const names = (n, out = new Set()) => { if (ts.isIdentifier(n)) out.add(n.text); ts.forEachChild(n, x => { names(x, out) }); return out }
  const bound = (n, out = new Set()) => {
    if ((ts.isVariableDeclaration(n) || ts.isParameter(n) || ts.isBindingElement(n) || ts.isFunctionDeclaration(n) || ts.isFunctionExpression(n)) && n.name) names(n.name, out)
    ts.forEachChild(n, x => { bound(x, out) })
    return out
  }

  /** What a function of the project gives back, when that is all it does: [the function, the value]. */
  const only = name => {
    const from = sf.statements.find(s => ts.isImportDeclaration(s) && s.importClause?.namedBindings && ts.isNamedImports(s.importClause.namedBindings)
      && s.importClause.namedBindings.elements.some(e => e.name.text === name))
    let file = sf, called = name
    if (from) {
      if (!from.moduleSpecifier.text.startsWith(".")) return []
      file = read(path.resolve(path.dirname(sf.fileName), from.moduleSpecifier.text.replace(/\.[cm]?[jt]sx?$/, "")))
      const e = from.importClause.namedBindings.elements.find(e => e.name.text === name)
      called = (e.propertyName ?? e.name).text
    }
    const f = file && file.statements.flatMap(s => declared(ts, s)).find(([n]) => n === called)?.[1]
    const all = f && ts.isBlock(f.body) ? f.body.statements : [], e = f && (all.length === 1 && ts.isReturnStatement(all[0]) ? all[0].expression : f.body)
    return e && !ts.isBlock(e) ? [f, strip(e)] : []
  }
  /** Whether it gives back its first argument, with more properties on it. */
  const givesFirst = name => {
    const [f, e] = only(name)
    return !!e && ts.isCallExpression(e) && e.expression.getText() === "Object.assign" && ts.isIdentifier(e.arguments[0]) && e.arguments[0].text === f.parameters[0]?.name.getText()
  }
  const makesFunction = name => { const e = only(name)[1]; return !!e && (ts.isArrowFunction(e) || ts.isFunctionExpression(e)) }

  /** The function that is given back, and what stands before it: the statements it needs. */
  const given = f => {
    if (!ts.isBlock(f.body)) return isFunction(strip(f.body)) && !strip(f.body).typeParameters ? { inner: strip(f.body), before: [], drop: [] } : undefined
    const all = [...f.body.statements], last = all.pop()
    if (!last || !ts.isReturnStatement(last) || !last.expression) return
    let e = strip(last.expression)
    if (ts.isCallExpression(e) && ts.isIdentifier(e.expression) && givesFirst(e.expression.text) && e.arguments.length) e = strip(e.arguments[0])
    let inner = e
    if (ts.isIdentifier(e)) inner = all.find(s => ts.isFunctionDeclaration(s) && s.name?.text === e.text)
    if (!inner || !isFunction(inner) || inner.typeParameters) return
    // What only the rest of the returned value uses isn't needed, when working it out can't fail or change anything.
    const needed = names(inner), before = [], drop = []
    for (const s of all.filter(s => s !== inner).reverse()) {
      if (ts.isFunctionDeclaration(s)) {
        if (needed.has(s.name.text)) return
        drop.push(s)
        continue
      }
      if (!ts.isVariableStatement(s) || !(s.declarationList.flags & ts.NodeFlags.Const) || s.declarationList.declarations.length !== 1) return
      const d = s.declarationList.declarations[0]
      if (!ts.isIdentifier(d.name) || !d.initializer) return
      if (needed.has(d.name.text)) {
        if (s.pos > inner.pos || !steady(d, inner)) return
        names(d.initializer, needed)
        before.push(s)
      } else {
        if (!harmless(strip(d.initializer))) return
        drop.push(s)
      }
    }
    return { inner, before, drop, last }
  }
  const harmless = e => ts.isArrowFunction(e) || ts.isFunctionExpression(e) || ts.isIdentifier(e) || ts.isLiteralExpression(e)
    || ts.isCallExpression(e) && ts.isIdentifier(e.expression) && makesFunction(e.expression.text) && e.arguments.every(x => harmless(strip(x)))
    || ts.isConditionalExpression(e) && [e.condition, e.whenTrue, e.whenFalse].every(x => harmless(strip(x)))
    || ts.isCallExpression(e) && /^(Math\.\w+|Number\.is\w+)$/.test(e.expression.getText()) && e.arguments.every(x => harmless(strip(x)))
    || ts.isNewExpression(e) && e.expression.getText() === "Set" && (e.arguments ?? []).every(x => ts.isIdentifier(strip(x)))
  const plain = e => ts.isBinaryExpression(e) || ts.isLiteralExpression(e) || ts.isTemplateExpression(e) || ts.isPrefixUnaryExpression(e)
    || ts.isCallExpression(e) && /^(Math\.\w+|String|Number|Boolean)$/.test(e.expression.getText()) || ts.isPropertyAccessExpression(e) && e.name.text === "length"
  /** Whether a constant is the same each time that the function given back is called. */
  const steady = (d, inner) => plain(strip(d.initializer)) || untouched(inner, d.name.text, true)
  const CHANGE = /^(add|push|pop|shift|unshift|splice|sort|reverse|fill|copyWithin|set|delete|clear)$/
  /** Whether nothing in `f` writes to `name` or what it holds; with `alone`, nor hands it to something else that could. */
  const untouched = (f, name, alone = false) => {
    let fine = true
    const visit = n => {
      if (ts.isIdentifier(n) && n.text === name && !(ts.isPropertyAccessExpression(n.parent) && n.parent.name === n)) {
        let e = n, up = n.parent, deep = false
        while (ts.isPropertyAccessExpression(up) || ts.isElementAccessExpression(up) && up.expression === e || ts.isParenthesizedExpression(up) || ts.isNonNullExpression(up)) {
          if (ts.isPropertyAccessExpression(up) && CHANGE.test(up.name.text)) fine = false
          deep = true; e = up; up = up.parent
        }
        if (ts.isBinaryExpression(up) && up.left === e && up.operatorToken.kind >= K.FirstAssignment && up.operatorToken.kind <= K.LastAssignment) fine = false
        if ((ts.isPrefixUnaryExpression(up) || ts.isPostfixUnaryExpression(up)) && [K.PlusPlusToken, K.MinusMinusToken].includes(up.operator)) fine = false
        if (ts.isDeleteExpression(up) || ts.isArrayLiteralExpression(up) && ts.isBinaryExpression(up.parent) && up.parent.left === up) fine = false
        if (alone && !deep && !ts.isSpreadElement(up)) fine = false
      }
      ts.forEachChild(n, visit)
    }
    visit(f)
    return fine
  }

  for (const [name, f] of sf.statements.flatMap(s => declared(ts, s))) {
    if (!isFunction(f)) continue
    const found = given(f)
    if (!found) continue
    const { inner, before, drop, last } = found, words = names(inner)
    const outside = new Set([...f.parameters.flatMap(x => [...names(x.name)]), ...before.flatMap(s => [...names(s.declarationList.declarations[0].name)])])
    if ([...bound(inner)].some(x => outside.has(x)) || words.has("arguments") || inner.name && [...inner.parameters, inner.body].some(x => names(x).has(inner.name.text))) continue
    if (f.parameters.some(x => [...names(x.name)].some(n => !untouched(inner, n)))) continue
    const typed = f.type && ts.isParenthesizedTypeNode(f.type) ? f.type.type : f.type
    const written = f.type?.getText(sf), signed = typed && ts.isFunctionTypeNode(typed) ? typed : undefined
    // A type for what only the type of the whole says.
    const params = inner.parameters.map((x, i) => {
      if (x.type || x.initializer) return x.getText(sf)
      const type = signed ? signed.parameters[i]?.type?.getText(sf) : written && `Parameters<${written}>[${i}]`
      return type && !x.dotDotDotToken ? `${x.getText(sf)}: ${type}` : undefined
    })
    const back = inner.type?.getText(sf) ?? (signed ? signed.type.getText(sf) : written && `ReturnType<${written}>`)
    // `(...xs): T => ...` would read on into what a function type gives.
    if (ts.isArrowFunction(f) && back?.includes("=>")) continue
    if (params.includes(undefined) || [...params, back ?? ""].some(x => /\/\/|\/\*/.test(x))) continue
    const flat = text => text.replace(/\s*\n\s*/g, " ")
    const cut = (from, to, by = "") => edits.push([from, to, sf.text.slice(from, to).replace(/[^\n]/g, "") + by])
    if (f.parameters.length) edits.push([f.parameters.end, f.parameters.end, `${f.parameters.hasTrailingComma || !params.length ? "" : ", "}${flat(params.join(", "))}`])
    else edits.push([f.parameters.pos, f.parameters.pos, flat(params.join(", "))])
    if (f.type) cut(f.type.getStart(sf), f.type.end, ts.isArrowFunction(f) ? flat(back) : `(${flat(back)})`)
    else if (back) {
      const at = (ts.isArrowFunction(f) ? f.equalsGreaterThanToken : f.body).getStart(sf)
      edits.push([at, at, ts.isArrowFunction(f) ? `: ${flat(back)} ` : `: (${flat(back)}) `])
    }
    drop.forEach(s => cut(s.getStart(sf), s.end))
    const whole = ts.isBlock(f.body) ? (ts.isFunctionDeclaration(inner) ? inner : last) : f.body, start = whole.getStart(sf), body = inner.body
    if (ts.isBlock(body)) {
      const [open, close] = ts.isBlock(f.body) ? [body.getStart(sf) + 1, body.end - 1] : [body.getStart(sf), body.end]
      cut(start, open)
      cut(close, whole.end)
    } else {
      cut(start, body.getStart(sf), ts.isBlock(f.body) ? "return " : "")
      cut(body.end, whole.end)
    }
    if (ts.isBlock(f.body) && whole !== last) cut(last.getStart(sf), last.end)
    const rest = f.parameters.at(-1)?.dotDotDotToken // an array in the port
    if (rest) edits.push([rest.pos, rest.end, sf.text.slice(rest.pos, rest.getStart(sf))])
    split.set(name, { at: f.parameters.length, rest: !!rest })
  }
  let text = sf.text
  for (const [from, to, by] of edits.sort((a, b) => b[0] - a[0] || b[1] - a[1])) text = text.slice(0, from) + by + text.slice(to)
  return { text, split }
}

module.exports = { uncurry }
