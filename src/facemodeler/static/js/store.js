// Global state + tiny event bus. Every write goes through run() → POST /commands.
import { getPref } from './prefs.js';
import { api } from './api.js';
import { m, t } from './i18n.js';
import { toast } from './dom.js';

export const S = {
  meta: null, classes: {}, settings: null,
  project: null, tree: null, packages: {}, index: {},
  selected: null, detail: null,
  validation: { problems: [], counts: { error: 0, warning: 0, info: 0 } },
  view: getPref('fm.view') || 'slice',
  sliceEntity: null, level: 'conceptual',
  busy: false,
};

const subs = {};
export function on(evt, fn) { (subs[evt] ||= new Set()).add(fn); return () => subs[evt].delete(fn); }
export function resetSubs() { for (const k of Object.keys(subs)) delete subs[k]; }
export function emit(evt, data) { (subs[evt] || []).forEach((fn) => { try { fn(data); } catch (e) { console.error(e); } }); }

export const P = () => `/api/projects/${S.project.id}`;
export const lvOf = (type) => (type || '').split('.')[0];
export const lvLetter = (lv) => ({ conceptual: 'c', logical: 'l', platform: 'p' }[lv] || 'd');

export async function loadMeta() {
  S.meta = await api.get('/api/meta');
  S.classes = Object.fromEntries(S.meta.classes.map((c) => [c.key, c]));
  S.settings = await api.get('/api/settings');
}

export function indexTree(node, parent = null, out = {}) {
  out[node.id] = { ...node, parent };
  for (const c of node.children || []) indexTree(c, node.id, out);
  return out;
}

export async function loadTree() {
  const r = await api.get(`${P()}/tree`);
  S.tree = r.root;
  S.packages = r.packages;
  S.index = indexTree(r.root);
  emit('tree');
}

export async function loadValidation() {
  S.validation = await api.get(`${P()}/validation`);
  emit('validation');
}

export async function loadDetail() {
  if (!S.selected) { S.detail = null; emit('detail'); return; }
  try {
    S.detail = await api.get(`${P()}/elements/${encodeURIComponent(S.selected)}`);
  } catch (e) {
    if (e.status === 404) { S.selected = null; S.detail = null; }
    else throw e;
  }
  emit('detail');
}

export async function refresh() {
  await Promise.all([loadTree(), loadValidation()]);
  await loadDetail();
  emit('changed');
}

export function select(id, opts = {}) {
  // a highlighted element always shows its properties: open the panel if it was closed
  if (id && !S.inspectorOpen && S.project) emit('toggle-inspector', true);
  if (S.selected === id && !opts.force) return;
  S.selected = id;
  emit('selection', id);
  loadDetail().catch(showError);
  // entities drive the slice view
  if (id && opts.slice !== false) {
    const n = S.index[id];
    const type = n ? n.type : (opts.type || '');
    if (/\.(Entity|Association)$/.test(type)) { S.sliceEntity = id; emit('slice'); }
  }
}

export function showError(e) {
  const d = e && e.detail;
  const msg = d && (d.ko || d.en) ? m(d) : (e && e.message) || String(e);
  toast(msg, { error: true });
}

let saveTimer = null;
export async function run(label, commands, { quiet = false } = {}) {
  S.busy = true; emit('saving', true);
  try {
    const r = await api.post(`${P()}/commands`, { label, commands });
    S.project.history = r.history;
    await refresh();
    if (!quiet) toast(label);
    return r;
  } catch (e) {
    showError(e);
    throw e;
  } finally {
    S.busy = false;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => emit('saving', false), 300);
  }
}

export async function undo() {
  const r = await api.post(`${P()}/undo`);
  S.project.history = r.history;
  await refresh();
  if (r.label) toast(`${t('undone')}: ${r.label}`);
}
export async function redo() {
  const r = await api.post(`${P()}/redo`);
  S.project.history = r.history;
  await refresh();
  if (r.label) toast(`${t('redone')}: ${r.label}`);
}

export function problemsFor(id) { return S.validation.problems.filter((p) => p.element === id); }
export function worstFor(id) {
  let w = null;
  for (const p of S.validation.problems) {
    if (p.element !== id) continue;
    if (p.severity === 'error') return 'error';
    if (p.severity === 'warning') w = 'warning';
  }
  return w;
}
export const IDENT = /^[a-zA-Z][_a-zA-Z0-9]*$/;
