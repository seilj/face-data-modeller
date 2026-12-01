// Dialogs: create/delete, scaffolding, measurement picker & wizard, path editor, export, settings, palette.
import { getPref, setPref } from './prefs.js';
import { api } from './api.js';
import { clear, combo, confirmDialog, download, h, icon, modal, toast } from './dom.js';
import { getLang, m, setLang, t } from './i18n.js';
import { IDENT, P, S, emit, lvLetter, lvOf, refresh, run, select, showError } from './store.js';
import { pickTypeDialog } from './picker.js';
import { AI_SCOPES, openAI } from './ai.js';

const lvBadge = (type) => { const l = lvLetter(lvOf(type)); return h('span', { class: `lv ${l}` }, l.toUpperCase()); };

function identField(label, value = '', placeholder = '') {
  const inp = h('input', { class: 'input mono', value, placeholder, spellcheck: 'false' });
  const err = h('div', { class: 'err hidden' }, t('identHint'));
  const check = () => { const bad = !IDENT.test(inp.value); inp.classList.toggle('invalid', bad && inp.value !== ''); err.classList.toggle('hidden', !bad || inp.value === ''); return !bad; };
  inp.addEventListener('input', check);
  return { el: h('div', { class: 'field' }, h('label', { class: 'req' }, label), inp, err), inp, check };
}

let identObsCache = null;
async function identifierObservable() {
  if (identObsCache !== null) return identObsCache;
  const r = await api.get(`/api/sdm/${encodeURIComponent(S.project.sdm)}/search?q=Identifier&types=conceptual.Observable&limit=5`).catch(() => []);
  identObsCache = (r.find((x) => x.name === 'Identifier') || {}).id || '';
  return identObsCache;
}

export async function newElement(type, parentId, feature) {
  const cls = S.classes[type];
  const isPkg = type.startsWith('datamodel.');
  const name = identField('name', '', isPkg ? 'Navigation' : cls.name === 'Entity' ? 'AirVehicle' : '');
  const desc = h('textarea', { class: 'textarea', rows: 3 });
  const isCEnt = type === 'conceptual.Entity';
  const addId = h('input', { type: 'checkbox', checked: isCEnt && (S.settings?.autoIdentifier ?? true) });
  // optional AI draft from the description (CDM, CDM+LDM or CDM+LDM+PDM)
  let aiScope = getPref('fm.aiNewScope') || 'none'; let aiOnline = null;
  const aiSeg = h('div', { class: 'seg', role: 'group', 'aria-label': t('aiDraftScope') });
  const aiHint = h('div', { class: 'hint' });
  const drawAi = () => {
    const usable = aiOnline !== false && !!desc.value.trim();
    clear(aiSeg);
    for (const [k, l] of [['none', t('aiNone')], ...AI_SCOPES]) {
      aiSeg.append(h('button', { type: 'button', 'aria-pressed': String((usable ? aiScope : 'none') === k), disabled: !usable && k !== 'none',
        onclick: () => { aiScope = k; setPref('fm.aiNewScope', k); drawAi(); } }, l));
    }
    aiHint.textContent = aiOnline === false ? t('aiOffline') : !desc.value.trim() ? t('aiNeedsDesc') : aiScope === 'none' ? t('aiDraftHint') : t('aiDraftWill', { scope: (AI_SCOPES.find((x) => x[0] === aiScope) || [])[1] || '' });
  };
  if (isCEnt) {
    desc.addEventListener('input', drawAi);
    api.get('/api/ai/status').then((st) => { aiOnline = !!(st.reachable && st.models.length); drawAi(); }).catch(() => { aiOnline = false; drawAi(); });
    drawAi();
  }
  const ccb = (S.meta.ccbTypes || []).includes(type);
  const body = [
    ccb ? h('p', { class: 'lead' }, h('span', { class: 'tag ccb' }, t('ccbTag')), ' ', t('ccbLead')) : null,
    name.el,
    !isPkg ? h('div', { class: 'field' }, h('label', null, 'description'), desc) : null,
    isCEnt ? h('label', { class: 'check' }, addId, t('autoIdent')) : null,
    isCEnt ? h('div', { class: 'field ai-opt' }, h('label', null, icon('spark', 's'), ' ', t('aiDraftScope')), aiSeg, aiHint) : null,
  ];
  const ok = h('button', { class: 'btn primary', onclick: submit }, t('create'));
  const dlg = modal({ title: `${t('add')}: ${cls.name}`, body, foot: [h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), ok] });
  name.inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') submit(); });
  async function submit() {
    if (!name.check()) { name.inp.classList.add('invalid'); name.inp.focus(); return; }
    const cmds = [{ op: 'create', type, parent: parentId, feature, id: '$n', attrs: isPkg ? { name: name.inp.value } : { name: name.inp.value, description: desc.value } }];
    if (isCEnt && addId.checked) {
      const ident = await identifierObservable();
      if (ident) cmds.push({ op: 'create', type: 'conceptual.Composition', parent: '$n', feature: 'composition', attrs: { rolename: 'identifier', lowerBound: 1, upperBound: 1 }, refs: { type: [ident] } });
    }
    try {
      const r = await run(`${cls.name} '${name.inp.value}' ${t('created')}`, cmds);
      dlg.close();
      select(r.mapping.$n, { force: true });
      if (isCEnt && aiOnline && aiScope !== 'none' && desc.value.trim()) openAI({ focus: r.mapping.$n, scope: aiScope, autostart: true });
    } catch { /* toast shown */ }
  }
}

// ---------- new Association (UDDL 5.3.10/5.3.11) ----------
const multOf = (v) => {
  const x = String(v).trim().replace(/\s/g, '');
  let mm = x.match(/^(\d+)\.\.(\d+|\*|-1)$/);
  if (mm) return [Number(mm[1]), mm[2] === '*' ? -1 : Number(mm[2])];
  mm = x.match(/^(\d+|\*)$/);
  if (mm) return mm[1] === '*' ? [0, -1] : [Number(mm[1]), Number(mm[1])];
  return null;
};
const camel = (s) => { const v = String(s || '').replace(/^[A-Z]/, (c) => c.toLowerCase()).replace(/[^A-Za-z0-9_]/g, ''); return /^[a-zA-Z]/.test(v) ? v : `p${v}`; };

/** Create a conceptual Association with its Participants in one step. types: Entity ids to pre-fill. */
export async function newAssociation({ types = [] } = {}) {
  let cands = [];
  try { cands = await api.get(`${P()}/candidates?${new URLSearchParams({ feature: 'type', type: 'conceptual.Participant', limit: 1000 })}`); } catch (e) { showError(e); return; }
  const name = identField('name', '', 'EngineInstallation');
  const desc = h('textarea', { class: 'textarea', rows: 2 });
  const addId = h('input', { type: 'checkbox', checked: S.settings?.autoIdentifier ?? true });
  const rows = [];
  const body = h('div', { class: 'parts' });
  const msg = h('div', { class: 'err' });
  function addRow(typeId = '') {
    const sel = h('select', { class: 'select', 'aria-label': 'type' }, h('option', { value: '' }, t('pickEntityOpt')),
      ...cands.map((c) => h('option', { value: c.id, selected: c.id === typeId }, c.metatype === 'Association' ? `${c.name}  (Association)` : c.name)));
    const rn = h('input', { class: 'input mono', placeholder: 'rolename', spellcheck: 'false', 'aria-label': 'rolename' });
    const mu = h('input', { class: 'input mono', value: '1..1', 'aria-label': 'multiplicity' });
    const smu = h('input', { class: 'input mono', value: '0..*', 'aria-label': 'source multiplicity' });
    const row = { sel, rn, mu, smu, touched: false };
    const del = h('button', { class: 'btn ghost icon sm', title: t('delete'), 'aria-label': t('delete'), onclick: () => { rows.splice(rows.indexOf(row), 1); row.el.remove(); check(); } }, icon('x', 's'));
    const autoName = () => {
      if (row.touched) return;
      const c = cands.find((x) => x.id === sel.value);
      if (!c) { rn.value = ''; return; }
      const taken = new Set(rows.filter((r) => r !== row).map((r) => r.rn.value));
      let base = camel(c.name); let v = base; let n = 2;
      while (taken.has(v) || (addId.checked && v === 'identifier')) v = `${base}${n++}`;
      rn.value = v;
    };
    sel.addEventListener('change', () => { autoName(); check(); });
    rn.addEventListener('input', () => { row.touched = true; check(); });
    mu.addEventListener('input', check); smu.addEventListener('input', check);
    row.el = h('div', { class: 'prow-e' }, sel, rn, mu, smu, del);
    rows.push(row); body.append(row.el);
    autoName();
  }
  function check() {
    let bad = '';
    const seen = new Set();
    for (const r of rows) {
      const v = r.rn.value;
      const rnBad = !v || !IDENT.test(v) || seen.has(v) || (addId.checked && v === 'identifier');
      r.rn.classList.toggle('invalid', !!v && rnBad);
      r.mu.classList.toggle('invalid', !multOf(r.mu.value));
      r.smu.classList.toggle('invalid', !multOf(r.smu.value));
      if (v) seen.add(v);
      if (!bad && r.sel.value && rnBad) bad = v && !IDENT.test(v) ? t('identHint') : t('rnDuplicate');
    }
    const n = rows.filter((r) => r.sel.value).length;
    if (!bad && n < 2) bad = t('needTwoParticipants');
    msg.textContent = bad;
    return !bad && rows.every((r) => !r.sel.value || (multOf(r.mu.value) && multOf(r.smu.value) && r.rn.value));
  }
  (types.length ? types : ['', '']).forEach((id) => addRow(id));
  while (rows.length < 2) addRow();
  addId.addEventListener('change', check);
  const ok = h('button', { class: 'btn primary', onclick: submit }, t('create'));
  const dlg = modal({ title: `${t('add')}: Association`, wide: true, body: [
    h('div', { class: 'grid2' }, name.el, h('div', { class: 'field' }, h('label', null, 'description'), desc)),
    h('div', { class: 'field-l req' }, 'Participants'),
    h('div', { class: 'prow-e head' }, h('span', null, 'type (Entity)'), h('span', null, 'rolename'), h('span', null, 'multiplicity'), h('span', null, 'source multiplicity'), h('span')),
    body,
    h('div', { class: 'row', style: { margin: '6px 0 10px' } }, h('button', { class: 'btn sm', onclick: () => { addRow(); check(); } }, icon('plus', 's'), 'Participant'), h('span', { class: 'spacer' }), msg),
    h('p', { class: 'hint' }, t('partHelp')),
    h('label', { class: 'check' }, addId, t('autoIdentAssoc'))],
  foot: [h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), ok] });
  check();
  async function submit() {
    if (!name.check()) { name.inp.classList.add('invalid'); name.inp.focus(); return; }
    if (!check()) return;
    const cmds = [{ op: 'create', type: 'conceptual.Association', parent: S.packages.conceptual, feature: 'element', id: '$a', attrs: { name: name.inp.value, description: desc.value } }];
    if (addId.checked) {
      const ident = await identifierObservable();
      if (ident) cmds.push({ op: 'create', type: 'conceptual.Composition', parent: '$a', feature: 'composition', attrs: { rolename: 'identifier', lowerBound: 1, upperBound: 1 }, refs: { type: [ident] } });
    }
    for (const r of rows.filter((x) => x.sel.value)) {
      const [lo, up] = multOf(r.mu.value); const [slo, sup] = multOf(r.smu.value);
      cmds.push({ op: 'create', type: 'conceptual.Participant', parent: '$a', feature: 'participant',
        attrs: { rolename: r.rn.value, lowerBound: lo, upperBound: up, sourceLowerBound: slo, sourceUpperBound: sup }, refs: { type: [r.sel.value] } });
    }
    try {
      const r = await run(`Association '${name.inp.value}' ${t('created')}`, cmds);
      dlg.close();
      S.view = 'slice'; setPref('fm.view', 'slice');
      select(r.mapping.$a, { force: true });
    } catch { /* toast shown */ }
  }
}

export async function addChild(parentId, feature, type) {
  const cls = S.classes[type];
  if (cls.isElement) return newElement(type, parentId, feature);
  const attrs = {};
  if (cls.features.some((f) => f.name === 'constraintText')) attrs.constraintText = '';
  try {
    const r = await run(`${cls.name} ${t('add')}`, [{ op: 'create', type, parent: parentId, feature, id: '$c', attrs }]);
    select(r.mapping.$c, { force: true, slice: false });
  } catch { /* shown */ }
}

export async function scaffold(action, id, { quiet = false } = {}) {
  const body = { action, entity: id };
  if (action === 'platformType') { delete body.entity; body.measurement = id; }
  try {
    const r = await api.post(`${P()}/scaffold`, body);
    S.project.history = r.history;
    await refresh();
    emit('slice');
    if (!quiet) toast(r.commandCount ? t('createdN', { n: r.commandCount }) : t('nothingToCreate'));
    for (const w of r.warnings || []) toast(m(w), { error: true });
    return r;
  } catch (e) { showError(e); return null; }
}

export async function downselectToggle(id, on) {
  let value = null;
  if (on) {
    const inp = h('input', { class: 'input', placeholder: t('downselectPh') });
    const ok = await confirmDialog('down-selection', [h('p', { class: 'lead' }, t('downselectLead')), h('div', { class: 'field' }, h('label', null, t('reason')), inp)], t('apply'));
    if (!ok) { emit('slice'); return; }
    value = inp.value.trim() || 'true';
  }
  try {
    await api.post(`${P()}/notes`, { kind: 'downselect', id, value });
    await refresh();
    emit('slice');
  } catch (e) { showError(e); }
}

export async function describeWithAI(id) {
  const box = h('div', null, h('p', { class: 'lead' }, getLang() === 'ko' ? 'Ollama로 설명을 작성하는 중…' : 'Writing with Ollama…'));
  const dlg = modal({ title: t('aiDescribe'), body: box });
  try {
    const r = await api.post(`${P()}/ai/describe`, { element: id });
    clear(box);
    const en = h('textarea', { class: 'textarea', rows: 3, value: r.description || '' });
    const ko = h('textarea', { class: 'textarea', rows: 3, value: r.description_ko || '' });
    box.append(h('div', { class: 'field' }, h('label', null, 'English'), en), h('div', { class: 'field' }, h('label', null, '한국어'), ko),
      h('div', { class: 'modal-foot', style: { padding: '0' } },
        h('button', { class: 'btn', onclick: () => apply(ko.value) }, getLang() === 'ko' ? '한국어 적용' : 'Use Korean'),
        h('button', { class: 'btn primary', onclick: () => apply(en.value) }, getLang() === 'ko' ? '영문 적용' : 'Use English')));
  } catch (e) { dlg.close(); showError(e); }
  function apply(v) { run(t('description'), [{ op: 'update', id, attrs: { description: v } }]).then(() => dlg.close()).catch(() => {}); }
}

// ---------- new Measurement ----------
export function openMeasurementWizard({ observable = null } = {}) {
  return new Promise((resolve) => {
    const st = { observable, ms: null, axes: [], overrides: {} };
    const obsBtn = h('button', { class: 'typebtn', style: { height: '30px' } });
    const msBtn = h('button', { class: 'typebtn', style: { height: '30px' } });
    const name = identField('name', '', 'Airspeed_Knots_Meas');
    const desc = h('textarea', { class: 'textarea', rows: 2 });
    const cons = h('textarea', { class: 'textarea mono', rows: 2, placeholder: '0 <= value <= 400' });
    const axesBox = h('div', { class: 'list' });
    const setBtn = (b, it) => { clear(b); if (it) b.append(lvBadge(it.type), h('span', { class: 't' }, it.name)); else { b.classList.add('empty-type'); b.append(h('span', { class: 't' }, t('select'))); } if (it) b.classList.remove('empty-type'); };
    const suggest = () => { if (st.observable && st.ms && !name.inp.value) { name.inp.value = `${st.observable.name}_${st.ms.name.replace(/_?MeasSys(tem)?$/, '').replace(/MeasurementSystem$/, '')}_Meas`.replace(/__+/g, '_'); name.check(); } };
    obsBtn.addEventListener('click', async () => { const it = await pickTypeDialog({ title: 'realizes — Observable', params: { feature: 'realizes', type: 'logical.Measurement' }, currentId: st.observable?.id }); if (it) { st.observable = it; setBtn(obsBtn, it); suggest(); } });
    msBtn.addEventListener('click', async () => { const it = await pickTypeDialog({ title: 'MeasurementSystem', params: { feature: 'measurementSystem', type: 'logical.Measurement' }, currentId: st.ms?.id }); if (it) { st.ms = it; setBtn(msBtn, it); await loadAxes(); suggest(); } });
    async function loadAxes() {
      clear(axesBox); st.overrides = {};
      if (!st.ms) return;
      const d = await api.get(`${P()}/elements/${encodeURIComponent(st.ms.id)}`).catch(showError);
      for (const ax of (d?.refs?.measurementSystemAxis || [])) {
        const b = h('button', { class: 'typebtn' }, h('span', { class: 't faint' }, 'default'));
        b.addEventListener('click', async () => {
          const it = await pickTypeDialog({ title: `${ax.name} — ValueTypeUnit`, params: { feature: 'valueTypeUnit', type: 'logical.MeasurementAxis' }, currentId: st.overrides[ax.id]?.[0] });
          if (it) { st.overrides[ax.id] = [it.id]; clear(b).append(h('span', { class: 't' }, it.name)); }
        });
        const reset = h('button', { class: 'btn ghost sm', onclick: () => { delete st.overrides[ax.id]; clear(b).append(h('span', { class: 't faint' }, 'default')); } }, t('useDefault'));
        axesBox.append(h('div', { class: 'refrow' }, h('span', { class: 'k mono' }, ax.name), h('div', { class: 'row' }, b, reset)));
      }
    }
    setBtn(obsBtn, null); setBtn(msBtn, null);
    if (observable) api.get(`${P()}/elements/${encodeURIComponent(observable)}`).then((d) => { st.observable = { id: d.id, name: d.label, type: d.type }; setBtn(obsBtn, st.observable); }).catch(() => {});
    const ok = h('button', { class: 'btn primary', onclick: submit }, t('create'));
    let created = null;
    const dlg = modal({ title: t('measWizard'), wide: true, onClose: () => resolve(created), body: [
      h('p', { class: 'lead' }, t('measWizardLead')),
      h('div', { class: 'refrow' }, h('span', { class: 'k req' }, 'realizes (Observable)'), obsBtn),
      h('div', { class: 'refrow' }, h('span', { class: 'k req' }, 'MeasurementSystem'), msBtn),
      name.el, h('div', { class: 'field' }, h('label', null, t('description')), desc),
      h('div', { class: 'field' }, h('label', null, t('axisOverride')), axesBox),
      h('div', { class: 'field' }, h('label', null, t('constraints')), cons)],
    foot: [h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), ok] });
    async function submit() {
      if (!st.observable || !st.ms || !name.check()) { toast(t('measWizardRequired'), { error: true }); return; }
      try {
        const r = await api.post(`${P()}/scaffold`, { action: 'measurement', observable: st.observable.id, measurementSystem: st.ms.id, name: name.inp.value, description: desc.value, vtuOverrides: st.overrides, constraints: cons.value.split('\n') });
        S.project.history = r.history;
        created = r.result;
        await refresh();
        toast(`Measurement '${name.inp.value}' ${t('created')}`);
        dlg.close();
      } catch (e) { showError(e); }
    }
  });
}

// ---------- participant path editor ----------
export async function openPathEditor(participantId) {
  const d = await api.get(`${P()}/elements/${encodeURIComponent(participantId)}`).catch(showError);
  if (!d) return;
  const lv = d.level;
  const start = (d.refs.type || [])[0];
  if (!start) { toast(getLang() === 'ko' ? '먼저 Participant의 type을 지정하세요.' : 'Set the participant type first.', { error: true }); return; }
  const steps = [];
  const chainBox = h('div', { class: 'chips', style: { marginBottom: '10px' } });
  const opts = h('div', { class: 'list', style: { maxHeight: '300px', overflow: 'auto' } });
  const current = () => (steps.length ? steps[steps.length - 1].next : start);
  async function render() {
    clear(chainBox).append(h('span', { class: 'chip' }, lvBadge(start.type), h('span', { class: 't' }, start.name)));
    for (const s of steps) chainBox.append(h('span', null, s.kind === 'ParticipantPathNode' ? '<-' : '.'), h('span', { class: 'chip' }, h('span', { class: 't' }, s.label)));
    if (steps.length) chainBox.append(h('button', { class: 'btn ghost sm', onclick: () => { steps.pop(); render(); } }, icon('undo', 's')));
    clear(opts);
    const cur = current();
    if (!cur) { opts.append(h('div', { class: 'faint' }, getLang() === 'ko' ? 'path 끝: 마지막 Characteristic의 type이 Entity가 아닙니다.' : 'End of path.')); return; }
    const r = await api.get(`${P()}/path-options?entity=${encodeURIComponent(cur.id)}`).catch(showError);
    if (!r) return;
    opts.append(h('div', { class: 'grp faint', style: { fontSize: '11.5px', margin: '4px 0' } }, getLang() === 'ko' ? 'CharacteristicPathNode — Characteristic 따라가기' : 'Forward (characteristics)'));
    for (const o of r.forward) opts.append(h('div', { class: 'li', onclick: () => { steps.push(o); render(); } }, h('span', { class: 'mono' }, `.${o.label}`), h('span', { class: 'faint mono' }, o.typeName || '')));
    opts.append(h('div', { class: 'grp faint', style: { fontSize: '11.5px', margin: '8px 0 4px' } }, getLang() === 'ko' ? 'ParticipantPathNode — 이 Entity를 type으로 갖는 Participant' : 'Backward (associations)'));
    for (const o of r.backward) opts.append(h('div', { class: 'li', onclick: () => { steps.push(o); render(); } }, h('span', { class: 'mono' }, `<-${o.label}`)));
  }
  const save = h('button', { class: 'btn primary', onclick: async () => {
    const cmds = [];
    const existing = (d.children.path || [])[0];
    if (existing) cmds.push({ op: 'delete', id: existing.id });
    let parent = participantId; let feat = 'path';
    steps.forEach((s, i) => {
      const id = `$p${i}`;
      const refs = s.kind === 'CharacteristicPathNode' ? { projectedCharacteristic: [s.id] } : { projectedParticipant: [s.id] };
      cmds.push({ op: 'create', type: `${lv}.${s.kind}`, parent, feature: feat, id, refs });
      parent = id; feat = 'node';
    });
    try { await run('path', cmds); dlg.close(); } catch { /* shown */ }
  } }, t('save'));
  const dlg = modal({ title: `Participant path — ${d.label}`, wide: true, body: [
    h('p', { class: 'lead' }, getLang() === 'ko' ? 'Participant가 Entity 전체가 아니라 그 안의 특정 Characteristic을 가리킬 때 path를 씁니다 (Vol.3 §3.1.5.3.5). 모델의 기존 participant path를 따르도록(honor) 구성하세요.' : 'A path narrows the participant to a specific characteristic (Vol3 §3.1.5.3.5).'),
    chainBox, opts],
  foot: [h('button', { class: 'btn', onclick: () => { steps.length = 0; render(); } }, getLang() === 'ko' ? 'path 비우기' : 'Clear'), h('span', { class: 'spacer' }), h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), save] });
  render();
}

// ---------- export ----------
export function openExport() {
  let mode = 'closure';
  const info = h('div', { style: { marginTop: '12px' } });
  const force = h('input', { type: 'checkbox' });
  const dl = h('button', { class: 'btn primary', onclick: doDownload }, icon('download', 's'), t('downloadFace'));
  const radios = h('div', { class: 'list', style: { gap: '6px' } });
  for (const [k, l, ds] of [['closure', 'exportClosure', 'exportClosureD'], ['full', 'exportFull', 'exportFullD'], ['user', 'exportUser', 'exportUserD']]) {
    radios.append(h('label', { class: 'li', style: { alignItems: 'flex-start', border: '1px solid var(--line)', padding: '8px 10px' } },
      h('input', { type: 'radio', name: 'mode', value: k, checked: k === mode, onchange: () => { mode = k; report(); } }),
      h('div', null, h('b', null, t(l)), h('div', { class: 'muted', style: { fontSize: '12px' } }, t(ds)))));
  }
  const dlg = modal({ title: t('exportTitle'), body: [radios, info, h('label', { class: 'check', style: { marginTop: '12px' } }, force, t('forceExport'))],
    foot: [h('button', { class: 'btn', onclick: () => window.open(`${P()}/export/report.html?mode=${mode}`, '_blank') }, icon('file', 's'), t('downloadReport')), dl] });
  async function report() {
    clear(info).append(h('div', { class: 'faint' }, '…'));
    try {
      const r = await api.get(`${P()}/export/report?mode=${mode}`);
      const c = r.counts;
      clear(info).append(h('div', { class: 'row wrap' },
        h('span', { class: `tag ${c.error ? 'err' : 'ok'}` }, `${t('errors')} ${c.error}`), h('span', { class: 'tag warn' }, `${t('warnings')} ${c.warning}`), h('span', { class: 'tag info' }, `${t('infos')} ${c.info}`),
        h('span', { class: `tag ${r.selfContained ? 'ok' : 'warn'}` }, r.selfContained ? t('selfContained') : `${t('notSelfContained')} (${r.danglingCount})`),
        h('span', { class: 'tag' }, `${(r.bytes / 1024).toFixed(1)} KB`), h('span', { class: 'tag' }, `user ${r.stats.userElements}`), h('span', { class: 'tag sdm' }, `SDM ${r.stats.sdmElements}`)),
      h('p', { class: 'muted', style: { fontSize: '12px' } }, m(r.conformanceNote)), ...(r.warning ? [h('p', { class: 'err' }, m(r.warning))] : []));
      dl.disabled = false;
      if (c.error && !force.checked) dl.title = getLang() === 'ko' ? '오류가 있습니다. 강제로 내보내려면 아래를 체크하세요.' : 'Model has errors.';
    } catch (e) { showError(e); }
  }
  async function doDownload() {
    try {
      const res = await api.raw('GET', `${P()}/export/file?mode=${mode}&force=${force.checked}`);
      const cd = res.headers.get('content-disposition') || '';
      const star = cd.match(/filename\*=UTF-8''([^;]+)/);
      const fn = star ? decodeURIComponent(star[1]) : (cd.match(/filename="([^"]+)"/) || [])[1] || `${S.project.name}.face`;
      download(fn, await res.blob());
      toast(`${fn} ✓`);
      dlg.close();
    } catch (e) { showError(e); }
  }
  report();
}

// ---------- settings ----------
export async function openSettings() {
  const s = await api.get('/api/settings').catch(showError);
  if (!s) return;
  const o = s.ollama || {};
  const url = h('input', { class: 'input mono', value: o.url || '' });
  const model = h('select', { class: 'select' }, h('option', { value: o.model || '' }, o.model || t('firstModel')));
  const temp = h('input', { class: 'input mono', value: o.temperature ?? 0.2 });
  const ctx = h('input', { class: 'input mono', value: o.num_ctx ?? 8192 });
  const tmo = h('input', { class: 'input mono', value: o.timeout ?? 180 });
  const rt = h('input', { class: 'input mono', value: o.max_retries ?? 2 });
  const log = h('input', { type: 'checkbox', checked: o.log !== false });
  const status = h('span', { class: 'faint' });
  const rules = s.rules || {};
  const rb = (k, l) => { const cb = h('input', { type: 'checkbox', checked: rules[k] !== false, 'data-k': k }); return h('label', { class: 'check', style: { display: 'flex', margin: '4px 0' } }, cb, l); };
  const rBox = h('div', null, rb('rule.singleObservable', t('ruleSingleObs')), rb('rule.entityUniqueness', t('ruleUnique')), rb('rule.identifierRequired', t('ruleIdent')), rb('rule.completeness', t('ruleComplete')));
  const autoId = h('input', { type: 'checkbox', checked: s.autoIdentifier !== false });
  const dlang = h('select', { class: 'select' }, ...['en', 'ko', 'both'].map((v) => h('option', { value: v, selected: (s['ai.descriptionLanguage'] || 'en') === v }, v)));
  const pr = h('input', { class: 'input mono', value: s['precision.real'] ?? 0.001 });
  const pi = h('input', { class: 'input mono', value: s['precision.integer'] ?? 1 });
  const theme = h('select', { class: 'select' }, ...[['light', t('light')], ['dark', t('dark')]].map(([v, l]) => h('option', { value: v, selected: (document.documentElement.dataset.theme || 'light') === v }, l)));
  const langSel = h('select', { class: 'select' }, ...[['ko', '한국어'], ['en', 'English']].map(([v, l]) => h('option', { value: v, selected: getLang() === v }, l)));
  theme.addEventListener('change', () => { document.documentElement.dataset.theme = theme.value; setPref('fm.theme', theme.value); });
  const grid = (...kids) => h('div', { style: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0 14px' } }, ...kids);
  const f = (l, el) => h('div', { class: 'field' }, h('label', null, l), el);
  async function probe() {
    status.textContent = '…';
    const st = await api.get('/api/ai/status').catch(() => null);
    if (!st) return;
    status.textContent = st.reachable ? `${t('aiOnline')} (${st.models.length})` : m(st.error);
    status.style.color = st.reachable ? 'var(--ok)' : 'var(--err)';
    if (st.reachable) {
      const cur = model.value;
      clear(model).append(h('option', { value: '' }, t('firstModel')), ...st.models.map((n) => h('option', { value: n, selected: n === cur }, n)));
    }
  }
  const dlg = modal({ title: t('settingsTitle'), wide: true, body: [
    h('h3', null, t('display')), grid(f(t('theme'), theme), f(t('language'), langSel)),
    h('h3', null, 'Ollama'), f(t('ollamaUrl'), h('div', { class: 'row' }, url, h('button', { class: 'btn', onclick: probe }, t('testConn')))), status,
    grid(f(t('model'), model), f(t('temperature'), temp), f(t('numCtx'), ctx), f(t('timeout'), tmo), f(t('retries'), rt), f(t('descLang'), dlang)),
    h('label', { class: 'check' }, log, t('aiLog')),
    h('h3', null, t('rules')), rBox,
    h('h3', null, t('defaults')), grid(f(t('precReal'), pr), f(t('precInt'), pi)), h('label', { class: 'check' }, autoId, t('autoIdent'))],
  foot: [h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), h('button', { class: 'btn primary', onclick: save }, t('save'))] });
  probe();
  async function save() {
    const rulesPatch = Object.fromEntries([...rBox.querySelectorAll('input')].map((cb) => [cb.dataset.k, cb.checked]));
    try {
      S.settings = await api.put('/api/settings', {
        ollama: { url: url.value.trim(), model: model.value, temperature: +temp.value, num_ctx: +ctx.value, timeout: +tmo.value, max_retries: +rt.value, log: log.checked },
        rules: rulesPatch, autoIdentifier: autoId.checked, 'ai.descriptionLanguage': dlang.value, 'precision.real': +pr.value, 'precision.integer': +pi.value,
      });
      dlg.close(); toast(t('saved'));
      if (langSel.value !== getLang()) { setLang(langSel.value); location.reload(); return; }
      if (S.project) refresh().catch(showError);
    } catch (e) { showError(e); }
  }
}

export function openProjectSettings() {
  const p = S.project;
  const title = h('input', { class: 'input', value: p.title });
  const kind = h('select', { class: 'select' }, h('option', { value: 'DSDM', selected: p.kind === 'DSDM' }, t('dsdm')), h('option', { value: 'USM', selected: p.kind === 'USM' }, t('usm')));
  const scope = h('select', { class: 'select' }, ...[['cdm', 'scopeCdm'], ['cdm+ldm', 'scopeCL'], ['all', 'scopeAll']].map(([v, l]) => h('option', { value: v, selected: (p.scope || 'all') === v }, t(l))));
  const ccbBox = h('div', { class: 'list' });
  const dlg = modal({ title: t('projectSettings'), body: [
    h('div', { class: 'field' }, h('label', null, t('title')), title),
    h('div', { class: 'field' }, h('label', null, t('kind')), kind),
    h('div', { class: 'field' }, h('label', null, t('scope')), scope, h('span', { class: 'hint' }, t('scopeHint'))),
    h('div', { class: 'field' }, h('label', null, `${t('sdm')}`), h('div', { class: 'mono faint' }, p.sdm || '—')),
    h('h3', null, t('ccbList')), ccbBox],
  foot: [h('span', { class: 'spacer' }),
    h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), h('button', { class: 'btn primary', onclick: save }, t('save'))] });
  api.get(`${P()}/ccb`).then((list) => {
    if (!list.length) ccbBox.append(h('div', { class: 'faint' }, t('ccbEmpty')));
    for (const e of list) ccbBox.append(h('div', { class: 'li', onclick: () => { dlg.close(); select(e.id); } }, lvBadge(e.type), h('span', { class: 'mono' }, e.name), h('span', { class: 'faint' }, e.metatype)));
    if (list.length) ccbBox.append(h('button', { class: 'btn sm', style: { marginTop: '6px', justifySelf: 'start' }, onclick: () => download(`${p.name}_CCB_candidates.json`, new Blob([JSON.stringify(list, null, 2)], { type: 'application/json' })) }, icon('download', 's'), 'JSON'));
  }).catch(showError);
  async function save() {
    try {
      S.project = { ...S.project, ...(await api.patch(`${P()}`, { title: title.value.trim() || p.title, kind: kind.value, scope: scope.value })) };
      dlg.close();
      await refresh();
      document.querySelector('.proj-title') && (document.querySelector('.proj-title').textContent = S.project.title);
    } catch (e) { showError(e); }
  }
}

// ---------- command palette ----------
export function openPalette() {
  const cmds = [
    { label: `${t('add')}: Entity`, fn: () => newElement('conceptual.Entity', S.packages.conceptual, 'element') },
    { label: `${t('add')}: Association`, fn: () => newAssociation() },
    { label: `${t('add')}: Measurement`, fn: () => openMeasurementWizard() },
    { label: t('aiDraft'), fn: () => import('./ai.js').then((x) => x.openAI()) },
    { label: t('export'), fn: openExport },
    { label: 'Realization', fn: () => { S.view = 'slice'; setPref('fm.view', 'slice'); emit('slice'); } },
    { label: 'Diagram', fn: () => { S.view = 'diagram'; setPref('fm.view', 'diagram'); emit('slice'); } },
    { label: t('problems'), fn: () => emit('focus-problems') },
    { label: t('settings'), fn: openSettings },
    { label: t('projectSettings'), fn: openProjectSettings },
    { label: 'SDM', fn: () => emit('show-sdm', '') },
  ];
  const fake = { getBoundingClientRect: () => ({ left: innerWidth / 2 - 280, right: innerWidth / 2 + 280, width: 560, top: 70, bottom: 70 }) };
  combo(fake, {
    placeholder: t('palettePh'),
    load: async (q) => {
      const ql = q.toLowerCase();
      const a = cmds.filter((c) => !ql || c.label.toLowerCase().includes(ql)).map((c) => ({ ...c, name: c.label, lv: null, tags: [] }));
      const els = ql ? Object.values(S.index).filter((n) => !n.isPackage && (n.label || '').toLowerCase().includes(ql)).slice(0, 40)
        .map((n) => ({ id: n.id, name: n.label, lv: lvLetter(n.level || lvOf(n.type)), description: n.metatype, el: true })) : [];
      return [...a, ...els];
    },
    onPick: (it) => { if (!it) return; if (it.el) select(it.id, { force: true }); else it.fn(); },
  });
}
