/* Tema, testi di stato, salute delle fonti e copia fuori dal PC. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { pct, dataIt, oraIt, dataOra } from './formati.js'
import { api } from './server.js'

export const sezioneTesti = {
    /* -------------------------------------------------------------- tema */

    nomeTema() {
      return { auto: 'come il dispositivo', chiaro: 'chiaro', scuro: 'scuro' }[this.tema];
    },
    cambiaTema() {
      this.impostaTema({ auto: 'chiaro', chiaro: 'scuro', scuro: 'auto' }[this.tema]);
    },
    impostaTema(tema) {
      this.tema = tema;
      try { localStorage.setItem('tema', tema); } catch (e) { /* non indispensabile */ }
      this.applicaTema();
    },
    applicaTema() {
      const scuro = this.tema === 'scuro' || (this.tema === 'auto' && window.matchMedia('(prefers-color-scheme: dark)').matches);
      document.documentElement.dataset.tema = scuro ? 'scuro' : 'chiaro';
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta) meta.content = scuro ? '#080c10' : '#eef1f4';      // come --piano
    },

    /* ------------------------------------------------------- testi di stato */

    statoBreve() {
      if (!this.caricato) return 'Avvio…';
      if (!this.collegato || this.vecchio) return 'Non collegato';
      return 'Aggiornato ' + this.oraAggiornamento();
    },
    oraAggiornamento() {
      return oraIt(this.dati.ultimo_aggiornamento || this.dati.ora);
    },
    statoEsteso() {
      if (!this.caricato) return '';
      return 'Ultimo aggiornamento alle ' + oraIt(this.dati.ultimo_aggiornamento || this.dati.ora, true) + ' · ' + this.mercatoTesto();
    },
    mercatoTesto() {
      const m = this.dati.mercato;
      if (m.aperto) return 'mercato USA aperto';
      return 'mercato USA chiuso' + (m.festivita ? ' (' + m.festivita + ')' : '');
    },
    notaParziale() {
      const nomi = this.dati.senza_prezzo || [];
      const elenco = nomi.slice(0, 2).join(', ') + (nomi.length > 2 ? '…' : '');
      return 'Totale parziale: ' + (nomi.length === 1 ? 'manca il prezzo di ' : nomi.length + ' posizioni senza prezzo: ') + elenco;
    },
    notaVecchi() {
      if (this.vecchio) return 'Dati delle ' + oraIt(this.dati.ora) + ': non più aggiornati';
      const nomi = this.dati.in_ritardo || [];
      return 'Basato su dati in ritardo: ' + nomi.slice(0, 2).join(', ') + (nomi.length > 2 ? '…' : '');
    },
    /** Variazioni del patrimonio nel mese e nell'anno: se partono dallo stesso giorno ne basta una. */
    get variazioniPeriodo() {
      const tutte = this.dati.variazioni_periodo || [];
      return tutte.filter((v, i) => i === 0 || v.dal !== tutte[0].dal);
    },
    notaPeriodo(v) {
      const quota = v.variazione_pct == null ? '' : pct(v.variazione_pct) + ' ';
      return quota + (v.intero ? 'rispetto al ' + dataIt(v.dal) : 'dal ' + dataIt(v.dal) + ', primo valore registrato');
    },
    durata(secondi) {
      return secondi < 120 ? secondi + ' secondi' : Math.round(secondi / 60) + ' minuti';
    },
    testoRicostruzione() {
      const r = this.dati.ricostruzione || {};
      if (r.stato === 'errore') return 'Ricostruzione dei giorni mancanti non riuscita: verrà ritentata al prossimo avvio.';
      if (r.stato !== 'completata') return 'Ricostruzione dei giorni mancanti in corso…';
      if (!r.ricostruiti && !r.vuoti) return 'L\'app salva un valore al giorno quando è in esecuzione. Nessun giorno mancante.';
      let testo = `All'avvio: ${r.ricostruiti} giorni ricostruiti dai prezzi di chiusura, ${r.vuoti} rimasti vuoti.`;
      if (r.motivi && r.motivi.length) testo += ' ' + r.motivi.join('; ') + '.';
      return testo;
    },
    testoFonte(f) {
      if (!f.attiva) return 'Non attiva: manca la chiave nel file .env o è disattivata.';
      const parti = [];
      if (f.errore) parti.push(f.errore.chiave ? 'Chiave non valida.' : f.errore.limite ? 'Limite di richieste raggiunto.' : 'Non raggiungibile.');
      parti.push(f.ultimo_ok ? 'Ultima risposta: ' + dataOra(f.ultimo_ok) + '.' : 'Nessuna risposta dall\'ultimo avvio.');
      if (f.ultimo_errore && (f.errore || !f.ultimo_ok || f.ultimo_errore.quando > f.ultimo_ok)) {
        parti.push('Ultimo errore: ' + dataOra(f.ultimo_errore.quando) + ', ' + f.ultimo_errore.messaggio + '.');
      }
      return parti.join(' ');
    },
    statoFonte(f) {
      if (!f.attiva) return { testo: 'non attiva', classe: 'st-ritardo' };
      if (f.errore) return { testo: 'in errore', classe: 'st-ritardo' };
      if (!f.ultimo_ok) return { testo: 'in attesa', classe: 'lim-vicino' };
      return { testo: 'funziona', classe: 'lim-ok' };
    },
    testoCopiaEsterna() {
      const c = this.dati.copia_esterna;
      if (!c || !c.attiva) return 'Non attiva: le copie stanno tutte sullo stesso disco dei dati.';
      if (c.errore) return `Non riesco a scrivere in «${c.cartella}»: ${c.errore}. Ci riprovo a ogni aggiornamento.`;
      const p = c.prova;
      return `Una al giorno in «${c.cartella}», le ultime 30. ` + (c.ultima ? 'L\'ultima è del ' + dataIt(c.ultima) + '.' : '')
        + (p ? ` Ultima prova il ${dataIt(p.giorno)}: ${p.riuscita ? 'riuscita' : 'non riuscita'}.` : '');
    },
    /** Apre in sola lettura l'ultima copia esterna e dice se si potrebbe ripristinare (server dal 2/12/2026). */
    async provaCopiaEsterna() {
      try {
        const r = await api('POST', '/copia-esterna/prova', {});
        this.avvisa(r.messaggio, r.riuscita ? undefined : 'errore');
        await this.ricarica();
        return r;
      } catch (e) {
        this.avvisa(e.message, 'errore');
        return null;
      }
    },
    statoCopiaEsterna() {
      const c = this.dati.copia_esterna;
      if (!c || !c.attiva) return { testo: 'non attiva', classe: 'lim-vicino' };
      if (c.errore || (c.giorni != null && c.giorni > 2)) return { testo: 'da controllare', classe: 'st-ritardo' };
      return { testo: 'attiva', classe: 'lim-ok' };
    },
    apriCopiaEsterna() {
      this.erroreModulo = '';
      const c = this.dati.copia_esterna;
      this.modale = { tipo: 'copiaesterna', f: { cartella: c && c.attiva ? c.cartella : '' } };
    },
    salvaCopiaEsterna() {
      return this.invia(() => api('PUT', '/copia-esterna', { cartella: this.modale.f.cartella }), 'Copia esterna attiva');
    },
    togliCopiaEsterna() {
      this.chiedi('Smettere di copiare fuori dal PC?',
        'Le copie già create nella cartella restano dove sono; da ora le copie automatiche stanno solo accanto ai dati.',
        async () => {
          await api('PUT', '/copia-esterna', { rimuovi: true });
          this.avvisa('Copia esterna tolta');
        });
    },
    testoCopie() {
      const c = this.dati.copie;
      return `Una al giorno, creata all'avvio dell'app: restano le ultime ${c.da_tenere} nella cartella «copie», accanto al file dei dati. `
        + (c.ultima ? 'L\'ultima è del ' + dataIt(c.ultima) + '.' : 'La prima sarà creata tra poco.');
    },
};
