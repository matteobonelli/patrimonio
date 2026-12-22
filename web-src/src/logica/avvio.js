/* Avvio dell'applicazione. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { avviaCollegamento, RINFRESCO_MINIMO } from './collegamento.js'

export const sezioneAvvio = {
    /* ------------------------------------------------------------- avvio */

    async avvia() {
      try {
        this.tema = localStorage.getItem('tema') || 'chiaro';
        this.ordine = localStorage.getItem('ordine') || 'valore';
        this.periodo = localStorage.getItem('periodo') || '1m';
        this.vistaAndamento = localStorage.getItem('vistaAndamento') === 'classi' ? 'classi' : 'totale';
      } catch (e) { /* archivio locale non disponibile */ }
      const iniziale = location.hash.slice(1);
      if (this.sezioni.some((s) => s.id === iniziale)) this.vista = iniziale;
      window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => this.applicaTema());
      window.addEventListener('hashchange', () => {
        const richiesta = location.hash.slice(1);
        if (richiesta !== this.vista && this.sezioni.some((s) => s.id === richiesta)) this.vai(richiesta);
      });

      window.addEventListener('accesso-richiesto', () => { this.accessoRichiesto = true; this.erroreAvvio = ''; });
      await avviaCollegamento(this);       // primo caricamento e ascolto del server (web-src/src/logica/collegamento.js)
      // Server della versione 27? Allora la Dashboard nuova è la prima schermata (se non ne è stata chiesta un'altra).
      if (await this.v2Verifica()) {
        if (!iniziale || !this.sezioni.some((s) => s.id === iniziale)) this.vai('cruscotto');
        else this.v2Carica(this.vista);
        // sincronizzazione periodica: ogni 2 minuti, e al ritorno in primo piano
        setInterval(() => { if (document.visibilityState === 'visible') this.v2Carica(); }, 120000);
        // al ritorno in primo piano, solo se l'ultimo caricamento non è recente (all'apertura arriva subito un «visibile»)
        document.addEventListener('visibilitychange', () => {
          if (document.visibilityState === 'visible' && Date.now() - this.v2.caricatoIl > RINFRESCO_MINIMO) this.v2Carica();
        });
      }
    },
};
