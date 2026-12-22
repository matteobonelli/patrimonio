/* Andamento del prezzo di una posizione: grafico nel dettaglio con medie a 50 e 200 giorni e i livelli scelti
   (prezzo medio di carico). Parte dell'oggetto dell'applicazione: vedi app.js.
   Sono prezzi passati: non prevedono nulla e non sono un consiglio di acquisto o vendita. */

import { api } from './server.js'

export const sezioneAndamento = {
  andamento: { stato: 'inattivo', dati: null, giorni: 365, errore: '' },      // inattivo | carico | pronto | vecchio | errore
  andamentoSeq: 0,
  periodiAndamento: [{ giorni: 90, nome: '3 mesi' }, { giorni: 180, nome: '6 mesi' }, { giorni: 365, nome: '1 anno' }, { giorni: 730, nome: '2 anni' }],

  async caricaAndamento(giorni) {
    const id = this.dettaglioId;
    if (!id) return;
    const g = giorni || this.andamento.giorni;
    const altro = this.andamento.dati && this.andamento.dati.id !== id;
    const n = ++this.andamentoSeq;               // vale solo l'ultima richiesta (cambio rapido di periodo o di posizione)
    this.andamento = { stato: 'carico', dati: altro ? null : this.andamento.dati, giorni: g, errore: '' };
    try {
      const d = await api('GET', '/strumenti/' + id + '/grafico?giorni=' + g);
      if (n !== this.andamentoSeq || this.dettaglioId !== id) return;
      this.andamento = { stato: 'pronto', dati: d, giorni: g, errore: '' };
    } catch (e) {
      if (n !== this.andamentoSeq || this.dettaglioId !== id) return;
      // Un server non riavviato non conosce questo percorso: la carta lo dice invece di restare vuota.
      this.andamento = { stato: e.stato === 404 ? 'vecchio' : 'errore', dati: null, giorni: g, errore: e.message };
    }
  },
  chiudiAndamento() {
    this.andamentoSeq++;                         // una risposta ancora in arrivo non deve riaprire il grafico
    this.andamento = { stato: 'inattivo', dati: null, giorni: this.andamento.giorni, errore: '' };
  },
  get andamentoMessaggio() {
    const a = this.andamento;
    if (a.stato === 'vecchio') return 'Il grafico non è ancora attivo nel programma in esecuzione: riavvia l\'app per usarlo.';
    if (a.stato === 'errore') return 'Non riesco a disegnare il grafico: ' + a.errore;
    if (a.stato === 'carico' && !a.dati) return 'Scarico lo storico dei prezzi… la prima volta può richiedere qualche secondo.';
    if (a.stato === 'pronto' && a.dati && !a.dati.disponibile) return a.dati.motivo;
    return '';
  },
  get andamentoGrafico() {
    const a = this.andamento;
    return (a.stato === 'pronto' || a.stato === 'carico') && !!a.dati && a.dati.disponibile;
  },
};
