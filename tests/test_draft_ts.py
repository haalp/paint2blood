"""End-to-end tests of `draft` on TypeScript: python3 -m unittest discover tests. They need blood and node on PATH."""
import json, pathlib, re, shutil, subprocess, tempfile, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Every function here must be drafted and match, whatever Blood would do by itself.
FINE = r'''
const HEX = "0123456789abcdef"
const WEIGHTS = [3, 1, 4, 1, 5]
const NAMES = new Map([["a", "first"], ["b", "second"], ["a", "last"]])
const CODES: Record<string, number> = { "0": 7, a: 1, "-": 2 }
const SPACE = /\s/

export function remainder(a: number, b: number): number { return a % b + -a % 7 }
export function bits(a: number, b: number): number { return ((a & b) ^ (a | 5)) + (~b) + (a << 3) - (b >> 1) + (a >>> 28) }
export function wrapped(a: number): number { return Math.imul(a, 0x9e3779b1) + (a * 4294967296.5 | 0) + Math.clz32(a) }
export function roundings(x: number): string { return [Math.round(x), Math.floor(x), Math.ceil(x), Math.trunc(x), Math.sign(x), Math.round(-x / 8)].join(" ") }
export function zeros(x: number): string { return `${1 / (x * 0)} ${1 / Math.round(-0.2 * Math.abs(x) / 1000)} ${-0} ${0 / (x - x)}` }
export function shown(x: number, y: number): string { return `${x / 3}|${x * 1e19}|${y / 1e9}|${x * 1e21}|` + y + x / 1e5 }
export function fixed(x: number): string { return x.toFixed(2) + " " + x.toFixed() + " " + (Math.trunc(x) / 8).toFixed(2) + " " + Math.trunc(x).toString(16) + Math.trunc(x).toString(2) }
export function powers(x: number): number { return Math.trunc(x / 40) ** 2 + 2 ** 10 + Math.pow(Math.trunc(x / 100), 3) }
export function largest(xs: number[]): number { return Math.max(...xs, 1) + Math.min(3, xs.length) }
export function limits(xs: number[]): string { return `${Math.max(...xs)} ${Math.min(...xs)}` }

export function units(s: string): number { let sum = s.length; for (let i = 0; i < s.length; i++) sum = (sum * 31 + s.charCodeAt(i)) % 65521; return sum }
export function points(s: string): string { let out = ""; for (const c of s) out += (c.codePointAt(0) ?? 0).toString(36) + "."; return out }
export function backwards(s: string): string { return [...s].reverse().join("") + s.split("").length }
export function halves(s: string): string { let out = ""; for (let i = 0; i < s.length; i++) out += s[i]; return out + s.charAt(0).charCodeAt(0) }
export function pieces(s: string, i: number): string { return `${s.slice(1, -1).length},${s.substring(3, 1).length},${s.slice(-2).length},${s.substring(i).length}` }
export function searches(s: string, t: string): string { return [s.indexOf(t), s.lastIndexOf(t), s.indexOf("a", 2)].join() + s.includes(t) + s.startsWith(t) + s.endsWith("e") }
export function cases(s: string): string { return s.toUpperCase() + "/" + s.toLowerCase() + "/" + s.trim() + "|" + s.trimStart() + "|" + s.trimEnd() + "|" }
export function capital(s: string): string { return s.charAt(0).toUpperCase() + s.slice(1).toLowerCase() }
export function padded(s: string, n: number): string { return s.padStart(n / 100, "ab") + s.padEnd(12) + "-".repeat(3) }
export function numbers(s: string): string { return `${parseInt(s)} ${parseFloat(s)} ${Number(s)} ${parseInt(s, 16)}` }
export function ordered(a: string, b: string): number { return a < b ? -1 : a > b ? 1 : 0 }
export function swapped(s: string): string { return s.replace("a", "$$").replaceAll(" ", "_").split("_").join("$") }
export function sameEnds(s: string): boolean { for (let i = 0, j = s.length - 1; i < j; i++, j--) if (s[i] !== s[j]) return false; return true }
export function digits(s: string): number { let n = 0; for (let i = 0; i < s.length; i++) { if (s[i] >= "0" && s[i] <= "9") n = n * 10 + Number(s[i]) } return n }
export function past(s: string): string { return (s[2] ?? "none") === "c" ? "yes" : s[3] === undefined ? "short" : "no" }

export function squeezed(s: string): string { return SPACE.test(s) + s.replace(/\s+/g, " ").replace(/^-|-$/g, "") }
export function snake(s: string): string { return s.replace(/([a-z])([A-Z])/g, "$1_$2").replace(/[^a-z0-9_]/gi, m => `<${m.length}>`).toLowerCase() }
export function matched(s: string): string { return `${/^\d+(?:\.\d{1,3})?$/.test(s)} ${s.search(/[aeiou]{1,2}?/)} ${(s.match(/\w+|\$/g) || []).length} ${s.split(/[,\s]/).length} ${/\bab/i.test(s)}` }

export function framed(s: string, open: string): string {
  if (s.includes("b")) s = s.replaceAll("b", `${open}b`)
  s = s.replace(/\r?\n/g, m => open + m + open.length).replace(/[a-c]+/, m => m.toUpperCase())
  return open + s + open
}
export function breaks(s: string): string { return s.replace(/\s+/g, m => `<${m}>`) + s.split(/\s/).length + (s.match(/[0-9,]+/g) ?? ["none"]).join(";") + s.replace(/(a)|(\d)/g, "[$1$2]") }
export function around(s: string, n: number): string { const at = Math.trunc(n) % 9; return s.slice(at) + "|" + s.substring(at, 4) + "|" + s.charAt(at) + "|" + (s[at] ?? "none") + "|" + s.slice(-at, -1).toUpperCase() }
export function places(s: string, t: string, n: number): string { const at = Math.trunc(n) % 9; return [s.indexOf(t, at), s.indexOf("", at)].join() + s.startsWith(t, at) + s.endsWith(t, at) + s.charCodeAt(at) + s.length }
export function without(s: string, cut: string[]): string {
  let end = s.length, from = 0
  while (end > 0 && (cut.includes(s[end - 1]) || /\s/.test(s[end - 1]))) end--
  while (from < end && /[^a-z]/.test(s[from])) from++
  return s.substring(from, end)
}
export function away(a: string, b: string): number {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const next = [i]
    for (let j = 1; j <= b.length; j++) next.push(Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)))
    row = next
  }
  return row[b.length]
}
export function wide(n: number): string { const s = "ab\u{1fa78}\u00e7\t\n9".repeat(Math.abs(Math.trunc(n)) % 40); return s.trim().toUpperCase() + s.indexOf("\t", 30) + s.padEnd(20, "xyz").length + s.replace(/\t\n/g, "").slice(3, 90).length }
export function queue(xs: string[]): string { const all = xs.slice(); const a = all.shift(), b = all.pop(); all.unshift("x"); return `${a ?? "no"} ${b ?? "no"} ${all.join("+")}` }

export function chosen(n: number): string {
  switch (Math.trunc(n) % 5) {
    case 0: return "zero"
    case 1:
    case -1: {
      const s = "one"
      return s + n
    }
    case 2: n += 100; break
    default: n = -n
  }
  return String(n)
}
export function clauses(n: number): number {
  let total = 0
  for (let i = 0; i < n % 50; i++) {
    if (i % 3 === 0) continue
    if (i > 40) break
    total += i
  }
  let k = 5
  do { k--; if (k === 2) continue; total += k } while (k > 0)
  while (k++ < 4) total *= 2
  return total + k
}
export function shadow(x: number): number {
  let y = x
  { const y = x * 2; if (y > 10) { const x = y + 1; return x } }
  for (let x = 0; x < 3; x++) y += x
  return x + y
}
export function steps(n: number): string {
  const xs = [1, 2, 3, 4]
  let i = 0
  xs[i++] = n
  xs[i] += xs[i + 1]
  const last = xs.pop()
  const first = xs.shift() ?? 0
  xs.push(first, 9)
  xs.unshift(n)
  let a = 1, b = 2;
  [a, b] = [b, a + b];
  [xs[0], xs[1]] = [xs[1], xs[0]]
  return xs.join("+") + a + b + i + (last === undefined ? 0 : last)
}
export function truthy(n: number, s: string, xs: number[]): string {
  return String(n || 5) + (s && "some") + (xs.length ? 1 : 0) + (!s ? "empty" : "") + (n > 3 && s.length > 2)
}
export function optional(a?: number, b?: string | null): string {
  if (a === undefined) return b ?? "nothing"
  if (b == null) return "null" + a
  return b + (a > 0 ? a : -a)
}
export function either(a?: number): number | undefined { return a === undefined ? undefined : a > 0 ? a : undefined }
export function failing(n: number): number {
  if (n < -500) throw new RangeError("low")
  if (n > 500) throw new TypeError(`high ${n}`)
  if (n === 0) throw new Error()
  return n
}

export function callbacks(xs: number[]): string {
  const big = xs.map((x, i) => x * i).filter(x => x > 10)
  const sum = xs.reduce((a, b) => a + b, 0)
  const near = xs.find(x => x < 0), at = xs.findIndex(x => x > 5)
  let seen = 0
  xs.forEach((x, i) => { if (x > i) seen += 1 })
  return `${big.length} ${sum} ${near ?? 0} ${at} ${xs.some(x => x > 900)} ${xs.every(x => x > -900)} ${seen}`
}
export function folded(xs: number[]): number { return xs.reduce((a, b) => (a > b ? a : b)) }
export function sorted(xs: number[]): string { return [...xs].sort().join(" ") + xs.slice().sort((a, b) => b - a).join(" ") + [3, 20, 100].sort().join() }
export function words(s: string): string { return s.split(" ").map(w => { if (w === "") return "?"; const n = w.length; return w + n }).sort().join("-") }
export function byLength(xs: string[]): string { return xs.slice().sort((a, b) => a.length - b.length).join("|") + xs.includes("a") + xs.indexOf("abc") }
export function table(n: number): number {
  const size = Math.abs(Math.trunc(n)) % 6 + 1
  const rows: number[][] = Array.from({ length: size }, () => new Array(size).fill(0))
  for (let i = 0; i < size; i++) for (let j = 0; j < size; j++) rows[i][j] = i * j + (i > 0 ? rows[i - 1][j] : 1)
  return rows.flat().length + rows[size - 1][size - 1] + rows.length
}
export function triangle(n: number): number[] {
  const rows: number[][] = [[1]]
  for (let i = 1; i < Math.abs(n) % 9; i++) {
    const last = rows[i - 1]
    const next: number[] = []
    for (let j = 0; j <= last.length; j++) next.push(j === 0 || j === last.length ? 1 : last[j - 1] + last[j])
    rows.push(next)
  }
  return rows[rows.length - 1]
}
export function missing(xs: number[]): boolean { return xs[3] === undefined || xs[4] > 0 }
export function beyond(xs: number[]): string { let best = xs[0]; let n = 0; for (const x of xs) { if (x > best) { best = x; n++ } } return best > 5 ? "big" + n : "small" }
export function ragged(xs: number[][]): number { return xs[1][0] > 0 ? 1 : 2 }
export function sieve(n: number): number {
  const size = Math.trunc(Math.abs(n)) + 2, prime = new Array(size).fill(true)
  let count = 0
  for (let i = 2; i < size; i++) { if (!prime[i]) continue; count++; for (let j = i * i; j < size; j += i) prime[j] = false }
  return count
}
export function spread(xs: number[], ys: number[]): number[] { const all = [0, ...xs, 1, ...ys]; all.splice(1, 2, 7); all.reverse(); return all.concat([5], ys).slice(-6) }

export function constants(n: number): string { return HEX[n] ?? NAMES.get("a") + "!" + WEIGHTS[1] + Math.PI + Number.MAX_SAFE_INTEGER }
export function looked(s: string): string { return `${NAMES.get(s)} ${CODES[s] ?? 0} ${NAMES.has(s)}` }
const scaled = (n: number, by = 3, offset?: number) => n * by + (offset ?? 1)
export function defaults(n: number): number { return scaled(n) + scaled(n, 2) + scaled(n, 2, 5) }
export const twice = (s: string): string => quoted(quoted(s))
function quoted(s: string): string { return `"${s}\\{$` + '"}' }
export function fib(n: number): number { return n % 15 < 2 ? 1 : fib(Math.trunc(n % 15) - 1) + fib(Math.trunc(n % 15) - 2) }
export function reduced(xs: number[]): number { return xs.reduce(add, 0) }
function add(a: number, b: number): number { return a + b }

export function seen(xs: number[], y: number): string { const s = new Set(xs); s.add(y); s.add(-0); s.delete(1); return `${s.size} ${s.has(0)} ${s.has(NaN)} ${[...s].join()} ${1 / ([...s][s.size - 1] || 1)}` }
export function letters(s: string): string { const all = new Set([...s]); let out = ""; for (const c of all) out += c; all.clear(); return out + all.size + Array.from(new Set([s, "a", s])).length }
export function tally(ws: string[]): Record<string, number> { const o: Record<string, number> = {}; for (const w of ws) o[w] = (o[w] ?? 0) + 1; return o }
export function counted(s: string): string { const o: { [k: string]: number } = {}; for (const c of [...s]) { if (c in o) o[c]++; else o[c] = 1 } let out = ""; for (const [k, v] of Object.entries(o)) out += k + v; return out + Object.keys(o).join() + Object.values(o).join() }
export function keyed(ns: number[]): string { const o: Record<string, number> = {}; for (const n of ns) o[Math.trunc(n) % 12] = n; delete o["3"]; o["b"] = 1; o["01"] = 2; o["a"] = 3; o[-1] = 4; return Object.keys(o).join("|") + (o["zz"] === undefined) + o.b }
export function mapped(ns: number[]): string { const m = new Map<number, string>(); for (const n of ns) { m.set(Math.trunc(n) % 5, "v" + n) } m.set(NaN, "nan"); m.delete(2); let out = ""; for (const [k, v] of m) out += `${k}=${v};`; return out + m.size + (m.get(NaN) ?? "no") + m.has(-0) + [...m.keys()].length + [...m.values()].join() }
export function firsts(ws: string[]): Map<string, number> { const m = new Map<string, number>(); ws.forEach((w, i) => { if (!m.has(w)) m.set(w, i) }); return m }
export function look(m: Map<string, number>, o: Record<string, string>, k: string): string { return `${m.get(k) ?? -1} ${o[k] ?? "none"} ${m.size}` }
export function grid(n: number, m: number): number[][] { const size = Math.abs(Math.trunc(n)) % 7; const out: number[][] = new Array(size); for (let i = 0; i < size; i++) { const row: number[] = Array(i + 1); for (let j = 0; j <= i; j++) row[j] = i * j + m; out[i] = row } return out }
export function ends(xs: number[]): [number, string] { return [xs.length, xs.join()] }
export function moved(ps: [number, number][], by: [number, boolean]): number[] { const out: number[] = []; for (const [x, y] of ps) out.push(x + by[0], by[1] ? y : -y); return out }
export interface Point { x: number; y?: number; name: string }
export function far(p: Point, q: Point, { scale = 2, label }: { scale?: number; label: string }): string { return `${(p.x - q.x) * scale}${label}${p.name.length > 1 ? String(p.y ?? 7) : q.name}` }
export function middle(p: Point, x: number): Point { if (x > 3) return { x, name: p.name }
  return { name: "m" + x, x: p.x / 2, y: x } }
function total(...xs: number[]): number { let t = 0; for (const x of xs) t += x; return t }
export function sums(a: number, b: number): number { return total(a, b, 3) + total() }
export function second(xs: string[]): string | undefined { return xs[1] }
export function pairs(n: number): string[] { const out: string[] = []; const go = (s: string, a: number, b: number) => { if (a === n && b === n) { out.push(s); return } if (a < n && s.length < 12) go(s + "(", a + 1, b); if (b < a) go(s + ")", a, b + 1) }; go("", 0, 0); return out }
export function chosenOf(n: number, k: number): number[][] {
  const all: number[][] = [], now: number[] = [], most = Math.min(Math.abs(Math.trunc(n)) % 7, 6)
  function walk(from: number, left: number): number[][] {
    if (left === 0) { all.push(now.slice()); return all }
    for (let i = from; i <= most; i++) { now.push(i); walk(i + 1, left - 1); now.pop() }
    return all
  }
  return walk(1, Math.abs(Math.trunc(k)) % 4)
}
export function steppedBy(n: number): string { let count = 0, text = ""; const bump = (by: number): number => { count += by; text += `${by};`; return count }; const twice = (x: number) => { bump(x); bump(x * 2) }; const a = bump(2); twice(n); for (let i = 0; i < 3; i++) twice(i); return `${a} ${count} ${text}` }
export function helped(s: string, t: string): string { const mark = (x: string) => x === t ? "[" + x + "]" : x; const isVowel = (c: string): boolean => "aeiou".includes(c); let out = ""; for (const c of s) out += isVowel(c) ? mark(c) : mark(c) + s.length; return out + mark(t) }
export function hoisted(n: number): number { return down(Math.trunc(n) % 9); function down(x: number): number { return x <= 0 ? 0 : x + down(x - 1) } }
export function invertit(obj: Record<string, string>): Record<string, string> { const result = {} as Record<string, string>; const keys = Object.keys(obj); for (let i = 0; i < keys.length; i++) { const key = keys[i]; const value = obj[key]; result[value] = key } return result }
export function picked(xs: number[], f: (x: number, i: number, all: number[]) => boolean): number[] { return xs.filter(f).concat(xs.filter((x, i, all) => !f(x, i, all) && all.length > 3)) }
export function named(xs: number[], f: (x: number) => PropertyKey): Record<string, number[]> { const o: Record<string, number[]> = {}; for (const x of xs) { const k = f(x); if (!Object.hasOwn(o, k)) o[k] = []; o[k].push(x) } return o }
export function countsBy(xs: number[], f: (x: number, i: number) => string): string { const o: Record<string, number> = {}; for (let i = 0; i < xs.length; i++) { const k = f(xs[i], i), n = o[k]; if (typeof n === "number") o[k] = n + 1; else o[k] = 1 } return Object.keys(o).join() }
export function reducedBy(xs: number[], f: (a: number, x: number, i: number) => number, start: number): number { let t = start; for (let i = 0; i < xs.length; i++) t = f(t, xs[i], i); return xs.reduce(f, start) + t }
export function sameWords(ws: string[], f: (a: string, b: string) => boolean): number { let n = 0; for (const a of ws) for (const b of ws) if (f(a, b)) n++; return n + 0 }
export function bestBy(xs: number[], f: (x: number) => number): number | undefined { let at; let top = -Infinity; for (const x of xs) { const v = f(x); if (v > top) { top = v; at = x } } return at }
export function chunkedBy(xs: number[], f: (x: number) => unknown): number[][] { const out: number[][] = []; let last: unknown; for (const x of xs) { const k = f(x); if (k !== last) out.push([x]); else out[out.length - 1].push(x); last = k } return out }
export function overMap(m: Map<string, number>, s: Set<string>, f: (v: number, k: string) => boolean): Set<string> { const out = new Set<string>(); for (const [k, v] of m) if (f(v, k)) out.add(k); for (const x of s) out.delete(x); return out }
export function halvesBy(xs: number[], f: (x: number) => boolean): [number[], number[]] { const a: number[] = [], b: number[] = []; for (const x of xs) if (f(x)) a.push(x); else b.push(x); return [a, b] }
export function filledIn(xs: number[], v: number, from = 0): number[] { for (let i = Math.max(0, Math.trunc(from)); i < xs.length; i++) xs[i] = v; return xs }
export function takenOut(xs: number[], f: (x: number) => boolean): number[] { const out: number[] = []; let k = 0; for (let i = 0; i < xs.length; i++) { if (f(xs[i])) { out.push(xs[i]); continue } if (!Object.hasOwn(xs, i)) { delete xs[k++]; continue } xs[k++] = xs[i] } xs.length = k; return out }
export function sortIt(xs: number[]): void { split(xs, 0, xs.length - 1) }
function split(xs: number[], from: number, to: number): void { if (from >= to) return; const p = xs[to]; let i = from; for (let j = from; j < to; j++) { if (xs[j] < p) { exchange(xs, i, j); i++ } } exchange(xs, i, to); split(xs, from, i - 1); split(xs, i + 1, to) }
export function exchange(xs: number[], i: number, j: number) { if (i < 0 || j < 0 || i >= xs.length || j >= xs.length || !Number.isInteger(i) || !Number.isInteger(j)) return; const t = xs[i]; xs[i] = xs[j]; xs[j] = t }
export function tidy(xs: number[]): string { const ys = xs.slice(); sortIt(ys); exchange(ys, 0, 0); return ys.length + "a" }
export function addWord(m: Map<string, number>, w: string): number { m.set(w, (m.get(w) ?? 0) + 1); return m.size }
export function spreadOut(g: number[][], v: number): void { for (let i = 0; i < g.length; i++) { g[i].push(v); if (g[i].length > 3) g[i] = [v] } }
export function turned(xs: string[]): string[] { xs.reverse(); xs.push("end"); return xs }
const BLACK: [number, number] = [0, 1]
export function shade(n: number): [number, number] { return n > 3 ? BLACK : [n, -0] }
'''

# None of these has a sure translation. Each comes with the reason that must be given.
# Generic functions, taken for one type, and functions with any number of arguments.
OPEN = r'''
export function largest<T extends number | string>(xs: readonly T[], first: T): T {
  let best = first
  for (const x of xs) if (x > best) best = x
  return best
}

export function compactly<
  T
>(xs: readonly T[], drop: T): T[] {
  const out: T[] = []
  for (const x of xs) {
    if (x !== drop) out.push(x)
  }
  return out
}

export const size = <A extends readonly unknown[]>(xs: A): number => xs.length + 1

export function named<K extends PropertyKey>(key: K): K { return key }

export function together(first: number, ...rest: number[]): number {
  let total = first
  for (const x of rest) total = total * 2 + x
  return total + rest.length
}

export function lowest<T extends number>(xs: readonly T[], or: T): T {
  const go = (i: number): T => { return i < xs.length ? xs[i] : or }
  let best = or
  for (let i = 0; i < xs.length; i++) if (go(i) < best) best = go(i)
  return best
}
'''

# What a constraint leaves open is refused.
CLOSED = '''
export function first<T extends { id: number }>(x: T): number { return x.id }
export function read<T, K extends keyof T>(x: T, key: K): T[K] { return x[key] }
'''

# A function that gives back a function takes the arguments of both in a port.
BOTH = r'''
type Paint = (text: string) => string
export const plus = (a: number) => (b: number) => a + b
export function colour(r: number, g: number): Paint {
  const head = `<${r},${g}>`
  return text => head + text
}
export function times<T extends number>(n: T): (xs: readonly T[]) => number[] {
  function eager(xs: readonly T[]): number[] { return xs.map(x => x * n) }
  const lazy = (x: number) => x
  return both(eager, lazy)
}
function both<F extends (x: any) => any>(f: F, lazy: unknown): F {
  return Object.assign(f, { lazy })
}
export function calls(a: number): number { return plus(a)(3) }
export const multi = (
  sep: string,
) => (
  a: string,
  b: string,
): string => {
  return a + sep + b
}
export function without(...gone: number[]): (xs: number[]) => number[] { return xs => xs.filter(x => !gone.includes(x)) }
export function most(xs: number[]): number
export function most(xs: number[], or: number): number
export function most(xs: number[], or = 0): number { let m = or; for (const x of xs) if (x > m) m = x; return m }
export function useMost(xs: number[]): number { return most(xs) + most(xs, 3) }
export function gone(...all: number[]): (xs: number[]) => number[] { return xs => dropAll(xs, ...all) }
function dropAll(xs: number[], ...all: number[]): number[] { return xs.filter(x => !all.includes(x)) }
export function around(xs: number[], ys: number[]): number[] { return dropAll(xs, 1, ...ys, xs[0] ?? 0, ...xs.slice(3)) }
export function glued(by?: string): (xs: number[]) => string { return xs => xs.join(by) }
function firstFrom(xs: number[], f: (x: number, i: number) => boolean): number { return xs.findIndex((x, i) => f(x, i)) }
export function from(f: (x: number, i: number) => boolean): (xs: number[]) => number { return xs => firstFrom(xs, (x, i) => f(x, i)) }
'''

# A method takes its object as `this`, and gives it back when it changes it.
CLASSES = r'''
export class Stack<T> {
  private items: T[] = []
  private readonly most = 5
  constructor(private limit: number = 9, first?: T) { if (first !== undefined) this.items.push(first) }
  get size(): number { return this.items.length }
  isEmpty(): boolean { return this.size === 0 }
  push(x: T): this { if (this.size >= this.limit) throw new RangeError("full"); this.items.push(x); return this }
  pop(): T | undefined { return this.items.pop() }
  addAll(xs: T[]): number { for (const x of xs) { if (this.size < this.most) this.push(x) } return this.size }
  clear() { this.items = [] }
  drain(): T[] { const out: T[] = []; while (!this.isEmpty()) { const x = this.pop(); if (x !== undefined) out.push(x) } return out }
  static twice(n: number): number { return n * 2 }
}
export class Counter {
  counts = new Map<string, number>()
  total = 0
  last?: string
  add(word: string, by: number = 1): number { this.counts.set(word, (this.counts.get(word) ?? 0) + by); this.total += by; this.last = word; return this.total }
  most(): string { let best = "", n = -Infinity; for (const [k, v] of this.counts) if (v > n) { n = v; best = k } return best }
  latest(): string { return this.last ?? "none" }
}
export class Point { constructor(public x: number, public y: number) {} 
  move(dx: number, dy: number): void { this.x += dx; this.y += dy }
  length(): number { return Math.sqrt(this.x * this.x + this.y * this.y) }
  scale(by: number): Point { return new Point(this.x * by, this.y * by) } }
export class Bag {
  private xs: number[]
  other: number[]
  constructor(xs: number[]) { this.xs = xs; this.other = xs.slice() }
  put(x: number): number[] { this.xs.push(x); return this.xs }
  both(x: number): void { this.xs.push(x); this.other.push(x) } // two fields that could be the same array
  sum(): number { return this.xs.reduce((a, b) => a + b, 0) }
  swap(): void { [this.xs, this.other] = [this.other, this.xs] }
}
export class Late { private n: number; constructor(n: number) { if (n > 3) { this.n = n } else { this.n = 0; } } get(): number { return this.n } }
export class Base { protected a = 1; up(): number { return ++this.a } }
export class More extends Base { up(): number { return super.up() + 1 } }
export class Hidden { #n = 1; next(): number { return this.#n++ } }
export class Leaky { xs: number[] = []; own(): number[] { return this.xs } push(xs: number[]): number { for (const x of xs) this.xs.push(x); return this.xs.length } }
export class Closed { private xs: number[] = []; push(xs: number[]): number { for (const x of xs) this.xs.push(x); return this.xs.length }
  later(): () => number { return () => this.xs.length } whole(): number { return JSON.stringify(this).length } }
export class Sets {
  private head: number[] = [0, 1, 2]
  private n: number = 0
  find(i: number): number { this.n++; if (i < 0 || i >= this.head.length || !Number.isInteger(i)) return -1; if (this.head[i] !== i && this.n < 20) { this.head[i] = this.find(this.head[i]) } return this.head[i] }
  same(a: number, b: number): boolean { return this.find(a) === this.find(b) }
  mix(a: number): number { return this.n + this.find(a) } // n is read before the call
  mixed(a: number): number { return this.find(a) + this.n }
  many(): number[] { return [this.find(0), this.n, this.find(1)] }
  loop(): number { let k = 0; while (this.find(k) >= 0 && k < 5) k++; return k }
}
function grow(xs: number[]): number { xs.push(xs.length); return xs.length }
export function sums(n: number): number { const xs = [n]; return grow(xs) * grow(xs) - grow(xs) }
export function last(n: number): number { const xs = [n]; const m = grow(xs); return m }
export function reads(n: number): number { const xs = [n]; return xs.length + grow(xs) }
export function shortcut(n: number): number { const xs = [n]; const b = n > 3 && grow(xs) > 1; return b ? xs.length : -1 }
export abstract class Tree<T> {
  protected heap: T[]
  protected compare: (a: T, b: T) => boolean
  key: (a: T) => number = a => 1
  constructor(compare: (a: T, b: T) => boolean) { this.heap = []; this.compare = compare }
  put(x: T): void { this.heap.push(x); if (this.heap.length > 1 && this.compare(x, this.heap[0])) this.heap.reverse() }
  first(): boolean { return this.heap.length > 1 && this.compare(this.heap[0], this.heap[1]) }
}
'''

# Objects that lead to their own type, and objects in arrays: every name for one stays that.
LINKS = r'''
class Link<T> { constructor(public value: T, public next?: Link<T>) {} }
export class Chain<T> {
  private head?: Link<T>
  private size = 0
  push(value: T): void { this.head = new Link(value, this.head); this.size++ }
  pop(): T | undefined { const top = this.head; if (!top) return undefined; this.head = top.next; this.size--; return top.value }
  last(): T { let at = this.head!; while (at.next) at = at.next; return at.value } // a TypeError for an empty one
  reverse(): void { let done: Link<T> | undefined; let at = this.head; while (at) { const next = at.next; at.next = done; done = at; at = next } this.head = done }
  drop(value: T): boolean {
    let at = this.head, before: Link<T> | undefined
    while (at && at.value !== value) { before = at; at = at.next }
    if (!at) return false
    if (before) before.next = at.next
    else this.head = at.next
    this.size--
    return true
  }
  items(): T[] { const out: T[] = []; for (let at = this.head; at; at = at.next) out.push(at.value); return out }
}
export class Pair { left = new Chain<number>(); right: Chain<number>; constructor() { this.right = this.left } // both are the same one
  add(n: number): number { this.left.push(n); return this.right.items().length }
}
interface Node { key: number; left: Node | null; right: Node | null }
export function insert(root: Node | null, key: number): Node {
  if (!root) return { key, left: null, right: null }
  if (key < root.key) root.left = insert(root.left, key)
  else root.right = insert(root.right, key)
  return root
}
export function height(root: Node | null): number { return root ? 1 + Math.max(height(root.left), height(root.right)) : 0 }
export function inOrder(root: Node | null): number[] { const out: number[] = []; const visit = (n: Node | null, to: number[] = out): void => { if (!n) return; visit(n.left, to); to.push(n.key); visit(n.right, to) }; visit(root); return out }
export function mirrored(root: Node | null): Node | null { if (!root) return null; return { key: root.key, left: mirrored(root.right), right: mirrored(root.left) } }
export function knot(root: Node): Node { root.left = root; return root } // leads back to itself
class Letter { next: Record<string, Letter> = {}; ends = false }
export class Words {
  private root = new Letter()
  add(word: string): this { let at = this.root; for (const c of word) { if (!at.next[c]) at.next[c] = new Letter(); at = at.next[c] } at.ends = true; return this }
  has(word: string): boolean { let at = this.root; for (const c of word) { if (!at.next[c]) return false; at = at.next[c] } return at.ends }
}
'''

OBJECTS = r'''
export interface Item { name: string; price: number; tags?: string[] }
export type Tree = { value: number; children: Tree[] }
type Cell<T> = { value: T; next: Cell<T> | null }
export class Edge { a: number = 0; b = 0; readonly kind = "edge"; constructor(a: number, b: number) { this.a = a; this.b = b } length(): number { return Math.abs(this.a - this.b) } get low(): number { return Math.min(this.a, this.b) } flip(): this { [this.a, this.b] = [this.b, this.a]; return this } }
export function total(xs: Item[]): number { return xs.reduce((s, x) => s + x.price, 0) }
export function names(xs: Item[]): string[] { return xs.filter(x => x.price > 1).map(x => x.name) }
export function dearest(xs: Item[]): Item | undefined { let best: Item | undefined; for (const x of xs) if (!best || x.price > best.price) best = x; return best }
export function raised(xs: Item[], by: number): Item[] { return xs.map(x => ({ ...x, price: x.price + by })) }
export function raise(xs: Item[], by: number): void { for (const x of xs) x.price += by }
export function twice(x: Item): Item[] { const y = x; y.price++; return [x, y] } // both are the same one
export function first(xs: Item[]): string { const x = xs[0]; if (!x) return "none"; xs.push(x); xs[xs.length - 1].name += "!"; return xs[0].name }
export function tagged(xs: Item[], tag: string): number { let n = 0; for (const x of xs) { x.tags?.push(tag); n += x.tags?.length ?? 0 } return n }
export function depth(t: Tree): number { let most = 0; for (const c of t.children) most = Math.max(most, depth(c)); return most + 1 }
export function sum(t: Tree): number { return t.value + t.children.reduce((s, c) => s + sum(c), 0) }
export function grow(t: Tree, v: number): Tree { t.children.push({ value: v, children: [] }); return t }
export function flat(t: Tree): number[] { const out: number[] = []; const walk = (n: Tree) => { out.push(n.value); n.children.forEach(walk) }; walk(t); return out }
export function reversed(c: Cell<number> | null): Cell<number> | null { let done: Cell<number> | null = null; while (c) { const next: Cell<number> | null = c.next; c.next = done; done = c; c = next } return done }
export function third(c: Cell<number> | null): number { return c?.next?.next?.value ?? -1 }
export function sortEdges(es: Edge[]): number { es.sort((x, y) => x.length() - y.length()); return es.length ? es[0].low : 0 }
export function flips(es: Edge[]): number { let s = 0; for (const e of es) s += e.flip().a; return s }
export function same(xs: Item[], i: number): boolean { const x = xs[Math.floor(Math.abs(i)) % xs.length]; return xs.indexOf(x) >= 0 && x === xs[0] }
export function byName(xs: Item[]): Record<string, Item> { const out: Record<string, Item> = {}; for (const x of xs) out[x.name] = x; return out }
export function made(n: number): Edge[] { const out: Edge[] = []; for (let i = 0; i < Math.abs(n) % 5; i++) out.push(new Edge(i, n)); return out }
export function swapTags(a: Item, b: Item): void { const t = a.tags; a.tags = b.tags; b.tags = t }
export function shared(a: Item, b: Item): number { a.tags = b.tags; a.tags?.push("x"); return b.tags?.length ?? 0 } // one array in two objects
export function order(x: Item): number { return x.price + bump(x) + x.price } // read before and after it changes
function bump(x: Item): number { x.price += 1; return x.price }
export function pairs(xs: Item[]): [Item, number][] { return xs.map((x, i) => [x, i]) }
export function tagCount(x: Item): number { return x.tags ? x.tags.length : 0 }
export function viaTags(xs: Item[]): number { let n = 0; for (const x of xs) { x.price++; n += tagCount(x) } return n }
export function through(x: { xs: number[] }): number { const c = x.xs; c.push(1); return c.length } // changes what it was given by another name
'''

# What is inherited works on an object of the class itself, with that class's methods.
# Methods that count on what the others leave behind, or that a place given to them is there.
MADE = r'''
export class Heap<T> {
  private items: T[] = []
  constructor(private before: (a: T, b: T) => boolean) {}
  private right(child: number, parent: number): boolean { return this.before(this.items[parent], this.items[child]) }
  protected swap(a: number, b: number): void { [this.items[a], this.items[b]] = [this.items[b], this.items[a]] }
  private up(at: number = this.items.length - 1): void {
    while (at > 0) { const parent = Math.floor((at - 1) / 2); if (this.right(at, parent)) break; this.swap(parent, at); at = parent }
  }
  push(x: T): void { this.items.push(x); this.up() }
  size(): number { return this.items.length }
}
export class Groups {
  private head: number[]
  constructor(n: number) { this.head = Array.from({ length: n }, (_, i) => i) }
  find(x: number): number { if (this.head[x] !== x) this.head[x] = this.find(this.head[x]); return this.head[x] }
  join(a: number, b: number): void { this.head[this.find(a)] = this.find(b) }
}
'''

# Objects that change in a copy of the function's own, and those that have another name somewhere.
PLACES = r'''
export class Stack { private xs: number[] = []; private n = 0; constructor(private limit = 5) {}
  push(x: number): void { if (this.size() >= this.limit) throw new Error("full"); this.xs.push(x); this.n++ } pop(): number | undefined { const x = this.xs.pop(); if (x !== undefined) this.n--; return x }
  size(): number { return this.xs.length } swap(i: number): void { [this.xs[0], this.xs[i]] = [this.xs[i], this.xs[0]] } twice(x: number): this { this.push(x); this.push(this.xs[0] + x); return this } }
export function use(n: number): number { const s = new Stack(n); s.push(n); s.push(2); s.twice(3); return s.size() + s.pop()! }
export interface Box { xs: number[]; ys: number[]; g: number[][]; m: Map<string, number>; n: number }
export function given(b: Box, c: number[]): number { b.xs = c; b.xs.push(1); return c.length } // c changes too
export function between(a: Box, b: Box): number { a.xs = b.xs; a.xs.push(1); return b.xs.length } // so does b
export function taken(b: Box): number { const { xs } = b; xs.push(1); return b.xs.length } // another name
export function kept(b: Box): number[] { b.xs.push(1); return b.xs }
export function kept2(b: Box): number { const r = b.xs; b.n = r.length; return r[0] ?? 0 }
export function rows(b: Box): number { b.g.push([1]); b.g[0].push(2); b.g[0][0] = b.g.length; b.g.push(b.xs); return b.g.length }
export function rows2(b: Box): number { b.g.push(b.xs); b.xs.push(1); return b.g.length } // xs is in g now
export function map(b: Box, k: string): number { b.m.set(k, b.m.size); b.m.delete("a"); b.m.set("z", (b.m.get("z") ?? 0) + 1); return b.m.size }
export function inner(b: Box): number { const f = (x: number) => { b.n += x; b.xs.push(x) }; f(1); f(b.n); return b.n }
export function each(b: Box): number { b.xs.forEach(x => { b.n += x }); b.ys = b.xs.map(x => x + b.n); return b.n }
export function other(b: Box, c: Box): number { b = c; b.n++; return b.n } // another object
export function chain(b: Box): number { b.n = b.ys[0] = 3; [b.n, b.ys[1]] = [b.ys[1], b.n]; return b.n-- + --b.n }
export function calls(b: Box): number { let t = 0; for (let i = 0; i < b.xs.length; i++) { t += chain(b) + b.n; b.xs.pop() } return t }
export function twice(b: Box): number { return pair(b, b) } // the same object twice
export function pair(a: Box, b: Box): number { a.n = 1; b.n = 2; return a.n }
export function cond(b: Box, k: number): void { if (k > 0) { b.xs.length = 0 } else b.ys.shift(); b.xs.unshift(b.n, 2); b.ys.splice(0, 1, b.xs.length); b.g = [b.xs.slice(), b.ys.slice()] }
export class Q { items: string[] = []; at = 0; constructor(readonly cap: number) {}
 put(x: string): boolean { if (this.items.length === this.cap) return false; this.items.push(x); return true }
 take(): string { if (this.at >= this.items.length) throw new Error("empty"); return this.items[this.at++] }
 all(xs: string[]): number { let n = 0; for (const x of xs) if (this.put(x)) n++; return n }
 clear(): void { this.items = []; this.at = 0 } copy(): Q { const q = new Q(this.cap); q.items = [...this.items]; return q } self(): Q { return this } }
'''

EXTENDS = r'''
export class Shape { protected name = "shape"; constructor(protected size: number) {} area(): number { return this.size } label(): string { return this.name + ":" + this.area() } grow(by: number): void { this.size += by } get big(): boolean { return this.area() > 10 } }
export class Square extends Shape { private turns: number; constructor(size: number, turns = 1) { super(size); this.name = "square"; this.turns = turns }
  area(): number { return this.size * this.size } turn(): number { this.turns++; this.grow(this.turns); return this.area() } both(): string { return this.label() + "/" + super.area() } large(): boolean { return this.big } }
export class Cube extends Square { side = 2; volume(): number { return this.area() * this.side } grow(by: number): void { super.grow(by * 2); this.side = by } }
export function useCube(c: Cube, n: number): number { c.grow(n); return c.volume() + c.turn() }
export function make(n: number): string { const s = new Square(n); s.grow(1); return s.label() }
'''

# Variables that point into arrays are whole numbers in a port, where they surely are.
# Generic functions of objects, functions that only throw, and arguments that may be one array.
ANY = r'''
export function keep<T extends Record<string, any>, K extends keyof T>(obj: T, keys: readonly K[]): Pick<T, K> { const out = {} as Pick<T, K>; for (const k of keys) if (Object.hasOwn(obj, k)) out[k] = obj[k]; return out }
export function drop<T extends object, K extends keyof T>(obj: T, keys: K[]): Omit<T, K> { const out = { ...obj }; for (const k of keys) delete out[k]; return out as Omit<T, K> }
export function each<T extends object, K extends keyof T, V>(obj: T, f: (value: T[K], key: K, obj: T) => V): Record<K, V> { const out = {} as Record<K, V>; for (const k of Object.keys(obj) as K[]) out[k] = f(obj[k], k, obj); return out }
export function some<T extends Record<PropertyKey, any>>(obj: T, test: (value: T[keyof T], key: keyof T) => boolean): Partial<T> { const out: Partial<T> = {}; for (const [k, v] of Object.entries(obj)) if (test(v, k)) out[k as keyof T] = v; return out }
export function byKey<K, V, K2>(m: Map<K, V>, f: (value: V, key: K) => K2): Map<K2, V> { const out = new Map<K2, V>(); for (const [k, v] of m) out.set(f(v, k), v); return out }
export function check(xs: number[]): void { for (let i = 1; i < xs.length; i++) if (xs[i] < xs[i - 1]) throw new RangeError("not in order") }
export function sorted(xs: number[]): boolean { try2(xs); return true }
export function nothing(): void {}
function try2(xs: number[]): void { if (!xs.length) return; check(xs) }
function visit(graph: number[][], seen: number[], node: number, out: number[]): boolean { if (seen[node] === 1) return false; seen[node] = 1; out.push(node); for (const n of graph[node] ?? []) visit(graph, seen, n, out); return true }
export function reach(graph: number[][], from: number): number[] { const seen: number[] = new Array(graph.length).fill(0), out: number[] = []; if (seen.length > 0 && !visit(graph, seen, from, out)) return []; return out }
export function shared(graph: number[][]): number { const row = graph[0]; if (!row) return 0; visit(graph, row, 0, []); return row.length } // both hold the row
export function open(graph: number[][], seen: number[]): number { seen.push(1); return graph.length } // others can call it
const hidden = (a: number[], b: number[]): number => { a.push(1); return b.length }
export function one(xs: number[]): number { return hidden(xs, xs) } // one array for both
export { hidden as shown2 }
export function nul(s: string): string { return s + "\x00" }
'''

# Functions that are only right for whole numbers, or for places in what they are given.
WHOLE = '''
export function swap(xs: number[], a: number, b: number): void { [xs[a], xs[b]] = [xs[b], xs[a]] }
export function perfect(n: number): boolean { let s = 0; for (let i = 1; i < n; i++) if (n % i === 0) s += i; return s === n && n !== 0 }
export function later(xs: number[], from: number): number[] { const out = xs.slice(); out[from] = 1; return out }
'''

# Values of any type, and those of a few.
UNKNOWN = r'''
export function isNil(x: unknown): x is null | undefined { return x == null }
export function isNull(x: any): boolean { return x === null }
export function which(x: unknown): string { switch (typeof x) { case "string": return "text " + x.length; case "number": return x > 3 ? "big" : "small"; case "object": return Array.isArray(x) ? "list of " + x.length : x === null ? "null" : "object"; default: return typeof x } }
export function toNumber(x: any): number { if (typeof x === "symbol" || typeof x === "function") return NaN; return Number(x) }
export function same(a: unknown, b: unknown): boolean { return a === b || (Number.isNaN(a) && Number.isNaN(b)) }
export function less(a: any, b: any): boolean { return a < b }
export function joined(x: any): string { if (x == null) return ""; if (Array.isArray(x)) { let out = ""; for (let i = 0; i < x.length; i++) out += (i ? ";" : "") + joined(x[i]); return out } return `${x}` }
export function keys(x: any): string[] { return x ? Object.keys(x) : [] }
export function plain(x: unknown): boolean { return Object.prototype.toString.call(x) === "[object Object]" && Object.getPrototypeOf(x) === Object.prototype }
export function isMap(x: unknown): x is Map<unknown, unknown> { return x instanceof Map }
export function either(x: string | number | string[]): string { return typeof x === "number" ? "n" + (x + 1) : typeof x === "string" ? x.toUpperCase() : String(x.length) }
export function first(x: any[]): any { return x[0] }
export function wrap(x?: string): unknown { return x === undefined ? null : [x, x.length] }
export function given(s: string | null | undefined): string { return joined(s) }
export function safe(x: any): boolean { return Number.isSafeInteger(x) && (x as number) >= 0 }
export function order(a: number, dir: "asc" | "desc"): number { return dir === "asc" ? a : -a }
export function any<T>(x: T): boolean { return x !== undefined }
export function one(x: any): boolean { const y = x; return x === y } // may be the same object
export function set(x: any): void { x.done = true } // changes what it was given
export function told(s: string | null | undefined): string { return which(s) } // null or undefined
export class Bag { items: unknown[] = []; last: { of: unknown; more?: Bag } | null = null; put(x: unknown): number { this.items.push(x); return this.items.length } has(x: unknown): boolean { return this.items.some(y => typeof y === typeof x) } }
export function fill(b: Bag, x: unknown): Bag { b.put(x); return b }
export interface Row { id: number; what: unknown; next: Row | null }
export function tail(r: Row): Row { while (r.next) r = r.next; r.id++; return r }
'''

# Unions, and keys of an object that may be a number or a symbol.
MIXED = r'''
export function deep(k: PropertyKey): boolean { switch (typeof k) { case "string": return k.includes("."); case "number": return k > 2; default: return false } }
export function at(o: Record<string, number>, k: PropertyKey): number { return o[k as string] ?? 0 }
export function strip(s: string, chars: string | string[]): string { let end = s.length; while (end > 0 && (typeof chars === "string" ? s[end - 1] === chars : chars.includes(s[end - 1]))) end--; return s.slice(0, end) }
export function size(x: ArrayLike<any> | Record<any, any> | null | undefined): number { return x == null ? 0 : Array.isArray(x) ? x.length : Object.keys(x).length }
export function sum(a: number | string, b: number | string): number | string { return typeof a === "string" || typeof b === "string" ? `${a}${b}` : a + b }
export function flat(xs: number[] | number[][]): number { let n = 0; for (const x of xs as any[]) n += Array.isArray(x) ? x.length : 1; return n }
export function each(x: number | number[]): number[] { return Array.isArray(x) ? x : [x] }
export function named(x: string | { name: string }): string { return typeof x === "object" && x !== null ? "object" : x }
export function key(x: string | symbol | number | undefined): string { return x === undefined ? "none" : typeof x === "symbol" ? "symbol" : String(x) }
export function list(x: any): any[] { return typeof x === "string" ? Array.from(x) : [] }
export function call(f: ((x: number) => number) | number): boolean { return typeof f === "function" }
export function loose(o: Record<string, number>, k: string | number): number { return at(o, k) }
'''

# Keys of objects, and constants of another file.
KEYS = {
    "consts.ts": r'''
export const hasOwnProperty = Object.prototype.hasOwnProperty
export const LIMIT = 4294967295
export const HALF = LIMIT >>> 1
export const wide = /[^\x00-\x7f]/
export const names = ["a", "b"]
export let loose = 1
''',
    "keys.ts": r'''
import { hasOwnProperty as own, HALF, wide, names, loose } from "./consts"
export function has(o: object, k: PropertyKey): boolean { return own.call(o, k) }
export function hasAny(o: any, k: string): boolean { return o != null && Object.hasOwn(o, k) }
export function half(n: number): number { return Math.min(n, HALF) + names.length }
export function wides(s: string): boolean { return wide.test(s) }
export function keysIn(o: unknown): string[] { const out: string[] = []; for (const k in o as object) if (k !== "constructor") out.push(k); return out }
export function total(o: Record<string, number>): number { let n = 0; for (const k in o) n += o[k]; return n }
export function drop(o: Record<string, number>): number { let n = 0; for (const k in o) { delete o[k]; n++ } return n } // changes while it loops
export function toKey(x: unknown): string | symbol { if (typeof x === "string" || typeof x === "symbol") return x; if (Object.is((x as any)?.valueOf?.(), -0)) return "-0"; return String(x) }
export function inside(o: any, k: string): boolean { return k in Object(o) }
export function count(o: any): number { return Object.keys(Object(o)).length }
export function bad(n: number): number { return n + loose } // not a constant
''',
}

# Functions that may be left out, and those written where they are handed over.
OPTIONAL = r'''
export function times<R = number>(n?: number, get?: (i: number) => R): R[] { n = Math.min(n ?? 0, 9); if (n < 1) return []; const out = new Array(Math.floor(n)); for (let i = 0; i < out.length; i++) out[i] = typeof get === "function" ? get(i) : i; return out }
export function uniq(xs: number[], same?: (a: number, b: number) => boolean): number[] { const out: number[] = []; for (const x of xs) { let seen = false; for (const y of out) if (same ? same(x, y) : x === y) { seen = true; break } if (!seen) out.push(x) } return out }
export function sorted(xs: number[], by?: (a: number, b: number) => number): number[] { return xs.slice().sort(by) }
export function keys(o: Record<string, number>, by?: (a: string, b: string) => number): string[] { return Object.keys(o).sort(by) }
export function mapped(xs: number[], f?: (x: number) => number): number[] { if (f === undefined) return xs.slice(); return xs.map(f) }
export function filtered(xs: number[], test?: ((x: number) => boolean) | null): number { return test ? xs.filter(test).length : -1 }
export function passed(xs: number[], f?: (x: number) => number): number[] { return mapped(xs, f) }
export function given(xs: number[], f: (x: number) => number): number[] { return mapped(xs, f) }
export function without(xs: number[]): number[] { return times(xs.length) }
export function written(xs: number[]): number[] { return times(xs.length, i => i * 2) } // a function written here
export function sure(x: number, f?: (x: number) => number): number { return f!(x) }
export function texts(n: number): string[] { return label(n % 5, i => `#${i}`) }
export function label(n: number, name?: (i: number) => string): string[] { const out: string[] = []; for (let i = 0; i < n; i++) out.push(name ? name(i) : String(i)); return out }
export function around(xs: number[], k: number): number[] { return times(xs.length, i => i * k) } // uses what is around it
export function tallied(xs: number[]): number { let n = 0; times(xs.length, i => { n += i; return i }); return n } // and sets it
'''

# Changes behind && and ||.
CHANGES = r'''
export function until(xs: number[]): number { let i = 0; while (i < xs.length) { if (xs[i] < 0 || xs[i++] > 100) return i; } return -1 }
export function both(a: number, b: number): number[] { let n = a; if (a > 3 && n++ < b && (n > 5 || n-- > 2)) return [n, 1]; return [n, 0] }
export function maybe(n: number): number { return n > 0 && n++ > 3 ? n : 0 }
export function neither(a: number): number { let n = a; const ok = !(a > 3 || ++n > 2); return ok ? n : -n }
'''

# Ways into an object.
PATHS = r'''
export function split(path: string): string[] { const out: string[] = []; let from = 0; for (let i = 0; i <= path.length; i++) if (i === path.length || ends(path[i])) { add(out, path.slice(from, i)); from = i + 1 } return out }
function ends(c: string): boolean { return c === "." || c === "[" || c === "]" } // half a character is none of these
function add(out: string[], part: string): void { if (part.length) out.push(part) }
export function walk(o: any, path: readonly PropertyKey[]): any { let v = o; for (let i = 0; i < path.length; i++) { if (v == null) return undefined; v = v[path[i]] } return v }
export function look(o: any, path: string | number | symbol | readonly PropertyKey[]): any { if (o == null) return undefined; return Array.isArray(path) ? walk(o, path) : typeof path === "string" ? walk(o, split(path)) : o[path as any] }
export function has(o: any, k: PropertyKey): boolean { return o != null && Object.hasOwn(o, k) }
export function from<R>(path: string): (o: unknown) => R { return function (o: unknown) { return look(o, path) } }
export function into<T extends {}>(o: T): (path: string) => any { return function (path: string) { return look(o, path) } }
'''

# What the language and node have under other names, and lists with lists in them.
NAMED = r'''
declare let window: any
const root: any = (typeof globalThis === "object" && globalThis) || (typeof window === "object" && window)
const ODD = new RegExp("[\\da-f/]", "i")
interface Deep<T> extends Array<T | Deep<T>> {}
interface Lists<T> extends ArrayLike<T | Deep<T>> {}
export function odd(s: string): boolean { return ODD.test(s) || new RegExp("^a/b").test(s) }
export function isBuffer(x: unknown): boolean { return typeof root.Buffer !== "undefined" && root.Buffer.isBuffer(x) }
export function size(x: unknown): number { return isBuffer(x) ? 1 : Array.isArray(x) ? x.length : 0 }
export function symbols(o: any) { return Object.getOwnPropertySymbols(o).filter(k => Object.prototype.propertyIsEnumerable.call(o, k)) }
export function shown(o: any, k: string): boolean { return Object.prototype.propertyIsEnumerable.call(o, k) }
export function spreads(x: unknown): boolean { return Array.isArray(x) || Boolean(x && (x as any)[Symbol.isConcatSpreadable]) }
export function flat<T>(xs: Lists<T>, depth = 1): T[] { const out: T[] = []; const go = (ys: readonly T[], n: number) => { for (const y of ys) if (spreads(y) && n < depth) go(y as T[], n + 1); else out.push(y) }; go(Array.from(xs) as T[], 0); return out }
'''

# Calls with other types, and with functions that use what is around them.
COPIES = {
    "tools.ts": r'''
export function uniq<T, U>(xs: readonly T[], key: (x: T, i: number, all: readonly T[]) => U): T[] { const seen = new Map<U, T>(); for (let i = 0; i < xs.length; i++) { const k = key(xs[i], i, xs); if (!seen.has(k)) seen.set(k, xs[i]) } return Array.from(seen.values()) }
export function times<R = number>(n: number, get?: (i: number) => R): R[] { n = clean(n); const out = new Array(n); for (let i = 0; i < n; i++) out[i] = typeof get === "function" ? get(i) : i; return out }
function clean(n: number): number { return Math.max(0, Math.min(LIMIT, Math.floor(n) || 0)) }
const LIMIT = 20
export function total<T>(xs: readonly T[], of: (x: T, i: number) => number): number { let n = 0; for (let i = 0; i < xs.length; i++) n += of(xs[i], i); return n }
export function split<T>(xs: readonly T[], test: (x: T, i: number, all: readonly T[]) => unknown): [T[], T[]] { const a: T[] = [], b: T[] = []; for (let i = 0; i < xs.length; i++) if (test(xs[i], i, xs)) a.push(xs[i]); else b.push(xs[i]); return [a, b] }
export function same<T>(x: T): T { return x }
export function through<T, U>(xs: readonly T[], f: (x: T) => U): U[] { return passed(xs, f) }
export function passed<T, U>(xs: readonly T[], f: (x: T) => U): U[] { const out: U[] = []; for (const x of xs) out.push(f(x)); return out }
''',
    "copy.ts": r'''
import { uniq, times, total, split, same, through } from "./tools"
export function union(a: number[], b: number[], key: (x: number) => number): number[] { return uniq(a.concat(b), key) }
export function mean(xs: number[], of: (x: number) => number): number { return total(xs, x => of(x)) / xs.length }
export function labels(xs: number[]): string[] { return times(xs.length, i => `#${i}`) }
export function scaled(xs: number[], k: number): number[] { return times(xs.length, i => xs[i] * k) }
export function longest(words: string[], least: number): number { return total(words, w => w.length > least ? w.length : 0) }
export function parted(words: string[], sep: string): [string[], string[]] { return split(words, w => w.includes(sep)) }
export function firsts(words: string[]): string[] { return uniq(words, w => w.length).map(same) }
export function added(xs: number[], k: number): number[] { return through(xs, x => { const y = x + k; return y > 3 ? y : 3 }) }
export function kept(words: string[], xs: number[]): string[] { const long: string[] = []; const n = total(words, w => { if (w.length > 2) long.push(w); return 1 }); return n > 0 ? long : words }
export function counted(xs: number[]): number { let n = 0; total(xs, x => { n++; return x }); return n } // changes what is around it
''',
}

# Objects with any names and values, and names that the language gives with its symbols.
ANYTHING = r'''
export function renamed(o: Record<string, any>, from: string, to: string): Record<string, any> { const out: Record<string, any> = {}; for (const k of Object.keys(o)) out[k === from ? to : k] = o[k]; return out }
export function put(o: any, k: string, v: unknown): unknown { return { ...o, [k]: v, last: k } }
export function flatten(o: any, before: string): Record<string, unknown> { const out: Record<string, unknown> = {}; for (const k of Object.keys(o)) { const v = o[k], name = before ? `${before}.${k}` : k; if (typeof v === "object" && v !== null && !Array.isArray(v)) Object.assign(out, flatten(v, name)); else out[name] = v } return out }
export function first(o: Record<string, any>): any { return o.a ?? o["b"] }
export function named(x: unknown, n: number): Record<string, any> { const out: Record<string, any> = { x }; out.size = n; out.x2 = [n, x]; if (n > 5) delete out.x; return out }
export function wrapped(x: unknown): any { return { x, kind: typeof x, nested: { list: [x, 1] } } }
export function counted(o: Record<string, unknown>): number { let n = 0; for (const k in o) if (o[k] !== undefined) n++; return n }
export function listed(x: unknown): boolean { return x != null && typeof (x as any)[Symbol.iterator] === "function" }
export function tagged(x: any): string { return String(x[Symbol.toStringTag]) }
export function plainly(x: any): boolean { let top = x; while (Object.getPrototypeOf(top) !== null) top = Object.getPrototypeOf(top); return Object.getPrototypeOf(x) === top }
function part(o: any, k: string): any { return o == null ? undefined : o[k] }
export function half(s: string, i: number): string { const x = part(s, String(Math.abs(Math.trunc(i)) % 9)); return x === undefined ? "none" : String(typeof x === "string") + part(x, "length") + (part(x, "1") === undefined) + (x === "a") } // half a character is a text too
export function reached(o: any, path: string | string[]): boolean { let way; if (Array.isArray(path)) { way = path } else { way = [path] } for (const k of way) { if (o == null || !Object.hasOwn(o, k)) return false; o = o[k] } return way.length > 0 }
export function recased<T>(o: T): T { if (Array.isArray(o)) return o.map(x => recased(x)) as T; if (typeof o === "object" && o !== null && Object.getPrototypeOf(o) === Object.prototype) { const out: any = {} as T; for (const k of Object.keys(o)) out[k.toUpperCase()] = recased((o as any)[k]); return out } return o }
'''

# Lists as remeda's types say them.
LISTS = {
    "types.ts": r'''
export type IterableContainer<T = unknown> = readonly T[] | readonly [];
export type NonEmptyArray<T> = [T, ...T[]];
export type Reordered<T extends IterableContainer> = { -readonly [P in keyof T]: T[number] };
''',
    "lists.ts": r'''
import type { IterableContainer, NonEmptyArray } from "./types"
export const chunk = <T extends IterableContainer>(data: T, size: number): NonEmptyArray<T[number]>[] => { if (size < 1) throw new RangeError("size"); const out: NonEmptyArray<T[number]>[] = []; const n = Math.ceil(size); for (let i = 0; i < data.length; i += n) out.push(data.slice(i, i + n) as unknown as NonEmptyArray<T[number]>); return out }
export const dropLast = <T extends IterableContainer>(data: T, n: number): T[number][] => n > 0 ? data.slice(0, Math.max(0, data.length - n)) : [...data]
export const dropWhile = <T extends IterableContainer>(data: T, predicate: (item: T[number], index: number, data: T) => boolean): T[number][] => { for (const [index, item] of data.entries()) if (!predicate(item, index, data)) return data.slice(index); return [] }
export const takeWhile = <T extends IterableContainer>(data: T, predicate: (item: T[number], index: number, data: T) => boolean): T[number][] => { const out: T[number][] = []; for (const [index, item] of data.entries()) { if (!predicate(item, index, data)) break; out.push(item) } return out }
export const reverse = <T extends IterableContainer>(data: T): T => [...data].reverse() as unknown as T
export const splitAt = <T extends IterableContainer>(data: T, index: number): [T[number][], T[number][]] => { const at = Math.max(Math.min(index < 0 ? data.length + index : index, data.length), 0); return [data.slice(0, at), data.slice(at)] }
export const last = <T extends IterableContainer>(data: T): T[number] | undefined => data.at(-1)
export const hasAtLeast = <T>(data: IterableContainer<T>, minimum: number): data is NonEmptyArray<T> => data.length >= minimum
export const concat = (a: IterableContainer, b: IterableContainer): unknown[] => [...a, ...b]
export const join = <T extends IterableContainer>(data: T, glue: string): string => data.join(glue)
export const only = <T extends IterableContainer>(data: T): T[number] | undefined => data.length === 1 ? data[0] : undefined
export const firstBy = <T>(data: Readonly<NonEmptyArray<T>>): T => data[0]
export const swap = <T extends IterableContainer>(data: T, i: number, j: number): T[number][] => { const out = [...data]; if (i < 0 || j < 0 || i >= out.length || j >= out.length || i % 1 || j % 1) return out; [out[i], out[j]] = [out[j]!, out[i]!]; return out }
export const zip = <F extends IterableContainer, S extends IterableContainer>(first: F, second: S): [F[number], S[number]][] => { const n = Math.min(first.length, second.length); const out: [F[number], S[number]][] = []; for (let i = 0; i < n; i++) out.push([first[i], second[i]]); return out }
''',
}

# Objects as remeda's types say them.
KEYED = {
    "keys.ts": r'''
export type EnumerableStringKeyOf<T> = `${Exclude<keyof T, symbol> & (number | string)}`;
''',
    "objects.ts": r'''
import type { EnumerableStringKeyOf } from "./keys"
type Mapped<T, V> = { -readonly [P in keyof T]: V };
export const mapValues = <T extends Record<PropertyKey, unknown>, V>(data: T, mapper: (value: T[keyof T], key: EnumerableStringKeyOf<T>, data: T) => V): Record<string, V> => { const out: Record<string, V> = {}; for (const [key, value] of Object.entries(data)) out[key] = mapper(value as T[keyof T], key as EnumerableStringKeyOf<T>, data); return out }
export const mapped = <T extends {}, V>(data: T, mapper: (value: T[keyof T], key: keyof T) => V): Mapped<T, V> => { const out: Partial<Record<keyof T, V>> = {}; for (const [key, value] of Object.entries(data)) out[key as keyof T] = mapper(value as T[keyof T], key as keyof T); return out as Mapped<T, V> }
export const invert = (data: Readonly<Record<PropertyKey, PropertyKey>>): Record<PropertyKey, PropertyKey> => { const out: Record<PropertyKey, PropertyKey> = {}; for (const [key, value] of Object.entries(data)) out[value] = key; return out }
export const pickBy = <T extends {}>(data: T, predicate: (value: T[keyof T], key: keyof T, data: T) => boolean): Partial<T> => { const out: Partial<T> = {}; for (const [key, value] of Object.entries(data)) if (predicate(value as T[keyof T], key as keyof T, data)) out[key as keyof T] = value as T[keyof T]; return out }
export const omit = <T extends {}, K extends keyof T>(data: T, names: readonly K[]): Omit<T, K> => { const out: Partial<T> = { ...data }; for (const name of names) delete out[name]; return out as Omit<T, K> }
export const pick = <T extends object, K extends keyof T>(data: T, names: readonly K[]): Pick<T, K> => { const out: Partial<Pick<T, K>> = {}; for (const name of names) if (name in data) out[name] = data[name]; return out as Pick<T, K> }
export const countBy = <T>(data: readonly T[], by: (value: T, index: number, data: readonly T[]) => PropertyKey | undefined): Partial<Record<PropertyKey, number>> => { const out = new Map<PropertyKey, number>(); for (const [index, item] of data.entries()) { const k = by(item, index, data); if (k !== undefined) out.set(k, (out.get(k) ?? 0) + 1) } return Object.fromEntries(out) }
export const prop = <T, K extends keyof T>(data: T, key: K): T[K] => data[key]
export function isNullish<T>(data: T | null | undefined): data is null | undefined { return data === null || data === undefined }
''',
}

# Lists of functions.
CHECKS = r'''
export const allPass = <T>(data: T, fns: readonly ((data: T) => boolean)[]): boolean => fns.every(fn => fn(data))
export function anyPass(x: number, tests: ReadonlyArray<(x: number) => boolean>): boolean { for (const test of tests) if (test(x)) return true; return false }
export function through(x: number, steps: Array<(x: number) => number>): number { let v = x; for (let i = 0; i < steps.length; i++) v = steps[i](v); return v }
export function each(x: string, ways: ((x: string) => number)[]): number[] { return ways.map(way => way(x) + 1) }
export function folded(x: number, steps: ((x: number) => number)[]): number { return steps.reduce((v, step) => step(v), x) }
export function first(x: number, tests: ((x: number, i: number) => boolean)[]): number { return tests.findIndex((test, i) => test(x, i)) }
export function none(x: number): boolean { return allPass(x, []) }
'''

# Names with their values, in pairs.
PAIRS = r'''
export const toEntries = <T extends {}>(data: T): [string, unknown][] => Object.entries(data)
export const fromEntries = (entries: readonly (readonly [PropertyKey, unknown])[]): Record<string, unknown> => { const out: Record<string, unknown> = {}; for (const [key, value] of entries) out[key as string] = value; return out }
export function numbers(o: Record<string, number>): [string, number][] { return Object.entries(o) }
export function back(xs: [string, number][]): Record<string, number> { return Object.fromEntries(xs) }
export function doubled(o: Record<string, number>): Record<string, number> { return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v * 2])) }
export function large(o: Record<string, number>): string[] { return Object.entries(o).filter(([, v]) => v > 3).map(([k]) => k) }
export function pair(x: unknown, n: number): [unknown, number] { return [x, n] }
export function anything(o: Record<string, unknown>): number { let n = 0; for (const [k, v] of Object.entries(o)) if (typeof v === "string") n += k.length; return n }
'''

# The same with a helper that does it in another way.
PURRY = {
    "internal/purry.ts": r'''
import { purryFromLazy } from "./lazy"
type StrictFunction = (...args: any) => unknown
export function purry(fn: StrictFunction, args: IArguments | readonly unknown[], lazy?: unknown): unknown {
  // TODO: once there are only arrays, this can go.
  const diff = fn.length - args.length
  if (diff === 0) {
    // @ts-expect-error [ts2556] -- the number of arguments is right here
    return fn(...(args as Iterable<unknown>))
  }

  if (diff === 1) return purryFromLazy(fn, args, lazy)
  throw new Error("Wrong number of arguments")
}
export const byCase = (fn: StrictFunction, args: IArguments): unknown => { switch (fn.length - args.length) { case 0: return fn.apply(undefined, args as any); case 1: return (x: unknown) => fn(x, ...args); default: throw new Error("no") } }
export function through(fn: StrictFunction, args: IArguments): unknown { return args.length >= fn.length ? purry(fn, args) : (x: unknown) => fn(x, ...args) }
export function wrong(fn: StrictFunction, args: IArguments): unknown { if (fn.length !== args.length) return fn(...args); return (x: unknown) => fn(x, ...args) }
''',
    "internal/lazy.ts": r'''
export const purryFromLazy = (fn: (...args: any) => unknown, args: IArguments | readonly unknown[], lazy: unknown) => { const call = (data: unknown) => fn(data, ...args); return Object.assign(call, { lazy }) }
''',
    "last.ts": r'''
import { byCase, purry, through, wrong } from "./internal/purry"
export function add(value: number, more: number): number
export function add(more: number): (value: number) => number
export function add(): unknown {
  return purry(addImplementation, arguments)
}
const addImplementation = (value: number, more: number): number => value + more
export function doubled(): unknown { return purry(double, arguments, lazyDouble) }
const double = (xs: readonly number[]): number[] => xs.map(x => x * 2)
const lazyDouble = () => (x: number) => ({ done: false, next: x * 2 })
export function less(...args: readonly unknown[]): unknown { return byCase(minus, args as any) }
export function more(): unknown { return byCase(minus, arguments) }
const minus = (a: number, b: number): number => a - b
export function by(): unknown { return through(minus, arguments) }
export function never(): unknown { return wrong(minus, arguments) }
''',
}

# Lists taken apart with what is left, ways into an object, a number or an object with names, and helpers with the lazy form before the count.
REST = {
    "purry.ts": r'''
type DataFirst = (...args: any) => unknown
export const last1 = (f: DataFirst, a: unknown) => (data: unknown): unknown => f(data, a)
export const last2 = (f: DataFirst, a: unknown, b: unknown) => (data: unknown): unknown => f(data, a, b)
export const purry1 = (f: DataFirst, count: number, data: unknown): unknown => count >= 1 ? f(data) : f
export const purry2 = (f: DataFirst, count: number, data: unknown, a: unknown): unknown => count >= 2 ? f(data, a) : last1(f, data)
export const purry3 = (f: DataFirst, count: number, data: unknown, a: unknown, b: unknown): unknown => count >= 3 ? f(data, a, b) : last2(f, data, a)
export const purryWithLazy2 = (f: DataFirst, lazy: DataFirst, count: number, data: unknown, a: unknown): unknown => count >= 2 ? f(data, a) : Object.assign(last1(f, data), { lazy, lazyArgs: [data] })
export function swapInPlace(data: unknown[], i: number, j: number): void { ;[data[i], data[j]] = [data[j], data[i]] }
export const makeStoppable = <T extends DataFirst>(f: T): T => Object.assign(f, { stoppable: true })
export type IterableContainer<T = unknown> = readonly T[] | readonly []
export type CompareFunction<T> = (a: T, b: T) => number
export const purryWithLazy1 = (f: DataFirst, lazy: DataFirst, count: number, data: unknown): unknown => count >= 1 ? f(data) : Object.assign(f, { lazy })
export type ArrayCallback<T extends IterableContainer = IterableContainer, V = unknown> = (value: T[number], index: number, data: T) => V
''',
    "left.ts": r'''
import { purry1, purry2, purry3, purryWithLazy2, makeStoppable, swapInPlace, type IterableContainer, type ArrayCallback } from "./purry"
type Limits = { readonly min?: number; readonly max?: number }
export function clamp(valueOrLimits: number | Limits, limits?: Limits): unknown {
  return purry2(clampImplementation, arguments.length, valueOrLimits, limits)
}
const clampImplementation = (value: number, { min, max }: Limits): number =>
  min !== undefined && value < min ? min : max !== undefined && value > max ? max : value

export function isPair(maybe: unknown): maybe is [unknown, unknown] {
  if (!Array.isArray(maybe)) {
    return false
  }
  const [when, then, ...rest] = maybe as readonly unknown[]
  return typeof when === "function" && when.length <= 1 && typeof then === "function" && then.length <= 1 && rest.length === 0
}

export function median(data?: IterableContainer<number>): unknown {
  return purry1(medianImplementation, arguments.length, data)
}
const byNumber = (a: number, b: number): number => a - b
function medianImplementation<T extends IterableContainer<number>>(data: T): T[number] | undefined {
  if (data.length === 0) {
    return undefined
  }
  const sorted = data.concat().sort(byNumber)
  if (sorted.length % 2 !== 0) {
    return sorted[(sorted.length - 1) / 2]
  }
  const middle = sorted.length / 2
  return (sorted[middle]! + sorted[middle - 1]!) / 2
}

type Zipped<L extends IterableContainer, R extends IterableContainer> = L extends readonly [] ? [] : R extends readonly [] ? []
  : L extends readonly [infer H, ...infer T] ? R extends readonly [infer I, ...infer U] ? [[H, I], ...Zipped<T, U>] : [[H, R[number]], ...Zipped<T, R>]
  : R extends readonly [infer I, ...infer U] ? [[L[number], I], ...Zipped<L, U>] : [L[number], R[number]][]
export function zip(dataOrOther: IterableContainer, other?: IterableContainer): unknown {
  return purryWithLazy2(zipImplementation, lazyZip, arguments.length, dataOrOther, other)
}
const zipImplementation = <T extends IterableContainer, S extends IterableContainer>(data: T, other: S): Zipped<T, S> =>
  (data.length < other.length ? data.map((item, index) => [item, other[index]]) : other.map((item, index) => [data[index], item])) as Zipped<T, S>
const lazyZip = makeStoppable(<T extends IterableContainer>(other: T) => (value: unknown, index: number) => [value, other[index]])

const DEFAULT_STEP = 1
const NEAR = 1e-12
type RangeOptions = { readonly end: number; readonly step: number }
export function range(startOrEnd: number | RangeOptions, endOrOptions?: number | RangeOptions): unknown {
  return purry2(rangeImplementation, arguments.length, startOrEnd, endOrOptions)
}
function rangeImplementation(start: number, endOrOptions: number | RangeOptions): number[] {
  const step = typeof endOrOptions === "object" ? endOrOptions.step : DEFAULT_STEP
  if (step === 0) {
    throw new RangeError("range: step cannot be zero (0)!")
  }
  const end = typeof endOrOptions === "object" ? endOrOptions.end : endOrOptions
  const length = up((end - start) / step)
  if (length > 1000) throw new RangeError("too long")
  const result: number[] = []
  for (let index = 0; index < length; index++) {
    result.push(index === 0 ? start : start + index * step)
  }
  return result
}
function up(raw: number): number {
  if (raw === 0) {
    return 0
  }
  const rounded = Math.round(raw)
  return Math.abs(raw - rounded) / Math.abs(raw) < NEAR ? rounded : Math.ceil(raw)
}

export function setPath(dataOrPath: unknown, pathOrValue?: unknown, value?: unknown): unknown {
  return purry3(setPathImplementation, arguments.length, dataOrPath, pathOrValue, value)
}
function setPathImplementation(data: unknown, path: readonly PropertyKey[], value: unknown): unknown {
  const [pivot, ...rest] = path
  if (pivot === undefined) {
    return value
  }
  if (Array.isArray(data)) {
    const copy = data.concat()
    copy[pivot as number] = setPathImplementation(data[pivot as number], rest, value)
    return copy
  }
  const { [pivot]: current, ...others } = data as Record<PropertyKey, unknown>
  return { ...others, [pivot]: setPathImplementation(current, rest, value) }
}
export function intersection(dataOrOther: readonly unknown[], other?: readonly unknown[]): unknown {
  return purryWithLazy2(intersectionImplementation, lazyIntersection, arguments.length, dataOrOther, other)
}
function intersectionImplementation<T, S>(data: readonly T[], other: readonly S[]): (T & S)[] {
  const remaining = new Map<T | S, number>()
  for (const value of other) {
    remaining.set(value, (remaining.get(value) ?? 0) + 1)
  }
  const result: (T & S)[] = []
  for (const value of data) {
    if (remaining.size === 0) {
      return result
    }
    const copies = remaining.get(value)
    if (copies === undefined) {
      continue
    }
    result.push(
      // @ts-expect-error [ts2345] -- it is in both
      value,
    )
    if (copies === 1) {
      remaining.delete(value)
    } else {
      remaining.set(value, copies - 1)
    }
  }
  return result
}
const lazyIntersection = makeStoppable(<T>(other: readonly T[]) => (value: T) => other.includes(value))
export function partition(dataOrPredicate: IterableContainer | ArrayCallback<IterableContainer, boolean>, predicate?: ArrayCallback<IterableContainer, boolean>): unknown {
  return typeof dataOrPredicate === "function" ? lastPartition(dataOrPredicate) : partitionImplementation(dataOrPredicate, predicate!)
}
const lastPartition = (predicate: any) => (data: any) => partitionImplementation(data, predicate)
const partitionImplementation = <T>(data: readonly T[], predicate: (value: T, index: number, data: readonly T[]) => boolean): [T[], T[]] => {
  const ret: [T[], T[]] = [[], []]
  data.forEach((item, index) => {
    if (predicate(item, index, data)) {
      ret[0].push(item)
    } else {
      ret[1].push(item)
    }
  })
  return ret
}
export function pair(maybe: unknown): number {
  if (!Array.isArray(maybe)) return -1
  const [a, , b, ...rest] = maybe as readonly unknown[]
  return (typeof a === "string" ? 1 : a === undefined ? 2 : 3) + (b === undefined ? 10 : 20) + 100 * rest.length
}
export function flipped(xs: number[]): number[] { const out = xs.slice(1); swapInPlace(out, 0, 1); return out }
export function size(x: number | { width: number; name: string }): string { return typeof x === "number" ? "n" + x : x.name + x.width }
export function ask(x: unknown): unknown { return typeof x === "object" && x !== null ? (x as any).colour : "no" }
export function cut(x: unknown, key: string): unknown { const { [key]: gone, ...rest } = x as Record<string, unknown>; return [gone, rest] }
export function reversed(xs: number[]): number { return total(xs.slice(0), 1) }
function total(xs: number[], by: number): number { xs.push(by); return xs.reduce((a, b) => a + b, 0) }
export function alias(xs: number[], ys: number[]): number { return total(xs.length > 2 ? xs : ys, 1) + xs.length }
export function sort(xs: string[]): string[] { return [...xs].sort(byLength) }
const byLength = (a: string, b: string) => a.length - b.length || (a < b ? -1 : 1)
export function twice(x: unknown): boolean { return isSame(x, x) }
const isSame = (a: unknown, b: unknown): boolean => a === b
export function wrap(x: unknown): unknown { return both(x, x) }
const both = (a: unknown, b: unknown): unknown[] => [a, b]
''',
}

# What a list lacks when it is taken apart, and Math[how].
LACKS = r'''
export function decimalAdjust(type: "round" | "floor" | "ceil", number: number | string, precision: number | string = 0): number {
  number = Number(number)
  if (Object.is(number, -0)) {
    number = "-0"
  }
  precision = Math.min(Math.trunc(Number(precision)) || 0, 292)
  if (precision && Number.isFinite(Number(number))) {
    const [magnitude, exponent = 0] = number.toString().split("e")
    let adjusted: string | number = Math[type](Number(`${magnitude}e${Number(exponent) + precision}`))
    if (Object.is(adjusted, -0)) {
      adjusted = "-0"
    }
    const [next, power = 0] = adjusted.toString().split("e")
    return Number(`${next}e${Number(power) - precision}`)
  }
  return Math[type](Number(number))
}
export function floor(number: number, precision = 0): number { return decimalAdjust("floor", number, precision) }
export function parts(s: string): string { const [a = "none", b = "x"] = s.split(","); return b + a }
export function first(xs: number[]): number { const [a = 5] = xs; return a }
export function bound(how: "min" | "max", a: number, b: number): number { return Math[how](a, b) }
export function names(xs: unknown[]): unknown { const [a = 1] = xs; return a }
'''

# The keys of anything, by way of what made it, and Object(x).
OPENED = r'''
export function isPrototype(value: object) {
  const constructor = value?.constructor
  const prototype = typeof constructor === "function" ? constructor.prototype : Object.prototype
  return value === prototype
}
export function isArrayLike(value?: any): value is { length: number } { return value != null && typeof value !== "function" && Number.isSafeInteger((value as ArrayLike<unknown>).length) }
export function keys(object?: any): string[] {
  if (isArrayLike(object)) return placesOf(object)
  const result = Object.keys(Object(object))
  if (!isPrototype(object)) {
    return result
  }
  return result.filter(key => key !== "constructor")
}
function placesOf(object: ArrayLike<any>): string[] {
  const places = times(object.length, index => `${index}`)
  const more = Object.keys(object).filter(key => !places.includes(key))
  if (Array.isArray(object)) return [...places, ...more]
  return [...places.filter(index => Object.hasOwn(object, index)), ...more]
}
function times<R = number>(n: number, f?: (i: number) => R): R[] { const out = new Array(n); for (let i = 0; i < n; i++) out[i] = typeof f === "function" ? f(i) : i; return out }
export function keysIn(object?: any): string[] {
  if (object == null) return []
  switch (typeof object) {
    case "object":
    case "function": {
      if (isPrototype(object)) return all(object).filter(key => key !== "constructor")
      return all(object).filter(key => key !== "constructor" || Object.hasOwn(object, key))
    }
    default: {
      return all(Object(object))
    }
  }
}
function all(object: object): string[] {
  const result: string[] = []
  for (const key in object) result.push(key)
  return result
}
export function values(object: any): any[] {
  if (object == null) return []
  const names = keys(object)
  const result = new Array(names.length)
  for (let i = 0; i < names.length; i++) result[i] = object[names[i]]
  return result
}
export function kindOf(x: unknown): string { return typeof Object(x) }
export function made(x: unknown): unknown { return Object(x) }
export function same(x: any, y: any): boolean { return x.constructor === y.constructor }
export function hasMessage(x: unknown): number { return !(x instanceof Error) && x != null && typeof (x as any).message === "string" ? 1 : Array.isArray(x) ? 2 : 3 }
'''

# Values of any type that change where they are.
PLACED = r'''
export function eq(a: any, b: any): boolean { return a === b || (Number.isNaN(a) && Number.isNaN(b)) }
export function assign(object: any, ...sources: any[]): any {
  object = Object(object)
  for (let i = 0; i < sources.length; i++) {
    assignOne(object, sources[i])
  }
  return object
}
function assignOne(object: any, source: any): any {
  const keys = Object.keys(source)
  for (let i = 0; i < keys.length; i++) {
    const key = keys[i]
    if (!(key in object) || !eq(object[key], source[key])) {
      object[key] = source[key]
    }
  }
}
export const put = (object: any, key: PropertyKey, value: any): void => {
  const old = object[key]
  if (!(Object.hasOwn(object, key) && eq(old, value)) || (value === undefined && !(key in object))) {
    object[key] = value
  }
}
export function fresh(key: string, value: any): any { const out: any = {}; out[key] = value; put(out, "b", 1); return out }
export function back(o: any, key: string): any { o[key] = 1; return o }
export function alias(o: any, key: string): any { const p = o; p[key] = 1; return o }
export function inner(o: any, key: string): any { const p = o[key]; p[key] = 1; return o }
export function held(o: any, key: string): any { const all = [o]; o[key] = 1; return all }
export function part(o: any, key: string): any { const p = o[key]; o[key] = 1; return [p, o[key]] }
export function itself(o: any, key: string): any { o[key] = o; return o }
export function outer(o: any, key: string): any { const q = o.a; back(q, key); return o }
export function both(a: any, b: any): any { return [a, b] }
export function kept(o: any, v: any): any { const r = both(o, 1); o["a"] = 1; return r }
export function stored(o: any, v: any): any { back(o, "a"); put(o, "v", v); v["a"] = 1; return o }
export function twice(o: any, key: string): number { put(o, key, 1); put(o, "b", 2); return Object.keys(o).length }
export function swapped(o: any, a: string, b: string): any { const old = o[a]; o[a] = o[b]; o[b] = old; return o }
'''

# Functions that hand on what they don't know, and numbers that could be a bigint.
HANDED_ON = {
    "types.ts": r'''
export type IterableContainer<T = unknown> = readonly T[] | readonly []
export type ArrayCallback<T extends IterableContainer = IterableContainer, V = unknown> = (value: T[number], index: number, data: T) => V
export type ObjectCallback<V = unknown> = (value: unknown, key: string, data: Record<string, unknown>) => V
export type IsEqualFunction = (data: unknown, other: unknown) => boolean
''',
    "on.ts": r'''
import type { ArrayCallback, IterableContainer, IsEqualFunction, ObjectCallback } from "./types"
export const filter = (data: IterableContainer, predicate: ArrayCallback<IterableContainer, boolean>): unknown[] => data.filter(predicate)
export const map = (data: readonly unknown[], mapper: ArrayCallback<readonly unknown[]>): unknown[] => { const out: unknown[] = []; for (const [index, item] of data.entries()) out.push(mapper(item, index, data)); return out }
export const countBy = (data: IterableContainer, by: ArrayCallback<IterableContainer, PropertyKey | undefined>): Record<PropertyKey, number> => { const out: Record<PropertyKey, number> = {}; for (const [index, item] of data.entries()) { const key = by(item, index, data); if (key !== undefined) out[key] = (out[key] ?? 0) + 1 } return out }
export const find = (data: IterableContainer, predicate: (value: unknown, index: number, data: IterableContainer) => boolean): unknown => { for (let i = 0; i < data.length; i++) if (predicate(data[i], i, data)) return data[i]; return undefined }
export const pickBy = (data: Record<string, unknown>, predicate: ObjectCallback<boolean>): Record<string, unknown> => { const out: Record<string, unknown> = {}; for (const [key, value] of Object.entries(data)) if (predicate(value, key, data)) out[key] = value; return out }
export const without = (data: readonly unknown[], other: readonly unknown[], isEqual: IsEqualFunction): unknown[] => data.filter(x => other.every(y => !isEqual(x, y)))
export const typed = (data: readonly unknown[], test: (value: unknown) => boolean): number => data.filter(x => typeof x === "string" && test(x)).length
export function add(a: bigint | number, b: number | bigint): bigint | number { return (a as number) + (b as number) }
export function total(xs: IterableContainer<bigint> | IterableContainer<number>): number | bigint { let out: number | bigint = 0; for (const x of xs as readonly number[]) out = (out as number) + x; return out }
export function big(xs: readonly bigint[]): bigint { return xs[0]! }
''',
}

# Objects with a few names more, and what any object has.
MORE = r'''
export const swapProps = <T extends object, A extends keyof T, B extends keyof T>(data: T, a: A, b: B): T => ({ ...data, [a]: data[b], [b]: data[a] })
export const sum = (data: readonly number[]): number => { let out = typeof data[0] === "bigint" ? 0n : 0; for (const x of data) out += x as never; return out as number }
export const values = (data: object): unknown[] => Object.values(data)
export const entries = (data: object): [string, unknown][] => Object.entries(data)
export const keysOf = (data: object): string[] => Object.keys(data)
export const addProp = <T, K extends string, V>(data: T, prop: K, value: V): T & Record<K, V> => ({ ...data, [prop]: value })
export function told(xs: number[], fn: (x: number, i: number) => void): number { for (const [i, x] of xs.entries()) fn(x, i); return xs.length }
export function tap<T>(x: T, fn: (x: T) => void): T { fn(x); return x } // nothing shows what fn was given
'''

# The data first or last, by how many arguments there are or by what the first one is.
FORMS = {
    "internal/byArity.ts": r'''
import { later1, later2 } from "./later"
type First<R> = (...given: any) => R
export const purry1 = <R>(first: First<R>, count: number, data: unknown): R | First<R> =>
  count >= 1
    ? first(
        // @ts-expect-error [ts2769] -- the number of arguments picks the form.
        data,
      )
    : first // nothing around it
export const purry2 = <R>(first: First<R>, count: number, dataOrArgument: unknown, argument: unknown): R | First<R> => count >= 2 ? first(dataOrArgument, argument) : later1(first, dataOrArgument)
export const purry3 = <R>(first: First<R>, count: number, a: unknown, b: unknown, c: unknown): R | First<R> => count >= 3 ? first(a, b, c) : later2(first, a, b)
export const turned = <R>(first: First<R>, count: number, a: unknown, b: unknown): R | First<R> => count >= 2 ? first(b, a) : later1(first, a)
''',
    "internal/later.ts": r'''
export const later1 = (first: (...given: any) => any, a: unknown) => (data: unknown) => first(data, a)
export const later2 = (first: (...given: any) => any, a: unknown, b: unknown) => (data: unknown) => first(data, a, b)
''',
    "internal/swap.ts": r'''
export function swapInPlace(
  // changed in place
  data: unknown[], i: number, j: number,
): void {
  // without a variable
  [data[i], data[j]] = [data[j], data[i]];
}
''',
    "forms.ts": r'''
import { purry1, purry2, turned } from "./internal/byArity"
import { swapInPlace } from "./internal/swap"
type List<T = unknown> = readonly T[] | readonly []
type By<T = unknown> = (a: T, b: T) => number
type Callback<T extends List = List, V = unknown> = (value: T[number], index: number, data: T) => V
export function add(value: bigint, addend: bigint): bigint
export function add(value: number, addend: number): number
export function add(addend: number): (value: number) => number
export function add(
  valueOrAddend: bigint | number,
  addend?: bigint | number,
): unknown {
  return purry2(addImplementation, arguments.length, valueOrAddend, addend)
}
// only for numbers
const addImplementation = (value: number, addend: number): number => value + addend
export function reversed(data?: List): unknown { return purry1(reversedImplementation, arguments.length, data) }
function reversedImplementation<T>(data: readonly T[]): T[] { return data.concat().reverse() }
export function map(dataOrCallback: List | Callback, callback?: Callback): unknown {
  return typeof dataOrCallback === "function"
    ? mapLast(dataOrCallback as never)
    : mapImplementation(
        dataOrCallback,
        // @ts-expect-error [ts2345] -- only the first one is narrowed.
        callback,
      )
}
const mapLast = (callback: (value: unknown, index: number, data: readonly unknown[]) => unknown) => (data: readonly unknown[]) => mapImplementation(data, callback)
const mapImplementation = <T, U>(data: readonly T[], callback: (value: T, index: number, data: readonly T[]) => U): U[] => data.map(callback)
export function sort(dataOrBy: List | By, by?: By): unknown { return typeof dataOrBy === "function" ? (data: List) => sortImplementation(data, dataOrBy) : sortImplementation(dataOrBy, by!) }
function sortImplementation<T extends List>(data: T, by: (a: T[number], b: T[number]) => number): T[number][] { const out = data.concat(); out.sort(by); return out }
export function less(a: number, b?: number): unknown { return turned(lessImplementation, arguments.length, a, b) } // the other way around
const lessImplementation = (a: number, b: number): number => a - b
export function swapIndices(data: readonly number[], i: number, j: number): number[] { const out = [...data]; if (Number.isInteger(i) && Number.isInteger(j) && i >= 0 && j >= 0 && i < out.length && j < out.length) swapInPlace(out, i, j); return out }
''',
}

# More of what stands in such a library.
BESIDE = r'''
import { purry3 } from "./internal/byArity"
export function swapProps(dataOrKey: object | PropertyKey, keyOrKey?: PropertyKey, key?: PropertyKey): unknown { return purry3(swapPropsImplementation, arguments.length, dataOrKey, keyOrKey, key) }
const swapPropsImplementation = <T extends object>(data: T, key1: keyof T, key2: keyof T): Record<PropertyKey, unknown> => ({ ...data, [key1]: data[key2], [key2]: data[key1] })
export const partition = <T>(data: readonly T[], predicate: (value: T, index: number, data: readonly T[]) => boolean): [T[], T[]] => { const out: [T[], T[]] = [[], []]; for (const [index, item] of data.entries()) { const matches = predicate(item, index, data); out[matches ? 0 : 1].push(item) } return out }
export const fromEntries = (entries: readonly (readonly [PropertyKey, unknown])[]): Record<string, unknown> => { const out: Record<string, unknown> = {}; for (const entry of entries) out[entry[0] as string] = entry[1]; return out }
export function fromKeys<K extends PropertyKey, V>(data: readonly K[], mapper: (item: K, index: number, data: readonly K[]) => V): Partial<Record<K, V>> {
  const result: Partial<Record<K, V>> = {}
  data.forEach((key, index) => { const value = mapper(key, index, data); if (key === "__proto__") { Object.defineProperty(result, "__proto__", { value, configurable: true, enumerable: true, writable: true }) } else { result[key] = value } })
  return result
}
'''

# What libraries for lists and objects are made of.
WAITING = r'''
type List<T = unknown> = readonly T[] | readonly []
type Callback<T extends List = List, V = unknown> = (value: T[number], index: number, data: T) => V
export function countBy<T>(data: readonly T[], by: (value: T, index: number, data: readonly T[]) => PropertyKey | undefined): Record<PropertyKey, number> { const out: Record<PropertyKey, number> = Object.create(null); for (const [index, item] of data.entries()) { const key = by(item, index, data); if (key !== undefined) out[key] = (out[key] ?? 0) + 1 } return out }
export const groupBy = <T>(data: readonly T[], by: (value: T, index: number, data: readonly T[]) => PropertyKey | undefined): Partial<Record<PropertyKey, T[]>> => { const out: Partial<Record<PropertyKey, T[]>> = Object.create(null); for (let index = 0; index < data.length; index++) { const item = data[index]!; const key = by(item, index, data); if (key !== undefined) { const items = out[key]; if (items === undefined) out[key] = [item]; else items.push(item) } } Object.setPrototypeOf(out, Object.prototype); return out }
export function intersection<T>(data: readonly T[], other: readonly T[]): T[] { const left = new Map<T, number>(); for (const x of other) left.set(x, (left.get(x) ?? 0) + 1); return data.filter(x => { const n = left.get(x); if (n === undefined || n === 0) return false; left.set(x, n - 1); return true }) }
export function uniqueBy<T, K>(data: readonly T[], by: (item: T, index: number, data: readonly T[]) => K): T[] { const seen = new Set(); const out: T[] = []; for (const [i, item] of data.entries()) { const key = by(item, i, data); if (!seen.has(key)) { seen.add(key); out.push(item) } } return out }
export const isIncludedIn = <T>(data: T, container: readonly T[]): boolean => new Set(container).has(data)
export function unique(data: List): unknown[] { return [...new Set(data)] }
export const join = (data: List, glue: string): string => data.join(glue)
export function chunk<T>(data: readonly T[], size: number): T[][] { if (size < 1) throw new RangeError("size"); const n = Math.ceil(size); const out = new Array<T[]>(Math.ceil(data.length / n)); for (let i = 0; i < out.length; i += 1) out[i] = data.slice(i * n, (i + 1) * n); return out }
export const flat = (data: List, depth?: number): unknown[] => depth === undefined ? data.flat() : data.flat(depth)
export const first = <T>([item]: readonly T[]): T | undefined => item
export const omit = <T extends object, K extends keyof T>(data: T, names: readonly K[]): Omit<T, K> => { const { ...out } = data; for (const name of names) delete out[name]; return out }
export function isCase(data: string, { least = 2 }: { readonly least?: number } = {}): boolean { return data.length >= least }
export function withPrecision(value: number, precision: number): number { const [n, exponent] = value.toString().split("e"); const moved = Math.round(Number(`${n}e${(exponent === undefined ? 0 : Number(exponent)) + precision}`)); const [m, e] = moved.toString().split("e"); return Number(`${m}e${(e === undefined ? 0 : Number(e)) - precision}`) }
export const isStrictEqual = (data: unknown, other: unknown): boolean => data === other || Object.is(data, other)
export function isEmptyish(data: unknown): boolean { if (data === undefined || data === null || data === "") return true; if (typeof data !== "object") return false; if ("length" in data && typeof data.length === "number") return data.length === 0; if ("size" in data && typeof data.size === "number") return data.size === 0; for (const _ in data) return false; return true }
export const mergeAll = (list: readonly object[]): object => { let out = {}; for (const x of list) out = { ...out, ...x }; return out }
export const objOf = <T, K extends string>(value: T, key: K): { [k in K]: T } => ({ [key]: value }) as { [k in K]: T }
export function median(data: readonly number[]): number | undefined { if (data.length === 0) return undefined; const sorted = [...data].sort((a, b) => a - b); if (sorted.length % 2 !== 0) return sorted[(sorted.length - 1) / 2]; const at = sorted.length / 2; return (sorted[at]! + sorted[at - 1]!) / 2 }
export function zip(first: List, second: List): [unknown, unknown][] { return first.length < second.length ? first.map((x, i) => [x, second[i]]) : second.map((x, i) => [first[i], x]) }
export const splice = (items: List, start: number, count: number, more: readonly unknown[]): unknown[] => { const out = [...items]; out.splice(start, count, ...more); return out }
export const sliceString = (data: string, from: number, to?: number): string => data.slice(from, to)
export function swapProps<T extends object>(data: T, a: keyof T, b: keyof T): Record<PropertyKey, unknown> { const { [a]: x, [b]: y } = data; return { ...data, [a]: y, [b]: x } }
export function partition<T>(data: readonly T[], is: (value: T, index: number, data: readonly T[]) => boolean): [T[], T[]] { const out: [T[], T[]] = [[], []]; for (const [index, item] of data.entries()) { const at = is(item, index, data) ? 0 : 1; out[at].push(item) } return out }
export function mapped(data: Record<string, unknown>, by: (value: unknown, key: string, data: Record<string, unknown>) => unknown): Record<string, unknown> { const out: Record<string, unknown> = {}; for (const [k, v] of Object.entries(data)) out[k] = by(v, k, data); return out }
'''

# Such forms of what the language does itself, of what takes its arguments apart, and of what another file has.
ELSEWHERE = {
    "internal/by.ts": r'''
type First<R> = (...given: any) => R
export const purry1 = <R>(first: First<R>, count: number, data: unknown): R | First<R> => count >= 1 ? first(data) : first
export const purry2 = <R>(first: First<R>, count: number, a: unknown, b: unknown): R | First<R> => count >= 2 ? first(a, b) : (data: unknown) => first(data, a)
''',
    "internal/equal.ts": r'''
type Hidden = number
export function closeTo(data: number, other: number): boolean { return Math.abs(data - other) < 1 }
export function hiddenOne(data: Hidden, other: Hidden): boolean { return data === other }
''',
    "e.ts": r'''
import { purry1, purry2 } from "./internal/by"
import { closeTo, hiddenOne } from "./internal/equal"
export function keys(data?: object): unknown { return purry1(Object.keys, arguments.length, data) }
export function values(data?: object): unknown { return purry1(Object.values, arguments.length, data) }
export function clamp(dataOrLimits: number | { readonly min?: number; readonly max?: number }, limits?: { readonly min?: number; readonly max?: number }): unknown { return purry2(clampImplementation, arguments.length, dataOrLimits, limits) }
const clampImplementation = (data: number, { min, max }: { readonly min?: number; readonly max?: number }): number => min !== undefined && data < min ? min : max !== undefined && data > max ? max : data
export function close(a: number, b?: number): unknown { return purry2(closeTo, arguments.length, a, b) }
export function hidden(a: number, b?: number): unknown { return purry2(hiddenOne, arguments.length, a, b) }
''',
}

# What is asked of something that may be missing.
ASKED = r'''
export const capitalize = <T extends string>(data: T): Capitalize<T> => `${data[0]?.toUpperCase() ?? ""}${data.slice(1)}` as Capitalize<T>
export function size(xs?: number[]): number { return xs?.length ?? -1 }
export function names(xs: string[] | null): string[] { return xs?.map(x => x.trim()) ?? [] }
export function lower(s: string | undefined): string | undefined { return s?.toLowerCase() }
export function second(xs: string[]): string { return xs[1]?.slice(1) ?? xs.at(0)?.trim() ?? "none" }
export function code(s: string, i: number): number { return s[i]?.charCodeAt(0) ?? -1 }
export function longest(xs?: string[]): number { let n = 0; for (const x of xs ?? []) n = Math.max(n, x.length); return n + (xs?.join("").length ?? 0) }
export function many(xs?: number[]): string { return (xs?.length ?? 0) > 2 ? "many" : "few" }
'''

# Functions that take the data first, or after everything else.
EITHER = {
    "purry.ts": r'''
export function purry(fn: (...given: any) => unknown, args: IArguments | readonly unknown[], lazy?: unknown): unknown {
  const missing = fn.length - args.length
  if (missing === 0) {
    return fn(...args)
  }
  if (missing === 1) return (data: unknown) => fn(data, ...args)
  throw new Error("Wrong number of arguments")
}
''',
    "last.ts": r'''
import { purry } from "./purry"
export function add(value: number, more: number): number;
export function add(more: number): (value: number) => number;
export function add(): unknown {
  return purry(addTo, arguments)
}
const addTo = (value: number, more: number): number => value + more
export function pieces<T>(data: readonly T[], size: number): T[][];
export function pieces(size: number): <T>(data: readonly T[]) => T[][];
export function pieces(...args: readonly unknown[]): unknown { return purry(inPieces, args) }
function inPieces<T>(data: readonly T[], size: number): T[][] { if (size < 1) throw new RangeError("size"); const out: T[][] = []; for (let i = 0; i < data.length; i += Math.ceil(size)) out.push(data.slice(i, i + Math.ceil(size))); return out }
export function shout(s: string): string;
export function shout(): (s: string) => string;
export function shout(): unknown { return purry(loud, arguments, loud) }
const loud = (s: string) => s.toUpperCase()
export function kept<T>(data: readonly T[], test: (x: T, i: number) => boolean): T[];
export function kept<T>(test: (x: T, i: number) => boolean): (data: readonly T[]) => T[];
export function kept(): unknown { return purry(keep, arguments) }
const keep = <T>(data: readonly T[], test: (x: T, i: number) => boolean): T[] => data.filter(test)
export function some(): unknown { return purry(join, arguments) }
const join = (a: number[], sep = "-"): string => a.join(sep) // has a default, so its length is 1
export function twice(n: number): number { return pieces([n, n], 1).length + add(n, n) }
''',
}

# Functions that take an iterator.
ITERATORS = r'''
export function count<T>(source: Iterator<T>): number { let total = 0; let next = source.next(); while (!next.done) { total++; next = source.next() } return total }
export function head<T>(source: Iterator<T>): T | undefined { const first = source.next(); if (first.done) return undefined; source.return?.(); return first.value }
export function halves<T>(source: Iterator<T>, test: (x: T, i: number) => boolean): [T[], T[]] { const a: T[] = [], b: T[] = []; let i = 0; let next = source.next(); while (!next.done) { let is; try { is = test(next.value, i++) } catch (e) { source.return?.(); throw e } if (is) a.push(next.value); else b.push(next.value); next = source.next() } return [a, b] }
export function every<T>(test: (x: T, i: number) => unknown): (source: Iterator<T>) => boolean { return function (source: Iterator<T>): boolean { return Iterator.from(source).every(test) } }
export function sum(source: Iterator<number>): number { return Iterator.from(source).reduce((a, b) => a + b, 0) }
export function all<T>(): (source: Iterator<T>) => T[] { return source => Iterator.from(source).toArray() }
export function both(source: Iterator<number>): number { return count(source) * 2 }
export function pairs(source: Iterator<number>): number { let n = 0; let a = source.next(); let b = source.next(); while (!a.done && !b.done) { n += a.value * b.value; a = source.next(); b = source.next() } return n }
export function total(xs: Iterable<number>): number { let n = 0; for (const x of xs) n += x; return n + Array.from(xs).length }
export function again(source: Iterator<number>): number { return count(source) + count(source) } // nothing is left the second time
export function kept(source: Iterator<number>): boolean { const s = source; return !s.next().done } // under another name
export function gaps(source: Iterator<number | undefined>): number { let n = 0; let next = source.next(); while (!next.done) { n++; next = source.next() } return n } // undefined isn't the end
'''

# Functions that give their values one by one.
LISTED = r'''
export function* evens(n: number): Generator<number> { for (let i = 0; i < Math.min(n, 50); i++) if (i % 2 === 0) yield i }
export function* pairs(xs: number[]): IterableIterator<[number, number]> { for (let i = 0; i + 1 < xs.length; i++) yield [xs[i], xs[i + 1]] }
export function* parts(s: string) { for (const word of s.split(" ")) { if (!word) continue; if (word === "stop") return; yield word } }
export function* both(a: number[], b: number[]): Generator<number> { yield* a; yield 0; yield* b }
export function* nested(n: number): Generator<number, void, unknown> { yield* evens(n); yield* evens(n / 2) }
export function sum(n: number): number { let all = 0; for (const x of evens(n)) all += x; return all + [...evens(3)].length }
export function* forever(): Generator<number> { let i = 0; while (true) yield i++ }
export function* asked(n: number): Generator<number, void, number> { const got = yield n; yield got }
export function count(from: number, to: number): IterableIterator<number> { let i = from; return { next() { if (i >= to || i > from + 100) return { value: undefined, done: true }; return { value: i++, done: false } }, [Symbol.iterator]() { return this } } }
export function odd(xs: number[]): Iterator<number> { let i = 0; return { next: () => { while (i < xs.length) { const x = xs[i++]; if (x % 2) return { value: x, done: false } } return { value: undefined, done: true } } } }
export function twice(source: Iterator<number>): IteratorObject<number> { return Iterator.from(source).map(x => x * 2) }
export function few(source: Iterator<number>, n: number): IteratorObject<number> { return Iterator.from(source).take(n) }
export function rest(source: Iterator<number>, n: number): IteratorObject<number> { return Iterator.from(source).drop(n) }
export function again(source: Iterator<number>): IteratorObject<number> { return twice(source) }
export function until(source: Iterator<number>, stop: (x: number, i: number) => boolean): IteratorObject<number> { let i = 0; return { next() { const step = source.next(); if (step.done || stop(step.value, i++)) return { value: undefined, done: true }; return { value: step.value, done: false } } } as any as IteratorObject<number> }
export function first(n: number): number | undefined { const it = evens(n); return it.next().value ?? undefined }
'''

# What a group of a pattern took, and arguments of any type once they have a value.
AGAIN = r'''
export function quoted(s: string): boolean { return /^(["'])(?:(?!\1)[^\\]|\\.)*?\1$/.test(s) }
export function deep(s: string): boolean { return /\.|(\[(?:[^[\]]*|(["'])(?:(?!\2)[^\\]|\\.)*?\2)\])/.test(s) }
export function twice(s: string): string { return s.replace(/([a-zA-Z0-9])\1/g, "<$1>") }
export function pairs(s: string): string[] { return s.match(/(.)(.)\2\1/g) ?? [] }
export function stale(s: string): boolean { return /^(?:(a)|b\1)*$/.test(s) } // what a group took in an earlier round
export function maybe1(s: string): boolean { return /^(a)?\1$/.test(s) } // a group that may take nothing
export function bound(x: number, a: number, b?: number): number { if (b === undefined) { b = a; a = undefined as any } if (b !== undefined) x = Math.min(x, b); if (a !== undefined) x = Math.max(x, a); return x }
export function letters(x: any): number { x = String(x); let n = 0; for (let i = 0; i < x.length; i++) if (x.charCodeAt(i) > 64 && x.slice(i, i + 1) !== "a") n++; return n }
export function pick(o: unknown, k: unknown): unknown { return typeof k === "string" || typeof k === "number" ? (o as any)?.[k] : undefined }
export function get(o: any, k: any): any { return o == null ? undefined : o[k] }
'''

# A class that extends one of another file gets its methods with what they need from there.
FAR = {
    "shapes.ts": '''
import { clamp, type Range } from "./deep/tools"
const hidden = (n: number): number => n + 1
export const LIMIT = 50
export abstract class Shape {
  protected name = "shape"
  constructor(protected size: number) {}
  area(): number { return this.size }
  label(): string { return this.name + ":" + this.area() }
  grow(by: number): void { this.size = clamp(this.size + by, { low: 0, high: LIMIT }) }
  within(r: Range): boolean { return this.size >= r.low && this.size <= r.high }
  odd(): number { return hidden(this.size) }
  get big(): boolean { return this.area() > 10 }
}
''',
    "deep/tools.ts": '''
export interface Range { low: number; high: number }
export function clamp(n: number, r: Range): number { return n < r.low ? r.low : n > r.high ? r.high : n }
''',
    "deep/index.ts": '''
export { Shape as Base } from "../shapes"
''',
    "square.ts": '''
import { Base } from "./deep/index"
export class Square extends Base {
  private turns: number
  constructor(size: number, turns = 1) { super(size); this.name = "square"; this.turns = turns }
  area(): number { return this.size * this.size }
  turn(): number { this.turns++; this.grow(this.turns); return this.area() }
  both(): string { return this.label() + "/" + super.area() }
  large(): boolean { return this.big }
  strange(): number { return this.odd() }
}
''',
    "cube.ts": '''
import { Square } from "./square"
const STEP = 3
export class Cube extends Square { side = 2; volume(): number { return this.area() * this.side } grow(by: number): void { super.grow(by * 2); this.side = by } }
export class Tile extends Square { twice(): number { return this.turn() + super.area() } }
export class Other extends Error { code = 1; what(): number { return this.code } }
export function use(t: Tile, n: number): number { const s = new Square(n); return t.twice() + s.turn() + STEP }
''',
    "low.ts": '''
import { Square } from "./square"
// LIMIT is something else here than where grow() is from.
const LIMIT = 3
export class Low extends Square { grown(): number { this.grow(1); return this.size + LIMIT } }
''',
}

COUNTERS = r'''
export function bubble(xs: number[]): number[] { for (let i = 0; i < xs.length; i++) for (let j = 0; j < xs.length - 1 - i; j++) if (xs[j] > xs[j + 1]) [xs[j], xs[j + 1]] = [xs[j + 1], xs[j]]; return xs }
export function search(xs: number[], x: number): number { let lo = 0, hi = xs.length - 1; while (lo <= hi) { const mid = Math.floor((lo + hi) / 2); if (xs[mid] === x) return mid; if (xs[mid] < x) lo = mid + 1; else hi = mid - 1 } return -1 }
export function sieve(n: number): number[] { const top = Math.min(Math.abs(Math.trunc(n)), 500); const on: boolean[] = Array(top + 1).fill(true); const out: number[] = []; for (let i = 2; i <= top; i++) { if (!on[i]) continue; out.push(i); for (let j = i * i; j <= top; j += i) on[j] = false } return out }
export function outside(xs: number[]): number { let i = -2, n = 0; while (i < xs.length + 2) { n += xs[i] === undefined ? 1 : xs[i] > 0 ? 2 : 0; i++ } return n }
export function zero(xs: number[]): number { let i = 1; i = i - 1; return Math.sign(1 / (i * xs.length)) + Math.sign(1 / (i - 0)) + (xs[i] ?? 7) } // no -0 here
export function halves(xs: number[], n: number): number { let i = n / 2, s = 0; while (i < xs.length) { s += xs[i] ?? 0.5; i += 1 } return s } // no whole number
export function sums(xs: number[]): number { let total = 0; for (let i = 0; i < xs.length; i++) total += i * i; return total + total / 7 }
export function pairs(s: string, t: string): number { let i = 0, j = 0; while (i < s.length && j < t.length) { if (s[i] === t[j]) i++; j++ } return i / (j + 1) }
export function from(xs: number[], i: number): number { let n = 0; for (; i < xs.length && n < 50; i++) if (xs[i] > 0) n++; return n }
export function turned(xs: number[]): number[] { const out = [...xs]; let a = 0, b = out.length - 1; while (a < b) { const t = out[a]; out[a++] = out[b]; out[b--] = t } return out }
export function inside(xs: number[]): number { let at = 0; const next = (): number => { at++; return xs[at] ?? -1 }; const a = next(); const b = next(); return a + b * 2 + at }
export function nearest(xs: number[]): number { let best = 0; for (let i = 0; i < xs.length; i++) if (Math.abs(xs[i]) < Math.abs(xs[best])) best = i; return best * 0.5 }
export function below(xs: number[]): number { let i = -7; const h = Math.floor(i / 2); return h + (xs[h + 4] ?? 0) + Math.floor((i - 1) / 2) }
export function jump(xs: number[]): number { let step = 1, i = 0; while (i < xs.length) { i += step; step *= 2 } return i + step }
'''

# What is handed over instead of copied, and patterns that look ahead before they remember a way back.
HANDED = r'''
export function mapKeys(m: Map<string, number>, f: (v: number, k: string) => string): Map<string, number> { const r = new Map<string, number>(); for (const [k, v] of m) { const n = f(v, k); r.set(n, v) } return r }
export function keysOnly(m: Map<string, string>): string[] { const r: string[] = []; for (const [k] of m) r.push(k + "!"); return r }
export function invert(o: Record<string, string>): Record<string, string> { const r: Record<string, string> = {}; const ks = Object.keys(o); for (let i = 0; i < ks.length; i++) { const k = ks[i]; const v = o[k]; r[v] = k } return r }
export function twice(xs: string[]): string[] { const out: string[] = []; for (const x of xs) { const y = x + "a"; out.push(y); const z = x + "b"; out.push(z, z) } return out }
export function kept(a: string): string[] { const x = a + "1"; const y = x; const z = [x]; z.push(y); return z }
export function words(s: string): string[] { return s.match(/[A-Z]?[a-z]+|[0-9]+|[A-Z]+(?![a-z])/g) ?? [] }
export function greedy(s: string): string { return s.replace(/(a|ab)*c?|b+?d/g, "<$&>").replace(/x*y|x*$/g, "-") }
'''

# These give another result the second time that the function given back is called.
KEPT = '''
export function counted(n: number): () => number { let i = n; return () => i++ }
export function before(n: number): () => number { return () => n-- }
export function seen(): (x: number) => boolean { const all: number[] = []; return x => { const old = all.includes(x); all.push(x); return old } }
export function once(xs: number[]): (x: number) => number { return x => xs.push(x) }
'''

CHARS = r'''
export const SPLIT = /\p{Lu}?\p{Ll}+|[0-9]+|\p{Lu}+(?!\p{Ll})|\p{Emoji_Presentation}|\p{Extended_Pictographic}|\p{L}+/gu
const COMMAS = /\B(?=(?:\d{3})+(?!\d))/g
export function words(s: string): string[] { return s.match(SPLIT) ?? [] }
export function commas(n: number): string { return Math.abs(Math.trunc(n * 1000)).toString().replace(COMMAS, ",") }
export function parts(s: string): string[] { return s.split(/(?=[A-Z])/) }
export function dots(s: string): number { return (s.match(/./gu) ?? []).length }
export function others(s: string): string { return s.replace(/[^\p{L}\p{N}_]/gu, "-") }
export function gaps(s: string): string { return s.replace(/x*/gu, "-") }
export function marks(s: string): string[] { return s.match(/\P{L}|\S(?=a)/gu) ?? [] }
export function letters(s: string): boolean { return /^[\p{L}\d]+$/u.test(s) }
const BITS = ["A", "É", "ß", "😀", "日本", "©", "1", "b", "-", "𝐀", "é", "Ω", "2️⃣", "𝐚", "ǅ", "a", "_", "🇹🇷", "x", "٣"]
function mixed(xs: number[]): string { return xs.map(x => BITS[Math.abs(Math.trunc(x * 7)) % BITS.length]).join("") }
export function mixedWords(xs: number[]): string[] { return words(mixed(xs)) }
export function mixedOthers(xs: number[]): string { return others(mixed(xs)) + gaps(mixed(xs)) + dots(mixed(xs)) }
export function mixedMarks(xs: number[]): string[] { return marks(mixed(xs)) }
'''

REFUSED = r'''
export function anyCase(s: string): boolean { return /\p{L}/iu.test(s) } // a regular expression with both the flags i and u
export function script(s: string): boolean { return /\p{Script=Greek}/u.test(s) } // a regular expression with \p{Script=Greek}
export function behind(s: string): boolean { return /(?<=a)b/.test(s) } // a regular expression with (?<
export function alias(n: number): number { // arrays that may be the same one and change
  const a = [1, 2, 3], b = a
  b[0] = n
  return a[0]
}
export function rows(n: number): number { // arrays that may be the same one and change
  const row = [0, 0], all: number[][] = []
  for (let i = 0; i < 3; i++) { row[0] = i + n; all.push(row) }
  return all[0][0]
}
export function inner(n: number): number { // arrays that may be the same one and change
  const grid = [[1], [2]]
  const first = grid[0]
  first.push(n)
  return grid[0].length
}
export function filled(n: number): number { // fill() with an array
  const grid = new Array(3).fill([])
  return grid.length + n
}
function same(xs: number[]): number[] { return xs }
export function through(n: number): number { // arrays that may be the same one and change
  const a = [1, n], b = same(a)
  b[0] = n
  return a[0]
}
export function given(xs: number[]): number { // arrays that may be the same one and change: ys, xs
  const ys = xs;
  [ys[0], ys[1]] = [1, 2]
  return xs[0]
}
export function moving(n: number): number { // a loop over xs, which its body changes
  const xs = [1, 2]
  for (const x of xs) if (xs.length < 5) xs.push(x + n)
  return xs.length
}
export function growing(xs: number[]): number { // a loop over all, which its body changes
  const all = new Set(xs)
  for (const x of all) if (all.size < 9) all.add(x + 1)
  return all.size
}
export function sharing(xs: number[]): number { // arrays that may be the same one and change
  const a = new Set(xs), b = a
  b.add(1)
  return a.size
}
export function halffull(n: number): number[][] { // an array of holes
  const out: number[][] = new Array(5)
  for (let i = 0; i < 5; i++) { if (i === n) continue; out[i] = [i] }
  return out
}
export function peeking(n: number): number { // an array of holes
  const out: number[][] = new Array(3)
  let sum = 0
  for (let i = 0; i < 3; i++) { sum += out.length; out[i] = [i + n] }
  return sum
}
export function twice(n: number): number { return n + n++ + n } // n used and changed in one statement
export function maybe(n: number): number { return n > 3 ? n++ + n : 0 } // a change inside a condition
export function falling(n: number): number { // a case that falls through
  switch (n) { case 1: n++; case 2: n++ }
  return n
}
export function leaving(n: number): number { // a break in the middle of a case
  switch (n) { case 1: if (n > 0) break; n++; break; default: n-- }
  return n
}
export function caught(n: number): number { try { return n } catch { return 0 } } // try
export function curve(x: number): number { return Math.sin(x) } // Math.sin, whose last digit may differ, without a tolerance
export function local(s: string, t: string): number { return s.localeCompare(t) } // the string method localeCompare
export function normal(s: string): string { return s.normalize("NFD") } // the string method normalize
export function empties(s: string): string { return s.replace(/(a*)*/g, "") } // a regular expression with a repeated part that can be empty
export function sticky(s: string): boolean { return /a/y.test(s) } // a regular expression with the flag y
export function nested(n: number): number { const f = (...xs: number[]) => xs.length; return f(n) } // an argument of a function inside
export function tangled(n: number): number { let k = 1; const f = () => { k += n; return k }; return k + f() } // k used in a statement that calls f, which changes it
export function fed(n: number): number { // a loop over xs, which its body changes
  const xs = [1, 2], more = (x: number) => { if (xs.length < 9) xs.push(x) }
  for (const x of xs) more(x + n)
  return xs.length
}
const applied = (xs: number[], f: (x: number, i: number) => number): number[] => xs.map(f)
export function lending(xs: number[], f: (x: number) => number): number[] { return applied(xs, f) } // a function of another type
export function pushed(n: number): number { // arrays that may be the same one and change
  const o: Record<string, number[]> = {}
  o["a"] = [n]
  const a = o["a"]
  o["a"].push(1)
  return a.length
}
export function poured(xs: number[], ys: number[]): void { for (const y of ys) xs.push(y) } // xs, which changes and could be the same as ys
export function renewed(xs: number[]): number { xs.push(1); xs = []; xs.push(2); return xs.length } // another value for xs, which also changes
const grow = (xs: number[]): number => xs.push(1)
export function counting(n: number): number { // all used and changed in one statement
  const all = [n]
  return all.length + grow(all)
}
export function lent(n: number): number { // an array from a function inside
  const xs = [1, n], all = () => xs, ys = all()
  ys.push(1)
  return xs.length
}
export function told(n: number | null | undefined): number { return n === null ? 1 : 2 } // null told apart from undefined
export function object(n: number): number { const o = { n }; return o.n } // an object
export function big(n: number): number { return Number(BigInt(3)) + n } // a call to BigInt
export function compared(n: number): boolean { const a = [n]; return a === [n] } // two arrays compared
'''


def run(*args):
    return subprocess.run([str(ROOT / "paint2blood"), *map(str, args)], capture_output=True, text=True)


@unittest.skipUnless(shutil.which("node"), "needs node")
class DraftTypeScript(unittest.TestCase):
    def draft(self, name, source, *options, tolerance=0):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = pathlib.Path(folder.name)
        (root / f"{name}.ts").write_text(source)
        port = root / "port"
        done = run("prime", root / f"{name}.ts", port)
        self.assertEqual(done.returncode, 0, done.stderr)
        if tolerance:
            config = json.loads((port / "paint.json").read_text())
            (port / "paint.json").write_text(json.dumps({**config, "tolerance": tolerance}))
        done = run("draft", port, *options)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return port, done.stdout

    def test_what_javascript_does_is_kept(self):
        port, out = self.draft("fine", FINE, "--seed", 5)
        names = re.findall(r"^(?:export )?(?:function|const) (\w+)(?: = )?\(", FINE, re.M)
        for name in names:
            with self.subTest(name):
                self.assertRegex(out, rf"█ fine\.{name} +drafted, \d+ inputs")
        self.assertIn(f"{len(names)} of {len(names)} unwritten functions drafted", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_generics_and_any_number_of_arguments(self):
        port, out = self.draft("open", OPEN, "--seed", 5)
        self.assertIn("6 of 6 unwritten functions drafted", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/open.blood").read_text()
        for line in ["largest(xs: Vec<f64>, first: f64) -> f64", "size(xs: Vec<f64>) -> f64", "named(key: str) -> str", "together(first: f64, rest: Vec<f64>) -> f64",
                     "// open.size, line 18 of the original"]:
            self.assertIn(line, text)
        self.assertEqual(run("bench", port).returncode, 0)

    def test_what_a_type_leaves_open_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, "closed.ts").write_text(CLOSED)
            out = run("scan", d).stdout
            self.assertIn("closed.first: is generic", out)
            # The keys that it names say that it is an object.
            self.assertIn("░ closed.read(Map<str, f64>, str) -> f64", out)

    def test_reasons_name_the_type(self):
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, "named.ts").write_text("interface Foo { run(): void }\nexport function all(x: number, foos: Iterable<Foo>): number { return x }\n"
                                                   "export function big(x: number): bigint { return BigInt(x) }\n"
                                                   "export function long(f: (value: number, index: number, all: Array<Map<Foo, Foo>>) => Promise<void>): number { return f.length }\n")
            out = run("scan", d).stdout
        self.assertIn("· named.all: argument foos has an unsupported type: Iterable<Foo>\n", out)
        self.assertIn("· named.big: return type is unsupported: bigint\n", out)
        self.assertIn("argument f has an unsupported type: (value: number, index: number, all: Array<Map<Foo, Foo>>)...\n", out)

    def test_functions_that_give_back_a_function(self):
        port, out = self.draft("both", BOTH, "--seed", 5)
        self.assertIn("13 of 14 unwritten functions drafted", out)
        self.assertRegex(out, r"░ both\.calls +can't translate")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/both.blood").read_text()
        for line in ["plus(a: f64, b: f64) -> f64", "colour(r: f64, g: f64, text: str) -> str", "multi(sep: str, a: str, b: str) -> str", "// both.multi, line 17 of the original"]:
            self.assertIn(line, text)
        self.assertEqual(run("bench", port).returncode, 0)

    def test_what_is_kept_between_two_calls_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            pathlib.Path(d, "kept.ts").write_text(KEPT)
            out = run("scan", d).stdout
        for name in re.findall(r"function (\w+)", KEPT):
            self.assertIn(f"· kept.{name}: return type is unsupported: ", out)

    def test_patterns_that_read_characters(self):
        port, out = self.draft("chars", CHARS, "--seed", 5)
        self.assertIn("12 of 12 unwritten functions drafted", out)
        self.assertTrue((port / "src/runes.blood").exists())
        done = run("check", port, "--all", "--seed", 6, "--cases", 1000)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_methods(self):
        port, out = self.draft("classes", CLASSES, "--seed", 5)
        for name in ["Stack_new", "Stack_size", "Stack_push", "Stack_pop", "Stack_addAll", "Stack_clear", "Stack_drain", "Stack_twice", "Counter_add", "Counter_most", "Counter_latest",
                     "Point_new", "Point_move", "Point_length", "Bag_new", "Bag_sum", "Late_new", "Base_up", "Leaky_own", "Closed_push", "Sets_find", "Sets_same", "Sets_loop", "Tree_put", "Tree_first"]:
            with self.subTest(name):
                self.assertRegex(out, rf"█ classes\.{name} +drafted, \d+ inputs")
        for name, why in [("Bag_put", "this_xs, which changes and could be the same as this_other"), ("Bag_swap", "this_xs, which changes and could be the same as this_other"),
                          ("Leaky_push", "this_xs, which changes and could be the same as xs"), ("Sets_mix", "this_n used and changed in one statement"), ("reads", "xs used and changed in one statement")]:
            with self.subTest(name):
                self.assertRegex(out, rf"░ classes\.{name} +can't translate {why}")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/classes.blood").read_text()
        for line in ["stack_push(this: Stack, x: f64) -> Stack", "stack_pop(this: Stack) -> (Option<f64>, Stack)", "counter_add(this: Counter, word: str, by: f64) -> (f64, Counter)", "stack_twice(n: f64) -> f64"]:
            self.assertIn(line, text)
        self.assertRegex(run("bench", port).stdout, r"classes\.Stack_push +[\d.]+ .s +[\d.]+ .s")
        out = run("scan", port.parent / "classes.ts").stdout
        self.assertIn("░ classes.More_up(classes.More) -> (f64, classes.More)", out)
        self.assertIn("· classes.Hidden_next: is a method of a class with # names", out)
        self.assertIn("· classes.Closed_later: return type is unsupported: ", out)
        self.assertIn("· classes.Closed_whole: changes outer variables", out)

    def test_lists_and_trees(self):
        port, out = self.draft("links", LINKS, "--seed", 5)
        self.assertIn("15 of 16 unwritten functions drafted and matching the original, 1 drafted but not checked", out)
        self.assertRegex(out, r"▒ links\.knot +drafted, not checked: only 0 usable inputs")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        self.assertIn("pub fn chain_drop(this: Chain, value: f64) -> (bool, Chain)", (port / "src/links.blood").read_text())
        self.assertIn("struct LinksLink", (port / "src/linked.blood").read_text())
        self.assertRegex(run("bench", port).stdout, r"links\.Chain_reverse +[\d.]+ .s +[\d.]+ .s")

    def test_objects_in_arrays(self):
        port, out = self.draft("objs", OBJECTS, "--seed", 5)
        self.assertIn("26 of 31 unwritten functions drafted and matching the original, 0 drafted but not checked", out)
        for name, why in [("tagged", "an expression whose value isn't used"), ("sortEdges", "such a sort"), ("order", "L:objs.Item.price used and changed in one statement")]:
            with self.subTest(name):
                self.assertRegex(out, rf"░ objs\.{name} +can't translate {why}")
        self.assertRegex(out, r"░ objs\.through ")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        # What only reads an object does that without the lists; others that have them call the other one.
        text = (port / "src/objs.blood").read_text()
        self.assertRegex(text, r"pub fn tag_count\(x: Item\) -> f64 fails \{ paint\.Raise \} \{\n    return if x\.tags")
        self.assertIn("pub fn tag_count_linked(x: u64, mut lists__: linked.Heap) -> f64", text)

    def test_objects_that_change_where_they_are(self):
        port, out = self.draft("places", PLACES, "--seed", 5)
        self.assertIn("23 of 30 unwritten functions drafted and matching the original, 0 drafted but not checked", out)
        for name, why in [("given", "arrays that may be the same one and change: b.xs, c"), ("rows2", "arrays that may be the same one and change: b.g, b.xs"), ("calls", "L:places.Box.n used and changed in one statement")]:
            with self.subTest(name):
                self.assertRegex(out, rf"░ places\.{name} +can't translate {why}")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/places.blood").read_text()
        self.assertIn("    let this = this.clone()\n    stack_push_in_place(mut this, x)?\n    this\n", text)
        self.assertIn("    let given_1__: f64 = ecma.num(this.xs, 0.0) + x\n        places.stack_push_in_place(mut this, given_1__)?", text)
        # Both names could be of one object here.
        self.assertIn("pub fn other_linked(b: u64, c: u64, mut lists__: linked.Heap)", text)

    def test_objects_as_their_class_makes_them(self):
        port, out = self.draft("made", MADE, "--seed", 5)
        for name in ["Heap_right", "Heap_swap", "Heap_up"]:
            with self.subTest(name):
                self.assertRegex(out, rf"█ made\.{name} +drafted, .* on objects as the class makes them")
        self.assertRegex(out, r"█ made\.Heap_size +drafted, 300 inputs, \d+ distinct results\n")
        self.assertRegex(out, r"▓ made\.Groups_join +drafted, only for objects made with small whole numbers")
        self.assertEqual(json.loads((port / "paint.json").read_text())["domains"]["made.Groups_join"], {"this": {"near": True}})
        for seed in [6, 7]:
            done = run("check", port, "--all", "--seed", seed)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        # A method that is wrong for such an object is still told from one that is right.
        source = port / "src/made.blood"
        source.write_text(source.read_text().replace("(at - 1.0) / 2.0", "(at - 1.0) / 3.0"))
        self.assertRegex(run("check", port, "--seed", 6).stdout, r"✗ made\.Heap_push +differs")

    def test_classes_that_extend_another(self):
        port, out = self.draft("ext", EXTENDS, "--seed", 5)
        self.assertIn("23 of 23 unwritten functions drafted and matching the original", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (port / "src/ext.blood").read_text()
        for line in ["// ext.Cube_volume, line 5 of the original", "// ext.Square_label, line 2 of the original", "pub fn cube_shape_grow(this: Cube, by: f64) -> Cube"]:
            self.assertIn(line, text)

    def test_any_object_and_functions_that_only_throw(self):
        port, out = self.draft("any", ANY, "--seed", 5)
        for name in ["keep", "drop", "each", "some", "byKey", "check", "try2", "sorted", "nothing", "nul"]:
            with self.subTest(name):
                self.assertRegex(out, rf"█ any\.{name} +drafted")
        self.assertRegex(out, r"[█▓] any\.reach +drafted")
        for name, why in [("open", "seen, which changes and could be the same as graph"), ("hidden", "a, which changes and could be the same as b"), ("shared", "arrays that may be the same one and change: row, graph")]:
            with self.subTest(name):
                self.assertRegex(out, rf"░ any\.{name} +can't translate {why}")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/any.blood").read_text()
        self.assertIn("pub fn check(xs: Vec<f64>) -> () fails", text)
        self.assertIn("pub fn keep(obj: Map<str, f64>, keys: Vec<str>) -> Map<str, f64>", text)

    def test_values_of_any_type(self):
        port, out = self.draft("un", UNKNOWN, "--seed", 5)
        for name in ["isNil", "isNull", "which", "same", "keys", "plain", "isMap", "either", "given", "safe", "order", "any", "Bag_put", "Bag_has", "fill", "tail"]:
            with self.subTest(name):
                self.assertRegex(out, rf"█ un\.{name} +drafted")
        for name in ["toNumber", "less", "joined", "first"]:
            with self.subTest(name):
                self.assertRegex(out, rf"[█▓] un\.{name} +drafted")
        self.assertRegex(out, r"▓ un\.joined +drafted, only for values that aren't functions, symbols or objects of a class such as Map")
        self.assertRegex(out, r"░ un\.one +can't translate two values of any type that may be the same one")
        self.assertRegex(out, r"░ un\.told +translated, but it differs: told\(null\)")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/un.blood").read_text()
        self.assertIn("pub fn is_nil(x: js.Value) -> bool", text)
        self.assertIn("pub fn either(x: js.Value) -> str", text)

    def test_types_without_an_end(self):
        """A type that holds itself in lists doesn't stop the scan of the others."""
        with tempfile.TemporaryDirectory() as d:
            (pathlib.Path(d) / "deep.ts").write_text("""type Deep<T> = string | number | Deep<T[]>[]
type Json = string | number | Json[]
export function size(x: Json): number { return typeof x === "object" ? x.length : 1 }
export function grow<T>(x: Deep<T>): number { return typeof x === "object" ? x.length : 1 }
export function twice(n: number): number { return n * 2 }
""")
            done = run("scan", pathlib.Path(d))
            self.assertIn("deep.twice(f64) -> f64", done.stdout, done.stderr)
            self.assertIn("deep.size", done.stdout)

    def test_keys_of_objects(self):
        with tempfile.TemporaryDirectory() as d:
            root, port = pathlib.Path(d, "keys"), pathlib.Path(d, "port")
            root.mkdir()
            for name, text in KEYS.items():
                (root / name).write_text(text)
            self.assertIn("keys.bad: depends on consts.ts", run("scan", root).stdout)
            run("prime", root, port)
            out = run("draft", port, "--seed", 5).stdout
            for name in ["has", "hasAny", "half", "wides", "keysIn", "total", "toKey", "inside", "count"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"[█▓] keys\.{name} +drafted")
            self.assertRegex(out, r"░ keys\.drop +can't translate a loop over an object that it changes")
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_groups_again_and_values_given_later(self):
        port, out = self.draft("more", AGAIN, "--seed", 5)
        for name in ["deep", "twice", "pairs", "bound", "letters", "get"]:
            with self.subTest(name):
                self.assertRegex(out, rf"[█▓] more\.{name} +drafted")
        for name in ["stale", "maybe1"]:
            with self.subTest(name):
                self.assertRegex(out, rf"░ more\.{name} +can't translate a regular expression with \\1")
        texts = [a + b + c + d for a in "\"'[a" for b in ["", "\\", "a", "b\"", "''"] for c in ["", "'", "\"", ".", "ab"] for d in ["", "]", "'", "\"", "a"]]
        config = json.loads((port / "paint.json").read_text())
        config["domains"].update({f"more.{name}": {"s": {"values": texts}} for name in ["quoted", "deep", "twice", "pairs"]})
        (port / "paint.json").write_text(json.dumps(config))
        out = run("check", port, "--seed", 6).stdout
        self.assertIn(" 0 differ", out)
        self.assertRegex(out, r"█ more\.quoted +painted")

    def test_functions_that_may_be_left_out(self):
        port, out = self.draft("opt", OPTIONAL, "--seed", 5)
        for name in ["times", "uniq", "keys", "mapped", "filtered", "passed", "given", "without", "written", "sure", "texts", "label", "around"]:
            with self.subTest(name):
                self.assertRegex(out, rf"█ opt\.{name} +drafted")
        self.assertRegex(out, r"░ opt\.tallied +can't translate a function that uses what is around it")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/opt.blood").read_text()
        self.assertIn("pub fn mapped(xs: Vec<f64>, f: Option<fn(f64) -> f64>) -> Vec<f64>", text)
        self.assertIn("fn written_given_1(i: f64) -> f64 {\n    i * 2.0\n}", text)

    def test_changes_that_only_happen_when_asked_for(self):
        port, out = self.draft("chg", CHANGES, "--seed", 5)
        self.assertIn("4 of 4 unwritten functions drafted and matching the original", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_ways_into_an_object(self):
        port, out = self.draft("paths", PATHS, "--seed", 5)
        for name in ["split", "ends", "add", "walk", "look", "has", "from", "into"]:
            with self.subTest(name):
                self.assertRegex(out, rf"[█▓] paths\.{name} +drafted")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/paths.blood").read_text()
        self.assertIn("pub fn from(path: str, o: js.Value) -> js.Value", text)

    def test_names_of_the_language_and_lists_in_lists(self):
        port, out = self.draft("named", NAMED, "--seed", 5)
        for name in ["odd", "size", "shown", "spreads", "flat"]:
            with self.subTest(name):
                self.assertRegex(out, rf"[█▓] named\.{name} +drafted")
        for name in ["isBuffer", "symbols"]:
            self.assertRegex(out, rf"[█▒] named\.{name} +drafted")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        self.assertIn("pub fn flat(xs: js.Value, depth: f64) -> Vec<js.Value>", (port / "src/named.blood").read_text())

    def test_what_the_adapter_fails_on_stops_nothing_else(self):
        """A sum this long is deeper than the adapter's own calls can go, and the brackets than TypeScript's."""
        long = " + ".join(["a"] * 6000)
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "deep", pathlib.Path(d) / "port"
            src.mkdir()
            (src / "long.ts").write_text(f"export function long(a: number): number {{ return {long} }}\nexport function wide<T>(xs: T[], a: number): number {{ return xs.length + {long} }}\n"
                                         "export function calls(a: number): number { return long(a) }\nexport function first<T>(xs: T[]): T | undefined { return xs[0] }\n")
            (src / "nested.ts").write_text(f"export function nested(a: number): number {{ return {'(' * 9000}a{')' * 9000} }}\n")
            (src / "fine.ts").write_text("export function next(n: number): number { return n + 1 }\n")
            scan = run("scan", src)
            self.assertEqual(scan.returncode, 0, scan.stderr)
            for name in ["long", "wide"]:
                self.assertIn(f"· long.{name}: the adapter failed on it: RangeError: ", scan.stdout)
            self.assertIn("· long.calls: calls long, which can't be painted", scan.stdout)
            self.assertIn("skipped nested.ts: too deep to be read", scan.stderr)
            self.assertIn("░ long.first(", scan.stdout)
            run("prime", src, port)
            # TypeScript may not get to the end of the long file either.
            self.assertRegex(run("draft", port, "--seed", 5).stdout, r"█ fine\.next +drafted")

    def test_copies_for_other_types_and_functions(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in COPIES.items():
                (pathlib.Path(d) / "copies").mkdir(exist_ok=True)
                (pathlib.Path(d) / "copies" / name).write_text(text)
            port = pathlib.Path(d) / "port"
            run("prime", pathlib.Path(d) / "copies", port)
            out = run("draft", port, "--seed", 5).stdout
            for name in ["union", "mean", "labels", "scaled", "longest", "parted", "firsts", "added", "kept"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ copy\.{name} +drafted")
            self.assertRegex(out, r"░ copy\.counted +can't translate a function that uses what is around it")
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
            text = (port / "src/copy.blood").read_text()
            self.assertIn("/// Part of longest.\nfn longest_total(xs: Vec<str>, least_for_of: f64) -> f64", text)
            self.assertIn("return copy.longest_total(words, least)?", text)

    def test_objects_with_anything_in_them(self):
        port, out = self.draft("things", ANYTHING, "--seed", 5)
        self.assertIn("0 left as stubs", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/things.blood").read_text()
        self.assertIn("pub fn renamed(o: Map<str, js.Value>, from: str, to: str) -> Map<str, js.Value>", text)

    def test_lists_under_a_name_and_never_empty(self):
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "lists", pathlib.Path(d) / "port"
            src.mkdir()
            for name, text in LISTS.items():
                (src / name).write_text(text)
            run("prime", src, port)
            out = run("draft", port, "--seed", 5).stdout
            self.assertIn("14 of 14 unwritten functions drafted and matching the original", out)
            self.assertIn("14 painted, 0 differ", run("check", port, "--all", "--seed", 6).stdout)
            text = (port / "src/lists.blood").read_text()
            self.assertIn("pub fn chunk(data: Vec<f64>, size: f64) -> Vec<Vec<f64>>", text)
            self.assertIn("pub fn first_by(data: Vec<f64>) -> f64", text)

    def test_objects_by_their_keys(self):
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "keyed", pathlib.Path(d) / "port"
            src.mkdir()
            for name, text in KEYED.items():
                (src / name).write_text(text)
            run("prime", src, port)
            out = run("draft", port, "--seed", 5).stdout
            for name in ["mapValues", "mapped", "invert", "pickBy", "omit", "pick", "prop", "countBy", "isNullish"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ objects\.{name} +drafted")
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
            text = (port / "src/objects.blood").read_text()
            self.assertIn("pub fn invert(data: Map<str, str>) -> Map<str, str>", text)

    def test_questions_to_what_may_be_missing(self):
        port, out = self.draft("asked", ASKED, "--seed", 5)
        self.assertIn("8 of 8 unwritten functions drafted and matching the original", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_helpers_that_call_with_all_arguments(self):
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "purry", pathlib.Path(d) / "port"
            for name, text in PURRY.items():
                (src / name).parent.mkdir(parents=True, exist_ok=True)
                (src / name).write_text(text)
            run("prime", src, port)
            out = run("draft", port, "--seed", 5).stdout
            for name in ["add", "doubled", "more", "by"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ last\.{name} +drafted")
            done = run("check", port, "--all", "--seed", 6).stdout
            self.assertIn(" 0 differ", done)
            self.assertRegex(done, r"· last\.never +can't be painted  depends on an unknown name arguments")

    def test_what_is_only_handed_on_is_a_number(self):
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "on", pathlib.Path(d) / "port"
            src.mkdir()
            for name, text in HANDED_ON.items():
                (src / name).write_text(text)
            run("prime", src, port)
            out = run("draft", port, "--seed", 5).stdout
            self.assertIn("8 of 9 unwritten functions drafted and matching the original", out)
            # This one asks what it has, and hands on texts.
            self.assertRegex(out, r"░ on\.typed +can't translate str used as f64")
            done = run("check", port, "--all", "--seed", 6).stdout
            self.assertIn("8 painted, 0 differ", done)
            self.assertRegex(done, r"· on\.big +can't be painted")

    def test_objects_with_a_few_names_more(self):
        port, out = self.draft("more", MORE, "--seed", 5)
        self.assertIn("6 of 6 unwritten functions drafted and matching the original", out)
        done = run("check", port, "--all", "--seed", 6).stdout
        self.assertIn("6 painted, 0 differ", done)
        self.assertRegex(done, r"· more\.tap +can't be painted  argument fn has an unsupported type: \(x: T\) => void|· more\.tap +can't be painted  argument fn has an unsupported type: \(x: number\) => void")

    def forms(self, d, last):
        src, port = pathlib.Path(d) / "forms", pathlib.Path(d) / "port"
        for name, text in {**FORMS, "forms.ts": last}.items():
            (src / name).parent.mkdir(parents=True, exist_ok=True)
            (src / name).write_text(text)
        run("prime", src, port)
        return port, run("draft", port, "--seed", 5).stdout

    def test_the_form_with_all_arguments(self):
        with tempfile.TemporaryDirectory() as d:
            port, out = self.forms(d, FORMS["forms.ts"])
            for name in ["add", "reversed", "map", "sort", "swapIndices"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ forms\.{name} +drafted")
            done = run("check", port, "--all", "--seed", 6).stdout
            self.assertIn(" 0 differ", done)
            # This one hands its arguments on the other way around.
            self.assertRegex(done, r"· forms\.less +can't be painted")
            text = (port / "src/forms.blood").read_text()
            self.assertIn("of the original; the form that takes its data last is left out\npub fn add(value: f64, addend: f64) -> f64", text)
            self.assertIn("by only tried with functions that don't contradict themselves\npub fn sort(", text)

    def test_tuples_of_lists_and_names_that_are_defined(self):
        with tempfile.TemporaryDirectory() as d:
            port, out = self.forms(d, BESIDE)
            for name in ["swapProps", "fromKeys", "partition", "fromEntries"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ forms\.{name} +drafted")
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_what_libraries_are_made_of(self):
        port, out = self.draft("waiting", WAITING, "--seed", 5)
        self.assertRegex(out, r"░ waiting\.unique +can't translate a Set of such values")
        self.assertIn(" 1 left as stubs", out)
        self.assertIn("23 painted, 0 differ", run("check", port, "--seed", 6).stdout)

    def test_forms_of_what_is_elsewhere(self):
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "elsewhere", pathlib.Path(d) / "port"
            for name, text in ELSEWHERE.items():
                (src / name).parent.mkdir(parents=True, exist_ok=True)
                (src / name).write_text(text)
            run("prime", src, port)
            out = run("draft", port, "--seed", 5).stdout
            for name in ["keys", "values", "clamp", "close"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ e\.{name} +drafted")
            done = run("check", port, "--all", "--seed", 6).stdout
            self.assertIn(" 0 differ", done)
            # Its type has a name that only the other file knows.
            self.assertRegex(done, r"· e\.hidden +can't be painted")

    def test_what_is_left_of_a_list_or_an_object(self):
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "left", pathlib.Path(d) / "port"
            src.mkdir()
            for name, text in REST.items():
                (src / name).write_text(text)
            run("prime", src, port)
            out = run("draft", port, "--seed", 5).stdout
            for name in ["clamp", "median", "zip", "range", "setPath", "intersection", "partition", "pair", "flipped", "size", "ask", "cut", "reversed", "sort", "wrap"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ left\.{name} +drafted")
            # No input is a list of functions.
            self.assertRegex(out, r"▒ left\.isPair +drafted, not checked: every input gives")
            self.assertRegex(out, r"░ left\.twice +can't translate two values of any type that may be the same one")
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_keys_of_anything(self):
        port, out = self.draft("opened", OPENED, "--seed", 5)
        for name in ["isArrayLike", "placesOf", "keys", "keysIn", "all", "values", "kindOf", "made", "same", "hasMessage"]:
            with self.subTest(name):
                self.assertRegex(out, rf"[█▓] opened\.{name} +drafted")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_values_of_any_type_that_change(self):
        port, out = self.draft("placed", PLACED, "--seed", 5)
        for name in ["assignOne", "put", "back", "part", "twice", "swapped"]:
            with self.subTest(name):
                self.assertRegex(out, rf"█ placed\.{name} +drafted")
        # What changes could be there under another name, or in something else.
        for name in ["alias", "inner", "held", "itself", "kept", "stored"]:
            with self.subTest(name):
                self.assertRegex(out, rf"░ placed\.{name} +can't translate an assignment inside Any")
        self.assertRegex(out, r"░ placed\.outer +can't translate a call to back, which changes what may have another name")
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_what_a_list_lacks_when_it_is_taken_apart(self):
        port, out = self.draft("lacks", LACKS, "--seed", 5)
        self.assertIn("6 of 6 unwritten functions drafted and matching the original", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)

    def test_lists_of_functions(self):
        port, out = self.draft("checks", CHECKS, "--seed", 5)
        self.assertIn("6 of 7 unwritten functions drafted and matching the original, 1 drafted but not checked", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        self.assertIn("pub fn all_pass(data: f64, fns: Vec<fn(f64) -> bool>) -> bool", (port / "src/checks.blood").read_text())

    def test_pairs_of_names_and_values(self):
        port, out = self.draft("pairs", PAIRS, "--seed", 5)
        self.assertIn("8 of 8 unwritten functions drafted and matching the original", out)
        self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
        text = (port / "src/pairs.blood").read_text()
        self.assertIn("pub fn to_entries(data: js.Value) -> Vec<(str, js.Value)>", text)

    def test_the_data_first_or_last(self):
        with tempfile.TemporaryDirectory() as d:
            src, port = pathlib.Path(d) / "either", pathlib.Path(d) / "port"
            src.mkdir()
            for name, text in EITHER.items():
                (src / name).write_text(text)
            run("prime", src, port)
            self.assertIn("10 of 10 unwritten functions drafted and matching the original", run("draft", port, "--seed", 5).stdout)
            done = run("check", port, "--all", "--seed", 6).stdout
            self.assertIn("10 painted, 0 differ", done)
            self.assertRegex(done, r"· last\.some +can't be painted  depends on an unknown name arguments")
            self.assertIn("pub fn pieces(data: Vec<f64>, size: f64) -> Vec<Vec<f64>> fails { paint.Raise } {\n    return last.in_pieces(data, size)?", (port / "src/last.blood").read_text())

    def test_iterators_as_arguments(self):
        port, out = self.draft("iters", ITERATORS, "--seed", 5)
        self.assertIn("9 of 9 unwritten functions drafted and matching the original", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (port / "src/iters.blood").read_text()
        self.assertIn("pub fn head(source: Vec<f64>) -> Option<f64>", text)
        for name in ["again", "kept", "gaps"]:
            with self.subTest(name):
                self.assertRegex(done.stdout, rf"· iters\.{name} +can't be painted")

    def test_iterators_as_results(self):
        port, out = self.draft("gens", LISTED, "--seed", 5)
        for name in ["evens", "pairs", "parts", "both", "nested", "count", "odd", "twice", "few", "rest", "again", "until"]:
            with self.subTest(name):
                self.assertRegex(out, rf"█ gens\.{name} +drafted, .*; as a list")
        self.assertRegex(out, r"█ gens\.sum +drafted, \d+ inputs, \d+ distinct results\n")
        self.assertIn("░ gens.first", out)
        done = run("check", port, "--all", "--seed", 6).stdout
        self.assertIn(" 0 differ", done)
        for name in ["forever", "asked"]:
            self.assertRegex(done, rf"· gens\.{name} +can't be painted")
        self.assertIn("// gens.evens, line 2 of the original; a list of all that it yields\npub fn evens(n: f64) -> Vec<f64>", (port / "src/gens.blood").read_text())

    def test_unions_of_different_types(self):
        port, out = self.draft("mix", MIXED, "--seed", 5)
        self.assertIn("12 of 12 unwritten functions drafted and matching the original", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (port / "src/mix.blood").read_text()
        for line in ["pub fn deep(k: js.Value) -> bool", "pub fn at(o: Map<str, f64>, k: str) -> f64", "pub fn sum(a: js.Value, b: js.Value) -> js.Value"]:
            self.assertIn(line, text)

    def test_whole_numbers_and_places(self):
        port, out = self.draft("whole", WHOLE, "--seed", 5)
        self.assertRegex(out, r"▓ whole\.swap +drafted, only for small whole numbers, with lists that they are places in")
        self.assertRegex(out, r"▓ whole\.perfect +drafted, only for whole numbers from (-1000 to 1000|0 to 30)")
        self.assertIn("3 matching only for the smaller numbers that are in paint.json now", out)
        domains = json.loads((port / "paint.json").read_text())["domains"]
        self.assertEqual(domains["whole.swap"], {name: {"near": True} for name in ["xs", "a", "b"]})
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_classes_that_extend_one_of_another_file(self):
        with tempfile.TemporaryDirectory() as d:
            for name, text in FAR.items():
                (pathlib.Path(d) / "far" / name).parent.mkdir(parents=True, exist_ok=True)
                (pathlib.Path(d) / "far" / name).write_text(text)
            port = pathlib.Path(d) / "port"
            run("prime", pathlib.Path(d) / "far", port)
            out = run("draft", port, "--seed", 5).stdout
            for name in ["square.Square_new", "square.Square_label", "square.Square_grow", "square.Square_both", "square.Square_turn", "square.Square_large", "cube.Cube_grow", "cube.Cube_volume", "cube.Tile_twice", "cube.use"]:
                with self.subTest(name):
                    self.assertRegex(out, rf"█ {re.escape(name)} +drafted")
            for name, why in [("cube.Other_what", "extends one that isn't in the project"), ("low.Low_grown", "")]:
                self.assertRegex(run("scan", pathlib.Path(d) / "far").stdout + out, rf"[·░] {re.escape(name)}.*{why}")
            # hidden() isn't exported.
            self.assertRegex(out, r"░ square\.Square_strange ")
            self.assertIn(" 0 differ", run("check", port, "--seed", 6).stdout)
            self.assertIn("high: 50.0", (port / "src/square.blood").read_text())

    def test_counters(self):
        port, out = self.draft("count", COUNTERS, "--seed", 5)
        self.assertIn("14 of 14 unwritten functions drafted and matching the original", out)
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = (port / "src/count.blood").read_text()
        for line in ["let mid: i64 = ecma.floor_of(lo + hi, 2)", "let j: i64 = ecma.product(i, i)", "let i: f64 = n / 2.0", "total += "]:
            self.assertIn(line, text)

    def test_values_that_are_handed_over(self):
        port, out = self.draft("handed", HANDED, "--seed", 5)
        self.assertIn("7 of 7 unwritten functions drafted and matching the original", out)
        done = run("check", port, "--all", "--seed", 6, "--cases", 1000)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("out.push(y)", (port / "src/handed.blood").read_text())

    def test_one_that_only_fails_is_not_timed(self):
        port, out = self.draft("fails", "export function no(n: number): number { if (n > 0) throw new RangeError(); throw new TypeError() }\nexport function yes(n: number): number { return n + 1 }\n")
        self.assertIn("2 of 2 unwritten functions drafted", out)
        done = run("bench", port)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(done.stdout, r"fails\.yes +[\d.]+ .s")
        self.assertNotRegex(done.stdout, r"fails\.no +[\d.]+ .s")

    def test_shorter_ways_to_write_it(self):
        source = r'''
export function repeated(s: string, times: number = s.length % 3 + 1): string { return s + times }
export function shout(word: string): string { return `<${word.toUpperCase()}>` }
export function loud(s: string): string { return s.replace(/[a-z]+/g, shout) }
export function halved(n: number): number { if (n % 2 !== 0) throw Error("odd"); return n / 2 }
export function lastEven(xs: number[]): number { let i; let found = -1; for (i = 0; i < xs.length; i++) if (Math.trunc(xs[i]) % 2 === 0) found = i; return found }
export function numeric(s: string): string { return s.match(/^[0-9]+$/) ? "digits" : "other" }
'''
        port, out = self.draft("short", source, "--seed", 5)
        for name in re.findall(r"function (\w+)", source):
            with self.subTest(name):
                self.assertRegex(out, rf"█ short\.{name} +drafted, \d+ inputs")
        done = run("check", port, "--all", "--seed", 6)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_what_is_not_sure_is_refused(self):
        port, out = self.draft("refused", REFUSED)
        reasons = re.findall(r"^export function (\w+)\(.*// (.+)$", REFUSED, re.M)
        self.assertGreater(len(reasons), 20)
        for name, why in reasons:
            with self.subTest(name):
                self.assertRegex(out, rf"░ refused\.{name} +can't translate {re.escape(why)}")
        text = (port / "src/refused.blood").read_text()
        self.assertEqual(text.count('kind: "Unpainted"'), len(reasons))

    def test_a_difference_is_put_back(self):
        """Half of a surrogate pair can't be a Blood str, and passing one on stops the port."""
        port, out = self.draft("cut", "function size(s: string): number { const n = s.length; return n }\n"
                                      "export function first(s: string): number { return s === '' ? 0 : size(s[0]) + s.length }\n")
        self.assertRegex(out, r"░ cut\.first +translated, but it differs: first\(")
        self.assertIn('kind: "Unpainted"', (port / "src/cut.blood").read_text())

    def test_sines_need_a_tolerance(self):
        _, out = self.draft("wave", "export const wave = (x: number): number => Math.sin(x) + Math.log(x * x + 1) + Math.abs(x) ** 0.3\n", tolerance=1e-9)
        self.assertIn("1 of 1 unwritten functions drafted and matching", out)

    def test_written_bodies_are_left_alone(self):
        port, _ = self.draft("own", "export function next(n: number): number { return n + 1 }\n")
        source = port / "src/own.blood"
        mine = source.read_text().replace("return n + 1.0", "return 1.0 + n")
        self.assertIn("1.0 + n", mine)
        source.write_text(mine)
        self.assertIn("Every function already has a body", run("draft", port).stdout)
        self.assertEqual(source.read_text(), mine)

    def test_a_port_with_its_own_ecma_is_left_alone(self):
        port, _ = self.draft("own", "export function next(n: number): number { return n + 1 }\n")
        (port / "src/ecma.blood").write_text("namespace ecma\n")
        self.assertIn("rename yours", run("draft", port).stderr)

    def test_example(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            shutil.copy(ROOT / "examples/typescript/kit.ts", root)
            port = root / "port"
            run("prime", root / "kit.ts", port)
            shutil.copy(ROOT / "examples/typescript/port/paint.json", port)
            self.assertIn("8 of 8 unwritten functions drafted", run("draft", port).stdout)
            self.assertIn("8 painted, 0 differ", run("check", port, "--all").stdout)


if __name__ == "__main__":
    unittest.main()
