// `function f() { return purry(impl, arguments) }`, which takes all of its arguments at once, or first those after the data and then the data. The compiler sees
// one that takes them all: `function f(data: T, n: number): R { return impl(data, n) }`. So does the original, which is called with as many as `impl` takes.
"use strict"
const path = require("path")

/** The file with such functions written like that, and their names. `declared` gives the functions of a statement, and `parsed` a file of the project. Lines keep their numbers. */
function either(ts, sf, declared, parsed) {
  const edits = [], found = new Set(), K = ts.SyntaxKind
  const functionsOf = file => new Map(file.statements.flatMap(s => declared(ts, s)))
  const here = functionsOf(sf)
  const strip = e => (ts.isParenthesizedExpression(e) || ts.isAsExpression(e) || ts.isNonNullExpression(e) || ts.isSatisfiesExpression(e) || ts.isTypeAssertionExpression(e) ? strip(e.expression) : e)
  /** A function by its name in a file, also when that has it from another: the function and its file. */
  const lookUp = (name, file, deep = 0) => {
    const own = functionsOf(file).get(name)
    if (own || deep > 5) return [own, file]
    for (const s of file.statements) {
      if (!(ts.isImportDeclaration(s) || ts.isExportDeclaration(s)) || !s.moduleSpecifier?.text.startsWith(".")) continue
      const x = (s.importClause?.namedBindings ?? s.exportClause)?.elements?.find(x => x.name.text === name), next = parsed(path.resolve(path.dirname(file.fileName), s.moduleSpecifier.text.replace(/\.[cm]?[jt]sx?$/, "")))
      if (x && next) return lookUp((x.propertyName ?? x.name).text, next, deep + 1)
    }
    return []
  }
  /** Whether a function calls its first argument with all of its second, when those are as many as it takes. Its body is gone through as it would run then. */
  const calls = (name, from = sf, deep = 0) => {
    const [f, file] = lookUp(name, from)
    if (!f || deep > 3 || f.parameters.length < 2 || !f.parameters.slice(0, 2).every(x => ts.isIdentifier(x.name) && !x.dotDotDotToken)) return false
    const [fn, args] = f.parameters.map(x => x.name.getText(file)), known = new Map(), is = (e, name) => ts.isIdentifier(strip(e)) && strip(e).text === name
    /** A number or yes and no, or undefined when it can't be told. Both lengths are 5. */
    const value = e => {
      e = strip(e)
      if (ts.isNumericLiteral(e)) return Number(e.text)
      if (ts.isIdentifier(e)) return known.get(e.text)
      if (ts.isPropertyAccessExpression(e)) return e.name.text === "length" && (is(e.expression, fn) || is(e.expression, args)) ? 5 : undefined
      if (ts.isPrefixUnaryExpression(e)) { const x = value(e.operand); return x === undefined ? x : e.operator === K.ExclamationToken ? !x : e.operator === K.MinusToken ? -x : undefined }
      if (!ts.isBinaryExpression(e)) return
      const [a, b] = [value(e.left), value(e.right)]
      if (a === undefined || b === undefined) return
      switch (e.operatorToken.getText(file)) {
        case "-": return a - b
        case "+": return a + b
        case "===": case "==": return a === b
        case "!==": case "!=": return a !== b
        case "<": return a < b
        case ">": return a > b
        case "<=": return a <= b
        case ">=": return a >= b
        case "&&": return a && b
        case "||": return a || b
      }
    }
    /** Whether a result is `fn(...args)`, or that of another function like this one. */
    const whole = e => {
      e = e && strip(e)
      if (!e) return false
      if (ts.isConditionalExpression(e)) { const c = value(e.condition); return c !== undefined && whole(c ? e.whenTrue : e.whenFalse) }
      if (!ts.isCallExpression(e) || e.questionDotToken) return false
      const on = strip(e.expression), given = e.arguments
      if (is(on, fn)) return given.length === 1 && ts.isSpreadElement(given[0]) && is(given[0].expression, args)
      if (ts.isPropertyAccessExpression(on)) return is(on.expression, fn) && on.name.text === "apply" && given.length === 2 && is(given[1], args) || on.getText(file) === "Reflect.apply" && is(given[0], fn) && is(given[2], args)
      return ts.isIdentifier(on) && given.length > 1 && is(given[0], fn) && is(given[1], args) && calls(on.text, file, deep + 1)
    }
    const ends = n => ts.isReturnStatement(n) || ts.isThrowStatement(n) || !ts.isFunctionLike(n) && !!ts.forEachChild(n, ends)
    /** true or false when these end the function, undefined when it goes on after them. */
    const run = list => {
      for (const s of list) {
        if (ts.isReturnStatement(s)) return whole(s.expression)
        if (ts.isThrowStatement(s)) return false
        if (ts.isVariableStatement(s)) { for (const d of s.declarationList.declarations) if (ts.isIdentifier(d.name) && d.initializer && s.declarationList.flags & ts.NodeFlags.Const) known.set(d.name.text, value(d.initializer)); continue }
        if (ts.isBlock(s)) { const end = run(s.statements); if (end !== undefined) return end; continue }
        if (ts.isIfStatement(s)) {
          const c = value(s.expression)
          if (c === undefined) { if (ends(s)) return false; continue }
          const by = c ? s.thenStatement : s.elseStatement, end = by && run([by])
          if (end !== undefined) return end
          continue
        }
        if (ts.isSwitchStatement(s)) {
          const on = value(s.expression), at = s.caseBlock.clauses.findIndex(c => ts.isCaseClause(c) && value(c.expression) === on)
          if (on === undefined) return false
          const end = at < 0 ? undefined : run(s.caseBlock.clauses.slice(at).flatMap(c => [...c.statements]))
          if (end !== undefined) return end
          if (ends(s)) return false
          continue
        }
        if (ts.isFunctionDeclaration(s) || ts.isInterfaceDeclaration(s) || ts.isTypeAliasDeclaration(s) || ts.isEmptyStatement(s)) continue
        return false
      }
    }
    return ts.isBlock(f.body) ? run(f.body.statements) === true : whole(f.body)
  }
  for (const [name, f] of here) {
    if (!ts.isFunctionDeclaration(f) || f.body.statements.length !== 1 || !ts.isReturnStatement(f.body.statements[0])) continue
    const e = f.body.statements[0].expression, rest = f.parameters[0]
    if (!e || !ts.isCallExpression(e) || !ts.isIdentifier(e.expression) || e.arguments.length < 2 || f.typeParameters || f.asteriskToken || f.modifiers?.some(m => m.kind === K.AsyncKeyword)) continue
    const [by, all] = e.arguments, impl = ts.isIdentifier(by) && here.get(by.text)
    if (!ts.isIdentifier(all) || !(f.parameters.length ? f.parameters.length === 1 && rest.dotDotDotToken && rest.name.getText(sf) === all.text : all.text === "arguments")) continue
    // One with a default or any number of arguments takes more than its length says.
    if (!impl || impl === f || impl.asteriskToken || !impl.parameters.length || impl.parameters.some(x => !ts.isIdentifier(x.name) || !x.type || x.initializer || x.dotDotDotToken) || !calls(e.expression.text)) continue
    const flat = n => n.getText(sf).replace(/\s*\n\s*/g, " "), parts = [...(impl.typeParameters ?? []), ...impl.parameters, ...(impl.type ? [impl.type] : [])].map(flat)
    if (parts.some(x => /\/\/|\/\*/.test(x))) continue
    const start = f.name.end, end = f.body.end
    const back = impl.type ? `: ${flat(impl.type)}` : ""
    edits.push([start, end, `${impl.typeParameters ? `<${impl.typeParameters.map(flat).join(", ")}>` : ""}(${impl.parameters.map(flat).join(", ")})${back} { return ${by.text}(${impl.parameters.map(x => x.name.text).join(", ")}) }${sf.text.slice(start, end).replace(/[^\n]/g, "")}`])
    found.add(name)
  }
  let text = sf.text
  for (const [from, to, by] of edits.reverse()) text = text.slice(0, from) + by + text.slice(to)
  return { text, found }
}

module.exports = { either }
