'use strict';
/* La foto grande: barra de controles, dorso, zoom y marcas de caras. */

/* ---- barra: bajo la foto, siempre en el mismo lugar sin importar la forma de la foto.
   Con la foto agrandada va arriba, y empieza con la vuelta a la grilla. ---- */
const tool = (key, iconName, label, onclick, { text, ...props } = {}) =>
  h('button', { cls: 'tool', 'data-k': key, title: label, 'aria-label': label, onclick, ...props }, icon(iconName), text && h('span', {}, text));

function renderBar(photos) {
  const one = photos.length === 1 ? photos[0] : null;
  const back = one && ui.back, side = back ? 'b' : 'f';
  const done = photos.every(p => p.reviewed);
  return h('div', { cls: 'bar', role: 'toolbar', 'aria-label': tr('Controles de la foto') },
    isSmall() && tool('leave', 'back', tr('Volver a la grilla'), leavePhoto),
    one && ui.full && h('button', { cls: 'to-grid', 'data-k': 'full', title: tr('Volver a la grilla (Esc o A)'), onclick: () => setFull(false) },
      icon('back'), h('span', {}, tr('Volver a la grilla')), h('kbd', {}, 'Esc')),
    one && [
      tool('prev', 'prev', tr('Anterior (←)'), () => go(step(-1)), { disabled: !step(-1) }),
      tool('next', 'next', tr('Siguiente (→)'), () => go(step(1)), { disabled: !step(1) }),
      h('i', { cls: 'gap' }),
    ],
    tool('left', 'rotateLeft', tr('Girar a la izquierda (Shift+R)'), () => rotate(photos, side, -90)),
    tool('right', 'rotateRight', tr('Girar a la derecha (R)'), () => rotate(photos, side, 90)),
    one && !back && tool('mark', 'face', tr('Marcar una cara (M)'), toggleMarking, { 'aria-pressed': String(ui.marking) }),
    back && tool('strong', 'contrast', tr('Resaltar la escritura (C)'), toggleStrong, { 'aria-pressed': String(ui.strong) }),
    one && one.hasBack && tool('flip', 'flip', back ? tr('Ver el frente (D)') : tr('Ver el dorso (D)'), flip, { text: back ? tr('Frente') : tr('Dorso') }),
    one && !isSmall() && !ui.full && tool('full', 'expand', tr('Agrandar (A)'), () => setFull(true)),
    !one && tool('drop', 'close', tr('Soltar la selección (Esc)'), () => select([]), { text: tr('Soltar') }),
    h('button', {
      cls: 'done' + (done ? ' is-done' : ''), 'data-k': 'done', 'aria-pressed': String(done),
      'aria-label': done ? tr('Revisada') : tr('Revisada, pasar a la siguiente'),
      title: done ? tr('Volver a dejar sin revisar') : tr('Marcar como revisada y pasar a la siguiente (Enter)'),
      onclick: () => done ? change(photos, p => { p.reviewed = false; }, tr('Sin revisar')) : advance(),
    }, icon('check'), h('span', {}, one ? tr('Revisada') : tr('Revisadas'))));
}

const leavePhoto = () => { ui.full = false; select([]); reveal(ui.cursor); markTime(); };
const flip = () => { ui.back = !ui.back; ui.marking = false; renderPane(); };
const toggleStrong = () => { ui.strong = !ui.strong; renderPane(); };
/* Sin volver a dibujar: así, al apretar afuera, lo apretado sigue en su lugar y recibe el clic. */
function setMarking(on) {
  ui.marking = on;
  const photo = $('#pane .photo'), button = $('#pane [data-k="mark"]');
  if (photo) { photo.classList.toggle('marking', on); photo.classList.remove('zoomed'); }
  if (button) button.setAttribute('aria-pressed', String(on));
}
const toggleMarking = () => setMarking(!ui.marking);
/* Se marcan todas las caras que hagan falta, hasta apretar fuera de la foto (o el botón, M o Esc). */
addEventListener('pointerdown', e => {
  if (ui.marking && !e.target.closest('.photo, .popup, [data-k="mark"]')) setMarking(false);
}, true);

let topBeforeFull = 0;
function setFull(full) {
  if (full === ui.full || isSmall()) return;
  if (full) topBeforeFull = gridEl.scrollTop;
  ui.full = full;
  save(); render();
  if (!full) { gridEl.scrollTop = topBeforeFull; reveal(ui.cursor); focusCard(ui.cursor); markTime(); }
}

/* ---- la foto ---- */
/* La misma imagen se reutiliza mientras no cambie, para que no parpadee. */
let shownPicture = { key: '', el: null };
function bigPicture(p, dir) {
  const key = [p.id, dir, p.rot, p.brot].join();
  if (shownPicture.key !== key) shownPicture = { key, el: picture(p, dir) };
  return shownPicture.el;
}
function preload(id) {
  if (id) new Image().src = `/img/f/${id}.jpg`;
}

function renderStage(p) {
  const back = ui.back && p.hasBack, side = back ? 'b' : 'f', a = ratio(p, side);
  const photo = h('div', { cls: 'photo' + (ui.marking && !back ? ' marking' : ''), style: `--ar:${a}` }, bigPicture(p, back ? (ui.strong ? 'c' : 'b') : 'f'));
  if (!back) p.faces.forEach((face, i) => photo.append(faceButton(p, face, i)));
  enableZoom(photo);
  if (!back) enableMarking(photo, p);
  return h('div', { cls: 'stage' + (a > 1 ? ' wide' : '') + (p.hasBack ? ' has-back' : ''), style: `--ar:${a}` }, photo,
    p.hasBack && h('button', { cls: 'peek', style: `--peek-ar:${ratio(p, back ? 'f' : 'b')}`, 'data-k': 'peek', 'aria-label': back ? tr('Volver al frente') : tr('Ver el dorso'), onclick: flip },
      picture(p, back ? 't' : 'b'), h('span', {}, back ? tr('Frente') : tr('Dorso'))));
}

function enableZoom(photo) {
  const follow = e => {
    const r = photo.getBoundingClientRect();
    photo.style.setProperty('--x', (e.clientX - r.left) / r.width * 100 + '%');
    photo.style.setProperty('--y', (e.clientY - r.top) / r.height * 100 + '%');
  };
  photo.addEventListener('click', e => {
    if (ui.marking) return;
    const img = photo.querySelector('img');
    /* hasta el tamaño real de la copia, o algo más si ya se ve casi entera */
    photo.style.setProperty('--zoom', clamp(1.8, img.naturalWidth / img.offsetWidth, 3));
    follow(e);
    photo.classList.toggle('zoomed');
  });
  photo.addEventListener('pointermove', e => { if (photo.classList.contains('zoomed')) follow(e); });
}

/* ---- caras ---- */
function faceButton(p, face, index) {
  const label = face.who ? nameOf(face.who) : tr('¿Quién es?');
  return h('button', {
    cls: 'face', 'data-k': 'face' + index, 'aria-label': label,
    style: `left:${face.x}%;top:${face.y}%;width:${face.w}%;height:${face.h}%`,
    onclick: e => { e.stopPropagation(); editFace(e.currentTarget, p, index); },
  }, h('span', {}, label));
}
/* Un clic pone un recuadro de tamaño común; arrastrando, a medida. */
function enableMarking(photo, p) {
  let start = null, draft;
  const at = e => {
    const r = photo.getBoundingClientRect();
    return { x: clamp(0, (e.clientX - r.left) / r.width * 100, 100), y: clamp(0, (e.clientY - r.top) / r.height * 100, 100) };
  };
  const boxTo = end => ({ left: Math.min(start.x, end.x), top: Math.min(start.y, end.y), width: Math.abs(start.x - end.x), height: Math.abs(start.y - end.y) });
  photo.addEventListener('pointerdown', e => {
    if (!ui.marking || e === closedPopup) return;     /* el clic que cierra una ventana no marca otra cara */
    start = at(e);
    draft = h('div', { cls: 'draft' });
    photo.append(draft);
    photo.setPointerCapture(e.pointerId);
  });
  photo.addEventListener('pointermove', e => {
    if (start) for (const [key, value] of Object.entries(boxTo(at(e)))) draft.style[key] = value + '%';
  });
  photo.addEventListener('pointercancel', () => { if (start) draft.remove(); start = null; });
  photo.addEventListener('pointerup', e => {
    if (!start) return;
    const box = boxTo(at(e));
    const face = box.width < 3 || box.height < 3
      ? { x: start.x, y: start.y, w: 9, h: faceHeight(p, 9), who: '' }
      : { x: box.left + box.width / 2, y: box.top + box.height / 2, w: box.width, h: box.height, who: '' };
    start = null;
    change([p], photo => { photo.faces.push(face); }, tr('Cara marcada'));
    const index = p.faces.length - 1;
    editFace($(`#pane [data-k="face${index}"]`), p, index);
  });
}
