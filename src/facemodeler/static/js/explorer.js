// Left pane: the Entities being modeled (with their CDM/LDM/PDM realization state), the package
// tree for everything else, and the read-only SDM library with its own package structure.
import { getPref, setPref } from './prefs.js';
import { api } from './api.js';
import { clear, debounce, h, icon, menu } from './dom.js';
import { t } from './i18n.js';
import { S, lvLetter, lvOf, on, select, showError, worstFor } from './store.js';
import { addChild, newAssociation, newElement, openMeasurementWizard } from './dialogs.js';
import { deleteWithCascade } from './charops.js';
import { openAI } from './ai.js';

const CURATED = {
  'datamodel.ConceptualDataModel': [
    ['conceptual.Entity', 'conceptual.Association'],
    ['conceptual.Observable', 'conceptual.BasisEntity', 'conceptual.Domain'],
    ['conceptual.Query', 'conceptual.CompositeQuery'],
  ],
  'datamodel.LogicalDataModel': [
    ['logical.Measurement', 'logical.MeasurementAxis', 'logical.ValueTypeUnit', 'logical.Enumerated', 'logical.MeasurementConversion'],
    ['logical.Unit', 'logical.MeasurementSystem', 'logical.MeasurementSystemAxis', 'logical.StandardMeasurementSystem', 'logical.CoordinateSystem', 'logical.CoordinateSystemAxis', 'logical.Landmark'],
    ['logical.Query', 'logical.CompositeQuery'],
  ],
  'datamodel.PlatformDataModel': [
    ['platform.Struct', 'platform.Enumeration', 'platform.String', 'platform.Boolean', 'platform.Long', 'platform.Double'],
    ['platform.Query', 'platform.CompositeQuery'],
  ],
};
const SUBPKG = { 'datamodel.ConceptualDataModel': 'cdm', 'datamodel.LogicalDataModel': 'ldm', 'datamodel.PlatformDataModel': 'pdm' };
const ENTITY = /^(conceptual|logical|platform)\.(Entity|Association)$/;
const CHAR = /\.(Composition|Participant)$/;

export function packageMenu(anchor, pkgNode) {
  const ccb = new Set(S.meta.ccbTypes || []);
  const items = [];
  (CURATED[pkgNode.type] || []).forEach((g, i) => {
    if (i) items.push('-');
    for (const k of g) {
      if (!S.classes[k]) continue;
      const l = lvLetter(lvOf(k));
      items.push({ label: S.classes[k].name, hint: ccb.has(k) ? 'CCB' : '', icon: h('span', { class: `lv ${l}` }, l.toUpperCase()),
        fn: () => (k === 'logical.Measurement' ? openMeasurementWizard() : k === 'conceptual.Association' ? newAssociation() : newElement(k, pkgNode.id, 'element')) });
    }
  });
  items.push('-', { label: `${S.classes[pkgNode.type]?.name || 'package'} (sub-package)`, icon: icon('folder', 's'), fn: () => newElement(pkgNode.type, pkgNode.id, SUBPKG[pkgNode.type]) });
  menu(anchor, items);
}

export function mountExplorer(root) {
  const expanded = new Set((() => { try { return JSON.parse(getPref(`fm.exp.${S.project.id}`) || '[]'); } catch { return []; } })());
  let pkgsOpen = getPref('fm.pkgsOpen') === '1';
  let tab = 'model'; let filter = ''; let sdmQuery = '';
  const tabs = h('div', { class: 'tabs', role: 'tablist' });
  const body = h('div', { class: 'pane-body nav' });
  const searchIn = h('input', { class: 'input', placeholder: t('findName'), 'aria-label': t('findName'), spellcheck: 'false' });
  const typeSel = h('select', { class: 'select', style: { width: '128px', flex: 'none' }, 'aria-label': 'metatype' },
    h('option', { value: '' }, 'All types'),
    ...['conceptual.Observable', 'conceptual.BasisEntity', 'logical.Measurement', 'logical.MeasurementSystem', 'logical.ValueTypeUnit', 'logical.Unit', 'logical.Enumerated', 'logical.CoordinateSystem']
      .map((k) => h('option', { value: k }, k.split('.')[1])));
  const searchBox = h('div', { class: 'search row' }, h('div', { class: 'sbox' }, icon('search', 's'), searchIn), typeSel);
  root.append(h('div', { class: 'pane-head' }, tabs), searchBox, body);
  const saveExp = () => setPref(`fm.exp.${S.project.id}`, JSON.stringify([...expanded]));

  const setTab = (tb) => {
    tab = tb;
    clear(tabs).append(
      h('button', { role: 'tab', 'aria-selected': String(tab === 'model'), onclick: () => setTab('model') }, t('model')),
      h('button', { role: 'tab', 'aria-selected': String(tab === 'sdm'), onclick: () => setTab('sdm') }, 'SDM'));
    typeSel.classList.toggle('hidden', tab !== 'sdm');
    searchIn.value = tab === 'model' ? filter : sdmQuery;
    searchIn.placeholder = tab === 'model' ? t('findName') : t('findSdm');
    render();
  };
  function render() { if (tab === 'model') renderModel(); else renderSdm(); }

  // ---------- Entities + packages ----------
  function renderModel() {
    clear(body);
    if (!S.tree) return;
    const f = filter.toLowerCase();
    const nodes = Object.values(S.index);
    const realizers = {};
    for (const n of nodes) if (n.realizes && ENTITY.test(n.type)) (realizers[n.realizes] ||= []).push(n);
    const ents = nodes.filter((n) => n.type === 'conceptual.Entity' || n.type === 'conceptual.Association')
      .filter((n) => !f || (n.label || '').toLowerCase().includes(f))
      .sort((a, b) => (a.label || '').localeCompare(b.label || ''));
    const addBtn = h('button', { class: 'btn ghost icon sm', 'aria-label': t('add'), title: t('add'), onclick: (e) => menu(e.currentTarget, [
      { label: 'Entity', icon: h('span', { class: 'lv c' }, 'C'), fn: () => newElement('conceptual.Entity', S.packages.conceptual, 'element') },
      { label: 'Association', icon: h('span', { class: 'lv c' }, 'C'), fn: () => newAssociation() },
      '-', { label: t('aiDraft'), icon: icon('spark', 's'), fn: () => openAI() }]) }, icon('plus', 's'));
    body.append(h('div', { class: 'nav-h' }, h('span', null, 'Entities'), h('span', { class: 'ct' }, ents.length), h('span', { class: 'spacer' }), addBtn));
    const list = h('div', { class: 'elist', role: 'listbox', 'aria-label': 'Entities' });
    for (const n of ents) {
      const L = (realizers[n.id] || []).find((x) => x.type.startsWith('logical.'));
      const Pn = L ? (realizers[L.id] || []).find((x) => x.type.startsWith('platform.')) : null;
      const worst = [n, L, Pn].filter(Boolean).map((x) => worstFor(x.id)).reduce((a, w) => (a === 'error' || w === 'error' ? 'error' : a || w), null);
      const active = S.sliceEntity && [n.id, L?.id, Pn?.id].includes(S.sliceEntity);
      list.append(h('div', { class: `erow${active ? ' sel' : ''}`, role: 'option', 'aria-selected': String(!!active), tabindex: 0, 'data-id': n.id,
        onclick: () => select(n.id, { force: true }), onkeydown: (e) => { if (e.key === 'Enter') select(n.id, { force: true }); },
        oncontextmenu: (e) => { e.preventDefault(); menu({ x: e.clientX, y: e.clientY }, [{ label: t('delete'), icon: icon('trash', 's'), fn: () => deleteWithCascade(n.id) }]); } },
      h('span', { class: 'nm mono' }, n.label),
      n.type.endsWith('Association') ? h('span', { class: 'mt' }, 'Association') : null,
      h('span', { class: 'spacer' }),
      worst ? h('span', { class: `dot ${worst === 'error' ? 'err' : 'warn'}`, title: worst }) : null,
      h('span', { class: 'rzs', title: `CDM ✓ · LDM ${L ? '✓' : '—'} · PDM ${Pn ? '✓' : '—'}` },
        h('i', { class: 'c on' }), h('i', { class: `l${L ? ' on' : ''}` }), h('i', { class: `p${Pn ? ' on' : ''}` }))));
    }
    if (!ents.length) list.append(h('div', { class: 'nav-empty' }, f ? t('noMatch') : t('noEntities')));
    body.append(list);

    // packages: every other user element (Observables, Measurements, platform types, Queries…)
    const ph = h('button', { class: `nav-h fold${pkgsOpen ? ' open' : ''}`, 'aria-expanded': String(pkgsOpen), onclick: () => { pkgsOpen = !pkgsOpen; setPref('fm.pkgsOpen', pkgsOpen ? '1' : '0'); renderModel(); } },
      icon('chev', 's'), h('span', null, 'Packages'), h('span', { class: 'ct' }, nodes.filter((n) => !n.isPackage && !CHAR.test(n.type) && n.parent && S.index[n.parent]?.isPackage).length));
    body.append(ph);
    if (pkgsOpen || f) {
      const tree = h('div', { class: 'tree', role: 'tree' });
      const matches = new Set();
      if (f) for (const n of nodes) if ((n.label || '').toLowerCase().includes(f)) { let p = n.id; while (p) { matches.add(p); p = S.index[p]?.parent; } }
      for (const pkg of S.tree.children || []) node(tree, pkg, 0, f, matches);
      body.append(tree);
    }
  }

  function node(parentEl, n, depth, f, matches) {
    if (f && !matches.has(n.id)) return;
    const kids = ENTITY.test(n.type) ? [] : (n.children || []).filter((c) => !CHAR.test(c.type));
    const open = f ? true : expanded.has(n.id) || (depth === 0 && !expanded.has(`!${n.id}`));
    const l = lvLetter(n.level || lvOf(n.type));
    const worst = worstFor(n.id);
    parentEl.append(h('div', {
      class: `tnode${open ? ' open' : ''}${S.selected === n.id ? ' sel' : ''}`, role: 'treeitem', tabindex: -1,
      'aria-expanded': kids.length ? String(open) : null, 'data-id': n.id, style: { paddingLeft: `${6 + depth * 14}px` },
      onclick: (e) => { if (e.target.closest('.tw') && kids.length) toggle(n, depth, open); else if (!n.isPackage) select(n.id, { force: true }); else toggle(n, depth, open); },
      oncontextmenu: (e) => { e.preventDefault(); if (n.isPackage) packageMenu({ x: e.clientX, y: e.clientY }, n); else elementMenu({ x: e.clientX, y: e.clientY }, n); },
    },
    h('span', { class: 'tw' }, kids.length ? icon('chev', 's') : null),
    n.isPackage ? h('span', { class: `pk ${l}` }, icon('folder', 's')) : h('span', { class: `lv ${l}` }, l.toUpperCase()),
    h('span', { class: `lab ${n.isPackage ? 'pkg' : 'mono'}` }, n.label || n.metatype),
    !n.isPackage ? h('span', { class: 'meta' }, n.metatype) : null,
    worst ? h('span', { class: `dot ${worst === 'error' ? 'err' : 'warn'}`, title: worst }) : null,
    n.isPackage ? h('button', { class: 'btn ghost icon sm add', 'aria-label': t('add'), title: t('add'), onclick: (e) => { e.stopPropagation(); packageMenu(e.currentTarget, n); } }, icon('plus', 's')) : null));
    if (open) for (const c of kids) node(parentEl, c, depth + 1, f, matches);
  }
  function toggle(n, depth, open) {
    if (open) { expanded.delete(n.id); if (depth === 0) expanded.add(`!${n.id}`); } else { expanded.add(n.id); expanded.delete(`!${n.id}`); }
    saveExp(); renderModel();
  }
  function elementMenu(pt, n) {
    const cls = S.classes[n.type];
    const items = [];
    for (const f of cls.features.filter((x) => x.kind === 'containment' && !['composition', 'participant'].includes(x.name))) {
      for (const st of S.classes[f.type].concreteSubtypes) items.push({ label: `${S.classes[st].name} (${f.name})`, icon: icon('plus', 's'), fn: () => addChild(n.id, f.name, st) });
    }
    if (items.length) items.push('-');
    items.push({ label: t('delete'), icon: icon('trash', 's'), fn: () => deleteWithCascade(n.id) });
    menu(pt, items);
  }

  // ---------- SDM (read-only, original package structure) ----------
  const sdmExpanded = new Set();
  const sdmKids = {};
  async function renderSdm() {
    clear(body);
    const name = S.project.sdm;
    if (!name) { body.append(h('div', { class: 'nav-empty' }, t('noSdm'))); return; }
    if (sdmQuery) {
      const res = await api.get(`/api/sdm/${encodeURIComponent(name)}/search?q=${encodeURIComponent(sdmQuery)}&types=${encodeURIComponent(typeSel.value)}&limit=80`).catch(showError);
      if (tab !== 'sdm') return;
      clear(body);
      const list = h('div', { class: 'tree' });
      for (const r of res || []) {
        const l = lvLetter(lvOf(r.type));
        list.append(h('div', { class: `tnode tall${S.selected === r.id ? ' sel' : ''}`, title: r.description, onclick: () => select(r.id, { type: r.type, slice: false }) },
          h('span', { class: `lv ${l}` }, l.toUpperCase()),
          h('span', { style: { display: 'grid', minWidth: 0 } }, h('span', { class: 'lab mono' }, r.name),
            h('span', { class: 'meta' }, r.metatype, r.deprecated ? ' · DEPRECATED' : ''))));
      }
      if (!res || !res.length) list.append(h('div', { class: 'nav-empty' }, t('noMatch')));
      body.append(list);
      return;
    }
    const tree = h('div', { class: 'tree' });
    body.append(tree);
    await sdmLevel(tree, null, 0);
  }
  async function sdmLevel(container, parentId, depth) {
    const key = parentId || '_root';
    if (!sdmKids[key]) sdmKids[key] = await api.get(`/api/sdm/${encodeURIComponent(S.project.sdm)}/children${parentId ? `?parent=${encodeURIComponent(parentId)}` : ''}`).catch(showError) || [];
    for (const n of sdmKids[key]) {
      const isPkg = n.isPackage;
      const has = isPkg || n.childCount > 0;
      const open = sdmExpanded.has(n.id);
      const l = lvLetter(n.level || lvOf(n.type));
      container.append(h('div', { class: `tnode${open ? ' open' : ''}${S.selected === n.id ? ' sel' : ''}`, style: { paddingLeft: `${6 + depth * 14}px` },
        onclick: (e) => {
          if ((e.target.closest('.tw') || isPkg) && has) { open ? sdmExpanded.delete(n.id) : sdmExpanded.add(n.id); renderSdm(); }
          if (!isPkg) select(n.id, { type: n.type, slice: false });
        } },
      h('span', { class: 'tw' }, has ? icon('chev', 's') : null),
      isPkg ? h('span', { class: `pk ${l}` }, icon('folder', 's')) : h('span', { class: `lv ${l}` }, l.toUpperCase()),
      h('span', { class: `lab ${isPkg ? 'pkg' : 'mono'}` }, n.label),
      !isPkg ? h('span', { class: 'meta' }, n.metatype) : null));
      if (open) await sdmLevel(container, n.id, depth + 1);
    }
  }

  searchIn.addEventListener('input', debounce(() => {
    if (tab === 'model') { filter = searchIn.value.trim(); renderModel(); } else { sdmQuery = searchIn.value.trim(); renderSdm(); }
  }, 140));
  typeSel.addEventListener('change', () => renderSdm());
  on('tree', () => tab === 'model' && renderModel());
  on('validation', () => tab === 'model' && renderModel());
  on('slice', () => tab === 'model' && renderModel());
  on('selection', (id) => {
    if (tab === 'model' && id && S.index[id]) {
      let p = S.index[id].parent; let changed = false;
      while (p) { if (!expanded.has(p) && S.index[p]?.parent) { expanded.add(p); changed = true; } p = S.index[p]?.parent; }
      if (changed) saveExp();
    }
    render();
  });
  on('show-sdm', (q) => { setTab('sdm'); sdmQuery = q || ''; searchIn.value = sdmQuery; renderSdm(); });
  setTab('model');
}
