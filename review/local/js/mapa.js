'use strict';
/* La ventana del mapa: recibe el texto del lugar y un punto [latitud, longitud], y devuelve otro.
   Los mosaicos se piden a OpenStreetMap solo con la ventana abierta; la búsqueda, solo al apretar
   Buscar o Enter. Lo que vuelve de la búsqueda entra siempre como texto. */

const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const CREDIT = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors';

/* Leaflet se carga la primera vez que hace falta: la página arranca sin él. */
let leaflet = null;
function loadLeaflet() {
  const add = (tag, props) => new Promise((onload, onerror) => {
    const el = h(tag, props);
    el.addEventListener('load', onload);
    el.addEventListener('error', () => { el.remove(); leaflet = null; onerror(); });
    document.head.append(el);
  });
  return leaflet ||= Promise.all([
    add('link', { rel: 'stylesheet', href: '/vendor/leaflet/leaflet.css' }),
    add('script', { src: '/vendor/leaflet/leaflet.js' }),
  ]);
}

const six = n => Math.round(n * 1e6) / 1e6;

function openMap(anchor, { place, start, unread, onSave }) {
  let point = start, map = null, pin = null;
  const query = h('input', { value: place, 'aria-label': tr('Texto para buscar'), autocomplete: 'off' });
  const button = plain(tr('Buscar'), () => search());
  const box = h('div', { cls: 'map' });
  const status = h('p', { cls: 'hint', role: 'status' });
  const list = h('div', { cls: 'options found', role: 'listbox', 'aria-label': tr('Lugares encontrados'), hidden: true });
  const accept = primary(tr('Aceptar'), () => { closePopup(); onSave(point); });
  accept.disabled = !point;
  const say = text => { status.textContent = text; };

  function mark(at) {
    const where = L.latLng(at);
    point = [six(clamp(-90, where.lat, 90)), six(where.wrap().lng)];
    accept.disabled = false;
    if (pin) return pin.setLatLng(where);
    pin = L.marker(where, { draggable: true, title: tr('Punto elegido'), icon: L.divIcon({ className: 'pin', iconSize: [14, 14] }) }).addTo(map);
    pin.on('dragend', () => mark(pin.getLatLng()));
  }
  function choose(found, option) {
    for (const el of list.children) el.setAttribute('aria-selected', String(el === option));
    if (found.box) map.fitBounds(found.box, { maxZoom: 17, animate: false }); else map.setView(found.point, 15, { animate: false });
    mark(found.point);
  }

  const ready = loadLeaflet().then(() => {
    if (!box.isConnected) return;                       /* la cerraron mientras cargaba */
    map = L.map(box, { worldCopyJump: true }).setView(point || [20, 0], point ? 15 : 1);
    map.attributionControl.setPrefix(false);
    L.tileLayer(TILES, { maxZoom: 19, attribution: CREDIT, referrerPolicy: 'strict-origin-when-cross-origin' })
      .on('tileerror', () => say(tr('No se puede cargar el mapa. Revisá la conexión.'))).addTo(map);
    if (point) mark(point);
    map.on('click', e => mark(e.latlng));
    el.onClose = () => map.remove();
  });
  ready.catch(() => say(tr('No se puede cargar el mapa. Revisá la conexión.')));

  async function search() {
    const q = query.value.trim();
    if (!q || button.disabled) return;
    button.disabled = true;
    list.hidden = true;
    say(tr('Buscando…'));
    try {
      const [{ results }] = await Promise.all([post('/api/search', { q }), ready]);
      if (!box.isConnected) return;
      list.replaceChildren(...results.map(found => h('button', { cls: 'option', role: 'option', onclick: e => choose(found, e.currentTarget) }, h('span', {}, found.name))));
      list.hidden = results.length < 2;
      say(results.length ? '' : tr('No se encontró nada. Podés tocar el mapa para marcar el punto a mano.'));
      if (results.length) choose(results[0], list.firstChild);
    } catch (error) {
      say(tr('No se pudo buscar. Revisá la conexión; el punto se puede marcar a mano.'));
    } finally { button.disabled = false; }
  }
  query.addEventListener('keydown', onEnter(search));

  const el = openPopup(anchor, tr('Buscar en el mapa'), h('p', {}, place),
    h('div', { cls: 'search-row' }, query, button), list, box,
    h('p', { cls: 'hint' }, tr('Tocá el mapa o arrastrá el punto.')),
    unread && h('p', { cls: 'hint' }, tr('Hay coordenadas escritas a mano que no se entienden. Aceptar las reemplaza.')),
    status,
    buttons(accept, start && plain(tr('Quitar'), () => { closePopup(); onSave(null); }), plain(tr('Cancelar'), closePopup)));
}
