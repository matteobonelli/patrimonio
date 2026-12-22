/* Collegamento al server, navigazione, avvisi ed eliminazioni con «Annulla». Parte dell'oggetto dell'applicazione: vedi app.js. */

import { SCADENZA_COLLEGAMENTO } from './costanti.js'
import { api } from './server.js'
import { nextTick } from 'vue'
import { collegaFlusso, ricaricaDati, riceviDati, aggiornaPrezzi } from './collegamento.js'

export const sezioneCollegamento = {

    /* Il lavoro vero sta in web-src/src/logica/collegamento.js; qui restano i nomi che il resto dell'app già usa. */
    collega() { collegaFlusso(this); },
    ricarica() { return ricaricaDati(this); },
    ricevi(nuovi) { riceviDati(this, nuovi); },

    get vecchio() {
      return this.caricato && this.orologio - this.ultimoArrivo > SCADENZA_COLLEGAMENTO;
    },

    vai(vista) {
      this.vista = vista;
      history.replaceState(null, '', '#' + vista);
      window.scrollTo(0, 0);
      if (vista === 'liquidita') this.caricaMovimenti();
      if (vista === 'investimenti') { this.chiudiPosizione(); if (!this.rendimento) this.caricaRendimento(); }
      if (['cruscotto', 'movimenti', 'ribilanciamento', 'strumenti', 'storico', 'quotazioni', 'comparti', 'archivio'].includes(vista)) this.v2Carica(vista);
      this.menuAperto = false;
    },

    aggiornaOra() { return aggiornaPrezzi(this); },

    /** Messaggio a comparsa; `azione` = { etichetta, fai } aggiunge un pulsante (es. «Annulla»). */
    avvisa(testo, tipo = '', azione = null) {
      const id = Date.now() + Math.random();
      this.toasts.push({ id, testo, tipo, azione });
      setTimeout(() => this.togliAvviso(id), azione ? 8000 : tipo === 'errore' ? 7000 : 3500);
    },
    togliAvviso(id) {
      this.toasts = this.toasts.filter((t) => t.id !== id);
    },
    async azioneAvviso(t) {
      this.togliAvviso(t.id);
      await t.azione.fai();
    },

    /**
     * Elimina una riga che si può rimettere (movimento, operazione, prezzo, promemoria).
     * Se il server sa annullare non chiede conferma: elimina e offre «Annulla».
     * Con un server non ancora riavviato resta la conferma di prima.
     */
    eliminaRiga(titolo, testo, percorso, messaggio) {
      if (!this.dati.annulla_eliminazioni) {
        this.chiedi(titolo, testo + ' Non si può annullare.', async () => {
          await api('DELETE', percorso);
          this.avvisa(messaggio);
        });
        return;
      }
      return this.eliminaSubito(percorso, messaggio);
    },
    async eliminaSubito(percorso, messaggio) {
      if (this.occupato) return;
      this.occupato = true;
      try {
        const esito = await api('DELETE', percorso);
        await this.ricarica();
        this.avvisa(messaggio, '', esito.annulla
          ? { etichetta: 'Annulla', fai: () => this.annullaEliminazione(esito.annulla) } : null);
      } catch (e) {
        this.avvisa(e.message, 'errore');
      } finally {
        this.occupato = false;
      }
    },
    async annullaEliminazione(chiave) {
      try {
        await api('POST', '/annulla/' + chiave, {});
        await this.ricarica();
        this.avvisa('Eliminazione annullata');
      } catch (e) {
        this.avvisa(e.message, 'errore');
      }
    },
};
