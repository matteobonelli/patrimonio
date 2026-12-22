/* L'app: lo stato di partenza più le sezioni dei file di questa cartella, composte in un solo oggetto reattivo (Vue).
   Ogni file `sezione...` aggiunge le sue funzioni: dentro, `this` è questo oggetto, quindi `this.dati`,
   `this.modale`... sono lo stato e le schermate lo leggono come `app.dati`. */
import { reactive } from 'vue'
import { num, euro, euroSegno, pct, segno, freccia, dataIt, dataOra, sistema, oraIt, prezzoTesto } from './formati.js'
import { DATI_VUOTI, DETTAGLIO_VUOTO, RUOLI, RIPETIZIONI } from './costanti.js'
import { sezioneAvvio } from './avvio.js'
import { sezioneSicurezza } from './sicurezza.js'
import { sezioneCollegamento } from './navigazione.js'
import { sezioneTesti } from './testi.js'
import { sezionePosizioni } from './posizioni.js'
import { sezioneAndamento } from './andamento.js'
import { sezionePanoramica } from './panoramica.js'
import { sezioneModuli } from './moduli.js'
import { sezioneConti } from './conti.js'
import { sezioneOperazioni } from './operazioni.js'
import { sezioneCsv } from './csv.js'
import { sezioneExtra } from './extra.js'
import { sezioneContabilita, statoV2 } from './contabilita.js'

function statoApp() {
  return {
    // formati disponibili nella pagina
    num, euro, euroSegno, pct, segno, freccia, dataIt, dataOra, sistema,
    ora: oraIt,
    prezzo: prezzoTesto,

    sezioni: [
      { id: 'cruscotto', nome: 'Dashboard', icona: 'i-casa' },
      { id: 'movimenti', nome: 'Movimenti', icona: 'i-scambio' },
      { id: 'ribilanciamento', nome: 'Ribilanciamento', icona: 'i-regole' },
      { id: 'strumenti', nome: 'Strumenti', icona: 'i-grafico' },
      { id: 'storico', nome: 'Storico', icona: 'i-grafico' },
      { id: 'quotazioni', nome: 'Quotazioni', icona: 'i-aggiorna' },
      { id: 'comparti', nome: 'Comparti', icona: 'i-analisi' },
      { id: 'archivio', nome: 'Archivio', icona: 'i-dati' },
      { id: 'liquidita', nome: 'Conti', icona: 'i-conti' },
      { id: 'investimenti', nome: 'Investimenti', breve: 'Posizioni', icona: 'i-grafico' },
      { id: 'controllo', nome: 'Controllo', icona: 'i-regole' },
      { id: 'dati', nome: 'Dati', icona: 'i-dati' },
    ],
    // Menu della versione 27 (barra laterale): le sezioni della contabilità per comparti; le schermate di prima in «Altro».
    menuV2: [
      { id: 'cruscotto', nome: 'Dashboard', icona: 'i-casa', contiene: ['cruscotto'] },
      { id: 'movimenti', nome: 'Movimenti', icona: 'i-scambio', contiene: ['movimenti'] },
      { id: 'ribilanciamento', nome: 'Ribilanciamento', breve: 'Ribilancio', icona: 'i-regole', contiene: ['ribilanciamento'] },
      // voci con «schede»: raggruppano più schermate, scelte con la fila di schede in cima (vedi gruppoVista)
      { id: 'strumenti', nome: 'Strumenti', icona: 'i-grafico', contiene: ['strumenti', 'storico', 'quotazioni', 'investimenti', 'controllo'],
        schede: [{ valore: 'strumenti', testo: 'In portafoglio' }, { valore: 'storico', testo: 'Storico' }, { valore: 'quotazioni', testo: 'Quotazioni' }, { valore: 'controllo', testo: 'Controllo azioni' }] },
      { id: 'liquidita', nome: 'Conti e impostazioni', breve: 'Conti', icona: 'i-conti', contiene: ['liquidita', 'comparti', 'archivio', 'dati'],
        schede: [{ valore: 'liquidita', testo: 'Conti' }, { valore: 'comparti', testo: 'Comparti' }, { valore: 'archivio', testo: 'Archivio' }, { valore: 'dati', testo: 'Dati' }] },
    ],
    /** La voce di menu a schede che contiene la schermata aperta (solo se è una delle sue schede). */
    get gruppoVista() {
      return this.v2.attivo ? this.menuV2.find(m => m.schede && m.schede.some(s => s.valore === this.vista)) || null : null;
    },
    // Home classica, Investimenti e Analisi sono uscite dal menu (doppioni della Dashboard): la scheda di una posizione
    // si apre da Strumenti o dalla Dashboard, «Paesi e settori» è nella Dashboard.
    // Il Controllo è sotto Titoli e nella scheda di ogni azione: «Altro» oggi è vuoto (e non si mostra).
    menuAltro: [],
    controlloRichiesto: null,     // id dell'azione da aprire nel Controllo (lo legge Controllo.vue)
    apriControllo(id) { this.controlloRichiesto = id; this.vai('controllo'); },
    get menuAttivo() { return this.menuV2; },
    get breviBasso() {
      // barra in basso del telefono: le cinque sezioni (nascondi gli importi sta nella testata)
      return this.menuV2;
    },
    menuAperto: false,
    voceMenuAttiva(m) { return m.contiene.includes(this.vista); },
    apriVoceMenu(m) { this.vai(m.id); },
    ruoli: RUOLI,
    periodi: [{ id: '1m', nome: '1M' }, { id: '6m', nome: '6M' }, { id: '1a', nome: '1A' }, { id: 'tutto', nome: 'Tutto' }],
    ordini: [{ id: 'valore', nome: 'Valore' }, { id: 'rendimento', nome: 'Rendimento' }, { id: 'oggi', nome: 'Oggi' }, { id: 'nome', nome: 'Nome' }],
    insiemi: [
      { id: 'conti', nome: 'Conti', descrizione: 'Nome e tipo di ogni conto' },
      { id: 'movimenti', nome: 'Movimenti', descrizione: 'Entrate, uscite, rettifiche e saldi iniziali' },
      { id: 'operazioni', nome: 'Operazioni sugli investimenti', descrizione: 'Acquisti e vendite, con i dati dello strumento' },
      { id: 'storico', nome: 'Storico del patrimonio', descrizione: 'Un valore al giorno' },
      { id: 'prezzi_manuali', nome: 'Prezzi manuali', descrizione: 'I prezzi inseriti a mano per obbligazioni e altri strumenti' },
    ],
    tipiConto: { conto_corrente: 'Conto corrente', contanti: 'Contanti', conto_deposito: 'Conto deposito', prepagata: 'Carta prepagata' },
    classi: { azione: 'Azione', etf: 'ETF', cripto: 'Cripto', obbligazione: 'Obbligazione' },
    valute: ['EUR', 'USD', 'GBP', 'CHF', 'JPY', 'CAD', 'AUD', 'SEK', 'NOK', 'DKK', 'PLN'],
    RIPETIZIONI,
    nomiMovimento: { entrata: 'Entrata', uscita: 'Uscita', rettifica: 'Rettifica', saldo_iniziale: 'Saldo iniziale',
                     trasferimento: 'Trasferimento', investimento: 'Investimento' },

    vista: 'cruscotto',
    dati: DATI_VUOTI,
    caricato: false,
    erroreAvvio: '',
    collegato: true,
    ultimoArrivo: 0,
    orologio: Date.now(),
    aggiornando: false,
    tema: 'auto',

    ordine: 'valore',
    ordineInverso: false,
    periodo: '1m',
    accessoRichiesto: false,
    accessoPassword: '',
    accessoErrore: '',
    accessoOccupato: false,
    vistaAndamento: 'totale',
    mesi: [],
    rendimento: null,
    storicoPunti: -1,
    riepilogoPeriodo: '',

    movimenti: [],
    movimentiTotali: 0,
    categorie: [],
    filtroConto: '',

    dettaglioId: null,
    dettaglio: DETTAGLIO_VUOTO,


    v2: statoV2(),

    modale: null,
    conferma: null,
    erroreModulo: '',
    occupato: false,
    toasts: [],
  };
}

/** Unisce le sezioni all'oggetto di base conservando i getter (con lo spread diventerebbero valori fissi). */
function componi(base, ...parti) {
  for (const parte of parti) Object.defineProperties(base, Object.getOwnPropertyDescriptors(parte));
  return base;
}

/** Scorciatoie per le schermate: pezzi dei dati che servono spesso. */
const scorciatoie = {
  get conti() { return this.dati.conti || []; },
  get liquidita() { return this.dati.liquidita; },
  get datiPrezzo() { return this.andamento.dati; },
};

export const app = reactive(componi(statoApp(), sezioneAvvio, sezioneSicurezza, sezioneCollegamento, sezioneTesti, sezionePosizioni, sezioneAndamento, sezionePanoramica, sezioneModuli, sezioneConti, sezioneOperazioni, sezioneCsv, sezioneExtra, sezioneContabilita, scorciatoie));
