/** A small library to paint. Two functions are left out on purpose. */

const HEX = "0123456789abcdef"

/** Lengths are in UTF-16 units, as everywhere in JavaScript. */
export function truncate(text: string, max: number, tail = "...") {
  if (text.length <= max) return text
  return text.slice(0, Math.max(0, max - tail.length)).toWellFormed() + tail
}

export function average(xs: number[]): number | undefined {
  if (xs.length === 0) return undefined
  let total = 0
  for (const x of xs) total += x
  return total / xs.length
}

const nibble = (n: number): string => HEX[n] ?? "?"

export function toHex(byte: number): string {
  if (!Number.isInteger(byte) || byte < 0 || byte > 255) throw new RangeError(`not a byte: ${byte}`)
  return nibble(byte >> 4) + nibble(byte & 15)
}

/** Math.round rounds halves up, toward positive infinity. */
export const roundHalfUp = (x: number) => Math.round(x)

export function distance(a: string, b: string): number {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const next = [i]
    for (let j = 1; j <= b.length; j++) {
      const swap = row[j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1)
      next.push(Math.min(row[j]! + 1, next[j - 1]! + 1, swap))
    }
    row = next
  }
  return row[b.length]!
}

export const either = (a: boolean, b: boolean | null) => a !== (b ?? false)

export function tally(words: string[]): Map<string, number> {
  const counts = new Map<string, number>()
  for (const word of words) counts.set(word, (counts.get(word) ?? 0) + 1)
  return counts
}

export function roll(sides: number): number {
  return Math.floor(Math.random() * sides) + 1
}
