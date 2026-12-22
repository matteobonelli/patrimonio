/* Conti, movimenti e trasferimenti. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { num, euro, euroSegno, dataIt, leggiNumero, numeroDa, campo } from './formati.js'
import { api } from './server.js'

export const sezioneConti = {
    /* --------------------------------------------------------------- conti */

    apriConto(conto) {
      this.erroreModulo = '';
      const c = conto || {};
      this.modale = {
        tipo: 'conto', id: conto ? conto.id : null,
        f: { nome: c.nome || '', tipo: c.tipo || 'conto_corrente', saldo: '',
             tasso: campo(c.tasso), tasso_nuovo: campo(c.tasso_nuovo), tasso_dal: c.tasso_dal || '',
             soglia_bollo: c.soglia_bollo == null ? '' : campo(c.soglia_bollo),
             // dati v34: con un server di prima i campi non arrivano e non si inviano (vedi salvaConto)
             nuovi: !conto || 'interessi_giorno' in c,
             tasso_fino_al: c.tasso_fino_al || '', interessi_giorno: c.interessi_giorno == null ? '' : String(c.interessi_giorno),
             interessi_netti: c.interessi_netti !== false },
      };
    },
    salvaConto() {
      const m = this.modale;
      return this.invia(async () => {
        const corpo = {
          nome: m.f.nome, tipo: m.f.tipo,
          tasso: numeroDa(m.f.tasso, 'Tasso annuo', false),
          tasso_nuovo: numeroDa(m.f.tasso_nuovo, 'Nuovo tasso', false),
          tasso_dal: m.f.tasso_dal,
          soglia_bollo: numeroDa(m.f.soglia_bollo, 'Soglia per il bollo', false),
        };
        if (m.f.nuovi) Object.assign(corpo, { tasso_fino_al: m.f.tasso_fino_al, interessi_giorno: m.f.interessi_giorno,
                                              interessi_netti: m.f.interessi_netti });
        if (m.id) await api('PUT', '/conti/' + m.id, corpo);
        else await api('POST', '/conti', { ...corpo, saldo: numeroDa(m.f.saldo, 'Saldo', false) });
      }, m.id ? 'Conto modificato' : 'Conto aggiunto');
    },
    /** Riga con tasso, interesse stimato e giacenza media rispetto alla soglia del bollo. */
    notaConto(c) {
      const parti = [];
      if (c.tasso_attuale != null) {
        let t = 'tasso ' + num(c.tasso_attuale, 2) + '%';
        if (c.tasso_nuovo && c.tasso_dal > this.dati.oggi) t += ', ' + num(c.tasso_nuovo, 2) + '% dal ' + dataIt(c.tasso_dal);
        parti.push(t);
        if (c.interesse_annuo != null) parti.push('circa ' + euro(c.interesse_annuo, 0) + ' l\'anno lordi');
      }
      return parti.join(' · ');
    },
    notaBollo(c) {
      if (c.soglia_bollo == null || c.giacenza_media == null) return '';
      const dal = c.giacenza_dal && c.giacenza_dal.slice(5) !== '01-01' ? ' (dal ' + dataIt(c.giacenza_dal) + ')' : '';
      return 'Giacenza media ' + this.dati.oggi.slice(0, 4) + dal + ': ' + euro(c.giacenza_media, 0) + ' su ' + euro(c.soglia_bollo, 0);
    },
    eliminaConto(conto) {
      const quanti = conto.movimenti === 1 ? 'il suo movimento' : 'i suoi ' + conto.movimenti + ' movimenti';
      this.chiedi(`Eliminare «${conto.nome}»?`,
        `Il conto verrà eliminato insieme a ${quanti}. Il saldo di ${euro(conto.saldo)} uscirà dal patrimonio. Non si può annullare.`,
        async () => { await api('DELETE', '/conti/' + conto.id); this.avvisa(`Conto «${conto.nome}» eliminato`); });
    },

    apriSaldo(conto) {
      this.erroreModulo = '';
      this.modale = { tipo: 'saldo', conto, f: { saldo: conto.saldo.toFixed(2).replace('.', ',') } };
    },
    notaDifferenza() {
      const m = this.modale;
      if (!m || m.tipo !== 'saldo') return '';
      const t = leggiNumero(m.f.saldo);
      if (!t) return 'Scrivi il saldo che vedi adesso sul conto: la differenza viene registrata come rettifica.';
      const differenza = Math.round((Number(t) - m.conto.saldo) * 100) / 100;
      if (!differenza) return 'Nessuna differenza: verranno aggiornate solo data e ora del controllo.';
      return 'Verrà registrata una rettifica di ' + euroSegno(differenza) + ' con la data di oggi.';
    },
    salvaSaldo() {
      const m = this.modale;
      return this.invia(() => api('POST', `/conti/${m.conto.id}/saldo`, { saldo: numeroDa(m.f.saldo, 'Saldo') }), 'Saldo aggiornato');
    },

    /* ----------------------------------------------------------- movimenti */

    async caricaMovimenti() {
      try {
        const esito = await api('GET', '/movimenti' + (this.filtroConto ? '?conto_id=' + this.filtroConto : ''));
        this.movimenti = esito.movimenti;
        this.movimentiTotali = esito.totale;
        this.categorie = esito.categorie;
      } catch (e) { /* l'elenco precedente resta visibile */ }
    },
    apriMovimento(movimento, tipo, contoId) {
      this.erroreModulo = '';
      if (movimento) {
        const fisso = ['rettifica', 'saldo_iniziale'].includes(movimento.tipo) ? movimento.tipo : null;
        const importo = fisso ? movimento.importo : Math.abs(movimento.importo);
        this.modale = {
          tipo: 'movimento', id: movimento.id, fisso,
          f: { tipo: movimento.tipo, conto_id: String(movimento.conto_id), data: movimento.data,
               importo: importo.toFixed(2).replace('.', ','), descrizione: movimento.descrizione, categoria: movimento.categoria },
        };
        return;
      }
      const conto = contoId || this.filtroConto || (this.dati.conti[0] && this.dati.conti[0].id);
      this.modale = {
        tipo: 'movimento', id: null, fisso: null,
        f: { tipo, conto_id: String(conto || ''), data: this.dati.oggi, importo: '', descrizione: '', categoria: '' },
      };
    },
    salvaMovimento() {
      const m = this.modale;
      return this.invia(async () => {
        const corpo = { ...m.f, conto_id: Number(m.f.conto_id), importo: numeroDa(m.f.importo, 'Importo') };
        if (m.id) await api('PUT', '/movimenti/' + m.id, corpo);
        else await api('POST', '/movimenti', corpo);
      }, m.id ? 'Movimento modificato' : 'Movimento registrato');
    },
    eliminaMovimento(movimento) {
      if (movimento.gruppo) {
        const importo = euro(Math.abs(movimento.importo));
        return this.eliminaRiga('Eliminare il trasferimento?',
          `Trasferimento di ${importo} del ${dataIt(movimento.data)} tra «${movimento.conto}» e «${movimento.controparte}». Spariscono entrambi i movimenti e i due saldi vengono ricalcolati.`,
          '/movimenti/' + movimento.id, `Eliminato: trasferimento di ${importo} del ${dataIt(movimento.data)}`);
      }
      const descrizione = `${this.nomiMovimento[movimento.tipo]} di ${euroSegno(movimento.importo)} del ${dataIt(movimento.data)}`;
      return this.eliminaRiga('Eliminare il movimento?',
        `${descrizione} su «${movimento.conto}». Il saldo verrà ricalcolato.`,
        '/movimenti/' + movimento.id, `Eliminato: ${descrizione.charAt(0).toLowerCase() + descrizione.slice(1)}`);
    },
    titoloMovimento(m) {
      if (m.gruppo && m.controparte) return 'Trasferimento ' + (m.importo < 0 ? '→ ' : '← ') + m.controparte;
      return m.descrizione || this.nomiMovimento[m.tipo];
    },
    dettaglioMovimento(m) {
      const parti = [dataIt(m.data), m.conto];
      if (m.gruppo && m.descrizione) parti.push(m.descrizione);
      if (m.categoria) parti.push(m.categoria);
      if (!m.gruppo && m.descrizione) parti.push(this.nomiMovimento[m.tipo].toLowerCase());
      return parti.join(' · ');
    },
    apriTrasferimento(movimento) {
      this.erroreModulo = '';
      if (movimento) {      // il lato negativo è la partenza
        const parte = movimento.importo < 0;
        const questo = String(movimento.conto_id), altro = String(movimento.controparte_id);
        this.modale = {
          tipo: 'trasferimento', id: movimento.gruppo,
          f: { da_conto_id: parte ? questo : altro, a_conto_id: parte ? altro : questo, data: movimento.data,
               importo: Math.abs(movimento.importo).toFixed(2).replace('.', ','), descrizione: movimento.descrizione },
        };
        return;
      }
      const conti = this.dati.conti;
      const da = this.filtroConto || (conti[0] && conti[0].id);
      const a = (conti.find(c => String(c.id) !== String(da)) || {}).id;
      this.modale = {
        tipo: 'trasferimento', id: null,
        f: { da_conto_id: String(da || ''), a_conto_id: String(a || ''), data: this.dati.oggi, importo: '', descrizione: '' },
      };
    },
    salvaTrasferimento() {
      const m = this.modale;
      return this.invia(async () => {
        const corpo = { ...m.f, da_conto_id: Number(m.f.da_conto_id), a_conto_id: Number(m.f.a_conto_id),
                        importo: numeroDa(m.f.importo, 'Importo') };
        if (m.id) await api('PUT', '/trasferimenti/' + m.id, corpo);
        else await api('POST', '/trasferimenti', corpo);
      }, m.id ? 'Trasferimento modificato' : 'Trasferimento registrato');
    },
};
