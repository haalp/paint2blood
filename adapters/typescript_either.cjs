// A function that takes its data first or last: `function add(a, b) { return purry2(addTo, arguments.length, a, b) }`, `function f() { return purry(impl, arguments) }`
// or `function map(a, f) { return typeof a === "function" ? .. : mapTo(a, f) }`. The compiler sees the one that gets all arguments, with the types of the one
// that does the work: `function add(value: number, more: number): number { return addTo(value, more) }`. So does the original, which is called with all of them.
"use strict"
const path = require("path")

/** The file with such functions written like that, and their names. `declared` gives the functions of a statement, and `parsed` a file of the project. Lines keep their numbers. */
function either(ts, sf, declared, parsed) {
  const edits = [], found = new Set(), K = ts.SyntaxKind, printer = ts.createPrinter({ removeComments: true })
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
  const lengthOf = f => { const at = f.parameters.findIndex(x => x.initializer || x.dotDotDotToken); return at < 0 ? f.parameters.length : at }

  /**
   * What a function gives when `impl` is the one that does the work and all of its arguments are there, gone through as it would run. A value is
   * { is: number or boolean }, { given: place of the argument }, { all: true } for all arguments, { impl: true }, { done: true } for impl(first, second, ..),
   * or undefined when it can't be told.
   */
  const follow = (f, file, names, impl, deep) => {
    if (deep > 4) return
    const known = new Map(names), count = impl.parameters.length
    const same = (a, b) => (a && b && "is" in a && "is" in b ? a.is === b.is : undefined)
    const value = e => {
      e = strip(e)
      if (ts.isNumericLiteral(e)) return { is: Number(e.text) }
      if (ts.isIdentifier(e)) return known.get(e.text) ?? (deep === 0 && e.text === "arguments" ? { all: true } : here.get(e.text) === impl && file === sf ? { impl: true } : undefined)
      if (ts.isPropertyAccessExpression(e) && e.name.text === "length") { const on = value(e.expression); return on?.all ? { is: count } : on?.impl ? { is: lengthOf(impl) } : undefined }
      if (ts.isPrefixUnaryExpression(e)) { const x = value(e.operand); return !x || !("is" in x) ? undefined : e.operator === K.ExclamationToken ? { is: !x.is } : e.operator === K.MinusToken ? { is: -x.is } : undefined }
      if (ts.isConditionalExpression(e)) { const c = value(e.condition); return c && "is" in c ? value(c.is ? e.whenTrue : e.whenFalse) : undefined }
      if (ts.isBinaryExpression(e)) {
        const how = e.operatorToken.getText(file), [l, r] = [strip(e.left), strip(e.right)]
        for (const [a, b] of [[l, r], [r, l]]) {
          // The data isn't a function, and what is given isn't undefined, where the types of `impl` say so.
          const what = /^[!=]==?$/.test(how) && (ts.isTypeOfExpression(a) && ts.isStringLiteralLike(b) && b.text === "function" ? value(a.expression) : ts.isIdentifier(b) && b.text === "undefined" ? value(a) : undefined)
          if (!what || !("given" in what)) continue
          const x = impl.parameters[what.given], type = x.type?.getText(sf) ?? ""
          const never = ts.isTypeOfExpression(a) ? !/=>|\b(unknown|any|Function|\w+(Callback|Function))\b/.test(type) : !x.questionToken && !x.initializer && !/\b(undefined|unknown|any)\b/.test(type)
          return never ? { is: how[0] === "!" } : undefined
        }
        const [a, b] = [value(l), value(r)]
        if (how === "&&" || how === "||") return a && "is" in a ? ((how === "&&") === !!a.is ? b : a) : undefined
        if (/^[!=]==?$/.test(how)) { const x = same(a, b); return x === undefined ? undefined : { is: x === (how[0] === "=") } }
        if (typeof a?.is !== "number" || typeof b?.is !== "number") return
        const out = { "-": a.is - b.is, "+": a.is + b.is, "<": a.is < b.is, ">": a.is > b.is, "<=": a.is <= b.is, ">=": a.is >= b.is }[how]
        return out === undefined ? undefined : { is: out }
      }
      if (!ts.isCallExpression(e) || e.questionDotToken) return
      const on = strip(e.expression)
      if (ts.isPropertyAccessExpression(on)) {
        const all = value(on.expression)?.impl && on.name.text === "apply" && e.arguments.length === 2 ? e.arguments[1] : on.getText(file) === "Reflect.apply" && e.arguments.length === 3 && value(e.arguments[0])?.impl ? e.arguments[2] : undefined
        return all && value(all)?.all ? { done: true } : undefined
      }
      const args = e.arguments.map(x => (ts.isSpreadElement(x) ? value(x.expression)?.all && { spread: true } : value(x)))
      if (value(on)?.impl) return args.length === 1 && args[0]?.spread || args.length === count && args.every((x, i) => x?.given === i) ? { done: true } : undefined
      if (!ts.isIdentifier(on) || known.has(on.text) || !args.some(x => x?.impl) || args.some(x => x?.spread)) return
      const [g, from] = lookUp(on.text, file)
      if (!g || !g.parameters.every(x => ts.isIdentifier(x.name) && !x.dotDotDotToken)) return
      return follow(g, from, g.parameters.map((x, i) => [x.name.text, args[i]]), impl, deep + 1)
    }
    const ends = n => ts.isReturnStatement(n) || ts.isThrowStatement(n) || !ts.isFunctionLike(n) && !!ts.forEachChild(n, ends)
    const STOP = { stop: true }
    /** What a list of statements gives, or nothing when it goes on after them. */
    const run = list => {
      for (const s of list) {
        if (ts.isReturnStatement(s)) return s.expression && value(s.expression) || STOP
        if (ts.isVariableStatement(s)) { for (const d of s.declarationList.declarations) if (ts.isIdentifier(d.name)) known.set(d.name.text, d.initializer && s.declarationList.flags & ts.NodeFlags.Const ? value(d.initializer) : undefined); continue }
        if (ts.isBlock(s)) { const end = run(s.statements); if (end) return end; continue }
        if (ts.isIfStatement(s)) {
          const c = value(s.expression)
          if (!c || !("is" in c)) { if (ends(s)) return STOP; continue }
          const by = c.is ? s.thenStatement : s.elseStatement, end = by && run([by])
          if (end) return end
          continue
        }
        if (ts.isSwitchStatement(s)) {
          const on = value(s.expression), clauses = s.caseBlock.clauses, at = clauses.findIndex(c => ts.isCaseClause(c) && same(value(c.expression), on))
          const end = on && at >= 0 ? run(clauses.slice(at).flatMap(c => [...c.statements])) : undefined
          if (end || ends(s)) return end ?? STOP
          continue
        }
        if (ts.isFunctionDeclaration(s) || ts.isInterfaceDeclaration(s) || ts.isTypeAliasDeclaration(s) || ts.isEmptyStatement(s)) continue
        return STOP
      }
    }
    return ts.isBlock(f.body) ? run(f.body.statements) : value(f.body)
  }

  for (const [name, f] of here) {
    if (!ts.isFunctionDeclaration(f) || f.typeParameters || f.asteriskToken || f.modifiers?.some(m => m.kind === K.AsyncKeyword)) continue
    const rest = f.parameters.length === 1 && f.parameters[0].dotDotDotToken
    // One that says itself what it gives needs no other types.
    if (f.type && f.type.kind !== K.UnknownKeyword || !f.parameters.every(x => ts.isIdentifier(x.name) && !x.initializer && (rest || !x.dotDotDotToken))) continue
    const mentioned = new Set(), look = n => { if (ts.isIdentifier(n)) mentioned.add(n.text); ts.forEachChild(n, look) }
    look(f.body)
    for (const by of mentioned) {
      const impl = here.get(by)
      if (!impl || impl === f || impl.asteriskToken || !impl.parameters.length || !impl.parameters.every(x => ts.isIdentifier(x.name) && x.type && !x.dotDotDotToken)) continue
      if (!rest && f.parameters.length && f.parameters.length < impl.parameters.length) continue
      const names = f.parameters.map((x, i) => [x.name.text, rest ? { all: true } : { given: i }])
      if (!follow(f, sf, names, impl, 0)?.done) continue
      const flat = n => printer.printNode(ts.EmitHint.Unspecified, n, sf).replace(/\s*\n\s*/g, " "), start = f.name.end, end = f.body.end
      edits.push([start, end, `${impl.typeParameters ? `<${impl.typeParameters.map(flat).join(", ")}>` : ""}(${impl.parameters.map(flat).join(", ")})${impl.type ? `: ${flat(impl.type)}` : ""} { return ${by}(${impl.parameters.map(x => x.name.text).join(", ")}) }${sf.text.slice(start, end).replace(/[^\n]/g, "")}`])
      found.add(name)
      break
    }
  }
  let text = sf.text
  for (const [from, to, by] of edits.reverse()) text = text.slice(0, from) + by + text.slice(to)
  return { text, found }
}

module.exports = { either }
