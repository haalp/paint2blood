// A function that gives its values one by one, as one that gives a list of all of them: a generator, one that returns an object with next(), and one
// that returns what Iterator.from(..) or another such function makes. Only the text that the compiler sees is changed.
"use strict"

const GIVES = /^(Generator|Iterator|IterableIterator|IteratorObject|ArrayIterator|SetIterator|MapIterator)$/

/**
 * The file with such functions written like that, and their names. One that may never end stays as it is.
 * `declared` gives the functions of a statement, and `parsed` a file of the project by its path. Lines keep their numbers.
 */
function lister(ts, sf, declared, parsed) {
  const K = ts.SyntaxKind, edits = [], found = new Set(), text = n => n.getText(sf)
  const cut = (from, to, by, list = edits) => list.push([from, to, sf.text.slice(from, to).replace(/[^\n]/g, "") + by])
  const bare = n => (n && (ts.isParenthesizedTypeNode(n) || ts.isParenthesizedExpression(n) || ts.isAsExpression(n)) ? bare(n.expression ?? n.type) : n)
  const isFunction = n => ts.isFunctionLike(n)
  const isLoop = n => ts.isIterationStatement(n, false)
  const some = (n, test) => test(n) || !isFunction(n) && !!ts.forEachChild(n, c => some(c, test))
  /** A loop that only a return, a throw or a break ends, and that has none. */
  const endless = n => {
    if (isFunction(n)) return false
    const on = ts.isForStatement(n) ? n.condition : ts.isWhileStatement(n) || ts.isDoStatement(n) ? n.expression : undefined
    if (isLoop(n) && (ts.isForStatement(n) && !on || on && (on.kind === K.TrueKeyword || text(on) === "1")) && !some(n.statement, x => ts.isReturnStatement(x) || ts.isThrowStatement(x) || ts.isBreakStatement(x))) return true
    return !!ts.forEachChild(n, endless)
  }
  /** A function of the project that makes an iterator of the function it is handed as `next`. */
  const makes = id => {
    let from = sf, name = id.text
    for (const s of sf.statements) {
      if (!ts.isImportDeclaration(s) || !ts.isStringLiteral(s.moduleSpecifier) || !s.moduleSpecifier.text.startsWith(".")) continue
      const names = s.importClause?.namedBindings
      const x = names && ts.isNamedImports(names) && names.elements.find(x => x.name.text === name)
      if (!x) continue
      name = (x.propertyName ?? x.name).text
      const path = require("path")
      from = parsed(path.resolve(path.dirname(sf.fileName), s.moduleSpecifier.text.replace(/\.[cm]?js$/, "")))
      break
    }
    const f = from?.statements.flatMap(s => declared(ts, s)).find(([x]) => x === name)?.[1]
    const first = f?.parameters[0]?.name.getText(from), body = f?.body?.getText(from) ?? ""
    return !!first && /\bObject\.create\(Iterator\.prototype\)|\[Symbol\.iterator\]/.test(body) && new RegExp(`\\b${first}\\(\\)`).test(body)
  }

  /** The body of a next(), as one round of a loop that fills the list. */
  const rounds = (body, all, more, mine) => {
    let sure = true, ends = false, breaks = false
    const visit = (n, loops) => {
      if (isFunction(n)) return
      if (n.kind === K.ThisKeyword || ts.isLabeledStatement(n)) sure = false
      if (ts.isReturnStatement(n)) {
        const e = n.expression && bare(n.expression), parts = new Map()
        if (!e || !ts.isObjectLiteralExpression(e)) return void (sure = false)
        for (const x of e.properties) {
          if (ts.isShorthandPropertyAssignment(x)) parts.set(x.name.text, x.name)
          else if (ts.isPropertyAssignment(x)) parts.set(text(x.name), x.initializer)
          else sure = false
        }
        const done = parts.get("done"), value = parts.get("value")
        if (done?.kind === K.TrueKeyword) { ends = true; return cut(n.getStart(sf), n.end, `return ${all};`, mine) }
        if (done && done.kind !== K.FalseKeyword || !value) return void (sure = false)
        if (loops) breaks = true
        return cut(n.getStart(sf), n.end, `{ ${all}.push(${text(value).replace(/\n/g, " ")}); ${loops ? `${more} = true; break` : "continue"} }`, mine)
      }
      if (ts.isSwitchStatement(n) && some(n, ts.isReturnStatement)) sure = false
      if (isLoop(n)) {
        const leaves = some(n.statement, x => ts.isReturnStatement(x) && !/\bdone: *true\b/.test(text(x)))
        if (leaves) {
          mine.push([n.getStart(sf), n.getStart(sf), "{ "])
          mine.push([n.end, n.end, ` if (${more}) ${loops ? "break" : "continue"} }`])
        }
        return ts.forEachChild(n, c => { visit(c, loops + 1) })
      }
      ts.forEachChild(n, c => { visit(c, loops) })
    }
    body.statements.forEach(s => visit(s, 0))
    const last = body.statements.at(-1)
    if (!last || !ts.isReturnStatement(last) && !ts.isThrowStatement(last)) sure = false
    return sure && ends && { breaks }
  }

  for (const [name, f] of sf.statements.flatMap(s => declared(ts, s))) {
    const type = bare(f.type), yields = !!f.asteriskToken, all = "all_of_it", more = "gave_one", mine = []
    if (!ts.isBlock(f.body) || f.modifiers?.some(m => m.kind === K.AsyncKeyword) || new RegExp(`\\b(${all}|${more})\\b`).test(sf.text)) continue
    if (type ? !ts.isTypeReferenceNode(type) || !GIVES.test(text(type.typeName)) || !type.typeArguments : !yields) continue
    const of = type ? `(${text(type.typeArguments[0]).replace(/\n/g, " ")})[]` : "", list = ` const ${all}${of && `: ${of}`} = [];`
    const start = f.body.getStart(sf) + 1, last = f.body.statements.at(-1)
    let sure = !endless(f.body)
    if (yields) {
      cut(f.asteriskToken.getStart(sf), f.asteriskToken.end, "", mine)
      const visit = n => {
        if (isFunction(n)) return
        if (ts.isReturnStatement(n)) return n.expression ? void (sure = false) : cut(n.getStart(sf), n.end, `return ${all};`, mine)
        if (ts.isExpressionStatement(n) && ts.isYieldExpression(bare(n.expression))) {
          const y = bare(n.expression)
          if (!y.expression || some(y.expression, ts.isYieldExpression)) return void (sure = false)
          cut(n.getStart(sf), y.expression.getStart(sf), y.asteriskToken ? `for (const one_of_it of ` : `${all}.push(`, mine)
          return cut(y.expression.end, n.end, y.asteriskToken ? `) ${all}.push(one_of_it);` : ");", mine)
        }
        if (ts.isYieldExpression(n)) sure = false
        ts.forEachChild(n, visit)
      }
      f.body.statements.forEach(visit)
      mine.push([start, start, list])
      if (!last || !ts.isReturnStatement(last)) mine.push([f.body.end - 1, f.body.end - 1, ` return ${all}; `])
    } else {
      const e = last && ts.isReturnStatement(last) && last.expression && bare(last.expression)
      if (!e || f.body.statements.slice(0, -1).some(s => some(s, ts.isReturnStatement))) continue
      const handed = ts.isCallExpression(e) && ts.isIdentifier(e.expression) && e.arguments[0] && bare(e.arguments[0])
      const isNext = x => (ts.isFunctionExpression(x) || ts.isArrowFunction(x) || ts.isMethodDeclaration(x)) && !x.asteriskToken && !x.parameters.length && ts.isBlock(x.body)
      let next
      if (handed && isNext(handed) && makes(e.expression)) next = handed
      else if (ts.isObjectLiteralExpression(e)) {
        next = e.properties.find(x => x.name && text(x.name) === "next")
        if (next && ts.isPropertyAssignment(next)) next = bare(next.initializer)
        if (!next || !isNext(next)) continue
      }
      if (next) {
        const round = rounds(next.body, all, more, mine)
        if (!round) continue
        mine.push([start, start, list])
        cut(last.getStart(sf), next.body.getStart(sf) + 1, `while (true) {${round.breaks ? ` let ${more} = false;` : ""}`, mine)
        cut(next.body.end - 1, last.end, "}", mine)
      } else if (ts.isCallExpression(e) && ts.isPropertyAccessExpression(e.expression) && ts.isCallExpression(e.expression.expression) && text(e.expression.expression.expression) === "Iterator.from") {
        const how = e.expression.name, n = e.arguments[0]
        if (/^(drop|take)$/.test(how.text) && e.arguments.length === 1 && (ts.isIdentifier(n) || ts.isNumericLiteral(n))) {
          // Unlike slice(), these throw for NaN and below 0.
          mine.push([last.getStart(sf), last.getStart(sf), `if (!(Math.trunc(${text(n)}) >= 0)) throw new RangeError(); `])
          cut(how.getStart(sf), how.end, "slice", mine)
          if (how.text === "take") mine.push([n.getStart(sf), n.getStart(sf), "0, "])
        } else if (!/^(map|filter)$/.test(how.text)) continue
      } else if (!ts.isCallExpression(e) || !ts.isIdentifier(e.expression)) continue
      if (!next && e !== last.expression) {
        cut(last.expression.getStart(sf), e.getStart(sf), "", mine)
        cut(e.end, last.expression.end, "", mine)
      }
    }
    if (!sure) continue
    if (type) cut(f.type.getStart(sf), f.type.end, of, mine)
    edits.push(...mine)
    found.add(name)
  }
  let out = sf.text
  for (const [from, to, by] of edits.map((e, i) => [...e, i]).sort((a, b) => b[0] - a[0] || b[1] - a[1] || b[3] - a[3])) out = out.slice(0, from) + by + out.slice(to)
  return { text: out, found }
}

module.exports = { lister }
