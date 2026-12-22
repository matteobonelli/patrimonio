// Direttive di fuoco per le finestre.
// v-autofocus: fuoco sul campo quando la finestra si apre (v-autofocus="false" non sposta il fuoco).
// v-autofocus-seleziona: fuoco e testo selezionato.
import { nextTick } from 'vue'

export const vAutofocus = { mounted: (el, legame) => { if (legame.value !== false) nextTick(() => el.focus()) } }
export const vAutofocusSeleziona = { mounted: (el) => nextTick(() => { el.focus(); el.select() }) }
