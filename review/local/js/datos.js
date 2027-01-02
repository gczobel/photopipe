'use strict';
/* El lote y todo lo que se puede decir de él. Acá no se dibuja nada. */

/* Lo que manda el servidor, que lo lee de batch.yaml. */
const LOTE = JSON.parse(document.getElementById('lote').textContent);

/* Propuestas del lote: solo si el lote las trae. Nunca se inventan. */
const BATCH = { date: null, event: LOTE.event, origin: LOTE.origin };

const ratio = (p, side) => {
  const [w, h] = side === 'b' ? p.b : p.f;
  return (side === 'b' ? p.brot : p.rot) % 180 ? h / w : w / h;
};
/* Alto de un recuadro de cara de ese ancho, en % del alto de la foto. */
const faceHeight = (p, width) => width * ratio(p, 'f') * 4 / 3;

const PHOTOS = LOTE.prints.map(print => ({
  ...print,
  dateProposed: false,
  eventProposed: !print.event && !!BATCH.event,
})).sort((a, b) => a.id.localeCompare(b.id));

const byId = Object.fromEntries(PHOTOS.map(p => [p.id, p]));
const PEOPLE = LOTE.people.map(person => ({ ...person }));

const nameOf = id => (PEOPLE.find(person => person.id === id) || { name: id }).name;
/* El apodo: la primera forma de llamarla que no es parte del nombre. */
const nickOf = person => person.al.find(al => !norm(person.name).includes(norm(al)));
const nameAndNick = person => [person.name, nickOf(person)].filter(Boolean).join(' · ');
const number = p => String(+p.id);

/* ---- fechas en palabras, en el idioma de la página ---- */
const dateParts = d => ({
  year: d.y, day: d.d && +d.d, approx: d.q === 'aprox',
  month: d.m && LANGUAGES[currentLanguage()].months[d.m - 1],
  decade: d.dec && Math.floor(d.y / 10) * 10,
});
const dateInWords = d => d.y ? LANGUAGES[currentLanguage()].longDate(dateParts(d)) : d.raw || tr('Sin fecha');
const shortDate = d => d.y ? LANGUAGES[currentLanguage()].shortDate(dateParts(d)) : '';

/* ---- orden ---- */
/* Dónde cae cada foto: su fecha, la propuesta del lote, o "sin fecha" al final. */
const placedDate = p => p.date.y ? p.date : p.dateProposed ? BATCH.date : null;
const yearKey = p => { const d = placedDate(p); return d ? String(d.y) : 'sin'; };
function sortKey(p) {
  const d = placedDate(p);
  return d ? d.y + String(d.m || 0).padStart(2, '0') + String(d.d || 0).padStart(2, '0') + p.id : '9999' + p.id;
}
const byDate = () => [...PHOTOS].sort((a, b) => sortKey(a).localeCompare(sortKey(b)));

/* Las fotos de cada año: primero las sueltas, después cada evento con las suyas juntas, por fecha.
   Un evento de una sola foto en ese año queda entre las sueltas. Se cuenta sobre todo el lote, así
   un filtro no desarma los grupos.
   → [{ year, loose: [fotos], events: [{ event, photos }] }] */
function byYear(photos, grouped) {
  const size = new Map(), keyOf = p => yearKey(p) + '|' + p.event;
  if (grouped) for (const p of PHOTOS) if (p.event) size.set(keyOf(p), (size.get(keyOf(p)) || 0) + 1);
  const years = new Map();
  for (const p of photos) {
    const key = yearKey(p);
    if (!years.has(key)) years.set(key, { year: key, loose: [], events: [] });
    const year = years.get(key);
    if (!(size.get(keyOf(p)) > 1)) { year.loose.push(p); continue; }
    let group = year.events.find(x => x.event === p.event);
    if (!group) year.events.push(group = { event: p.event, photos: [] });
    group.photos.push(p);
  }
  return [...years.values()];
}

/* ---- filtros ---- */
const openDoubts = p => p.doubts.filter(d => !d.state);
const FILTERS = [
  { id: 'album', divider: true, label: 'En el álbum', icon: 'album', test: p => p.album },
  { id: 'out', label: 'Solo archivo', icon: 'out', test: p => !p.album },
  { id: 'todo', divider: true, label: 'Sin revisar', icon: 'check', test: p => !p.reviewed },
  { id: 'date', label: 'Sin fecha', icon: 'date', test: p => !p.date.y },
  { id: 'place', label: 'Sin lugar', icon: 'place', test: p => !p.place },
  { id: 'point', label: 'Lugar sin punto', icon: 'place', test: p => !!p.place && !p.point },
  { id: 'event', label: 'Sin evento', icon: 'event', test: p => !p.event },
  { id: 'people', label: 'Sin personas', icon: 'people', test: p => !p.people.length },
  { id: 'doubt', label: 'Con dudas', icon: 'doubt', test: p => openDoubts(p).length > 0 },
];
const filterById = id => FILTERS.find(f => f.id === id);

/* Lo ya usado en el lote, para elegir en vez de volver a escribir. */
function usedValues(key) {
  const values = [...PHOTOS.map(p => p[key]), ...LOTE.used[key]];
  return [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b, 'es'));
}

/* ---- girar: las caras giran con la foto ---- */
function turn(p, side, degrees) {
  if (side === 'b') { p.brot = (p.brot + degrees + 360) % 360; return; }
  for (let quarter = ((degrees + 360) % 360) / 90; quarter > 0; quarter--) {
    p.faces = p.faces.map(f => ({ x: 100 - f.y, y: f.x, w: f.h, h: f.w, who: f.who }));
    p.rot = (p.rot + 90) % 360;
  }
}
