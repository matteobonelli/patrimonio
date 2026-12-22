// Collegamento con il server: legge la panoramica, resta in ascolto degli aggiornamenti in tempo reale
// (EventSource) e richiede l'aggiornamento dei prezzi.
// Ogni funzione riceve `app`, lo stato dell'app (app.dati, app.caricato…, vedi logica/app.js).

import { api } from './server.js'
import { nextTick } from 'vue'

const SCADENZA_SILENZIO = 90000        // senza notizie dal server per 90 secondi si prova con una richiesta normale
/** Tornando sulla finestra si ricarica solo se gli ultimi dati hanno più di 30 secondi: evita le richieste doppie
 *  all'apertura, quando il browser segnala subito che la pagina è visibile. */
export const RINFRESCO_MINIMO = 30000

/** Si mette in ascolto del flusso continuo del server; se cade, riprova da solo. */
export function collegaFlusso(app) {
  if (app.accessoRichiesto) return
  const flusso = new EventSource('/api/eventi')
  flusso.onopen = () => {
    if (!app.collegato) ricaricaDati(app)
    app.collegato = true
  }
  flusso.onmessage = (evento) => riceviDati(app, JSON.parse(evento.data))
  flusso.onerror = () => {
    app.collegato = false
    if (flusso.readyState === EventSource.CLOSED) setTimeout(() => collegaFlusso(app), 5000)
  }
}

/** Chiede al server la panoramica con una richiesta normale. */
export async function ricaricaDati(app) {
  if (app.accessoRichiesto) return
  try {
    riceviDati(app, await api('GET', '/panoramica'))
    app.erroreAvvio = ''
  } catch (e) {
    if (!app.caricato) app.erroreAvvio = e.message + ' Riprovo tra poco.'
  }
}

/** Mette i dati arrivati al posto dei vecchi e avvisa chi deve reagire (scheda aperta, movimenti, grafici). */
export function riceviDati(app, nuovi) {
  const modificati = nuovi.revisione !== app.dati.revisione
  // Se il server non manda le ripartizioni per paese e settore, l'interfaccia regge con gli elenchi vuoti.
  app.dati = { per_paese: [], per_settore: [], ...nuovi }
  app.ultimoArrivo = app.orologio = Date.now()
  app.caricato = true
  app.aggiornando = false
  if (app.dettaglioId && !nuovi.posizioni.some((p) => p.id === app.dettaglioId)) app.chiudiPosizione()
  if (modificati) {
    if (app.vista === 'liquidita') app.caricaMovimenti()
    if (app.dettaglioId) { app.caricaDettaglio(); app.caricaAndamento() }       // stop o carico possono essere cambiati
    if (app.v2 && app.v2.attivo) app.v2Aggiorna()                                // schermate della contabilità per comparti
  }
  app.profiliAutomatici()
}

/** Primo caricamento, poi ascolto continuo; l'orologio controlla che le notizie arrivino ancora. */
export async function avviaCollegamento(app) {
  await ricaricaDati(app)
  collegaFlusso(app)
  setInterval(() => {
    app.orologio = Date.now()
    if (app.orologio - app.ultimoArrivo > SCADENZA_SILENZIO) ricaricaDati(app)
  }, 10000)
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) return
    app.orologio = Date.now()
    if (app.orologio - app.ultimoArrivo > RINFRESCO_MINIMO) ricaricaDati(app)
  })
  if (app.vista === 'liquidita') app.caricaMovimenti()
}

/** «Aggiorna adesso»: chiede al server di rileggere i prezzi. */
export async function aggiornaPrezzi(app) {
  if (app.aggiornando) return
  app.aggiornando = true
  setTimeout(() => { app.aggiornando = false }, 15000)
  try {
    const esito = await api('POST', '/aggiorna', {})
    if (!esito.avviato) {
      app.aggiornando = false
      app.avvisa('Prezzi aggiornati da pochi secondi: riprova tra poco.')
    }
  } catch (e) {
    app.aggiornando = false
    app.avvisa(e.message, 'errore')
  }
}
