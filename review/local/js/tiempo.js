'use strict';
/* La línea de tiempo: años, o números de escaneo. */

const timeEl = $('#time');
const trackEl = h('div', { cls: 'track' });
const handleEl = h('span', { cls: 'handle' });
const tipEl = h('span', { cls: 'tip', hidden: true });
timeEl.append(trackEl);
let stops = [];   /* { label, top, el } */

const maxScroll = () => Math.max(1, gridEl.scrollHeight - gridEl.clientHeight);
const topInGrid = el => Math.max(0, el.getBoundingClientRect().top - gridEl.getBoundingClientRect().top + gridEl.scrollTop - 4);
const jumpTo = y => { gridEl.scrollTop = y; markTime(); };
/* La parada que corresponde a esa altura; si varias comparten fila, la primera. */
function stopAt(y) {
  const last = stops.findLast(stop => stop.top <= y + 20) || stops[0];
  return last && stops.find(stop => Math.abs(stop.top - last.top) < 2);
}

function renderTime() {
  const height = trackEl.clientHeight;
  if (ui.order === 'date') {
    stops = [...gridEl.querySelectorAll('[data-year]')].map(el => ({ label: el.dataset.year === 'sin' ? tr('s/f') : el.dataset.year, top: topInGrid(el) }));
  } else {
    const cards = [...gridEl.querySelectorAll('.card')];
    const every = [5, 10, 20, 25, 50, 100].find(n => cards.length / n * 20 <= height) || 200;
    stops = cards.filter((el, i) => i === 0 || (i + 1) % every === 0).map(el => ({ label: String(+el.dataset.id), top: topInGrid(el) }));
  }
  /* la marca va en su lugar; el número se corre un poco, o se omite si no entra */
  let lastY = -Infinity;
  for (const stop of stops) {
    const y = Math.min(1, stop.top / maxScroll()) * height;
    const labelY = Math.max(y, lastY + 17);
    const fits = labelY <= height + 8 && labelY - y < 40;
    if (fits) lastY = labelY;
    stop.el = h('button', { cls: 'stop', tabindex: fits ? null : -1, style: `top:${fits ? labelY : y}px` }, fits ? stop.label : '');
    stop.el.addEventListener('click', e => { if (e.detail === 0) jumpTo(stop.top); });   /* con el teclado; el ratón va por abajo */
  }
  trackEl.replaceChildren(...stops.map(stop => stop.el), handleEl, tipEl);
  markTime();
}
function markTime() {
  handleEl.style.top = Math.min(1, gridEl.scrollTop / maxScroll()) * 100 + '%';
  const current = stopAt(gridEl.scrollTop);
  for (const stop of stops) stop.el.setAttribute('aria-current', String(stop === current));
}
gridEl.addEventListener('scroll', markTime, { passive: true });

/* Clic en cualquier lado, o arrastrar desde cualquier lado. Un clic justo en un número va a esa parada. */
{
  let startY = null, dragging = false, pressed = null;
  const fraction = e => { const r = trackEl.getBoundingClientRect(); return clamp(0, (e.clientY - r.top) / r.height, 1); };
  const showTip = f => {
    const stop = stopAt(f * maxScroll());
    if (!stop) return;
    tipEl.hidden = false;
    tipEl.style.top = f * 100 + '%';
    tipEl.textContent = ui.order === 'date' ? stop.label : tr('foto {n}', { n: stop.label });
  };
  timeEl.addEventListener('pointerdown', e => {
    startY = e.clientY; dragging = false;
    pressed = stops.find(stop => stop.el === e.target) || null;
    timeEl.setPointerCapture(e.pointerId);
    jumpTo(pressed ? pressed.top : fraction(e) * maxScroll());
  });
  timeEl.addEventListener('pointermove', e => {
    showTip(fraction(e));
    if (startY === null) return;
    if (Math.abs(e.clientY - startY) > 3) dragging = true;
    if (dragging) jumpTo(fraction(e) * maxScroll());
  });
  const end = () => { startY = null; };
  timeEl.addEventListener('pointerup', end);
  timeEl.addEventListener('pointercancel', end);
  timeEl.addEventListener('pointerleave', () => { tipEl.hidden = true; });
}

/* Al cambiar los anchos, la grilla se reacomoda: se mantiene a la vista la misma foto. */
function relayout(fn) {
  const keep = isOnScreen(ui.cursor) ? ui.cursor : firstOnScreen();
  fn();
  applyPane();
  padEnd();
  reveal(keep);
  renderTime();
}
function firstOnScreen() {
  const top = gridEl.getBoundingClientRect().top;
  const el = [...gridEl.querySelectorAll('.card')].find(card => card.getBoundingClientRect().top >= top);
  return el && el.dataset.id;
}
