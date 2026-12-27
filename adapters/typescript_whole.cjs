// Counters: variables that only ever hold whole numbers, and point into arrays. A port keeps them as i64, so that an element
// is found without turning a number into a position and back each time.
"use strict"

const node = (k, v = "", t = "", a = []) => ({ k, v, t, a })
const SMALL = 1024, LARGE = 2 ** 31
/** What always gives a whole number. */
const WHOLE = new Set(["str.indexOf", "str.lastIndexOf", "array.indexOf", "array.lastIndexOf"])

/**
 * Change the tree of a function's body: a counter and what is worked out from counters alone gets the type `i64`, and `real`
 * makes a number of it where one is needed. Beyond 2^53 a number in JavaScript is no longer exact, so a counter may only move by a
 * small step, or by another counter that does.
 */
function counters(tree) {
  const values = new Map(), other = new Set(), declared = new Set() // name -> what it is given; names that something else sets
  const give = (name, x) => { if (!values.has(name)) values.set(name, []); values.get(name).push(x) }
  const reads = (n, name) => n.k === "name" && n.v === name || n.a.some(x => reads(x, name))
  const collect = n => {
    if (n.k === "let") { declared.add(n.v); if (n.t === "f64" && n.a.length && !reads(n.a[0], n.v)) give(n.v, n.a[0]); else other.add(n.v) } // an argument has its own name again
    if (n.k === "set" && n.a[0].k === "name") give(n.a[0].v, n.a[1])
    if (n.k === "sets") for (let i = 0, half = n.a.length / 2; i < half; i++) if (n.a[i].k === "name") give(n.a[i].v, n.a[half + i])
    if (["for", "each", "sortby", "replace", "def"].includes(n.k)) n.a.forEach(x => x.k === "name" && other.add(x.v))
    if (["lend", "do", "take"].includes(n.k) && n.a[0].k === "name") other.add(n.a[0].v)
    if (n.k === "name" && n.hole) other.add(n.v)
    n.a.forEach(collect)
  }
  collect(tree)
  let all = new Set([...values.keys()].filter(x => declared.has(x) && !other.has(x)))

  /** The same as whole numbers, or undefined. */
  const whole = n => {
    if (n.t !== "f64") return
    if (n.k === "name") return all.has(n.v) ? node("name", n.v, "i64") : undefined
    if (n.k === "num") { const x = Number(n.v); return Number.isInteger(x) && Math.abs(x) <= LARGE && n.v !== "-0" ? node("int", String(x), "i64") : undefined }
    if (n.k === "length") return /^Vec<|^text$/.test(n.a[0].t) ? node("length", "", "i64", n.a) : node("int", "of", "i64", [n])
    if (n.k === "call" && WHOLE.has(n.v)) return node("int", "of", "i64", [n])
    if (n.k === "call" && ["plain", "sure"].includes(n.v)) return whole(n.a[0])
    if (n.k === "call" && n.v === "Math.floor" && n.a[0].k === "bin" && n.a[0].v === "/") {
      const [a, by] = n.a[0].a.map(whole)
      return a && by?.k === "int" && !by.a.length && Number(by.v) > 0 && Number(by.v) <= SMALL ? node("int", "/", "i64", [a, by]) : undefined
    }
    if (n.k === "bin" && ["+", "-", "*"].includes(n.v)) { const [a, b] = n.a.map(whole); return a && b ? node("int", n.v, "i64", [a, b]) : undefined }
    if (n.k === "cond") { const [a, b] = n.a.slice(1).map(whole); return a && b ? node("cond", "", "i64", [n.a[0], a, b]) : undefined }
  }
  const parts = n => (n.k === "cond" ? n.a.slice(1) : n.k === "int" && n.v !== "of" ? n.a : [])
  const names = n => (n.k === "name" ? [n.v] : parts(n).flatMap(names))
  const steps = n => (n.k === "int" && !n.a.length ? [Math.abs(Number(n.v))] : parts(n).flatMap(steps))
  const multiplies = n => n.k === "int" && n.v === "*" || parts(n).some(multiplies)
  /** The counters that say where in an array something is. */
  const pointing = () => {
    const out = new Set()
    const look = n => { const i = (n.k === "at" || n.k === "unit") && whole(n.a[1]); if (i) names(i).forEach(x => out.add(x)); n.a.forEach(look) }
    look(tree)
    return out
  }
  // Leave out what can't be a counter, until all the rest can.
  for (let before; before !== all.size;) {
    before = all.size
    const given = new Map([...all].map(x => [x, values.get(x).map(whole)])), points = pointing()
    // Those that move by small steps only, themselves and what they are given.
    // The middle of two is no further than one of them.
    const slow = new Set(all)
    for (let more = true; more;) {
      more = false
      for (const x of slow) if (given.get(x).some(v => !v || multiplies(v) || names(v).length > (v.v === "/" ? Number(v.a[1].v) : 1) || names(v).some(y => !slow.has(y)))) { slow.delete(x); more = true }
    }
    const fine = x => given.get(x).every(v => {
      if (!v) return false
      const used = names(v)
      if (used.length && steps(v).some(s => s > SMALL)) return false
      // `j += i` and `j = i * i`, for a position: past 2^53 the port stops.
      return slow.has(x) || points.has(x) && used.filter(y => y === x).length <= 1 && used.every(y => y === x || slow.has(y))
    })
    all = new Set([...all].filter(fine))
  }
  // Only those that point somewhere, and what they are given or compared with.
  const wanted = pointing()
  const beside = n => {
    if (n.k === "cmp") { const both = n.a.map(whole); if (both.every(Boolean)) { const used = both.flatMap(names); if (used.some(x => wanted.has(x))) used.forEach(x => wanted.add(x)) } }
    n.a.forEach(beside)
  }
  for (let before; before !== wanted.size;) {
    before = wanted.size
    for (const x of [...wanted]) for (const v of values.get(x)) names(whole(v)).forEach(y => wanted.add(y))
    beside(tree)
  }
  if (!wanted.size) return tree
  all = wanted

  const counts = n => { const x = whole(n); return x && names(x).length ? inside(x) : undefined }
  const change = n => {
    if (n.k === "let" && all.has(n.v)) return node("let", n.v, "i64", [inside(whole(n.a[0]))])
    if (n.k === "set" && n.a[0].k === "name" && all.has(n.a[0].v)) return node("set", "", "i64", n.a.map(x => inside(whole(x))))
    if (n.k === "sets") {
      const half = n.a.length / 2, ours = i => n.a[i % half].k === "name" && all.has(n.a[i % half].v)
      return { ...n, a: n.a.map((x, i) => (ours(i) ? inside(whole(x)) : change(x))) }
    }
    if (n.k === "cmp") { const both = n.a.map(whole); if (both.every(Boolean) && both.some(x => names(x).length)) return { ...n, a: both.map(inside) } }
    if (n.k === "at" && n.a[0].t.startsWith("Vec<") || n.k === "unit") { const i = counts(n.a[1]); if (i) return { ...n, a: [change(n.a[0]), i] } }
    if (n.k === "name" || n.k === "bin") { const x = counts(n); if (x) return node("real", "", "f64", [x]) }
    return { ...n, a: n.a.map(change) }
  }
  /** What a whole number is made of may have ordinary parts. */
  const inside = n => (n.k === "cond" ? { ...n, a: [change(n.a[0]), inside(n.a[1]), inside(n.a[2])] } : n.k === "length" || n.v === "of" ? { ...n, a: n.a.map(change) } : { ...n, a: n.a.map(inside) })
  return change(tree)
}

module.exports = { counters }
