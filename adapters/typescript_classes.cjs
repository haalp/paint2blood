// Classes as the compiler should see them: each method a function that takes the fields first, so `push(x) { this.items.push(x) }` of a
// Stack is `Stack_push(this_items, x) { this_items.push(x) }`. A port has the fields as one record, `this`. The original stays a method.
"use strict"
const path = require("node:path")

const FRESH = /^(slice|filter|map|concat|flat|flatMap|toSorted|toReversed|fill|split)$/

/**
 * The names that a type or a `new` in a file gives, so also those of the classes whose objects are handed around: name -> the
 * properties that this file takes from anything.
 */
function namesOf(ts, sf, all) {
  const out = new Set(), properties = new Set()
  const visit = n => {
    if (ts.isPropertyAccessExpression(n)) properties.add(n.name.text)
    if (ts.isTypeReferenceNode(n) && ts.isIdentifier(n.typeName)) out.add(n.typeName.text)
    if (ts.isNewExpression(n) && ts.isIdentifier(n.expression)) out.add(n.expression.text)
    ts.forEachChild(n, visit)
  }
  visit(sf)
  for (const name of out) { if (!all.has(name)) all.set(name, new Set()); properties.forEach(x => all.get(name).add(x)) }
}

/**
 * The file with its classes written like that, and the methods: name -> { how, member, type, fields, apart }. `how` is "method", "get",
 * "static", "new", or "super" for a method of the class it extends that it calls although it has its own. `apart` is "fields" when two fields never hold the same array, and "all" when an argument can't be one of them either.
 * The methods of a class in `used` take the object itself, `this_self`, for they are called on others too; they have `whole`.
 * `known` has the fields of each class. `left` has the methods of the classes that stay as they are. `read` gives a file's source for a path
 * without its ending: a class can extend one of another file, whose methods then come into this one, with what they need.
 */
function unclass(ts, sf, used, read) {
  const K = ts.SyntaxKind, edits = [], methods = new Map(), known = new Map(), left = []
  const strip = e => { while (ts.isParenthesizedExpression(e) || ts.isNonNullExpression(e) || ts.isAsExpression(e)) e = e.expression; return e }
  const hidden = m => !!(has(m, K.PrivateKeyword) || has(m, K.ProtectedKeyword)) // only called from inside the class
  /** What it takes for an argument that isn't given: the source of a function of the arguments before it, for the original's `this`. */
  const defaults = m => m.parameters.map((x, i) => x.initializer
    ? ts.transpile(`(function (${m.parameters.slice(0, i).map(y => y.name.getText()).join(", ")}) { return ${x.initializer.getText()} })`, { target: ts.ScriptTarget.ES2022 }) : null)
  const has = (n, kind) => n.modifiers?.some(m => m.kind === kind)
  const flat = text => text.replace(/\s*\n\s*/g, " ")
  const lines = (from, to) => sf.text.slice(from, to).replace(/[^\n]/g, "")
  const cut = (from, to, by = "") => edits.push([from, to, lines(from, to) + by])

  /** The type of a field, as text. */
  const typeOf = x => {
    if (x.type) return x.questionToken ? `(${x.type.getText()}) | undefined` : x.type.getText()
    const e = x.initializer && strip(x.initializer)
    if (!e) return
    if (ts.isNumericLiteral(e) || ts.isPrefixUnaryExpression(e) && ts.isNumericLiteral(e.operand)) return "number"
    if (ts.isStringLiteralLike(e)) return "string"
    if (e.kind === K.TrueKeyword || e.kind === K.FalseKeyword) return "boolean"
    if (ts.isNewExpression(e) && ts.isIdentifier(e.expression) && !e.typeArguments && !["Map", "Set", "Array"].includes(e.expression.text)) return e.expression.text
    if (ts.isNewExpression(e) && ts.isIdentifier(e.expression) && e.typeArguments) return `${e.expression.getText()}<${e.typeArguments.map(t => t.getText()).join(", ")}>`
  }
  const exported = s => has(s, K.ExportKeyword) && !has(s, K.DefaultKeyword)
  /** Where a name of a file comes from: [the file, its name there], or nothing when that isn't in the project. */
  const origin = (file, name, deep = 0) => {
    for (const s of file.statements) {
      const bound = ts.isImportDeclaration(s) ? s.importClause?.namedBindings : ts.isExportDeclaration(s) && s.moduleSpecifier && deep ? s.exportClause : undefined
      const e = bound && (ts.isNamedImports(bound) || ts.isNamedExports(bound)) && bound.elements.find(e => e.name.text === name)
      if (!e) continue
      const next = s.moduleSpecifier.text.startsWith(".") && deep < 9 && read(path.resolve(path.dirname(file.fileName), s.moduleSpecifier.text.replace(/\.[cm]?[jt]sx?$/, "")))
      return next ? origin(next, (e.propertyName ?? e.name).text, deep + 1) : undefined
    }
    return deep && !file.statements.some(s => exported(s) && declares(s, name)) ? undefined : [file, name]
  }
  const declares = (s, name) => (ts.isVariableStatement(s) ? s.declarationList.declarations.some(d => d.name.getText() === name) : s.name?.text === name)
  /** The class of the project that one extends, null for any other, undefined for none. */
  const baseOf = c => {
    const from = c.heritageClauses?.find(h => h.token === K.ExtendsKeyword)?.types[0]
    if (!from) return
    const [file, called] = ts.isIdentifier(from.expression) && origin(c.getSourceFile(), from.expression.text) || []
    const base = file?.statements.find(s => ts.isClassDeclaration(s) && s.name?.text === called)
    // Its text is copied, so its type parameters must have the same names.
    const names = list => (list ?? []).map(t => (t.name ?? t).getText()).join()
    return base && names(base.typeParameters) === names(from.typeArguments) ? base : null
  }
  const why = c => {
    const base = baseOf(c)
    if (base === null) return "is a method of a class that extends one that isn't in the project"
    if (base && why(base)) return "is a method of a class that extends another which can't be taken"
    const parts = [...c.members, ...c.members.filter(ts.isConstructorDeclaration).flatMap(m => m.parameters)]
    if (parts.some(m => m.name && ts.isPrivateIdentifier(m.name))) return "is a method of a class with # names"
    if (/\bthis_/.test(c.getSourceFile().text) || c.modifiers?.some(ts.isDecorator) || parts.some(m => m.modifiers?.some(ts.isDecorator) || ts.isSetAccessor(m) || ts.isClassStaticBlockDeclaration(m)
      || m.name && ts.isComputedPropertyName(m.name) || ts.isIndexSignatureDeclaration(m))) return "is a method of a class with more than fields and methods"
  }

  const constructorOf = c => c.members.find(m => ts.isConstructorDeclaration(m) && m.body)
  const givenTo = c => (constructorOf(c)?.parameters ?? []).filter(x => x.modifiers?.length && ts.isIdentifier(x.name)) // constructor(private x: number)
  const fieldsOf = (c, own = false) => {
    const all = [...c.members.filter(m => ts.isPropertyDeclaration(m) && !has(m, K.StaticKeyword)), ...givenTo(c)].map(x => ({ x, name: x.name.text, type: typeOf(x) })).sort((a, b) => a.x.pos - b.x.pos)
    const base = own ? undefined : baseOf(c)
    return base ? [...fieldsOf(base).filter(f => !all.some(x => x.name === f.name)), ...all] : all
  }
  const steps = (c, b) => (c === b ? 0 : 1 + steps(baseOf(c), b)) // how far up a class is
  const copies = [] // the text of inherited methods, for the end of the file
  const imports = new Map() // what those need from the file they are from: name -> an import, or a constant itself
  const LIBRARY = new Set(["undefined", "NaN", "Infinity", "Math", "Number", "String", "Boolean", "Array", "Object", "Map", "Set", "JSON", "Error", "TypeError", "RangeError", "Date", "Symbol", "BigInt", "RegExp",
    "parseInt", "parseFloat", "isNaN", "isFinite", "Record", "Partial", "Readonly", "ReadonlyArray", "ReadonlyMap", "ReadonlySet", "Iterable", "console"])
  /** Whether the text of a method means the same in this file. What it takes from its own is imported here. */
  const carried = m => {
    const from = m.getSourceFile(), bound = new Set(), wanted = new Set()
    if (from === sf) return true
    const visit = n => {
      if ((ts.isVariableDeclaration(n) || ts.isParameter(n) || ts.isBindingElement(n) || ts.isTypeParameterDeclaration(n) || ts.isFunctionLike(n)) && n.name && ts.isIdentifier(n.name)) bound.add(n.name.text)
      const up = n.parent
      if (ts.isIdentifier(n) && !(ts.isPropertyAccessExpression(up) && up.name === n || (ts.isPropertyAssignment(up) || ts.isPropertySignature(up) || ts.isBindingElement(up) && up.propertyName === n || ts.isMethodDeclaration(up)) && up.name === n)) wanted.add(n.text)
      ts.forEachChild(n, visit)
    }
    visit(m)
    m.parent.typeParameters?.forEach(t => bound.add(t.name.text))
    for (const name of wanted) {
      if (bound.has(name)) continue
      const there = origin(from, name), known = there?.[0].statements.some(s => declares(s, there[1]))
      const own = sf.statements.some(s => declares(s, name) || ts.isImportDeclaration(s) && s.importClause && (s.importClause.name?.text === name || s.importClause.namedBindings && (s.importClause.namedBindings.name?.text === name || s.importClause.namedBindings.elements?.some(e => e.name.text === name))))
      if (own) {
        const here = origin(sf, name)
        if (!known || !here || here[0] !== there[0] || here[1] !== there[1]) return false
      } else if (known) {
        const single = there[0].statements.filter(s => ts.isVariableStatement(s) && s.declarationList.flags & ts.NodeFlags.Const).flatMap(s => [...s.declarationList.declarations]).find(d => d.name.getText() === there[1])?.initializer
        if (single && (ts.isNumericLiteral(single) || ts.isStringLiteral(single))) { imports.set(name, `const ${name} = ${single.getText()};`); continue }
        if (!there[0].statements.some(s => exported(s) && declares(s, there[1]))) return false
        let to = path.relative(path.dirname(sf.fileName), there[0].fileName).replace(/\\/g, "/")
        if (!to.startsWith(".")) to = "./" + to
        imports.set(name, `import { ${there[1]}${there[1] === name ? "" : ` as ${name}`} } from ${JSON.stringify(to)};`)
      } else if (!LIBRARY.has(name) || from.statements.some(s => declares(s, name))) return false
    }
    return true
  }
  const at = n => sf.getLineAndCharacterOfPosition(n).line + 1

  for (const c of sf.statements) {
    if (!ts.isClassDeclaration(c) || !c.name) continue
    const name = c.name.text, no = why(c)
    if (no) { left.push([c, no]); continue }
    const given = givenTo(c)
    const base = baseOf(c), above = base ? fieldsOf(base) : [], mine = fieldsOf(c, true)
    const fields = [...above.filter(f => !mine.some(x => x.name === f.name)), ...mine]
    if (!fields.length || fields.some(f => !f.type || !/^[A-Za-z_$][\w$]*$/.test(f.name) || /\/\/|\/\*|\bthis\b/.test(f.type))) {
      left.push([c, "is a method of a class with a field of another type"])
      continue
    }
    known.set(name, fields.map(f => f.name))
    const whole = used.has(name) || !!base
    const own = new Map(fields.map(f => [f.name, f])), doing = new Map(c.members.filter(m => (ts.isMethodDeclaration(m) || ts.isGetAccessor(m)) && m.body && !has(m, K.StaticKeyword)).map(m => [m.name.text, m]))
    const self = `${name}${c.typeParameters ? `<${c.typeParameters.map(t => t.name.text).join(", ")}>` : ""}`
    const listed = whole ? `this_self: ${self}` : fields.map(f => `this_${f.name}: ${flat(f.type)}`).join(", "), handed = fields.map(f => `this_${f.name}`).join(", ")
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

    /** `this` in a body, where it is still that of the class: each field by itself, or the object. */
    const scattered = n => {
      if (ts.isFunctionDeclaration(n) || ts.isFunctionExpression(n) || ts.isClassLike(n)) return
      if (ts.isPropertyAccessExpression(n) && n.expression.kind === K.ThisKeyword) {
        const what = n.name.text, call = ts.isCallExpression(n.parent) && n.parent.expression === n ? n.parent : undefined
        if (own.has(what)) cut(n.getStart(sf), n.end, `this_${what}`)
        else if (!whole && call && doing.has(what) && ts.isMethodDeclaration(doing.get(what)) && !n.questionDotToken && !call.questionDotToken) cut(n.getStart(sf), call.arguments.pos, `${name}_${what}(${handed}${call.arguments.length ? ", " : ""}`)
        else if (!whole && doing.has(what) && ts.isGetAccessor(doing.get(what))) cut(n.getStart(sf), n.end, `${name}_${what}(${handed})`)
      }
      ts.forEachChild(n, scattered)
    }
    // Which inherited methods are needed, and those that `super` calls, each as [name, the class it is from, member].
    const inherited = new Map()
    const from = (what, start) => { for (let b = start; b; b = baseOf(b)) { const m = b.members.find(m => (ts.isMethodDeclaration(m) || ts.isGetAccessor(m)) && m.body && m.name.getText() === what && !has(m, K.StaticKeyword)); if (m) return [b, m] } }
    const need = what => { const found = !doing.has(what) && base && from(what, base); if (found) inherited.set(`${name}_${what}`, [...found, false]) }
    if (base) for (const what of used.get(name) ?? []) need(what)
    /** `of`: the class whose text this is. */
    const together = (n, of = c, change = cut) => {
      if (ts.isFunctionDeclaration(n) || ts.isFunctionExpression(n) || ts.isClassLike(n)) return
      if (ts.isPropertyAccessExpression(n) && n.expression.kind === K.ThisKeyword) need(n.name.text)
      if (ts.isPropertyAccessExpression(n) && n.expression.kind === K.SuperKeyword && ts.isCallExpression(n.parent) && n.parent.expression === n) {
        const found = baseOf(of) && from(n.name.text, baseOf(of))
        if (found) {
          const called = `${name}_${found[0].name.text}_${n.name.text}`
          inherited.set(called, [...found, true])
          change(n.getStart(), n.parent.arguments.pos, `${called}(this_self${n.parent.arguments.length ? ", " : ""}`)
        }
      }
      if (n.kind === K.ThisKeyword) change(n.getStart(), n.end, "this_self")
      ts.forEachChild(n, x => together(x, of, change))
    }
    const inside = whole ? n => together(n) : scattered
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
      methods.set(called, { how: isNewOne ? "new" : still ? "static" : ts.isGetAccessor(m) ? "get" : "method", member: isNewOne ? "" : m.name.text, type: name, inside: hidden(m), defaults: defaults(m), fields: fields.map(f => f.name), whole, apart, chained: !isNewOne && !still && !!chained(m) })
      cut(m.getStart(sf), open, `${start}function ${m.asteriskToken ? "*" : ""}${called}${types.length ? `<${types.map(flat).join(", ")}>` : ""}(${isNewOne || still ? "" : listed + (m.parameters.length ? ", " : "")}`)
      for (const x of m.parameters) if (x.modifiers?.length) cut(x.getStart(sf), x.name.getStart(sf))
      if (methods.get(called).chained) {
        // An object that is handed around is given back as it is.
        if (m.type) cut(m.type.getStart(sf), m.type.end, whole ? self : "void")
        if (!whole) for (const s of chained(m)) cut(s.expression.getStart(sf), s.expression.end)
      }
      if (isNewOne) {
        const close = m.parameters.end + sf.text.slice(m.parameters.end).indexOf(")") + 1
        edits.push([close, close, `: ${self}`])
        // The fields in the order they are set: by their own values, then by the arguments.
        const first = base && m.body.statements[0], up = first && ts.isExpressionStatement(first) && ts.isCallExpression(first.expression) && first.expression.expression.kind === K.SuperKeyword ? first : undefined
        if (up) edits.push([up.getStart(sf), up.expression.arguments.pos, base.getSourceFile() === sf ? `const this_super = ${base.name.text}_new(` : `const this_super = new ${c.heritageClauses[0].types[0].expression.text}(`])
        const start = fields.filter(f => !up || mine.includes(f)).map(f => given.includes(f.x) ? `let this_${f.name}: ${flat(f.type)} = ${f.name};` : f.x.initializer ? `let this_${f.name}: ${flat(f.type)} = ${flat(f.x.initializer.getText(sf))};`
          : f.x.questionToken || /\bundefined\b/.test(f.type) ? `let this_${f.name}: ${flat(f.type)} = undefined;` : `let this_${f.name}: ${flat(f.type)};`)
        if (up) edits.push([up.end, up.end, `; ${above.filter(f => !mine.some(x => x.name === f.name)).map(f => `let this_${f.name} = this_super.${f.name};`).join(" ")} ${start.join(" ")}`])
        const from = m.body.getStart(sf) + 1
        if (from < m.body.end - 1 && !up) edits.push([from, from, start.join(" ")])
        edits.push([m.body.end - 1, m.body.end - 1, `${from < m.body.end - 1 ? "" : start.join(" ")}; return { ${fields.map(f => `${f.name}: this_${f.name}`).join(", ")} } `])
      }
      const inner = isNewOne ? scattered : inside
      m.parameters.forEach(inner)
      inner(m.body)
    }
    edits.push([c.end - 1, c.end, `;`])
    // The inherited methods work on an object of this class, so what they call is this class's too.
    const written = new Set()
    for (let more = true; more;) {
      more = false
      for (const [called, [b, m, above]] of [...inherited]) {
        if (written.has(called)) continue
        written.add(called)
        more = true
        const own = [], change = (from, to, by) => own.push([from, to, by]), types = [...generic, ...(m.typeParameters ?? []).map(t => t.getText())], file = m.getSourceFile()
        // Without it, what calls it stays unpainted.
        if (!carried(m)) continue
        m.parameters.forEach(x => together(x, b, change))
        together(m.body, b, change)
        change(m.getStart(), m.parameters.pos, `function ${called}${types.length ? `<${types.map(flat).join(", ")}>` : ""}(this_self: ${self}${m.parameters.length ? ", " : ""}`)
        if (chained(m) && m.type) change(m.type.getStart(), m.type.end, self)
        let text = file.text.slice(m.getStart(), m.end)
        for (const [from, to, by] of own.sort((x, y) => y[0] - x[0])) text = text.slice(0, from - m.getStart()) + by + text.slice(to - m.getStart())
        copies.push(text)
        methods.set(called, { how: above ? "super" : ts.isGetAccessor(m) ? "get" : "method", member: m.name.text, type: name, inside: above || hidden(m), defaults: defaults(m), up: above ? steps(c, b) : 0, fields: fields.map(f => f.name), whole: true, apart: "",
          // One of another file is where the class that has it now is.
          chained: !!chained(m), line: at((file === sf ? m : c).getStart()), lines: file.getLineAndCharacterOfPosition(m.end).line - file.getLineAndCharacterOfPosition(m.getStart()).line + 1 })
      }
    }
  }
  let text = sf.text
  for (const [from, to, by] of edits.sort((a, b) => b[0] - a[0] || b[1] - a[1])) text = text.slice(0, from) + by + text.slice(to)
  text += [...copies, ...imports.values()].map(x => "\n" + x).join("")
  // The classes themselves stay for what else names them. The compiler has no type for a new object of an abstract one, which `super(...)` makes.
  const whole = c => { const m = c.modifiers?.find(m => m.kind === K.AbstractKeyword); return m ? sf.text.slice(c.getStart(sf), m.getStart(sf)) + sf.text.slice(m.end, c.end) : sf.text.slice(c.getStart(sf), c.end) }
  if (edits.length) for (const c of sf.statements) if (ts.isClassDeclaration(c) && c.name && !left.some(([x]) => x === c)) text += "\n" + whole(c)
  const others = left.flatMap(([c, trouble]) => c.members.filter(m => m.body && !ts.isClassStaticBlockDeclaration(m)).map(m => ({
    name: `${c.name.text}_${ts.isConstructorDeclaration(m) ? "new" : m.name.getText(sf).replace(/\W/g, "")}`, line: at(m.getStart(sf)), lines: at(m.end) - at(m.getStart(sf)) + 1, trouble, params: [], returns: "", uses: [] })))
  return { text, methods, known, left: others }
}

module.exports = { unclass, namesOf }
