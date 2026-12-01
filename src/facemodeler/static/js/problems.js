// Bottom pane: all rule findings with severity filters and jump-to-element.
import { getPref, setPref } from './prefs.js';
import { clear, h, icon, sevIcon } from './dom.js';
import { m, t } from './i18n.js';
import { S, on, run, select } from './store.js';

export function mountProblems(root, work) {
  const shown = new Set(JSON.parse(getPref('fm.sev') || '["error","warning","info"]'));
  let open = getPref('fm.problemsOpen') === '1'; // collapsed by default: the model view shows problems inline
  let q = '';
  const counts = h('div', { class: 'counts', role: 'group', 'aria-label': 'severity' });
  const search = h('input', { class: 'input', placeholder: t('search'), style: { width: '220px', height: '26px' }, 'aria-label': t('search') });
  const toggle = h('button', { class: 'btn ghost icon sm', 'aria-label': 'toggle', onclick: () => setOpen(!open) }, icon('down', 's'));
  const head = h('div', { class: 'pane-head', style: { height: '34px' } }, h('span', { class: 'pane-title' }, t('problems')), counts, h('span', { class: 'spacer' }), search, toggle);
  const body = h('div', { class: 'pane-body plist' });
  root.append(head, body);

  function setOpen(v) {
    open = v; setPref('fm.problemsOpen', v ? '1' : '0');
    work.classList.toggle('problems-closed', !open);
    toggle.firstChild.style.transform = open ? '' : 'rotate(180deg)';
    body.classList.toggle('hidden', !open); search.classList.toggle('hidden', !open);
  }
  function render() {
    const c = S.validation.counts || {};
    clear(counts);
    for (const [sev, key] of [['error', 'errors'], ['warning', 'warnings'], ['info', 'infos']]) {
      counts.append(h('button', { class: sev, 'aria-pressed': String(shown.has(sev)), onclick: () => { shown.has(sev) ? shown.delete(sev) : shown.add(sev); setPref('fm.sev', JSON.stringify([...shown])); render(); } },
        sevIcon(sev), `${t(key)} ${c[sev] || 0}`));
    }
    clear(body);
    const order = { error: 0, warning: 1, info: 2 };
    const ql = q.toLowerCase();
    const list = S.validation.problems.filter((p) => shown.has(p.severity) && (!ql || `${p.code} ${p.elementPath} ${m(p.message)}`.toLowerCase().includes(ql)))
      .sort((a, b) => order[a.severity] - order[b.severity] || a.code.localeCompare(b.code));
    if (!list.length) { body.append(h('div', { class: 'empty', style: { padding: '14px' } }, t('noProblems'))); return; }
    for (const p of list.slice(0, 500)) {
      body.append(h('div', { class: 'prow', title: `${p.source}\n${m(p.title)}`, onclick: () => select(p.element, { force: true }) },
        sevIcon(p.severity), h('span', { class: 'code' }, p.code), h('span', { class: 'el' }, p.elementPath),
        h('span', { class: 'msg' }, m(p.message)),
        p.fix ? h('button', { class: 'btn sm', onclick: (e) => { e.stopPropagation(); run(m(p.fix.label), p.fix.commands).catch(() => {}); } }, icon('wand', 's'), t('fix')) : h('span')));
    }
  }
  search.addEventListener('input', () => { q = search.value.trim(); render(); });
  on('validation', render);
  on('focus-problems', () => { setOpen(true); search.focus(); });
  setOpen(open);
  render();
}
