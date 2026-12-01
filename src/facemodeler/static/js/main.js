// App bootstrap: routing between Home and the workspace, top bar, keyboard shortcuts.
import { getPref, setPref } from './prefs.js';
import { api } from './api.js';
import { $, clear, h, icon, menu } from './dom.js';
import { getLang, t } from './i18n.js';
import { S, emit, loadMeta, on, redo, refresh, resetSubs, showError, undo } from './store.js';
import { renderHome } from './home.js';
import { mountExplorer } from './explorer.js';
import { mountInspector } from './inspector.js';
import { mountCenter } from './center.js';
import { mountProblems } from './problems.js';
import { openAI } from './ai.js';
import { openExport, openPalette, openProjectSettings, openSettings } from './dialogs.js';
import { deleteWithCascade } from './charops.js';

const app = $('#app');

export function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  setPref('fm.theme', theme);
}
applyTheme(getPref('fm.theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'));

function topbar(inProject) {
  const bar = h('header', { class: 'topbar' },
    h('button', { class: 'brand', onclick: () => go('#/'), title: t('projects') },
      h('span', { class: 'brand-mark', 'aria-hidden': 'true' }, h('i'), h('i'), h('i')), t('appName')));
  if (inProject) {
    const st = h('span', { class: 'save-state', id: 'save-state' }, t('saved'));
    const pill = h('button', { class: 'status-pill', id: 'status-pill', onclick: () => emit('focus-problems'), title: t('problems') });
    const undoB = h('button', { class: 'btn ghost icon', id: 'undo-btn', 'aria-label': t('undo'), title: `${t('undo')} (Ctrl+Z)`, onclick: () => undo().catch(showError) }, icon('undo'));
    const redoB = h('button', { class: 'btn ghost icon', id: 'redo-btn', 'aria-label': t('redo'), title: `${t('redo')} (Ctrl+Y)`, onclick: () => redo().catch(showError) }, icon('redo'));
    const projBtn = h('button', { class: 'btn ghost proj', title: t('projectSettings'), onclick: (e) => menu(e.currentTarget, [
      { label: t('projectSettings'), icon: icon('gear', 's'), fn: openProjectSettings },
      { label: t('findElement'), icon: icon('search', 's'), hint: 'Ctrl+K', fn: openPalette },
      '-',
      { label: t('allProjects'), icon: icon('home', 's'), fn: () => go('#/') }]) },
    h('span', { class: 'proj-title' }, S.project.title), h('span', { class: 'tag' }, S.project.kind), icon('down', 's'));
    bar.append(h('span', { class: 'vsep' }), projBtn, st, h('span', { class: 'spacer' }),
      undoB, redoB, h('span', { class: 'vsep' }), pill,
      h('button', { class: 'btn', onclick: () => openAI() }, icon('spark'), t('ai')),
      h('button', { class: 'btn primary', onclick: openExport }, icon('download'), t('export')));
    const upd = () => {
      const c = S.validation.counts || {};
      clear(pill);
      const e = c.error || 0; const w = c.warning || 0;
      pill.className = `status-pill ${e ? 'bad' : w ? 'warnonly' : 'ok'}`;
      pill.append(...[icon(e ? 'err' : w ? 'warn' : 'check', 's'),
        e ? h('span', null, h('span', { class: 'n' }, e), ` ${t('errors')}`) : null,
        w ? h('span', null, h('span', { class: 'n' }, w), ` ${t('warnings')}`) : null,
        !e && !w ? h('span', null, t('noViolations')) : null].filter(Boolean));
      const hs = S.project.history || {};
      undoB.disabled = !hs.canUndo; redoB.disabled = !hs.canRedo;
      undoB.title = hs.undoLabel ? `${t('undo')}: ${hs.undoLabel} (Ctrl+Z)` : t('undo');
      redoB.title = hs.redoLabel ? `${t('redo')}: ${hs.redoLabel} (Ctrl+Y)` : t('redo');
    };
    on('validation', upd); on('changed', upd);
    on('saving', (b) => { st.textContent = b ? t('saving') : t('saved'); });
    setTimeout(upd, 0);
  } else {
    bar.append(h('span', { class: 'spacer' }));
  }
  bar.append(h('button', { class: 'btn ghost icon', 'aria-label': t('settings'), title: t('settings'), onclick: openSettings }, icon('gear')));
  return bar;
}

export function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }

async function openProject(pid) {
  try {
    S.project = await api.get(`/api/projects/${pid}`);
  } catch (e) { showError(e); go('#/'); return; }
  S.selected = null; S.detail = null; S.sliceEntity = null;
  S.inspectorOpen = getPref('fm.inspector') === '1'; // closed by default: the Realization view gets the room
  clear(app);
  const work = h('main', { class: `work${S.inspectorOpen ? '' : ' insp-closed'}`, id: 'work' });
  const left = h('aside', { class: 'pane left', 'aria-label': t('model') });
  const center = h('section', { class: 'pane center' });
  const right = h('aside', { class: 'pane right', 'aria-label': t('properties') });
  const bottom = h('section', { class: 'pane bottom', 'aria-label': t('problems') });
  work.append(left, center, right, bottom);
  app.append(topbar(true), work);
  mountExplorer(left); mountCenter(center); mountInspector(right); mountProblems(bottom, work);
  on('toggle-inspector', (force) => {
    S.inspectorOpen = typeof force === 'boolean' ? force : !S.inspectorOpen;
    setPref('fm.inspector', S.inspectorOpen ? '1' : '0');
    work.classList.toggle('insp-closed', !S.inspectorOpen);
    emit('inspector');
  });
  await refresh().catch(showError);
  emit('validation');
}

async function route() {
  resetSubs(); // drop listeners from the previous screen
  document.querySelectorAll('.drawer,.backdrop,.combo,.menu').forEach((el) => el.remove());
  const mm = location.hash.match(/^#\/p\/([\w-]+)/);
  if (mm) { await openProject(mm[1]); return; }
  S.project = null;
  clear(app);
  app.append(topbar(false));
  const main = h('main', { class: 'home' });
  app.append(main);
  renderHome(main, (pid) => go(`#/p/${pid}`));
}

document.addEventListener('keydown', (e) => {
  const mod = e.ctrlKey || e.metaKey;
  const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || '');
  if (mod && e.key.toLowerCase() === 'k') { e.preventDefault(); if (S.project) openPalette(); }
  else if (S.project && mod && !typing && e.key.toLowerCase() === 'z' && !e.shiftKey) { e.preventDefault(); undo().catch(showError); }
  else if (S.project && mod && !typing && (e.key.toLowerCase() === 'y' || (e.key.toLowerCase() === 'z' && e.shiftKey))) { e.preventDefault(); redo().catch(showError); }
  else if (S.project && !typing && e.key === 'Delete' && S.selected && /\.(Composition|Participant)$/.test(S.index[S.selected]?.type || '') && !document.querySelector('.backdrop')) { e.preventDefault(); deleteWithCascade(S.selected); }
});

window.addEventListener('hashchange', route);
(async () => {
  window.__fmBooted = true; // all modules loaded: index.html's boot check stands down
  try { await loadMeta(); } catch (e) { showError(e); }
  route();
})();
void getLang;
