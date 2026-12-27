// Chess rules for the page: what may move where. The opponent is elsewhere, in sunfish.wasm.
export const START = 'rnbqkbnrpppppppp................................PPPPPPPPRNBQKBNR'
export const name = i => 'abcdefgh'[i & 7] + (8 - (i >> 3))
export const at = s => 'abcdefgh'.indexOf(s[0]) + (8 - s[1]) * 8
const white = p => p !== '.' && p < 'a'
const KNIGHT = [[1, 2], [2, 1], [2, -1], [1, -2], [-1, -2], [-2, -1], [-2, 1], [-1, 2]]
const CROSS = [[1, 0], [-1, 0], [0, 1], [0, -1]], SLANT = [[1, 1], [1, -1], [-1, 1], [-1, -1]]
const WAYS = { n: KNIGHT, b: SLANT, r: CROSS, q: [...CROSS, ...SLANT], k: [...CROSS, ...SLANT] }

export const start = () => ({ board: [...START], turn: 'w', castle: 'KQkq', ep: -1, quiet: 0, seen: [] })

const attacked = (b, i, by) => {
  const x = i & 7, y = i >> 3
  const is = (cx, cy, kinds) => cx >= 0 && cx < 8 && cy >= 0 && cy < 8 && (p => p !== '.' && white(p) === (by === 'w') && kinds.includes(p.toLowerCase()))(b[cy * 8 + cx])
  const step = by === 'w' ? 1 : -1
  if (is(x - 1, y + step, 'p') || is(x + 1, y + step, 'p')) return true
  if (KNIGHT.some(([dx, dy]) => is(x + dx, y + dy, 'n')) || WAYS.k.some(([dx, dy]) => is(x + dx, y + dy, 'k'))) return true
  for (const [ways, kinds] of [[CROSS, 'rq'], [SLANT, 'bq']]) for (const [dx, dy] of ways) {
    let cx = x + dx, cy = y + dy
    while (cx >= 0 && cx < 8 && cy >= 0 && cy < 8 && b[cy * 8 + cx] === '.') { cx += dx; cy += dy }
    if (is(cx, cy, kinds)) return true
  }
  return false
}
export const check = (g, side = g.turn) => attacked(g.board, g.board.indexOf(side === 'w' ? 'K' : 'k'), side === 'w' ? 'b' : 'w')

export const play = (g, m) => {
  const b = [...g.board], p = b[m.from], kind = p.toLowerCase(), taken = m.ep ? b[m.ep] : b[m.to]
  b[m.to] = m.prom ? (g.turn === 'w' ? m.prom.toUpperCase() : m.prom) : p
  b[m.from] = '.'
  if (m.ep) b[m.ep] = '.'
  if (kind === 'k' && Math.abs(m.to - m.from) === 2) {
    const [a, z] = m.to > m.from ? [m.to + 1, m.to - 1] : [m.to - 2, m.to + 1]
    b[z] = b[a]; b[a] = '.'
  }
  let castle = g.castle
  for (const [i, c] of [[60, 'KQ'], [4, 'kq'], [63, 'K'], [56, 'Q'], [7, 'k'], [0, 'q']]) if (m.from === i || m.to === i) for (const x of c) castle = castle.replace(x, '')
  const seen = [...g.seen, g.board.join('') + g.turn + g.castle + g.ep]
  return { board: b, turn: g.turn === 'w' ? 'b' : 'w', castle, ep: kind === 'p' && Math.abs(m.to - m.from) === 16 ? (m.from + m.to) / 2 : -1, quiet: kind === 'p' || taken !== '.' ? 0 : g.quiet + 1, seen }
}

export const moves = g => {
  const b = g.board, own = g.turn === 'w', out = []
  const add = (from, to, more) => {
    const m = { from, to, ...more }
    if (!check(play(g, m), g.turn)) out.push(m)
  }
  b.forEach((p, i) => {
    if (p === '.' || white(p) !== own) return
    const x = i & 7, y = i >> 3, kind = p.toLowerCase()
    if (kind === 'p') {
      const d = own ? -1 : 1, last = own ? 0 : 7, go = (to, more) => { if (to >> 3 === last) for (const prom of 'qnrb') add(i, to, { ...more, prom }); else add(i, to, more) }
      if (b[i + d * 8] === '.') {
        go(i + d * 8)
        if (y === (own ? 6 : 1) && b[i + d * 16] === '.') go(i + d * 16)
      }
      for (const dx of [-1, 1]) {
        if (x + dx < 0 || x + dx > 7) continue
        const to = i + d * 8 + dx
        if (b[to] !== '.' && white(b[to]) !== own) go(to)
        else if (to === g.ep) go(to, { ep: to - d * 8 })
      }
      return
    }
    for (const [dx, dy] of WAYS[kind]) {
      let cx = x + dx, cy = y + dy
      while (cx >= 0 && cx < 8 && cy >= 0 && cy < 8) {
        const to = cy * 8 + cx
        if (b[to] === '.' || white(b[to]) !== own) add(i, to)
        if (b[to] !== '.' || kind === 'n' || kind === 'k') break
        cx += dx; cy += dy
      }
    }
    if (kind === 'k' && !check(g)) {
      const other = own ? 'b' : 'w'
      if (g.castle.includes(own ? 'K' : 'k') && b[i + 1] === '.' && b[i + 2] === '.' && !attacked(b, i + 1, other)) add(i, i + 2)
      if (g.castle.includes(own ? 'Q' : 'q') && b[i - 1] === '.' && b[i - 2] === '.' && b[i - 3] === '.' && !attacked(b, i - 1, other)) add(i, i - 2)
    }
  })
  return out
}

/** Why the game is over, or ''. */
export const over = g => {
  if (!moves(g).length) return check(g) ? 'mate' : 'stalemate'
  if (g.quiet >= 100) return 'fifty moves without a capture'
  const now = g.board.join('') + g.turn + g.castle + g.ep
  if (g.seen.filter(s => s === now).length >= 2) return 'the same position three times'
  const left = g.board.filter(p => p !== '.' && p.toLowerCase() !== 'k')
  return !left.length || (left.length === 1 && 'nb'.includes(left[0].toLowerCase())) ? 'too few pieces to win' : ''
}
export const text = m => name(m.from) + name(m.to) + (m.prom ?? '')
