// Entity-Association diagram per level: pan/zoom, drag, auto layout, minimap, SVG/PNG export,
// Associations drawn as hexagons, and drag-to-connect: drag the ● handle of a node onto another node to
// create what the standard allows between them at that level (see /connect-options).
import { setPref } from './prefs.js';
import { api } from './api.js';
import { clear, debounce, download, h, icon, menu, toast } from './dom.js';
import { m, t } from './i18n.js';
import { P, S, emit, on, refresh, run, select, showError } from './store.js';
import { newAssociation, newElement } from './dialogs.js';
import { charFormDialog, lowerCamel } from './charops.js';

const NS = 'http://www.w3.org/2000/svg';
const sv = (tag, attrs = {}, ...kids) => {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  for (const k of kids) if (k != null) el.append(k.nodeType ? k : document.createTextNode(String(k)));
  return el;
};
const CW = 7.3; const HEAD = 30; const ROW = 19; const PAD = 10; const HEX = 18;
const HUE = { conceptual: 'var(--c)', logical: 'var(--l)', platform: 'var(--p)' };
const SOFT = { conceptual: 'var(--c-soft)', logical: 'var(--l-soft)', platform: 'var(--p-soft)' };
const INK = { conceptual: 'var(--c-ink)', logical: 'var(--l-ink)', platform: 'var(--p-ink)' };
let unsubSelect = null;

function size(n, lod) {
  const lines = [n.name.length + 4, ...n.chars.map((c) => c.rolename.length + c.type.length + c.mult.length + 4)];
  const inset = n.assoc ? HEX * 2 : 0;
  const w = Math.min(440, Math.max(190, Math.max(...lines) * CW + PAD * 2)) + inset;
  const hgt = HEAD + (lod ? 0 : Math.max(1, n.chars.length) * ROW + 8);
  return { w, h: Math.max(hgt, n.assoc ? 44 : 0) };
}
const hexPoints = (w, hh) => `${HEX},0 ${w - HEX},0 ${w},${hh / 2} ${w - HEX},${hh} ${HEX},${hh} 0,${hh / 2}`;
const portOf = (n) => ({ x: n.x + n.w, y: n.y + (n.assoc ? n.h / 2 : HEAD / 2) });

function autoLayout(nodes, edges) {
  // layered: owners/associations left, composed and participating types to the right
  const ids = nodes.map((n) => n.id);
  const out = Object.fromEntries(ids.map((i) => [i, []]));
  for (const e of edges) if (e.kind !== 'specializes' && out[e.from] && e.from !== e.to) out[e.from].push(e.to);
  const layer = {};
  const visiting = new Set();
  const depth = (id) => {
    if (layer[id] != null) return layer[id];
    if (visiting.has(id)) return 0;
    visiting.add(id);
    let d = 0;
    for (const p of ids) if (out[p].includes(id)) d = Math.max(d, depth(p) + 1);
    visiting.delete(id);
    layer[id] = d;
    return d;
  };
  ids.forEach(depth);
  const cols = {};
  for (const n of nodes) (cols[layer[n.id]] ||= []).push(n);
  let x = 40;
  for (const k of Object.keys(cols).map(Number).sort((a, b) => a - b)) {
    let y = 40; let maxw = 0;
    for (const n of cols[k]) { const s = size(n, false); n.x = x; n.y = y; y += s.h + 34; maxw = Math.max(maxw, s.w); }
    x += maxw + 110;
  }
}

export async function renderDiagram(container, level) {
  clear(container);
  const host = h('div', { class: 'dg', style: { height: '100%' } });
  container.style.overflow = 'hidden';
  container.append(host);
  let data;
  try { data = await api.get(`${P()}/diagram?level=${level}`); } catch (e) { showError(e); return; }
  const conceptual = level === 'conceptual';
  const addBar = conceptual ? h('div', { class: 'dg-add' },
    h('button', { class: 'btn sm', onclick: () => newElement('conceptual.Entity', S.packages.conceptual, 'element') }, icon('plus', 's'), 'Entity'),
    h('button', { class: 'btn sm', onclick: () => newAssociation() }, icon('plus', 's'), 'Association')) : null;
  if (!data.nodes.length) {
    host.append(h('div', { class: 'empty', style: { paddingTop: '80px' } }, h('h3', null, t('diagramEmpty'))));
    if (addBar) host.append(addBar);
    return;
  }
  const nodes = data.nodes;
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  if (nodes.some((n) => n.x == null)) {
    const placed = nodes.filter((n) => n.x != null);
    const free = nodes.filter((n) => n.x == null);
    if (!placed.length) autoLayout(nodes, data.edges);
    else { let y = Math.max(...placed.map((n) => n.y + size(n, false).h)) + 60; for (const n of free) { n.x = 40; n.y = y; y += size(n, false).h + 30; } }
  }
  const svg = sv('svg', { class: 'canvas', role: 'img', 'aria-label': `${level} diagram` });
  const defs = sv('defs', {},
    sv('marker', { id: 'm-diamond', viewBox: '0 0 16 10', refX: '1', refY: '5', markerWidth: '16', markerHeight: '10', orient: 'auto-start-reverse' }, sv('path', { d: 'M1 5 L8 1 L15 5 L8 9 Z', fill: 'var(--ink-2)' })),
    sv('marker', { id: 'm-arrow', viewBox: '0 0 10 10', refX: '9', refY: '5', markerWidth: '9', markerHeight: '9', orient: 'auto' }, sv('path', { d: 'M1 1 L9 5 L1 9', fill: 'none', stroke: 'var(--ink-2)', 'stroke-width': '1.4' })),
    sv('marker', { id: 'm-tri', viewBox: '0 0 12 12', refX: '11', refY: '6', markerWidth: '12', markerHeight: '12', orient: 'auto' }, sv('path', { d: 'M1 1 L11 6 L1 11 Z', fill: 'var(--panel)', stroke: 'var(--muted)', 'stroke-width': '1.3' })));
  const vp = sv('g', {});
  const edgeG = sv('g', {}); const nodeG = sv('g', {}); const tempG = sv('g', { 'pointer-events': 'none' });
  vp.append(edgeG, nodeG, tempG);
  svg.append(defs, vp);
  host.append(svg);
  let tx = 0, ty = 0, sc = 1;
  const view = JSON.parse(sessionStorage.getItem(`fm.dgview.${level}`) || 'null');
  if (view) ({ tx, ty, sc } = view);
  const lod = () => sc < 0.5;
  const apply = () => { vp.setAttribute('transform', `translate(${tx},${ty}) scale(${sc})`); sessionStorage.setItem(`fm.dgview.${level}`, JSON.stringify({ tx, ty, sc })); drawMini(); };
  const toModel = (cx, cy) => { const r = svg.getBoundingClientRect(); return { x: (cx - r.left - tx) / sc, y: (cy - r.top - ty) / sc }; };

  function nodeEl(n) {
    const s = size(n, lod());
    n.w = s.w; n.h = s.h;
    const g = sv('g', { class: `node${n.assoc ? ' assoc' : ''}${S.selected === n.id ? ' sel' : ''}`, transform: `translate(${n.x},${n.y})`, 'data-id': n.id, tabindex: '0' });
    if (n.assoc) {
      // Association: hexagon, name centred, characteristics inside the straight part
      g.append(sv('polygon', { class: 'body', points: hexPoints(s.w, s.h), fill: 'var(--panel)', stroke: HUE[level], 'stroke-width': 1.6 }));
      g.append(sv('text', { class: 'nm', x: s.w / 2, y: 19, 'text-anchor': 'middle', fill: INK[level] }, n.name));
      if (!lod() && n.chars.length) g.append(sv('line', { x1: HEX / 1.5, y1: HEAD - 2, x2: s.w - HEX / 1.5, y2: HEAD - 2, stroke: 'var(--line)' }));
    } else {
      g.append(sv('rect', { class: 'body', width: s.w, height: s.h, rx: 8 }));
      g.append(sv('rect', { class: 'hd', width: s.w, height: HEAD, rx: 8, fill: SOFT[level] }));
      g.append(sv('rect', { width: s.w, height: 8, y: HEAD - 8, fill: SOFT[level] }));
      g.append(sv('rect', { width: 4, height: HEAD, fill: HUE[level], rx: 2 }));
      g.append(sv('text', { class: 'nm', x: PAD + 2, y: 19, fill: INK[level] }, n.name));
    }
    if (!lod()) {
      const x0 = n.assoc ? HEX + 4 : PAD + 2; const x1 = n.assoc ? s.w - HEX - 4 : s.w - PAD;
      n.chars.forEach((c, i) => {
        const y = HEAD + 16 + i * ROW;
        g.append(sv('text', { x: x0, y }, c.kind === 'Participant' ? sv('tspan', { class: 'pk' }, '◦ ') : null, sv('tspan', {}, c.rolename), sv('tspan', { class: 'ty', dx: '6' }, `: ${c.type}`)));
        g.append(sv('text', { class: 'mu', x: x1, y, 'text-anchor': 'end' }, c.mult));
      });
      if (!n.chars.length) g.append(sv('text', { class: 'mu', x: x0, y: HEAD + 16 }, '—'));
    }
    const pp = { x: s.w, y: n.assoc ? s.h / 2 : HEAD / 2 };
    g.append(sv('circle', { class: 'port-hit', cx: pp.x, cy: pp.y, r: 12 }, sv('title', {}, t('connectHint'))));
    g.append(sv('circle', { class: 'port', cx: pp.x, cy: pp.y, r: 5.5 }));
    return g;
  }
  function anchor(a, b) {
    const ac = { x: a.x + a.w / 2, y: a.y + a.h / 2 }; const bc = { x: b.x + b.w / 2, y: b.y + b.h / 2 };
    const dx = bc.x - ac.x; const dy = bc.y - ac.y;
    if (Math.abs(dx) * a.h > Math.abs(dy) * a.w) return { x: dx > 0 ? a.x + a.w : a.x, y: ac.y, h: true, s: Math.sign(dx) };
    return { x: ac.x, y: dy > 0 ? a.y + a.h : a.y, h: false, s: Math.sign(dy) };
  }
  function edgePath(a, b) {
    if (a === b) return `M ${a.x + a.w} ${a.y + 12} C ${a.x + a.w + 60} ${a.y - 30}, ${a.x + a.w - 30} ${a.y - 50}, ${a.x + a.w - 24} ${a.y}`;
    const p = anchor(a, b); const q = anchor(b, a);
    const k = 0.45 * Math.hypot(q.x - p.x, q.y - p.y);
    const c1 = p.h ? { x: p.x + p.s * k, y: p.y } : { x: p.x, y: p.y + p.s * k };
    const c2 = q.h ? { x: q.x + q.s * k, y: q.y } : { x: q.x, y: q.y + q.s * k };
    return `M ${p.x} ${p.y} C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${q.x} ${q.y}`;
  }
  function drawEdges() {
    while (edgeG.firstChild) edgeG.removeChild(edgeG.firstChild);
    for (const e of data.edges) {
      const a = byId[e.from]; const b = byId[e.to];
      if (!a || !b) continue;
      const d = edgePath(a, b);
      const selId = e.kind === 'specializes' ? null : e.id;
      const tip = e.kind === 'participant' ? `Participant ${e.label}: multiplicity ${e.mult}, source multiplicity ${e.source}` : e.kind === 'composition' ? `Composition ${e.label}: ${e.mult}` : `specializes`;
      const path = sv('path', { class: `edge ${e.kind}${selId && S.selected === selId ? ' sel' : ''}`, d,
        'marker-start': e.kind === 'composition' ? 'url(#m-diamond)' : null,
        'marker-end': e.kind === 'specializes' ? 'url(#m-tri)' : 'url(#m-arrow)' });
      edgeG.append(path, sv('path', { class: 'ehit', d, 'data-id': selId || e.from }, sv('title', {}, tip)));
      if (e.label && !lod()) {
        const L = path.getTotalLength ? path.getTotalLength() : 0;
        const pt = L ? path.getPointAtLength(L * 0.55) : null;
        if (pt) edgeG.append(sv('text', { class: 'elabel', x: pt.x + 4, y: pt.y - 4 }, e.kind === 'participant' ? `${e.label} [${e.mult}]` : e.label));
      }
    }
  }
  function drawNodes() {
    while (nodeG.firstChild) nodeG.removeChild(nodeG.firstChild);
    for (const n of nodes) nodeG.append(nodeEl(n));
  }
  function redraw() { drawNodes(); drawEdges(); drawMini(); }

  // --- connections -------------------------------------------------------------------------------
  async function connect(from, to, cx, cy) {
    let opts;
    try { opts = await api.get(`${P()}/connect-options?${new URLSearchParams({ source: from.id, target: to.id })}`); } catch (e) { showError(e); return; }
    if (!opts.length) { toast(conceptual ? t('noConnect') : t('noConnectRealize'), { error: true }); return; }
    const name = (id) => byId[id]?.name || '?';
    const items = [{ group: `${from.name} → ${to.name}` }];
    for (const o of opts) {
      if (o.action === 'composition') {
        items.push({ label: `Composition  ${name(o.owner)}.${lowerCamel(name(o.type))} : ${name(o.type)}`, icon: icon('plus', 's'), fn: () => addComposition(o) });
      } else if (o.action === 'participant') {
        items.push({ label: `Participant  ${name(o.owner)} ◦ ${name(o.type)}`, icon: icon('link', 's'), fn: () => addParticipant(o) });
      } else if (o.action === 'association') {
        items.push({ label: t('connectAssoc', { a: name(o.types[0]), b: name(o.types[1]) }), icon: icon('box', 's'), fn: () => newAssociation({ types: o.types }) });
      } else if (o.action === 'specializes') {
        items.push({ label: `specializes  ${name(o.owner)} ▷ ${name(o.type)}`, icon: icon('layers', 's'),
          fn: () => run(`${name(o.owner)} specializes ${name(o.type)}`, [{ op: 'update', id: o.owner, refs: { specializes: [o.type] } }]).catch(() => {}) });
      } else if (o.action === 'realize') {
        items.push({ label: `realize  ${name(o.owner)}.${o.rolename} : ${name(o.type)}`, hint: o.kind, icon: icon('wand', 's'), fn: () => realize(o) });
      }
    }
    menu({ x: cx, y: cy }, items);
  }
  async function addComposition(o) {
    const owner = byId[o.owner]; const type = byId[o.type];
    const f = await charFormDialog({ title: `Composition — ${owner.name}`, lead: `${owner.name} ◆— ${type.name}`, rolename: lowerCamel(type.name), used: owner.chars.map((c) => c.rolename) });
    if (!f) return;
    run(`Characteristic '${f.rolename}' ${t('added')}`, [{ op: 'create', type: 'conceptual.Composition', parent: owner.id, feature: 'composition',
      attrs: { rolename: f.rolename, lowerBound: f.lower, upperBound: f.upper }, refs: { type: [type.id] } }]).catch(() => {});
  }
  async function addParticipant(o) {
    const owner = byId[o.owner]; const type = byId[o.type];
    const f = await charFormDialog({ title: `Participant — ${owner.name}`, lead: `${owner.name} ◦— ${type.name}`, rolename: lowerCamel(type.name), used: owner.chars.map((c) => c.rolename), participant: true });
    if (!f) return;
    run(`Participant '${f.rolename}' ${t('added')}`, [{ op: 'create', type: 'conceptual.Participant', parent: owner.id, feature: 'participant',
      attrs: { rolename: f.rolename, lowerBound: f.lower, upperBound: f.upper, sourceLowerBound: f.sourceLower, sourceUpperBound: f.sourceUpper }, refs: { type: [type.id] } }]).catch(() => {});
  }
  async function realize(o) {
    try {
      const r = await api.post(`${P()}/scaffold`, { action: 'char', entity: o.owner, realizes: o.realizes, typeId: o.type, rolename: o.rolename });
      S.project.history = r.history;
      await refresh();
      for (const w of r.warnings || []) toast(m(w), { error: true });
      toast(`realize ${o.rolename} ✓`);
    } catch (e) { showError(e); }
  }

  // --- interactions ------------------------------------------------------------------------------
  let drag = null;
  const saveLayout = debounce(() => {
    const positions = Object.fromEntries(nodes.map((n) => [n.id, { x: Math.round(n.x), y: Math.round(n.y) }]));
    api.put(`${P()}/layout`, { level, positions }).catch(showError);
  }, 500);
  const nodeAt = (cx, cy) => { const el = document.elementFromPoint(cx, cy); const g = el && el.closest && el.closest('g.node'); return g ? byId[g.dataset.id] : null; };
  svg.addEventListener('pointerdown', (ev) => {
    if (ev.button !== 0) return;
    const port = ev.target.closest('.port-hit, .port');
    const g = ev.target.closest('g.node');
    const eh = ev.target.closest('.ehit');
    svg.setPointerCapture(ev.pointerId);
    if (port && g) {
      const n = byId[g.dataset.id];
      const p0 = portOf(n);
      const line = sv('path', { class: 'link-temp', d: `M ${p0.x} ${p0.y} L ${p0.x} ${p0.y}` });
      tempG.append(line);
      drag = { kind: 'link', n, p0, line, over: null };
      host.classList.add('linking');
    } else if (g) { const n = byId[g.dataset.id]; drag = { kind: 'node', n, sx: ev.clientX, sy: ev.clientY, ox: n.x, oy: n.y, moved: false }; }
    else if (eh) { drag = { kind: 'edge', id: eh.dataset.id, sx: ev.clientX, sy: ev.clientY }; }
    else { drag = { kind: 'pan', sx: ev.clientX, sy: ev.clientY, ox: tx, oy: ty }; svg.classList.add('panning'); }
  });
  svg.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    if (drag.kind === 'link') {
      const q = toModel(ev.clientX, ev.clientY);
      const k = Math.max(30, Math.abs(q.x - drag.p0.x) * 0.4);
      drag.line.setAttribute('d', `M ${drag.p0.x} ${drag.p0.y} C ${drag.p0.x + k} ${drag.p0.y}, ${q.x - k} ${q.y}, ${q.x} ${q.y}`);
      const over = nodeAt(ev.clientX, ev.clientY);
      if (over !== drag.over) {
        nodeG.querySelectorAll('g.node.drop').forEach((x) => x.classList.remove('drop'));
        if (over) nodeG.querySelector(`[data-id="${CSS.escape(over.id)}"]`)?.classList.add('drop');
        drag.over = over;
      }
      return;
    }
    if (drag.kind === 'edge') return;
    const dx = ev.clientX - drag.sx; const dy = ev.clientY - drag.sy;
    if (drag.kind === 'pan') { tx = drag.ox + dx; ty = drag.oy + dy; apply(); return; }
    if (Math.abs(dx) + Math.abs(dy) > 3) drag.moved = true;
    drag.n.x = drag.ox + dx / sc; drag.n.y = drag.oy + dy / sc;
    nodeG.querySelector(`[data-id="${CSS.escape(drag.n.id)}"]`).setAttribute('transform', `translate(${drag.n.x},${drag.n.y})`);
    drawEdges();
  });
  svg.addEventListener('pointerup', (ev) => {
    if (drag && drag.kind === 'link') {
      drag.line.remove();
      host.classList.remove('linking');
      nodeG.querySelectorAll('g.node.drop').forEach((x) => x.classList.remove('drop'));
      const target = nodeAt(ev.clientX, ev.clientY);
      if (target) connect(drag.n, target, ev.clientX, ev.clientY);
    } else if (drag && drag.kind === 'node') {
      if (drag.moved) { saveLayout(); drawMini(); } else select(drag.n.id, { slice: false, force: true });
    } else if (drag && drag.kind === 'edge') {
      if (Math.abs(ev.clientX - drag.sx) + Math.abs(ev.clientY - drag.sy) < 4) select(drag.id, { slice: false, force: true });
    }
    drag = null; svg.classList.remove('panning');
  });
  svg.addEventListener('dblclick', (ev) => {
    const g = ev.target.closest('g.node');
    if (g) { S.view = 'slice'; setPref('fm.view', 'slice'); select(g.dataset.id, { force: true }); emit('slice'); }
  });
  svg.addEventListener('wheel', (ev) => {
    ev.preventDefault();
    const r = svg.getBoundingClientRect();
    const mx = ev.clientX - r.left; const my = ev.clientY - r.top;
    const f = Math.exp(-ev.deltaY * 0.0015);
    const ns = Math.min(2.5, Math.max(0.2, sc * f));
    const wasLod = lod();
    tx = mx - (mx - tx) * (ns / sc); ty = my - (my - ty) * (ns / sc); sc = ns;
    apply();
    if (wasLod !== lod()) redraw();
  }, { passive: false });
  svg.addEventListener('keydown', (ev) => {
    const g = ev.target.closest && ev.target.closest('g.node');
    if (g && ev.key === 'Enter') select(g.dataset.id, { slice: false, force: true });
  });

  function bounds() {
    const xs = nodes.map((n) => n.x), ys = nodes.map((n) => n.y);
    const xe = nodes.map((n) => n.x + (n.w || 200)), ye = nodes.map((n) => n.y + (n.h || 60));
    return { x: Math.min(...xs) - 30, y: Math.min(...ys) - 30, x2: Math.max(...xe) + 30, y2: Math.max(...ye) + 30 };
  }
  function fit() {
    const b = bounds(); const r = svg.getBoundingClientRect();
    sc = Math.min(1.0, Math.max(0.2, Math.min(r.width / (b.x2 - b.x), r.height / (b.y2 - b.y))));
    tx = (r.width - (b.x2 - b.x) * sc) / 2 - b.x * sc; ty = (r.height - (b.y2 - b.y) * sc) / 2 - b.y * sc;
    apply(); redraw();
  }

  // minimap
  const mini = sv('svg', {});
  const miniBox = h('div', { class: 'minimap', 'aria-hidden': 'true' }); miniBox.append(mini);
  function drawMini() {
    while (mini.firstChild) mini.removeChild(mini.firstChild);
    const b = bounds(); const r = svg.getBoundingClientRect();
    mini.setAttribute('viewBox', `${b.x} ${b.y} ${b.x2 - b.x} ${b.y2 - b.y}`);
    for (const n of nodes) {
      const w = n.w || 200; const hh = n.h || 60;
      mini.append(n.assoc
        ? sv('polygon', { points: hexPoints(w, hh), transform: `translate(${n.x},${n.y})`, fill: SOFT[level], stroke: HUE[level], 'stroke-width': 3 })
        : sv('rect', { x: n.x, y: n.y, width: w, height: hh, fill: SOFT[level], stroke: HUE[level], 'stroke-width': 3, rx: 6 }));
    }
    mini.append(sv('rect', { x: -tx / sc, y: -ty / sc, width: r.width / sc, height: r.height / sc, fill: 'none', stroke: 'var(--focus)', 'stroke-width': 6 }));
  }
  miniBox.addEventListener('click', (ev) => {
    const b = bounds(); const mr = miniBox.getBoundingClientRect(); const r = svg.getBoundingClientRect();
    const s = Math.max((b.x2 - b.x) / mr.width, (b.y2 - b.y) / mr.height);
    const cx = b.x + (ev.clientX - mr.left) * s; const cy = b.y + (ev.clientY - mr.top) * s;
    tx = r.width / 2 - cx * sc; ty = r.height / 2 - cy * sc; apply();
  });

  function exportSvg() {
    const clone = svg.cloneNode(true);
    clone.querySelectorAll('.port, .port-hit, .ehit').forEach((x) => x.remove());
    const cs = getComputedStyle(document.documentElement);
    const vars = ['--paper', '--panel', '--ink', '--ink-2', '--muted', '--faint', '--line', '--c', '--l', '--p', '--c-soft', '--l-soft', '--p-soft', '--c-ink', '--l-ink', '--p-ink', '--focus'];
    const b = bounds();
    clone.setAttribute('xmlns', NS);
    clone.setAttribute('viewBox', `${b.x} ${b.y} ${b.x2 - b.x} ${b.y2 - b.y}`);
    clone.setAttribute('width', b.x2 - b.x); clone.setAttribute('height', b.y2 - b.y);
    clone.querySelector('g').setAttribute('transform', '');
    const style = document.createElementNS(NS, 'style');
    style.textContent = `svg{${vars.map((v) => `${v}:${cs.getPropertyValue(v)}`).join(';')};background:${cs.getPropertyValue('--paper')}}
      .node rect.body{fill:var(--panel);stroke:var(--line)} text{font:12px Consolas,monospace;fill:var(--ink)} text.nm{font-weight:650;font-size:13px}
      .ty{fill:var(--muted)} .mu{fill:var(--faint);font-size:11px} .edge{fill:none;stroke:var(--ink-2);stroke-width:1.3}
      .edge.participant{stroke-dasharray:5 4} .edge.specializes{stroke:var(--muted)} .elabel{font-size:11px;fill:var(--muted)}`;
    clone.insertBefore(style, clone.firstChild);
    return new XMLSerializer().serializeToString(clone);
  }
  const tools = h('div', { class: 'tools' },
    h('button', { class: 'btn sm', onclick: fit }, icon('fit', 's'), t('fitView')),
    h('button', { class: 'btn sm', onclick: () => { autoLayout(nodes, data.edges); redraw(); saveLayout(); fit(); } }, icon('grid', 's'), t('autoLayout')),
    h('button', { class: 'btn sm', onclick: () => download(`${S.project.name}_${level}.svg`, new Blob([exportSvg()], { type: 'image/svg+xml' })) }, icon('download', 's'), t('exportSvg')),
    h('button', { class: 'btn sm', onclick: () => {
      const s = exportSvg(); const b = bounds();
      const img = new Image();
      img.onload = () => {
        const c = document.createElement('canvas'); const k = 2;
        c.width = (b.x2 - b.x) * k; c.height = (b.y2 - b.y) * k;
        const ctx = c.getContext('2d'); ctx.scale(k, k); ctx.drawImage(img, 0, 0);
        c.toBlob((blob) => download(`${S.project.name}_${level}.png`, blob));
      };
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(s);
    } }, icon('download', 's'), t('exportPng')));
  const legend = h('div', { class: 'legend' },
    h('span', { class: 'row', style: { gap: '6px' } }, svgLine('composition'), t('legendComp')),
    h('span', { class: 'row', style: { gap: '6px' } }, svgLine('participant'), t('legendPart')),
    h('span', { class: 'row', style: { gap: '6px' } }, svgLine('specializes'), t('legendSpec')),
    h('span', { class: 'row', style: { gap: '6px' } }, svgHex(level), 'Association'),
    h('span', { class: 'row', style: { gap: '6px' } }, svgPort(), conceptual ? t('legendConnect') : t('legendConnectRealize')));
  host.append(tools, legend, miniBox);
  if (addBar) host.append(addBar);
  redraw();
  if (!view) fit(); else apply();
  if (unsubSelect) unsubSelect();
  unsubSelect = on('diagram-select', () => {
    for (const g of nodeG.querySelectorAll('g.node')) g.classList.toggle('sel', g.dataset.id === S.selected);
    drawEdges();
  });
}

function svgLine(kind) {
  const s = sv('svg', { viewBox: '0 0 34 10' });
  s.append(sv('path', { d: 'M2 5 H32', class: `edge ${kind}`, stroke: kind === 'specializes' ? 'var(--muted)' : 'var(--ink-2)', 'stroke-dasharray': kind === 'participant' ? '5 4' : null, fill: 'none' }));
  if (kind === 'composition') s.append(sv('path', { d: 'M2 5 L7 2 L12 5 L7 8 Z', fill: 'var(--ink-2)' }));
  if (kind === 'specializes') s.append(sv('path', { d: 'M24 1 L32 5 L24 9 Z', fill: 'var(--panel)', stroke: 'var(--muted)' }));
  if (kind === 'participant') s.append(sv('path', { d: 'M27 2 L32 5 L27 8', fill: 'none', stroke: 'var(--ink-2)' }));
  return s;
}
function svgHex(level) {
  const s = sv('svg', { viewBox: '0 0 34 14' });
  s.append(sv('polygon', { points: '6,1 28,1 33,7 28,13 6,13 1,7', fill: 'var(--panel)', stroke: HUE[level], 'stroke-width': 1.4 }));
  return s;
}
function svgPort() {
  const s = sv('svg', { viewBox: '0 0 34 14' });
  s.append(sv('path', { d: 'M8 7 C 16 7, 18 3, 30 3', fill: 'none', stroke: 'var(--focus)', 'stroke-width': 1.4, 'stroke-dasharray': '3 3' }));
  s.append(sv('circle', { cx: 6, cy: 7, r: 4, fill: 'var(--focus)' }));
  return s;
}
