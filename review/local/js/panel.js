'use strict';
/* Los datos de la foto, o de las fotos elegidas: solo lo que se sabe, y una fila "Agregar". */

const paneEl = $('#pane');
const LABELS = { date: 'Fecha', people: 'Personas', place: 'Lugar', event: 'Evento', text: 'Texto del dorso', note: 'Nota', origin: 'Origen' };
const FACTS = ['date', 'people', 'place', 'event'], WRITING = ['text', 'note', 'origin'];

const field = (key, ...kids) => h('div', { cls: `field k-${key}`, role: 'group', 'aria-label': tr(LABELS[key]), title: tr(LABELS[key]) }, icon(key), h('div', {}, kids));
const valueButton = (key, text, photos) => h('button', { cls: 'value', 'data-k': key, onclick: e => EDITORS[key](e.currentTarget, photos) }, text);
const link = (text, onclick, props) => h('button', { cls: 'link', onclick, ...props }, text);

/* ---- álbum y dorso ---- */
function toggles(photos) {
  const inAlbum = photos.filter(p => p.album).length;
  const state = inAlbum === photos.length ? 'true' : inAlbum ? 'mixed' : 'false';
  const backs = photos.filter(p => p.hasBack), kept = backs.filter(p => p.keepBack).length;
  const toggle = (key, label, checked, title, onclick) => h('button', { cls: 'toggle', role: 'switch', 'aria-checked': checked, 'data-k': key, title, onclick }, h('i', {}), label);
  return [
    h('div', { cls: 'toggles' },
      toggle('album', state === 'false' ? tr('Solo archivo') : state === 'true' ? tr('En el álbum') : tr('{n} de {total} en el álbum', { n: inAlbum, total: photos.length }), state,
        tr('Siempre se archiva; acá se elige si va al álbum (X)'), () => setAlbum(photos, state !== 'true')),
      backs.length > 0 && toggle('keep-back', tr('Archivar el dorso'), kept === backs.length ? 'true' : kept ? 'mixed' : 'false',
        tr('Guardar el dorso junto a la foto'), () => change(backs, p => { p.keepBack = kept !== backs.length; }, kept !== backs.length ? tr('El dorso se archiva') : tr('El dorso no se archiva')))),
  ];
}

/* ---- propuestas y dudas ---- */
function proposalRow(kind, photos) {
  const list = proposedIn(kind, photos);
  if (!list.length) return null;
  const proposal = PROPOSALS[kind], words = proposal.words(proposal.value());
  return h('div', { cls: `proposal k-${kind}` }, h('span', {}, tr('¿{text}?', { text: capital(words) }) + (photos.length > 1 ? ' ' + plural(list.length, 'foto', 'fotos') : '')),
    link(tr('Aceptar'), () => proposal.apply(list, proposal.value())),
    link(tr('Corregir'), e => proposal.correct(e.currentTarget, list)),
    link(tr('Quitar'), () => dropProposal(kind, list)));
}
/* Las dudas de Claude van aparte de los datos. Una resuelta no se pierde: queda abajo y se puede reabrir. */
function doubtBox(p) {
  const settle = (i, state) => photo => { photo.doubts[i].state = state; };
  const row = (doubt, i) => h('li', { cls: 'doubt' + (doubt.state ? ' settled' : '') },
    h('b', { cls: 'k-doubt' }, icon('doubt'), tr('General')), h('p', {}, doubt.t),
    h('div', { cls: 'row' }, doubt.state
      ? link(tr('Volver a abrir'), () => change([p], settle(i, ''), tr('Duda abierta otra vez')), { 'data-k': 'reopen' + i })
      : [link(tr('Dar por resuelta'), () => change([p], settle(i, 'ok'), tr('Duda resuelta')), { 'data-k': 'settle' + i, title: tr('No cambia ningún dato. Se puede volver a abrir.') })]));
  const rows = p.doubts.map((doubt, i) => [doubt, row(doubt, i)]);
  const open = rows.filter(([doubt]) => !doubt.state), settled = rows.filter(([doubt]) => doubt.state);
  return h('aside', { cls: 'doubts', 'aria-label': tr('Dudas de Claude') },
    h('h3', { cls: 'k-doubt' }, icon('doubt'), tr('Dudas de Claude')),
    open.length > 0 && h('ul', {}, open.map(([, el]) => el)),
    settled.length > 0 && h('button', { cls: 'link', 'data-k': 'settled', 'aria-expanded': String(ui.settled), onclick: () => { ui.settled = !ui.settled; renderPane(); } },
      tr(ui.settled ? 'Ocultar {n}' : 'Ver {n}', { n: plural(settled.length, 'resuelta', 'resueltas') })),
    ui.settled && settled.length > 0 && h('ul', {}, settled.map(([, el]) => el)));
}

/* Las demás fotos con el mismo dato, para elegirlas juntas. */
function sameAs(p, key) {
  const read = q => key === 'date' ? (q.date.y ? dateInWords(q.date) : '') : q[key];
  const ids = PHOTOS.filter(q => read(q) === read(p)).map(q => q.id);
  return ids.length > 1 && link(tr('Elegir las {n}', { n: ids.length }), () => { if (ui.filter) ui.filter = ''; select(ids); },
    { cls: 'link same', title: tr('Elegir las {n} fotos con este mismo dato', { n: ids.length }) });
}

function addRow(keys, photos) {
  return keys.length > 0 && h('div', { cls: 'adds' }, h('span', {}, tr('Agregar')), keys.map(key =>
    h('button', { cls: `add k-${key}`, 'data-k': 'add-' + key, onclick: e => EDITORS[key](e.currentTarget, photos) }, icon(key), tr(LABELS[key]))));
}

/* ---- una foto ---- */
function renderOne(p) {
  const known = key => key === 'date' ? !!p.date.y : key === 'people' ? p.people.length > 0 : !!p[key];
  const shown = key => known(key) || isProposed(key, p);
  const content = {
    date: () => [known('date') && valueButton('date', dateInWords(p.date), [p]), known('date') && sameAs(p, 'date')],
    people: () => h('div', { cls: 'chips' }, p.people.map(id => h('span', { cls: 'chip' }, nameOf(id),
      h('button', { 'aria-label': tr('Quitar a {name}', { name: nameOf(id) }), onclick: () => removePerson([p], id) }, '×'))),
      h('button', { cls: 'chip more', 'data-k': 'people', 'aria-label': tr('Agregar una persona'), onclick: e => editPeople(e.currentTarget, [p]) }, '+')),
    place: () => [known('place') && valueButton('place', p.place, [p]), known('place') && sameAs(p, 'place'),
      known('place') && link(p.point ? tr('Punto en el mapa') : tr('Buscar en el mapa'), e => editPoint(e.currentTarget, p),
        { cls: 'link same' + (p.point ? ' known' : ''), 'data-k': 'map' })],
    event: () => [known('event') && valueButton('event', p.event, [p]), known('event') && sameAs(p, 'event')],
    text: () => known('text') && valueButton('text', p.text, [p]),
    note: () => known('note') && valueButton('note', p.note, [p]),
    origin: () => known('origin') && valueButton('origin', p.origin, [p]),
  };
  const draw = key => shown(key) && (key !== 'text' || p.hasBack) && field(key, content[key](), PROPOSALS[key] && proposalRow(key, [p]));
  const missing = [...FACTS, ...WRITING].filter(key => !shown(key) && (key !== 'text' || p.hasBack));
  const text = draw('text'), doubts = p.doubts.length > 0 && doubtBox(p), open = openDoubts(p).length;
  /* si las dudas quedaron más abajo, un aviso arriba lleva a ellas */
  const more = open > 0 && h('button', { cls: 'link k-doubt to-doubts', hidden: true, 'data-k': 'to-doubts', onclick: () => doubts.scrollIntoView({ block: 'nearest' }) },
    icon('doubt'), tr('Ver {n}', { n: plural(open, 'duda', 'dudas') }));
  if (more) new IntersectionObserver(([box]) => { more.hidden = box.intersectionRatio > .5; }, { threshold: [0, .5, 1] }).observe(doubts.querySelector('.doubt'));
  return h('div', { cls: 'data' }, h('div', { cls: 'heading' }, h('div', { cls: 'title' }, h('h2', {}, tr('Foto {n}', { n: number(p) }))), toggles([p]), more),
    /* el texto va primero: a la derecha, cerca del dorso, o arriba de todo si hay una sola columna */
    h('div', { cls: 'columns' + (text || p.doubts.length ? ' two' : '') },
      text && h('div', { cls: 'writing' }, text),
      h('div', { cls: 'facts' }, [...FACTS, 'note', 'origin'].map(draw), addRow(missing, [p])),
      doubts));
}
const isProposed = (key, p) => !!PROPOSALS[key] && proposedIn(key, [p]).length > 0;

const renderThumbs = photos => h('div', { cls: 'thumbs' }, photos.map(p =>
  h('button', { title: tr('Sacar la foto {n}', { n: number(p) }), 'aria-label': tr('Sacar la foto {n}', { n: number(p) }), onclick: () => toggle(p.id) },
    h('span', { style: `width:${Math.min(1, ratio(p, 'f')) * 100}%` }, picture(p, 't')))));

/* ---- varias fotos: se ve cada valor distinto, con cuántas lo tienen ---- */
function renderMany(photos) {
  const n = photos.length;
  /* valores distintos: [{ text, count, apply, remove }] */
  const distinct = key => {
    const found = new Map();
    for (const p of photos) {
      const values = key === 'people' ? p.people : key === 'date' ? (p.date.y ? [dateInWords(p.date)] : []) : p[key] ? [p[key]] : [];
      for (const value of values) found.set(value, { value, p, count: (found.get(value)?.count || 0) + 1 });
    }
    return [...found.values()].sort((a, b) => b.count - a.count);
  };
  const apply = (key, { value, p }) => key === 'people' ? addPerson(photos, value) : key === 'date' ? setDate(photos, p.date) : setField(photos, key, value);
  const chip = (key, item) => {
    const text = key === 'people' ? nameOf(item.value) : item.value, all = item.count === n;
    return h('span', { cls: 'chip' + (all ? '' : ' some') },
      all ? text : h('button', { cls: 'chip-text', title: tr('Está en {n} de {total}. Un clic lo pone en todas.', { n: item.count, total: n }), onclick: () => apply(key, item) }, text, h('small', {}, ' ' + tr('{n} de {total}', { n: item.count, total: n }))),
      key === 'people' && h('button', { 'aria-label': tr('Quitar a {name} de todas', { name: text }), onclick: () => removePerson(photos, item.value) }, '×'));
  };
  const KEYS_FOR_MANY = [...FACTS, 'note', 'origin'];
  const values = Object.fromEntries(KEYS_FOR_MANY.map(key => [key, distinct(key)]));
  const draw = key => {
    const items = values[key], proposal = PROPOSALS[key] && proposalRow(key, photos);
    if (!items.length && !proposal) return null;
    const single = key !== 'people' && items.length === 1 && items[0].count === n;
    return field(key, single ? valueButton(key, items[0].value, photos)
      : h('div', { cls: 'chips' }, items.map(item => chip(key, item)),
        h('button', { cls: 'chip more', 'data-k': key, 'aria-label': tr('Poner otro valor en las {n}', { n }), onclick: e => EDITORS[key](e.currentTarget, photos) }, key === 'people' ? '+' : tr('Otro para todas'))),
    proposal);
  };
  const drawn = Object.fromEntries(KEYS_FOR_MANY.map(key => [key, draw(key)]));
  return h('div', { cls: 'data many' }, h('div', { cls: 'title' }, h('h2', {}, tr('{n} fotos elegidas', { n })), h('p', { cls: 'hint' }, tr('Lo que cambies se aplica a todas.'))),
    toggles(photos), h('div', { cls: 'columns' }, h('div', {}, KEYS_FOR_MANY.map(key => drawn[key]))),
    addRow(KEYS_FOR_MANY.filter(key => !drawn[key]), photos));
}

/* ---- dibujar ---- */
/* Qué partes se ven. Va antes de dibujar la grilla: escondida no se puede medir. */
function showView() {
  workEl.classList.toggle('full', ui.full && ui.sel.length === 1);
  workEl.classList.toggle('open', ui.open && ui.sel.length > 0);
}
function renderPane() {
  const photos = selected(), key = ui.sel.join();
  const same = paneEl.dataset.for === key;
  const tops = same ? ['.data', '.inside'].map(s => paneEl.querySelector(s)?.scrollTop || 0) : [0, 0];
  const focusKey = paneEl.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  paneEl.dataset.for = key;
  showView();
  if (!photos.length) {
    paneEl.replaceChildren(h('p', { cls: 'nothing' }, tr('Elegí una foto para verla, o apretá Enter para empezar.')));
    return;
  }
  const one = photos.length === 1, big = one && ui.full;
  const picked = one ? renderStage(photos[0]) : renderThumbs(photos), bar = renderBar(photos);
  paneEl.replaceChildren(h('div', { cls: 'inside' + (one ? '' : ' many') + (big ? ' big' : '') }, big ? [bar, picked] : [picked, bar], one && innerSplitEl, one ? renderOne(photos[0]) : renderMany(photos)));
  ['.data', '.inside'].forEach((s, i) => { paneEl.querySelector(s).scrollTop = tops[i]; });
  const focused = focusKey && paneEl.querySelector(`[data-k="${focusKey}"]`);
  if (focused) focused.focus({ preventScroll: true });
  if (one) { preload(step(1)); preload(step(-1)); }
}
