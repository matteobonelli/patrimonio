<!-- Ribilanciamento: obiettivi per strumento e fasce per asset class (memorizzati per perimetro), riserva di liquidità,
     due modalità di simulazione e zona di ogni asset class secondo la regola (verde, gialla, rossa). -->
<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { cosaFareZona, testoRientro } from '../../logica/contabilita.js'
import { euro, num, quantita } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Pulsante from '../base/Pulsante.vue'
import Segmenti from '../base/Segmenti.vue'
import SceltaPerimetro from './SceltaPerimetro.vue'
import Riavvia from './Riavvia.vue'
import PacDelMese from './PacDelMese.vue'

const sim = computed(() => app.v2.simulazione)
const conZone = computed(() => !!(sim.value && sim.value.classi && sim.value.classi.some(c => 'zona' in c)))
const somma = computed(() => app.sommaObiettiviV2)
const pctS = (v) => v == null ? '—' : num(v, 2) + ' %'
const scost = (v) => v == null ? '—' : (v > 0 ? '+' : '') + num(v, 2)
const LIMITI = [
  { k: 'rossa_min', testo: 'Rossa sotto' }, { k: 'verde_min', testo: 'Verde da' },
  { k: 'verde_max', testo: 'Verde a' }, { k: 'rossa_max', testo: 'Rossa sopra' },
]
const ZONE = { verde: 'stato-disponibile', gialla: 'stato-stimato', rossa: 'stato-mancante' }
const NOMI_ZONA = { verde: 'Verde', gialla: 'Gialla', rossa: 'Rossa' }
const cosaFare = cosaFareZona
/** Movimento del prezzo in %, con il segno: «−20 %», «+29 %». */
const mov = (v) => (v > 0 ? '+' : v < 0 ? '−' : '') + num(Math.abs(v), 0) + ' %'
/** Di quanto deve muoversi il prezzo della classe per uscire dalla verde e per arrivare alla rossa, ai prezzi di oggi. */
function soglieInParole(s) {
  if (!s) return ''
  const lato = (gialla, rossa, nome) => {
    const p = []
    if (gialla != null) p.push('gialla ' + mov(gialla))
    if (rossa != null) p.push('rossa ' + mov(rossa))
    return p.length ? nome + ' ' + p.join(', ') : ''
  }
  const giu = lato(s.verde_min != null && s.verde_min < 0 ? s.verde_min : null, s.rossa_min != null && s.rossa_min < 0 ? s.rossa_min : null, 'se scende:')
  const su = lato(s.verde_max != null && s.verde_max > 0 ? s.verde_max : null, s.rossa_max != null && s.rossa_max > 0 ? s.rossa_max : null, 'se sale:')
  return [giu, su].filter(Boolean).join(' · ')
}
const conSoglie = computed(() => !!(sim.value && sim.value.classi && sim.value.classi.some(c => c.soglie)))
const conTasse = computed(() => !!(sim.value && (sim.value.righe || []).some(r => 'tasse_stimate' in r)))
const conScenario = computed(() => !!(sim.value && 'movimento_azioni' in sim.value))
const scenarioAttivo = computed(() => conScenario.value && sim.value.movimento_azioni !== 0)
let attesa = null
/** Il cursore rifà la simulazione (con una piccola attesa, per non chiamare il server a ogni scatto). */
function muovi(e) {
  app.v2.movimentoAzioni = Number(e.target.value)
  clearTimeout(attesa)
  attesa = setTimeout(() => app.v2Simula(), 250)
}
function azzera() { app.v2.movimentoAzioni = 0; app.v2Simula() }
const rate = computed(() => app.v2.rate.risultato)
/** «Regole» chiuse di solito; si aprono da sole se mancano, se il totale non fa 100 % o se ci sono modifiche non salvate. */
const regoleAperte = ref(false)
const regoleDaAprire = computed(() => app.v2.obiettiviCambiati ||
  ((app.candidatiObiettiviV2 || []).length > 0 && Math.abs(somma.value - 100) > 0.01))   // solo a dati caricati
watch(regoleDaAprire, (v) => { if (v) regoleAperte.value = true }, { immediate: true })
const sintesiRegole = computed(() => {
  const ob = app.obiettiviClassiV2 || {}
  const classi = Object.keys(ob).filter(k => ob[k] > 0).sort((a, b) => ob[b] - ob[a])
  const parti = [classi.length ? 'Obiettivi ' + classi.map(k => app.nomeClasse(k) + ' ' + num(ob[k], 0) + ' %').join(' · ') : 'Nessun obiettivo']
  if (app.v2.fasceDisponibili) {
    const n = Object.values(app.v2.fasce || {}).filter(f => f && Object.values(f).some(v => v !== '' && v != null)).length
    parti.push(n ? 'fasce su ' + n + (n === 1 ? ' classe' : ' classi') : 'nessuna fascia')
  }
  if (app.v2.pacDisponibile && app.v2.pacMensile) {
    const s = (app.candidatiObiettiviV2 || []).find(x => String(x.id) === app.v2.pacQuotaStrumento)
    parti.push('PAC ' + app.v2.pacMensile + ' €' + (app.v2.pacQuotaPct && s ? ' (almeno ' + app.v2.pacQuotaPct + ' % su ' + s.nome + ')' : ''))
  }
  const pct = Number(String(app.v2.riserva || '0').replace(',', '.')) || 0
  const fissa = app.v2.riservaFissaDisponibile ? Number(String(app.v2.riservaFissa || '0').replace(/\./g, '').replace(',', '.')) || 0 : 0
  if (pct) parti.push('riserva ' + num(pct, 1) + ' %')
  if (fissa) parti.push('riserva fissa ' + euro(fissa, 0))
  return parti.join(' · ')
})
/** Simulazione del «PAC di questo mese» per il perimetro scelto (solo con un server che conosce il PAC). */
const pacSim = computed(() => {
  const f = app.v2.pacMese
  return f && f.perimetro === app.v2.perimetro && f.sim.stato === 'ok' && 'pac_mensile' in f.sim ? f.sim : null
})
/** «Fondo Bond 667 €, Bitcoin 120 €» (o «niente» se il mese non compra). */
const ordiniInParole = (ordini) => ordini.length ? ordini.map(o => o.nome + ' ' + euro(o.importo, 0)).join(', ') : 'niente'
const sintesiRate = computed(() => {
  const r = rate.value
  if (!r || r.stato !== 'ok') return ''
  const subito = 'Tutto subito: scarto massimo ' + num(r.subito.scarto, 1) + ' punti dagli obiettivi. '
  const ultimo = r.rate[r.rate.length - 1]
  if (r.mese_pari === 1) return subito + 'In ' + r.mesi + ' mesi i pesi ci arrivano già dal primo mese: dividere costa poco al ribilanciamento.'
  if (r.mese_pari) return subito + 'In ' + r.mesi + ' mesi i pesi ci arrivano al mese ' + r.mese_pari +
    "; fino ad allora una parte dell'extra resta liquida (dopo il mese " + (r.mese_pari - 1) + ' ancora ' +
    euro(r.rate[r.mese_pari - 2].extra_da_investire, 0) + ').'
  return subito + 'In ' + r.mesi + ' mesi non ci arrivano: all\'ultimo mese lo scarto è ' + num(ultimo.scarto, 1) + ' punti.'
})
const risultati = ref(null)
/** Simula e porta in vista i risultati, che stanno sotto le carte (altrimenti sembra che non succeda nulla). */
async function simula() {
  await app.v2Simula()
  await nextTick()
  const fermo = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (risultati.value) risultati.value.scrollIntoView({ behavior: fermo ? 'auto' : 'smooth', block: 'start' })
}
function aggiungi(e) {
  const id = e.target.value
  if (id) app.v2Obiettivo(id, '0')
  e.target.value = ''
}
</script>

<template>
  <div class="v2">
    <div class="v2-testa">
      <h1>Ribilanciamento</h1>
      <SceltaPerimetro v-if="app.v2.attivo" />
    </div>
    <Riavvia v-if="app.v2.attivo === false" />
    <template v-else>
      <!-- 1. La risposta del mese -->
        <Carta v-if="pacSim" titolo="PAC di questo mese">
          <template #azioni><Aiuto>Con gli obiettivi, le fasce e il PAC salvati per questo perimetro, ai prezzi di oggi. Nessun ordine viene eseguito. La liquidità oltre la riserva il PAC non la usa: resta in cassa.</Aiuto></template>
          <PacDelMese :sim="pacSim" /></Carta>

      <!-- 2. Simulare: solo i nuovi fondi; le impostazioni salvate stanno in «Regole» -->
      <Carta titolo="Simulazione">
          <template #azioni><Aiuto>{{ app.v2.modalita === 'nuovi_fondi' ? 'Solo acquisti degli strumenti sottopesati, privilegiando il riequilibrio delle asset class.' : 'Vende ciò che è sopra obiettivo e ricompra ciò che è sotto.' }} Usa solo i nuovi fondi che scrivi: la liquidità delle casse non si tocca.<template v-if="app.v2.riservaFissaDisponibile"> La riserva fissa si toglie dalla liquidità di tutte le casse del perimetro: serve per i conti di sola liquidità, come il fondo d'emergenza.</template></Aiuto></template>
          <Segmenti larghi etichetta="Modalità" :opzioni="[{ valore: 'nuovi_fondi', testo: 'Nuovi fondi / PAC' }, { valore: 'completo', testo: 'Vendite e acquisti' }]" v-model="app.v2.modalita" />
          <div class="due">
            <label class="campo"><span>Nuovi fondi (€)</span><input type="text" inputmode="decimal" v-model="app.v2.nuoviFondi" placeholder="0,00"></label>
          </div>
          <div class="piede">
            <Pulsante primario :disabled="Math.abs(somma - 100) > 0.01" @click="simula">Simula</Pulsante>
          </div>
      </Carta>

      <!-- 3. Le regole: si cambiano di rado, quindi stanno chiuse (si aprono da sole se servono) -->
      <section class="v2-regole" aria-labelledby="titolo-regole">
        <div class="carta">
        <div class="carta-testa">
          <h2 id="titolo-regole">Regole</h2>
          <Pulsante piccolo :aria-expanded="regoleAperte" aria-controls="regole-corpo" @click="regoleAperte = !regoleAperte">{{ regoleAperte ? 'Chiudi' : 'Modifica regole' }}</Pulsante>
        </div>
        <p class="v2-regole-sintesi tenue">{{ sintesiRegole }}</p>
        </div>
        <div v-show="regoleAperte" id="regole-corpo" class="v2-regole-corpo">
          <div class="v2-griglia-2 larga-sinistra">
            <Carta titolo="Obiettivi per strumento">
              <template #azioni><span class="pastiglia" :class="Math.abs(somma - 100) < 0.01 ? 'stato-disponibile' : 'stato-stimato'">Totale {{ num(somma, 2) }} %</span>
                <Aiuto>Gli obiettivi valgono per il perimetro scelto e restano memorizzati. Le asset class si ricavano dagli strumenti (quelli misti contano per le loro percentuali).</Aiuto></template>
              <table class="v2-tabella">
                <thead><tr><th>Strumento</th><th class="num">Valore</th><th class="num">Obiettivo %</th></tr></thead>
                <tbody>
                  <tr v-for="s in app.candidatiObiettiviV2" :key="s.id">
                    <td>{{ s.nome }} <span class="tenue piccolo">{{ s.isin }}</span></td>
                    <td class="num">{{ euro(s.valore, 0) }}</td>
                    <td class="num"><input class="cella-num" type="text" inputmode="decimal" :value="app.v2.obiettivi[String(s.id)] || ''" placeholder="0" @input="app.v2Obiettivo(s.id, $event.target.value)" :aria-label="'Obiettivo per ' + s.nome"></td>
                  </tr>
                </tbody>
              </table>
              <label class="campo compatto"><span>Aggiungi uno strumento non posseduto</span>
                <select @change="aggiungi"><option value="">Scegli…</option><template v-for="s in app.altriStrumentiV2" :key="s.id"><option :value="s.id">{{ s.nome }}</option></template></select></label>
            </Carta>
            <div class="pila" style="align-content: start">
            <Carta v-if="app.v2.fasceDisponibili" titolo="Fasce per asset class">
              <template #azioni><Aiuto>In % del patrimonio investito. Verde: PAC normale. Gialla, tra la verde e la rossa: PAC indirizzato sulla classe sotto peso, acquisti sospesi su quella sopra. Rossa: PIC se sotto peso, vendita se sopra. Un limite vuoto non conta. Si salvano con gli obiettivi.</Aiuto></template>
              <div class="v2-tabella-scorre">
                <table class="v2-tabella tabella-fasce">
                  <thead><tr><th>Classe</th><th v-for="l in LIMITI" :key="l.k" class="num">{{ l.testo }}</th></tr></thead>
                  <tbody>
                    <tr v-for="c in app.classiFasceV2" :key="c.id">
                      <td><span class="campione" :style="{ background: 'var(--classe-' + c.id + ')' }"></span>{{ c.nome }}
                        <div class="tenue piccolo">obiettivo {{ app.obiettiviClassiV2[c.id] ? pctS(app.obiettiviClassiV2[c.id]) : '—' }}</div></td>
                      <td v-for="l in LIMITI" :key="l.k" class="num" :data-etichetta="l.testo"><input class="cella-num cella-fascia" type="text" inputmode="decimal"
                        :value="(app.v2.fasce[c.id] || {})[l.k] || ''" placeholder="—" @input="app.v2Fascia(c.id, l.k, $event.target.value)"
                        :aria-label="l.testo + ' per ' + c.nome"></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </Carta>
              <Carta titolo="PAC e riserva">
                <div class="due">
                  <label v-if="app.v2.pacDisponibile" class="campo"><span>PAC mensile (€)</span><input type="text" inputmode="decimal" v-model="app.v2.pacMensile" placeholder="0,00" @input="app.v2.obiettiviCambiati = true"></label>
                  <label v-if="app.v2.riservaFissaDisponibile" class="campo"><span>Riserva fissa (€)</span><input type="text" inputmode="decimal" v-model="app.v2.riservaFissa" placeholder="0,00" @input="app.v2.obiettiviCambiati = true"></label>
                </div>
                <div v-if="app.v2.pacDisponibile && app.v2.pacQuotaDisponibile" class="due">
                  <label class="campo"><span>Quota minima del PAC (%)</span><input type="text" inputmode="decimal" v-model="app.v2.pacQuotaPct" placeholder="0" @input="app.v2.obiettiviCambiati = true"></label>
                  <label class="campo"><span>Sempre su</span><select v-model="app.v2.pacQuotaStrumento" @change="app.v2.obiettiviCambiati = true"><option value="">Scegli…</option><template v-for="s in app.candidatiObiettiviV2" :key="s.id"><option :value="String(s.id)">{{ s.nome }}</option></template></select></label>
                </div>
                <p v-if="app.v2.pacDisponibile && app.v2.pacQuotaDisponibile" class="tenue piccolo">Questa parte del PAC va ogni mese allo strumento scelto, anche quando è sopra peso; il resto si divide come sempre. Vale solo per il PAC del mese.</p>
                <div class="due">
                  <label class="campo"><span>Riserva di liquidità (%)</span><input type="text" inputmode="decimal" v-model="app.v2.riserva" @input="app.v2.obiettiviCambiati = true"></label>
                </div>
                <div class="piede">
                  <Pulsante primario :disabled="!app.v2.obiettiviCambiati" @click="app.v2SalvaObiettivi()">Salva regole</Pulsante>
                </div>
              </Carta>
            </div>
          </div>
        </div>
      </section>

      <div v-if="sim" ref="risultati" class="pila" style="scroll-margin-top: var(--s-4)">
        <div v-if="sim.stato !== 'ok'" class="avviso">
          <span v-if="sim.stato === 'dati_mancanti'">{{ sim.problemi.join(' · ') }}</span>
          <span v-else-if="sim.stato === 'obiettivi_incompleti'">Gli obiettivi devono sommare 100 %.</span>
          <span v-else-if="sim.stato === 'nessun_obiettivo'">Scrivi almeno un obiettivo.</span>
          <span v-else>{{ sim.errore }}</span>
        </div>
        <template v-else>
          <Carta v-if="conScenario" titolo="E se il mercato si muove?">
            <template #azioni><span class="pastiglia" :class="scenarioAttivo ? 'stato-stimato' : 'stato-disponibile'">{{ scenarioAttivo ? 'Scenario: azionario ' + mov(sim.movimento_azioni) : 'Prezzi di oggi' }}</span>
              <Aiuto>Sposta il cursore per vedere zone e ordini se l'azionario scendesse o salisse; le altre classi restano ferme e gli strumenti misti si muovono per la loro parte di azioni. È un'ipotesi: i prezzi veri non cambiano.</Aiuto></template>
            <div class="scenario">
              <span class="tenue piccolo">−50 %</span>
              <input type="range" min="-50" max="50" step="5" :value="app.v2.movimentoAzioni" @input="muovi"
                aria-label="Movimento ipotetico dell'azionario in percentuale" :aria-valuetext="'Azionario ' + mov(Number(app.v2.movimentoAzioni))">
              <span class="tenue piccolo">+50 %</span>
              <strong class="scenario-cifra">{{ mov(Number(app.v2.movimentoAzioni)) }}</strong>
              <Pulsante :disabled="!Number(app.v2.movimentoAzioni)" @click="azzera">Torna a oggi</Pulsante>
            </div>
            <p v-if="scenarioAttivo && sim.rientro" class="piccolo"><strong>Per tornare in verde:</strong> {{ testoRientro(sim.rientro, true) }}
              <span class="tenue">Prezzi fermi allo scenario: è un ordine di grandezza, non una previsione.</span></p>
          </Carta>
          <div class="v2-schede">
            <div class="carta v2-scheda"><div class="v2-scheda-nome">Da investire</div><div class="v2-scheda-cifra">{{ euro(sim.budget) }}</div><div class="v2-scheda-sotto tenue">solo i nuovi fondi · liquidità in cassa esclusa: {{ euro(sim.liquidita_usabile) }}</div></div>
            <div class="carta v2-scheda"><div class="v2-scheda-nome">Da acquistare</div><div class="v2-scheda-cifra">{{ euro(sim.acquisti) }}</div></div>
            <div class="carta v2-scheda"><div class="v2-scheda-nome">Da vendere</div><div class="v2-scheda-cifra">{{ euro(sim.vendite) }}</div>
              <div v-if="conTasse" class="v2-scheda-sotto tenue">tasse stimate circa {{ euro(sim.tasse_stimate, 0) }} · netto {{ euro(sim.vendite - sim.tasse_stimate, 0) }}</div></div>
            <div class="carta v2-scheda"><div class="v2-scheda-nome">Liquidità residua</div><div class="v2-scheda-cifra">{{ euro(sim.liquidita_residua) }}</div>
              <div class="v2-scheda-sotto" :class="sim.carenza_riserva > 0 ? 'giu' : 'tenue'">{{ sim.carenza_riserva > 0 ? 'Riserva scoperta di ' + euro(sim.carenza_riserva) : 'Riserva rispettata' }}</div></div>
          </div>
          <Carta titolo="Ordini proposti">
            <template #azioni><span v-if="scenarioAttivo" class="pastiglia stato-stimato">Ipotesi: azionario {{ mov(sim.movimento_azioni) }}</span>
              <Aiuto v-if="conTasse">Tasse stimate: plusvalenza a costo medio di carico, 26 % di base, 33 % sulle criptovalute (dal 2026), 12,5 % sulle obbligazioni (titoli di Stato). Una vendita in perdita conta zero: le minusvalenze non compensano le plusvalenze degli ETF; tra azioni singole ed ETC invece possono compensarsi, ma la stima non lo fa (per loro sbaglia per eccesso). È una stima: in regime amministrato il calcolo vero lo fa il broker, e l'app non conosce le minusvalenze già accumulate («zainetto fiscale»); un ETF obbligazionario misto paga il 12,5 % solo sulla parte in titoli di Stato.</Aiuto></template>
            <div class="v2-tabella-scorre">
              <table class="v2-tabella">
                <thead><tr><th>Strumento</th><th>Azione</th><th class="num">Quantità</th><th class="num">Importo</th><th class="num">Attuale</th><th class="num">Obiettivo</th><th class="num">Finale</th><th class="num">Scostamento</th><th v-if="conTasse" class="num">Tasse stimate</th></tr></thead>
                <tbody>
                  <tr v-for="r in sim.righe" :key="r.strumento_id">
                    <td>{{ r.nome }}<span v-if="r.lotto" class="tenue piccolo"> · lotto {{ num(r.lotto, 4) }}</span></td>
                    <td><span v-if="r.azione" class="pastiglia" :class="r.azione === 'acquista' ? 'stato-disponibile' : 'stato-stimato'">{{ r.azione === 'acquista' ? 'Acquista' : 'Vendi' }}</span></td>
                    <td class="num">{{ r.quantita ? quantita(r.quantita) : '' }}</td>
                    <td class="num">{{ r.importo ? euro(r.importo) : '' }}</td>
                    <td class="num">{{ pctS(r.pct_attuale) }}</td><td class="num">{{ pctS(r.obiettivo_pct) }}</td>
                    <td class="num"><strong>{{ pctS(r.pct_finale) }}</strong></td><td class="num tenue">{{ scost(r.scostamento_finale) }}</td>
                    <td v-if="conTasse" class="num"><template v-if="'tasse_stimate' in r">{{ euro(r.tasse_stimate) }}<div class="tenue piccolo">{{ r.plusvalenza < 0 ? 'in perdita' : num(r.aliquota, 1) + ' % su ' + euro(r.plusvalenza, 0) }}</div></template></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </Carta>
          <div class="v2-griglia-2">
            <Carta titolo="Asset class">
              <template v-if="conZone" #azioni><Aiuto>Zona calcolata sui pesi {{ scenarioAttivo ? 'dello scenario' : 'attuali' }}, prima degli acquisti proposti.<template v-if="conSoglie"> «Prezzo»: di quanto deve muoversi il prezzo della classe, con le altre ferme, per entrare in gialla o in rossa (dai prezzi di oggi).</template></Aiuto></template>
              <table class="v2-tabella">
                <thead><tr><th>Classe</th><th v-if="scenarioAttivo" class="num">Oggi</th><th class="num">{{ scenarioAttivo ? 'Nello scenario' : 'Attuale' }}</th><th class="num">Obiettivo</th><th class="num">Finale</th><th class="num">Scostamento</th><th v-if="conZone">Zona</th></tr></thead>
                <tbody><tr v-for="c in sim.classi" :key="c.classe"><td class="una-riga"><span class="campione" :style="{ background: 'var(--classe-' + c.classe + ')' }"></span>{{ c.nome }}</td><td v-if="scenarioAttivo" class="num tenue">{{ pctS(c.oggi) }}</td><td class="num">{{ pctS(c.attuale) }}</td><td class="num">{{ pctS(c.obiettivo) }}</td><td class="num"><strong>{{ pctS(c.finale) }}</strong></td><td class="num tenue">{{ scost(c.scostamento_finale) }}</td>
                  <td v-if="conZone"><template v-if="c.zona"><span class="pastiglia" :class="ZONE[c.zona.zona]">{{ NOMI_ZONA[c.zona.zona] }}</span><div class="piccolo">{{ cosaFare(c.zona) }}</div>
                    <div v-if="soglieInParole(c.soglie)" class="tenue piccolo">Prezzo {{ soglieInParole(c.soglie) }}</div></template><span v-else class="tenue piccolo">Nessuna fascia</span></td></tr></tbody>
              </table>
            </Carta>
            <Carta titolo="Casse e riserva">
              <template #azioni><Aiuto>Una cassa è il conto su cui si regolano acquisti, vendite e flussi di un comparto: nella schermata Conti la trovi con il suo saldo. Riserva = {{ num(sim.riserva_pct, 2) }} % del patrimonio investito associato a ogni cassa, contando tutti i comparti che la usano.</Aiuto></template>
              <table class="v2-tabella">
                <thead><tr><th>Cassa</th><th class="num">Saldo</th><th class="num">Riserva</th><th class="num">Usabile</th><th class="num">Carenza</th></tr></thead>
                <tbody><tr v-for="k in sim.casse" :key="k.conto_id"><td>{{ k.nome }}<span v-if="k.condivisa" class="tenue piccolo"> · condivisa</span></td><td class="num">{{ euro(k.saldo) }}</td><td class="num">{{ euro(k.riserva) }}</td><td class="num">{{ euro(k.usabile) }}</td><td class="num" :class="k.carenza > 0 ? 'giu' : ''">{{ euro(k.carenza) }}</td></tr></tbody>
              </table>
              <p v-if="sim.riserva_fissa > 0 || sim.riserva_spese > 0" class="tenue piccolo">Dal totale usabile delle casse ({{ euro(sim.liquidita_casse) }}) si toglie<template v-if="sim.riserva_fissa > 0"> anche la riserva fissa di {{ euro(sim.riserva_fissa) }}</template><template v-if="sim.riserva_fissa > 0 && sim.riserva_spese > 0"> e</template><template v-if="sim.riserva_spese > 0"> quanto è già da parte per le spese previste ({{ euro(sim.riserva_spese) }})</template>: restano {{ euro(sim.liquidita_usabile) }}.</p>
            </Carta>
          </div>
          <p class="tenue piccolo">{{ sim.nota }}</p>
        </template>
      </div>

      <Carta titolo="Tutto subito o in N mesi" style="margin-top: var(--s-4)">
        <template #azioni><Aiuto>Per un importo extra, come la tredicesima: confronta l'investirlo in una volta con il dividerlo in N mesi, insieme al PAC normale. Ogni mese compra come «Nuovi fondi / PAC», con i soli soldi nuovi e i prezzi di oggi (o lo scenario sull'azionario, se l'hai mosso). Mostra pesi e ordini, non quale scelta renderà di più. Nei risultati i pesi sono in % del patrimonio investito dopo gli acquisti; «Scarto max» è la distanza più grande, in punti, tra una classe e il suo obiettivo.</Aiuto></template>
        <div class="rate-campi">
          <label class="campo"><span>Importo extra (€)</span><input type="text" inputmode="decimal" v-model="app.v2.rate.extra" placeholder="0,00"></label>
          <label class="campo"><span>PAC mensile normale (€)</span><input type="text" inputmode="decimal" v-model="app.v2.rate.pac" placeholder="0,00"></label>
          <label class="campo"><span>In quanti mesi</span><select v-model.number="app.v2.rate.mesi"><option v-for="m in 11" :key="m" :value="m + 1">{{ m + 1 }}</option></select></label>
          <Pulsante primario :disabled="Math.abs(somma - 100) > 0.01 || !app.v2.rate.extra" @click="app.v2ConfrontaRate()">Confronta</Pulsante>
        </div>
        <template v-if="rate">
          <div v-if="rate.stato !== 'ok'" class="avviso">
            <span v-if="rate.stato === 'dati_mancanti'">{{ rate.problemi.join(' · ') }}</span>
            <span v-else-if="rate.stato === 'obiettivi_incompleti'">Gli obiettivi devono sommare 100 %.</span>
            <span v-else-if="rate.stato === 'nessun_obiettivo'">Scrivi almeno un obiettivo.</span>
            <span v-else>{{ rate.errore }}</span>
          </div>
          <template v-else>
            <p class="rate-sintesi">{{ sintesiRate }}</p>
            <div class="v2-tabella-scorre">
              <table class="v2-tabella">
                <thead><tr><th>Quando</th><th class="num">Versato</th>
                  <th v-for="c in rate.subito.classi" :key="c.classe" class="num">{{ c.nome }} <span class="tenue piccolo">{{ num(c.obiettivo, 0) }} %</span></th>
                  <th class="num">Scarto max</th><th class="num">Extra ancora liquido</th></tr></thead>
                <tbody class="rate-subito">
                  <tr class="rate-mese"><td><strong>Tutto subito</strong></td><td class="num">{{ euro(rate.pac + rate.extra) }}</td>
                    <td v-for="c in rate.subito.classi" :key="c.classe" class="num">{{ pctS(c.finale) }}</td>
                    <td class="num"><strong>{{ num(rate.subito.scarto, 1) }}</strong></td><td class="num tenue">{{ euro(0) }}</td></tr>
                  <tr class="rate-ordini"><td :colspan="rate.subito.classi.length + 4" class="piccolo tenue"><div class="rate-ordini-testo">Acquisti: {{ ordiniInParole(rate.subito.ordini) }}</div></td></tr>
                </tbody>
                <tbody v-for="m in rate.rate" :key="m.mese">
                  <tr class="rate-mese"><td>Mese {{ m.mese }}</td><td class="num">{{ euro(m.versato) }}</td>
                    <td v-for="c in m.classi" :key="c.classe" class="num">{{ pctS(c.finale) }}</td>
                    <td class="num"><strong>{{ num(m.scarto, 1) }}</strong></td><td class="num tenue">{{ euro(m.extra_da_investire) }}</td></tr>
                  <tr class="rate-ordini"><td :colspan="m.classi.length + 4" class="piccolo tenue"><div class="rate-ordini-testo">Acquisti: {{ ordiniInParole(m.ordini) }}</div></td></tr>
                </tbody>
              </table>
            </div>
            <p v-if="rate.nota" class="tenue piccolo">{{ rate.nota }}</p>
          </template>
        </template>
      </Carta>

      <!-- Salva insieme obiettivi, fasce, PAC e riserva, che stanno in carte diverse: la barra resta in vista finché ci sono modifiche. -->
      <div v-if="app.v2.obiettiviCambiati" class="barra-salva" role="status">
        <span>Modifiche non salvate a obiettivi, fasce, PAC o riserva</span>
        <Pulsante primario @click="app.v2SalvaObiettivi()">Salva</Pulsante>
      </div>
    </template>
  </div>
</template>
