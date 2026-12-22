/* Contabilità per comparti e casse (server versione 27, rotte /api/v2): cruscotto, movimenti, ribilanciamento,
   strumenti, quotazioni, comparti e qualità dei dati. Parte dell'oggetto dell'applicazione: vedi app.js.
   Se il server non conosce ancora /api/v2 (app non riavviata dopo l'aggiornamento) `v2.attivo` è false e
   le schermate nuove mostrano solo l'invito a riavviare; quelle vecchie funzionano come prima. */

import { api } from './server.js'
import { campo, dataIt, euro, numeroDa } from './formati.js'

const ricorda = (chiave, valore) => { try { localStorage.setItem('v2.' + chiave, valore) } catch (e) { /* facoltativo */ } }
const ricordato = (chiave, predefinito) => { try { return localStorage.getItem('v2.' + chiave) ?? predefinito } catch (e) { return predefinito } }

export const NOMI_NATURA = {
  versamento: 'Versamento', prelievo: 'Prelievo', dividendo: 'Dividendo', cedola: 'Cedola', interessi: 'Interessi',
  commissione: 'Commissione', imposta: 'Imposta', rimborso: 'Rimborso', regolamento: 'Regolamento',
  saldo_iniziale: 'Saldo iniziale', rettifica: 'Rettifica', trasferimento: 'Trasferimento',
}
export const NOMI_OPERAZIONE = { acquisto: 'Acquisto', vendita: 'Vendita', rimborso: 'Rimborso', trasferimento: 'Trasferimento' }
export const NOMI_STATO = { disponibile: 'Disponibile', stimato: 'Stimato', non_disponibile: 'Non disponibile', mancante: 'Mancante' }
/** Cosa fare per un'asset class secondo la regola a tre zone, in parole (Ribilanciamento e Dashboard). */
/** «Mesi per tornare in verde» (campo `rientro` della simulazione, server con dati v30 aggiornato): una frase.
 *  Prezzi fermi: è un ordine di grandezza, non una previsione. */
export function testoRientro(r, scenario = false) {
  if (!r) return ''
  const prezzi = scenario ? 'con i prezzi dello scenario' : 'ai prezzi di oggi'
  if (r.mesi === null) return `con il solo PAC di ${euro(r.pac, 0)} al mese, ${prezzi}, non torna tutto in verde entro ${r.limite} mesi.`
  const mesi = r.mesi === 1 ? 'circa 1 mese' : `circa ${r.mesi} mesi`
  const dettaglio = r.classi.length > 1
    ? ' (' + r.classi.map(c => c.nome + (c.mesi === null ? ' oltre ' + r.limite + ' mesi' : ' al ' + c.mesi + '° mese')).join(', ') + ')' : ''
  return `con il PAC indirizzato di ${euro(r.pac, 0)} al mese, ${prezzi}, torna tutto in verde in ${mesi}${dettaglio}` +
    (r.rossa ? ', senza PIC: in zona rossa la regola chiede anche un PIC o una vendita.' : '.')
}

export function cosaFareZona(z) {
  if (!z) return ''
  if (z.indicazione === 'pac_normale') return 'In fascia: PAC normale'
  if (z.indicazione === 'pac_indirizzato') return 'Sotto la fascia: indirizza il PAC qui'
  if (z.indicazione === 'sospendi_acquisti') return 'Sopra la fascia: sospendi gli acquisti'
  if (z.indicazione === 'pic') return z.importo ? 'PIC di circa ' + euro(z.importo, 0) + " per tornare all'obiettivo" : "PIC: manca l'obiettivo della classe"
  if (z.indicazione === 'vendi') {
    const base = z.importo ? 'Vendi circa ' + euro(z.importo, 0) : 'Vendi'
    return z.versamento_alternativo ? base + ' (senza vendere servirebbero ' + euro(z.versamento_alternativo, 0) + ' sul resto)' : base
  }
  return ''
}
export const NOMI_USO ={ esclusiva: 'Esclusiva', condivisa: 'Condivisa', indipendente: 'Indipendente' }

/** Il PAC del mese diviso per strumento, dalla simulazione con il PAC salvato (usa_pac): la stessa divisione della
 *  carta «PAC di questo mese» e della finestra «Registra il PAC».
 *  stato: verde (PAC normale, secondo gli obiettivi) o gialla/rossa (PAC indirizzato, gli acquisti della simulazione).
 *  normale: [{strumento_id, nome, importo}]; con la quota minima (dati v32) lo strumento della quota prende almeno la
 *  quota e gli altri si dividono il resto in proporzione. indirizzato: gli acquisti della simulazione. */
export function divisionePac(sim) {
  const pac = (sim && sim.stato === 'ok' && 'pac_mensile' in sim) ? sim.pac_mensile : null
  const zone = ((sim && sim.classi) || []).filter(c => c.zona).map(c => c.zona.zona)
  const stato = zone.includes('rossa') ? 'rossa' : zone.includes('gialla') ? 'gialla' : 'verde'
  const quota = (sim && sim.quota_minima) || null
  let normale = []
  if (pac !== null) {
    const righe = ((sim && sim.righe) || []).filter(r => r.obiettivo_pct > 0)
      .map(r => ({ strumento_id: r.strumento_id, nome: r.nome, importo: pac * r.obiettivo_pct / 100 }))
    const sua = quota && righe.find(r => r.strumento_id === quota.strumento_id)
    if (!quota || (sua && sua.importo >= quota.importo)) normale = righe
    else {
      const altri = righe.filter(r => r !== sua)
      const fattore = (pac - quota.importo) / (altri.reduce((s, r) => s + r.importo, 0) || 1)
      normale = [...(sua ? [{ ...sua, importo: quota.importo }] : [{ strumento_id: quota.strumento_id, nome: quota.nome, importo: quota.importo }]),
                 ...altri.map(r => ({ ...r, importo: r.importo * fattore }))]
    }
  }
  const indirizzato = ((sim && sim.righe) || []).filter(r => r.azione === 'acquista')
    .map(r => ({ strumento_id: r.strumento_id, nome: r.nome, importo: r.importo }))
  return { pac, stato, quota, normale, indirizzato, daComprare: stato === 'verde' ? normale : indirizzato }
}

/** Quantità per un importo in euro: importo × cambio / (prezzo × fattore), con al massimo 8 decimali. */
export function quantitaPer(importo, prezzo, cambio = 1, fattore = 1) {
  if (!(importo > 0) || !(prezzo > 0)) return null
  return Number((importo * (cambio || 1) / (prezzo * (fattore || 1))).toFixed(8))
}

const LIMITI_FASCIA = ['rossa_min', 'verde_min', 'verde_max', 'rossa_max']

/** Fasce dal server ({classe: {limite: numero|null}}) a testi da modificare con la virgola. */
function fasceInTesto(fasce) {
  const r = {}
  for (const [classe, limiti] of Object.entries(fasce)) {
    r[classe] = {}
    for (const k of LIMITI_FASCIA) r[classe][k] = limiti[k] == null ? '' : String(limiti[k]).replace('.', ',')
  }
  return r
}

export function statoV2() {
  return {
    attivo: null,                 // null = non ancora verificato
    struttura: null,
    perimetro: ricordato('perimetro', 'tutto'),
    periodo: ricordato('periodo', 'inizio'),
    dal: '', al: '',
    telquel: ricordato('telquel', '1') === '1',
    indicatori: null, serie: null, movimenti: null, quotazioni: null, qualita: null,
    andamento: null,              // strumenti in portafoglio e venduti (Strumenti e Storico); { assente: true } = server vecchio
    obiettivi: {}, riserva: '1', modalita: 'nuovi_fondi', nuoviFondi: '', simulazione: null, obiettiviCambiati: false,
    pacMese: null,        // «PAC di questo mese» e zone (Dashboard e Ribilanciamento): {perimetro, sim}; null = non letti
    pacMensile: '', pacDisponibile: false,   // PAC mensile salvato per perimetro; false = server senza (versione < 30)
    pacQuotaPct: '', pacQuotaStrumento: '', pacQuotaDisponibile: false,   // quota minima del PAC su uno strumento (versione 32)
    rate: { extra: '', pac: '', mesi: 6, risultato: null },   // confronto «tutto subito o in N mesi»
    movimentoAzioni: 0,   // scenario «e se il mercato si muove?», in % sull'azionario; 0 = prezzi di oggi
    riservaFissa: '', riservaFissaDisponibile: false,   // riserva fissa in euro; false = server senza (versione < 29)
    fasce: {}, fasceDisponibili: false,   // fasce per asset class (testi); false = server senza fasce (versione < 28)
    caricando: false, errore: '', caricatoIl: 0,   // caricatoIl: ora dell'ultimo caricamento (per non ripeterlo al ritorno sulla finestra)
    filtri: { genere: '', testo: '', comparto: '' },
    ordine: { campo: 'valore', inverso: true },
    vistaAllocazione: ricordato('vistaAllocazione', 'anello'),
    filtroQualita: 'aperta',
    aperta: null,                 // riga espansa nelle tabelle
  }
}

export const sezioneContabilita = {
  async v2Verifica() {
    try {
      const r = await api('GET', '/v2/versione')
      this.v2.attivo = r && r.api >= 2
    } catch (e) {
      this.v2.attivo = false
    }
    if (this.v2.attivo) await this.v2CaricaStruttura()
    return this.v2.attivo
  },
  /** Andamento per strumento (in portafoglio e venduti). Un server senza la rotta (prima del riavvio) risponde 404. */
  async v2CaricaAndamento() {
    try {
      this.v2.andamento = await api('GET', '/v2/andamento-strumenti?telquel=' + (this.v2.telquel ? '1' : '0'))
    } catch (e) {
      if (e.stato === 404 || e.stato === 405) this.v2.andamento = { assente: true }
      else throw e
    }
  },
  async v2CaricaStruttura() {
    try {
      this.v2.struttura = await api('GET', '/v2/struttura')
      if (!this.v2.struttura.perimetri.some(p => p.chiave === this.v2.perimetro)) this.v2.perimetro = 'tutto'
    } catch (e) { this.v2.errore = e.message }
  },
  parametriV2() {
    const v = this.v2
    const q = new URLSearchParams({ perimetro: v.perimetro, periodo: v.periodo, telquel: v.telquel ? '1' : '0' })
    if (v.periodo === 'personalizzato') { if (v.dal) q.set('dal', v.dal); if (v.al) q.set('al', v.al) }
    return q.toString()
  },
  /** Carica i dati che servono alla schermata `vista` (se è una di quelle nuove). */
  async v2Carica(vista = this.vista) {
    if (!this.v2.attivo) return
    const v = this.v2
    v.caricando = true
    v.caricatoIl = Date.now()
    v.errore = ''
    try {
      if (vista === 'cruscotto') {
        if (v.periodo === 'personalizzato' && !v.dal) { v.caricando = false; return }
        const q = this.parametriV2()
        const [ind, serie] = await Promise.all([api('GET', '/v2/indicatori?' + q), api('GET', '/v2/serie?' + q)])
        v.indicatori = ind
        v.serie = serie
        if (!v.qualita) this.v2CaricaQualita()
        this.v2CaricaPac()
      } else if (vista === 'movimenti') {
        v.movimenti = await api('GET', '/v2/movimenti?perimetro=' + encodeURIComponent(v.perimetro))
      } else if (vista === 'quotazioni') {
        v.quotazioni = await api('GET', '/v2/quotazioni')
      } else if (vista === 'ribilanciamento') {
        const [ob, ind] = await Promise.all([
          api('GET', '/v2/obiettivi?perimetro=' + encodeURIComponent(v.perimetro)),
          api('GET', '/v2/indicatori?perimetro=' + encodeURIComponent(v.perimetro) + '&periodo=inizio'),
        ])
        if (!v.obiettiviCambiati) {
          v.obiettivi = Object.fromEntries(Object.entries(ob.obiettivi).map(([k, x]) => [k, String(x).replace('.', ',')]))
          v.riserva = String(ob.riserva_pct).replace('.', ',')
          v.fasce = fasceInTesto(ob.fasce || {})
          v.riservaFissa = ob.riserva_fissa ? String(ob.riserva_fissa).replace('.', ',') : ''
        }
        v.riservaFissaDisponibile = 'riserva_fissa' in ob
        v.fasceDisponibili = 'fasce' in ob
        v.pacDisponibile = 'pac_mensile' in ob
        if (!v.obiettiviCambiati) v.pacMensile = ob.pac_mensile ? String(ob.pac_mensile).replace('.', ',') : ''
        v.pacQuotaDisponibile = 'pac_quota_minima_pct' in ob
        if (!v.obiettiviCambiati) {
          v.pacQuotaPct = ob.pac_quota_minima_pct ? String(ob.pac_quota_minima_pct).replace('.', ',') : ''
          v.pacQuotaStrumento = ob.pac_quota_minima_strumento_id ? String(ob.pac_quota_minima_strumento_id) : ''
        }
        if (!v.rate.pac && v.pacMensile) v.rate.pac = v.pacMensile    // il confronto parte dal PAC salvato
        v.indicatori = ind
        this.v2CaricaPac()
      } else if (vista === 'archivio') {
        await this.v2CaricaQualita()
      } else if (['strumenti', 'storico'].includes(vista)) {
        await Promise.all([this.v2CaricaStruttura(), this.v2CaricaAndamento()])
      } else if (vista === 'comparti') {
        await this.v2CaricaStruttura()
      }
    } catch (e) {
      v.errore = e.message
    } finally {
      v.caricando = false
    }
  },
  /** Tutto subito o in N mesi: un importo extra investito in una volta o a rate, con il PAC normale che continua. */
  async v2ConfrontaRate() {
    const v = this.v2
    const r = v.rate
    try {
      r.risultato = await api('POST', '/v2/ribilanciamento/rate', {
        perimetro: v.perimetro, obiettivi: this.obiettiviNumericiV2(),
        extra: numeroDa(r.extra, 'Importo extra'), pac: numeroDa(r.pac, 'PAC mensile', false) ?? 0, mesi: Number(r.mesi),
        ...(v.fasceDisponibili ? { fasce: this.fasceNumericheV2() } : {}),
        ...(Number(v.movimentoAzioni) ? { movimento_azioni: Number(v.movimentoAzioni) } : {}),
      })
    } catch (e) {
      r.risultato = { stato: 'errore', errore: e.stato === 404 ? "Il confronto non è ancora attivo nel programma in esecuzione: riavvia l'app con avvia.bat." : e.message }
    }
  },
  /** «PAC di questo mese» e zone del perimetro, con obiettivi, fasce e PAC salvati, ai prezzi di oggi: la simulazione
   *  spende solo il PAC (usa_pac). Un server senza PAC (versione < 30) ignora usa_pac e dà comunque le zone. */
  async v2CaricaPac() {
    const perimetro = this.v2.perimetro
    try {
      const sim = await api('POST', '/v2/ribilanciamento', { perimetro, modalita: 'nuovi_fondi', usa_pac: true })
      if (this.v2.perimetro === perimetro) this.v2.pacMese = { perimetro, sim }
    } catch (e) {
      if (this.v2.perimetro === perimetro) this.v2.pacMese = null
    }
  },
  async v2CaricaQualita() {
    try { this.v2.qualita = await api('GET', '/v2/qualita') } catch (e) { /* si riprova al prossimo aggiornamento */ }
  },
  /** Dopo una modifica (anche da un altro dispositivo): ricarica struttura e schermata aperta. */
  async v2Aggiorna() {
    if (!this.v2.attivo) return
    await this.v2CaricaStruttura()
    await this.v2Carica()
    if (this.vista !== 'archivio' && this.v2.qualita) this.v2CaricaQualita()
  },
  v2Scegli(campo, valore) {
    // cambiare perimetro scarta obiettivi, fasce, PAC e riserva non salvati: prima si chiede
    if (campo === 'perimetro' && valore !== this.v2.perimetro && this.v2.obiettiviCambiati) {
      this.chiedi('Cambiare perimetro senza salvare?',
        'Le modifiche a obiettivi, fasce, PAC o riserva non sono salvate e andranno perse.',
        async () => { this.conferma = null; this.v2.obiettiviCambiati = false; this.v2Scegli(campo, valore) },
        'Cambia senza salvare')
      return
    }
    this.v2[campo] = valore
    if (['perimetro', 'periodo', 'vistaAllocazione'].includes(campo)) ricorda(campo, valore)
    if (campo === 'telquel') ricorda('telquel', valore ? '1' : '0')
    if (campo === 'perimetro') { this.v2.obiettiviCambiati = false; this.v2.simulazione = null }
    if (campo !== 'vistaAllocazione') this.v2Carica()
  },
  get perimetriV2() { return (this.v2.struttura && this.v2.struttura.perimetri) || [] },
  get compartiV2() { return (this.v2.struttura && this.v2.struttura.comparti) || [] },
  get casseV2() { return (this.v2.struttura && this.v2.struttura.casse) || [] },
  get strumentiV2() { return (this.v2.struttura && this.v2.struttura.strumenti) || [] },
  nomeComparto(id) { const c = this.compartiV2.find(x => x.id === id); return c ? c.nome : '' },
  nomeCassa(id) { const c = this.casseV2.find(x => x.id === id); return c ? c.nome : '' },
  nomeClasse(id) { const c = ((this.v2.struttura && this.v2.struttura.asset_class) || []).find(x => x.id === id); return c ? c.nome : id },

  /* ------------------------------------------------------------ posizioni ordinabili */
  ordinaPosizioniV2(campo) {
    const o = this.v2.ordine
    if (o.campo === campo) o.inverso = !o.inverso
    else { o.campo = campo; o.inverso = !['nome', 'isin', 'ticker', 'comparto', 'data_prezzo'].includes(campo) }
  },
  get posizioniV2() {
    const righe = [...((this.v2.indicatori && this.v2.indicatori.posizioni) || [])]
    const { campo, inverso } = this.v2.ordine
    righe.sort((a, b) => {
      const x = a[campo], y = b[campo]
      if (x == null && y == null) return 0
      if (x == null) return 1
      if (y == null) return -1
      const r = typeof x === 'string' ? x.localeCompare(y, 'it') : x - y
      return inverso ? -r : r
    })
    return righe
  },

  /* ------------------------------------------------------------ movimenti */
  get movimentiV2() {
    const righe = (this.v2.movimenti && this.v2.movimenti.righe) || []
    const f = this.v2.filtri
    const testo = f.testo.trim().toLowerCase()
    return righe.filter(r => (!f.genere || r.genere === f.genere)
      && (!f.comparto || String(r.comparto_id) === String(f.comparto) || String(r.comparto_dest_id) === String(f.comparto))
      && (!testo || [r.strumento, r.descrizione, r.categoria, r.isin, r.cassa, r.comparto, r.tipo, r.natura].some(x => x && String(x).toLowerCase().includes(testo))))
  },
  descriviRigaV2(r) {
    if (r.genere === 'operazione') {
      const nome = NOMI_OPERAZIONE[r.tipo] || r.tipo
      return r.tipo === 'trasferimento' ? `${nome} ${r.comparto} → ${r.comparto_dest}` : nome
    }
    if (r.genere === 'dividendo') return 'Dividendo (fuori cassa)'
    return NOMI_NATURA[r.natura] || r.tipo
  },
  async v2Natura(riga, natura, comparto) {
    try {
      await api('PUT', `/v2/movimenti/${riga.id}/natura`, { natura, comparto_id: comparto === '' ? null : comparto })
      this.avvisa('Movimento classificato')
      await this.v2Carica('movimenti')
    } catch (e) { this.avvisa(e.message) }
  },

  async v2Categoria(riga, categoria) {
    const nuova = categoria.trim()
    if (nuova === (riga.categoria || '')) return
    try {
      await api('PUT', `/v2/movimenti/${riga.id}/categoria`, { categoria: nuova })
      this.avvisa(nuova ? `Categoria: ${nuova}` : 'Categoria tolta')
      await this.v2Carica('movimenti')
    } catch (e) { this.avvisa(e.message) }
  },

  /* ------------------------------------------------------------ operazione (nuova finestra) */
  apriOperazioneV2(riga, tipo = 'acquisto') {
    this.erroreModulo = ''
    const comparto = riga ? riga.comparto_id : (this.v2.perimetro.startsWith('c') ? Number(this.v2.perimetro.slice(1)) : (this.compartiV2[0] || {}).id)
    const cassa = (this.compartiV2.find(c => c.id === comparto) || {}).cassa_id
    const v = (x) => x == null ? '' : String(x).replace('.', ',')
    this.modale = {
      tipo: 'v2operazione', id: riga ? riga.id : null,
      f: riga ? {
        tipo: riga.tipo, strumento_id: String(riga.strumento_id), comparto_id: String(riga.comparto_id),
        comparto_dest_id: riga.comparto_dest_id ? String(riga.comparto_dest_id) : '', data: riga.data,
        quantita: v(riga.quantita), prezzo: v(riga.prezzo), commissioni: v(riga.commissioni), rateo: v(riga.rateo),
        imposte: v(riga.imposte), valuta: riga.valuta, cambio: riga.valuta !== 'EUR' ? v(riga.cambio) : '', conto: 'conserva',
      } : {
        tipo, strumento_id: '', comparto_id: comparto ? String(comparto) : '', comparto_dest_id: '', data: this.dati.oggi,
        quantita: '', prezzo: '', commissioni: '', rateo: '', imposte: '', valuta: 'EUR', cambio: '', conto: cassa ? String(cassa) : '',
      },
      rateoAuto: '',
    }
  },
  /* ------------------------------------------------------------ «Registra il PAC» (dalla carta del PAC o da Da fare) */
  /** Apre la finestra con gli acquisti del PAC già compilati: importi come la carta (normale o indirizzato), solo la
   *  parte che manca se nel mese c'è già qualche acquisto; prezzi, cambio e comparto proposti dal server. */
  async apriRegistraPac() {
    const perimetro = this.v2.perimetro
    let proposta
    try {
      if (!this.v2.pacMese || this.v2.pacMese.perimetro !== perimetro) await this.v2CaricaPac()
      proposta = await api('GET', '/v2/pac/proposta?perimetro=' + encodeURIComponent(perimetro))
    } catch (e) {
      this.avvisa(e.stato === 404 ? "«Registra il PAC» non è ancora attivo nel programma in esecuzione: riavvia l'app con avvia.bat." : e.message, 'errore')
      return
    }
    const d = divisionePac(this.v2.pacMese && this.v2.pacMese.sim)
    const pac = proposta.pac
    if (!pac || d.pac === null) { this.avvisa('Salva prima il PAC mensile in Ribilanciamento.', 'errore'); return }
    if (pac.fatto) { this.avvisa(`Il PAC di ${pac.mese} è già registrato tutto: per un acquisto in più usa «Operazione» in Movimenti.`); return }
    // se nel mese c'è già qualche acquisto, si propone solo la parte che manca, con le stesse proporzioni
    const scala = pac.registrato > 0 && pac.importo > 0 ? pac.mancante / pac.importo : 1
    const prezzi = Object.fromEntries(proposta.strumenti.map(s => [s.strumento_id, s]))
    const riga = (sid, nome, importo) => {
      const s = prezzi[sid] || { valuta: 'EUR', cambio: 1, fattore: 1, prezzo: null }
      const imp = Math.round(importo * scala * 100) / 100
      return { strumento_id: String(sid), nome: s.nome || nome, valuta: s.valuta, cambio: s.cambio || 1, fattore: s.fattore || 1,
               provenienza: s.provenienza || '', stato: s.stato || '',
               importo: campo(imp.toFixed(2)), prezzo: campo(s.prezzo), quantita: campo(quantitaPer(imp, s.prezzo, s.cambio, s.fattore)),
               commissioni: '0' }
    }
    this.erroreModulo = ''
    this.modale = {
      tipo: 'v2pac', pac, stato: d.stato, comparti: proposta.comparti,
      strumenti: proposta.strumenti,
      f: {
        data: proposta.oggi, comparto_id: proposta.comparto_id ? String(proposta.comparto_id) : '',
        righe: d.daComprare.filter(r => r.importo * scala >= 0.01).map(r => riga(r.strumento_id, r.nome, r.importo)),
      },
    }
  },
  salvaRegistraPac() {
    const m = this.modale
    return this.invia(async () => {
      const f = m.f
      if (!f.comparto_id) throw new Error('Scegli il comparto')
      if (!f.righe.length) throw new Error('Nessun acquisto da registrare')
      const acquisti = f.righe.map(r => {
        if (!r.strumento_id) throw new Error('Scegli lo strumento in ogni riga')
        const nome = (this.strumentiV2.find(s => String(s.id) === r.strumento_id) || {}).nome || 'Riga'
        return { strumento_id: Number(r.strumento_id), quantita: numeroDa(r.quantita, nome + ', quantità'),
                 prezzo: numeroDa(r.prezzo, nome + ', prezzo'), commissioni: numeroDa(r.commissioni, nome + ', commissioni', false) || '0' }
      })
      await api('POST', '/v2/pac/registra', { data: f.data, comparto_id: Number(f.comparto_id), acquisti })
      await this.v2Aggiorna()
    }, 'PAC registrato: ' + (m.f.righe.length === 1 ? '1 acquisto.' : m.f.righe.length + ' acquisti.'))
  },
  get strumentoOperazioneV2() {
    const m = this.modale
    return m && m.f ? this.strumentiV2.find(s => String(s.id) === String(m.f.strumento_id)) : null
  },
  async rateoV2() {
    const m = this.modale
    const s = this.strumentoOperazioneV2
    if (!m || !s || !s.cedola_pct || !m.f.quantita || !m.f.data) return
    try {
      const r = await api('GET', `/v2/rateo?strumento_id=${s.id}&data=${m.f.data}&quantita=${numeroDa(m.f.quantita, 'Quantità')}`)
      m.rateoAuto = r.rateo != null ? `Rateo calcolato: ${euro(r.rateo)}` : `Rateo non determinabile: ${r.motivo}`
      if (r.rateo != null && !m.f.rateo) m.f.rateo = String(r.rateo.toFixed(2)).replace('.', ',')
    } catch (e) { m.rateoAuto = '' }
  },
  salvaOperazioneV2() {
    const m = this.modale
    return this.invia(async () => {
      const f = m.f
      if (!f.strumento_id) throw new Error('Scegli lo strumento')
      const corpo = {
        tipo: f.tipo, strumento_id: Number(f.strumento_id), data: f.data, comparto_id: f.comparto_id ? Number(f.comparto_id) : null,
        quantita: numeroDa(f.quantita, 'Quantità'), valuta: f.valuta,
      }
      if (f.tipo === 'trasferimento') {
        corpo.comparto_dest_id = f.comparto_dest_id ? Number(f.comparto_dest_id) : null
        corpo.prezzo = 0
      } else {
        corpo.prezzo = numeroDa(f.prezzo, 'Prezzo')
        corpo.commissioni = numeroDa(f.commissioni, 'Commissioni', false)
        corpo.imposte = numeroDa(f.imposte, 'Imposte', false)
        const rateo = numeroDa(f.rateo, 'Rateo', false)
        if (rateo != null) corpo.rateo = rateo
        if (f.cambio) corpo.cambio = numeroDa(f.cambio, 'Cambio', false)
      }
      if (f.conto !== 'conserva') corpo.conto_id = f.conto ? Number(f.conto) : ''
      if (m.id) await api('PUT', '/operazioni/' + m.id, corpo)
      else await api('POST', '/operazioni', corpo)
      await this.v2Aggiorna()
    }, m.id ? 'Operazione modificata' : 'Operazione registrata')
  },
  eliminaOperazioneV2(riga) {
    this.chiedi('Eliminare l\'operazione?', `${NOMI_OPERAZIONE[riga.tipo]} di ${riga.strumento} del ${dataIt(riga.data)}. Il movimento di cassa collegato sparisce con lei.`,
      async () => {
        await api('DELETE', '/operazioni/' + riga.id)
        this.conferma = null
        this.avvisa('Operazione eliminata')
        await this.ricarica()
        await this.v2Aggiorna()
      }, 'Elimina')
  },

  /* ------------------------------------------------------------ comparti e aggregazioni */
  apriCompartoV2(c) {
    this.erroreModulo = ''
    this.modale = { tipo: 'v2comparto', id: c ? c.id : null,
      f: { nome: c ? c.nome : '', descrizione: c ? c.descrizione : '', cassa_id: c && c.cassa_id ? String(c.cassa_id) : '',
           casse: c ? c.casse.map(String) : [] } }
  },
  salvaCompartoV2() {
    const m = this.modale
    return this.invia(async () => {
      const corpo = { nome: m.f.nome, descrizione: m.f.descrizione, cassa_id: m.f.cassa_id ? Number(m.f.cassa_id) : null,
                      casse: m.f.casse.map(Number) }
      if (m.id) await api('PUT', '/v2/comparti/' + m.id, corpo)
      else await api('POST', '/v2/comparti', corpo)
      await this.v2Aggiorna()
    }, m.id ? 'Comparto modificato' : 'Comparto creato')
  },
  eliminaCompartoV2(c) {
    this.chiedi('Eliminare il comparto?', `«${c.nome}» sparirà dai perimetri. Si può eliminare solo un comparto senza operazioni.`, async () => {
      await api('DELETE', '/v2/comparti/' + c.id)
      this.conferma = null
      this.avvisa('Comparto eliminato')
      await this.v2Aggiorna()
    }, 'Elimina')
  },
  apriAggregazioneV2(a) {
    this.erroreModulo = ''
    this.modale = { tipo: 'v2aggregazione', id: a ? a.id : null,
      f: { nome: a ? a.nome : '', riserva_pct: a ? String(a.riserva_pct).replace('.', ',') : '1',
           comparti: a ? a.comparti.map(String) : [], casse: a ? a.casse.map(String) : [] } }
  },
  salvaAggregazioneV2() {
    const m = this.modale
    return this.invia(async () => {
      const corpo = { nome: m.f.nome, riserva_pct: numeroDa(m.f.riserva_pct, 'Riserva', false) ?? 1,
                      comparti: m.f.comparti.map(Number), casse: m.f.casse.map(Number) }
      if (m.id) await api('PUT', '/v2/aggregazioni/' + m.id, corpo)
      else await api('POST', '/v2/aggregazioni', corpo)
      await this.v2Aggiorna()
    }, m.id ? 'Aggregazione modificata' : 'Aggregazione creata')
  },
  eliminaAggregazioneV2(a) {
    this.chiedi('Eliminare l\'aggregazione?', `«${a.nome}» e i suoi obiettivi di ribilanciamento. Comparti e casse restano.`, async () => {
      await api('DELETE', '/v2/aggregazioni/' + a.id)
      this.conferma = null
      if (this.v2.perimetro === 'a' + a.id) this.v2.perimetro = 'tutto'
      this.avvisa('Aggregazione eliminata')
      await this.v2Aggiorna()
    }, 'Elimina')
  },

  /* ------------------------------------------------------------ strumenti */
  apriStrumentoV2(s) {
    this.erroreModulo = ''
    const classi = {}
    for (const c of this.v2.struttura.asset_class) classi[c.id] = s.classi[c.id] ? String(s.classi[c.id]).replace('.', ',') : ''
    this.modale = { tipo: 'v2strumento', id: s.id, s,
      f: { nome: s.nome, isin: s.isin, sigla: s.ticker, borsa: s.borsa, moltiplicatore: s.moltiplicatore.replace('.', ','),
           lotto: s.lotto.replace('.', ','), cedola_pct: s.cedola_pct.replace('.', ','), scadenza: s.scadenza,
           frequenza: String(s.frequenza || ''), convenzione: s.convenzione, classi } }
  },
  get sommaClassiV2() {
    const m = this.modale
    if (!m || !m.f || !m.f.classi) return 0
    return Object.values(m.f.classi).reduce((t, x) => t + (Number(String(x).replace(',', '.')) || 0), 0)
  },
  salvaStrumentoV2() {
    const m = this.modale
    return this.invia(async () => {
      const f = m.f
      const classi = {}
      for (const [k, x] of Object.entries(f.classi)) { const n = numeroDa(x, 'Quota', false); if (n) classi[k] = n }
      await api('PUT', '/v2/strumenti/' + m.id, {
        nome: f.nome, isin: f.isin, sigla: f.sigla, borsa: f.borsa, classi,
        moltiplicatore: numeroDa(f.moltiplicatore, 'Moltiplicatore', false), lotto: numeroDa(f.lotto, 'Lotto', false),
        cedola_pct: numeroDa(f.cedola_pct, 'Cedola', false), scadenza: f.scadenza, frequenza: Number(f.frequenza || 0),
        convenzione: f.convenzione,
      })
      await this.v2Aggiorna()
    }, 'Strumento aggiornato')
  },

  /* ------------------------------------------------------------ quotazioni */
  apriPrezzoV2(r) {
    this.erroreModulo = ''
    this.modale = { tipo: 'v2prezzo', id: r.strumento_id, nome: r.nome, f: { prezzo: '', data: this.dati.oggi } }
  },
  salvaPrezzoV2() {
    const m = this.modale
    return this.invia(async () => {
      await api('POST', `/strumenti/${m.id}/prezzi`, { prezzo: numeroDa(m.f.prezzo, 'Prezzo'), data: m.f.data })
      await this.v2Carica('quotazioni')
    }, 'Prezzo salvato')
  },

  /* ------------------------------------------------------------ qualità */
  get problemiV2() {
    const q = this.v2.qualita
    if (!q) return []
    return this.v2.filtroQualita ? q.problemi.filter(p => p.stato === this.v2.filtroQualita) : q.problemi
  },
  async v2Segnalazione(p, stato) {
    try {
      await api('PUT', '/v2/qualita/' + encodeURIComponent(p.chiave), { stato })
      await this.v2CaricaQualita()
    } catch (e) { this.avvisa(e.message) }
  },

  /* ------------------------------------------------------------ ribilanciamento */
  get sommaObiettiviV2() {
    return Object.values(this.v2.obiettivi).reduce((t, x) => t + (Number(String(x).replace(',', '.')) || 0), 0)
  },
  get candidatiObiettiviV2() {
    // strumenti posseduti nel perimetro + quelli con un obiettivo
    const posseduti = new Map()
    for (const p of ((this.v2.indicatori && this.v2.indicatori.posizioni) || [])) {
      const x = posseduti.get(p.strumento_id) || { id: p.strumento_id, nome: p.nome, isin: p.isin, valore: 0 }
      x.valore += p.valore || 0
      posseduti.set(p.strumento_id, x)
    }
    for (const id of Object.keys(this.v2.obiettivi)) {
      if (!posseduti.has(Number(id))) {
        const s = this.strumentiV2.find(x => x.id === Number(id))
        if (s) posseduti.set(s.id, { id: s.id, nome: s.nome, isin: s.isin, valore: 0 })
      }
    }
    return [...posseduti.values()].sort((a, b) => b.valore - a.valore)
  },
  get altriStrumentiV2() {
    const presenti = new Set(this.candidatiObiettiviV2.map(x => x.id))
    return this.strumentiV2.filter(s => !presenti.has(s.id))
  },
  v2Obiettivo(id, valore) {
    this.v2.obiettivi = { ...this.v2.obiettivi, [String(id)]: valore }
    this.v2.obiettiviCambiati = true
  },
  obiettiviNumericiV2() {
    const r = {}
    for (const [k, x] of Object.entries(this.v2.obiettivi)) { const n = numeroDa(x, 'Obiettivo', false); if (n) r[k] = n }
    return r
  },
  /** Asset class mostrate nelle fasce: tutte tranne la liquidità (che resta fuori dagli obiettivi). */
  get classiFasceV2() {
    return ((this.v2.struttura && this.v2.struttura.asset_class) || []).filter(c => c.id !== 'liquidita')
  },
  /** Obiettivo di ogni asset class ricavato dagli obiettivi per strumento (i misti contano per le loro percentuali). */
  get obiettiviClassiV2() {
    const r = {}
    for (const [id, x] of Object.entries(this.v2.obiettivi)) {
      const s = this.strumentiV2.find(z => z.id === Number(id))
      const pct = Number(String(x).replace(',', '.')) || 0
      if (!s || !pct) continue
      for (const [classe, quota] of Object.entries(s.classi || {})) r[classe] = (r[classe] || 0) + pct * quota / 100
    }
    return r
  },
  v2Fascia(classe, limite, valore) {
    this.v2.fasce = { ...this.v2.fasce, [classe]: { ...(this.v2.fasce[classe] || {}), [limite]: valore } }
    this.v2.obiettiviCambiati = true
  },
  fasceNumericheV2() {
    const r = {}
    for (const [classe, limiti] of Object.entries(this.v2.fasce)) {
      const nome = this.nomeClasse(classe)
      r[classe] = {}
      for (const k of LIMITI_FASCIA) r[classe][k] = numeroDa(limiti[k], 'Fasce di ' + nome, false) ?? ''
    }
    return r
  },
  async v2SalvaObiettivi() {
    try {
      const corpo = { perimetro: this.v2.perimetro, obiettivi: this.obiettiviNumericiV2(),
                      riserva_pct: numeroDa(this.v2.riserva, 'Riserva', false) ?? 1 }
      if (this.v2.fasceDisponibili) corpo.fasce = this.fasceNumericheV2()
      if (this.v2.riservaFissaDisponibile) corpo.riserva_fissa = numeroDa(this.v2.riservaFissa, 'Riserva fissa', false) ?? 0
      if (this.v2.pacDisponibile) corpo.pac_mensile = numeroDa(this.v2.pacMensile, 'PAC mensile', false) ?? 0
      if (this.v2.pacQuotaDisponibile) {
        corpo.pac_quota_minima_pct = numeroDa(this.v2.pacQuotaPct, 'Quota minima del PAC', false) ?? 0
        corpo.pac_quota_minima_strumento_id = Number(this.v2.pacQuotaStrumento) || null
      }
      await api('PUT', '/v2/obiettivi', corpo)
      this.v2.obiettiviCambiati = false
      this.v2CaricaPac()
      this.avvisa('Obiettivi salvati per «' + ((this.perimetriV2.find(p => p.chiave === this.v2.perimetro) || {}).nome || '') + '»')
    } catch (e) { this.avvisa(e.message) }
  },
  async v2Simula() {
    const v = this.v2
    try {
      v.simulazione = await api('POST', '/v2/ribilanciamento', {
        perimetro: v.perimetro, modalita: v.modalita, obiettivi: this.obiettiviNumericiV2(),
        solo_nuovi_fondi: true,                  // la liquidità delle casse non si spende
        nuovi_fondi: numeroDa(v.nuoviFondi, 'Nuovi fondi', false) ?? 0, riserva_pct: numeroDa(v.riserva, 'Riserva', false) ?? 1,
        ...(v.fasceDisponibili ? { fasce: this.fasceNumericheV2() } : {}),
        ...(v.riservaFissaDisponibile ? { riserva_fissa: numeroDa(v.riservaFissa, 'Riserva fissa', false) ?? 0 } : {}),
        ...(Number(v.movimentoAzioni) ? { movimento_azioni: Number(v.movimentoAzioni) } : {}),
      })
    } catch (e) { v.simulazione = { stato: 'errore', errore: e.message } }
  },
}
