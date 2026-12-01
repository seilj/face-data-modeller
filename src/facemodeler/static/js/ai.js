// AI drawer: natural-language description → CDM draft (validated by every rule, accepted item by item).
// Focus mode drafts the Characteristics of one existing Entity from its description, then optionally
// realizes it at LDM and PDM.
import { api, sse } from './api.js';
import { getPref, setPref } from './prefs.js';
import { clear, h, icon, sevIcon, toast } from './dom.js';
import { m, t } from './i18n.js';
import { IDENT, P, S, emit, refresh, select, showError } from './store.js';

let drawer = null;

export const AI_SCOPES = [['cdm', 'CDM'], ['ldm', 'CDM + LDM'], ['pdm', 'CDM + LDM + PDM']];

/** focus: existing conceptual Entity id; scope: 'cdm' | 'ldm' | 'pdm'; autostart: generate right away. */
export function openAI({ focus = null, scope = null, autostart = false } = {}) {
  if (drawer) { drawer.remove(); drawer = null; if (!focus) return; }
  let sc = scope || getPref('fm.aiScope') || 'pdm';
  const status = h('div', { class: 'ai-status' }, h('span', { class: 'faint' }, '…'));
  const modelSel = h('select', { class: 'select', style: { width: 'auto', height: '26px' } });
  const desc = h('textarea', { class: 'textarea', rows: 6, placeholder: t('aiPlaceholder') });
  if (!focus) {
    desc.value = sessionStorage.getItem('fm.aidesc') || '';
    desc.addEventListener('input', () => sessionStorage.setItem('fm.aidesc', desc.value));
  }
  const focusBox = h('div', { class: 'ai-focus hidden' });
  const scopeSeg = h('div', { class: 'seg', role: 'group', 'aria-label': 'scope' });
  const drawScope = () => { clear(scopeSeg); for (const [k, l] of AI_SCOPES) scopeSeg.append(h('button', { 'aria-pressed': String(sc === k), onclick: () => { sc = k; setPref('fm.aiScope', k); drawScope(); } }, l)); };
  drawScope();
  let focusName = '';
  if (focus) {
    focusBox.classList.remove('hidden');
    api.get(`${P()}/elements/${encodeURIComponent(focus)}`).then((d) => {
      focusName = d.label;
      clear(focusBox).append(h('div', { class: 'row' }, h('span', { class: 'lv c' }, 'C'), h('b', { class: 'mono' }, d.label), h('span', { class: 'faint' }, d.metatype)),
        h('p', { class: 'hint' }, t('aiFocusLead')));
      if (!desc.value) desc.value = d.attrs.description || '';
      if (autostart && desc.value.trim()) startWhenReady();
    }).catch(showError);
  }
  const gen = h('button', { class: 'btn primary' }, icon('spark', 's'), t('aiGenerate'));
  const stop = h('button', { class: 'btn hidden' }, t('aiStop'));
  const stages = h('div', { class: 'stages' });
  const stream = h('div', { class: 'ai-stream hidden' });
  const result = h('div');
  const body = h('div', { class: 'ai-body' },
    status, focusBox,
    h('div', { class: 'field' }, h('label', null, focus ? 'description' : t('aiWhat')), desc),
    focus ? h('div', { class: 'field' }, h('label', null, t('aiScope')), scopeSeg) : null,
    h('div', { class: 'row' }, gen, stop),
    stages, stream, result);
  drawer = h('aside', { class: 'drawer', role: 'complementary', 'aria-label': t('aiTitle') },
    h('div', { class: 'pane-head' }, icon('spark'), h('span', { class: 'pane-title' }, focus ? t('aiFocusTitle') : t('aiTitle')), h('span', { class: 'spacer' }), modelSel,
      h('button', { class: 'btn ghost icon', 'aria-label': t('close'), onclick: () => { drawer.remove(); drawer = null; } }, icon('x'))),
    body);
  document.body.append(drawer);

  let online = null; let pendingStart = false;
  function startWhenReady() { if (online === true) gen.click(); else if (online === null) pendingStart = true; }
  api.get('/api/ai/status').then((st) => {
    online = !!st.reachable;
    if (online && pendingStart) setTimeout(() => gen.click(), 0);
    clear(status);
    if (st.reachable) {
      status.append(h('span', { class: 'tag ok' }, t('aiOnline')), h('span', { class: 'mono faint' }, st.url));
      for (const n of st.models) modelSel.append(h('option', { value: n, selected: n === st.model }, n));
      if (!st.models.length) status.append(h('span', { class: 'tag warn' }, t('aiNoModels')));
    } else {
      status.append(h('span', { class: 'tag err' }, t('aiOffline')), h('span', { class: 'faint', style: { fontSize: '12px' } }, m(st.error)));
      gen.disabled = true;
    }
  }).catch(showError);

  let abort = null;
  const stageRow = (ev) => h('div', null, ev.stage === 'retry' ? sevIcon('warning') : icon('check', 's'), m(ev));
  gen.addEventListener('click', () => {
    if (!desc.value.trim()) { desc.focus(); return; }
    clear(stages); clear(result); clear(stream); stream.classList.remove('hidden');
    gen.disabled = true; stop.classList.remove('hidden');
    abort = sse(`${P()}/ai/propose`, { description: desc.value, model: modelSel.value || null, focus }, (ev) => {
      if (ev.type === 'stage') { stages.append(stageRow(ev)); if (ev.stage === 'generate') clear(stream); }
      else if (ev.type === 'token') { stream.textContent += ev.text; stream.scrollTop = stream.scrollHeight; }
      else if (ev.type === 'error') { stages.append(h('div', { class: 'err' }, sevIcon('error'), m(ev.message))); }
      else if (ev.type === 'result') { stream.classList.add('hidden'); renderProposal(result, ev.data, { focus, scope: sc, focusName }); }
    }, () => { gen.disabled = false; stop.classList.add('hidden'); });
  });
  stop.addEventListener('click', () => { abort && abort(); stop.classList.add('hidden'); gen.disabled = false; });
  setTimeout(() => desc.focus(), 50);
}

function renderProposal(root, data, { focus = null, scope = 'cdm' } = {}) {
  const prop = JSON.parse(JSON.stringify(data.proposal));
  const items = data.items;
  const ents = prop.entities || []; const assocs = prop.associations || []; const nobs = prop.newObservables || [];
  const summary = h('div', { class: 'row wrap', style: { margin: '6px 0 10px' } },
    h('span', { class: `tag ${data.errors ? 'err' : 'ok'}` }, `${t('errors')} ${data.errors}`),
    h('span', { class: 'tag warn' }, `${t('warnings')} ${data.warnings}`),
    h('span', { class: 'tag' }, `${data.model}`), h('span', { class: 'tag' }, `${t('attempts')} ${data.attempts.length}`));
  root.append(h('h3', { style: { margin: '14px 0 4px' } }, t('proposal')), summary);
  if (prop.notes) root.append(h('p', { class: 'muted', style: { fontSize: '12.5px' } }, prop.notes));
  const byKey = Object.fromEntries(items.map((it) => [it.key, it]));
  const card = (kind, i, d) => {
    const key = `${kind}${i}`; const it = byKey[key] || {};
    const acc = h('input', { type: 'checkbox', checked: d.accepted !== false && it.accepted !== false, onchange: (e) => { d.accepted = e.target.checked; } });
    const name = h('input', { class: 'input', value: it.name || d.name, readonly: !!it.extend, onchange: (e) => { d.name = e.target.value; } });
    name.addEventListener('input', () => name.classList.toggle('invalid', !IDENT.test(name.value)));
    const notes = [];
    if (it.exists && !it.extend) notes.push(h('div', { class: 'note' }, `${t('aiExists')}`));
    for (const r of it.repairs || []) notes.push(h('div', { class: 'note' }, `${t('aiRepairs')}: ${m(r)}`));
    for (const s of it.similar || []) notes.push(h('div', { class: 'note warn' }, `${t('aiSimilar')}: `, h('a', { href: '#', onclick: (e) => { e.preventDefault(); select(s.id); } }, s.name)));
    for (const p of it.problems || []) notes.push(h('div', { class: `note ${p.severity === 'error' ? 'err' : 'warn'}` }, `${p.code} ${m(p)}`));
    const rows = [];
    (it.characteristics || []).forEach((c) => {
      const src = c.index >= 0 ? (d.characteristics || [])[c.index] : null;
      const cb = h('input', { type: 'checkbox', checked: c.accepted !== false, disabled: (!src && !c.auto) || !!c.skip, onchange: (e) => { if (src) src.accepted = e.target.checked; } });
      rows.push(h('div', { class: `ch${c.skip ? ' skip' : ''}` }, cb, h('span', null, h('span', { class: 'mono' }, c.rolename), ': ',
        c.target ? h('span', { class: 'mono faint' }, c.target.name) : h('span', { class: 'tag err' }, '?'),
        c.target && c.target.kind === 'newObservable' ? h('span', { class: 'tag ccb' }, 'CCB') : null,
        c.auto ? h('span', { class: 'tag' }, 'auto') : null),
      h('span', { class: 'mono faint' }, `${c.lower}..${c.upper === -1 ? '*' : c.upper}`)));
      if (c.skip) rows.push(h('div', { class: 'note', style: { paddingLeft: '24px' } }, m(c.skip)));
      for (const p of c.problems || []) rows.push(h('div', { class: `note ${p.severity === 'error' || !p.severity ? 'err' : 'warn'}`, style: { paddingLeft: '24px' } }, m(p)));
    });
    (it.participants || []).forEach((pp) => {
      const src = (d.participants || [])[pp.index];
      const cb = h('input', { type: 'checkbox', checked: pp.accepted !== false, onchange: (e) => { if (src) src.accepted = e.target.checked; } });
      rows.push(h('div', { class: 'ch' }, cb, h('span', null, h('span', { class: 'tag' }, 'Participant'), ' ', h('span', { class: 'mono' }, pp.rolename), ' → ', h('span', { class: 'mono faint' }, pp.entity)),
        h('span', { class: 'mono faint' }, `${pp.lower}..${pp.upper === -1 ? '*' : pp.upper}`)));
      for (const p of pp.problems || []) rows.push(h('div', { class: 'note err', style: { paddingLeft: '24px' } }, m(p)));
    });
    return h('div', { class: 'prop' },
      h('div', { class: 'prop-head' }, acc, h('span', { class: 'lv c' }, 'C'), name, it.extend ? h('span', { class: 'tag ok' }, t('aiExtend')) : null, h('span', { class: 'tag' }, kind === 'e' ? 'Entity' : 'Association')),
      h('div', { class: 'prop-body' }, h('div', { class: 'muted' }, d.description_ko || d.description || ''), ...rows, ...notes));
  };
  ents.forEach((d, i) => root.append(card('e', i, d)));
  assocs.forEach((d, i) => root.append(card('a', i, d)));
  nobs.forEach((o, j) => {
    const it = byKey[`o${j}`] || {};
    const cb = h('input', { type: 'checkbox', checked: it.accepted !== false && o.accepted !== false, onchange: (e) => { o.accepted = e.target.checked; } });
    root.append(h('div', { class: 'prop' }, h('div', { class: 'prop-head' }, cb, h('span', { class: 'lv c' }, 'C'), h('b', { class: 'mono' }, it.name || o.name), h('span', { class: 'tag ccb' }, t('newObservable'))),
      h('div', { class: 'prop-body' }, h('div', { class: 'muted' }, o.description), o.reason ? h('div', { class: 'note' }, o.reason) : null, ...(it.repairs || []).map((r) => h('div', { class: 'note' }, m(r))))));
  });
  const incL = h('input', { type: 'checkbox', checked: scope === 'ldm' || scope === 'pdm' });
  const incP = h('input', { type: 'checkbox', checked: scope === 'pdm' });
  incP.addEventListener('change', () => { if (incP.checked) incL.checked = true; });
  incL.addEventListener('change', () => { if (!incL.checked) incP.checked = false; });
  const applyB = h('button', { class: 'btn primary' }, icon('check', 's'), t('aiApply'));
  applyB.addEventListener('click', async () => {
    applyB.disabled = true;
    try {
      const r = await api.post(`${P()}/ai/apply`, { proposal: prop, includeLogical: incL.checked, includePlatform: incP.checked, focus });
      S.project.history = r.history;
      await refresh();
      toast(focus ? t('aiApplied') : `${t('applied')}: ${r.created.length}`);
      for (const w of r.warnings || []) toast(m(w), { error: true });
      const first = focus || r.created[0];
      if (first) { S.view = 'slice'; setPref('fm.view', 'slice'); select(first, { force: true }); emit('slice'); }
    } catch (e) { showError(e); }
    applyB.disabled = false;
  });
  root.append(h('div', { class: 'row wrap', style: { marginTop: '10px', position: 'sticky', bottom: '0', background: 'var(--panel)', padding: '10px 0' } },
    h('label', { class: 'check' }, incL, t('aiIncludeL')), h('label', { class: 'check' }, incP, t('aiIncludeP')), h('span', { class: 'spacer' }), applyB));
}
