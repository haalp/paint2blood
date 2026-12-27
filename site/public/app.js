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
  const box = $('#blocks'), all = document.createDocumentFragment()
  const blocks = functions.map(([name, state, lines, k], i) => {
    const b = document.createElement('button')
    b.type = 'button'
    b.className = `b s${state}`
    b.style.width = Math.round(Math.min(64, 5 + lines * .95) * (innerWidth < 600 ? .8 : 1)) + 'px'
    b.title = name
    b.setAttribute('aria-label', `${name}, ${NAMES[projects[k].lang]}, ${['left for you', 'painted', 'not checked'][state]}`)
    b.tabIndex = -1
    b.dataset.i = i
    all.append(b)
    return b
  })
  box.append(all)
  blocks[0].tabIndex = 0

  let lang = 'all', picked = -1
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
      blocks.forEach((b, i) => b.classList.toggle('off', !wanted(i)))
      tell(totals())
    }
    $('#filters').append(f)
  }

  const show = async i => {
    const [name, state, , k, why, at] = functions[i], p = projects[k]
    blocks[picked]?.classList.remove('pick')
    if (picked >= 0) blocks[picked].tabIndex = -1
    else blocks[0].tabIndex = -1
    picked = i
    blocks[i].classList.add('pick')
    blocks[i].tabIndex = 0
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
  box.onclick = e => { const i = e.target.dataset?.i; if (i !== undefined) show(+i).then(() => { if ($('#sheet').getBoundingClientRect().top > innerHeight - 160) $('#sheet').scrollIntoView({ behavior: calm ? 'auto' : 'smooth', block: 'center' }) }) }
  box.onkeydown = e => {
    const step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 1, ArrowUp: -1 }[e.key]
    if (!step || e.target.dataset.i === undefined) return
    e.preventDefault()
    let i = +e.target.dataset.i
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      const from = blocks[i].getBoundingClientRect(), x = from.left + from.width / 2
      while (blocks[i] && Math.abs(blocks[i].getBoundingClientRect().top - from.top) < 4) i += step
      const row = blocks[i]?.getBoundingClientRect().top
      while (blocks[i + step] && blocks[i + step].getBoundingClientRect().top === row && !(blocks[i].getBoundingClientRect().left <= x && blocks[i].getBoundingClientRect().right >= x)) i += step
    } else i += step
    if (blocks[i]) { blocks[+e.target.dataset.i].tabIndex = -1; blocks[i].tabIndex = 0; blocks[i].focus() }
  }

  // Paint it once it is in view: a front that runs across the wall, a little ragged.
  let stop
  const run = () => {
    const w = box.clientWidth || 1
    const order = blocks.map((b, i) => [b.offsetLeft / w + b.offsetTop / 2200 + Math.random() * .22, i]).sort((a, b) => a[0] - b[0]).map(x => x[1])
    let at = 0, n = 0, frame, start
    const finish = () => { cancelAnimationFrame(frame); for (; at < order.length; at++) blocks[order[at]].classList.add('on'); stop = undefined }
    stop = finish
    if (calm) { finish(); return tell(done) }
    tell(0)
    const tick = now => {
      start ??= now
      const t = Math.min(1, (now - start) / 3200), to = Math.round(order.length * (t < .5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2))
      for (; at < to; at++) { blocks[order[at]].classList.add('on'); if (functions[order[at]][1] === 1) n++ }
      tell(n)
      if (t < 1) frame = requestAnimationFrame(tick); else stop = undefined
    }
    frame = requestAnimationFrame(tick)
  }
  new IntersectionObserver((seen, eye) => { if (seen[0].isIntersecting) { eye.disconnect(); run() } }, { threshold: .15 }).observe(box)
  const first = functions.findIndex(f => f[0] === 'prime_factors' && f[1] === 1)
  show(first < 0 ? functions.findIndex(f => f[1] === 1 && f[2] > 12) : first)
}).catch(() => { $('#blocks').textContent = "The functions didn't load. Reload the page to try again." })
