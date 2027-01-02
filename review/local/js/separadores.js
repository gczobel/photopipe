'use strict';
/* Los separadores que se arrastran: grilla | foto, y foto | datos. Doble clic: el tamaño de siempre. */

const splitEl = $('#split');

/* size(): tamaño actual en px; resize(px): lo cambia; reset(): vuelve al de siempre.
   isVertical(): se arrastra a los costados. toward: 1 si crece hacia la derecha o abajo; -1 si crece al revés. */
function makeDivider(el, { size, resize, reset, isVertical, toward }) {
  let from = null;
  const along = e => isVertical() ? e.clientX : e.clientY;
  el.addEventListener('pointerdown', e => {
    from = { at: along(e), size: size() };
    el.classList.add('drag');
    el.setPointerCapture(e.pointerId);
  });
  el.addEventListener('pointermove', e => {
    if (from && along(e) !== from.at) resize(from.size + (along(e) - from.at) * toward());
  });
  const end = () => { if (!from) return; from = null; el.classList.remove('drag'); save(); };
  el.addEventListener('pointerup', end);
  el.addEventListener('pointercancel', end);
  el.addEventListener('dblclick', () => { reset(); save(); });
  el.addEventListener('keydown', e => {
    const step = (isVertical() ? { ArrowLeft: -30, ArrowRight: 30 } : { ArrowUp: -30, ArrowDown: 30 })[e.key];
    if (!step) return;
    e.preventDefault(); e.stopPropagation();
    resize(size() + step * toward());
    save();
  });
}

/* ---- grilla | foto ---- */
function applyPane() {
  const free = workEl.clientWidth - timeEl.offsetWidth - splitEl.offsetWidth;
  const px = clamp(Math.min(260, free / 2), ui.pane * workEl.clientWidth, Math.max(free - 150, free / 2));
  workEl.style.setProperty('--pane', px + 'px');
  workEl.style.setProperty('--size', ui.size + 'px');
  applyPhotoSize();
}
makeDivider(splitEl, {
  size: () => paneEl.clientWidth,
  resize: px => relayout(() => { ui.pane = clamp(0.15, px / workEl.clientWidth, 0.85); }),
  reset: () => relayout(() => { ui.pane = DEFAULT_PANE; }),
  isVertical: () => true, toward: () => -1,
});

/* ---- foto | datos: abajo de la foto, o al costado con la foto agrandada ----
   Cada vista guarda lo suyo, como parte del panel. null: el tamaño de siempre, que está en foto.css. */
const innerSplitEl = h('div', { id: 'inner-split', role: 'separator', tabindex: 0, 'data-k': 'inner-split' });
const dataAtSide = () => ui.full && paneEl.clientWidth >= 800;
const photoKey = () => ui.full ? 'photoBig' : 'photo';
/* Lo que ocupan la barra, los márgenes y el separador; y lo mínimo para los datos. */
const limitHeight = px => clamp(120, px, Math.max(120, paneEl.clientHeight - 81 - 140));
const limitSide = px => clamp(260, px, Math.max(260, paneEl.clientWidth - 320));

function applyPhotoSize() {
  const set = (name, px) => px === null ? paneEl.style.removeProperty(name) : paneEl.style.setProperty(name, px + 'px');
  const photo = ui[photoKey()];
  set('--photo', photo === null ? null : limitHeight(photo * paneEl.clientHeight));
  set('--side', ui.side === null ? null : limitSide(ui.side * paneEl.clientWidth));
  innerSplitEl.setAttribute('aria-orientation', dataAtSide() ? 'vertical' : 'horizontal');
  innerSplitEl.setAttribute('aria-label', tr('Repartir el espacio entre la foto y los datos'));
}
makeDivider(innerSplitEl, {
  size: () => dataAtSide() ? $('#pane .data').offsetWidth : $('#pane .stage').offsetHeight - 24,
  resize: px => {
    if (dataAtSide()) ui.side = limitSide(px) / paneEl.clientWidth;
    else ui[photoKey()] = limitHeight(px) / paneEl.clientHeight;
    applyPhotoSize();
  },
  reset: () => { ui[dataAtSide() ? 'side' : photoKey()] = null; applyPhotoSize(); },
  isVertical: dataAtSide, toward: () => dataAtSide() ? -1 : 1,
});
