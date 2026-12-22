<!-- Dashboard: indicatori del perimetro nel periodo, grafici, allocazione, posizioni e casse. -->
<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { euro, euroSegno, num, dataIt, quantita } from '../../logica/formati.js'
import { NOMI_STATO, cosaFareZona } from '../../logica/contabilita.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Segmenti from '../base/Segmenti.vue'
import SceltaPerimetro from './SceltaPerimetro.vue'
import GraficoV2 from './GraficoV2.vue'
import PaesiSettori from './PaesiSettori.vue'
import Riavvia from './Riavvia.vue'
import PacDelMese from './PacDelMese.vue'
import Tasse from './Tasse.vue'
import DaFare from './DaFare.vue'
import RischioConfronto from './RischioConfronto.vue'
import Proiezione from './Proiezione.vue'
import Resoconto from './Resoconto.vue'
import ResocontoAnno from './ResocontoAnno.vue'
import DoveSonoISoldi from './DoveSonoISoldi.vue'

const ind = computed(() => app.v2.indicatori)
const i = computed(() => (ind.value && ind.value.indicatori) || {})
const punti = computed(() => (app.v2.serie && app.v2.serie.punti) || [])
const giorni = computed(() => punti.value.map(p => p.data))
const pctS = (v) => v == null ? '—' : (v > 0 ? '+' : '') + num(v, 2) + ' %'
const classeColore = (id) => '--classe-' + id
/** Asset class fuori dalla zona verde nel perimetro mostrato (vuoto finché non arrivano o se il perimetro è cambiato). */
const pacSim = computed(() => {
  const f = app.v2.pacMese
  return f && f.perimetro === app.v2.perimetro && f.sim.stato === 'ok' ? f.sim : null
})
const fuoriVerde = computed(() => pacSim.value ? (pacSim.value.classi || []).filter(c => c.zona && c.zona.zona !== 'verde') : [])
const conPac = computed(() => !!(pacSim.value && pacSim.value.pac_mensile > 0))

/** Carta «Allocazione»: per ogni asset class con fasce, la barra delle zone (rossa, gialla, verde, gialla, rossa)
 *  in una scala sua, ricavata dai limiti, con il peso di oggi e l'obiettivo. Posizioni in % della barra. */
const NOMI_ZONA = { verde: 'Verde', gialla: 'Gialla', rossa: 'Rossa' }
const PASTIGLIA_ZONA = { verde: 'stato-disponibile', gialla: 'stato-stimato', rossa: 'stato-mancante' }
const zone = computed(() => {
  if (!pacSim.value) return []
  return (pacSim.value.classi || []).filter(c => c.fasce && c.zona && c.attuale != null).map(c => {
    const f = c.fasce
    const valori = [f.rossa_min, f.verde_min, f.verde_max, f.rossa_max, c.attuale, c.obiettivo].filter(v => v != null)
    const min = Math.min(...valori), max = Math.max(...valori)
    const margine = (max - min) * 0.2 || 1
    const lo = Math.max(0, min - margine), hi = max + margine
    const pos = (v) => Math.min(100, Math.max(0, (v - lo) / (hi - lo) * 100))
    const r1 = f.rossa_min ?? lo, v1 = f.verde_min ?? r1, r2 = f.rossa_max ?? hi, v2 = f.verde_max ?? r2
    const pezzi = [['rossa', lo, r1], ['gialla', r1, v1], ['verde', v1, v2], ['gialla', v2, r2], ['rossa', r2, hi]]
      .map(([z, a, b]) => ({ z, largo: pos(b) - pos(a) })).filter(p => p.largo > 0.01)
    const scarto = c.attuale - c.obiettivo
    return { classe: c.classe, nome: c.nome, attuale: c.attuale, obiettivo: c.obiettivo, zona: c.zona, pezzi,
             qui: pos(c.attuale), meta: pos(c.obiettivo), verde: verde(c),
             scarto: (scarto > 0 ? '+' : scarto < 0 ? '−' : '') + num(Math.abs(scarto), 1) + ' punti',
             etichetta: c.nome + ': ' + num(c.attuale, 1) + ' %, obiettivo ' + num(c.obiettivo, 1) + ' %, zona ' + c.zona.zona + (verde(c) ? ' (verde ' + verde(c) + ')' : '') }
  })
})
const statoZone = computed(() => {
  const r = zone.value.filter(z => z.zona.zona === 'rossa').length, g = zone.value.filter(z => z.zona.zona === 'gialla').length
  const gialle = g ? (g === 1 ? ', una in gialla' : ', ' + g + ' in gialla') : ''
  if (r) return { classe: 'stato-mancante', testo: (r === 1 ? 'Una classe in rossa' : r + ' classi in rossa') + gialle }
  if (g) return { classe: 'stato-stimato', testo: g === 1 ? 'Una classe in gialla' : g + ' classi in gialla' }
  return { classe: 'stato-disponibile', testo: 'Tutto in verde' }
})
/** «65–75 %», oppure solo il limite presente. */
function verde(c) {
  const f = c.fasce || {}
  if (f.verde_min != null && f.verde_max != null) return num(f.verde_min, 1) + '–' + num(f.verde_max, 1) + ' %'
  if (f.verde_min != null) return 'da ' + num(f.verde_min, 1) + ' %'
  if (f.verde_max != null) return 'fino a ' + num(f.verde_max, 1) + ' %'
  return ''
}

/** Giorni del periodo, contati come il server (dal e al compresi). */
const giorniPeriodo = computed(() => ind.value && ind.value.dal && ind.value.al
  ? Math.round((new Date(ind.value.al) - new Date(ind.value.dal)) / 86400000) + 1 : null)
/** Sotto un anno l'annualizzato non dice niente di utile: si dice tra quanto arriva. */
function annuo(voce) {
  if (!voce.breve) return 'Annualizzato ' + pctS(voce.valore)
  const restano = giorniPeriodo.value != null ? 365 - giorniPeriodo.value : null
  return restano > 0 ? 'Annualizzato tra ' + restano + (restano === 1 ? ' giorno' : ' giorni') : 'Annualizzato dopo un anno'
}
const AIUTI = {
  twrr: 'TWRR: il rendimento delle scelte di investimento, senza l\'effetto di quando e quanto hai versato. Serve a confrontarsi con un indice.',
  mwrr: 'MWRR: il rendimento dei tuoi soldi, versamenti e prelievi compresi (tasso interno di rendimento). Dice come è andata davvero a te.',
}

const schede = computed(() => {
  const x = i.value
  if (!x.valore) return []
  return [
    { id: 'capitale', nome: 'Capitale netto versato', cifra: euro(x.capitale_netto.valore), stato: x.capitale_netto.stato,
      sotto: 'Flussi netti nel periodo ' + euroSegno(x.flussi_netti.valore) },
    { id: 'profitto', nome: 'Profitto / perdita', cifra: euroSegno(x.profitto.valore), stato: x.profitto.stato, tono: x.profitto.valore,
      sotto: 'Valore iniziale ' + euro(x.valore_iniziale.valore) },
    { id: 'twrr', nome: 'TWRR cumulato', cifra: pctS(x.twrr.valore), stato: x.twrr.stato,
      sotto: annuo(x.twrr_annuo) },
    { id: 'mwrr', nome: 'MWRR cumulato', cifra: pctS(x.mwrr.valore), stato: x.mwrr.stato,
      sotto: x.mwrr.motivo ? 'Annualizzato: ' + x.mwrr.motivo : annuo(x.mwrr_annuo) },
    { id: 'plus', nome: 'Plus/minusvalenze', cifra: euroSegno(x.plusvalenze.valore), stato: x.plusvalenze.stato, tono: x.plusvalenze.valore,
      sotto: pctS(x.plusvalenze.pct) + ' sul carico di ' + euro(x.carico.valore) },
    { id: 'redditi', nome: 'Dividendi, cedole, interessi', cifra: euro(x.redditi.valore), stato: x.redditi.stato,
      sotto: 'Realizzato dalle vendite ' + euroSegno(x.realizzato.valore) },
    { id: 'imposte', nome: 'Imposte attribuite', cifra: euro(x.imposte.valore), stato: x.imposte.stato,
      sotto: app.v2.telquel ? 'Ratei maturati ' + euro(x.ratei.valore) : 'Obbligazioni a corso secco' },
  ]
})

/** Ultimo giorno della serie: variazione del valore tolti versamenti e prelievi, cioè l'effetto dei prezzi. Resta neutra. */
const ultimoGiorno = computed(() => {
  const p = punti.value
  if (p.length < 2) return null
  const a = p[p.length - 2], b = p[p.length - 1]
  if (a.valore == null || b.valore == null || !a.valore) return null
  const delta = (b.valore - a.valore) - ((b.capitale || 0) - (a.capitale || 0))
  const oggiIso = new Date().toISOString().slice(0, 10)
  return { etichetta: b.data === oggiIso ? 'Oggi' : 'Ultimo giorno (' + dataIt(b.data).slice(0, 5) + ')',
           freccia: delta > 0 ? '↑' : delta < 0 ? '↓' : '', cifra: euroSegno(delta), pct: pctS(delta / a.valore * 100) }
})
/** Riquadro in cima: il valore complessivo, la variazione nel periodo (profitto e TWRR) e la liquidità. */
const testa = computed(() => {
  const x = i.value
  if (!x.valore) return null
  return { valore: euro(x.valore.valore), stimato: x.valore.stato === 'stimato', profitto: euroSegno(x.profitto.valore),
           twrr: pctS(x.twrr.valore), tono: x.profitto.valore, liquidita: euro(x.liquidita.valore) }
})

const lineePatrimonio = computed(() => [
  { nome: 'Patrimonio', valori: punti.value.map(p => p.valore), colore: '--accento', area: true },
  { nome: 'Capitale netto apportato', valori: punti.value.map(p => p.capitale), colore: '--testo-2', tratteggio: true },
])
const lineeRendimenti = computed(() => [
  { nome: 'TWRR cumulato', valori: punti.value.map(p => p.twrr), colore: '--accento' },
  { nome: 'MWRR cumulato', valori: punti.value.map(p => p.mwrr), colore: '--classe-materie_prime' },
])
const areeAllocazione = computed(() => {
  const classi = (app.v2.serie && app.v2.serie.classi) || []
  return classi.map(c => ({
    nome: c.nome, colore: classeColore(c.classe),
    valori: punti.value.map(p => {
      const tot = Object.values(p.classi || {}).reduce((t, v) => t + Math.max(0, v || 0), 0)
      return tot ? Math.max(0, p.classi[c.classe] || 0) / tot * 100 : null
    }),
  })).filter(s => s.valori.some(v => v))
})
const anello = computed(() => {
  const alloc = (ind.value && ind.value.allocazione) || []
  const pos = (ind.value && ind.value.posizioni) || []
  // anello interno: gli strumenti, ognuno col colore della sua classe principale
  const strumenti = new Map()
  for (const p of pos) {
    if (!p.valore || p.valore <= 0) continue
    const principale = Object.entries(p.classi).sort((a, b) => b[1] - a[1])[0][0]
    const x = strumenti.get(p.strumento_id) || { nome: p.nome, valore: 0, colore: classeColore(principale) }
    x.valore += p.valore
    strumenti.set(p.strumento_id, x)
  }
  const liq = alloc.find(a => a.classe === 'liquidita')
  const interni = [...strumenti.values()].sort((a, b) => b.valore - a.valore)
  if (liq && liq.valore > 0 && i.value.liquidita.valore > 0) interni.push({ nome: 'Casse', valore: i.value.liquidita.valore, colore: '--classe-liquidita' })
  return [
    { nome: 'Asset class', voci: alloc.filter(a => a.valore > 0).map(a => ({ nome: a.nome, valore: a.valore, colore: classeColore(a.classe) })) },
    { nome: 'Strumenti', voci: interni },
  ]
})
const intestazioni = [
  ['nome', 'Nome'], ['isin', 'ISIN'], ['ticker', 'Ticker'], ['comparto', 'Comparto'], ['quantita', 'Quantità'],
  ['prezzo', 'Ultima quot.'], ['data_prezzo', 'Data'], ['carico', 'Carico'], ['valore', 'Valore'], ['plus', 'Plus/minus'], ['plus_pct', '%'],
]
const tono = (v) => v == null || v === 0 ? '' : v > 0 ? 'su' : 'giu'

/** Schede dell'analisi in fondo alla Dashboard; l'ultima scelta resta in memoria nel browser. */
const SCHEDE = [{ valore: 'posizioni', testo: 'Posizioni' }, { valore: 'rendimenti', testo: 'Rendimenti' }, { valore: 'composizione', testo: 'Composizione' }, { valore: 'tasse', testo: 'Tasse' }, { valore: 'proiezione', testo: 'Proiezione' }, { valore: 'resoconto', testo: 'Resoconto' }]
/** Nella scheda Resoconto: il mese o l'anno (ricordato nel browser). */
const vistaResoconto = ref((() => { try { return localStorage.getItem('vistaResoconto') || 'mese' } catch (e) { return 'mese' } })())
function scegliVistaResoconto(v) { vistaResoconto.value = v; try { localStorage.setItem('vistaResoconto', v) } catch (e) { /* niente */ } }
const scheda = ref((() => { try { return localStorage.getItem('schedaDashboard') || 'posizioni' } catch (e) { return 'posizioni' } })())
const analisi = ref(null)
/** Dalla chiusura del mese: apre una scheda dell'analisi e la porta in vista. */
function apriScheda(s) {
  scheda.value = s
  nextTick(() => analisi.value && analisi.value.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}
watch(scheda, (v) => { try { localStorage.setItem('schedaDashboard', v) } catch (e) { /* non indispensabile */ } })
</script>

<template>
  <div class="v2">
    <div class="v2-testa">
      <h1>Dashboard</h1>
      <SceltaPerimetro v-if="app.v2.attivo" periodo ratei />
    </div>
    <Riavvia v-if="app.v2.attivo === false" />
    <template v-else-if="ind && !ind.vuoto">
      <DaFare @scheda="apriScheda" />
      <section v-if="testa" class="carta v2-eroe" aria-label="Valore complessivo">
        <div class="v2-eroe-cifre">
          <div class="v2-eroe-nome">Valore complessivo<span v-if="testa.stimato" class="v2-stima" title="Stimato">*</span></div>
          <div class="v2-eroe-valore">{{ testa.valore }}</div>
          <div class="v2-eroe-delta" :class="tono(testa.tono)">{{ testa.profitto }} <span>({{ testa.twrr }})</span> <span class="tenue">dal {{ dataIt(ind.dal) }}</span></div>
          <div v-if="ultimoGiorno" class="v2-eroe-oggi">{{ ultimoGiorno.etichetta }}: <span aria-hidden="true">{{ ultimoGiorno.freccia }}</span> {{ ultimoGiorno.cifra }} ({{ ultimoGiorno.pct }})</div>
          <div class="v2-eroe-sotto tenue">Liquidità {{ testa.liquidita }}</div>
          <p v-if="ind.stato !== 'disponibile'" class="v2-eroe-nota tenue">
            <span class="v2-stima">*</span> {{ ind.giorni_stimati }} {{ ind.giorni_stimati === 1 ? 'giorno' : 'giorni' }} con valori stimati<template v-if="ind.giorni_mancanti">, {{ ind.giorni_mancanti }} con quotazioni mancanti</template>
            · <button class="collegamento" @click="app.vai('archivio')">Qualità dei dati</button>
          </p>
        </div>
        <div class="v2-eroe-grafico"><GraficoV2 tipo="linee" :etichette="giorni" :serie="lineePatrimonio" :riservato="app.riservato" descrizione="Patrimonio e capitale netto apportato nel tempo" /></div>
      </section>

      <section v-if="zone.length" class="carta v2-zone" aria-labelledby="titolo-zone">
        <div class="carta-testa">
          <h2 id="titolo-zone">Allocazione <span class="pastiglia" :class="statoZone.classe">{{ statoZone.testo }}</span></h2>
          <Aiuto>Pesi sul patrimonio investito, con le fasce salvate in Ribilanciamento: verde al centro, poi gialla e rossa. La linea scura è il peso di oggi, quella tratteggiata l'obiettivo. Ogni barra ha la sua scala, ricavata dalle fasce.</Aiuto>
        </div>
        <p class="v2-base">sul patrimonio investito</p>
        <div v-for="z in zone" :key="z.classe" class="v2-zona">
          <div class="v2-zona-nome"><span class="campione" :style="{ background: 'var(--classe-' + z.classe + ')' }"></span>{{ z.nome }}
            <div class="tenue">obiettivo {{ num(z.obiettivo, 0) }} %<span v-if="z.verde" class="v2-zona-verde">verde {{ z.verde }}</span></div></div>
          <div class="v2-zona-barra" role="img" :aria-label="z.etichetta">
            <span v-for="(p, k) in z.pezzi" :key="k" :class="'zona-' + p.z" :style="{ width: p.largo + '%' }"></span>
            <i class="v2-zona-meta" :style="{ left: z.meta + '%' }"></i>
            <i class="v2-zona-qui" :style="{ left: z.qui + '%' }"></i>
          </div>
          <div class="v2-zona-cifra"><strong>{{ num(z.attuale, 1) }} %</strong><div class="tenue">{{ z.scarto }}</div></div>
          <div v-if="z.zona.zona !== 'verde'" class="v2-zona-fare"><span class="pastiglia" :class="PASTIGLIA_ZONA[z.zona.zona]">{{ NOMI_ZONA[z.zona.zona] }}</span> {{ cosaFareZona(z.zona) }}</div>
        </div>
        <p v-if="i.liquidita && i.liquidita.valore > 0" class="v2-zone-liq tenue">Liquidità fuori dal calcolo: {{ euro(i.liquidita.valore, 0) }}</p>
        <div class="v2-zone-piede" role="link" tabindex="0" @click="app.vai('ribilanciamento')" @keydown.enter="app.vai('ribilanciamento')">
          <PacDelMese v-if="conPac" :sim="pacSim" compatto /><span v-else class="tenue">Apri il ribilanciamento</span>
          <span class="v2-riga-pac-vai" aria-hidden="true">›</span>
        </div>
      </section>

      <section class="carta v2-fila" aria-label="Indicatori del periodo">
        <div v-for="s in schede" :key="s.id" class="v2-fila-voce" :class="'tono-' + tono(s.tono)">
          <div class="v2-scheda-nome">{{ s.nome }}<span v-if="s.stato === 'stimato'" class="v2-stima" title="Stimato">*</span>
            <span v-else-if="s.stato !== 'disponibile'" class="pastiglia" :class="'stato-' + s.stato">{{ NOMI_STATO[s.stato] }}</span><Aiuto v-if="AIUTI[s.id]">{{ AIUTI[s.id] }}</Aiuto></div>
          <div class="v2-scheda-cifra">{{ s.cifra }}</div>
          <div class="v2-scheda-sotto tenue">{{ s.sotto }}</div>
        </div>
      </section>

      <DoveSonoISoldi />

      <!-- Sotto il controllo quotidiano, l'analisi in tre schede (l'ultima aperta è ricordata). -->
      <div ref="analisi"></div>
      <Segmenti larghi etichetta="Analisi" :opzioni="SCHEDE" v-model="scheda" />
      <template v-if="scheda === 'posizioni'">
        <Carta :titolo="'Posizioni · ' + ind.posizioni.length">
          <div class="v2-tabella-scorre">
            <table class="v2-tabella tabella-posizioni">
              <thead><tr>
                <th v-for="h in intestazioni" :key="h[0]" :class="{ num: !['nome', 'isin', 'ticker', 'comparto', 'data_prezzo'].includes(h[0]) }" :aria-sort="app.v2.ordine.campo === h[0] ? (app.v2.ordine.inverso ? 'descending' : 'ascending') : 'none'">
                  <button class="ordina" @click="app.ordinaPosizioniV2(h[0])">{{ h[1] }}<span v-if="app.v2.ordine.campo === h[0]">{{ app.v2.ordine.inverso ? ' ↓' : ' ↑' }}</span></button>
                </th>
              </tr></thead>
              <tbody>
                <template v-for="p in app.posizioniV2" :key="p.strumento_id + '-' + p.comparto_id">
                  <tr class="cliccabile" @click="app.v2.aperta = app.v2.aperta === p.strumento_id + '-' + p.comparto_id ? null : p.strumento_id + '-' + p.comparto_id">
                    <td class="una-riga c-nome"><button type="button" class="apri-riga" :aria-expanded="app.v2.aperta === p.strumento_id + '-' + p.comparto_id" :aria-label="'Dettaglio di ' + p.nome" @click.stop="app.v2.aperta = app.v2.aperta === p.strumento_id + '-' + p.comparto_id ? null : p.strumento_id + '-' + p.comparto_id"><span aria-hidden="true"></span></button><strong>{{ p.nome }}</strong> <span v-if="p.stato !== 'disponibile'" class="pastiglia" :class="'stato-' + p.stato" :title="p.fonte_prezzo">{{ NOMI_STATO[p.stato] }}</span></td>
                    <td class="tenue c-isin">{{ p.isin || '—' }}</td><td class="c-ticker">{{ p.ticker || '—' }}</td><td class="una-riga c-comp">{{ p.comparto }}</td>
                    <td class="num c-qta">{{ quantita(p.quantita) }}</td>
                    <td class="num c-prezzo">{{ p.prezzo != null ? num(p.prezzo, 4) + ' ' + p.valuta : '—' }}</td>
                    <td class="c-data">{{ p.data_prezzo ? dataIt(p.data_prezzo) : '—' }}</td>
                    <td class="num c-carico">{{ euro(p.carico) }}</td><td class="num c-valore"><strong>{{ euro(p.valore) }}</strong></td>
                    <td class="num c-plus" :class="tono(p.plus)">{{ euroSegno(p.plus) }}</td><td class="num c-pct">{{ pctS(p.plus_pct) }}</td>
                  </tr>
                  <tr v-if="app.v2.aperta === p.strumento_id + '-' + p.comparto_id" class="dettaglio">
                    <td colspan="11">
                      <span>Composizione: <template v-for="(q, c) in p.classi" :key="c">{{ app.nomeClasse(c) }} {{ num(q, 1) }} % · </template></span>
                      <span>Prezzo da: {{ p.fonte_prezzo || '—' }}</span>
                      <span v-if="p.rateo_stato === 'calcolato'"> · Rateo maturato {{ euro(p.rateo) }}</span>
                      <span v-else-if="p.rateo_stato === 'non_determinabile'"> · Rateo non determinabile</span>
                      <span v-if="p.lotto"> · Lotto {{ p.lotto }}</span>
                      <button class="pulsante piccolo a-lato" @click.stop="app.apriPosizione(p.strumento_id)">Apri la scheda</button>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </Carta>
        <Carta titolo="Casse del perimetro">
          <template #azioni><Aiuto>Una cassa è il conto su cui si regolano acquisti, vendite e flussi di un comparto: nella schermata Conti la trovi con il suo saldo.</Aiuto></template>
          <div class="v2-casse">
            <div v-for="k in ind.casse" :key="k.id" class="v2-cassa"><span>{{ k.nome }}</span><strong :class="tono(k.saldo < 0 ? -1 : 0)">{{ euro(k.saldo) }}</strong></div>
            <p v-if="!ind.casse.length" class="tenue">Nessuna cassa in questo perimetro.</p>
          </div>
        </Carta>
      </template>
      <div v-else-if="scheda === 'rendimenti'" class="v2-griglia-2">
        <Carta titolo="Rendimenti cumulati: TWRR e MWRR">
          <div class="v2-grafico"><GraficoV2 tipo="linee" formato="pct" :etichette="giorni" :serie="lineeRendimenti" descrizione="TWRR e MWRR cumulati nel tempo" /></div>
        </Carta>
        <Carta titolo="Asset allocation storica">
          <div class="v2-grafico"><GraficoV2 tipo="aree" formato="pct" percentuale :etichette="giorni" :serie="areeAllocazione" descrizione="Allocazione per asset class nel tempo, in percentuale" /></div>
        </Carta>
        <RischioConfronto />
      </div>
      <Tasse v-else-if="scheda === 'tasse'" />
      <Proiezione v-else-if="scheda === 'proiezione'" />
      <div v-else-if="scheda === 'resoconto'" class="v2-resoconto-vista">
        <Segmenti etichetta="Resoconto del mese o dell'anno" :opzioni="[{ valore: 'mese', testo: 'Mese' }, { valore: 'anno', testo: 'Anno' }]"
                  :model-value="vistaResoconto" @update:model-value="scegliVistaResoconto" />
        <ResocontoAnno v-if="vistaResoconto === 'anno'" />
        <Resoconto v-else />
      </div>
      <div v-else class="v2-griglia-2">
        <Carta titolo="Asset allocation">
          <template #azioni>
            <Segmenti etichetta="Vista dell'allocazione" :opzioni="[{ valore: 'anello', testo: 'Anelli' }, { valore: 'barre', testo: 'Barre' }]"
                      :model-value="app.v2.vistaAllocazione" @update:model-value="app.v2Scegli('vistaAllocazione', $event)" />
          </template>
          <p class="v2-base">sul patrimonio totale, liquidità compresa</p>
          <div v-if="app.v2.vistaAllocazione === 'anello'" class="v2-anello">
            <div class="v2-grafico quadrato"><GraficoV2 tipo="anello" :serie="anello" :riservato="app.riservato" descrizione="Allocazione per asset class (anello esterno) e per strumento (anello interno)" /></div>
            <ul class="v2-legenda">
              <li v-for="a in ind.allocazione" :key="a.classe"><span class="campione" :style="{ background: 'var(--classe-' + a.classe + ')' }"></span>{{ a.nome }} <strong>{{ num(a.pct, 1) }} %</strong> <span class="tenue">{{ euro(a.valore, 0) }}</span></li>
            </ul>
          </div>
          <ul v-else class="v2-barre">
            <li v-for="a in ind.allocazione" :key="a.classe">
              <div class="v2-barra-testa"><span><span class="campione" :style="{ background: 'var(--classe-' + a.classe + ')' }"></span>{{ a.nome }}</span><span><strong>{{ num(a.pct, 1) }} %</strong> <span class="tenue">{{ euro(a.valore, 0) }}</span></span></div>
              <div class="v2-barra"><div :style="{ width: Math.max(0, a.pct || 0) + '%', background: 'var(--classe-' + a.classe + ')' }"></div></div>
            </li>
          </ul>
        </Carta>
        <PaesiSettori />
      </div>
    </template>
    <div v-else-if="ind && ind.vuoto" class="carta vuoto"><p>Non ci sono ancora movimenti né operazioni.</p></div>
    <div v-else class="carta vuoto"><p role="status"><span class="rotella" aria-hidden="true"></span> {{ app.v2.errore || 'Calcolo gli indicatori…' }}</p></div>
  </div>
</template>
