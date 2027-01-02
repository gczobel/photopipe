'use strict';
/* La grilla: fichas, selección y propuestas del lote. Solo se rehacen las fichas que cambiaron. */

const gridEl = $('#grid'), batchEl = $('#batch'), bulkEl = $('#bulkbar'), workEl = $('#work');
const isSmall = () => matchMedia('(max-width:600px)').matches;

/* ---- una imagen ya derecha ---- */
function picture(p, dir) {
  const side = dir === 'b' || dir === 'c' ? 'b' : 'f';
  const degrees = side === 'b' ? p.brot : p.rot, a = ratio(p, side);
  return h('span', { cls: 'picture', style: `aspect-ratio:${a};--turn:${degrees}deg` },
    h('img', {
      src: `/img/${dir}/${p.id}.jpg`, alt: tr(side === 'b' ? 'Dorso {n}' : 'Foto {n}', { n: number(p) }),
      loading: dir === 't' ? 'lazy' : null, draggable: 'false', style: `width:${degrees % 180 ? 100 / a : 100}%`,
    }));
}

/* ---- fichas ---- */
/* Nombre de pila; un apodo con artículo y el número de un repetido, «(2)», no se cortan. */
const firstName = id => nameOf(id).replace(/^((?:El|La) \S+|\S+)(?:.*?(\(\d+\)))?.*$/, (all, name, copy) => copy ? name + ' ' + copy : name);
const shortPeople = ids => ids.slice(0, 2).map(firstName).join(', ') + (ids.length > 2 ? ' +' + (ids.length - 2) : '');

function cardLines(p) {
  const line = (kind, text, title, guess) => h('span', { cls: `line k-${kind}` + (guess ? ' guess' : ''), title }, icon(kind), h('span', {}, text));
  return [
    p.date.y ? line('date', shortDate(p.date)) : p.dateProposed && line('date', tr('¿{text}?', { text: shortDate(BATCH.date) }), null, true),
    p.place && line('place', p.place.split(',')[0], p.place),
    p.event ? line('event', p.event, p.event) : p.eventProposed && line('event', tr('¿{text}?', { text: BATCH.event }), null, true),
    p.people.length > 0 && line('people', shortPeople(p.people), p.people.map(nameOf).join(', ')),
  ];
}
function makeCard(p) {
  const out = !p.album;
  const label = [tr('Foto {n}', { n: number(p) }), dateInWords(p.date), out && tr('solo archivo'), p.reviewed && tr('revisada')].filter(Boolean).join(', ');
  return h('div', { cls: 'card' + (out ? ' out' : ''), role: 'option', tabindex: -1, 'data-id': p.id, 'data-k': 'card' + p.id, 'aria-label': label },
    h('button', { cls: 'pick', tabindex: -1, 'aria-label': tr('Elegir la foto {n}', { n: number(p) }) }, icon('check')),
    h('span', { cls: 'print' }, h('span', { cls: 'print-size', style: '--ar:' + ratio(p, 'f') }, picture(p, 't'))),
    h('span', { cls: 'caption' },
      h('span', { cls: 'top' }, h('b', {}, number(p)),
        p.reviewed && h('span', { cls: 'seen', title: tr('Revisada') }, icon('check')),
        openDoubts(p).length > 0 && h('span', { cls: 'k-doubt ask', title: plural(openDoubts(p).length, 'duda', 'dudas') }, '?'),
        !p.album && h('span', { cls: 'out-tag', title: tr('Solo archivo: no va al álbum') }, tr('Archivo'))),
      cardLines(p)));
}
const cardCache = new Map();
function cardFor(p) {
  const key = currentLanguage() + freeze(p) + p.people.map(nameOf);
  const cached = cardCache.get(p.id);
  if (cached && cached.key === key) return cached.el;
  const el = makeCard(p);
  cardCache.set(p.id, { key, el });
  return el;
}
const cardOf = id => id && gridEl.querySelector(`.card[data-id="${id}"]`);

/* El nombre de un evento elige todas sus fotos. */
function eventTitle({ event, photos }) {
  const dates = [...new Set(photos.map(p => shortDate(p.date)).filter(Boolean))];
  const when = dates.length > 1 ? dates[0] + ' – ' + dates.at(-1) : dates[0];
  return h('h3', {}, h('button', { cls: 'k-event', 'data-k': 'group' + photos[0].id, title: tr('Elegir las fotos de este evento'), onclick: () => select(photos.map(p => p.id)) },
    icon('event'), h('span', {}, event), h('small', {}, [when, plural(photos.length, 'foto', 'fotos')].filter(Boolean).join(' · '))));
}

/* ---- dibujar ---- */
function renderGrid() {
  const photos = visible(), top = gridEl.scrollTop;
  const sheet = (list, label) => h('div', { cls: 'sheet', role: 'listbox', 'aria-multiselectable': 'true', 'aria-label': label }, list.map(cardFor));
  if (!photos.length) {
    gridEl.replaceChildren(h('p', { cls: 'empty' }, ui.filter === 'todo' ? tr('Revisaste todo el lote.') : tr('No queda ninguna foto con ese filtro.')));
  } else if (ui.order === 'scan') {
    gridEl.replaceChildren(sheet(photos, tr('Fotos en orden de escaneo')));
  } else {
    gridEl.replaceChildren(...byYear(photos, ui.groups).map(({ year, loose, events }) => {
      const title = year === 'sin' ? tr('Sin fecha') : year;
      return h('section', { 'data-year': year }, h('h2', {}, title), loose.length > 0 && sheet(loose, title),
        events.map(group => h('div', { cls: 'event-group' }, eventTitle(group), sheet(group.photos, group.event))));
    }));
  }
  const reachable = photos.some(p => p.id === ui.cursor) ? ui.cursor : photos[0] && photos[0].id;
  for (const el of gridEl.querySelectorAll('.card')) {
    el.setAttribute('aria-selected', String(ui.sel.includes(el.dataset.id)));
    el.tabIndex = el.dataset.id === reachable ? 0 : -1;
  }
  gridEl.classList.toggle('many', ui.sel.length > 1);
  padEnd();
  gridEl.scrollTop = top;
}
/* Lugar libre al final, el justo para que la última parada de la línea de tiempo pueda llegar arriba. */
function padEnd() {
  const last = ui.order === 'date' ? gridEl.lastElementChild : [...gridEl.querySelectorAll('.card')].at(-1);
  gridEl.style.paddingBottom = Math.max(24, gridEl.clientHeight - (last ? last.offsetHeight : 0) - 24) + 'px';
}
function isOnScreen(id) {
  const el = cardOf(id);
  if (!el) return false;
  const box = el.getBoundingClientRect(), view = gridEl.getBoundingClientRect();
  return box.top >= view.top - 1 && box.bottom <= view.bottom + 1;
}
function reveal(id) {
  const el = cardOf(id);
  if (el && !isOnScreen(id)) el.scrollIntoView({ block: el.offsetHeight > gridEl.clientHeight ? 'start' : 'center' });
}

/* Una sola línea; aceptar, corregir o quitar está a un clic. */
function renderBatch() {
  const items = Object.keys(PROPOSALS).map(kind => ({ kind, photos: proposedIn(kind, PHOTOS) })).filter(x => x.photos.length);
  batchEl.hidden = !items.length;
  batchEl.replaceChildren(h('span', {}, tr('Propuesta del lote')), ...items.map(({ kind, photos }) => {
    const proposal = PROPOSALS[kind], words = proposal.words(proposal.value());
    return h('button', { cls: `suggest k-${kind}`, 'data-k': 'batch-' + kind, onclick: e => {
      const anchor = e.currentTarget;
      openPopup(anchor, tr('¿{text}?', { text: capital(words) }), h('p', {}, tr(kind === 'date' ? 'Para {photos} sin fecha.' : 'Para {photos} sin evento.', { photos: plural(photos.length, 'foto', 'fotos') })),
        buttons(primary(tr('Aceptar'), () => { closePopup(); proposal.apply(photos, proposal.value()); }),
          plain(tr('Corregir'), () => proposal.correct(anchor, photos)),
          plain(tr('Quitar'), () => { closePopup(); dropProposal(kind, photos); }),
          plain(tr('Ver cuáles'), () => { closePopup(); select(photos.map(p => p.id)); })));
    } }, icon(kind), h('span', {}, `${words}, ${photos.length}`));
  }));
}
function renderBulk() {
  const n = ui.sel.length;
  bulkEl.hidden = !n || ui.open;
  bulkEl.replaceChildren(h('span', {}, plural(n, 'elegida', 'elegidas')),
    h('button', { onclick: () => { ui.open = true; save(); render(); } }, n === 1 ? tr('Abrir') : tr('Editar juntas')),
    h('button', { onclick: () => select([]) }, tr('Soltar')));
}

/* ---- selección ---- */
function select(ids, { open = false } = {}) {
  if (ids.length !== 1 || ids[0] !== ui.sel[0]) Object.assign(ui, { back: false, strong: false, marking: false, settled: false });
  ui.sel = ids;
  if (ids.length) { ui.cursor = ids.at(-1); ui.anchor = ids[0]; }
  if (ids.length !== 1) ui.full = false;
  ui.open = ids.length > 0 && (open || ui.open && ids.length === 1);
  ui.resume = null;
  save(); render();
}
function toggle(id) {
  ui.sel = ui.sel.includes(id) ? ui.sel.filter(x => x !== id) : [...ui.sel, id];
  Object.assign(ui, { cursor: id, anchor: id, full: false, back: false, marking: false });
  if (!ui.sel.length) ui.open = false;
  save(); render();
}
function extendTo(id) {
  const ids = visible().map(p => p.id);
  const from = Math.max(0, ids.indexOf(ui.anchor || id)), to = ids.indexOf(id);
  ui.anchor = ids[from];
  ui.sel = ids.slice(Math.min(from, to), Math.max(from, to) + 1);
  Object.assign(ui, { cursor: id, full: false, back: false, marking: false });
  save(); render();
}

/* ---- ratón y dedo ---- */
let pressTimer, longPress = false;
gridEl.addEventListener('pointerdown', e => {
  const el = e.target.closest('.card');
  longPress = false;
  if (el && e.pointerType === 'touch') pressTimer = setTimeout(() => { longPress = true; toggle(el.dataset.id); }, 450);
});
for (const type of ['pointerup', 'pointercancel', 'pointerleave']) gridEl.addEventListener(type, () => clearTimeout(pressTimer));
gridEl.addEventListener('contextmenu', e => { if (longPress) e.preventDefault(); });
gridEl.addEventListener('click', e => {
  const el = e.target.closest('.card');
  if (!el) return;
  if (longPress) { longPress = false; return; }
  const id = el.dataset.id, choosing = isSmall() && ui.sel.length > 0 && !ui.open;
  if (e.target.closest('.pick') || e.ctrlKey || e.metaKey || choosing) toggle(id);
  else if (e.shiftKey) extendTo(id);
  else select([id], { open: true });
});
gridEl.addEventListener('dblclick', e => {
  if (e.target.closest('.card') && !e.target.closest('.pick') && ui.sel.length === 1) setFull(true);
});
