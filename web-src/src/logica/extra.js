/* Profilo delle posizioni, avvisi, rendimento della posizione, pagina da condividere ed estratti conto.
   Parte dell'oggetto dell'applicazione: vedi app.js. */

import { num, euro, pct, dataIt, numeroDa, campo } from './formati.js'
import { api } from './server.js'

export const sezioneExtra = {
    /* ----------------------------------------- profilo e nota di una posizione */

    apriProfilo() {
      this.erroreModulo = '';
      const p = this.pos;
      this.modale = { tipo: 'profilo', s: p, f: { paese: p.paese || '', settore: p.settore || '', nota_libera: p.nota_libera || '' } };
    },
    salvaProfilo() {
      const m = this.modale;
      return this.invia(() => api('PUT', `/strumenti/${m.s.id}/profilo`, m.f), 'Profilo salvato');
    },
    get paesiNoti() {
      return [...new Set(['Stati Uniti', 'Italia', 'Europa', 'Mondo', 'Giappone', 'Cina', 'Mercati emergenti',
                          ...this.dati.posizioni.map((p) => p.paese).filter(Boolean)])];
    },
    get settoriNoti() {
      return [...new Set(['Tecnologia', 'Finanza', 'Sanità', 'Energia', 'Beni di consumo', 'Industria', 'Immobiliare',
                          'Materie prime', 'Diversificato', ...this.dati.posizioni.map((p) => p.settore).filter(Boolean)])];
    },

    /* -------------------------------------------- avvisi (pareggio delle azioni) */

    /** Avvisi scattati: la posizione ha toccato lo stop o il target scelto nella modifica dello strumento. */
    get avvisiPrezzo() {
      return (this.dati.avvisi_prezzo || []).map((a) => {
        if (a.lato === 'pareggio') {
          return {
            ...a, chiave: 'p' + a.id, forte: euro(a.guadagno_netto_eur), testo: ' è tornato in pari: ',
            coda: ` di guadagno, già tolta la commissione di vendita (${euro(a.commissione_eur)}).`,
          };
        }
        const nota = a.nota ? ' · ' + a.nota : '';
        return {
          ...a, chiave: 's' + a.id, forte: this.prezzo(a.prezzo, a), soglia_testo: this.prezzo(a.soglia, a),
          testo: a.lato === 'sotto' ? ' è sceso a ' : ' è salito a ',
          coda: (a.tipo_stop === 'trailing' ? ' (sotto il trailing stop ' : ' (soglia ') + this.prezzo(a.soglia, a) + ')' + nota,
        };
      });
    },

    /* ------------------------------------- rendimento e confronto per posizione */

    get rendimentoPos() {
      return ((this.rendimento || {}).posizioni || []).find((r) => r.id === this.dettaglioId) || null;
    },

    /* -------------------------------------------- pagina da condividere (solo lettura) */

    /** Scarica un file HTML con il quadro del patrimonio, senza modifiche possibili e senza collegamento all'app. */
    scaricaIstantanea(conImporti) {
      const e = (t) => String(t == null ? '' : t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
      const d = this.dati;
      const tot = Number(d.totale) || 0;
      const righe = this.posizioniAperte.map((p) =>
        `<tr><td>${e(p.nome)}</td><td class="n">${p.valore_eur == null || !tot ? '—' : num(p.valore_eur / tot * 100, 1, 1) + '%'}</td>` +
        (conImporti ? `<td class="n">${e(euro(p.valore_eur))}</td>` : '') +
        `<td class="n">${p.guadagno_pct == null ? '—' : e(pct(p.guadagno_pct))}</td></tr>`).join('');
      const quote = d.ripartizione.filter((r) => r.valore > 0).map((r) =>
        `<tr><td>${e(r.nome)}</td><td class="n">${num(r.quota, 1, 1)}%</td>${conImporti ? `<td class="n">${e(euro(r.valore))}</td>` : ''}</tr>`).join('');
      const html = `<!doctype html><html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Patrimonio al ${e(dataIt(d.oggi))}</title>
<style>body{font:16px/1.5 system-ui,sans-serif;max-width:720px;margin:2rem auto;padding:0 1rem;color:#1c1b19;background:#f3f1ec}
h1{font:600 1.4rem Georgia,serif}h2{font-size:1rem;margin-top:2rem}.tot{font:500 2.4rem Georgia,serif}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden}td,th{padding:.5rem .75rem;border-bottom:1px solid #e6e2d8;text-align:left}
th{font-size:.8rem;color:#68645b;font-weight:600}.n{text-align:right;font-variant-numeric:tabular-nums}p.nota{font-size:.8rem;color:#68645b}</style></head><body>
<h1>Patrimonio · ${e(dataIt(d.oggi))}</h1>
${conImporti ? `<div class="tot">${e(euro(tot))}</div>` : '<p class="nota">Importi nascosti: sono mostrate solo le percentuali.</p>'}
<h2>Ripartizione</h2><table><tr><th>Classe</th><th class="n">Quota</th>${conImporti ? '<th class="n">Valore</th>' : ''}</tr>${quote}</table>
<h2>Investimenti</h2><table><tr><th>Titolo</th><th class="n">Quota</th>${conImporti ? '<th class="n">Valore</th>' : ''}<th class="n">Guadagno</th></tr>${righe}</table>
<p class="nota">Fotografia di sola lettura, creata il ${e(dataIt(d.oggi))}: non si aggiorna e non è collegata all'app. Non è un consiglio di investimento.</p></body></html>`;
      const link = document.createElement('a');
      link.href = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }));
      link.download = 'patrimonio-' + d.oggi + (conImporti ? '' : '-senza-importi') + '.html';
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 2000);
      this.avvisa('Pagina scaricata');
    },

    /* ------------------------------------------------ importazione degli estratti conto */

    scegliEstratto(evento) {
      const file = evento.target.files[0];
      evento.target.value = '';
      if (!file) return;
      const lettore = new FileReader();
      lettore.onload = () => {
        const contenuto = String(lettore.result).split(',')[1] || '';
        this.erroreModulo = '';
        this.modale = { tipo: 'estratto', nome: file.name, contenuto, conto_id: '', saldo_reale: '', anteprima: null, lavoro: false };
        this.anteprimaEstratto();
      };
      lettore.onerror = () => this.avvisa('Non riesco a leggere il file', 'errore');
      lettore.readAsDataURL(file);
    },
    /** Apre l'anteprima di un estratto trovato nella cartella scelta (carta Da fare). */
    async apriEstrattoTrovato(nome) {
      try {
        const f = await api('POST', '/estratti/cartella/file', { nome });
        this.erroreModulo = '';
        this.modale = { tipo: 'estratto', nome, contenuto: f.contenuto, conto_id: '', saldo_reale: '', anteprima: null, lavoro: false };
        this.anteprimaEstratto();
      } catch (e) { this.avvisa(e.message, 'errore'); }
    },
    corpoEstratto(conferma) {
      const m = this.modale;
      return { contenuto: m.contenuto, conto_id: m.conto_id === '' ? '' : Number(m.conto_id),
               saldo_reale: m.saldo_reale ? numeroDa(m.saldo_reale, 'Saldo') : '', conferma };
    },
    async anteprimaEstratto() {
      const m = this.modale;
      m.lavoro = true;
      this.erroreModulo = '';
      try {
        const a = await api('POST', '/estratti/anteprima', this.corpoEstratto(false));
        if (this.modale !== m) return;
        m.anteprima = a;
        if (m.conto_id === '' && a.conto_suggerito) m.conto_id = String(a.conto_suggerito);
      } catch (e) { this.erroreModulo = e.message; } finally { m.lavoro = false; }
    },
    get estrattoPuoImportare() {
      const a = this.modale && this.modale.anteprima;
      if (!a) return false;
      const dacontrollare = a.strumenti.some((s) => s.azione === 'da controllare');
      const novita = a.operazioni_nuove || a.operazioni_collegate || (a.operazioni_corrette || []).length || a.movimenti.length || a.dividendi.length
        || (a.saldo && a.saldo.rettifica);
      return !dacontrollare && !!novita && !(a.saldo === null && a.tipo === 'bancademo');
    },
    importaEstratto() {
      const m = this.modale;
      return this.invia(async () => {
        const r = await api('POST', '/estratti/importa', this.corpoEstratto(true));
        const s = r.scritto;
        const parti = [];
        if (s.operazioni) parti.push(s.operazioni + ' operazioni');
        if (s.corrette) parti.push(s.corrette + (s.corrette === 1 ? ' acquisto corretto' : ' acquisti corretti'));
        if (s.movimenti) parti.push(s.movimenti + ' movimenti');
        if (s.dividendi) parti.push(s.dividendi + ' dividendi');
        this.avvisa('Importato: ' + (parti.join(', ') || 'nulla di nuovo') + '. Copia di sicurezza fatta.');
        this.profiliAutoTentati = false;
        this.profiliAutomatici();
      });
    },

    /* ------------------------------------------------ paese e settore automatici */

    profiliAutoTentati: false,
    /** Chiede al server di compilare paese e settore delle posizioni che ne sono prive (una volta per sessione). */
    async profiliAutomatici() {
      if (this.profiliAutoTentati) return;
      const mancano = this.dati.posizioni.some((p) => !p.chiusa && !p.paese && !p.settore);
      if (!mancano) return;
      this.profiliAutoTentati = true;
      try { await api('POST', '/profili/automatici', {}); } catch (e) { /* server non riavviato o Yahoo non raggiungibile */ }
    },
};
