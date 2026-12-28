// A function that takes an iterator, as one that takes an array and keeps its place in it: `source.next()` is `source[source_at++]`, and what it
// gives is undefined at the end instead of `done`. Only the text that the compiler sees is changed. The original gets an iterator over the array.
"use strict"

/**
 * The file with such functions written like that, and for each the names of those arguments. One that does anything else with its iterator stays as it is.
 * `declared` gives the functions of a statement. Lines keep their numbers.
 */
function uniter(ts, sf, declared) {
  const K = ts.SyntaxKind, edits = [], found = new Map()
  const cut = (from, to, by) => edits.push([from, to, sf.text.slice(from, to).replace(/[^\n]/g, "") + by])
  const isCall = (e, on, name) => ts.isCallExpression(e) && !e.arguments.length && ts.isPropertyAccessExpression(e.expression) && e.expression.name.text === name && e.expression.expression.getText(sf) === on
  for (const [name, f] of sf.statements.flatMap(s => declared(ts, s))) {
    if (!ts.isBlock(f.body)) continue
    for (const x of f.parameters) {
      const type = x.type
      if (!type || !ts.isIdentifier(x.name) || x.initializer || x.questionToken || !ts.isTypeReferenceNode(type) || !/^(Iterator|IterableIterator|IteratorObject)$/.test(type.typeName.getText(sf)) || !type.typeArguments) continue
      const source = x.name.text, of = type.typeArguments[0].getText(sf), at = `${source}_at`, mine = [], steps = new Set()
      if (new RegExp(`\\b${at}\\b`).test(sf.text)) continue
      const change = (from, to, by) => { mine.push([from, to, by]) }
      let sure = true, uses = 0, nexts = 0
      const visit = n => {
        // Closing it says nothing: an array's iterator has no return().
        if (ts.isExpressionStatement(n) && isCall(n.expression, source, "return")) return change(n.getStart(sf), n.end, ";")
        if (ts.isTryStatement(n) && !n.finallyBlock && n.catchClause?.variableDeclaration) {
          const all = [...n.catchClause.block.statements], last = all.pop()
          if (last && ts.isThrowStatement(last) && last.expression.getText(sf) === n.catchClause.variableDeclaration.name.getText(sf) && all.every(s => ts.isExpressionStatement(s) && isCall(s.expression, source, "return"))) {
            // Without its braces, unless it has names of its own.
            const inner = n.tryBlock.statements.some(s => !ts.isExpressionStatement(s)) ? 0 : 1
            change(n.getStart(sf), n.tryBlock.getStart(sf) + inner, "")
            change(n.tryBlock.end - inner, n.end, inner ? ";" : "")
            return visit(n.tryBlock)
          }
        }
        if (isCall(n, source, "next")) {
          const up = n.parent
          nexts++
          if (ts.isVariableDeclaration(up) && ts.isIdentifier(up.name) && !up.type) {
            steps.add(up.name.text)
            change(up.name.end, up.name.end, `: (${of}) | undefined`)
          } else if (!(ts.isBinaryExpression(up) && up.operatorToken.kind === K.EqualsToken && ts.isIdentifier(up.left) && steps.has(up.left.text) && ts.isExpressionStatement(up.parent))) sure = false
          return change(n.getStart(sf), n.end, `${source}[${at}++]`)
        }
        if (ts.isPropertyAccessExpression(n) && ts.isIdentifier(n.expression) && steps.has(n.expression.text)) {
          const on = n.expression.text
          if (n.name.text === "done") return change(n.getStart(sf), n.end, `(${on} === undefined)`)
          if (n.name.text === "value") return change(n.getStart(sf), n.end, `${on}!`)
          sure = false
        }
        // Iterator.from(source).every(..), and nothing after it
        if (ts.isCallExpression(n) && ts.isPropertyAccessExpression(n.expression) && /^(every|some|find|reduce|toArray|map|filter|slice)$/.test(n.expression.name.text)) {
          const on = n.expression.expression, from = ts.isCallExpression(on) && on.expression.getText(sf) === "Iterator.from" && on.arguments.length === 1 ? on.arguments[0] : on
          if (ts.isIdentifier(from) && from.text === source) {
            uses++
            change(on.getStart(sf), on.end, source)
            if (n.expression.name.text === "toArray") change(n.expression.name.getStart(sf), n.expression.name.end, "slice")
            return n.arguments.forEach(visit)
          }
        }
        if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.arguments.some(a => ts.isIdentifier(a) && a.text === source)) {
          uses++
          return n.arguments.forEach(a => { if (!(ts.isIdentifier(a) && a.text === source)) visit(a) })
        }
        if (ts.isIdentifier(n) && !(ts.isPropertyAccessExpression(n.parent) && n.parent.name === n)) {
          if (n.text === source) sure = false
          if (steps.has(n.text) && !(ts.isVariableDeclaration(n.parent) || ts.isBinaryExpression(n.parent) && n.parent.left === n)) sure = false
        }
        ts.forEachChild(n, visit)
      }
      ts.forEachChild(f.body, visit)
      // After one that goes over all of it nothing is left, and in a loop there would be nothing the second time.
      const loops = n => ts.isIterationStatement(n, false) || !!ts.forEachChild(n, loops)
      if (!sure || uses > 1 || uses && (nexts || loops(f.body)) || /undefined|any|unknown|null/.test(of)) continue
      if (!found.has(name)) found.set(name, new Set())
      found.get(name).add(source)
      cut(type.getStart(sf), type.end, `(${of})[]`)
      if (nexts) edits.push([f.body.getStart(sf) + 1, f.body.getStart(sf) + 1, ` let ${at} = 0;`])
      for (const [from, to, by] of mine) cut(from, to, by)
    }
  }
  let text = sf.text
  for (const [from, to, by] of edits.sort((a, b) => b[0] - a[0] || b[1] - a[1])) text = text.slice(0, from) + by + text.slice(to)
  return { text, found }
}

module.exports = { uniter }
