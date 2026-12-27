import { start, moves, play, over, check, text, name } from '/chess/rules.js'
const $ = s => document.querySelector(s)
const board = $('#board'), KINDS = { p: 'pawn', n: 'knight', b: 'bishop', r: 'rook', q: 'queen', k: 'king' }
const BASE = '<path class="f" d="M9 35.5h22l-1.6-4.6H10.6z"/>'
const SHAPES = {
  p: '<path class="f" d="M20 7.5a5.2 5.2 0 0 0-3.3 9.2c-3 1.4-3.4 3.3-3.4 3.3h3.5c0 5-2 8-5.2 11h16.8c-3.2-3-5.2-6-5.2-11h3.5s-.4-1.9-3.4-3.3A5.2 5.2 0 0 0 20 7.5z"/>',
  r: '<path class="f" d="M10.5 6.500v6.700l3.200 2.800-1.100 15h14.800l-1.100-15 3.200-2.800V6.500h-4.300v3h-3.300v-3h-3.800v3h-3.300v-3z"/><path class="l" d="M13.700 16h12.600"/>',
  n: '<path class="f" d="M13 31c.2-6 5.700-7.700 5.800-12.200-2 1.700-4.200 1.500-5.300 3.300-1.200 1.900-3.700 1.800-4.600-.3-.7-1.700 1.900-4.600 3.200-7.900 1-2.600 2.500-4.300 4.700-5.300L16.500 4.500l4.300 2.800C27 8.200 30.300 14 30 21.500c-.1 3.800-.8 6.700-1.300 9.500z"/><path class="l" d="M16.300 13.200h.6M24.500 12.500c2 2.600 2.800 6 2.500 10"/>',
  b: '<path class="f" d="M20 4.300a2.300 2.300 0 0 0-1.500 4c-4 3-6 6.500-6 10 0 2.600 1.500 4.700 3.800 5.900L14 31h12l-2.300-6.800c2.300-1.200 3.800-3.300 3.800-5.900 0-3.500-2-7-6-10a2.300 2.300 0 0 0-1.500-4z"/><path class="l" d="M16 24.200h8M23.500 12.500 19 18"/>',
  q: '<path class="f" d="m6.500 12 4.700 19h17.600l4.700-19-6.700 7.500-1.500-11.700L20 18 14.700 7.800l-1.500 11.700z"/><circle class="f" cx="6.500" cy="10.600" r="2"/><circle class="f" cx="14.700" cy="6.500" r="2"/><circle class="f" cx="25.300" cy="6.500" r="2"/><circle class="f" cx="33.500" cy="10.600" r="2"/><path class="l" d="M11.800 26.500h16.400"/>',
  k: '<path class="f" d="M18.300 3.500v2.700h-2.800v3.200h2.800v3.300c-6-1.500-11 1.500-11 6.600 0 4.500 3.400 7 4 11.700h17.400c.6-4.700 4-7.200 4-11.700 0-5.100-5-8.100-11-6.600V9.400h2.800V6.200h-2.800V3.500z"/><path class="l" d="M20 13v11.500M12 26.800h16"/>',
}
const piece = p => `<svg class="piece ${p < 'a' ? 'white' : 'red'}" viewBox="4 2.500 32 34" aria-hidden="true">${SHAPES[p.toLowerCase()]}${BASE}</svg>`

// A stain: a ragged blot with a few drops around it. The same square and number give the same one.
const stain = seed => {
  let n = seed * 9301 + 49297
  const roll = () => (n = (n * 1103515245 + 12345) % 2147483648) / 2147483648
  const blot = (x, y, r, k) => {
    const p = Array.from({ length: k }, (_, i) => { const a = i / k * Math.PI * 2, d = r * (.62 + roll() * .38 + (roll() > .72 ? roll() * .75 : 0)); return [x + Math.cos(a) * d, y + Math.sin(a) * d] })
    return p.map((q, i) => { const z = p[(i + 1) % k]; return `${i ? 'Q' : `M${((p[k - 1][0] + q[0]) / 2).toFixed(1)} ${((p[k - 1][1] + q[1]) / 2).toFixed(1)}Q`}${q[0].toFixed(1)} ${q[1].toFixed(1)} ${((q[0] + z[0]) / 2).toFixed(1)} ${((q[1] + z[1]) / 2).toFixed(1)}` }).join('') + 'Z'
  }
  let d = blot(50, 50, 36, 17)
  for (let i = 0; i < 7; i++) { const a = roll() * 6.3, far = 38 + roll() * 16; d += blot(50 + Math.cos(a) * far, 50 + Math.sin(a) * far, 1.5 + roll() * 4, 6) }
  return `<svg class="stain" viewBox="0 0 100 100" aria-hidden="true"><path d="${d}"/></svg>`
}

const squares = Array.from({ length: 64 }, (_, i) => {
  const b = document.createElement('button')
  b.type = 'button'
  b.dataset.i = i
  b.tabIndex = i === 52 ? 0 : -1
  board.append(b)
  return b
})

let game, line, stains, picked = -1, busy = false, turn = 0, ended = '', go = 'depth 4'
const worker = new Worker('/chess/engine.js', { type: 'module' })
const say = s => { $('#state').textContent = s }

const draw = (fresh = -1) => {
  const last = line.at(-1)?.m, can = picked >= 0 ? moves(game).filter(m => m.from === picked) : []
  squares.forEach((b, i) => {
    const p = game.board[i], to = can.find(m => m.to === i)
    b.className = ['sq', ((i & 7) + (i >> 3)) % 2 ? '' : 'light', last && (last.from === i || last.to === i) ? 'last' : '', i === picked ? 'pick' : '', to ? 'can' : '', to && (p !== '.' || to.ep) ? 'takes' : '',
      p !== '.' && p < 'a' && !busy && !ended ? 'mine' : '', p.toLowerCase() === 'k' && (p < 'a') === (game.turn === 'w') && check(game) ? 'check' : '', i === fresh ? '' : 'still'].filter(Boolean).join(' ')
    b.innerHTML = (stains[i] ? stain(i * 13 + stains[i]) : '') + ((i & 7) === 0 ? `<small class="r">${8 - (i >> 3)}</small>` : '') + (i > 55 ? `<small class="c">${'abcdefgh'[i & 7]}</small>` : '') + (p === '.' ? '' : piece(p))
    b.setAttribute('aria-label', `${name(i)}${p === '.' ? '' : `, ${p < 'a' ? 'white' : 'red'} ${KINDS[p.toLowerCase()]}`}${to ? ', you can move here' : ''}`)
  })
  $('#moves').innerHTML = line.map((x, i) => `<li>${i % 2 ? '' : `${i / 2 + 1}. `}${x.said}</li>`).join('')
  $('#moves').scrollTop = 1e6
  $('#back').disabled = !line.length
}
const level = score => { $('#level').style.height = `${50 + 50 * (2 / (1 + Math.exp(-score / 260)) - 1)}%` }

const finish = () => {
  ended = over(game)
  if (!ended) return false
  const n = Math.ceil(line.length / 2), won = ended === 'mate' && game.turn === 'b'
  say(ended !== 'mate' ? `A draw: ${ended}.` : won ? `Checkmate in ${n}. You beat Blood.` : `Checkmate. You lasted ${n} moves.`)
  if (ended === 'mate') level(won ? -1e4 : 1e4)
  $('#share').hidden = false
  return true
}
const make = m => {
  const p = game.board[m.from], taken = m.ep ? game.board[m.ep] : game.board[m.to], spot = m.ep ?? m.to
  const castles = p.toLowerCase() === 'k' && Math.abs(m.to - m.from) === 2
  const next = play(game, m), sign = over(next) === 'mate' ? '#' : check(next) ? '+' : ''
  const said = castles ? (m.to > m.from ? 'O-O' : 'O-O-O') : (p.toLowerCase() === 'p' ? (taken !== '.' ? name(m.from)[0] : '') : p.toUpperCase() + (moves(game).some(o => o.to === m.to && o.from !== m.from && game.board[o.from] === p) ? name(m.from) : '')) + (taken !== '.' ? 'x' : '') + name(m.to) + (m.prom ? `=${m.prom.toUpperCase()}` : '')
  line.push({ m, said: said + sign, before: game, stains: { ...stains } })
  if (taken !== '.') stains[spot] = (stains[spot] ?? 0) + 1
  game = next
  picked = -1
  draw(taken !== '.' ? spot : -1)
  if (finish()) draw()
}
const ask = () => {
  busy = true
  turn++
  say('Blood is thinking.')
  draw()
  worker.postMessage({ id: turn, moves: line.map(x => text(x.m)), go })
}
worker.onmessage = ({ data }) => {
  if (data.id !== turn || !busy) return
  if (data.nodes !== undefined) $('#nodes').textContent = data.nodes.toLocaleString('en')
  if (data.depth) $('#depth').textContent = data.depth
  if (data.score !== undefined) level(data.score)
  if (data.failed) { busy = false; say(`The engine didn't start: ${data.failed}. Reload the page to try again.`) }
  if (data.best !== undefined) {
    busy = false
    const m = moves(game).find(x => text(x) === data.best)
    if (!m) return say("Blood didn't answer. Take back your move and try again.")
    make(m)
    if (!ended) say(check(game) ? 'Check. Your move.' : 'Your move.')
  }
}

const choose = list => new Promise(done => {
  const d = $('#prom')
  d.innerHTML = list.map(m => `<button type="button" value="${m.prom}" aria-label="${KINDS[m.prom]}">${piece(m.prom.toUpperCase())}</button>`).join('')
  d.onclick = e => { const b = e.target.closest('button'); if (b) { d.close(); done(list.find(m => m.prom === b.value)) } }
  d.oncancel = () => done()
  d.showModal()
})
const move = async (from, to) => {
  const list = moves(game).filter(m => m.from === from && m.to === to)
  if (!list.length) return false
  const m = list.length > 1 ? await choose(list) : list[0]
  if (!m) { picked = -1; draw(); return true }
  make(m)
  if (!ended) ask()
  return true
}
const own = i => game.board[i] !== '.' && game.board[i] < 'a'
const press = async i => {
  if (busy || ended) return
  if (picked >= 0 && picked !== i && await move(picked, i)) return
  picked = own(i) && picked !== i ? i : -1
  draw()
}

// Tap a piece and then a square, or drag it there.
let drag
const under = e => { const r = board.getBoundingClientRect(), x = Math.floor((e.clientX - r.left) / r.width * 8), y = Math.floor((e.clientY - r.top) / r.height * 8); return x < 0 || x > 7 || y < 0 || y > 7 ? -1 : y * 8 + x }
board.onpointerdown = e => {
  if (e.button) return
  const i = under(e)
  if (i < 0 || busy || ended) return
  e.preventDefault()
  squares[i].focus({ preventScroll: true })
  if (!own(i)) return void press(i)
  const was = picked
  picked = i
  draw()
  drag = { i, was, x: e.clientX, y: e.clientY, moved: false }
  board.setPointerCapture(e.pointerId)
}
board.onpointermove = e => {
  if (!drag) return
  const dx = e.clientX - drag.x, dy = e.clientY - drag.y
  if (!drag.moved && Math.hypot(dx, dy) < 6) return
  drag.moved = true
  const p = squares[drag.i].querySelector('.piece')
  p.classList.add('held')
  p.style.transform = `translate(${dx}px,${dy}px) scale(1.12)`
  squares[drag.i].style.zIndex = 9
}
board.onpointerup = async e => {
  if (!drag) return
  const { i, was, moved } = drag
  drag = undefined
  squares[i].style.zIndex = ''
  if (moved) {
    const to = under(e)
    if (to < 0 || to === i || !await move(i, to)) { picked = -1; draw() }
  } else if (was === i) { picked = -1; draw() }
}
board.onpointercancel = () => { drag = undefined; picked = -1; draw() }
board.onkeydown = e => {
  const i = +e.target.dataset.i, step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 8, ArrowUp: -8 }[e.key]
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); return press(i) }
  if (!step || !squares[i + step]) return
  e.preventDefault()
  e.target.tabIndex = -1
  squares[i + step].tabIndex = 0
  squares[i + step].focus()
}

const fresh = () => {
  turn++
  game = start(); line = []; stains = {}; picked = -1; busy = false; ended = ''
  $('#share').hidden = true
  $('#nodes').textContent = $('#depth').textContent = '0'
  level(0)
  draw()
  say('Your move.')
}
$('#new').onclick = fresh
$('#back').onclick = () => {
  if (!line.length) return
  turn++
  // Back to where it was your turn.
  const n = line.length - (line.length % 2 ? 1 : 2), x = line[n]
  game = x.before; stains = Object.assign({}, x.stains); line.length = n; busy = false; picked = -1; ended = ''
  $('#share').hidden = true
  draw()
  say('Your move.')
}
for (const b of $('#levels').children) {
  b.setAttribute('aria-pressed', b.dataset.go === go)
  b.onclick = () => { go = b.dataset.go; for (const x of $('#levels').children) x.setAttribute('aria-pressed', x === b) }
}
$('#share').onclick = () => {
  const n = Math.ceil(line.length / 2), at = { 'depth 1': 'First drop', 'depth 4': 'Bleeding', 'movetime 1000': 'Full blood' }[go]
  const how = ended !== 'mate' ? `I held Blood to a draw in ${n} moves` : game.turn === 'b' ? `I beat Blood in ${n} moves` : `I lasted ${n} moves against Blood`
  const said = `${how} (${at}).\n\nA Python chess engine, ported to @blood_lang, in your browser:`
  open(`https://x.com/intent/post?text=${encodeURIComponent(said)}&url=${encodeURIComponent('https://paint2blood.dev/chess')}`, '_blank', 'noopener')
}
fresh()
