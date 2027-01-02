'use strict';
/* Junta todo: dibujar, avanzar por el lote y las teclas. */

let drawn = { cursor: null, index: -1 };
function render({ reveal: force = false } = {}) {
  const active = document.activeElement, focusKey = active && active.dataset ? active.dataset.k : null;
  const wasOnScreen = isOnScreen(ui.cursor);
  showView(); renderHead(); renderBatch(); renderGrid(); renderBulk(); renderPane(); applyPane(); renderTime();

  /* si la foto actual cambió de lugar, la grilla la sigue */
  const index = visible().findIndex(p => p.id === ui.cursor);
  const moved = drawn.cursor === ui.cursor && drawn.index !== index;
  if (force || wasOnScreen || moved) { reveal(ui.cursor); markTime(); }
  drawn = { cursor: ui.cursor, index };

  const focused = focusKey && $(`[data-k="${focusKey}"]`);
  if (focused && focused !== document.activeElement) focused.focus({ preventScroll: true });
}

/* ---- moverse ---- */
function focusCard(id) {
  const el = cardOf(id);
  if (el) el.focus({ preventScroll: true });
}
function go(id) {
  if (!id) return;
  select([id], { open: ui.open });
  reveal(id); focusCard(id); markTime();
}
/* Enter: revisada, y a la que sigue. Al final vuelve a la primera que falte. */
function advance() {
  const photos = selected();
  if (!photos.length) return go(ui.cursor && visible().some(p => p.id === ui.cursor) ? ui.cursor : visible()[0]?.id);
  const ids = visible().map(p => p.id);
  const last = Math.max(...ui.sel.map(id => ids.indexOf(id)));
  const resumed = ui.resume && ui.resume.from === ui.cursor ? ui.resume.next : undefined;
  let next = resumed !== undefined ? resumed : ids[last + 1];
  change(photos, p => { p.reviewed = true; }, tr('Revisada'), null, { quiet: true });
  if (!next) next = visible().find(p => !p.reviewed)?.id;
  if (next) return go(next);
  const left = PHOTOS.filter(p => !p.reviewed).length;
  notify(left ? tr('No quedan más en esta vista. Faltan revisar {n}.', { n: left }) : tr('Revisaste todo el lote.'));
}
/* Arriba y abajo: la ficha más cercana de la fila vecina, también entre un año y otro. */
function neighbourRow(id, direction) {
  const from = cardOf(id);
  if (!from) return null;
  const a = from.getBoundingClientRect(), x = a.left + a.width / 2;
  let best = null, bestRow = Infinity, bestX = Infinity;
  for (const el of gridEl.querySelectorAll('.card')) {
    const b = el.getBoundingClientRect(), row = (b.top - a.top) * direction, dx = Math.abs(b.left + b.width / 2 - x);
    if (row > 1 && (row < bestRow - 1 || Math.abs(row - bestRow) <= 1 && dx < bestX)) { best = el.dataset.id; bestRow = row; bestX = dx; }
  }
  return best;
}

/* ---- teclas ---- */
function onArrow(e) {
  const ids = visible().map(p => p.id);
  if (!ids.length) return;
  const from = ids.includes(ui.cursor) ? ui.cursor : null;
  const targets = {
    ArrowLeft: () => step(-1, from), ArrowRight: () => step(1, from), Home: () => ids[0], End: () => ids.at(-1),
    ArrowUp: () => ui.full ? step(-1, from) : neighbourRow(from, -1), ArrowDown: () => ui.full ? step(1, from) : neighbourRow(from, 1),
  };
  const to = from ? targets[e.key]() : ids[0];
  if (!to) return;
  if (e.shiftKey) { extendTo(to); reveal(to); focusCard(to); }
  else if (e.ctrlKey || e.metaKey) { ui.cursor = to; save(); render(); reveal(to); focusCard(to); }
  else go(to);
}
const editKeys = { f: 'date', p: 'people', l: 'place', e: 'event', t: 'text', n: 'note', o: 'origin' };

addEventListener('keydown', e => {
  const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  const target = e.target, tag = target.tagName;
  if (key === 'Escape') {
    if (popup) closePopup();
    else if (ui.marking) toggleMarking();
    else if (ui.full) setFull(false);
    else if (ui.sel.length) select([]);
    return;
  }
  if (popup) return;
  const command = e.ctrlKey || e.metaKey;
  if (command && key === 'z') { e.preventDefault(); return e.shiftKey ? redo() : undo(); }
  if (command && key === 'y') { e.preventDefault(); return redo(); }
  if (command && key === 'a') { e.preventDefault(); return select(visible().map(p => p.id)); }
  if (/^Arrow|^Home$|^End$/.test(key)) {
    if (tag === 'INPUT') return;                       /* el tamaño de las miniaturas usa las flechas */
    e.preventDefault();
    return onArrow(e);
  }
  if (e.altKey || command) return;
  if (key === 'Enter' || key === ' ') {
    if (tag === 'BUTTON') return;                      /* con foco en un botón, lo aprietan */
    e.preventDefault();
    if (key === 'Enter') return advance();
    if (ui.cursor) { toggle(ui.cursor); focusCard(ui.cursor); }
    return;
  }
  if (key === '?') { e.preventDefault(); return openKeys($('[data-k="keys"]')); }

  const photos = selected(), one = photos.length === 1 ? photos[0] : null;
  if (!photos.length) return;
  const side = one && ui.back ? 'b' : 'f';
  const actions = {
    x: () => toggleAlbum(photos),
    r: () => rotate(photos, side, e.shiftKey ? -90 : 90),
    d: one && one.hasBack && flip,
    c: one && ui.back && toggleStrong,
    m: one && !ui.back && toggleMarking,
    a: one && (() => setFull(!ui.full)),
  };
  const field = editKeys[key];
  if (field === 'text' && !(one && one.hasBack)) return;
  const action = field ? () => EDITORS[field](editAnchor(field), photos) : actions[key];
  if (action) { e.preventDefault(); action(); }
});

/* Un clic en un botón no se queda con el foco: así Enter sigue avanzando por el lote. */
addEventListener('mousedown', e => { if (e.target.closest('button') && !e.target.closest('.popup')) e.preventDefault(); });

/* ---- ancho de la ventana ---- */
let wasSmall = isSmall();
addEventListener('resize', () => {
  if (wasSmall !== isSmall()) { wasSmall = isSmall(); ui.open = ui.sel.length > 0; if (wasSmall) ui.full = false; render(); }
  else relayout(() => {});
  if (ui.sel.length && !ui.full) { reveal(ui.cursor); markTime(); }
});
/* ---- empezar ---- */
load();
applyTheme();
applyLanguage();
applyPane();
render();
if (ui.cursor) { reveal(ui.cursor); markTime(); }
document.fonts.ready.then(() => { padEnd(); renderTime(); });
