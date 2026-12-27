// Classes as the compiler should see them: each method a function that takes the fields first, so `push(x) { this.items.push(x) }` of a
// Stack is `Stack_push(this_items, x) { this_items.push(x) }`. A port has the fields as one record, `this`. The original stays a method.
"use strict"

const FRESH = /^(slice|filter|map|concat|flat|flatMap|toSorted|toReversed|fill|split)$/

/**
 * The file with its classes written like that, and the methods: name -> { how, member, type, fields, apart }. `how` is "method", "get",
 * "static" or "new". `apart` is "fields" when two fields never hold the same array, and "all" when an argument can't be one of them either.
 * `left` has the methods of the classes that stay as they are.
 */
function unclass(ts, sf) {
  const K = ts.SyntaxKind, edits = [], methods = new Map(), left = []
  const strip = e => { while (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e)) e = e.expression; return e }
  const has = (n, kind) => n.modifiers?.some(m => m.kind === kind)
  const flat = text => text.replace(/\s*\n\s*/g, " ")
  const lines = (from, to) => sf.text.slice(from, to).replace(/[^\n]/g, "")
  const cut = (from, to, by = "") => edits.push([from, to, lines(from, to) + by])
  const taken = /\bthis_/.test(sf.text)

  /** The type of a field, as text. */
  const typeOf = x => {
    if (x.type) return x.questionToken ? `(${x.type.getText(sf)}) | undefined` : x.type.getText(sf)
    const e = x.initializer && strip(x.initializer)
    if (!e) return
    if (ts.isNumericLiteral(e) || ts.isPrefixUnaryExpression(e) && ts.isNumericLiteral(e.operand)) return "number"
    if (ts.isStringLiteralLike(e)) return "string"
    if (e.kind === K.TrueKeyword || e.kind === K.FalseKeyword) return "boolean"
    if (ts.isNewExpression(e) && ["Map", "Set"].includes(e.expression.getText(sf)) && e.typeArguments) return `${e.expression.getText(sf)}<${e.typeArguments.map(t => t.getText(sf)).join(", ")}>`
  }
  const why = c => {
    if (c.heritageClauses?.some(h => h.token === K.ExtendsKeyword)) return "is a method of a class that extends another"
    const parts = [...c.members, ...c.members.filter(ts.isConstructorDeclaration).flatMap(m => m.parameters)]
    if (parts.some(m => m.name && ts.isPrivateIdentifier(m.name))) return "is a method of a class with # names"
    if (taken || c.modifiers?.some(ts.isDecorator) || parts.some(m => m.modifiers?.some(ts.isDecorator) || ts.isSetAccessor(m) || ts.isClassStaticBlockDeclaration(m)
      || m.name && ts.isComputedPropertyName(m.name) || ts.isIndexSignatureDeclaration(m))) return "is a method of a class with more than fields and methods"
  }

  for (const c of sf.statements) {
    if (!ts.isClassDeclaration(c) || !c.name) continue
    const name = c.name.text, no = why(c)
    if (no) { left.push([c, no]); continue }
    const constructor = c.members.find(m => ts.isConstructorDeclaration(m) && m.body)
    const given = (constructor?.parameters ?? []).filter(x => x.modifiers?.length && ts.isIdentifier(x.name)) // constructor(private x: number)
    const fields = [...c.members.filter(m => ts.isPropertyDeclaration(m) && !has(m, K.StaticKeyword)), ...given].map(x => ({ x, name: x.name.text, type: typeOf(x) }))
    if (!fields.length || fields.some(f => !f.type || !/^[A-Za-z_$][\w$]*$/.test(f.name) || /\/\/|\/\*|\bthis\b/.test(f.type))) {
      left.push([c, "is a method of a class with a field of another type"])
      continue
    }
    const own = new Map(fields.map(f => [f.name, f])), doing = new Map(c.members.filter(m => (ts.isMethodDeclaration(m) || ts.isGetAccessor(m)) && m.body && !has(m, K.StaticKeyword)).map(m => [m.name.text, m]))
    const listed = fields.map(f => `this_${f.name}: ${flat(f.type)}`).join(", "), handed = fields.map(f => `this_${f.name}`).join(", ")
    const generic = c.typeParameters ? c.typeParameters.map(t => t.getText(sf)) : []

    // Whether every array that a field gets is a new one, and whether a field's own array is ever given away.
    let fresh = true, sealed = true
    const isNew = e => {
      e = strip(e)
      return ts.isArrayLiteralExpression(e) || ts.isNewExpression(e) || ts.isLiteralExpression(e) || ts.isCallExpression(e)
        && (["Array", "Array.from", "Array.of"].includes(e.expression.getText(sf)) || ts.isPropertyAccessExpression(e.expression) && FRESH.test(e.expression.name.text) && (e.expression.name.text !== "fill" || isNew(e.expression.expression)))
    }
    const single = f => /^\(?(number|string|boolean)( \| (null|undefined))*\)?( \| undefined)?$|=>/.test(f.type)
    const survey = n => {
      if (ts.isPropertyAccessExpression(n) && n.expression.kind === K.ThisKeyword && own.has(n.name.text) && !single(own.get(n.name.text))) {
        let e = n
        while (ts.isParenthesizedExpression(e.parent) || ts.isNonNullExpression(e.parent) || ts.isAsExpression(e.parent)) e = e.parent
        const up = e.parent
        if (ts.isBinaryExpression(up) && up.left === e) { if (up.operatorToken.kind !== K.EqualsToken || !isNew(up.right)) fresh = false }
        else if (!((ts.isPropertyAccessExpression(up) || ts.isElementAccessExpression(up)) && up.expression === e || ts.isForOfStatement(up) || ts.isSpreadElement(up))) sealed = false
      }
      ts.forEachChild(n, survey)
    }
    survey(c)
    if (fields.some(f => !single(f) && (given.includes(f.x) || f.x.initializer && !isNew(f.x.initializer) || !has(f.x, K.PrivateKeyword) && !has(f.x, K.ProtectedKeyword)))) sealed = false
    if (fields.some(f => !single(f) && (given.includes(f.x) || f.x.initializer && !isNew(f.x.initializer)))) fresh = false
    const apart = fresh ? (sealed ? "all" : "fields") : ""

    /** `this` in a body, where it is still that of the class. */
    const inside = n => {
      if (ts.isFunctionDeclaration(n) || ts.isFunctionExpression(n) || ts.isClassLike(n)) return
      if (ts.isPropertyAccessExpression(n) && n.expression.kind === K.ThisKeyword) {
        const what = n.name.text, call = ts.isCallExpression(n.parent) && n.parent.expression === n ? n.parent : undefined
        if (own.has(what)) cut(n.getStart(sf), n.end, `this_${what}`)
        else if (call && doing.has(what) && ts.isMethodDeclaration(doing.get(what)) && !n.questionDotToken && !call.questionDotToken) cut(n.getStart(sf), call.arguments.pos, `${name}_${what}(${handed}${call.arguments.length ? ", " : ""}`)
        else if (doing.has(what) && ts.isGetAccessor(doing.get(what))) cut(n.getStart(sf), n.end, `${name}_${what}(${handed})`)
      }
      ts.forEachChild(n, inside)
    }
    /** Whether a method always gives back `this`. */
    const chained = m => {
      const all = []
      const look = n => { if (ts.isReturnStatement(n)) all.push(n); if (!ts.isFunctionLike(n)) ts.forEachChild(n, look) }
      ts.forEachChild(m.body, look)
      return all.length && all.every(s => s.expression?.kind === K.ThisKeyword) && all.includes(m.body.statements.at(-1)) ? all : undefined
    }

    cut(c.getStart(sf), sf.text.indexOf("{", c.heritageClauses?.end ?? c.typeParameters?.end ?? c.name.end) + 1)
    for (const m of c.members) {
      const isNewOne = ts.isConstructorDeclaration(m), still = has(m, K.StaticKeyword)
      if (!m.body || !(isNewOne || ts.isMethodDeclaration(m) || ts.isGetAccessor(m)) || !isNewOne && !ts.isIdentifier(m.name)) { cut(m.getStart(sf), m.end); continue }
      const called = `${name}_${isNewOne ? "new" : m.name.text}`, types = [...generic, ...(m.typeParameters ?? []).map(t => t.getText(sf))]
      const open = m.parameters.pos, start = has(m, K.AsyncKeyword) ? "async " : ""
      methods.set(called, { how: isNewOne ? "new" : still ? "static" : ts.isGetAccessor(m) ? "get" : "method", member: isNewOne ? "" : m.name.text, type: name, fields: fields.map(f => f.name), apart, chained: !isNewOne && !still && !!chained(m) })
      cut(m.getStart(sf), open, `${start}function ${m.asteriskToken ? "*" : ""}${called}${types.length ? `<${types.map(flat).join(", ")}>` : ""}(${isNewOne || still ? "" : listed + (m.parameters.length ? ", " : "")}`)
      for (const x of m.parameters) if (x.modifiers?.length) cut(x.getStart(sf), x.name.getStart(sf))
      if (methods.get(called).chained) {
        if (m.type) cut(m.type.getStart(sf), m.type.end, "void")
        for (const s of chained(m)) cut(s.expression.getStart(sf), s.expression.end)
      }
      if (isNewOne) {
        // The fields in the order they are set: by their own values, then by the arguments.
        const start = fields.map(f => given.includes(f.x) ? `let this_${f.name}: ${flat(f.type)} = ${f.name};` : f.x.initializer ? `let this_${f.name}: ${flat(f.type)} = ${flat(f.x.initializer.getText(sf))};`
          : f.x.questionToken || /\bundefined\b/.test(f.type) ? `let this_${f.name}: ${flat(f.type)} = undefined;` : `let this_${f.name}: ${flat(f.type)};`)
        const from = m.body.getStart(sf) + 1
        if (from < m.body.end - 1) edits.push([from, from, start.join(" ")])
        edits.push([m.body.end - 1, m.body.end - 1, `${from < m.body.end - 1 ? "" : start.join(" ")}; return { ${fields.map(f => `${f.name}: this_${f.name}`).join(", ")} } `])
      }
      m.parameters.forEach(inside)
      inside(m.body)
    }
    edits.push([c.end - 1, c.end, `;`])
  }
  let text = sf.text
  for (const [from, to, by] of edits.sort((a, b) => b[0] - a[0] || b[1] - a[1])) text = text.slice(0, from) + by + text.slice(to)
  // The classes themselves stay for what else names them.
  if (edits.length) for (const c of sf.statements) if (ts.isClassDeclaration(c) && c.name && !left.some(([x]) => x === c)) text += "\n" + sf.text.slice(c.getStart(sf), c.end)
  const at = n => sf.getLineAndCharacterOfPosition(n).line + 1
  const others = left.flatMap(([c, trouble]) => c.members.filter(m => m.body && !ts.isClassStaticBlockDeclaration(m)).map(m => ({
    name: `${c.name.text}_${ts.isConstructorDeclaration(m) ? "new" : m.name.getText(sf).replace(/\W/g, "")}`, line: at(m.getStart(sf)), lines: at(m.end) - at(m.getStart(sf)) + 1, trouble, params: [], returns: "", uses: [] })))
  return { text, methods, left: others }
}

module.exports = { unclass }
