/* Controllo del titolo: lettura della scheda dal server e modo di scrivere i valori.
   Qui non c'è niente di grafico: le pagine sono in componenti/Controllo.vue e componenti/controllo/. */

import { reactive } from 'vue'
import { num } from './formati.js'
import { api } from './server.js'

/** La valuta della scheda aperta (i bilanci SEC sono in dollari, quelli di Yahoo nella valuta della società). La imposta la
 *  pagina quando arriva una scheda; un server vecchio non la manda e allora restano i dollari. */
export const valutaScheda = reactive({ codice: 'USD' })
const SIMBOLI = { USD: '$', EUR: '€', GBP: '£', JPY: '¥', CNY: '¥' }
/** Il simbolo (o la sigla) della valuta della scheda aperta: «$», «€», «CHF». */
export const simboloValuta = () => SIMBOLI[valutaScheda.codice] || valutaScheda.codice

/** La scheda di controllo di un titolo (sei passi), calcolata dal server. */
export function leggiControllo(strumentoId, conComparabili = false, segnale) {
  return api('GET', '/controllo/' + strumentoId + (conComparabili ? '?comparabili=1' : ''), undefined, segnale)
}

/** La scheda di un'azione USA che non è nel portafoglio, cercata per sigla. `prova` ha il margine da provare (non si salva). */
export function leggiControlloSigla(sigla, prova = {}, conComparabili = false, segnale) {
  const chiavi = Object.entries(prova).filter(([, v]) => v !== '' && v != null)
  if (conComparabili) chiavi.push(['comparabili', 1])
  const query = chiavi.length ? '?' + chiavi.map(([k, v]) => k + '=' + encodeURIComponent(v)).join('&') : ''
  return api('GET', '/controllo/sigla/' + encodeURIComponent(sigla) + query, undefined, segnale)
}

/** Salva il margine netto futuro scelto per il valore equo di un titolo in perdita (vuoto = nessuna scelta). */
export function salvaScelte(strumentoId, scelte) {
  return api('PUT', '/controllo/' + strumentoId + '/scelte', scelte)
}

/** Di quanto il prezzo sta sopra o sotto un riferimento: «15% sopra», «8% sotto», «in linea». */
export function scriviDistanza(pct) {
  if (pct == null) return '—'
  if (Math.abs(pct) < 0.5) return 'in linea col prezzo'
  return num(Math.abs(pct), 0) + '% ' + (pct > 0 ? 'sopra' : 'sotto')
}

/** Una frase per l'utente quando la lettura non riesce. */
export function messaggioErrore(errore) {
  // Il server vecchio (avviato prima di questa funzione) risponde 404: basta riavviarlo.
  if (errore && errore.stato === 404) return 'Per usare il controllo riavvia l\'app (chiudi la finestra nera e riapri avvia.bat).'
  return (errore && errore.message) || 'Non riesco a leggere i dati del titolo.'
}

/** Importi in forma breve, nella valuta della scheda: 1,20 mld $ · 345 mln € · 12.000 CHF */
function dollari(valore) {
  const n = Number(valore)
  const grande = Math.abs(n)
  const m = simboloValuta()
  if (grande >= 1e9) return num(n / 1e9, 2, 2) + ' mld ' + m
  if (grande >= 1e6) return num(n / 1e6, grande >= 1e8 ? 0 : 1, 0) + ' mln ' + m
  return num(n, 0) + ' ' + m
}

/** Il valore di una voce, scritto come va letto (il «tipo» lo decide il server). */
export function scriviValore(voce) {
  const v = voce.valore
  if (v == null || v === '') return '—'
  switch (voce.tipo) {
    case 'dollari': return dollari(v)
    case 'dollari_azione': return num(v, 2, 2) + ' ' + simboloValuta()
    case 'percentuale': return num(v, 1, 1) + '%'
    case 'crescita': return (v > 0 ? '+' : v < 0 ? '−' : '') + num(Math.abs(v), 1, 1) + '%'
    case 'punti': return (v > 0 ? '+' : v < 0 ? '−' : '') + num(Math.abs(v), 1, 1) + ' punti'
    case 'volte': return num(v, 1, 1) + '×'
    case 'numero': return Math.abs(v) >= 1e6 ? num(v / 1e6, 1, 0) + ' mln' : num(v, 0)
    default: return String(v)
  }
}

/** Il nome del tono per chi non vede i colori (si legge accanto al valore). */
export function nomeTono(tono) {
  return { buono: 'in linea', attenzione: 'da guardare', manca: 'dato mancante' }[tono] || ''
}
