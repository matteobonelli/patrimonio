/* Nuova posizione, operazioni, prezzi e modifica dello strumento. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { num, euro, dataIt, oraIt, leggiNumero, numeroDa, campo } from './formati.js'
import { POSIZIONE_VUOTA, ISIN } from './costanti.js'
import { api } from './server.js'

export const sezioneOperazioni = {
    /* ------------------------------------------------------ nuova posizione */

    operazioneVuota(valuta) {
      return { tipo: 'acquisto', data: this.dati.oggi, quantita: '', prezzo: '', valuta, commissioni: '', cambio: '',
               conto_id: this.contoPredefinito() };
    },
    /* L'ultimo conto usato per un'operazione (se esiste ancora): evita di sceglierlo ogni volta. */
    contoPredefinito() {
      try {
        const id = localStorage.getItem('contoOperazioni');
        if (id && this.dati.conti.some(c => String(c.id) === id)) return id;
      } catch (e) { /* senza memoria del browser si parte da «nessun conto» */ }
      return '';
    },
    ricordaConto(m) {
      try { if (m.f.conto_id) localStorage.setItem('contoOperazioni', String(m.f.conto_id)); } catch (e) { /* facoltativo */ }
    },
    /* Anteprima del saldo del conto dopo il salvataggio (nella modifica si toglie l'effetto già registrato). */
    anteprimaAddebito() {
      const m = this.modale;
      if (!m || !m.f || !m.s || !m.f.conto_id) return '';
      const conto = this.dati.conti.find(c => String(c.id) === String(m.f.conto_id));
      const q = leggiNumero(m.f.quantita), p = leggiNumero(m.f.prezzo), c = leggiNumero(m.f.commissioni);
      if (!conto || !q || !p) return '';
      const commissioni = c ? Number(c) : 0;
      const lordo = Number(q) * Number(p) * (m.s.quotazione === 'percentuale' ? 0.01 : 1);
      const vendita = m.f.tipo === 'vendita';
      let totale = vendita ? lordo - commissioni : lordo + commissioni;
      if (m.f.valuta === m.s.valuta && m.s.valuta !== 'EUR') {
        const cambio = leggiNumero(m.f.cambio);
        if (!cambio) return `«${conto.nome}»: l'importo in euro dipende dal cambio del giorno.`;
        totale /= Number(cambio);
      }
      const prec = m.precedente && String(m.precedente.conto_id) === String(conto.id) ? m.precedente.importo : 0;
      const dopo = conto.saldo - prec + (vendita ? totale : -totale);
      return `«${conto.nome}»: il saldo passa da ${euro(conto.saldo)} a ${euro(dopo)}.`;
    },
    apriNuova() {
      this.erroreModulo = '';
      this.modale = {
        tipo: 'nuova', passo: 'cerca', genere: 'titoli', q: '', cercando: false, cercato: '', messaggio: '',
        risultati: [], s: { ...POSIZIONE_VUOTA }, f: this.operazioneVuota('EUR'), cambioAuto: '',
        prezzoManuale: '', senzaPrezzo: false, forza: false, chiediForza: false, offriManuale: false,
      };
    },
    cambiaGenere(genere) {
      Object.assign(this.modale, { genere, risultati: [], messaggio: '', cercato: '' });
    },
    async cerca() {
      const m = this.modale;
      const q = m.q.trim();
      if (q.length < 2) { m.messaggio = 'Scrivi almeno due caratteri.'; return; }
      Object.assign(m, { cercando: true, messaggio: '', risultati: [] });
      try {
        const esito = await api('GET', `/ricerca?tipo=${m.genere}&q=${encodeURIComponent(q)}`);
        m.risultati = esito.risultati;
        if (!esito.risultati.length && esito.note && esito.note.length) m.messaggio = esito.note.join(' ');
      } catch (e) {
        m.messaggio = e.message;
      } finally {
        m.cercando = false;
        m.cercato = q;
      }
    },
    async scegli(r) {
      const m = this.modale;
      if (!r.disponibile) { this.scegliManuale(r.classe, r); return; }
      let valuta = r.valuta;
      if (r.fonte === 'yahoo') {
        // La valuta di una quotazione europea va confermata (es. VWRA.L è in dollari, non in sterline).
        m.cercando = true;
        m.messaggio = '';
        try {
          valuta = (await api('GET', '/quotazione-europea?simbolo=' + encodeURIComponent(r.simbolo))).valuta;
        } catch (e) {
          m.messaggio = e.message;
          return;
        } finally {
          m.cercando = false;
        }
        if (this.modale !== m) return;
      }
      m.s = { fonte: r.fonte, simbolo: r.simbolo, sigla: r.sigla, nome: r.nome, classe: r.classe, borsa: r.borsa,
              valuta, isin: r.isin || '', quotazione: 'unita' };
      m.f = this.operazioneVuota(valuta);
      Object.assign(m, { passo: 'modulo', forza: false, chiediForza: false, offriManuale: false, senzaPrezzo: false, prezzoManuale: '' });
      this.erroreModulo = '';
    },
    scegliManuale(classe, base) {
      const m = this.modale;
      const b = base || {};
      const valuta = this.valute.includes(b.valuta) ? b.valuta : 'EUR';
      const cl = classe || (m.genere === 'cripto' ? 'cripto' : m.genere === 'manuale' ? 'obbligazione' : 'azione');
      const cercato = (m.q || '').trim().toUpperCase();
      const f = m.passo === 'modulo' ? { ...m.f, valuta } : this.operazioneVuota(valuta);
      m.s = { fonte: 'manuale', simbolo: '', sigla: b.sigla || '', nome: b.nome || '', classe: cl,
              borsa: b.borsa && b.borsa !== 'USA' ? b.borsa : '', valuta,
              isin: b.isin || (ISIN.test(cercato) ? cercato : ''), quotazione: cl === 'obbligazione' ? 'percentuale' : 'unita' };
      m.f = f;
      Object.assign(m, { passo: 'modulo', forza: false, chiediForza: false, offriManuale: false, senzaPrezzo: false, prezzoManuale: '' });
      this.erroreModulo = '';
    },
    corpoOperazione(m) {
      const etichettaQ = m.s.quotazione === 'percentuale' ? 'Valore nominale' : 'Quantità';
      return {
        tipo: m.f.tipo, data: m.f.data, valuta: m.f.valuta,
        quantita: numeroDa(m.f.quantita, etichettaQ), prezzo: numeroDa(m.f.prezzo, 'Prezzo'),
        commissioni: numeroDa(m.f.commissioni, 'Commissioni', false),
        cambio: m.s.valuta === 'EUR' ? '' : numeroDa(m.f.cambio, 'Cambio', false),
        conto_id: m.f.conto_id ? Number(m.f.conto_id) : '',
      };
    },
    controvalore() {
      const m = this.modale;
      if (!m || !m.f || !m.s) return '';
      const q = leggiNumero(m.f.quantita), p = leggiNumero(m.f.prezzo), c = leggiNumero(m.f.commissioni);
      if (!q || !p) return '';
      const commissioni = c ? Number(c) : 0;
      const lordo = Number(q) * Number(p) * (m.s.quotazione === 'percentuale' ? 0.01 : 1);
      const vendita = m.f.tipo === 'vendita';
      const totale = vendita ? lordo - commissioni : lordo + commissioni;
      return (vendita ? 'Incasso' : 'Spesa') + ' totale: ' + num(totale, 2, 2) + ' ' + m.f.valuta
        + (commissioni ? ' (commissioni comprese)' : '');
    },
    salvaNuova() {
      const m = this.modale;
      let nuovoId = null;
      return this.invia(async () => {
        const manuale = m.s.fonte === 'manuale';
        const corpo = {
          strumento: { ...m.s, isin: (m.s.isin || '').trim().toUpperCase() },
          operazione: this.corpoOperazione(m),
          forza: manuale ? m.senzaPrezzo : m.forza,
        };
        if (manuale && !m.senzaPrezzo) corpo.prezzo_manuale = { prezzo: numeroDa(m.prezzoManuale, 'Prezzo attuale') };
        try {
          nuovoId = (await api('POST', '/posizioni', corpo)).id;
        } catch (e) {
          if (e.codice === 'prezzo_non_disponibile') m.offriManuale = true;
          if (e.codice === 'verifica_impossibile') m.chiediForza = true;
          throw e;
        }
        this.ricordaConto(m);
      }, 'Posizione salvata').then(() => { if (nuovoId && !this.modale) this.apriPosizione(nuovoId); });
    },

    /* ---------------------------------------------- operazioni e strumento */

    apriOperazione(operazione, tipo) {
      this.erroreModulo = '';
      const s = this.pos;
      if (!operazione) {
        this.modale = { tipo: 'operazione', id: null, s, cambioAuto: '', f: { ...this.operazioneVuota(s.valuta), tipo, prezzo: s.prezzo == null ? '' : campo(s.prezzo),
                 commissioni: s.valuta === 'EUR' && ['azione', 'cripto'].includes(s.classe) ? '1' : '' } };   // prezzo di adesso e commissione abituale già scritti
        return;
      }
      this.modale = {
        tipo: 'operazione', id: operazione.id, s,
        cambioAuto: !operazione.cambio_manuale && s.valuta !== 'EUR' ? num(operazione.cambio, 4, 4) : '',
        f: { tipo: operazione.tipo, data: operazione.data, quantita: campo(operazione.quantita), prezzo: campo(operazione.prezzo),
             valuta: operazione.valuta, commissioni: Number(operazione.commissioni) ? campo(operazione.commissioni) : '',
             cambio: operazione.cambio_manuale ? campo(operazione.cambio) : '',
             conto_id: operazione.conto_id ? String(operazione.conto_id) : '' },    // le vecchie operazioni restano senza conto
        precedente: operazione.conto_id ? { conto_id: operazione.conto_id,
          importo: (operazione.tipo === 'acquisto' ? -1 : 1) * Number(operazione.totale_eur) } : null,
      };
    },
    salvaOperazione() {
      const m = this.modale;
      return this.invia(async () => {
        const corpo = { ...this.corpoOperazione(m), strumento_id: m.s.id };
        if (m.id) await api('PUT', '/operazioni/' + m.id, corpo);
        else await api('POST', '/operazioni', corpo);
        this.ricordaConto(m);
      },m.id ? 'Operazione modificata' : 'Operazione registrata');
    },
    eliminaOperazione(operazione) {
      const descrizione = `${operazione.tipo === 'acquisto' ? 'Acquisto' : 'Vendita'} del ${dataIt(operazione.data)}`;
      return this.eliminaRiga('Eliminare l\'operazione?',
        `${descrizione}: quantità e prezzo medio verranno ricalcolati.`,
        '/operazioni/' + operazione.id, `${descrizione} eliminat${operazione.tipo === 'acquisto' ? 'o' : 'a'}`);
    },
    apriPrezzo() {
      this.erroreModulo = '';
      const s = this.pos;
      this.modale = { tipo: 'prezzo', s, f: { prezzo: s.prezzo == null ? '' : campo(s.prezzo), data: this.dati.oggi } };
    },
    salvaPrezzo() {
      const m = this.modale;
      return this.invia(() => api('POST', `/strumenti/${m.s.id}/prezzi`,
        { prezzo: numeroDa(m.f.prezzo, 'Prezzo'), data: m.f.data }), 'Prezzo aggiornato');
    },
    eliminaPrezzo(prezzo) {
      return this.eliminaRiga('Eliminare il prezzo?',
        `Prezzo del ${dataIt(prezzo.data)}. Verrà usato il prezzo manuale precedente, se esiste.`,
        '/prezzi-manuali/' + prezzo.id, `Prezzo del ${dataIt(prezzo.data)} eliminato`);
    },
    apriFrazionamento() {
      this.erroreModulo = '';
      this.modale = { tipo: 'frazionamento', s: this.pos, anteprima: null, f: { da: '1', a: '', data: this.dati.oggi } };
    },
    async anteprimaFrazionamento() {
      const m = this.modale;
      if (this.occupato) return;
      this.occupato = true;
      this.erroreModulo = '';
      try {
        m.anteprima = await api('POST', `/strumenti/${m.s.id}/frazionamento/anteprima`, m.f);
      } catch (e) {
        this.erroreModulo = e.message;
      } finally {
        this.occupato = false;
      }
    },
    applicaFrazionamento() {
      const m = this.modale;
      let esito = null;
      return this.invia(async () => {
        esito = await api('POST', `/strumenti/${m.s.id}/frazionamento`, { ...m.f, conferma: true });
      }, '').then(() => {
        if (!this.modale && esito) this.avvisa(`Frazionamento applicato: ${esito.rettificate === 1 ? '1 operazione rettificata' : esito.rettificate + ' operazioni rettificate'}. Copia di prima: «${esito.copia}».`);
      });
    },
    apriStrumento() {
      this.erroreModulo = '';
      const s = this.pos;
      this.modale = { tipo: 'strumento', s, f: { nome: s.nome, sigla: s.sigla, isin: s.isin, classe: s.classe, ruolo: s.ruolo || '', ter: s.ter ? String(s.ter).replace('.', ',') : '',
                      simbolo_eu: s.simbolo_eu || '' } };
    },
    salvaStrumento() {
      const m = this.modale;
      return this.invia(() => api('PUT', '/strumenti/' + m.s.id, {
        ...m.f, ter: m.s.ter === undefined ? undefined : m.f.ter,
        simbolo_eu: m.s.fonte === 'finnhub' ? m.f.simbolo_eu : undefined,
      }), 'Strumento modificato');
    },
    /** Sceglie da sola la borsa europea con lo scambio più recente e la mette nel campo (si salva con «Salva»). */
    async cercaEuropea() {
      const m = this.modale;
      m.euMsg = 'Cerco…';
      try {
        const r = await api('GET', `/strumenti/${m.s.id}/scegli-europea`);
        if (r.trovata) {
          m.f.simbolo_eu = r.trovata.simbolo;
          m.euMsg = `Trovata: ${r.trovata.borsa}, ultimo scambio alle ${oraIt(r.trovata.ora, true)}. Premi «Salva» per usarla.`;
        } else {
          m.euMsg = 'Nessuna borsa tedesca o austriaca in euro ha scambiato questo titolo negli ultimi 7 giorni.';
        }
      } catch (e) { m.euMsg = e.message; }
    },
    async avvisoVisto(a) {
      try {
        await api('POST', `/strumenti/${a.id}/avviso-visto`, { lato: a.lato });
        await this.ricarica();
      } catch (e) { this.avvisa(e.message, 'errore'); }
    },
    passaAManuale() {
      const s = this.pos;
      this.chiedi('Passare al prezzo manuale?',
        `Da ora in poi il prezzo di «${s.nome}» lo inserirai tu e non verrà più aggiornato in automatico.`,
        () => api('PUT', '/strumenti/' + s.id, { nome: s.nome, sigla: s.sigla, isin: s.isin, classe: s.classe, passa_a_manuale: true }),
        'Passa al manuale');
    },
    eliminaPosizione() {
      const s = this.pos;
      this.chiedi(`Eliminare «${s.nome}»?`,
        `Verranno eliminate la posizione e le sue ${s.operazioni} operazioni. Non si può annullare.`,
        async () => { await api('DELETE', '/strumenti/' + s.id); this.avvisa(`Posizione «${s.nome}» eliminata`); });
    },
};
