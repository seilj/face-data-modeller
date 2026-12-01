// Thin fetch wrapper. Errors carry the server's {ko, en} detail.
export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : (detail && (detail.en || detail.ko)) || `HTTP ${status}`);
    this.status = status;
    this.detail = detail;
  }
}

async function req(method, url, body, opts = {}) {
  const init = { method, headers: {} };
  if (body instanceof FormData) init.body = body;
  else if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  if (opts.signal) init.signal = opts.signal;
  let res;
  try {
    res = await fetch(url, init);
  } catch (e) {
    throw new ApiError(0, { ko: '서버에 연결할 수 없습니다. 서버(run.bat)가 실행 중인지 확인하세요.', en: 'Cannot reach the server.' });
  }
  if (opts.raw) {
    if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))).detail);
    return res;
  }
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!res.ok) throw new ApiError(res.status, data && data.detail !== undefined ? data.detail : data);
  return data;
}

export const api = {
  get: (u, o) => req('GET', u, undefined, o),
  post: (u, b, o) => req('POST', u, b === undefined ? {} : b, o),
  put: (u, b) => req('PUT', u, b),
  patch: (u, b) => req('PATCH', u, b),
  del: (u) => req('DELETE', u),
  raw: (m, u, b) => req(m, u, b, { raw: true }),
};

// POST that returns Server-Sent Events; calls onEvent(obj) per event. Returns an abort function.
export function sse(url, body, onEvent, onDone) {
  const ctl = new AbortController();
  (async () => {
    try {
      const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: ctl.signal });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        onEvent({ type: 'error', message: d.detail || { ko: `오류 ${res.status}`, en: `HTTP ${res.status}` } });
        onDone && onDone();
        return;
      }
      const reader = res.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let i;
        while ((i = buf.indexOf('\n\n')) >= 0) {
          const chunk = buf.slice(0, i);
          buf = buf.slice(i + 2);
          for (const line of chunk.split('\n')) {
            if (line.startsWith('data: ')) {
              try { onEvent(JSON.parse(line.slice(6))); } catch { /* ignore */ }
            }
          }
        }
      }
    } catch (e) {
      if (e.name !== 'AbortError') onEvent({ type: 'error', message: { ko: String(e), en: String(e) } });
    }
    onDone && onDone();
  })();
  return () => ctl.abort();
}
