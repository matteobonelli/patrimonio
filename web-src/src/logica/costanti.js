/* Dati di partenza e nomi condivisi. */

import { giornoLocale } from './formati.js'

/* =============================================================== dati di partenza */

export const DATI_VUOTI = {
  ora: null, oggi: giornoLocale(Date.now()), totale: 0, liquidita: 0, investimenti: 0, variazione_oggi: 0,
  costo_investimenti: 0, guadagno_investimenti: 0, guadagno_investimenti_pct: null, realizzato_investimenti: 0,
  variazioni_periodo: [],
  variazione_oggi_pct: null, parziale: false, dati_vecchi: false, senza_prezzo: [], in_ritardo: [],
  ripartizione: [], conti: [], posizioni: [], cambi: {}, avvisi: [], revisione: -1,
  per_paese: [], per_settore: [],
  mercato: { aperto: false }, chiavi: {}, frequenze: { azioni: 60, europa: 300, cripto: 60, cripto_coingecko: 300, cambi: 300 },
  ricostruzione: { stato: 'in_attesa' }, copie: null, copia_esterna: null, annulla_eliminazioni: false, ultimo_aggiornamento: null, rete_locale: false,
};
export const POSIZIONE_VUOTA = {
  id: 0, nome: '', sigla: '', isin: '', classe: 'azione', fonte: 'manuale', borsa: '', valuta: 'EUR',
  quotazione: 'unita', quantita: 0, chiusa: true, stato: 'non_disponibile', realizzato_eur: 0,
};
export const DETTAGLIO_VUOTO = { strumento: null, operazioni: [], prezzi_manuali: [] };
export const NOMI_CLASSE = { azione: 'Azione', etf: 'ETF', cripto: 'Cripto', obbligazione: 'Obbligazione' };
export const RUOLI = { nucleo: 'Nucleo', emergenza: 'Emergenza', lungo_termine: 'Lungo termine', satellite: 'Satellite', obbligazioni: 'Obbligazioni', cripto: 'Cripto' };
/** Nome di un controllo in minuscolo ma con le sigle in maiuscolo: «debito netto su EBITDA», non «…su ebitda». */
export function minuscoloSigle(testo) {
  return String(testo).toLowerCase().replace(/(ebitda|roic|sbc|eps|fcf)/g, (m) => m.toUpperCase());
}
/** Elemento che aveva il fuoco prima di aprire un modulo (fuori dallo stato dell'app: è un nodo DOM). */
export const fuoco = { prima: null };

/** Ripetizioni dei promemoria (valore della colonna `ripeti`). */
export const RIPETIZIONI = {
  mensile: { nome: 'Ogni mese', prossimo: 'al prossimo mese' },
  trimestrale: { nome: 'Ogni 3 mesi', prossimo: 'tra 3 mesi' },
  annuale: { nome: 'Ogni anno', prossimo: 'al prossimo anno' },
};
export const NOMI_STATO_LIMITE ={ ok: 'OK', vicino: 'vicino', superato: 'superato' };
export const ISIN = /^[A-Z]{2}[A-Z0-9]{9}[0-9]$/;
export const SCADENZA_COLLEGAMENTO = 150000;     // senza notizie dal server per 150 secondi: dati non più attuali
