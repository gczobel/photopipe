'use strict';
/* Una sola fila: orden, filtro, avance, tamaño y menú. */

const headEl = $('#head');

function setOrder(order) {
  ui.order = order;
  save(); render();
  if (ui.cursor) reveal(ui.cursor); else gridEl.scrollTop = 0;
  markTime();
}
function setGroups(on) {
  ui.groups = on;
  ui.resume = null;
  save(); render({ reveal: true });
}
function setFilter(id) {
  const had = ui.sel.length > 0, filter = filterById(id);
  ui.filter = id;
  if (filter) ui.sel = ui.sel.filter(x => filter.test(byId[x]));
  const first = visible()[0];
  if (had && !ui.sel.length && first && !isSmall()) return select([first.id]);
  if (ui.sel.length && !ui.sel.includes(ui.cursor)) ui.cursor = ui.anchor = ui.sel.at(-1);
  save(); render();
  if (ui.sel.length) reveal(ui.cursor); else gridEl.scrollTop = 0;
  markTime();
}

function openFilters(anchor) {
  openPopup(anchor, tr('Ver solo'), h('div', { cls: 'menu filters' }, [{ id: '', label: 'Todas' }, ...FILTERS].map(f => [f.divider && h('hr'),
    h('button', { cls: f.id ? `k-${f.id}` : '', 'aria-pressed': String(ui.filter === f.id), onclick: () => { closePopup(); setFilter(f.id); } },
      f.icon ? icon(f.icon) : h('i', {}), h('span', {}, tr(f.label)), h('small', {}, f.test ? PHOTOS.filter(f.test).length : PHOTOS.length))])),
    h('button', { cls: 'toggle group-switch', role: 'switch', 'aria-checked': String(ui.groups), onclick: () => { closePopup(); setGroups(!ui.groups); } },
      h('i', {}), h('span', {}, tr('Agrupar por evento')), h('small', { cls: 'hint' }, tr('En «Por fecha»'))));
}

/* ---- menú ---- */
const THEMES = [['auto', 'Automático'], ['light', 'Claro'], ['dark', 'Oscuro']];
function applyTheme() {
  if (ui.theme === 'auto') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = ui.theme;
}
function setLanguage(id) {
  ui.language = id;
  applyLanguage(); save(); render();
}
function sizeSlider() {
  return h('input', {
    type: 'range', min: 84, max: 260, step: 2, value: ui.size, cls: 'size', 'data-k': 'size', title: tr('Tamaño de las miniaturas'), 'aria-label': tr('Tamaño de las miniaturas'),
    oninput: e => { const size = +e.target.value; relayout(() => { ui.size = size; }); save(); },
  });
}
function openMenu(anchor) {
  const item = (label, fn) => h('button', { onclick: fn }, label);
  openPopup(anchor, tr('Lote {id}', { id: LOTE.batch }),
    !workEl.classList.contains('full') && h('label', { cls: 'size-row' }, tr('Miniaturas'), sizeSlider()),
    h('div', { cls: 'tabs', role: 'group', 'aria-label': tr('Tema') }, THEMES.map(([id, label]) => h('button', { 'aria-pressed': String(ui.theme === id), onclick: e => {
      ui.theme = id; applyTheme(); save();
      for (const el of e.currentTarget.parentElement.children) el.setAttribute('aria-pressed', String(el === e.currentTarget));
    } }, tr(label)))),
    h('div', { cls: 'tabs', role: 'group', 'aria-label': tr('Idioma') }, Object.entries(LANGUAGES).map(([id, { name }]) =>
      h('button', { lang: id, 'aria-pressed': String(currentLanguage() === id), onclick: () => { setLanguage(id); openMenu($('[data-k="menu"]')); } }, name))),
    h('div', { cls: 'menu' },
      item(tr('Teclas'), () => openKeys(anchor))),
    h('p', { cls: 'hint' }, tr('Los cambios se guardan solos en batch.yaml.')));
}

/* ---- dibujar ---- */
function renderHead() {
  const filter = filterById(ui.filter), count = filter ? PHOTOS.filter(filter.test).length : 0;
  const reviewed = PHOTOS.filter(p => p.reviewed).length;
  const order = (id, long, short) => h('button', { 'data-k': 'order-' + id, 'aria-pressed': String(ui.order === id), onclick: () => setOrder(id) },
    h('span', { cls: 'long' }, long), h('span', { cls: 'short' }, short));
  /* Con la foto agrandada no se ve la grilla: sus controles se van. Un filtro puesto se nombra,
     porque decide qué foto sigue. */
  const big = ui.full && ui.sel.length === 1;
  const onlyFilter = filter ? h('span', { cls: `filter on still k-${filter.id}` }, icon(filter.icon), tr(filter.label), h('span', {}, count)) : '';
  const gridTools = big ? [] : [
    h('div', { cls: 'tabs', role: 'group', 'aria-label': tr('Orden') }, order('scan', tr('Orden de escaneo'), tr('Escaneo')), order('date', tr('Por fecha'), tr('Fecha'))),
    h('div', { cls: 'filter' + (filter ? ` on k-${filter.id}` : '') },
      h('button', { 'data-k': 'filter', 'aria-haspopup': 'dialog', 'aria-label': filter ? tr('Filtro: {name}, {n}', { name: tr(filter.label), n: count }) : tr('Filtrar'), onclick: e => openFilters(e.currentTarget) },
        icon(filter ? filter.icon : 'filter'), h('span', { cls: 'label' }, filter ? tr(filter.label) : tr('Filtrar')), filter && h('span', {}, count)),
      filter && h('button', { 'data-k': 'filter-off', 'aria-label': tr('Quitar el filtro'), title: tr('Quitar el filtro'), onclick: () => setFilter('') }, icon('close'))),
    filter && count > 1 ? h('button', { cls: 'link pick-all', 'data-k': 'pick-all', onclick: () => select(visible().filter(filter.test).map(p => p.id)) }, tr('Elegir las {n}', { n: count })) : '',
  ];
  headEl.replaceChildren(
    h('h1', {}, tr('Lote {id}', { id: LOTE.batch })),
    ...(big ? [onlyFilter] : gridTools),
    h('span', { cls: 'progress', role: 'progressbar', 'aria-valuemin': 0, 'aria-valuemax': PHOTOS.length, 'aria-valuenow': reviewed, 'aria-label': tr('Fotos revisadas'), style: `--done:${reviewed / PHOTOS.length}` },
      tr('{n} de {total}', { n: reviewed, total: PHOTOS.length }), h('span', { cls: 'long' }, ' ' + tr('revisadas'))),
    saveStateEl(),
    big ? '' : sizeSlider(),
    h('button', { cls: 'icon-button', 'data-k': 'keys', 'aria-label': tr('Teclas'), title: tr('Teclas') + ' (?)', onclick: e => openKeys(e.currentTarget) }, icon('keyboard')),
    h('button', { cls: 'icon-button dots', 'data-k': 'menu', 'aria-label': tr('Menú'), title: tr('Menú'), onclick: e => openMenu(e.currentTarget) }, icon('more')));
}
