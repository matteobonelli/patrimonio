/* Elenco e dettaglio delle posizioni, modalità riservata. Parte dell'oggetto dell'applicazione: vedi app.js. */

import { riservatoOra, impostaRiservato, quantita, euro, dataIt, giornoLocale, oraIt, campo } from './formati.js'
import { POSIZIONE_VUOTA, DETTAGLIO_VUOTO, NOMI_CLASSE, RUOLI, NOMI_STATO_LIMITE } from './costanti.js'
import { api } from './server.js'

export const sezionePosizioni = {
    /* ----------------------------------------------------------- posizioni */

    get posizioniAperte() {
      return this.dati.posizioni.filter((p) => !p.chiusa);
    },
    get posizioniChiuse() {
      return this.dati.posizioni.filter((p) => p.chiusa);
    },
    get posizioniOrdinate() {
      const elenco = [...this.posizioniAperte];
      if (this.ordine === 'nome') {
        elenco.sort((a, b) => a.nome.localeCompare(b.nome, 'it'));
        return this.ordineInverso ? elenco.reverse() : elenco;
      }
      // «Oggi» e «Rendimento» ordinano per percentuale, «Valore» per euro: di norma dal più alto.
      const campo = { rendimento: 'guadagno_pct', oggi: 'var_giorno_pct' }[this.ordine] || 'valore_eur';
      const verso = this.ordineInverso ? 1 : -1;
      // Le posizioni senza il dato restano in fondo in entrambi i versi.
      return elenco.sort((a, b) => (a[campo] == null) - (b[campo] == null) || verso * (a[campo] - b[campo]));
    },
    ordinaPer(criterio) {
      if (this.ordine === criterio) this.ordineInverso = !this.ordineInverso;
      else { this.ordine = criterio; this.ordineInverso = false; }
      try { localStorage.setItem('ordine', this.ordine); } catch (e) { /* non indispensabile */ }
    },
    get pos() {
      return this.dati.posizioni.find((p) => p.id === this.dettaglioId) || POSIZIONE_VUOTA;
    },
    /** Carico medio e prezzo attuale come testo, nella valuta dello strumento. */
    caricoElenco(p) {
      if (p.valuta === 'EUR' || p.quotazione === 'percentuale' || !p.quantita || p.costo_eur == null) return { testo: this.prezzo(p.prezzo_medio, p), sotto: '' };
      return { testo: euro(p.costo_eur / p.quantita), sotto: this.prezzo(p.prezzo_medio, p) };
    },
    prezzoElenco(p) {
      if (p.valuta === 'EUR' || p.quotazione === 'percentuale' || !p.cambio) return { testo: this.prezzo(p.prezzo, p), sotto: '' };
      return { testo: euro(p.prezzo / p.cambio), sotto: this.prezzo(p.prezzo, p) };
    },
    nomeStato(stato) { return NOMI_STATO_LIMITE[stato] || ''; },
    sottotitolo(p) {
      return [p.sigla, NOMI_CLASSE[p.classe], p.borsa, RUOLI[p.ruolo]].filter(Boolean).join(' · ');
    },

    /** Stato da mostrare: tiene conto anche del collegamento con l'app e del cambio. */
    statoVista(p) {
      if (['ok', 'chiuso'].includes(p.stato) && (this.vecchio || p.cambio_stato === 'ritardo')) return 'ritardo';
      return p.stato;
    },
    statoTesto(p) {
      if (p.chiusa) return '';          // una posizione venduta non ha un prezzo da seguire
      const stato = this.statoVista(p);
      if (stato === 'chiuso') return 'mercato chiuso';
      if (stato === 'manuale') return 'prezzo manuale del ' + dataIt(p.data_manuale);
      if (stato === 'non_disponibile') return 'non disponibile';
      if (stato === 'ritardo') {
        if (p.stato !== 'ritardo' && !this.vecchio) return 'cambio in ritardo';
        const giorno = giornoLocale(p.ora_scaricamento);
        return 'in ritardo · ' + (giorno === this.dati.oggi ? '' : dataIt(giorno).slice(0, 5) + ' ') + oraIt(p.ora_scaricamento);
      }
      return '';
    },
    orarioPrezzo(p) {
      if (p.chiusa) return '';
      const stato = this.statoVista(p);
      let testo = '';
      // Yahoo può avere qualche minuto di ritardo: si mostra l'ora della quotazione, non del download.
      const eu = p.prezzo_europeo;
      if (eu && (stato === 'ok' || stato === 'chiuso')) {
        // Prezzo di una borsa europea mentre gli USA sono chiusi: lo si dice in chiaro.
        testo = 'borsa europea (' + eu.simbolo + ') ' + (stato === 'ok' ? 'alle ' : 'chiusura ' + dataIt(giornoLocale(eu.ora)).slice(0, 5) + ' ') + oraIt(eu.ora, true);
      } else if (stato === 'ok') testo = 'alle ' + oraIt(p.fonte === 'yahoo' && p.ora_quotazione ? p.ora_quotazione : p.ora_scaricamento, true);
      else if (stato === 'chiuso') testo = 'chiusura del ' + dataIt(giornoLocale(p.ora_quotazione)).slice(0, 5);
      else if (stato === 'non_disponibile' && p.motivo) testo = p.motivo;
      if (p.valuta !== 'EUR' && p.cambio_fonte === 'bce' && p.cambio_data) {
        testo += (testo ? ' · ' : '') + 'cambio BCE del ' + dataIt(p.cambio_data).slice(0, 5);
      }
      return testo;
    },
    /** gg/mm dell'ultima seduta, quando la variazione giornaliera non è di oggi; altrimenti ''. */
    giornoSeduta(p) {
      if (p.seduta_oggi || p.var_giorno_pct == null || !p.ora_quotazione) return '';
      return dataIt(giornoLocale(p.ora_quotazione)).slice(0, 5);
    },
    notaSeduta(p) {
      const giorno = this.giornoSeduta(p);
      return giorno ? 'seduta del ' + giorno : '';
    },
    /** Negli elenchi «mercato chiuso» non ha un'etichetta sua: lo dice già «chiusura del gg/mm». */
    statoElenco(p) {
      return this.statoVista(p) === 'chiuso' ? '' : this.statoTesto(p);
    },
    /** Stato del prezzo in poche lettere, per la riga compatta del telefono. */
    statoCorto(p) {
      const stato = this.statoVista(p);
      if (stato === 'manuale') return 'manuale ' + dataIt(p.data_manuale).slice(0, 5);
      if (stato === 'non_disponibile') return 'senza prezzo';
      return stato === 'ritardo' ? 'in ritardo' : '';
    },
    /** Quantità per gli elenchi: quattro decimali bastano, sei per le frazioni (0,012345 BTC). */
    quantitaBreve(q) {
      return quantita(q, Math.abs(Number(q)) < 1 ? 6 : 4);
    },
    quantita,

    /* --------------------------------------------------------- modalità riservata */

    get riservato() {
      return riservatoOra();
    },
    cambiaRiservato() {
      impostaRiservato(!riservatoOra());
      this.avvisa(riservatoOra() ? 'Importi nascosti' : 'Importi visibili');
    },
    notaCambio(p) {
      if (p.cambio == null) return 'non disponibile';
      if (p.cambio_fonte === 'bce') return 'BCE del ' + dataIt(p.cambio_data);
      return p.cambio_stato === 'ritardo' ? 'in ritardo' : 'aggiornato';
    },

    async apriPosizione(id) {
      this.vista = 'investimenti';
      history.replaceState(null, '', '#investimenti');
      this.dettaglio = DETTAGLIO_VUOTO;
      this.dettaglioId = id;
      window.scrollTo(0, 0);
      this.caricaAndamento();             // anche questo in parallelo (può scaricare lo storico)
      if (!this.rendimento) this.caricaRendimento();
      await this.caricaDettaglio();
    },
    chiudiPosizione() {
      this.dettaglioId = null;
      this.dettaglio = DETTAGLIO_VUOTO;
      this.chiudiAndamento();
    },
    async caricaDettaglio() {
      const id = this.dettaglioId;
      if (!id) return;
      try {
        const d = await api('GET', '/strumenti/' + id);
        if (this.dettaglioId === id) this.dettaglio = d;
      } catch (e) {
        if (e.codice === 'non_trovato') this.chiudiPosizione();
      }
    },
};
