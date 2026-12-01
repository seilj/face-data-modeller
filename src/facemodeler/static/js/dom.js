// DOM helpers, icons and overlay components (toast, modal, menu, combobox).
export function h(tag, attrs, ...kids) {
  const el = tag === 'svg' || tag.startsWith('svg:') ? document.createElementNS('http://www.w3.org/2000/svg', tag.replace('svg:', '')) : document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      if (k === 'class') el.setAttribute('class', v);
      else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
      else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
      else if (k === 'html') el.innerHTML = v;
      else if (k === 'value') el.value = v;
      else if (k === 'checked') el.checked = !!v;
      else if (v === true) el.setAttribute(k, '');
      else el.setAttribute(k, v);
    }
  }
  append(el, kids);
  return el;
}
function append(el, kids) {
  for (const k of kids) {
    if (k == null || k === false) continue;
    if (Array.isArray(k)) append(el, k);
    else el.append(k.nodeType ? k : document.createTextNode(String(k)));
  }
}
export const clear = (el) => { while (el.firstChild) el.removeChild(el.firstChild); return el; };
export const $ = (sel, root = document) => root.querySelector(sel);

// --- icons (24px grid, stroke) ---
const P = {
  plus: 'M12 5v14M5 12h14', x: 'M6 6l12 12M18 6L6 18', check: 'M5 12.5l4.5 4.5L19 7',
  chev: 'M9 6l6 6-6 6', down: 'M6 9l6 6 6-6', search: 'M11 18a7 7 0 1 1 0-14 7 7 0 0 1 0 14zM20 20l-4-4',
  undo: 'M9 14L4 9l5-5M4 9h10a6 6 0 0 1 0 12h-3', redo: 'M15 14l5-5-5-5M20 9H10a6 6 0 0 0 0 12h3',
  trash: 'M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3', alert: 'M12 3l10 18H2L12 3zM12 10v5M12 18h.01',
  info: 'M12 22a10 10 0 1 1 0-20 10 10 0 0 1 0 20zM12 11v6M12 7.5h.01', warn: 'M12 3l10 18H2L12 3zM12 10v4M12 17h.01',
  err: 'M12 22a10 10 0 1 1 0-20 10 10 0 0 1 0 20zM15 9l-6 6M9 9l6 6',
  spark: 'M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6',
  download: 'M12 4v12M7 11l5 5 5-5M5 20h14', upload: 'M12 20V8M7 13l5-5 5 5M5 4h14',
  gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z',
  folder: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z',
  box: 'M4 7l8-4 8 4v10l-8 4-8-4V7zM4 7l8 4 8-4M12 11v10', link: 'M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1',
  ruler: 'M3 17L17 3l4 4L7 21l-4-4zM7 13l2 2M10 10l2 2M13 7l2 2', layers: 'M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5',
  grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z', table: 'M4 5h16v14H4zM4 10h16M10 5v14',
  eyeoff: 'M3 3l18 18M10.6 10.6a2 2 0 0 0 2.8 2.8M9.9 5.1A9.8 9.8 0 0 1 12 5c5 0 9 4.5 10 7-.4 1-1.3 2.4-2.6 3.7M6.6 6.6C4.6 7.9 3.3 9.8 2 12c1 2.5 5 7 10 7 1.6 0 3.1-.4 4.4-1.1',
  wand: 'M15 4V2M15 10V8M12 5h-2M20 5h-2M17.5 2.5L16 4M4 20L14 10M17.5 7.5L16 6',
  sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z', cmd: 'M9 6a3 3 0 1 0-3 3h12a3 3 0 1 0-3-3v12a3 3 0 1 0 3-3H6a3 3 0 1 0 3 3V6z',
  fit: 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', home: 'M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1v-9z',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6l8-3z', file: 'M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8l-5-5zM14 3v5h5',
  sidebar: 'M4 5h16v14H4zM15 5v14', more: 'M5 12h.01M12 12h.01M19 12h.01',
  query: 'M4 6h16M4 12h10M4 18h7M17 15l3 3M15.5 18.5a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
};
export function icon(name, cls = '') {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24');
  s.setAttribute('class', `i ${cls}`);
  s.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  p.setAttribute('d', P[name] || P.box);
  s.append(p);
  return s;
}
export const sevIcon = (sev) => icon(sev === 'error' ? 'err' : sev === 'warning' ? 'warn' : 'info', `s ic ${sev}`);

// --- toast ---
let toastHost;
export function toast(msg, { error = false, action, ms = 3200 } = {}) {
  if (!toastHost) { toastHost = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' }); document.body.append(toastHost); }
  const el = h('div', { class: `toast${error ? ' err' : ''}` }, msg, action ? h('button', { onclick: () => { action.fn(); el.remove(); } }, action.label) : null);
  toastHost.append(el);
  setTimeout(() => el.remove(), error ? ms * 2 : ms);
}

// --- modal ---
export function modal({ title, body, foot, wide = false, onClose }) {
  const close = () => { bd.remove(); document.removeEventListener('keydown', esc); onClose && onClose(); };
  const esc = (e) => { if (e.key === 'Escape') close(); };
  const box = h('div', { class: `modal${wide ? ' wide' : ''}`, role: 'dialog', 'aria-modal': 'true', 'aria-label': title },
    h('div', { class: 'modal-head' }, h('h2', null, title), h('span', { class: 'spacer' }),
      h('button', { class: 'btn ghost icon', 'aria-label': 'close', onclick: close }, icon('x'))),
    h('div', { class: 'modal-body' }, body),
    foot ? h('div', { class: 'modal-foot' }, foot) : null);
  const bd = h('div', { class: 'backdrop', onmousedown: (e) => { if (e.target === bd) close(); } }, box);
  document.body.append(bd);
  document.addEventListener('keydown', esc);
  setTimeout(() => { const f = box.querySelector('input,textarea,select,button.primary'); f && f.focus(); }, 30);
  return { close, box };
}

export function confirmDialog(title, body, okLabel, { danger = false } = {}) {
  return new Promise((resolve) => {
    let done = false;
    const ok = h('button', { class: `btn ${danger ? 'primary' : 'primary'}`, onclick: () => { done = true; dlg.close(); resolve(true); } }, okLabel);
    const cancel = h('button', { class: 'btn', onclick: () => dlg.close() }, document.documentElement.lang === 'en' ? 'Cancel' : '취소');
    const dlg = modal({ title, body, foot: [cancel, ok], onClose: () => { if (!done) resolve(false); } });
  });
}

// --- context menu ---
let openMenu = null;
export function menu(anchor, items) {
  closeMenu();
  const el = h('div', { class: 'menu', role: 'menu' });
  for (const it of items) {
    if (it === '-') { el.append(h('div', { class: 'sep' })); continue; }
    if (it.group) { el.append(h('div', { class: 'grp' }, it.group)); continue; }
    el.append(h('button', { role: 'menuitem', disabled: it.disabled, onclick: () => { closeMenu(); it.fn(); } }, it.icon ? it.icon : null, h('span', null, it.label), it.hint ? h('span', { class: 'spacer' }) : null, it.hint ? h('span', { class: 'faint', style: { fontSize: '11px' } }, it.hint) : null));
  }
  document.body.append(el);
  const r = anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: anchor.x, bottom: anchor.y, top: anchor.y };
  const mw = el.offsetWidth, mh = el.offsetHeight;
  el.style.left = Math.min(r.left, innerWidth - mw - 8) + 'px';
  el.style.top = (r.bottom + mh + 8 > innerHeight ? Math.max(8, r.top - mh - 4) : r.bottom + 4) + 'px';
  openMenu = el;
  setTimeout(() => document.addEventListener('mousedown', outside), 0);
  el.querySelector('button')?.focus();
  el.addEventListener('keydown', (e) => {
    const bs = [...el.querySelectorAll('button:not([disabled])')];
    const i = bs.indexOf(document.activeElement);
    if (e.key === 'ArrowDown') { bs[(i + 1) % bs.length].focus(); e.preventDefault(); }
    if (e.key === 'ArrowUp') { bs[(i - 1 + bs.length) % bs.length].focus(); e.preventDefault(); }
    if (e.key === 'Escape') closeMenu();
  });
}
function outside(e) { if (openMenu && !openMenu.contains(e.target)) closeMenu(); }
export function closeMenu() { if (openMenu) { openMenu.remove(); openMenu = null; document.removeEventListener('mousedown', outside); } }

// --- searchable combobox (remote or local options) ---
// load(q) -> Promise<[{id, name, description?, tags?, lv?}]>; onPick(item)
export function combo(anchor, { load, onPick, placeholder = '', footer = '', allowNone = false, noneLabel = '없음' }) {
  closeMenu();
  document.querySelectorAll('.combo').forEach((c) => c.remove());
  const input = h('input', { class: 'input', placeholder, 'aria-label': placeholder });
  const opts = h('div', { class: 'opts', role: 'listbox' });
  const box = h('div', { class: 'combo' }, input, opts, footer ? h('div', { class: 'foot' }, footer) : null);
  document.body.append(box);
  const r = anchor.getBoundingClientRect();
  const w = Math.max(r.width, 420);
  box.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 10)) + 'px';
  box.style.width = w + 'px';
  const below = r.bottom + 420 < innerHeight;
  box.style.top = (below ? r.bottom + 4 : Math.max(8, r.top - 424)) + 'px';
  let items = []; let act = 0; let seq = 0;
  const close = () => { box.remove(); document.removeEventListener('mousedown', out); };
  const out = (e) => { if (!box.contains(e.target)) close(); };
  setTimeout(() => document.addEventListener('mousedown', out), 0);
  const render = () => {
    clear(opts);
    const list = allowNone ? [{ id: null, name: noneLabel, none: true }, ...items] : items;
    if (!list.length) opts.append(h('div', { class: 'empty' }, '—'));
    list.forEach((it, i) => {
      const o = h('div', { class: `opt${i === act ? ' act' : ''}`, role: 'option', 'aria-selected': i === act ? 'true' : 'false', onmousedown: (e) => { e.preventDefault(); pick(it); } },
        it.lv ? h('span', { class: `lv ${it.lv}` }, it.lv.toUpperCase()) : h('span'),
        h('span', { class: 'n' }, it.name),
        h('span', { class: 'row', style: { gap: '4px' } }, ...(it.tags || [])),
        it.description ? h('div', { class: 'd' }, it.description) : null);
      opts.append(o);
    });
    opts.children[act]?.scrollIntoView({ block: 'nearest' });
  };
  const pick = (it) => { close(); onPick(it.none ? null : it); };
  const refresh = async () => {
    const my = ++seq;
    const res = await load(input.value.trim());
    if (my !== seq) return;
    items = res; act = 0; render();
  };
  let tm;
  input.addEventListener('input', () => { clearTimeout(tm); tm = setTimeout(refresh, 140); });
  input.addEventListener('keydown', (e) => {
    const n = items.length + (allowNone ? 1 : 0);
    if (e.key === 'ArrowDown') { act = Math.min(n - 1, act + 1); render(); e.preventDefault(); }
    else if (e.key === 'ArrowUp') { act = Math.max(0, act - 1); render(); e.preventDefault(); }
    else if (e.key === 'Enter') { const list = allowNone ? [{ none: true }, ...items] : items; if (list[act]) pick(list[act]); e.preventDefault(); }
    else if (e.key === 'Escape') close();
  });
  refresh();
  input.focus();
  return { close };
}

export function debounce(fn, ms) { let tm; return (...a) => { clearTimeout(tm); tm = setTimeout(() => fn(...a), ms); }; }
export function download(name, blob) {
  const a = h('a', { href: URL.createObjectURL(blob), download: name });
  document.body.append(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
}
