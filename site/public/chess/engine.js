// Runs sunfish.wasm, a UCI chess engine written in Blood. Each move is one run: it reads the game, answers and ends.
const ready = WebAssembly.compileStreaming(fetch('/chess/sunfish.wasm')).catch(async () => WebAssembly.compile(await (await fetch('/chess/sunfish.wasm')).arrayBuffer()))
const utf = new TextDecoder()

onmessage = async ({ data: { id, moves, go } }) => {
  try {
    const module = await ready
    const input = new TextEncoder().encode(`position startpos moves ${moves.join(' ')}\ngo ${go}\n`)
    let at = 0, rest = '', best = '', memory
    const line = s => {
      const info = s.match(/^info depth (\d+) score cp (-?\d+) nodes (\d+)/), end = s.match(/^info nodes (\d+) time (\d+)/)
      if (info) postMessage({ id, depth: +info[1], score: +info[2], nodes: +info[3] })
      if (end) postMessage({ id, nodes: +end[1], ms: +end[2] })
      if (s.startsWith('bestmove ')) best = s.slice(9).trim()
    }
    const each = (list, n, done, f) => {
      const view = new DataView(memory.buffer)
      let all = 0
      for (let i = 0; i < n; i++) all += f(new Uint8Array(memory.buffer, view.getUint32(list + i * 8, true), view.getUint32(list + i * 8 + 4, true)))
      view.setUint32(done, all, true)
      return 0
    }
    const wasi = {
      fd_read: (_, list, n, done) => each(list, n, done, to => { const part = input.subarray(at, at + to.length); to.set(part); at += part.length; return part.length }),
      fd_write: (_, list, n, done) => each(list, n, done, from => {
        rest += utf.decode(from)
        const lines = rest.split('\n')
        rest = lines.pop()
        lines.forEach(line)
        return from.length
      }),
      proc_exit: code => { throw new Error(`the engine stopped with ${code}`) },
    }
    const clock = (_, __, to) => { new DataView(memory.buffer).setBigUint64(to, BigInt(Math.round((performance.timeOrigin + performance.now()) * 1000)) * 1000n, true); return 0 }
    const run = await WebAssembly.instantiate(module, { wasi_snapshot_preview1: { ...wasi, clock_time_get: clock }, env: { __wasi_clock_time_get: clock } })
    memory = run.exports.memory
    run.exports._start()
    postMessage({ id, best })
  } catch (e) { postMessage({ id, failed: String(e?.message ?? e) }) }
}
