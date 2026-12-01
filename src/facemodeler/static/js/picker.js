// Type picker: valid candidates shown in their package hierarchy (this project first, then the SDM
// with its own package structure). Search keeps the ancestor path of every match.
import { api } from './api.js';
import { clear, debounce, h, icon, modal } from './dom.js';
import { t } from './i18n.js';
import { P, lvLetter, lvOf, showError } from './store.js';

const NUMERIC = new Set(['Short', 'Long', 'LongLong', 'UShort', 'ULong', 'ULongLong', 'Float', 'Double', 'LongDouble', 'Fixed']);
export const isNumericType = (item) => !!item && NUMERIC.has(item.metatype);

const badge = (type) => { const l = lvLetter(lvOf(type)); return h('span', { class: `lv ${l}` }, l.toUpperCase()); };

/** Embeddable tree. params → GET /candidate-tree. onSelect(item) on click/arrow, onActivate(item) on double-click/Enter. */
export function treePicker({ params, selectedId = null, preselectFirst = false, onSelect = () => {}, onActivate = () => {} }) {
  const q = h('input', { class: 'input', placeholder: t('searchName'), 'aria-label': t('searchName'), spellcheck: 'false' });
  const tree = h('div', { class: 'tp-tree', role: 'tree', tabindex: 0, 'aria-label': 'type' });
  const count = h('div', { class: 'tp-count' });
  const el = h('div', { class: 'tp' }, h('div', { class: 'tp-search' }, icon('search', 's'), q), tree, count);
  let data = null; let open = new Set(); let flat = []; let cur = selectedId; let seq = 0; let first = true;

  const walk = (nodes, fn, path = []) => { for (const n of nodes) { fn(n, path); if (n.children) walk(n.children, fn, [...path, n]); } };

  async function load() {
    const my = ++seq;
    tree.classList.add('busy');
    let r;
    try { r = await api.get(`${P()}/candidate-tree?${new URLSearchParams({ ...params, q: q.value.trim() })}`); } catch (e) { showError(e); return; } finally { tree.classList.remove('busy'); }
    if (my !== seq) return;
    data = r;
    const query = !!q.value.trim();
    open = new Set();
    let firstItem = null;
    walk(r.roots, (n, path) => {
      if (n.kind === 'item') {
        if (!firstItem) firstItem = n;
        if (n.id === cur) path.forEach((a) => open.add(a.id));
        return;
      }
      if (query || r.total <= 40 || n.kind === 'root' || path.length === 1) open.add(n.id);
    });
    if (first && !cur && preselectFirst && firstItem) {
      cur = firstItem.id;
      walk(r.roots, (n, path) => { if (n.id === cur) path.forEach((a) => open.add(a.id)); });
      onSelect(firstItem);
    } else if (cur) {
      let found = null;
      walk(r.roots, (n) => { if (n.id === cur && n.kind === 'item') found = n; });
      if (found && first) onSelect(found);
    }
    first = false;
    render();
  }

  function render() {
    clear(tree); flat = [];
    if (!data) return;
    if (!data.total) {
      tree.append(h('div', { class: 'tp-empty' }, q.value.trim() ? t('noMatch') : t('noCandidates')));
      count.textContent = '';
      return;
    }
    const row = (n, depth) => {
      const isItem = n.kind === 'item';
      const isOpen = open.has(n.id);
      flat.push(n);
      const r = h('div', {
        class: `tp-row${isItem ? ' item' : ' grp'}${n.id === cur ? ' sel' : ''}${n.kind === 'root' ? ' root' : ''}`,
        role: 'treeitem', 'aria-selected': n.id === cur ? 'true' : 'false', 'aria-expanded': isItem ? null : String(isOpen),
        'data-id': n.id, style: { paddingLeft: `${8 + depth * 16}px` },
        title: isItem ? [n.metatype, n.description].filter(Boolean).join(' — ') : n.name,
        onclick: () => (isItem ? choose(n) : toggle(n)),
        ondblclick: () => isItem && onActivate(n),
      },
      h('span', { class: 'tw' }, isItem ? null : icon('chev', 's')),
      isItem ? badge(n.type) : n.kind === 'root' ? icon(n.id === '#sdm' ? 'shield' : 'box', 's') : icon('folder', 's'),
      h('span', { class: `nm${isItem ? ' mono' : ''}` }, n.name),
      isItem ? h('span', { class: 'mt' }, n.metatype) : h('span', { class: 'ct' }, n.count),
      n.deprecated ? h('span', { class: 'tag dep' }, 'DEPRECATED') : null);
      tree.append(r);
      if (!isItem && isOpen) for (const c of n.children) row(c, depth + 1);
    };
    for (const root of data.roots) row(root, 0);
    count.textContent = `${data.total}`;
    tree.querySelector('.tp-row.sel')?.scrollIntoView({ block: 'nearest' });
  }

  function toggle(n) { open.has(n.id) ? open.delete(n.id) : open.add(n.id); render(); }
  function choose(n) { cur = n.id; render(); onSelect(n); }

  tree.addEventListener('keydown', (e) => {
    const i = flat.findIndex((n) => n.id === cur);
    const at = flat[i];
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      const nx = flat[Math.max(0, Math.min(flat.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)))];
      if (nx) { cur = nx.id; render(); if (nx.kind === 'item') onSelect(nx); }
      e.preventDefault();
    } else if (e.key === 'ArrowRight' && at && at.kind !== 'item') { open.add(at.id); render(); e.preventDefault(); }
    else if (e.key === 'ArrowLeft' && at && at.kind !== 'item') { open.delete(at.id); render(); e.preventDefault(); }
    else if (e.key === 'Enter' && at) { if (at.kind === 'item') onActivate(at); else toggle(at); e.preventDefault(); }
  });
  q.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { tree.focus(); if (!cur && flat.length) { const it = flat.find((n) => n.kind === 'item'); if (it) choose(it); } e.preventDefault(); }
    if (e.key === 'Enter') { const it = flat.find((n) => n.id === cur && n.kind === 'item') || (flat.filter((n) => n.kind === 'item').length === 1 ? flat.find((n) => n.kind === 'item') : null); if (it) onActivate(it); e.preventDefault(); }
  });
  q.addEventListener('input', debounce(load, 160));
  load();
  return { el, focus: () => q.focus(), reload: (id) => { if (id) { cur = id; first = true; } return load(); }, setParams: (p) => { params = p; cur = null; first = true; return load(); } };
}

/** Details of a picked candidate (Measurements show system, axes and VTUs). */
export function preview(item) {
  if (!item) return h('div', { class: 'pv empty' }, t('pickHint'));
  const d = item.detail;
  return h('div', { class: 'pv' },
    h('div', { class: 'pv-k' }, badge(item.type), item.metatype, item.sdm ? h('span', { class: 'tag sdm' }, 'SDM') : null),
    h('div', { class: 'pv-n mono' }, item.name),
    item.description ? h('p', { class: 'pv-d' }, item.description) : null,
    d ? h('dl', { class: 'pv-m' },
      h('dt', null, 'MeasurementSystem'), h('dd', { class: 'mono' }, d.measurementSystem || '—'),
      ...d.axes.flatMap((a) => [h('dt', null, 'MeasurementAxis'), h('dd', null, h('span', { class: 'mono' }, a.name),
        ...a.vtus.map((v) => h('div', { class: 'vtu' }, h('span', { class: 'mono' }, v.name), ` · Unit ${v.unit || '—'} · ValueType ${v.valueType || '—'}`)))]),
      d.attributes.length ? [h('dt', null, 'MeasurementAttribute'), h('dd', { class: 'mono' }, d.attributes.join(', '))] : null,
      h('dt', null, 'PDM'), h('dd', null, d.platformShape === 'primitive' ? 'Primitive' : d.platformShape === 'struct' ? 'Struct' : 'Sequence', h('span', { class: 'faint' }, ' (Vol.3 Table 4)'))) : null);
}

/** Modal type picker. Resolves with the chosen item or null. */
export function pickTypeDialog({ title, params, currentId = null, actions = [] }) {
  return new Promise((resolve) => {
    let picked = null; let done = false;
    const pv = h('div', { class: 'tp-pv' }, preview(null));
    const ok = h('button', { class: 'btn primary', disabled: true, onclick: () => finish(picked) }, t('select'));
    const tp = treePicker({ params, selectedId: currentId, onSelect: (it) => { picked = it; clear(pv).append(preview(it)); ok.disabled = !it || it.id === currentId; }, onActivate: (it) => finish(it) });
    const foot = [...actions.map((a) => h('button', { class: 'btn', onclick: async () => { const id = await a.fn(); if (id) { await tp.reload(id); } } }, icon(a.icon || 'plus', 's'), a.label)),
      h('span', { class: 'spacer' }), h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), ok];
    const dlg = modal({ title, wide: true, body: h('div', { class: 'tp-split' }, tp.el, pv), foot, onClose: () => { if (!done) resolve(null); } });
    setTimeout(() => tp.focus(), 40);
    function finish(it) { if (!it || it.id === currentId) return; done = true; dlg.close(); resolve(it); }
  });
}
