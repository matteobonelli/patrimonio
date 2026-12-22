/* Importazione CSV. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { api } from './server.js'

export const sezioneCsv = {
    /* ------------------------------------------------------------------ CSV */

    async scegliFile(insieme, evento) {
      const file = evento.target.files[0];
      evento.target.value = '';
      if (!file) return;
      const contenuto = await file.arrayBuffer();
      let testo;
      try {
        testo = new TextDecoder('utf-8', { fatal: true }).decode(contenuto);
      } catch (e) {
        testo = new TextDecoder('windows-1252').decode(contenuto);     // file salvato da Excel nel formato tradizionale
      }
      try {
        const a = await api('POST', `/csv/${insieme}/anteprima`, { testo });
        this.erroreModulo = '';
        this.modale = { tipo: 'importa', insieme, testo, nomeFile: file.name, a, esito: null, confermaSostituzione: false };
      } catch (e) {
        this.avvisa(e.message, 'errore');
      }
    },
    async importa(modalita) {
      const m = this.modale;
      if (this.occupato) return;
      this.occupato = true;
      this.erroreModulo = '';
      try {
        m.esito = await api('POST', `/csv/${m.insieme}/importa`, { testo: m.testo, modalita });
        await this.ricarica();
      } catch (e) {
        this.erroreModulo = e.message;
      } finally {
        this.occupato = false;
      }
    },
};
