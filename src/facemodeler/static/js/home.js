// Home: projects, new project, import an existing .face model.
import { api } from './api.js';
import { h, icon, toast } from './dom.js';
import { t } from './i18n.js';
import { showError } from './store.js';

const sdmLabel = (n) => (n || '').replace(/(\.face)?\.(xml|face)$/, '').replace('FACE_3.1_Shared_Data_Model_', 'SDM ');

export async function renderHome(root, openProject) {
  const list = h('div', { class: 'plist-home', role: 'list' });
  const sdmSel = h('select', { class: 'select', id: 'np-sdm' });
  const sdmInfo = h('div', { class: 'hint' });
  const title = h('input', { class: 'input', id: 'np-title', placeholder: 'HelicopterAvionics', maxlength: 120 });
  const kind = h('select', { class: 'select', id: 'np-kind' }, h('option', { value: 'DSDM' }, 'DSDM — Domain Specific Data Model'), h('option', { value: 'USM' }, 'USM — UoP Supplied Model'));
  const desc = h('textarea', { class: 'textarea', id: 'np-desc', rows: 2 });
  const createBtn = h('button', { class: 'btn primary', id: 'np-create', onclick: create }, icon('plus', 's'), t('createProject'));
  const form = h('section', { class: 'card-form', 'aria-label': t('newProject') },
    h('h2', null, t('newProject')),
    h('div', { class: 'field' }, h('label', { for: 'np-title', class: 'req' }, t('projectName')), title, h('span', { class: 'hint' }, t('projectNameHint'))),
    h('div', { class: 'field' }, h('label', { for: 'np-kind' }, t('modelKind')), kind),
    h('div', { class: 'field' }, h('label', { for: 'np-sdm' }, 'SDM'), sdmSel, sdmInfo),
    h('div', { class: 'field' }, h('label', { for: 'np-desc' }, 'description'), desc),
    h('div', { class: 'row' }, createBtn, h('span', { class: 'spacer' }),
      h('label', { class: 'btn ghost' }, icon('upload', 's'), t('importFace'),
        h('input', { type: 'file', accept: '.face,.xml', class: 'sr-only', onchange: (e) => importFile(e.target.files[0]) }))));
  root.append(h('div', { class: 'home-inner' },
    h('section', { class: 'home-list' }, h('h1', null, t('projects')), list), form));
  title.addEventListener('keydown', (e) => { if (e.key === 'Enter') create(); });

  async function create() {
    if (!title.value.trim()) { title.classList.add('invalid'); title.focus(); return; }
    createBtn.disabled = true;
    try {
      const p = await api.post('/api/projects', { title: title.value.trim(), kind: kind.value, sdm: sdmSel.value || null, description: desc.value });
      openProject(p.id);
    } catch (e) { showError(e); createBtn.disabled = false; }
  }
  async function importFile(file) {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file); fd.append('title', title.value.trim()); fd.append('sdm', sdmSel.value || ''); fd.append('kind', kind.value);
    try {
      const r = await api.post('/api/projects/import', fd);
      toast(t('imported', { name: r.project.title, sdm: r.report.strippedSdmElements, raw: r.report.unsupportedCount }));
      openProject(r.project.id);
    } catch (e) { showError(e); }
  }

  try {
    const [projects, sdms] = await Promise.all([api.get('/api/projects'), api.get('/api/sdm')]);
    for (const s of sdms) sdmSel.append(h('option', { value: s.name }, sdmLabel(s.name)));
    if (sdms.length) sdmSel.value = sdms[sdms.length - 1].name;
    sdmInfo.textContent = sdms.length ? t('sdmFolderHint') : t('noSdm');
    if (!projects.length) list.append(h('div', { class: 'empty' }, t('noProjects')));
    for (const p of projects) {
      list.append(h('div', { class: 'pitem', tabindex: 0, role: 'listitem', onclick: () => openProject(p.id), onkeydown: (e) => { if (e.key === 'Enter') openProject(p.id); } },
        h('span', { class: 't' }, p.title),
        h('span', { class: 's' }, h('span', { class: 'tag' }, p.kind), h('span', { class: 'tag sdm' }, sdmLabel(p.sdm)), h('span', { class: 'when' }, (p.modified || '').replace('T', ' ').slice(0, 16))),
        h('span', { class: 'd' }, icon('chev', 's'))));
    }
  } catch (e) { showError(e); }
}
