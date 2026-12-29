// `function f() { return purry(impl, arguments) }`, which takes all of its arguments at once, or first those after the data and then the data. The compiler sees
// one that takes them all: `function f(data: T, n: number): R { return impl(data, n) }`. So does the original, which is called with as many as `impl` takes.
"use strict"
const path = require("path")

/** The file with such functions written like that, and their names. `declared` gives the functions of a statement, and `parsed` a file of the project. Lines keep their numbers. */
function either(ts, sf, declared, parsed) {
  const edits = [], found = new Set(), K = ts.SyntaxKind
  const functionsOf = file => new Map(file.statements.flatMap(s => declared(ts, s)))
  const here = functionsOf(sf)
  /** Whether a function calls its first argument with all of its second, when those are as many as it takes. */
  const calls = name => {
    let file = sf, called = name
    for (const s of sf.statements) {
      const x = ts.isImportDeclaration(s) && s.moduleSpecifier.text.startsWith(".") && s.importClause?.namedBindings?.elements?.find(x => x.name.text === name)
      if (x) [file, called] = [parsed(path.resolve(path.dirname(sf.fileName), s.moduleSpecifier.text.replace(/\.[cm]?[jt]sx?$/, ""))), (x.propertyName ?? x.name).text]
    }
    const f = file && functionsOf(file).get(called), [fn, args] = f?.parameters.map(x => x.name.getText(file)) ?? []
    if (!args || !ts.isBlock(f.body)) return false
    const body = f.body.getText(file).replace(/\s+/g, "")
    // const diff = fn.length - args.length; if (diff === 0) return fn(...args)
    const [, diff] = new RegExp(`const(\\w+)=${fn}\\.length-${args}\\.length`).exec(body) ?? []
    return [diff && `${diff}===0`, `${args}.length===${fn}.length`, `${fn}.length===${args}.length`].some(x => x && [`if(${x})return${fn}(...${args})`, `if(${x}){return${fn}(...${args})`].some(y => body.includes(y)))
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
