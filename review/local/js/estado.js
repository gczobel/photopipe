'use strict';
/* Qué se ve, qué se cambió, deshacer y guardar. Todo cambio en una foto pasa por change(). */

const STORE_KEY = 'revisar-fotos-local:' + LOTE.batch;   /* solo cómo se ve; los datos van a batch.yaml */
const EDITABLE = ['date', 'dateProposed', 'place', 'point', 'pointBad', 'event', 'eventProposed', 'people', 'text', 'note', 'origin',
  'album', 'rot', 'brot', 'keepBack', 'faces', 'doubts', 'reviewed'];

const DEFAULT_PANE = 0.46;
const ui = {
  order: 'scan', filter: '', groups: true,   /* groups: en «Por fecha», los eventos juntos */
  language: 'auto', size: 118, pane: DEFAULT_PANE, theme: 'auto',
  photo: null, photoBig: null, side: null,   /* lo que se corrió cada separador de la foto */
  sel: [], cursor: null, anchor: null,
  open: false,       /* en pantalla angosta, la foto tapa la grilla */
  full: false,       /* foto agrandada */
  back: false, strong: false, marking: false,
  settled: false,    /* se ven las dudas ya resueltas */
};
const SAVED_UI = ['order', 'filter', 'groups', 'language', 'size', 'pane', 'photo', 'photoBig', 'side', 'theme', 'sel', 'cursor', 'open', 'full'];

/* ---- foto <-> texto ---- */
const freeze = p => JSON.stringify(Object.fromEntries(EDITABLE.map(key => [key, p[key]])));
const restore = (p, frozen) => Object.assign(p, JSON.parse(frozen));

/* ---- cómo se ve, guardado en este navegador ---- */
function save() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(Object.fromEntries(SAVED_UI.map(key => [key, ui[key]])))); }
  catch (error) { /* sin permiso: se pierde al cerrar, nada más */ }
}
function load() {
  let view = null;
  try { view = JSON.parse(localStorage.getItem(STORE_KEY)); } catch (error) { /* sin nada guardado, o ilegible */ }
  if (!view) return;
  for (const key of SAVED_UI) if (key in view) ui[key] = view[key];
  ui.sel = ui.sel.filter(id => byId[id]);
  if (!byId[ui.cursor]) ui.cursor = null;
  if (ui.filter && !filterById(ui.filter)) ui.filter = '';
}

/* ---- cambiar, deshacer y rehacer ---- */
const undoStack = [], redoStack = [];
const snapshot = photos => photos.map(p => [p.id, freeze(p)]);

/* El punto es del lugar: si cambia el texto, la foto toma el de otra con ese lugar, o se queda sin
   ninguno. Las coordenadas escritas a mano que no se entienden no se tocan. */
function followPlace(moved) {
  for (const p of moved) {
    if (p.pointBad) continue;
    const donor = p.place && PHOTOS.find(q => !moved.includes(q) && q.place === p.place && q.point);
    p.point = donor ? [...donor.point] : null;
  }
}

/* fn cambia una foto; whole, si está, cambia todo de una vez. quiet: sin aviso. */
function change(photos, fn, message, whole, { quiet = false } = {}) {
  const next = photos.length === 1 ? step(1) : null;
  const before = snapshot(photos), places = photos.map(p => p.place);
  if (whole) whole(); else photos.forEach(fn);
  followPlace(photos.filter((p, i) => p.place !== places[i]));
  const after = snapshot(photos);
  if (JSON.stringify(before) === JSON.stringify(after)) return render();
  /* si la foto cambió de lugar en la grilla, Enter sigue desde donde estaba */
  if (photos.length === 1 && photos[0].id === ui.cursor && step(1) !== next) ui.resume = { from: ui.cursor, next };
  const text = photos.length > 1 && !whole ? tr('{text} en {n} fotos', { text: message, n: photos.length }) : message;
  undoStack.push({ before, after, text, sel: ui.sel, cursor: ui.cursor });
  redoStack.length = 0;
  markDirty(before, after);
  save(); render();
  if (!quiet) notify(text, undo);
}
function travel(from, to, which, message) {
  const entry = from.pop();
  if (!entry) return notify(tr(which === 'before' ? 'No hay nada para deshacer' : 'No hay nada para rehacer'));
  to.push(entry);
  const current = snapshot(entry[which].map(([id]) => byId[id]));
  for (const [id, frozen] of entry[which]) restore(byId[id], frozen);
  markDirty(current, entry[which]);
  Object.assign(ui, { sel: entry.sel, cursor: entry.cursor, anchor: entry.cursor, marking: false, resume: null });
  save(); render({ reveal: true });
  notify(tr(message, { text: entry.text }));
}
const undo = () => travel(undoStack, redoStack, 'before', 'Se deshizo: {text}');
const redo = () => travel(redoStack, undoStack, 'after', 'Se rehizo: {text}');

/* ---- qué fotos se ven, y cuál sigue ---- */
/* Con un filtro, las elegidas siguen a la vista aunque ya no lo cumplan: no se van mientras se editan. */
function visible() {
  const all = ui.order === 'scan' ? PHOTOS : byDate();
  const filter = filterById(ui.filter);
  const shown = filter ? all.filter(p => filter.test(p) || ui.sel.includes(p.id)) : all;
  return ui.order === 'scan' ? shown : byYear(shown, ui.groups).flatMap(year => [...year.loose, ...year.events.flatMap(x => x.photos)]);
}
function step(by, from = ui.cursor) {
  const ids = visible().map(p => p.id), i = ids.indexOf(from);
  return i < 0 ? null : ids[i + by] || null;
}
const selected = () => ui.sel.map(id => byId[id]);
