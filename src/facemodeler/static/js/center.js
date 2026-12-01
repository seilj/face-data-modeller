// Center pane: the Realization view (CDM | LDM | PDM of one Entity, side by side) and the diagram.
// Every Characteristic is edited in place: rolename, multiplicity, type, precision; each level adds
// and removes its own Characteristics; rows follow the "realizes" chain (UDDL 5.4).
import { getPref, setPref } from './prefs.js';
import { api } from './api.js';
import { clear, h, icon, menu } from './dom.js';
import { m, t } from './i18n.js';
import { IDENT, P, S, emit, on, problemsFor, refresh, run, select, showError } from './store.js';
import { downselectToggle, newAssociation, newElement, openPathEditor, scaffold } from './dialogs.js';
import { LV, addCharacteristicDialog, changeType, deleteWithCascade, lvKey, multStr, parseMult, rolenameIssue } from './charops.js';
import { renderDiagram } from './diagram.js';
import { openAI } from './ai.js';

const lvOfType = (type) => (type || '').split('.')[0];

export function mountCenter(root) {
  const head = h('div', { class: 'center-head' });
  const body = h('div', { class: 'pane-body rz-body' });
  root.append(head, body);
  let level = getPref('fm.dglevel') || 'conceptual';
  let lsel = 0; let psel = 0; let lastId = null;

  function renderHead() {
    clear(head);
    head.append(h('div', { class: 'tabs', role: 'tablist' },
      h('button', { role: 'tab', 'aria-selected': String(S.view !== 'diagram'), onclick: () => setView('slice') }, icon('table', 's'), 'Realization'),
      h('button', { role: 'tab', 'aria-selected': String(S.view === 'diagram'), onclick: () => setView('diagram') }, icon('grid', 's'), 'Diagram')));
    head.append(h('span', { class: 'spacer' }));
    if (S.view === 'diagram') {
      const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'level' });
      for (const k of ['conceptual', 'logical', 'platform']) {
        seg.append(h('button', { class: `lv-${lvKey[k]}`, 'aria-pressed': String(level === k), onclick: () => { level = k; setPref('fm.dglevel', k); render(); } }, LV[k]));
      }
      head.append(seg);
    }
    head.append(h('button', { class: `btn ghost icon${S.inspectorOpen ? ' on' : ''}`, title: t('toggleInspector'), 'aria-label': t('toggleInspector'), 'aria-pressed': String(!!S.inspectorOpen), onclick: () => emit('toggle-inspector') }, icon('sidebar')));
  }
  function setView(v) { S.view = v; setPref('fm.view', v); render(); }

  async function render() {
    renderHead();
    if (S.view === 'diagram') { clear(body); renderDiagram(body, level); return; }
    if (!S.sliceEntity) { clear(body); body.append(emptyView()); return; }
    let d;
    try { d = await api.get(`${P()}/slice/${encodeURIComponent(S.sliceEntity)}`); } catch (e) {
      if (e.status === 404) { S.sliceEntity = null; clear(body); body.append(emptyView()); return; }
      showError(e); return;
    }
    if (S.view === 'diagram') return;
    if (lastId !== d.entity.id) { lsel = 0; psel = 0; lastId = d.entity.id; }
    // keep focus and caret across re-renders (an edit commits on blur while Tab moves on)
    const act = document.activeElement;
    const keep = act && act.dataset && act.dataset.f ? { f: act.dataset.f, s: act.selectionStart, e: act.selectionEnd } : null;
    const top = body.scrollTop;
    clear(body);
    body.append(view(d));
    body.scrollTop = top;
    if (keep) {
      const el = body.querySelector(`[data-f="${CSS.escape(keep.f)}"]`);
      if (el) { el.focus(); try { el.setSelectionRange(keep.s, keep.e); } catch { /* not a text input */ } }
    }
  }

  function emptyView() {
    const ents = Object.values(S.index).filter((n) => n.type === 'conceptual.Entity' || n.type === 'conceptual.Association');
    return h('div', { class: 'rz-empty' },
      h('h2', null, ents.length ? t('pickEntity') : t('firstEntity')),
      h('p', null, t('rzEmptyBody')),
      h('div', { class: 'row' },
        h('button', { class: 'btn primary', onclick: () => newElement('conceptual.Entity', S.packages.conceptual, 'element') }, icon('plus', 's'), t('newEntity')),
        h('button', { class: 'btn', onclick: () => newAssociation() }, icon('plus', 's'), t('newAssociation')),
        h('button', { class: 'btn', onclick: () => openAI() }, icon('spark', 's'), t('aiDraft'))));
  }

  // ---------------------------------------------------------------------------------------------
  function view(d) {
    const e = d.entity;
    const L = d.logical[lsel] || d.logical[0] || null;
    const Pl = L ? (L.platform[psel] || L.platform[0] || null) : null;
    const wrap = h('div', { class: 'rz' });

    // context line: kind, specializes, basis, description
    const desc = h('textarea', { class: 'rz-desc', rows: 1, value: e.description || '', placeholder: t('descPh'), 'data-f': `de:${e.id}`, spellcheck: 'false' });
    const grow = () => { desc.style.height = 'auto'; desc.style.height = `${desc.scrollHeight}px`; };
    desc.addEventListener('input', grow);
    desc.addEventListener('change', () => run('description', [{ op: 'update', id: e.id, attrs: { description: desc.value } }], { quiet: true }).catch(() => {}));
    setTimeout(grow, 0);
    wrap.append(h('div', { class: 'rz-ctx' },
      h('div', { class: 'rz-ctx1' },
        h('span', { class: 'rz-kind' }, e.metatype),
        e.specializes ? h('button', { class: 'chip', onclick: () => select(e.specializesId) }, h('span', { class: 'faint' }, 'specializes'), h('span', { class: 't' }, e.specializes)) : null,
        ...(e.basisEntity || []).map((b) => h('span', { class: 'chip sdm' }, h('span', { class: 'faint' }, 'basisEntity'), h('span', { class: 't' }, b))),
        d.down ? h('span', { class: 'tag' }, icon('eyeoff', 's'), 'down-selected') : null,
        h('span', { class: 'spacer' }),
        h('button', { class: 'btn ghost sm', onclick: () => { select(e.id, { force: true, slice: false }); emit('toggle-inspector', true); } }, icon('sidebar', 's'), t('properties')),
        h('button', { class: 'btn ghost icon sm', title: t('more'), 'aria-label': t('more'), onclick: (ev) => menu(ev.currentTarget, [
          ...(e.type === 'conceptual.Entity' ? [{ label: t('aiDraftFromDesc'), icon: icon('spark', 's'), disabled: !(e.description || '').trim(), fn: () => openAI({ focus: e.id }) }, '-'] : []),
          { label: `${e.metatype} ${t('delete')}…`, icon: icon('trash', 's'), fn: () => deleteWithCascade(e.id) }]) }, icon('more', 's'))),
      desc));

    // ---------- table ----------
    const tbl = h('table', { class: 'rz-t' }, h('colgroup', null, h('col'), h('col'), h('col')));
    tbl.append(h('thead', null, h('tr', null, headC(d, e), headL(d, e, L), headP(d, L, Pl))));
    const tb = h('tbody');
    const cRows = d.rows;
    for (const r of cRows) {
      const c = r.conceptual;
      const lchars = L ? (L.chars[c.id] || []) : [];
      const n = Math.max(1, lchars.length);
      for (let i = 0; i < n; i++) {
        const tr = h('tr', { class: i === n - 1 ? 'grp-end' : '' });
        if (i === 0) tr.append(h('td', { class: 'c', rowspan: n }, charCell(c, 'conceptual', e, { realizers: countRealizers(c.id, L, Pl), down: r.down })));
        const lc = lchars[i];
        if (lc) {
          const last = i === n - 1;
          tr.append(h('td', { class: 'l' }, charCell(lc, 'logical', L, {
            realizesType: c.type, realizers: Pl ? (Pl.chars[lc.id] || []).length : 0,
            more: last && c.type && c.type.metatype === 'Observable' && c.kind === 'Composition'
              ? h('button', { class: 'ib more', title: t('anotherMeasTitle'), 'aria-label': t('anotherMeasTitle'), onclick: () => addAt('logical', d, L, Pl, c.id) }, icon('plus', 's')) : null,
          })));
          tr.append(h('td', { class: 'p' }, pCell(lc, d, L, Pl)));
        } else {
          tr.append(h('td', { class: 'l' }, r.down ? downCell(r.down, c.id) : L ? emptyCell('logical', () => addAt('logical', d, L, Pl, c.id), c.id) : h('span', { class: 'dash' }, '—')));
          tr.append(h('td', { class: 'p' }, h('span', { class: 'dash' }, '—')));
        }
        tb.append(tr);
      }
    }
    // LDM Characteristics that realize nothing in this Entity (e.g. kept when their CDM one was deleted)
    for (const lc of (L ? L.orphans : [])) {
      tb.append(h('tr', { class: 'grp-end orphan' },
        h('td', { class: 'c' }, h('div', { class: 'orph' }, icon('err', 's'), t('orphanUp', { lv: 'CDM' }))),
        h('td', { class: 'l' }, charCell(lc, 'logical', L, { realizers: Pl ? (Pl.chars[lc.id] || []).length : 0 })),
        h('td', { class: 'p' }, pCell(lc, d, L, Pl))));
    }
    for (const pc of (Pl ? Pl.orphans : [])) {
      tb.append(h('tr', { class: 'grp-end orphan' }, h('td', { class: 'c' }), h('td', { class: 'l' }, h('div', { class: 'orph' }, icon('err', 's'), t('orphanUp', { lv: 'LDM' }))),
        h('td', { class: 'p' }, charCell(pc, 'platform', Pl, {}))));
    }
    if (!cRows.length && !(L && L.orphans.length)) {
      tb.append(h('tr', null, h('td', { colspan: 3, class: 'rz-none' }, t('noChars'),
        h('button', { class: 'btn sm', onclick: () => addAt('conceptual', d, L, Pl) }, icon('plus', 's'), 'Characteristic'))));
    }
    tbl.append(tb);
    wrap.append(tbl);

    if (d.inherited && d.inherited.length) {
      wrap.append(h('div', { class: 'rz-inh' }, h('span', { class: 'faint' }, t('inheritedFrom', { name: e.specializes })),
        ...d.inherited.map((c) => h('button', { class: 'chip', onclick: () => select(c.id, { slice: false }) }, h('span', { class: 't' }, c.rolename), h('span', { class: 'faint' }, c.type ? c.type.name : '?')))));
    }
    return wrap;
  }

  function countRealizers(cid, L, Pl) {
    if (!L) return 0;
    const ls = L.chars[cid] || [];
    return ls.length + (Pl ? ls.reduce((a, lc) => a + (Pl.chars[lc.id] || []).length, 0) : 0);
  }

  // ---------- column heads ----------
  function entityProblems(id) {
    const ps = problemsFor(id).filter((p) => p.severity !== 'info');
    return ps.length ? h('div', { class: `rz-ep ${ps.some((p) => p.severity === 'error') ? 'err' : 'warn'}`, title: ps.map((p) => `${p.code} ${m(p.message)}`).join('\n') }, icon(ps.some((p) => p.severity === 'error') ? 'err' : 'warn', 's'), h('span', null, m(ps[0].message))) : null;
  }
  function nameInput(ent) {
    const inp = h('input', { class: 'rz-en mono', value: ent.name, 'data-f': `en:${ent.id}`, spellcheck: 'false', 'aria-label': `${LV[lvOfType(ent.type)]} Entity name` });
    inp.addEventListener('input', () => { const bad = !IDENT.test(inp.value); inp.classList.toggle('invalid', bad); inp.title = bad ? t('identHint') : ''; });
    inp.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') inp.blur(); if (ev.key === 'Escape') { inp.value = ent.name; inp.blur(); } });
    inp.addEventListener('change', () => {
      if (!IDENT.test(inp.value)) return;
      if (inp.value !== ent.name) run(`name → ${inp.value}`, [{ op: 'update', id: ent.id, attrs: { name: inp.value } }], { quiet: true }).catch(() => {});
    });
    return inp;
  }
  function count(blk, rows) {
    const n = blk ? Object.values(blk.chars).reduce((a, v) => a + v.length, 0) + blk.orphans.length : rows;
    return h('span', { class: 'rz-cnt', title: 'Characteristics' }, n);
  }
  function headC(d, e) {
    const add = h('button', { class: 'btn sm add', onclick: () => addAt('conceptual', d) }, icon('plus', 's'), 'Characteristic');
    return h('th', { class: 'rz-h c' },
      h('div', { class: 'rz-h1' }, h('span', { class: 'lvtag c' }, 'CDM'), h('span', { class: 'rz-mt' }, e.metatype), h('span', { class: 'spacer' }), count(null, d.rows.length)),
      nameInput(e), h('div', { class: 'rz-h2' }, add), entityProblems(e.id));
  }
  function headL(d, e, L) {
    if (!L) {
      return h('th', { class: 'rz-h l missing' }, h('div', { class: 'rz-h1' }, h('span', { class: 'lvtag l' }, 'LDM')),
        h('div', { class: 'rz-miss' }, t('noLogical')),
        h('div', { class: 'rz-h2' },
          h('button', { class: 'btn sm primary-l', onclick: () => scaffold('logical', e.id) }, icon('wand', 's'), t('makeLogical')),
          h('button', { class: 'btn sm', onclick: () => scaffold('chain', e.id) }, icon('layers', 's'), t('makeChain')),
          h('button', { class: 'btn ghost sm', title: t('emptyEntityTitle'), onclick: () => api.post(`${P()}/scaffold`, { action: 'logical', entity: e.id, empty: true }).then(after).catch(showError) }, t('emptyEntity'))));
    }
    const missing = d.rows.filter((r) => !r.down && !(L.chars[r.conceptual.id] || []).length).length;
    return h('th', { class: 'rz-h l' },
      h('div', { class: 'rz-h1' }, h('span', { class: 'lvtag l' }, 'LDM'), h('span', { class: 'rz-mt' }, L.metatype),
        d.logical.length > 1 ? h('select', { class: 'select xs', onchange: (ev) => { lsel = +ev.target.value; psel = 0; render(); } }, ...d.logical.map((x, i) => h('option', { value: i, selected: x.id === L.id }, x.name))) : null,
        h('span', { class: 'spacer' }), count(L)),
      nameInput(L),
      h('div', { class: 'rz-h2' }, h('button', { class: 'btn sm add', onclick: () => addAt('logical', d, L) }, icon('plus', 's'), 'Characteristic'),
        missing ? h('button', { class: 'btn ghost sm', title: t('realizeAllTitle'), onclick: () => scaffold('logical', e.id) }, icon('wand', 's'), t('realizeAll', { n: missing })) : null),
      entityProblems(L.id));
  }
  function headP(d, L, Pl) {
    if (!L) return h('th', { class: 'rz-h p missing' }, h('div', { class: 'rz-h1' }, h('span', { class: 'lvtag p' }, 'PDM')), h('div', { class: 'rz-miss' }, t('needLogicalFirst')));
    if (!Pl) {
      return h('th', { class: 'rz-h p missing' }, h('div', { class: 'rz-h1' }, h('span', { class: 'lvtag p' }, 'PDM')),
        h('div', { class: 'rz-miss' }, t('noPlatform')),
        h('div', { class: 'rz-h2' },
          h('button', { class: 'btn sm primary-p', onclick: () => scaffold('platform', L.id) }, icon('wand', 's'), t('makePlatform')),
          h('button', { class: 'btn ghost sm', title: t('emptyEntityTitle'), onclick: () => api.post(`${P()}/scaffold`, { action: 'platform', entity: L.id, empty: true }).then(after).catch(showError) }, t('emptyEntity'))));
    }
    const lAll = Object.values(L.chars).flat().concat(L.orphans);
    const missing = lAll.filter((lc) => !lc.down && !(Pl.chars[lc.id] || []).length).length;
    return h('th', { class: 'rz-h p' },
      h('div', { class: 'rz-h1' }, h('span', { class: 'lvtag p' }, 'PDM'), h('span', { class: 'rz-mt' }, Pl.metatype),
        L.platform.length > 1 ? h('select', { class: 'select xs', onchange: (ev) => { psel = +ev.target.value; render(); } }, ...L.platform.map((x, i) => h('option', { value: i, selected: x.id === Pl.id }, x.name))) : null,
        h('span', { class: 'spacer' }), count(Pl)),
      nameInput(Pl),
      h('div', { class: 'rz-h2' }, h('button', { class: 'btn sm add', onclick: () => addAt('platform', d, L, Pl) }, icon('plus', 's'), 'Characteristic'),
        missing ? h('button', { class: 'btn ghost sm', title: t('realizeAllTitle'), onclick: () => scaffold('platform', L.id) }, icon('wand', 's'), t('realizeAll', { n: missing })) : null),
      entityProblems(Pl.id));
  }
  async function after(r) { S.project.history = r.history; await refresh(); emit('slice'); }

  // ---------- cells ----------
  function pCell(lc, d, L, Pl) {
    if (!Pl) return h('span', { class: 'dash' }, '—');
    const pcs = Pl.chars[lc.id] || [];
    if (!pcs.length) return lc.down ? downCell(lc.down, lc.id) : emptyCell('platform', () => addAt('platform', d, L, Pl, lc.id), lc.id);
    return h('div', { class: 'stack' }, ...pcs.map((pc) => charCell(pc, 'platform', Pl, {})));
  }

  function emptyCell(level, onAdd, upperId) {
    return h('div', { class: 'ce' },
      h('button', { class: `ce-add ${lvKey[level]}`, onclick: onAdd }, icon('plus', 's'), 'realize'),
      h('button', { class: 'ce-ds', title: t('downselectTitle'), onclick: () => downselectToggle(upperId, true) }, icon('eyeoff', 's'), 'down-select'));
  }
  function downCell(reason, id) {
    return h('div', { class: 'ce down' }, h('span', { class: 'tag' }, icon('eyeoff', 's'), 'down-selected'),
      typeof reason === 'string' && reason !== 'true' ? h('span', { class: 'faint why' }, reason) : null,
      h('button', { class: 'ce-ds', onclick: () => downselectToggle(id, false) }, t('undoDownselect')));
  }

  function charCell(c, level, owner, opts) {
    const probs = problemsFor(c.id).filter((p) => p.severity !== 'info');
    const sev = probs.some((p) => p.severity === 'error') ? 'err' : probs.length ? 'warn' : '';
    const others = new Set((owner.rolenames || []).filter((x) => x !== c.rolename));
    // rolename
    const rn = h('input', { class: 'rn mono', value: c.rolename, placeholder: c.kind === 'Participant' ? '(path)' : 'rolename', 'data-f': `rn:${c.id}`, spellcheck: 'false', 'aria-label': 'rolename' });
    const checkRn = () => { const msg = rn.value === '' && c.kind === 'Participant' ? '' : rolenameIssue(rn.value, others); rn.classList.toggle('invalid', !!msg); rn.title = msg; return !msg; };
    rn.addEventListener('input', checkRn);
    rn.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') rn.blur(); if (ev.key === 'Escape') { rn.value = c.rolename; checkRn(); rn.blur(); } });
    rn.addEventListener('change', () => { if (checkRn() && rn.value !== c.rolename) run(`rolename → ${rn.value}`, [{ op: 'update', id: c.id, attrs: { rolename: rn.value } }], { quiet: true }).catch(() => {}); });
    // multiplicity
    const mu = h('input', { class: 'mu mono', value: multStr(c.lower, c.upper), 'data-f': `mu:${c.id}`, 'aria-label': 'multiplicity', title: 'multiplicity (lower..upper, * = -1)' });
    mu.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') mu.blur(); if (ev.key === 'Escape') { mu.value = multStr(c.lower, c.upper); mu.blur(); } });
    mu.addEventListener('change', () => {
      const v = parseMult(mu.value);
      mu.classList.toggle('invalid', !v);
      if (v && (v[0] !== c.lower || v[1] !== c.upper)) run(`${c.rolename} multiplicity`, [{ op: 'update', id: c.id, attrs: { lowerBound: v[0], upperBound: v[1] } }], { quiet: true }).catch(() => {});
    });
    // type
    const ty = h('button', { class: `ty${c.type ? '' : ' none'}`, title: c.type ? `${c.type.metatype} ${c.type.name}` : t('pickType'),
      onclick: () => changeType({ ...c, realizesType: opts.realizesType }, level, { realizerCount: opts.realizers || 0 }) },
    c.type ? h('span', { class: `lv ${lvKey[lvOfType(c.type.type)] || 'd'}` }, (lvKey[lvOfType(c.type.type)] || 'd').toUpperCase()) : icon('plus', 's'),
    h('span', { class: 'tn mono' }, c.type ? c.type.name : t('pickType')),
    c.type ? h('span', { class: 'tm' }, c.type.metatype) : null,
    c.type && c.type.sdm ? h('span', { class: 'tag sdm' }, 'SDM') : null,
    c.type && c.type.deprecated ? h('span', { class: 'tag dep' }, 'DEP') : null);
    const line2 = [ty];
    if (level === 'platform' && (c.numeric || c.precision != null)) {
      const pr = h('input', { class: 'pr mono', value: c.precision ?? '', 'data-f': `pr:${c.id}`, 'aria-label': 'precision', placeholder: '0.001' });
      pr.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') pr.blur(); });
      pr.addEventListener('change', () => run(`${c.rolename} precision`, [{ op: 'update', id: c.id, attrs: { precision: pr.value.trim() || null } }], { quiet: true }).catch(() => {}));
      line2.push(h('label', { class: 'prl' }, 'precision', pr));
    }
    if (c.kind === 'Participant') {
      const src = c.source || [0, -1];
      const smu = h('input', { class: 'pr mono sm', value: multStr(src[0], src[1]), 'data-f': `sm:${c.id}`, 'aria-label': 'source multiplicity', title: t('sourceHint') });
      smu.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') smu.blur(); if (ev.key === 'Escape') { smu.value = multStr(src[0], src[1]); smu.blur(); } });
      smu.addEventListener('change', () => {
        const v = parseMult(smu.value);
        smu.classList.toggle('invalid', !v);
        if (v && (v[0] !== src[0] || v[1] !== src[1])) run(`${c.rolename} source multiplicity`, [{ op: 'update', id: c.id, attrs: { sourceLowerBound: v[0], sourceUpperBound: v[1] } }], { quiet: true }).catch(() => {});
      });
      line2.push(h('label', { class: 'prl', title: t('sourceHint') }, 'source', smu));
      line2.push(h('button', { class: 'pth', onclick: () => openPathEditor(c.id), title: 'Participant path (Vol.3 §3.1.5.3.5)' }, `path${c.path ? ` (${c.path})` : ' +'}`));
    }
    const cell = h('div', { class: `cc ${sev}${S.selected === c.id ? ' sel' : ''}`, 'data-id': c.id,
      // clicking or tabbing into a Characteristic highlights it and shows it in the properties panel
      onclick: (ev) => { if (!ev.target.closest('input,button,select,textarea')) select(c.id, { slice: false, force: true }); },
      onfocusin: () => { if (S.selected !== c.id) select(c.id, { slice: false }); } },
    h('div', { class: 'cc1' }, c.kind === 'Participant' ? h('span', { class: 'kind', title: 'Participant', 'aria-label': 'Participant' }, icon('link', 's')) : null, rn, mu,
      h('span', { class: 'acts' }, opts.more || null,
        h('button', { class: 'ib del', title: t('delete'), 'aria-label': `${c.rolename} ${t('delete')}`, onclick: () => deleteWithCascade(c.id) }, icon('trash', 's')))),
    h('div', { class: 'cc2' }, ...line2),
    probs.length ? h('div', { class: `cc-msg ${sev}`, title: probs.map((p) => `${p.code} ${m(p.message)}`).join('\n') }, m(probs[0].message)) : null);
    return cell;
  }

  // ---------- add ----------
  function addAt(level, d, L = null, Pl = null, realizes = null) {
    const e = d.entity;
    if (level === 'conceptual') {
      const nPart = d.rows.filter((r) => r.conceptual.kind === 'Participant').length;
      addCharacteristicDialog({ level, owner: { id: e.id, name: e.name, type: e.type, rolenames: e.rolenames }, isAssociation: d.isAssociation, kind: d.isAssociation && nPart < 2 ? 'Participant' : 'Composition' });
      return;
    }
    if (level === 'logical') {
      const upper = d.rows.map((r) => ({ ...r.conceptual, realized: !!(L.chars[r.conceptual.id] || []).length }));
      addCharacteristicDialog({ level, owner: { id: L.id, name: L.name, type: L.type, rolenames: L.rolenames }, upper, realizes });
      return;
    }
    const upper = [...Object.values(L.chars).flat(), ...L.orphans].map((lc) => ({ ...lc, realized: !!(Pl.chars[lc.id] || []).length }));
    addCharacteristicDialog({ level, owner: { id: Pl.id, name: Pl.name, type: Pl.type, rolenames: Pl.rolenames }, upper, realizes });
  }

  on('slice', render);
  on('changed', () => render());
  on('selection', () => {
    if (S.view === 'diagram') { emit('diagram-select'); return; }
    body.querySelectorAll('.cc.sel').forEach((x) => x.classList.remove('sel'));
    if (S.selected) body.querySelector(`.cc[data-id="${CSS.escape(S.selected)}"]`)?.classList.add('sel');
  });
  on('inspector', renderHead);
  render();
}
