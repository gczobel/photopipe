'use strict';
/* Guardar en batch.yaml: cada cambio sale solo, de a una foto o una persona, y solo lo cambiado. */

const versions = { print: LOTE.version, person: LOTE.peopleVersion };
const dirty = new Map();   /* id de foto -> campos sin guardar */
const newPeople = [];
const NOT_SAVED = ['dateProposed', 'eventProposed', 'pointBad'];
let saveState = 'saved', saveTimer, sending = false, stale = false, lastError = '';

const unsaved = () => sending || dirty.size > 0 || newPeople.length > 0;
const STATE_WORDS = { saved: 'Guardado', saving: 'Guardando…', failed: 'No se pudo guardar' };
const saveStateEl = () => h('button', { id: 'saved', cls: 'save-state ' + saveState, role: 'status', onclick: e => { if (stale) askReload(e.currentTarget); } }, tr(STATE_WORDS[saveState]));
function showState(state) {
  saveState = state;
  const el = $('#saved');
  if (el) el.replaceWith(saveStateEl());
}

/* before y after: [[id, foto congelada]] */
function markDirty(before, after) {
  after.forEach(([id, frozen], i) => {
    const was = JSON.parse(before[i][1]), now = JSON.parse(frozen);
    const keys = Object.keys(now).filter(key => !NOT_SAVED.includes(key) && JSON.stringify(now[key]) !== JSON.stringify(was[key]));
    if (keys.length) dirty.set(id, new Set([...dirty.get(id) || [], ...keys]));
  });
  if (dirty.size) queueSave();
}
function queuePerson(person) { newPeople.push(person); queueSave(); }

function queueSave(delay = 400) {
  if (stale) return showState('failed');
  showState('saving');
  clearTimeout(saveTimer);
  saveTimer = setTimeout(flush, delay);
}
async function post(path, body) {
  const response = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Token': LOTE.token }, body: JSON.stringify(body) });
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw Object.assign(new Error(answer.error || response.status), { status: response.status });
  return answer;
}
async function flush() {
  if (sending || stale) return;
  sending = true;
  try {
    while (newPeople.length || dirty.size) {
      /* las personas primero: una foto nunca apunta a alguien que no está en la lista */
      if (newPeople.length) {
        versions.person = (await post('/api/person', { version: versions.person, person: newPeople[0] })).version;
        newPeople.shift();
        continue;
      }
      const [id, keys] = dirty.entries().next().value;
      dirty.delete(id);
      const fields = Object.fromEntries([...keys].map(key => [key, byId[id][key]]));
      try { versions.print = (await post('/api/print', { version: versions.print, id, fields })).version; }
      catch (error) { dirty.set(id, new Set([...keys, ...dirty.get(id) || []])); throw error; }
    }
    lastError = '';
    showState('saved');
  } catch (error) {
    showState('failed');
    if (error.status === 409) { stale = true; askReload(headEl); }
    else {
      if (error.message !== lastError) notify(tr('No se pudo guardar: {why}', { why: error.message }));
      lastError = error.message;
      saveTimer = setTimeout(flush, 3000);
    }
  } finally { sending = false; }
}
function askReload(anchor) {
  openPopup(anchor, tr('El archivo cambió en el disco'), h('p', {}, tr('No se guardó nada encima. Recargá para ver esos cambios; lo que falta guardar se pierde.')),
    buttons(primary(tr('Recargar'), () => { dirty.clear(); newPeople.length = 0; location.reload(); }), plain(tr('Seguir acá'), closePopup)));
}
addEventListener('beforeunload', e => { if (unsaved()) { e.preventDefault(); e.returnValue = ''; } });
