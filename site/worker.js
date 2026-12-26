// Serves the film. Static assets answer every request with the whole file, but Safari
// only plays video from servers that can send a byte range. Everything else skips this file.
export default {
  async fetch(request, env) {
    const range = /^bytes=(\d*)-(\d*)$/.exec(request.headers.get('Range') ?? '');
    const asked = new Headers(request.headers);
    asked.delete('Range');
    const whole = await env.ASSETS.fetch(new Request(request.url, { method: request.method, headers: asked }));
    if (whole.status !== 200) return whole;

    const headers = new Headers(whole.headers);
    headers.set('Accept-Ranges', 'bytes');
    if (!range || (!range[1] && !range[2]) || request.method !== 'GET') return new Response(whole.body, { status: 200, headers });

    const bytes = await whole.arrayBuffer();
    const size = bytes.byteLength;
    // "bytes=-500" is the last 500 bytes; "bytes=500-" is everything from 500.
    const start = range[1] ? Number(range[1]) : Math.max(size - Number(range[2]), 0);
    const end = range[1] && range[2] ? Math.min(Number(range[2]), size - 1) : size - 1;
    if (start > end) {
      return new Response(null, { status: 416, headers: { 'Content-Range': `bytes */${size}` } });
    }
    headers.set('Content-Range', `bytes ${start}-${end}/${size}`);
    headers.set('Content-Length', String(end - start + 1));
    return new Response(bytes.slice(start, end + 1), { status: 206, headers });
  },
};
