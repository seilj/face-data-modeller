// Right pane: metamodel-driven property editor with constraint-aware pickers.
import { api } from './api.js';
import { clear, combo, h, icon, menu, sevIcon } from './dom.js';
import { m, t } from './i18n.js';
import { IDENT, P, S, emit, lvLetter, lvOf, on, run, select, showError } from './store.js';
import { addChild, describeWithAI, downselectToggle, openPathEditor } from './dialogs.js';
import { changeType, deleteWithCascade } from './charops.js';

const lvBadge = (type) => { const l = lvLetter(lvOf(type)); return h('span', { class: `lv ${l}` }, l.toUpperCase()); };
const multStr = (v) => (String(v) === '-1' ? '*' : String(v ?? ''));
const parseMult = (s) => (String(s).trim() === '*' ? '-1' : String(s).trim());
export const lowerCamel = (s) => {
  const parts = String(s || '').replace(/(_Meas|_MeasAxis|Measurement)$/, '').split(/[^A-Za-z0-9]+/).filter(Boolean);
  if (!parts.length) return 'value';
  const out = parts[0][0].toLowerCase() + parts[0].slice(1) + parts.slice(1).map((p) => p[0].toUpperCase() + p.slice(1)).join('');
  return /^[a-zA-Z]/.test(out) ? out : 'v' + out;
};

export function chip(item, { onRemove } = {}) {
  if (!item) return null;
  const tags = [];
  if (item.sdm) tags.push(h('span', { class: 'tag sdm', style: { height: '16px', fontSize: '10px' } }, 'SDM'));
  if (item.deprecated) tags.push(h('span', { class: 'tag dep', style: { height: '16px', fontSize: '10px' } }, 'DEP'));
  return h('span', { class: `chip${item.missing ? ' missing' : ''}`, title: `${item.metatype || ''} ${item.name}`, onclick: () => !item.missing && select(item.id) },
    item.type ? lvBadge(item.type) : null, h('span', { class: 't' }, item.name), ...tags,
    onRemove ? h('button', { class: 'x', 'aria-label': t('delete'), onclick: (e) => { e.stopPropagation(); onRemove(); } }, icon('x', 's')) : null);
}

export function candidateLoader(params) {
  return async (q) => {
    const qs = new URLSearchParams({ ...params, q, limit: 200 });
    const res = await api.get(`${P()}/candidates?${qs}`).catch((e) => { showError(e); return []; });
    return res.map((c) => ({
      ...c, lv: lvLetter(lvOf(c.type)),
      description: [c.metatype, c.owner ? `@${c.owner}` : null, c.description].filter(Boolean).join(' — '),
      tags: [c.sdm ? h('span', { class: 'tag sdm' }, 'SDM') : null, c.deprecated ? h('span', { class: 'tag dep' }, t('deprecated')) : null].filter(Boolean),
    }));
  };
}

const upd = (id, attrs, refs, label) => run(label || t('change'), [{ op: 'update', id, attrs, refs }], { quiet: true }).catch(() => {});

function identInput(value, onCommit, { placeholder = '', ro = false } = {}) {
  const inp = h('input', { class: 'input mono', value: value || '', placeholder, readonly: ro, spellcheck: 'false' });
  const hint = h('div', { class: 'err hidden' }, t('identHint'));
  const check = () => { const bad = inp.value && !IDENT.test(inp.value); inp.classList.toggle('invalid', bad); hint.classList.toggle('hidden', !bad); };
  inp.addEventListener('input', check);
  inp.addEventListener('change', () => { check(); if (inp.value !== (value || '')) onCommit(inp.value); });
  inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') inp.blur(); });
  check();
  return h('div', null, inp, hint);
}

function attrEditor(d, f) {
  const ro = d.readonly;
  const val = d.attrs[f.name];
  const label = h('label', { class: f.lower > 0 && f.default == null ? 'req' : '' }, f.name);
  if (ro) {
    const shown = Array.isArray(val) ? val.join('\n') : (val ?? '');
    return h('div', { class: 'field' }, label, f.name === 'description' || f.name === 'specification'
      ? h('div', { style: { whiteSpace: 'pre-wrap', fontSize: '12.5px', color: 'var(--ink-2)' } }, shown || '—')
      : h('div', { class: 'mono' }, shown === '' ? '—' : multStr(shown)));
  }
  const commit = (v) => upd(d.id, { [f.name]: v }, undefined, `${f.name} ${t('change')}`);
  if (f.name === 'name' || f.name === 'rolename') return h('div', { class: 'field' }, label, identInput(val, commit));
  if (f.many) {
    const ta = h('textarea', { class: 'textarea mono', rows: 3, value: (val || []).join('\n') });
    ta.addEventListener('change', () => commit(ta.value.split('\n').map((s) => s.trim()).filter(Boolean)));
    return h('div', { class: 'field' }, label, ta, h('span', { class: 'hint' }, 'one per line'));
  }
  if (f.type === 'Boolean') {
    const cb = h('input', { type: 'checkbox', checked: String(val) === 'true', onchange: (e) => commit(e.target.checked) });
    return h('div', { class: 'field' }, h('label', { class: 'check' }, cb, f.name));
  }
  if (f.name === 'description') {
    const ta = h('textarea', { class: 'textarea', rows: 3, value: val || '' });
    ta.addEventListener('change', () => commit(ta.value));
    return h('div', { class: 'field' }, h('div', { class: 'row' }, label, h('span', { class: 'spacer' }),
      h('button', { class: 'btn ghost sm', onclick: () => describeWithAI(d.id) }, icon('spark', 's'), t('aiDescribe'))), ta);
  }
  if (f.name === 'specification') {
    const ta = h('textarea', { class: 'textarea mono', rows: 4, value: val || '', spellcheck: 'false' });
    const out = h('div', { class: 'hint' });
    ta.addEventListener('change', () => commit(ta.value));
    const chk = async () => {
      const r = await api.post(`${P()}/query/check`, { spec: ta.value, level: d.level }).catch(showError);
      clear(out);
      if (!r) return;
      if (!r.problems.length) out.append(h('span', { style: { color: 'var(--p)' } }, t('queryOk')));
      for (const p of r.problems) out.append(h('div', { class: 'err' }, `@${p.pos}: ${m(p)}`));
    };
    return h('div', { class: 'field' }, label, ta, h('div', { class: 'row' }, h('button', { class: 'btn sm', onclick: chk }, icon('query', 's'), t('queryCheck'))), out);
  }
  const isMult = /Bound$/.test(f.name) && f.type === 'Integer';
  const inp = h('input', { class: `input ${f.type !== 'String' ? 'mono' : ''}`, value: isMult ? multStr(val) : (val ?? '') });
  inp.addEventListener('change', () => commit(isMult ? parseMult(inp.value) : inp.value));
  inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') inp.blur(); });
  return h('div', { class: 'field' }, label, inp, isMult ? h('span', { class: 'hint' }, "'*' = -1 (unbounded)") : null);
}

function refEditor(d, f) {
  const vals = d.refs[f.name] || [];
  const ro = d.readonly;
  const ids = vals.map((v) => v.id);
  const removable = !ro && (f.many || f.lower === 0);
  const chips = h('div', { class: 'chips' }, ...vals.map((v, i) => chip(v, removable ? {
    onRemove: () => upd(d.id, undefined, { [f.name]: ids.filter((_, j) => j !== i) }, `${f.name} ${t('delete')}`),
  } : {})));
  if (!vals.length) chips.append(h('span', { class: f.lower > 0 ? 'tag err' : 'faint' }, f.lower > 0 ? `${t('pickType')} *` : t('none')));
  if (!ro && f.name === 'type' && /\.(Composition|Participant)$/.test(d.type)) {
    const realizers = (d.backrefs?.realizes || []).length;
    chips.append(h('button', { class: 'btn sm', onclick: () => changeType({ id: d.id, rolename: d.attrs.rolename, type: vals[0] || null }, d.level, { realizerCount: realizers }) }, vals.length ? t('change') : t('select')));
  } else if (!ro) {
    const btn = h('button', { class: 'btn sm', onclick: (e) => combo(e.currentTarget, {
      load: candidateLoader({ element: d.id, feature: f.name }), placeholder: `${f.name}: ${S.classes[f.type]?.name || f.type}`,
      footer: t('select'),
      onPick: (it) => { if (!it) return; upd(d.id, undefined, { [f.name]: f.many ? [...ids, it.id] : [it.id] }, `${f.name} ${t('change')}`); },
    }) }, f.many ? icon('plus', 's') : null, f.many ? t('add') : vals.length ? t('change') : t('select'));
    chips.append(btn);
  }
  return h('div', { class: 'refrow' }, h('span', { class: `k ${f.lower > 0 ? 'req' : ''}` }, f.name), chips);
}

function charList(d) {
  const rows = [...(d.children.composition || []), ...(d.children.participant || [])];
  const wrap = h('div', { class: 'list' });
  for (const c of rows) {
    const ty = c.type.endsWith('Participant') ? (c.resolvedType || c.typeRef) : c.typeRef;
    wrap.append(h('div', { class: 'li', onclick: () => select(c.id, { slice: false, force: true }) },
      c.type.endsWith('Participant') ? h('span', { class: 'tag', title: 'Participant' }, icon('link', 's')) : null,
      h('span', { class: 'mono' }, c.rolename || c.rolenameEffective || '—'),
      h('span', { class: 'faint mono' }, ty ? ty.name : '?'),
      h('span', { class: 'spacer' }), h('span', { class: 'faint mono' }, `${multStr(c.lowerBound)}..${multStr(c.upperBound)}`)));
  }
  if (!rows.length) wrap.append(h('div', { class: 'faint' }, '—'));
  if (!d.readonly) wrap.append(h('button', { class: 'btn sm', style: { justifySelf: 'start', marginTop: '4px' }, onclick: () => { S.view = 'slice'; select(d.id, { force: true }); emit('slice'); } }, icon('table', 's'), t('editInRealization')));
  return wrap;
}

function containmentSection(d, f) {
  const kids = d.children[f.name] || [];
  const cls = S.classes[f.type];
  const canAdd = !d.readonly && (f.upper === -1 || kids.length < f.upper);
  const sec = h('div', { class: 'sec' }, h('h3', null, f.name, h('span', { class: 'faint' }, `(${kids.length})`), h('span', { class: 'spacer' }),
    canAdd ? h('button', { class: 'btn ghost sm', onclick: (e) => {
      const subs = cls.concreteSubtypes;
      if (subs.length === 1) addChild(d.id, f.name, subs[0]);
      else menu(e.currentTarget, subs.map((st) => ({ label: S.classes[st].name, fn: () => addChild(d.id, f.name, st) })));
    } }, icon('plus', 's'), t('add')) : null));
  const list = h('div', { class: 'list' });
  for (const c of kids) {
    list.append(h('div', { class: 'li', onclick: () => select(c.id, { slice: false }) }, lvBadge(c.type),
      h('span', { class: 'mono' }, c.label), h('span', { class: 'faint' }, c.metatype),
      c.typeRef ? h('span', { class: 'faint mono' }, `: ${c.typeRef.name}`) : null,
      h('span', { class: 'spacer' }),
      !d.readonly ? h('button', { class: 'btn ghost icon sm', 'aria-label': t('delete'), onclick: (e) => { e.stopPropagation(); run(t('delete'), [{ op: 'delete', id: c.id }]).catch(() => {}); } }, icon('trash', 's')) : null));
  }
  sec.append(list);
  return sec;
}

function problemBox(p) {
  const acts = h('div', { class: 'acts' });
  if (p.fix && p.fix.commands) acts.append(h('button', { class: 'btn sm', onclick: () => run(m(p.fix.label), p.fix.commands).catch(() => {}) }, icon('wand', 's'), m(p.fix.label)));
  return h('div', { class: `problem ${p.severity}` }, sevIcon(p.severity),
    h('div', null, h('div', null, m(p.message)), h('div', { class: 'src' }, `${p.code} · ${p.source}`), acts));
}

export function mountInspector(root) {
  const body = h('div', { class: 'pane-body insp' });
  root.append(body);
  function render() {
    clear(body);
    const d = S.detail;
    if (!d) {
      body.append(h('div', { class: 'empty', style: { paddingTop: '60px' } }, h('h3', null, t('selectSomething')), h('div', null, t('selectHint')),
        h('button', { class: 'btn ghost sm', style: { marginTop: '12px' }, onclick: () => emit('toggle-inspector', false) }, t('hidePanel'))));
      return;
    }
    const cls = S.classes[d.type];
    const tags = [];
    if (d.sdm) tags.push(h('span', { class: 'tag sdm' }, 'SDM · read-only'));
    if ((S.meta.ccbTypes || []).includes(d.type) && !d.sdm) tags.push(h('span', { class: 'tag ccb' }, t('ccbTag')));
    if (d.down) tags.push(h('span', { class: 'tag' }, icon('eyeoff', 's'), 'down-selected'));
    body.append(h('div', { class: 'insp-head' },
      h('div', { class: 'kind' }, lvBadge(d.type), d.metatype, h('span', { class: 'spacer' }), ...tags,
        h('button', { class: 'btn ghost icon sm', title: t('toggleInspector'), 'aria-label': t('toggleInspector'), onclick: () => emit('toggle-inspector', false) }, icon('x', 's'))),
      h('h2', null, d.label), h('div', { class: 'path' }, d.path)));

    if (d.problems.length) {
      const sec = h('div', { class: 'sec' }, h('h3', null, t('problems'), h('span', { class: 'faint' }, `(${d.problems.length})`)));
      d.problems.forEach((p) => sec.append(problemBox(p)));
      body.append(sec);
    }
    const attrs = cls.features.filter((f) => f.kind === 'attribute');
    if (attrs.length) body.append(h('div', { class: 'sec' }, h('h3', null, 'Attributes'), ...attrs.map((f) => attrEditor(d, f))));
    const refs = cls.features.filter((f) => f.kind === 'reference');
    if (refs.length) body.append(h('div', { class: 'sec' }, h('h3', null, 'References'), ...refs.map((f) => refEditor(d, f))));

    const isEntity = /\.(Entity|Association)$/.test(d.type);
    if (isEntity) body.append(h('div', { class: 'sec' }, h('h3', null, 'Characteristics', h('span', { class: 'faint' }, `(${(d.children.composition || []).length + (d.children.participant || []).length})`)), charList(d)));
    for (const f of cls.features.filter((x) => x.kind === 'containment')) {
      if (isEntity && (f.name === 'composition' || f.name === 'participant')) continue;
      if (d.type.endsWith('DataModel')) continue;
      body.append(containmentSection(d, f));
    }
    const back = Object.entries(d.backrefs || {});
    if (back.length) {
      const sec = h('div', { class: 'sec' }, h('h3', null, t('referencedBy')));
      for (const [k, items] of back) sec.append(h('div', { class: 'refrow' }, h('span', { class: 'k' }, `← ${k}`), h('div', { class: 'chips' }, ...items.slice(0, 40).map((x) => chip(x)), items.length > 40 ? h('span', { class: 'faint' }, `+${items.length - 40}`) : null)));
      body.append(sec);
    }
    if (d.raw && d.raw.length) body.append(h('div', { class: 'sec' }, h('h3', null, 'Pass-through XML'), ...d.raw.map((r) => h('div', { class: 'mono faint' }, `${r.tag} ${r.xmiType || ''}`))));

    if (!d.readonly) {
      const acts = h('div', { class: 'row wrap' });
      if (/\.(Composition|Participant)$/.test(d.type) && d.level !== 'platform') {
        acts.append(h('button', { class: 'btn', onclick: () => downselectToggle(d.id, !d.down) }, icon('eyeoff', 's'), d.down ? t('undoDownselect') : 'down-select'));
      }
      if (/\.Participant$/.test(d.type)) acts.append(h('button', { class: 'btn', onclick: () => openPathEditor(d.id) }, 'path'));
      acts.append(h('span', { class: 'spacer' }), h('button', { class: 'btn danger', onclick: () => deleteWithCascade(d.id) }, icon('trash', 's'), t('delete')));
      body.append(h('div', { class: 'sec' }, acts));
    } else {
      body.append(h('div', { class: 'sec faint', style: { fontSize: '12px' } }, t('sdmReadonlyNote')));
    }
  }
  on('detail', render);
  on('lang', render);
  render();
  void emit;
}
