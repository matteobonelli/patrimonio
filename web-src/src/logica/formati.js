/* Formati italiani, modalità riservata e lettura dei numeri scritti dall'utente.
   Le funzioni di questo file si usano in Vue con `import { euro } from '../logica/formati.js'`;
   Le usano anche le funzioni di logica/ e i grafici. */

import { reactive } from 'vue'

/* ================================================================ formati italiani */

const _formati = new Map();
function formatoNumero(minimo, massimo) {
  const chiave = minimo + '-' + massimo;
  if (!_formati.has(chiave)) {
    _formati.set(chiave, new Intl.NumberFormat('it-IT', {
      minimumFractionDigits: minimo, maximumFractionDigits: massimo, useGrouping: 'always',
      signDisplay: 'negative', // niente «-0» (asse dei grafici, importi arrotondati a zero)
    }));
  }
  return _formati.get(chiave);
}

/** Numero in formato italiano: 1.234,56 */
export function num(valore, massimo = 2, minimo = 0) {
  if (valore == null || valore === '') return '—';
  const n = Number(valore);
  if (!isFinite(n)) return '—';
  return formatoNumero(Math.min(minimo, massimo), massimo).format(n);
}

/* Modalità riservata: importi e quantità diventano «••••». Lo stato è reattivo (Vue), così
   ogni testo che passa da queste funzioni si aggiorna da solo quando la modalità cambia.
   Prezzi di mercato, percentuali e date restano visibili: da soli non rivelano il patrimonio. */
const MASCHERA = '••••';
export function leggiRiservato() {
  try { return localStorage.getItem('riservato') === '1'; } catch (e) { return false; }
}
const privacy = reactive({ riservato: leggiRiservato() });

/** La modalità riservata è attiva? */
export function riservatoOra() { return privacy.riservato; }

/** Attiva o disattiva la modalità riservata (e la ricorda per la prossima volta). */
export function impostaRiservato(attivo) {
  privacy.riservato = attivo;
  try { localStorage.setItem('riservato', attivo ? '1' : '0'); } catch (e) { /* non indispensabile */ }
}

/** Quantità posseduta (nascosta in modalità riservata). */
export function quantita(valore, massimo = 8) {
  if (privacy.riservato && valore != null && valore !== '') return MASCHERA;
  return num(valore, massimo);
}

export function euro(valore, decimali = 2) {
  if (valore == null) return '—';
  if (privacy.riservato) return MASCHERA + ' €';
  let n = Number(valore);
  if (Math.abs(n) < 0.005) n = 0;
  return formatoNumero(decimali, decimali).format(n) + ' €';
}

/** Importo con segno esplicito: +1.234,56 € oppure −1.234,56 € */
export function euroSegno(valore) {
  if (valore == null) return '—';
  if (privacy.riservato) {
    const v = Number(valore);         // il segno resta: dice se è entrata o uscita, non quanto
    return (v >= 0.005 ? '+' : v <= -0.005 ? '−' : '') + MASCHERA + ' €';
  }
  const n = Math.abs(Number(valore)) < 0.005 ? 0 : Number(valore);
  return (n > 0 ? '+' : n < 0 ? '−' : '') + formatoNumero(2, 2).format(Math.abs(n)) + ' €';
}

export function pct(valore) {
  if (valore == null) return '';
  const n = Math.abs(Number(valore)) < 0.005 ? 0 : Number(valore);
  return (n > 0 ? '+' : n < 0 ? '−' : '') + formatoNumero(2, 2).format(Math.abs(n)) + '%';
}

export function segno(valore) {
  if (valore == null || Math.abs(Number(valore)) < 0.005) return '';
  return Number(valore) > 0 ? 'su' : 'giu';
}

export function freccia(valore) {
  if (valore == null || Math.abs(Number(valore)) < 0.005) return '';
  return Number(valore) > 0 ? '▲' : '▼';
}

/** Prezzo con la sua unità: euro, altra valuta oppure percentuale del nominale. */
export function prezzoTesto(valore, pos, valuta) {
  if (valore == null || valore === '') return '—';
  const n = Number(valore);
  const assoluto = Math.abs(n);
  const massimo = assoluto >= 1000 ? 2 : assoluto >= 1 ? 4 : 8;
  const testo = num(n, massimo, 2);
  if (pos && pos.quotazione === 'percentuale') return testo + '%';
  const v = valuta || (pos && pos.valuta) || 'EUR';
  return testo + ' ' + (v === 'EUR' ? '€' : v);
}

/** aaaa-mm-gg -> gg/mm/aaaa */
export function dataIt(testo) {
  if (!testo) return '';
  const [a, m, g] = String(testo).slice(0, 10).split('-');
  return `${g}/${m}/${a}`;
}

export function giornoLocale(istante) {
  const d = new Date(istante);
  const due = (x) => String(x).padStart(2, '0');
  return `${d.getFullYear()}-${due(d.getMonth() + 1)}-${due(d.getDate())}`;
}

export function oraIt(istante, secondi = false) {
  if (!istante) return '—';
  const opzioni = { hour: '2-digit', minute: '2-digit' };
  if (secondi) opzioni.second = '2-digit';
  return new Date(istante).toLocaleTimeString('it-IT', opzioni);
}

export function dataOra(istante) {
  return istante ? dataIt(giornoLocale(istante)) + ' ' + oraIt(istante) : '';
}

/** Legge un numero scritto dall'utente; restituisce la forma con il punto, '' se vuoto, null se non valido.
 *  Con la virgola i punti sono separatori delle migliaia; senza virgola un punto solo è il decimale. */
export function leggiNumero(valore) {
  let t = String(valore ?? '').trim().replace(/[\s  €%]/g, '').replace('−', '-');
  if (!t) return '';
  if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.');
  else if ((t.match(/\./g) || []).length > 1) t = t.replace(/\./g, '');
  return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(t) ? t : null;
}

export function numeroDa(valore, etichetta, obbligatorio = true) {
  const t = leggiNumero(valore);
  if (t === null) throw new Error(`${etichetta}: «${valore}» non è un numero valido`);
  if (t === '' && obbligatorio) throw new Error(`${etichetta}: valore mancante`);
  return t;
}

/** Valore per un campo di testo: virgola decimale e nessun separatore delle migliaia (mai ambiguo). */
export function campo(valore) {
  if (valore == null || valore === '') return '';
  return String(valore).replace('.', ',');
}

/** Riscrive il campo dopo la digitazione, così si vede come è stato interpretato. */
export function sistema(valore, decimali) {
  const t = leggiNumero(valore);
  if (!t) return valore;
  const n = Number(t);
  return isFinite(n) ? n.toFixed(decimali).replace('.', ',') : valore;
}
