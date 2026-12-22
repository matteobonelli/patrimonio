/* Rendimento delle posizioni, mostrato nella loro scheda. Parte dell'oggetto dell'applicazione: vedi app.js.
   (Le carte e i grafici della vecchia Home e di Analisi sono stati tolti il 29/11/2026.) */

import { num, euro, euroSegno, pct, dataIt } from './formati.js'
import { api } from './server.js'

export const sezionePanoramica = {
    async caricaRendimento() {
      try { this.rendimento = await api('GET', '/rendimento'); } catch (e) { /* il server vecchio non lo ha: la carta resta nascosta */ }
    },
    /** «Investito 1.000 € · oggi 1.100 € · +10,0% · +10,0% l'anno · stessi importi in ETF globale: +50 € → tu sei avanti di 50 €». */
    rendimentoPosizione(r) {
      const parti = ['Investito ' + euro(r.investito) + ' · oggi ' + euro(r.valore)];
      if (r.guadagno_pct != null) parti.push(pct(r.guadagno_pct));
      parti.push(r.annuo_pct != null ? pct(r.annuo_pct) + ' l\'anno' : 'annuo dopo un anno (dal ' + dataIt(r.dal) + ')');
      if (r.e_il_benchmark) {
        parti.push('è lo stesso ETF usato come confronto: nessun confronto da fare');
      } else if (r.benchmark) {
        const d = Number(r.benchmark.differenza);
        parti.push('stessi importi in ETF globale: ' + euroSegno(r.benchmark.guadagno) + ' → tu sei ' + (d >= 0 ? 'avanti' : 'indietro') + ' di ' + euro(Math.abs(d)));
      }
      return parti.join(' · ');
    },
    /** «Se vendi oggi restano circa 1.073 € (imposta 26 €, spread 0,8% 8 €, commissione 1 €)». */
    nettoPosizione(r) {
      const v = r.vendita;
      const costi = ['imposta ' + euro(v.imposta)];
      if (Number(v.spread) > 0) costi.push('spread ' + num(v.spread_pct, 1, 2) + '% ' + euro(v.spread));
      costi.push('commissione ' + euro(v.commissione));
      return 'Se vendi oggi restano circa ' + euro(v.netto) + ' (' + costi.join(', ') + ')';
    },
};
