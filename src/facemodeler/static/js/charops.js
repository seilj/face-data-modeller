// Characteristic operations used by the Realization view, inspector and navigator:
// add (per level), change type (keeping lower levels consistent), delete with cascade.
import { api } from './api.js';
import { clear, h, icon, modal, toast } from './dom.js';
import { m, t } from './i18n.js';
import { IDENT, P, S, emit, refresh, run, select, showError, undo } from './store.js';
import { isNumericType, pickTypeDialog, preview, treePicker } from './picker.js';
import { openMeasurementWizard } from './dialogs.js';

export const LV = { conceptual: 'CDM', logical: 'LDM', platform: 'PDM' };
export const lvKey = { conceptual: 'c', logical: 'l', platform: 'p' };

export const lowerCamel = (s) => {
  const parts = String(s || '').replace(/(_Meas|_MeasAxis|Measurement)$/, '').split(/[^A-Za-z0-9]+/).filter(Boolean);
  if (!parts.length) return 'value';
  const out = parts[0][0].toLowerCase() + parts[0].slice(1) + parts.slice(1).map((p) => p[0].toUpperCase() + p.slice(1)).join('');
  return /^[a-zA-Z]/.test(out) ? out : `v${out}`;
};
export const uniqueName = (base, used) => { let r = base; let n = 2; while (used.has(r)) r = `${base}${n++}`; return r; };
export const multStr = (lo, up) => `${lo}..${Number(up) === -1 ? '*' : up}`;
export function parseMult(s) {
  const v = String(s).trim().replace(/\s/g, '');
  let mm = v.match(/^(\d+)\.\.(\d+|\*|-1)$/);
  if (mm) return [Number(mm[1]), mm[2] === '*' ? -1 : Number(mm[2])];
  mm = v.match(/^(\d+|\*)$/);
  if (mm) return mm[1] === '*' ? [0, -1] : [Number(mm[1]), Number(mm[1])];
  return null;
}

/** rolename problems for inline feedback: '' when fine. */
export function rolenameIssue(value, usedOthers) {
  if (!value) return t('rnRequired');
  if (!IDENT.test(value)) return t('identHint');
  if (usedOthers.has(value)) return t('rnDuplicate');
  return '';
}

function multField(lo, up) {
  const inp = h('input', { class: 'input mono', value: multStr(lo, up), 'aria-label': 'multiplicity', style: { width: '90px' } });
  return { el: h('div', { class: 'field' }, h('label', null, 'multiplicity'), inp, h('span', { class: 'hint' }, t('multHint'))), get: () => parseMult(inp.value), inp };
}

/**
 * Add a Characteristic at one level.
 * ctx: { level, owner: {id, name, type, rolenames}, upper: [{id, rolename, type, lower, upper, kind, realized}], isAssociation, realizes }
 */
export function addCharacteristicDialog(ctx) {
  const { level, owner } = ctx;
  const used = new Set(owner.rolenames || []);
  let kind = ctx.kind || 'Composition';
  let picked = null; let auto = level === 'platform'; let rnTouched = false;
  let rz = level === 'conceptual' ? null : (ctx.upper.find((u) => u.id === ctx.realizes) || ctx.upper.find((u) => !u.realized) || ctx.upper[0] || null);

  const rn = h('input', { class: 'input mono', spellcheck: 'false', 'aria-label': 'rolename', placeholder: 'rolename' });
  const rnErr = h('div', { class: 'err' });
  const checkRn = () => { const msg = rolenameIssue(rn.value, used); rnErr.textContent = rn.value ? msg : ''; rn.classList.toggle('invalid', !!(rn.value && msg)); return !msg; };
  rn.addEventListener('input', () => { rnTouched = true; checkRn(); });
  const mult = multField(rz ? rz.lower : 1, rz ? rz.upper : 1);
  const smInp = h('input', { class: 'input mono', value: '0..*', 'aria-label': 'source multiplicity', style: { width: '90px' } });
  const smField = h('div', { class: `field${kind === 'Participant' && level === 'conceptual' ? '' : ' hidden'}` },
    h('label', null, 'source multiplicity'), smInp, h('span', { class: 'hint' }, t('sourceHint')));
  const prec = h('input', { class: 'input mono', 'aria-label': 'precision', style: { width: '120px' }, placeholder: String(S.settings?.['precision.real'] ?? 0.001) });
  const precField = h('div', { class: 'field hidden' }, h('label', null, 'precision'), prec);
  const pv = h('div', { class: 'tp-pv' }, preview(null));
  const typeHost = h('div', { class: 'tp-host' });
  const autoBox = h('div', { class: 'auto-box hidden' });
  const ok = h('button', { class: 'btn primary', onclick: submit }, t('add'));

  const setRolename = (base) => { if (!rnTouched) { rn.value = uniqueName(base, used); checkRn(); } };
  let tp = null;
  function typeParams() {
    if (level === 'conceptual') return { feature: 'type', type: `conceptual.${kind}`, parent: owner.id };
    return { feature: 'type', type: `${level}.${rz && rz.kind === 'Participant' ? 'Participant' : 'Composition'}`, realizes: rz ? rz.id : '' };
  }
  function mountTree() {
    clear(typeHost); picked = null; clear(pv).append(preview(null));
    if (level !== 'conceptual' && !rz) { typeHost.append(h('div', { class: 'tp-empty' }, t('noUpper'))); return; }
    tp = treePicker({
      params: typeParams(), preselectFirst: level === 'logical',
      onSelect: (it) => { picked = it; auto = false; syncAuto(); clear(pv).append(preview(it)); if (level === 'conceptual') setRolename(lowerCamel(it.name)); precField.classList.toggle('hidden', !isNumericType(it)); },
      onActivate: (it) => { picked = it; submit(); },
    });
    typeHost.append(tp.el);
  }
  // PDM: Vol.3 Table 4 can create the PlatformDataType automatically
  const autoRadio = h('input', { type: 'radio', name: 'ptype', checked: auto, onchange: () => { auto = true; syncAuto(); } });
  const pickRadio = h('input', { type: 'radio', name: 'ptype', checked: !auto, onchange: () => { auto = false; syncAuto(); } });
  function syncAuto() {
    autoRadio.checked = auto; pickRadio.checked = !auto;
    typeHost.classList.toggle('dim', level === 'platform' && auto);
    if (level === 'platform' && auto) { clear(pv).append(h('div', { class: 'pv' }, h('p', { class: 'pv-d' }, t('autoTypeBody')))); precField.classList.add('hidden'); }
  }

  const body = [];
  if (level === 'conceptual' && ctx.isAssociation) {
    const seg = h('div', { class: 'seg' });
    for (const k of ['Composition', 'Participant']) {
      seg.append(h('button', { 'aria-pressed': String(kind === k), onclick: () => { kind = k; [...seg.children].forEach((b) => b.setAttribute('aria-pressed', String(b.textContent === k))); smField.classList.toggle('hidden', k !== 'Participant'); mountTree(); } }, k));
    }
    body.push(h('div', { class: 'field' }, h('label', null, t('charKind')), seg));
  }
  if (level !== 'conceptual') {
    const sel = h('select', { class: 'select', 'aria-label': 'realizes' },
      ...ctx.upper.map((u) => h('option', { value: u.id, selected: rz && u.id === rz.id }, `${u.rolename} : ${u.type ? u.type.name : '?'}${u.realized ? `  (${t('alreadyRealized')})` : ''}`)));
    sel.addEventListener('change', () => {
      rz = ctx.upper.find((u) => u.id === sel.value);
      const [lo, up] = [rz.lower, rz.upper]; mult.inp.value = multStr(lo, up);
      if (!rnTouched) setRolename(rz.rolename);
      mountTree();
    });
    body.push(h('div', { class: 'field' }, h('label', { class: 'req' }, `realizes (${LV[level === 'logical' ? 'conceptual' : 'logical']} Characteristic)`), sel));
  }
  if (level === 'platform') {
    autoBox.classList.remove('hidden');
    autoBox.append(h('label', { class: 'check' }, autoRadio, t('autoType')), h('label', { class: 'check' }, pickRadio, t('pickExisting')));
    body.push(autoBox);
  }
  body.push(h('div', { class: 'tp-split' }, h('div', null, h('div', { class: 'field-l req' }, 'type'), typeHost), h('div', { class: 'add-side' },
    h('div', { class: 'field' }, h('label', { class: 'req' }, 'rolename'), rn, rnErr), mult.el, smField, precField, pv)));

  const extra = [];
  if (level === 'logical') {
    extra.push(h('button', { class: 'btn', onclick: async () => {
      if (!rz || !rz.type || rz.type.metatype !== 'Observable') { toast(t('newMeasNeedsObs'), { error: true }); return; }
      const id = await openMeasurementWizard({ observable: rz.type.id });
      if (id && tp) await tp.reload(id);
    } }, icon('plus', 's'), t('newMeasurement')));
  }
  const dlg = modal({ title: `${LV[level]} Characteristic ${t('add')} — ${owner.name}`, wide: true, body,
    foot: [...extra, h('span', { class: 'spacer' }), h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), ok] });
  dlg.box.classList.add('add-char');
  if (rz) setRolename(rz.rolename);
  mountTree(); syncAuto();
  setTimeout(() => (level === 'conceptual' ? tp?.focus() : rn.focus()), 50);
  rn.addEventListener('keydown', (e) => { if (e.key === 'Enter') submit(); });

  async function submit() {
    if (!checkRn()) { rn.focus(); rnErr.textContent = rolenameIssue(rn.value, used); return; }
    const mu = mult.get();
    if (!mu) { mult.inp.classList.add('invalid'); mult.inp.focus(); return; }
    if (level !== 'conceptual' && !rz) return;
    if (!(level === 'platform' && auto) && !picked) { toast(t('pickTypeFirst'), { error: true }); return; }
    ok.disabled = true;
    if (level === 'conceptual') {
      const feature = kind === 'Participant' ? 'participant' : 'composition';
      const attrs = { rolename: rn.value, lowerBound: mu[0], upperBound: mu[1] };
      if (kind === 'Participant') {
        const sm = parseMult(smInp.value);
        if (!sm) { smInp.classList.add('invalid'); smInp.focus(); ok.disabled = false; return; }
        [attrs.sourceLowerBound, attrs.sourceUpperBound] = sm;
      }
      try {
        await run(`Characteristic '${rn.value}' ${t('added')}`, [{ op: 'create', type: `conceptual.${kind}`, parent: owner.id, feature, attrs, refs: { type: [picked.id] } }], { quiet: true });
      } catch { ok.disabled = false; return; } // run() already reported it
    } else {
      try {
        const r = await api.post(`${P()}/scaffold`, { action: 'char', entity: owner.id, realizes: rz.id, typeId: level === 'platform' && auto ? null : picked.id, rolename: rn.value, lower: mu[0], upper: mu[1], precision: prec.value.trim() || null });
        S.project.history = r.history;
        await refresh();
        for (const w of r.warnings || []) toast(m(w), { error: true });
      } catch (e) { showError(e); ok.disabled = false; return; }
    }
    toast(`Characteristic '${rn.value}' ${t('added')}`);
    dlg.close();
    emit('slice');
  }
}

/** Change the type of a Characteristic. Lower-level realizations can follow automatically. */
export async function changeType(c, level, { realizerCount = 0 } = {}) {
  const actions = [];
  if (level === 'logical' && c.realizesType && c.realizesType.metatype === 'Observable') {
    actions.push({ label: t('newMeasurement'), fn: () => openMeasurementWizard({ observable: c.realizesType.id }) });
  }
  const it = await pickTypeDialog({ title: `${c.rolename} — type`, params: { feature: 'type', element: c.id }, currentId: c.type && c.type.id, actions });
  if (!it) return;
  let regenerate = true;
  if (realizerCount) {
    regenerate = await choice(t('retypeTitle'), [h('p', { class: 'lead' }, t('retypeBody', { n: realizerCount, type: it.name }))],
      [{ label: t('retypeOnly'), value: false }, { label: t('retypeFollow'), value: true, primary: true }]);
    if (regenerate === null) return;
  }
  try {
    const r = await api.post(`${P()}/scaffold`, { action: 'retype', char: c.id, typeId: it.id, regenerate });
    S.project.history = r.history;
    await refresh();
    for (const w of r.warnings || []) toast(m(w), { error: true });
    toast(`${c.rolename}: type → ${it.name}`);
    emit('slice');
  } catch (e) { showError(e); }
}

/** Dialog with several outcome buttons. Resolves with the chosen value, or null on cancel. */
export function choice(title, body, options) {
  return new Promise((resolve) => {
    let done = false;
    const btns = options.map((o) => h('button', { class: `btn${o.primary ? ' primary' : ''}${o.danger ? ' danger' : ''}`, onclick: () => { done = true; dlg.close(); resolve(o.value); } }, o.label));
    const dlg = modal({ title, body, foot: [h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), h('span', { class: 'spacer' }), ...btns], onClose: () => { if (!done) resolve(null); } });
    setTimeout(() => btns[btns.length - 1]?.focus(), 40);
  });
}

/** Delete an element; when lower levels realize it, ask whether to delete those too (cascade). */
export async function deleteWithCascade(id) {
  let info;
  try { info = await api.get(`${P()}/cascade/${encodeURIComponent(id)}`); } catch (e) { showError(e); return false; }
  const el = info.element;
  const name = el.owner ? `${el.owner}.${el.name}` : el.name;
  let cmds = info.only;
  if (info.realizers.length || info.referrers.length) {
    const lvGroups = {};
    for (const r of info.realizers) (lvGroups[r.level] ||= []).push(r);
    const body = [h('p', { class: 'lead' }, h('b', { class: 'mono' }, name), ` (${el.metatype})`)];
    if (info.realizers.length) {
      body.push(h('p', null, t('cascadeBody')));
      for (const lv of ['logical', 'platform']) {
        if (!lvGroups[lv]) continue;
        body.push(h('div', { class: 'casc' }, h('span', { class: `lvtag ${lvKey[lv]}` }, LV[lv]),
          h('div', { class: 'chips' }, ...lvGroups[lv].map((r) => h('span', { class: 'chip' }, h('span', { class: 't' }, r.owner ? `${r.owner}.${r.name}` : r.name), h('span', { class: 'faint' }, r.metatype))))));
      }
      body.push(h('p', { class: 'hint' }, t('cascadeKeepHint')));
    }
    if (info.referrers.length) {
      body.push(h('p', { style: { marginTop: '12px' } }, t('refsRemoved')),
        h('div', { class: 'chips' }, ...info.referrers.slice(0, 30).map((r) => h('span', { class: 'chip' }, h('span', { class: 't' }, r.name), h('span', { class: 'faint' }, r.metatype)))));
    }
    const opts = info.realizers.length
      ? [{ label: t('deleteOnly'), value: 'only' }, { label: t('deleteCascade', { n: info.realizers.length }), value: 'cascade', primary: true }]
      : [{ label: t('delete'), value: 'only', primary: true }];
    const v = await choice(t('deleteTitle'), body, opts);
    if (!v) return false;
    cmds = info[v];
  }
  try {
    await run(`${name} ${t('deleted')}`, cmds, { quiet: true });
    if (S.sliceEntity === id) S.sliceEntity = null;
    if (S.selected === id) select(null, { force: true });
    emit('slice');
    toast(`${name} ${t('deleted')}`, { action: { label: t('undo'), fn: () => undo().catch(showError) } });
    return true;
  } catch { return false; }
}

/** Small form for a new Composition or Participant created by a diagram connection.
 *  Resolves with { rolename, lower, upper, sourceLower, sourceUpper } or null. */
export function charFormDialog({ title, rolename, used = [], participant = false, lead = '' }) {
  return new Promise((resolve) => {
    let done = false;
    const usedSet = new Set(used);
    const rn = h('input', { class: 'input mono', value: uniqueName(rolename, usedSet), spellcheck: 'false', 'aria-label': 'rolename' });
    const err = h('div', { class: 'err' });
    const mult = multField(1, 1);
    const sm = h('input', { class: 'input mono', value: '0..*', 'aria-label': 'source multiplicity', style: { width: '90px' } });
    const check = () => { const m0 = rolenameIssue(rn.value, usedSet); err.textContent = m0; rn.classList.toggle('invalid', !!m0); return !m0; };
    rn.addEventListener('input', check);
    const ok = h('button', { class: 'btn primary', onclick: submit }, t('add'));
    const dlg = modal({ title, body: [
      lead ? h('p', { class: 'lead' }, lead) : null,
      h('div', { class: 'field' }, h('label', { class: 'req' }, 'rolename'), rn, err), mult.el,
      participant ? h('div', { class: 'field' }, h('label', null, 'source multiplicity'), sm, h('span', { class: 'hint' }, t('sourceHint'))) : null],
    foot: [h('button', { class: 'btn', onclick: () => dlg.close() }, t('cancel')), ok], onClose: () => { if (!done) resolve(null); } });
    rn.addEventListener('keydown', (e) => { if (e.key === 'Enter') submit(); });
    setTimeout(() => { rn.focus(); rn.select(); }, 40);
    function submit() {
      if (!check()) return;
      const m1 = mult.get(); const m2 = parseMult(sm.value);
      if (!m1) { mult.inp.classList.add('invalid'); return; }
      if (participant && !m2) { sm.classList.add('invalid'); return; }
      done = true; dlg.close();
      resolve({ rolename: rn.value, lower: m1[0], upper: m1[1], sourceLower: participant ? m2[0] : undefined, sourceUpper: participant ? m2[1] : undefined });
    }
  });
}
