/* Password per il telefono e ripristino da una copia. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { num, dataIt } from './formati.js'
import { api } from './server.js'

export const sezioneSicurezza = {
    /* ------------------------------------------- password (telefono) */

    get dalComputer() {
      return ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
    },
    async entra() {
      this.accessoErrore = '';
      this.accessoOccupato = true;
      try {
        await api('POST', '/accesso', { password: this.accessoPassword });
        location.reload();
      } catch (e) {
        this.accessoErrore = e.message;
        this.accessoPassword = '';
      } finally {
        this.accessoOccupato = false;
      }
    },
    /* ----------------------------------------------------- ripristino */

    async apriRipristino() {
      this.erroreModulo = '';
      let copie = [];
      try { copie = (await api('GET', '/copie')).copie; } catch (e) { this.avvisa(e.message, 'errore'); return; }
      this.modale = { tipo: 'ripristino', copie, scelta: '', contenuto: '', nomeFile: '', anteprima: null };
    },
    nomeCopia(c) {
      const tipo = { giornaliera: 'inizio giornata', prima_aggiornamento: 'prima di un aggiornamento',
                     prima_ripristino: 'prima di un ripristino', prima_frazionamento: 'prima di un frazionamento', prima_importazione: "prima dell'importazione" }[c.tipo] || '';
      return `${dataIt(c.data)} · ${tipo} · ${num(c.byte / 1024, 0)} KB`;
    },
    riassuntoCopia(r) {
      return `${r.conti} conti · ${r.movimenti} movimenti · ${r.operazioni} operazioni`
        + (r.ultimo_movimento ? ' · ultimo movimento ' + dataIt(r.ultimo_movimento) : '');
    },
    leggiFileRipristino(evento) {
      const file = evento.target.files[0];
      const m = this.modale;
      if (!file) return;
      const lettore = new FileReader();
      lettore.onload = () => {
        const byte = new Uint8Array(lettore.result);
        let testo = '';
        for (let i = 0; i < byte.length; i += 0x8000) testo += String.fromCharCode.apply(null, byte.subarray(i, i + 0x8000));
        m.contenuto = btoa(testo);
        m.nomeFile = file.name;
        m.scelta = '';
      };
      lettore.readAsArrayBuffer(file);
    },
    corpoRipristino() {
      const m = this.modale;
      return m.contenuto ? { contenuto: m.contenuto } : { nome: m.scelta };
    },
    async anteprimaRipristino() {
      const m = this.modale;
      if (this.occupato) return;
      this.occupato = true;
      this.erroreModulo = '';
      try {
        m.anteprima = await api('POST', '/ripristino/anteprima', this.corpoRipristino());
      } catch (e) {
        this.erroreModulo = e.message;
      } finally {
        this.occupato = false;
      }
    },
    eseguiRipristino() {
      let salvataggio = '';
      return this.invia(async () => {
        salvataggio = (await api('POST', '/ripristino', { ...this.corpoRipristino(), conferma: true })).salvataggio;
      }, '').then(() => {
        if (!this.modale && salvataggio) this.avvisa('Dati ripristinati. Lo stato di prima è nella copia «' + salvataggio + '».');
      });
    },
    apriPassword() {
      this.erroreModulo = '';
      this.modale = { tipo: 'password', f: { password: '', conferma: '' } };
    },
    salvaPassword() {
      const m = this.modale;
      return this.invia(() => api('PUT', '/password', m.f), 'Password impostata');
    },
    rimuoviPassword() {
      this.chiedi('Togliere la password?',
        'Dalla rete locale si potrà di nuovo entrare senza password: chiunque sia collegato alla stessa rete potrà vedere e modificare i dati.',
        async () => {
          await api('PUT', '/password', { rimuovi: true });
          this.avvisa('Password tolta');
        });
    },
};
