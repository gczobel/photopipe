'use strict';
/* Los idiomas de la página. El texto en español es la clave: tr('Guardar') da «Save» en inglés.
   Para sumar un idioma: una entrada en LANGUAGES y su lista en TEXTS. Lo que falte se ve en español.
   Los datos del lote (nombres, textos del dorso, dudas) no se traducen. */

const LANGUAGES = {
  es: {
    name: 'Español',
    months: ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'],
    longDate({ year, month, day, decade, approx }) {
      if (decade) return approx ? `Alrededor de la década de ${decade}` : `Década de ${decade}`;
      const text = (day ? day + ' de ' : '') + (month ? month + ' de ' : '') + year;
      if (approx) return 'Alrededor ' + (day ? 'del ' : 'de ') + text;
      return month ? capital(text) : text + ', solo el año';
    },
    shortDate({ year, month, day, decade, approx }) {
      if (decade) return (approx ? 'hacia la ' : '') + 'década de ' + decade;
      return (approx ? 'hacia ' : '') + [day, month && month.slice(0, 3), year].filter(Boolean).join(' ');
    },
  },
  en: {
    name: 'English',
    months: ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
    longDate({ year, month, day, decade, approx }) {
      if (decade) return approx ? `Around the ${decade}s` : `The ${decade}s`;
      const text = [day, month, year].filter(Boolean).join(' ');
      return approx ? 'Around ' + text : month ? text : text + ', year only';
    },
    shortDate({ year, month, day, decade, approx }) {
      if (decade) return (approx ? 'c. ' : '') + decade + 's';
      return (approx ? 'c. ' : '') + [day, month && month.slice(0, 3), year].filter(Boolean).join(' ');
    },
  },
};

const TEXTS = { en: {
  /* cabecera */
  'Revisar fotos': 'Review photos', 'Lote {id}': 'Batch {id}', 'Orden': 'Order', 'Orden de escaneo': 'Scan order', 'Escaneo': 'Scan',
  'Por fecha': 'By date', 'Fecha': 'Date', 'Filtrar': 'Filter', 'Filtro: {name}, {n}': 'Filter: {name}, {n}', 'Quitar el filtro': 'Clear the filter',
  'Ver solo': 'Show only', 'Todas': 'All', 'En «Por fecha»': 'In “By date”', 'Agrupar por evento': 'Group by event',
  'Elegir las {n}': 'Select all {n}', 'Fotos revisadas': 'Photos reviewed', '{n} de {total}': '{n} of {total}', 'revisadas': 'reviewed',
  'Tamaño de las miniaturas': 'Thumbnail size', 'Miniaturas': 'Thumbnails', 'Teclas': 'Keys', 'Menú': 'Menu',
  'Tema': 'Theme', 'Automático': 'Automatic', 'Claro': 'Light', 'Oscuro': 'Dark', 'Idioma': 'Language',



  /* filtros */
  'Sin revisar': 'Not reviewed', 'Sin fecha': 'No date', 'Sin lugar': 'No place', 'Lugar sin punto': 'Place without a point', 'Sin evento': 'No event', 'Sin personas': 'No people',
  'Con dudas': 'With doubts', 'Solo archivo': 'Archive only',
  /* grilla */
  'Línea de tiempo': 'Timeline', 's/f': 'n.d.', 'foto {n}': 'photo {n}', 'Foto {n}': 'Photo {n}', 'Dorso {n}': 'Back {n}',
  'solo archivo': 'archive only', 'revisada': 'reviewed', 'Revisada': 'Reviewed', 'Revisadas': 'Reviewed',
  'Elegir la foto {n}': 'Select photo {n}', 'duda': 'doubt', 'dudas': 'doubts', 'Solo archivo: no va al álbum': 'Archive only: not in the album',
 'Archivo': 'Archive', '¿{text}?': '{text}?',
  'Revisaste todo el lote.': 'You have reviewed the whole batch.', 'No queda ninguna foto con ese filtro.': 'No photos left with this filter.',
  'Fotos en orden de escaneo': 'Photos in scan order', 'Elegir las fotos de este evento': 'Select the photos of this event',
  'foto': 'photo', 'fotos': 'photos', 'elegida': 'selected', 'elegidas': 'selected', 'Abrir': 'Open', 'Editar juntas': 'Edit together', 'Soltar': 'Deselect',
  'Propuesta del lote': 'Batch suggestion', 'Para {photos} sin fecha.': 'For {photos} without a date.', 'Para {photos} sin evento.': 'For {photos} without an event.',
  'Aceptar': 'Accept', 'Corregir': 'Correct', 'Quitar': 'Remove', 'Ver cuáles': 'Show which',
  'Repartir el espacio entre la grilla y la foto': 'Share the space between the grid and the photo',
  'Repartir el espacio entre la foto y los datos': 'Share the space between the photo and its details',
  /* foto */
  'Foto y datos': 'Photo and details', 'Controles de la foto': 'Photo controls', 'Volver a la grilla': 'Back to the grid',
  'Volver a la grilla (Esc o A)': 'Back to the grid (Esc or A)', 'Anterior (←)': 'Previous (←)', 'Siguiente (→)': 'Next (→)',
  'Girar a la izquierda (Shift+R)': 'Rotate left (Shift+R)', 'Girar a la derecha (R)': 'Rotate right (R)', 'Marcar una cara (M)': 'Mark a face (M)',
  'Resaltar la escritura (C)': 'Enhance the writing (C)', 'Ver el frente (D)': 'Show the front (D)', 'Ver el dorso (D)': 'Show the back (D)',
  'Frente': 'Front', 'Dorso': 'Back', 'Agrandar (A)': 'Enlarge (A)', 'Soltar la selección (Esc)': 'Deselect (Esc)',
  'Revisada, pasar a la siguiente': 'Reviewed, go to the next', 'Volver a dejar sin revisar': 'Mark as not reviewed again',
  'Marcar como revisada y pasar a la siguiente (Enter)': 'Mark as reviewed and go to the next (Enter)',
  'Volver al frente': 'Back to the front', 'Ver el dorso': 'Show the back', '¿Quién es?': 'Who is this?',
  /* datos */
  'Personas': 'People', 'Lugar': 'Place', 'Evento': 'Event', 'Texto del dorso': 'Text on the back', 'Nota': 'Note', 'Origen': 'Origin',
  'En el álbum': 'In the album', '{n} de {total} en el álbum': '{n} of {total} in the album',
  'Siempre se archiva; acá se elige si va al álbum (X)': 'It is always archived; choose here if it goes in the album (X)',
  'Archivar el dorso': 'Archive the back', 'Guardar el dorso junto a la foto': 'Keep the back together with the photo',

  'Dudas de Claude': 'Claude’s doubts',

  'Volver a abrir': 'Reopen', 'Dar por resuelta': 'Mark as settled', 'No cambia ningún dato. Se puede volver a abrir.': 'Changes no data. It can be reopened.',
  'Ver {n}': 'Show {n}', 'Ocultar {n}': 'Hide {n}', 'resuelta': 'settled', 'resueltas': 'settled',
  'Elegir las {n} fotos con este mismo dato': 'Select the {n} photos with this same value', 'Agregar': 'Add',
  'Quitar a {name}': 'Remove {name}', 'Quitar a {name} de todas': 'Remove {name} from all', 'Agregar una persona': 'Add a person',

  'Está en {n} de {total}. Un clic lo pone en todas.': 'In {n} of {total}. Click to set it in all.',
  'Poner otro valor en las {n}': 'Set another value in all {n}', 'Otro para todas': 'Another for all',
  '{n} fotos elegidas': '{n} photos selected', 'Lo que cambies se aplica a todas.': 'What you change applies to all of them.', 'Sacar la foto {n}': 'Take out photo {n}',
  'Elegí una foto para verla, o apretá Enter para empezar.': 'Choose a photo to see it, or press Enter to start.',
  /* ventanas */
  'Guardar': 'Save', 'Cancelar': 'Cancel', 'Cerrar': 'Close', 'Deshacer': 'Undo', 'Agregar a «{name}»': 'Add “{name}”', 'Agregar persona': 'Add person',
  'Nombre': 'First name', 'Apellido': 'Last name', 'Apodo': 'Nickname', 'Nombre o apodo': 'Name or nickname',
  'Agregar a las {n}': 'Add to all {n}', '¿Quién está?': 'Who is in it?', 'Ahora: {name}': 'Now: {name}', 'Quitar la marca': 'Remove the mark', 'Ignorar': 'Ignore',
  'está en esta foto': 'is in this photo', 'nombrada en el dorso': 'named on the back', 'aparece con estas personas': 'appears with these people',
  'Escribí o elegí un lugar': 'Type or choose a place', 'Escribí o elegí un evento': 'Type or choose an event', 'De quién eran las fotos': 'Whose photos these were',
  'Revisá el año: van cuatro números.': 'Check the year: it needs four digits.', 'Falta el mes.': 'The month is missing.', 'Ese día no existe.': 'That day does not exist.',
  'Día': 'Day', 'Mes': 'Month', 'Año': 'Year', 'Aproximada': 'Approximate', 'Es la década': 'It is the decade', 'Ctrl+Enter guarda': 'Ctrl+Enter saves',

  /* mapa */
  'Buscar en el mapa': 'Find on the map', 'Punto en el mapa': 'Point on the map', 'Buscar': 'Search', 'Buscando…': 'Searching…',
  'Texto para buscar': 'Words to search for', 'Lugares encontrados': 'Places found', 'Punto elegido': 'Chosen point',
  'Tocá el mapa o arrastrá el punto.': 'Tap the map or drag the point.',
  'No se encontró nada. Podés tocar el mapa para marcar el punto a mano.': 'Nothing found. You can tap the map to set the point by hand.',
  'No se pudo buscar. Revisá la conexión; el punto se puede marcar a mano.': 'Could not search. Check the connection; the point can be set by hand.',
  'No se puede cargar el mapa. Revisá la conexión.': 'The map cannot be loaded. Check the connection.',
  'Hay coordenadas escritas a mano que no se entienden. Aceptar las reemplaza.': 'There are hand-written coordinates that cannot be read. Accept replaces them.',
  'Punto guardado en {photos}': 'Point saved in {photos}', 'Punto quitado en {photos}': 'Point removed from {photos}',
  /* teclas */
  'Inicio / Fin': 'Home / End', 'Shift+flechas': 'Shift+arrows', 'Ctrl+flechas, Espacio': 'Ctrl+arrows, Space',
  'Revisada, y pasar a la siguiente': 'Reviewed, and go to the next', 'Moverse': 'Move', 'Primera / última': 'First / last',
  'Fecha, personas, lugar, evento': 'Date, people, place, event', 'Texto del dorso, nota, origen': 'Text on the back, note, origin',
  'Álbum o solo archivo': 'Album or archive only', 'Dorso / frente': 'Back / front', 'Resaltar la escritura del dorso': 'Enhance the writing on the back',
  'Girar a la derecha / izquierda': 'Rotate right / left', 'Marcar una cara': 'Mark a face', 'Agrandar o volver': 'Enlarge or go back',
  'Elegir varias seguidas': 'Select several in a row', 'Elegir salteadas': 'Select separate ones', 'Elegir todas': 'Select all',
  'Deshacer / rehacer': 'Undo / redo', 'Cerrar o soltar': 'Close or deselect',
  /* avisos */
  'General': 'General', 'ya está en la lista': 'already in the list',
  'Los cambios se guardan solos en batch.yaml.': 'Changes are saved automatically into batch.yaml.',
  'Guardado': 'Saved', 'Guardando…': 'Saving…', 'No se pudo guardar': 'Could not save', 'No se pudo guardar: {why}': 'Could not save: {why}',
  'El archivo cambió en el disco': 'The file changed on disk',
  'No se guardó nada encima. Recargá para ver esos cambios; lo que falta guardar se pierde.': 'Nothing was overwritten. Reload to see those changes; what is not saved yet is lost.',
  '{text} en {n} fotos': '{text} in {n} photos', 'Se deshizo: {text}': 'Undone: {text}', 'Se rehizo: {text}': 'Redone: {text}',
  'No hay nada para deshacer': 'Nothing to undo', 'No hay nada para rehacer': 'Nothing to redo',
  'Fecha guardada': 'Date saved', 'Fecha quitada': 'Date removed', '{field}: guardado': '{field}: saved', '{field}: quitado': '{field}: removed',
  'Giro aplicado': 'Rotated', 'Se agregó a {name}': '{name} added', 'Se quitó a {name}': '{name} removed', 'Es {name}': 'This is {name}',
  'Marca quitada': 'Mark removed', 'Cara marcada': 'Face marked', 'Propuesta quitada': 'Suggestion removed',
  'Duda resuelta': 'Doubt settled', 'Duda abierta otra vez': 'Doubt reopened', 'El dorso se archiva': 'The back is archived', 'El dorso no se archiva': 'The back is not archived',


  'No quedan más en esta vista. Faltan revisar {n}.': 'No more in this view. {n} left to review.',


  'Recargar': 'Reload', 'Seguir acá': 'Continue here',
} };

/* El del navegador, si está; si no, inglés. Se cambia en el menú. */
const browserLanguage = () => (navigator.languages || [navigator.language]).map(x => x.slice(0, 2)).find(x => LANGUAGES[x]) || 'en';
const currentLanguage = () => LANGUAGES[ui.language] ? ui.language : browserLanguage();

function tr(text, values = {}) {
  const found = TEXTS[currentLanguage()]?.[text] ?? text;
  return found.replace(/\{(\w+)\}/g, (all, key) => key in values ? values[key] : all);
}
const plural = (n, one, many) => n + ' ' + tr(n === 1 ? one : many);

/* Los textos fijos de index.html. */
function applyLanguage() {
  document.documentElement.lang = currentLanguage();
  document.title = tr('Revisar fotos');
  for (const el of document.querySelectorAll('[data-label]')) el.setAttribute('aria-label', tr(el.dataset.label));
}
