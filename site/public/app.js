const $ = s => document.querySelector(s)
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches
const NAMES = { python: 'Python', go: 'Go', typescript: 'TypeScript', rust: 'Rust' }

// Install command
const tabs = [...document.querySelectorAll('.tabs button')], shown = $('.cmd code'), copy = $('.copy')
const pickTab = t => {
  for (const x of tabs) { x.setAttribute('aria-selected', x === t); x.tabIndex = x === t ? 0 : -1 }
  shown.textContent = t.dataset.cmd
  copy.textContent = 'copy'
}
tabs.forEach((t, i) => {
  t.onclick = () => pickTab(t)
  t.onkeydown = e => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
    const next = tabs[(i + 1) % tabs.length]
    pickTab(next); next.focus()
  }
})
pickTab(tabs[0])
copy.onclick = async () => {
  try { await navigator.clipboard.writeText(shown.textContent); copy.textContent = 'copied' }
  catch { getSelection().selectAllChildren(shown); copy.textContent = 'selected' }
}

// Speed, from `paint2blood bench examples/python/port`
const SPEED = [['mean', 123.4, 2.5], ['clamp', 80, 1.8], ['first_above', 85, 2], ['fibonacci', 792.9, 19.1], ['floor_mod', 46.1, 2.4], ['gcd', 170.9, 9.1], ['run_lengths', 279.3, 15.6], ['count_vowels', 304.2, 22.7], ['overlap', 101.5, 7.7], ['slug', 828.3, 64.7], ['simplify', 262.6, 23.8], ['is_palindrome', 89.7, 24.1]]
const TIMES = [50.3, 44.7, 42.9, 41.4, 19.3, 18.8, 17.9, 13.4, 13.2, 12.8, 11.1, 3.7]
$('#bars').innerHTML = SPEED.map(([n, a, b], i) => `<tr><th scope="row">${n}</th><td>${a.toFixed(1)}</td><td>${b.toFixed(1)}</td><td><span class="run"><i style="width:${TIMES[i] / 50.3 * 62}%"></i>${TIMES[i]}x</span></td></tr>`).join('')

// The wall
const esc = s => s.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]))
const WORDS = 'def return if elif else for while in not and or is None True False import from lambda try except raise with as class pass break continue nonlocal func package var const type range struct map nil make append let function new null undefined true false fn pub mut match impl self use fails needs loop some fail catch where Option Vec Map Some'.split(' ')
const TOKENS = new RegExp(String.raw`(\/\/[^\n]*|#(?!\[)[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|` + '`[^`]*`' + String.raw`)|\b(${WORDS.join('|')})\b`, 'g')
const paint = t => {
  let out = '', at = 0
  for (const m of t.matchAll(TOKENS)) {
    out += esc(t.slice(at, m.index)) + `<span class="${m[1] ? 'c' : m[2] ? 's' : 'k'}">${esc(m[0])}</span>`
    at = m.index + m[0].length
  }
  return out + esc(t.slice(at))
}
const code = {}
const load = k => code[k] ??= fetch(`/data/code-${k}.json`).then(r => r.ok ? r.json() : Promise.reject(r.status))

fetch('/data/wall.json').then(r => r.json()).then(({ projects, functions }) => {
  // One canvas: thousands of elements would make the page stutter.
  const box = $('#blocks'), wall = document.createElement('canvas'), ink = wall.getContext('2d'), mark = document.createElement('i'), tip = document.createElement('span')
  mark.className = 'mark'; tip.className = 'tip'; mark.hidden = tip.hidden = true
  box.append(wall, mark, tip)
  const RED = '#d93645', LINE = '#3a2b2b', CLOT = '#7d2b33', H = 11, GAP = 3
  const on = new Uint8Array(functions.length)
  let place = [], rows = [], width = 0
  const small = () => innerWidth < 600
  const rough = i => { const x = Math.sin(i * 127.1) * 43758.5; return x - Math.floor(x) }
  const lay = () => {
    width = box.clientWidth || 1
    const k = small() ? .8 : 1, h = small() ? 13 : H
    let x = 0, y = 2
    place = []; rows = [[]]
    functions.forEach(([, , lines], i) => {
      const w = Math.round(Math.min(64, 5 + lines * .95) * k)
      if (x + w > width) { x = 0; y += h + GAP; rows.push([]) }
      place.push([x, y, w, h]); rows.at(-1).push(i); x += w + 2
    })
    const tall = y + h + 2, dots = Math.min(2, devicePixelRatio || 1)
    wall.width = width * dots; wall.height = tall * dots
    wall.style.height = tall + 'px'
    ink.setTransform(dots, 0, 0, dots, 0, 0)
  }
  const draw = i => {
    const [x, y, w, h] = place[i], state = functions[i][1]
    ink.globalAlpha = wanted(i) ? 1 : .13
    if (on[i] && state === 1) {
      const a = rough(i) * 1.6, b = rough(i + .5) * 1.6
      ink.fillStyle = RED
      ink.beginPath()
      ink.moveTo(x - .5, y + a * .5); ink.lineTo(x + w * .5, y - .8 + b * .6); ink.lineTo(x + w + .5, y + b * .5)
      ink.lineTo(x + w + .3, y + h - a * .4); ink.lineTo(x + w * .45, y + h + .8 - a * .6); ink.lineTo(x, y + h - b * .4)
      ink.fill()
      return
    }
    ink.strokeStyle = on[i] && state === 2 ? CLOT : LINE
    ink.lineWidth = 1
    ink.strokeRect(x + .5, y + .5, w - 1, h - 1)
    if (on[i] && state === 2) {
      ink.beginPath()
      for (let at = 3; at < w + h * .5; at += 5) {
        // Lines that lean, cut off at both sides.
        const from = Math.min(1, Math.max(0, (at - w + 1) / (h * .5))), to = Math.min(1, at / (h * .5))
        ink.moveTo(x + at - from * h * .5, y + 1 + from * (h - 2)); ink.lineTo(x + at - to * h * .5, y + 1 + to * (h - 2))
      }
      ink.lineWidth = 1.6; ink.stroke()
    }
  }
  const redraw = () => { ink.clearRect(0, 0, width, wall.height); for (let i = 0; i < functions.length; i++) draw(i) }
  const at = e => {
    const r = wall.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top
    const row = rows[Math.floor((y - 2) / (place[0][3] + GAP))]
    return row?.find(i => x >= place[i][0] - 1 && x <= place[i][0] + place[i][2] + 1)
  }
  const frameIt = i => {
    const [x, y, w, h] = place[i]
    mark.hidden = false
    mark.style.cssText = `transform:translate(${x - 3}px,${y - 3}px);width:${w + 6}px;height:${h + 6}px`
    box.setAttribute('aria-label', `${functions[i][0]}, ${NAMES[projects[functions[i][3]].lang]}, ${['left for you', 'painted', 'checked in part'][functions[i][1]]}. Use the arrow keys to move.`)
  }

  let lang = 'all', picked = -1, cursor = 0
  const wanted = i => lang === 'all' || projects[functions[i][3]].lang === lang
  const tell = n => { $('#count').textContent = n.toLocaleString('en') }
  const totals = () => {
    const mine = functions.filter((f, i) => wanted(i))
    $('#total').textContent = mine.length.toLocaleString('en')
    return mine.filter(f => f[1] === 1).length
  }
  const done = totals()

  const filters = ['all', 'python', 'go', 'typescript', 'rust'].filter(l => l === 'all' || projects.some(p => p.lang === l))
  for (const l of filters) {
    const f = document.createElement('button')
    f.type = 'button'
    f.textContent = NAMES[l] ?? 'All'
    f.setAttribute('aria-pressed', l === 'all')
    f.onclick = () => {
      lang = l
      stop?.()
      for (const x of $('#filters').children) x.setAttribute('aria-pressed', x === f)
      redraw()
      tell(totals())
    }
    $('#filters').append(f)
  }

  const show = async i => {
    const [name, state, , k, why, at] = functions[i], p = projects[k]
    picked = cursor = i
    frameIt(i)
    let both
    try { both = (await load(k))[i] } catch { both = ["The source didn't load. Try again in a moment.", ''] }
    if (picked !== i) return
    $('#f-name').textContent = name
    $('#f-why').textContent = state === 1 ? why.replace(/, (\d+) distinct.*/, ', $1 different answers, no difference') : state === 2 ? (why.startsWith('only for') ? `Same answers, ${why}` : `Not checked: ${why}`) : `Left for you: ${why}`
    $('#f-src').innerHTML = `<a href="${esc(p.url.replace(/\/$/, '') + '/' + at)}">${esc(p.project)}</a>`
    $('#f-lang').textContent = NAMES[p.lang]
    $('#f-old').innerHTML = paint(both[0])
    $('#f-new').innerHTML = both[1] ? paint(both[1]) : `<span class="c">// ${esc(state === 2 ? 'Written, but not compared on enough inputs.' : 'No body yet. The stub waits for you or your agent.')}</span>`
    for (const pre of document.querySelectorAll('.pair pre')) pre.scrollTo(0, 0)
    $('#sheet').hidden = false
  }
  const open = i => show(i).then(() => { if ($('#sheet').getBoundingClientRect().top > innerHeight - 160) $('#sheet').scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'center' }) })
  wall.onclick = e => { const i = at(e); if (i !== undefined) open(i) }
  let over
  wall.onpointermove = e => {
    if (e.pointerType === 'touch') return
    const i = at(e)
    if (i === over) return
    over = i
    wall.style.cursor = i === undefined ? '' : 'pointer'
    tip.hidden = i === undefined
    if (i === undefined) return
    const [x, y] = place[i]
    tip.textContent = functions[i][0]
    tip.style.transform = `translate(${Math.min(x, Math.max(0, width - tip.offsetWidth))}px,${y - 30}px)`
  }
  wall.onpointerleave = () => { over = undefined; tip.hidden = true }
  box.tabIndex = 0
  box.onkeydown = e => {
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 1, ArrowUp: -1 }[e.key]
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); return open(cursor) }
    if (!step) return
    e.preventDefault()
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      const [x, y, w, h] = place[cursor], row = rows[Math.floor((y - 2) / (h + GAP)) + step], middle = x + w / 2
      if (row) cursor = row.find(i => place[i][0] + place[i][2] >= middle) ?? row.at(-1)
    } else cursor = Math.min(functions.length - 1, Math.max(0, cursor + step))
    frameIt(cursor)
  }

  // Paint it once it is in view: a front that runs across the wall, a little ragged.
  let stop
  const run = () => {
    const order = place.map(([x, y], i) => [x / width + y / 2200 + Math.random() * .22, i]).sort((a, b) => a[0] - b[0]).map(x => x[1])
    const put = i => { on[i] = 1; const [x, y, w, h] = place[i]; ink.clearRect(x - .5, y - .5, w + 1, h + 1); draw(i) }
    let next = 0, n = 0, frame, start
    const finish = () => { cancelAnimationFrame(frame); on.fill(1); redraw(); stop = undefined }
    stop = finish
    if (calm) { finish(); return tell(done) }
    tell(0)
    const tick = now => {
      start ??= now
      const t = Math.min(1, (now - start) / 3200), to = Math.round(order.length * (t < .5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2))
      for (; next < to; next++) { put(order[next]); if (functions[order[next]][1] === 1) n++ }
      tell(n)
      if (t < 1) frame = requestAnimationFrame(tick); else stop = undefined
    }
    frame = requestAnimationFrame(tick)
  }
  lay(); redraw()
  let was = innerWidth
  addEventListener('resize', () => { if (innerWidth === was) return; was = innerWidth; lay(); redraw(); if (picked >= 0) frameIt(picked) })
  new IntersectionObserver((seen, eye) => { if (seen[0].isIntersecting) { eye.disconnect(); run() } }, { threshold: .1 }).observe(box)
  const first = functions.findIndex(f => f[0] === 'prime_factors' && f[1] === 1)
  show(first < 0 ? functions.findIndex(f => f[1] === 1 && f[2] > 12) : first)
}).catch(() => { $('#blocks').textContent = "The functions didn't load. Reload the page to try again." })
