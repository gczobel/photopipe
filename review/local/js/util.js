'use strict';
/* Piezas chicas que usan todos los demás archivos. */

const $ = selector => document.querySelector(selector);
const clamp = (min, value, max) => Math.max(min, Math.min(max, value));

/* Crea un elemento. Los datos entran siempre como texto, nunca como HTML. */
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value == null || value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key === 'cls') el.className = value;
    else if (key === 'value' || key === 'checked' || key === 'disabled') el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  el.append(...kids.flat(3).filter(kid => kid != null && kid !== false && kid !== ''));
  return el;
}

const ICONS = {
  date: 'M5 5h14v15H5zM5 10h14M9 3v4M15 3v4',
  place: 'M12 21s-6.5-6-6.5-11a6.5 6.5 0 0113 0c0 5-6.5 11-6.5 11zM12 8v4M10 10h4',
  event: 'M6 21V4h12l-2.5 4L18 12H6',
  people: 'M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2.5 20c0-7 13-7 13 0M16 5a3 3 0 010 6M18 14c2.5 1 3.5 3 3.5 6',
  doubt: 'M9 9a3 3 0 115 2c-1.5 1-2 1.5-2 3M12 18v.1',
  note: 'M6 3h9l4 4v14H6zM9 11h7M9 15h7',
  text: 'M4 20l4-1L19 8l-3-3L5 16zM14 7l3 3',
  origin: 'M4 7h6l2 2h8v10H4z',
  album: 'M6 4h13v16H6zM9 4v16M12 9h4',
  out: 'M4 7h16M6 7v13h12V7M9 4h6M10 12h4',
  check: 'M5 13l4 4L19 7',
  rotateLeft: 'M4 4v6h6M4.5 10A8 8 0 114 15',
  rotateRight: 'M20 4v6h-6M19.5 10A8 8 0 1020 15',
  flip: 'M12 3v18M8 7L3 17h5zM16 7l5 10h-5z',
  face: 'M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4M9 10v.1M15 10v.1M9 15c2 1.5 4 1.5 6 0',
  contrast: 'M12 4a8 8 0 100 16 8 8 0 000-16zM12 4v16M12 8h5.5M12 12h8M12 16h5.5',
  prev: 'M15 5l-7 7 7 7',
  next: 'M9 5l7 7-7 7',
  back: 'M20 12H5M11 6l-6 6 6 6',
  expand: 'M9 4H4v5M15 4h5v5M20 15v5h-5M9 20H4v-5',
  filter: 'M4 6h16M7 12h10M10 18h4',
  keyboard: 'M3 6h18v12H3zM7 10v.1M10.3 10v.1M13.7 10v.1M17 10v.1M8 14h8',
  more: 'M5 12v.1M12 12v.1M19 12v.1',
  close: 'M6 6l12 12M18 6L6 18',
};
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  const path = document.createElementNS(ns, 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  path.setAttribute('d', ICONS[name]);
  svg.append(path);
  return svg;
}

/* Para comparar sin mirar mayúsculas ni tildes. */
const norm = text => text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim();
const capital = text => text[0].toUpperCase() + text.slice(1);
