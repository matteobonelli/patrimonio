/* Finestre di modulo e di conferma, tastiera e fuoco. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { fuoco } from './costanti.js'
import { nextTick } from 'vue'

export const sezioneModuli = {
    /* -------------------------------------------------------------- moduli */

    chiudiModale() {
      if (this.occupato) return;
      this.modale = null;
      this.erroreModulo = '';
    },

    /** Esegue un salvataggio: chiude il modulo se riesce, mostra l'errore se fallisce. */
    async invia(azione, messaggio) {
      if (this.occupato) return;
      this.occupato = true;
      this.erroreModulo = '';
      try {
        await azione();
        this.modale = null;
        if (messaggio) this.avvisa(messaggio);
        await this.ricarica();
      } catch (e) {
        this.erroreModulo = e.message;
      } finally {
        this.occupato = false;
      }
    },

    chiedi(titolo, testo, azione, etichetta) {
      this.erroreModulo = '';
      this.conferma = { titolo, testo, azione, etichetta };
    },
    chiudiConferma() {
      if (this.occupato) return;
      this.conferma = null;
      this.erroreModulo = '';
    },

    /* ------------------------------------------- tastiera e fuoco nei moduli */

    /** La finestra in primo piano: prima la conferma (sta sopra), poi il modulo. */
    finestraAperta() {
      if (this.conferma) return document.getElementById('finestra-conferma');
      if (this.modale) return document.getElementById('finestra-modulo');
      return null;
    },
    /** Esc chiude la finestra in primo piano; Tab e Maiusc+Tab restano dentro la finestra. */
    tastiera(e) {
      const finestra = this.finestraAperta();
      if (!finestra) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        if (this.conferma) this.chiudiConferma(); else this.chiudiModale();
        return;
      }
      if (e.key !== 'Tab') return;
      const elementi = [...finestra.querySelectorAll(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')]
        .filter((el) => !el.disabled && el.getClientRects().length);
      if (!elementi.length) { e.preventDefault(); return; }
      const primo = elementi[0], ultimo = elementi[elementi.length - 1];
      if (!finestra.contains(document.activeElement)) { e.preventDefault(); primo.focus(); }
      else if (e.shiftKey && document.activeElement === primo) { e.preventDefault(); ultimo.focus(); }
      else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primo.focus(); }
    },
    /**
     * All'apertura di una finestra: ricorda da dove si veniva, le dà un nome per i lettori di
     * schermo e, se nessun campo ha già preso il fuoco, lo porta sul primo campo (o su «Annulla»
     * nelle conferme). Alla chiusura il fuoco torna dov'era.
     */
    seguiFinestra(aperta, eraAperta) {
      if (!!aperta === !!eraAperta) return;
      if (aperta) {
        if (!fuoco.prima || !fuoco.prima.isConnected) fuoco.prima = document.activeElement;
        setTimeout(() => {
          const finestra = this.finestraAperta();
          if (!finestra) return;
          const titolo = finestra.querySelector('h2');
          if (titolo) finestra.setAttribute('aria-label', titolo.textContent.trim());
          if (finestra.contains(document.activeElement)) return;
          const scelto = finestra.querySelector('[data-fuoco]')
            || finestra.querySelector('input:not([type=hidden]):not([disabled]), select, textarea')
            || finestra.querySelector('button');
          if (scelto) scelto.focus();
        }, 30);
      } else if (!this.modale && !this.conferma) {
        const torna = fuoco.prima;
        fuoco.prima = null;
        if (torna && torna.isConnected) nextTick(() => torna.focus({ preventScroll: true }));
      }
    },
    async eseguiConferma() {
      if (this.occupato || !this.conferma) return;
      this.occupato = true;
      try {
        await this.conferma.azione();
        this.conferma = null;
        this.erroreModulo = '';
        await this.ricarica();
      } catch (e) {
        this.erroreModulo = e.message;
      } finally {
        this.occupato = false;
      }
    },
};
