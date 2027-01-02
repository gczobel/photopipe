'use strict';
/* Ventanas chicas. No conocen las fotos: reciben un valor y devuelven otro. */

/* ---- ventana flotante ---- */
let popup = null;
let closedPopup = null;   /* el último clic que cerró una ventana por caer afuera */
function closePopup() {
  if (!popup) return;
  const { el, returnTo, returnKey, observer } = popup;
  popup = null;
  observer.disconnect();
  el.onClose?.();
  el.remove();
  const target = returnTo && returnTo.isConnected ? returnTo : returnKey && $(`[data-k="${returnKey}"]`);
  if (target) target.focus({ preventScroll: true });
}
/* data-keep, en algo de adentro: lo que tiene que seguir a la vista; la ventana se corre a su izquierda, o si no a su derecha. */
function openPopup(anchor, title, ...kids) {
  closePopup();
  const active = document.activeElement;
  const el = h('div', { cls: 'popup', role: 'dialog', 'aria-label': title }, h('h3', {}, title), kids);
  document.body.append(el);
  const box = anchor.getBoundingClientRect();
  const place = () => {
    const below = box.bottom + 6, above = box.top - 6 - el.offsetHeight;
    const top = below + el.offsetHeight > innerHeight - 8 && above > 8 ? above : below;
    let left = clamp(8, box.left, Math.max(8, innerWidth - el.offsetWidth - 8));
    const y = clamp(8, top, Math.max(8, innerHeight - el.offsetHeight - 8));
    const keep = el.querySelector('[data-keep]') && $(el.querySelector('[data-keep]').dataset.keep)?.getBoundingClientRect();
    if (keep && left < keep.right && left + el.offsetWidth > keep.left && y < keep.bottom && y + el.offsetHeight > keep.top) {
      if (keep.left - 10 - el.offsetWidth >= 8) left = keep.left - 10 - el.offsetWidth;
      else if (keep.right + 10 + el.offsetWidth <= innerWidth - 8) left = keep.right + 10;
    }
    el.style.left = left + 'px';
    el.style.top = y + 'px';
  };
  const observer = new ResizeObserver(place);
  popup = { el, anchor, observer, returnTo: active, returnKey: active && active.dataset ? active.dataset.k : null };
  place();
  observer.observe(el);
  const first = el.querySelector('[autofocus]') || el.querySelector('input,select,textarea,button');
  if (first) { first.focus({ preventScroll: true }); if (first.select) first.select(); }
  return el;
}
addEventListener('pointerdown', e => {
  if (!popup || popup.el.contains(e.target)) return;
  /* un clic en el mismo botón la cierra, no la vuelve a abrir */
  if (popup.anchor.contains(e.target)) popup.anchor.addEventListener('click', stop => stop.stopImmediatePropagation(), { capture: true, once: true });
  closedPopup = e;
  closePopup();
}, true);

const buttons = (...kids) => h('div', { cls: 'row' }, kids);
const primary = (text, onclick) => h('button', { cls: 'btn primary', onclick }, text);
const plain = (text, onclick) => h('button', { cls: 'btn', onclick }, text);
const onEnter = fn => e => { if (e.key === 'Enter') { e.preventDefault(); fn(); } };

/* ---- aviso con deshacer ---- */
let noticeTimer;
function notify(text, onUndo) {
  const el = $('#toast');
  clearTimeout(noticeTimer);
  el.replaceChildren(h('span', {}, text), onUndo ? h('button', { onclick: () => { el.hidden = true; onUndo(); } }, tr('Deshacer')) : '');
  el.hidden = false;
  noticeTimer = setTimeout(() => { el.hidden = true; }, 6000);
}

/* ---- elegir de una lista escribiendo ----
   options(text) → [{ label, hint, value }]
   free: se puede guardar lo escrito aunque no esté en la lista
   create(text): agrega una opción para dar de alta */
function openPicker(anchor, { title, value = '', placeholder, options, free, create, extra, onPick, noPreselect }) {
  const list = h('div', { cls: 'options', role: 'listbox' });
  let active = -1, shown = [];
  const pick = option => { if (option.create) return option.create(); closePopup(); onPick(option.value); };
  const highlight = i => {
    active = i;
    [...list.children].forEach((el, n) => el.setAttribute('aria-selected', String(n === i)));
    if (list.children[i]) list.children[i].scrollIntoView({ block: 'nearest' });
  };
  const input = h('input', { value, placeholder, 'aria-label': title, autocomplete: 'off' });
  const show = () => {
    const text = input.value === value ? '' : input.value;
    shown = options(text);
    if (create && text.trim()) shown.push({ label: tr('Agregar a «{name}»', { name: text.trim() }), create: () => create(text.trim()) });
    list.replaceChildren(...shown.map(option => h('button', { cls: 'option', role: 'option', tabindex: -1, onclick: () => pick(option) },
      h('span', {}, option.label), option.hint && h('small', {}, option.hint))));
    highlight(free || noPreselect || !text ? -1 : 0);
  };
  const accept = () => {
    if (shown[active]) return pick(shown[active]);
    if (!free) return;
    closePopup();
    onPick(input.value.trim());
  };
  input.addEventListener('input', show);
  input.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); accept(); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (shown.length) highlight(clamp(0, active + (e.key === 'ArrowDown' ? 1 : -1), shown.length - 1));
    }
  });
  show();
  openPopup(anchor, title, input, list, buttons(
    free && primary(tr('Guardar'), accept),
    free && value && plain(tr('Quitar'), () => { closePopup(); onPick(''); }),
    create && plain(tr('Agregar persona'), () => create(input.value.trim())),
    extra));
}

/* ---- persona nueva ---- */
function openNewPerson(anchor, text, onSave, existing) {
  const [first, ...rest] = text.split(/\s+/);
  const name = h('input', { value: first || '', placeholder: tr('Nombre'), 'aria-label': tr('Nombre') });
  const last = h('input', { value: rest.join(' '), placeholder: tr('Apellido'), 'aria-label': tr('Apellido') });
  const nick = h('input', { placeholder: tr('Apodo'), 'aria-label': tr('Apodo') });
  const ok = () => {
    const full = (name.value.trim() + ' ' + last.value.trim()).trim() || nick.value.trim();
    if (!full) return name.focus();
    closePopup();
    onSave(full, nick.value.trim());
  };
  const listed = h('div', { cls: 'options' });
  const offer = () => listed.replaceChildren(...existing((name.value.trim() + ' ' + last.value.trim()).trim(), nick.value.trim()).map(found =>
    h('button', { cls: 'option', onclick: () => { closePopup(); found.pick(); } }, h('span', {}, found.label), h('small', {}, tr('ya está en la lista')))));
  [name, last, nick].forEach(input => { input.addEventListener('keydown', onEnter(ok)); input.addEventListener('input', offer); });
  offer();
  openPopup(anchor, tr('Agregar persona'), name, last, nick, listed, buttons(primary(tr('Agregar'), ok), plain(tr('Cancelar'), closePopup)));
}

/* ---- fecha: se llena solo lo que se sabe ---- */
function dateError(d) {
  if (!d.y && !d.m && !d.d) return '';
  if (!/^\d{4}$/.test(d.y) || +d.y < 1800 || +d.y > new Date().getFullYear()) return tr('Revisá el año: van cuatro números.');
  if (d.d && !d.m) return tr('Falta el mes.');
  if (d.d && (!/^\d{1,2}$/.test(d.d) || +d.d < 1 || +d.d > new Date(+d.y, +d.m, 0).getDate())) return tr('Ese día no existe.');
  return '';
}
function openDate(anchor, start, onSave) {
  const day = h('input', { value: start.d, placeholder: tr('Día'), 'aria-label': tr('Día'), inputmode: 'numeric', maxlength: 2 });
  const month = h('select', { 'aria-label': tr('Mes') }, h('option', { value: '' }, tr('Mes')), LANGUAGES[currentLanguage()].months.map((m, i) => h('option', { value: i + 1 }, m)));
  month.value = start.m;
  const year = h('input', { value: start.y, placeholder: tr('Año'), 'aria-label': tr('Año'), inputmode: 'numeric', maxlength: 4, autofocus: true });
  const decade = h('input', { type: 'checkbox', checked: start.dec });
  const approx = h('input', { type: 'checkbox', checked: start.q === 'aprox' });
  const preview = h('p', { role: 'status' });
  const value = () => {
    const y = year.value.trim(), exact = !decade.checked;
    return { q: approx.checked && y ? 'aprox' : 'exacta', y, m: exact ? month.value : '', d: exact ? day.value.trim() : '', dec: decade.checked && !!y };
  };
  const sync = () => {
    const d = value(), error = dateError(d);
    day.disabled = month.disabled = decade.checked;
    preview.textContent = error || dateInWords(d);
    preview.className = error ? 'error' : 'preview';
  };
  const ok = () => { const d = value(); if (dateError(d)) return; closePopup(); onSave(d); };
  for (const field of [day, month, year, decade, approx]) {
    field.addEventListener('input', sync);
    field.addEventListener('keydown', onEnter(ok));
  }
  sync();
  openPopup(anchor, tr('Fecha'),
    h('div', { cls: 'date-fields' }, day, month, year),
    buttons(h('label', { cls: 'check' }, approx, tr('Aproximada')), h('label', { cls: 'check' }, decade, tr('Es la década'))),
    preview,
    buttons(primary(tr('Guardar'), ok), start.y && plain(tr('Quitar'), () => { closePopup(); onSave({ q: 'exacta', y: '', m: '', d: '', dec: false }); }), plain(tr('Cancelar'), closePopup)));
}

/* ---- texto largo ---- */
function openText(anchor, title, value, onSave, keep) {
  const input = h('textarea', { value, 'aria-label': title, 'data-keep': keep, rows: clamp(5, value.split('\n').length + 1, 12) });
  const ok = () => { closePopup(); onSave(input.value.trim()); };
  input.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); ok(); } });
  openPopup(anchor, title, input, buttons(primary(tr('Guardar'), ok), plain(tr('Cancelar'), closePopup), h('small', { cls: 'hint' }, tr('Ctrl+Enter guarda'))));
}

/* ---- teclas ---- */
const KEYS = [
  ['Enter', 'Revisada, y pasar a la siguiente'], ['← → ↑ ↓', 'Moverse'], ['Inicio / Fin', 'Primera / última'],
  ['F  P  L  E', 'Fecha, personas, lugar, evento'], ['T  N  O', 'Texto del dorso, nota, origen'],
  ['X', 'Álbum o solo archivo'], ['D', 'Dorso / frente'], ['C', 'Resaltar la escritura del dorso'],
  ['R / Shift+R', 'Girar a la derecha / izquierda'], ['M', 'Marcar una cara'], ['A', 'Agrandar o volver'],
  ['Shift+flechas', 'Elegir varias seguidas'], ['Ctrl+flechas, Espacio', 'Elegir salteadas'], ['Ctrl+A', 'Elegir todas'],
  ['Ctrl+Z / Ctrl+Shift+Z', 'Deshacer / rehacer'], ['Esc', 'Cerrar o soltar'],
];
function openKeys(anchor) {
  openPopup(anchor, tr('Teclas'), h('dl', { cls: 'keys' }, KEYS.map(([key, text]) => [h('dt', {}, tr(key)), h('dd', {}, tr(text))])), buttons(plain(tr('Cerrar'), closePopup)));
}
