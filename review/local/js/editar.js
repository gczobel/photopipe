'use strict';
/* Une las ventanas con los cambios. Todas las funciones sirven para una o varias fotos.
   also(p): algo más que cambia en el mismo paso, como dar por resuelta una duda. */

/* El valor si es el mismo en todas; si no, null. */
function common(photos, read) {
  const values = new Set(photos.map(read));
  return values.size === 1 ? [...values][0] : null;
}

const SETTERS = {
  origin: (p, value) => { p.origin = value || BATCH.origin; },
  event: (p, value) => { p.event = value; if (value) p.eventProposed = false; },
};
const FIELD_NAMES = { place: 'Lugar', event: 'Evento', origin: 'Origen', text: 'Texto del dorso', note: 'Nota' };

function setDate(photos, date, also = () => {}) {
  change(photos, p => { p.date = { ...date }; p.dateProposed = false; also(p); }, date.y ? tr('Fecha guardada') : tr('Fecha quitada'));
}
function setField(photos, key, value, also = () => {}) {
  const set = SETTERS[key] || ((p, v) => { p[key] = v; });
  change(photos, p => { set(p, value); also(p); }, tr(value ? '{field}: guardado' : '{field}: quitado', { field: tr(FIELD_NAMES[key]) }));
}
/* El punto elegido va a todas las fotos con el mismo texto de lugar, en un solo paso. */
function editPoint(anchor, p) {
  const same = PHOTOS.filter(q => q.place === p.place);
  openMap(anchor, {
    place: p.place, start: p.point || same.find(q => q.point)?.point || null, unread: same.some(q => q.pointBad),
    onSave: point => change(same, null,
      tr(point ? 'Punto guardado en {photos}' : 'Punto quitado en {photos}', { photos: plural(same.length, 'foto', 'fotos') }),
      () => same.forEach(q => { q.point = point && [...point]; if (point) q.pointBad = false; })),
  });
}
const setAlbum = (photos, value) => change(photos, p => { p.album = value; }, value ? tr('En el álbum') : tr('Solo archivo'));
function toggleAlbum(photos) {
  setAlbum(photos, photos.every(p => !p.album));
}
const rotate = (photos, side, degrees) => change(photos, p => turn(p, side, degrees), tr('Giro aplicado'));
const addPerson = (photos, id) => change(photos, p => { if (!p.people.includes(id)) p.people.push(id); }, tr('Se agregó a {name}', { name: nameOf(id) }));
const removePerson = (photos, id) => change(photos, p => {
  p.people = p.people.filter(x => x !== id);
  p.faces.forEach(face => { if (face.who === id) face.who = ''; });
}, tr('Se quitó a {name}', { name: nameOf(id) }));

/* ---- abrir el editor de cada dato ---- */
function editDate(anchor, photos, also) {
  const first = photos.find(p => p.date.y) || photos[0];
  const start = first.date.y || !first.dateProposed ? first.date : BATCH.date;
  openDate(anchor, start, date => setDate(photos, date, also));
}
function editListed(key, placeholder) {
  return (anchor, photos, also) => {
    const value = common(photos, p => p[key]) || '';
    openPicker(anchor, {
      title: tr(FIELD_NAMES[key]), value, placeholder: tr(placeholder), free: true,
      options: text => usedValues(key).filter(x => norm(x).includes(norm(text))).map(x => ({ label: x, value: x })),
      onPick: picked => {
        /* aceptar la ventana vacía no borra datos distintos de varias fotos */
        if (!picked && common(photos, p => p[key]) === null) return;
        setField(photos, key, picked, also);
      },
    });
  };
}
function editLong(key) {
  return (anchor, photos, also) => {
    const value = common(photos, p => p[key]);
    openText(anchor, tr(FIELD_NAMES[key]), value || '', text => { if (text || value !== null) setField(photos, key, text, also); },
      key === 'text' ? (ui.back ? '#pane .photo' : '#pane .peek') : null);   /* lo escrito se lee del dorso: no se tapa */
  };
}

/* ---- personas ---- */
/* forFace: se busca de quién es una cara; primero las personas de la foto que no tienen la suya marcada. */
function personOptions(photos, text, forFace) {
  const everywhere = id => photos.every(p => p.people.includes(id));
  const marked = id => photos[0].faces.some(face => face.who === id);
  const candidates = PEOPLE.filter(person => forFace ? !marked(person.id) : !everywhere(person.id));
  const matches = person => [person.name, ...person.al].some(name => norm(name).includes(norm(text)));
  if (text.trim()) return candidates.filter(matches).slice(0, 7).map(person => ({ label: nameAndNick(person), hint: person.relation, value: person.id }));

  const back = ' ' + norm(photos.map(p => p.text).join(' ')).replace(/[^a-z0-9]+/g, ' ') + ' ';
  const inBack = person => [person.name, ...person.al].some(name => back.includes(' ' + norm(name) + ' '));
  const present = new Set(photos.flatMap(p => p.people));
  const scored = candidates.map(person => {
    const others = PHOTOS.filter(p => !photos.includes(p) && p.people.includes(person.id));
    const together = others.filter(p => p.people.some(id => present.has(id))).length;
    const named = inBack(person);
    const here = forFace && present.has(person.id);
    const hint = here ? tr('está en esta foto') : named ? tr('nombrada en el dorso') : together ? tr('aparece con estas personas') : plural(others.length, 'foto', 'fotos');
    return { label: nameAndNick(person), value: person.id, hint, relation: person.relation, here, score: (here ? 10000 : 0) + (named ? 1000 : 0) + together * 10 + others.length };
  }).sort((a, b) => b.score - a.score);
  /* primero las sugeridas; el resto, sin explicación */
  return scored.map((option, i) => ({ ...option, hint: [option.relation, option.here || i < 2 && option.score ? option.hint : ''].filter(Boolean).join(' · ') }));
}
function createPerson(name, nick) {
  const base = norm(name).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'person';
  let id = base;
  for (let n = 2; PEOPLE.some(person => person.id === id); n++) id = base + '-' + n;
  PEOPLE.push({ id, name, al: nick ? [nick] : [], relation: '' });
  queuePerson({ id, name, aliases: nick ? [nick] : [] });
  return id;
}
/* Quienes ya se llaman así: se ofrecen, no se eligen solos. */
const alreadyListed = (...written) => PEOPLE.filter(person => [person.name, ...person.al].some(name => written.some(x => x && norm(x) === norm(name))));
function pickPerson(anchor, photos, title, onPick, { extra, forFace } = {}) {
  openPicker(anchor, {
    title, placeholder: tr('Nombre o apodo'), extra, noPreselect: true,
    options: text => personOptions(photos, text, forFace),
    create: text => openNewPerson(anchor, text, (name, nick) => onPick(createPerson(name, nick)),
      (full, nick) => alreadyListed(full, nick).map(person => ({ label: nameAndNick(person), pick: () => onPick(person.id) }))),
    onPick,
  });
}
/* Queda abierta para sumar a varias personas seguidas; Esc termina. */
function editPeople(anchor, photos) {
  pickPerson(anchor, photos, photos.length > 1 ? tr('Agregar a las {n}', { n: photos.length }) : tr('¿Quién está?'), id => {
    addPerson(photos, id);
    editPeople(editAnchor('people'), photos);
  });
}
function editFace(anchor, p, index) {
  const face = p.faces[index];
  const ignore = plain(face.who ? tr('Quitar la marca') : tr('Ignorar'), () => {
    closePopup();
    change([p], photo => { photo.faces.splice(index, 1); }, tr('Marca quitada'));
  });
  pickPerson(anchor, [p], face.who ? tr('Ahora: {name}', { name: nameOf(face.who) }) : tr('¿Quién es?'), id => change([p], photo => {
    photo.faces[index].who = id;
    if (!photo.people.includes(id)) photo.people.push(id);
  }, tr('Es {name}', { name: nameOf(id) })), { extra: ignore, forFace: true });
}

const EDITORS = {
  date: editDate,
  people: editPeople,
  place: editListed('place', 'Escribí o elegí un lugar'),
  event: editListed('event', 'Escribí o elegí un evento'),
  origin: editListed('origin', 'De quién eran las fotos'),
  text: editLong('text'),
  note: editLong('note'),
};
/* Dónde se abre la ventana cuando se usa una tecla. */
const editAnchor = key => $(`#pane [data-k="${key}"]`) || $(`#pane [data-k="add-${key}"]`) || $('#pane .data') || $('#pane');

/* ---- propuestas del lote ---- */
const PROPOSALS = {
  date: {
    value: () => BATCH.date, flag: 'dateProposed', words: value => shortDate(value),
    apply: (photos, date) => setDate(photos, date),
    correct: (anchor, photos) => openDate(anchor, BATCH.date, date => { if (date.y) setDate(photos, date); }),
  },
  event: {
    value: () => BATCH.event, flag: 'eventProposed', words: value => value,
    apply: (photos, event) => setField(photos, 'event', event),
    correct: (anchor, photos) => openPicker(anchor, {
      title: tr('Evento'), value: BATCH.event, placeholder: tr('Escribí o elegí un evento'), free: true,
      options: text => usedValues('event').filter(x => norm(x).includes(norm(text))).map(x => ({ label: x, value: x })),
      onPick: event => { if (event) setField(photos, 'event', event); },
    }),
  },
};
const proposedIn = (kind, photos) => PROPOSALS[kind].value() ? photos.filter(p => p[PROPOSALS[kind].flag]) : [];
const dropProposal = (kind, photos) => change(photos, p => { p[PROPOSALS[kind].flag] = false; }, tr('Propuesta quitada'));
