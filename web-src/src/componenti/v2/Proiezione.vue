<!-- Scheda «Proiezione» della Dashboard (GET /api/v2/proiezione, 2/12/2026): il patrimonio del perimetro fra 5, 10, 20
     e 30 anni in tre scenari di rendimento costante, con il versamento mensile (predefinito: il PAC salvato, si può
     cambiare per prova senza salvarlo) e una cifra da raggiungere. Tassi e inflazione si salvano
     (POST /api/v2/proiezione/impostazioni). Sono ipotesi, non previsioni. La carta «Quanto pesano i costi» (dati.costi,
     assente con un server di prima) dice quanto in più avrebbero gli investimenti senza TER e bollo. Con un server di prima chiede di riavviare. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, num } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Campo from '../base/Campo.vue'
import Pulsante from '../base/Pulsante.vue'
import Segmenti from '../base/Segmenti.vue'
import GraficoV2 from './GraficoV2.vue'

const dati = ref(null)
const errore = ref('')
const vecchio = ref(false)
const versamento = ref('')
const obiettivo = ref('')
const vista = ref('reale')
const tassi = ref({ prudente: '', medio: '', favorevole: '', inflazione: '' })
const salvati = ref(null)
/** I campi delle ipotesi sono diversi da quelle salvate: compaiono «Salva» e «Annulla». */
const tassiCambiati = computed(() => !!salvati.value && JSON.stringify(tassi.value) !== JSON.stringify(salvati.value))
const salvando = ref(false)

const virgola = (v) => String(v).replace('.', ',')
async function carica() {
  const perimetro = app.v2.perimetro
  const q = new URLSearchParams({ perimetro })
  if (versamento.value.trim()) q.set('versamento', versamento.value)
  if (obiettivo.value.trim()) q.set('obiettivo', obiettivo.value)
  try {
    const r = await api('GET', '/v2/proiezione?' + q)
    if (app.v2.perimetro !== perimetro) return
    dati.value = r
    errore.value = ''
    vecchio.value = false
    const nuovi = { prudente: virgola(r.tassi.prudente), medio: virgola(r.tassi.medio), favorevole: virgola(r.tassi.favorevole), inflazione: virgola(r.inflazione) }
    if (!tassiCambiati.value) tassi.value = { ...nuovi }
    salvati.value = nuovi
  } catch (e) {
    if (e.stato === 404) vecchio.value = true
    else errore.value = e.message
  }
}
watch(() => app.v2.perimetro, () => { versamento.value = ''; carica() }, { immediate: true })
let attesa = null
watch([versamento, obiettivo], () => { clearTimeout(attesa); attesa = setTimeout(carica, 400) })

async function salvaTassi() {
  salvando.value = true
  try {
    const t = tassi.value
    await api('POST', '/v2/proiezione/impostazioni', { proiezione_prudente_pct: t.prudente, proiezione_medio_pct: t.medio,
      proiezione_favorevole_pct: t.favorevole, proiezione_inflazione_pct: t.inflazione })
    salvati.value = null            // così carica() riscrive i campi con i valori appena salvati
    await carica()
  } catch (e) {
    errore.value = e.message
  } finally {
    salvando.value = false
  }
}
function annullaTassi() { tassi.value = { ...salvati.value } }

const COLORI = { prudente: '--classe-azioni', medio: '--accento', favorevole: '--classe-materie_prime' }
const MESI = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']
const meseIt = (m) => { const [a, n] = m.split('-'); return MESI[Number(n) - 1] + ' ' + a }
const pct = (v) => num(v, 2) + ' %'

const anno0 = computed(() => dati.value ? Number(dati.value.oggi.slice(0, 4)) : 0)
const etichette = computed(() => dati.value ? dati.value.scenari[0].punti.map(p => p.anni ? String(anno0.value + p.anni) : 'Oggi') : [])
const linee = computed(() => {
  if (!dati.value) return []
  const campo = vista.value
  return [
    ...dati.value.scenari.map(s => ({ nome: s.nome + ' (' + pct(s.tasso) + ')', valori: s.punti.map(p => p[campo]), colore: COLORI[s.id] })),
    { nome: 'Denaro versato', valori: dati.value.scenari[0].punti.map(p => p.versato), colore: '--testo-2', tratteggio: true },
  ]
})
const righe = computed(() => {
  if (!dati.value) return []
  return dati.value.orizzonti.map((anni, i) => ({
    anni, anno: anno0.value + anni, versato: dati.value.scenari[0].orizzonti[i].versato,
    celle: dati.value.scenari.map(s => s.orizzonti[i]),
  }))
})
const traguardi = computed(() => dati.value && dati.value.obiettivo ? dati.value.scenari.map(s => ({ nome: s.nome, ...s.obiettivo })) : [])
</script>

<template>
  <div v-if="vecchio" class="carta vuoto"><p>Riavvia l'app (chiudi la finestra nera e riapri <strong>avvia.bat</strong>) per vedere la proiezione.</p></div>
  <div v-else-if="dati" class="v2-proiezione">
    <Carta titolo="Proiezione del patrimonio">
      <template #azioni>
        <Segmenti etichetta="Valori" :opzioni="[{ valore: 'reale', testo: 'Euro di oggi' }, { valore: 'nominale', testo: 'Euro di allora' }]" v-model="vista" />
        <Aiuto>Sono ipotesi, non previsioni: ogni scenario fa crescere gli investimenti a un rendimento annuo sempre uguale (netto dei costi: TER dei fondi e bollo, vedi «Quanto pesano i costi»; prima delle tasse sulle plusvalenze), con il versamento alla fine di ogni mese. La liquidità cresce al tasso netto di oggi dei conti ({{ pct(dati.tasso_liquidita) }}, ritenuta del 26% tolta) e non riceve versamenti. «Euro di oggi» toglie l'inflazione ({{ pct(dati.inflazione) }} l'anno): dice cosa potrai comprare con quella cifra. I mercati veri vanno a salti, con anni anche molto negativi.</Aiuto>
      </template>
      <div class="v2-proiezione-campi">
        <Campo etichetta="Versamento mensile (€)" v-model="versamento" inputmode="decimal" :placeholder="num(dati.pac, 0) + ' (PAC salvato)'" />
        <Campo etichetta="Cifra da raggiungere (€)" v-model="obiettivo" inputmode="decimal" placeholder="per esempio 100.000" />
      </div>
      <p class="tenue piccolo">
        Partenza: investimenti {{ euro(dati.investito, 0) }} e liquidità {{ euro(dati.liquidita, 0) }} ({{ dati.perimetro }});
        versamento {{ euro(dati.versamento, 0) }} al mese{{ versamento.trim() ? ', solo per questa prova' : dati.pac ? ' (il PAC salvato)' : '' }}.
      </p>
      <p v-if="errore" class="avviso piccolo">{{ errore }}</p>
      <div class="v2-grafico"><GraficoV2 tipo="linee" :etichette="etichette" :serie="linee" :riservato="app.riservato"
           :descrizione="'Patrimonio nei prossimi ' + dati.anni + ' anni nei tre scenari, ' + (vista === 'reale' ? 'in euro di oggi' : 'in euro di allora')" /></div>
      <ul v-if="traguardi.length" class="v2-proiezione-traguardi">
        <li v-for="t in traguardi" :key="t.nome">
          <strong>{{ t.nome }}</strong>: {{ euro(dati.obiettivo, 0) }}
          <template v-if="t.reale">in euro di oggi a <strong>{{ meseIt(t.reale) }}</strong></template>
          <template v-else>in euro di oggi non entro {{ dati.anni }} anni</template>
          <span class="tenue"><template v-if="t.nominale"> · in euro di allora a {{ meseIt(t.nominale) }}</template></span>
        </li>
      </ul>
    </Carta>
    <Carta titolo="Fra 5, 10, 20 e 30 anni">
      <table class="v2-tabella">
        <thead><tr><th>Fra</th><th class="num">Versato</th><th v-for="s in dati.scenari" :key="s.id" class="num">{{ s.nome }} <span class="tenue">{{ pct(s.tasso) }}</span></th></tr></thead>
        <tbody>
          <tr v-for="r in righe" :key="r.anni">
            <td>{{ r.anni }} anni <span class="tenue piccolo">({{ r.anno }})</span></td>
            <td class="num">{{ euro(r.versato, 0) }}</td>
            <td v-for="(c, i) in r.celle" :key="i" class="num">
              {{ euro(c[vista], 0) }}
              <div class="tenue piccolo">{{ vista === 'reale' ? euro(c.nominale, 0) + ' di allora' : euro(c.reale, 0) + ' di oggi' }}</div>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="tenue piccolo">Versato = partenza più tutti i versamenti; la differenza con il valore di allora è il rendimento composto. Prima delle tasse sulle plusvalenze.</p>
    </Carta>
    <Carta v-if="dati.costi" titolo="Quanto pesano i costi" piegabile chiave="proiezione-costi">
      <template #azioni><Aiuto>I rendimenti degli scenari si intendono già al netto dei costi. Qui vedi quanto avrebbero in più gli investimenti se i costi fossero zero, con lo stesso calcolo: è l'effetto composto dei costi che paghi ogni anno. Contano il TER dei fondi (già tolto dal prezzo, non lo paghi a parte) e il bollo dello 0,2% sui titoli, sui valori di oggi. Le commissioni non contano: quelle di quest'anno sono quasi tutte del primo caricamento del portafoglio.</Aiuto></template>
      <p>Costi di ogni anno: <strong>{{ pct(dati.costi.pct) }}</strong> del valore dei titoli
        <span class="tenue">(TER dei fondi {{ euro(dati.costi.ter) }} + bollo {{ euro(dati.costi.bollo) }} su {{ euro(dati.costi.base, 0) }})</span></p>
      <p v-if="dati.costi.ter_mancanti.length" class="avviso piccolo">Manca il TER di {{ dati.costi.ter_mancanti.join(', ') }}: il peso qui sotto è più basso del vero. Scrivilo nella scheda dello strumento (Strumenti, matita), leggendolo nel KID del fondo.</p>
      <table class="v2-tabella">
        <thead><tr><th>Fra</th><th v-for="s in dati.scenari" :key="s.id" class="num">{{ s.nome }}</th></tr></thead>
        <tbody>
          <tr v-for="r in righe" :key="r.anni">
            <td>{{ r.anni }} anni</td>
            <td v-for="(c, i) in r.celle" :key="i" class="num">{{ c['costi_' + vista] == null ? '—' : '−' + euro(c['costi_' + vista], 0) }}</td>
          </tr>
        </tbody>
      </table>
      <p class="tenue piccolo">Quanto ti tolgono i costi, {{ vista === 'reale' ? 'in euro di oggi' : 'in euro di allora' }}.</p>
    </Carta>
    <Carta titolo="Ipotesi">
      <template #azioni><Aiuto>I tassi sono ipotesi tue (all'inizio quelle predefinite: 2 / 4,5 / 6,5 %), non dati di una fonte. Come orientamento, l'azionario mondiale ha reso nel lungo periodo circa il 5% l'anno oltre l'inflazione, ma con decenni molto diversi; le obbligazioni brevi rendono più o meno quanto il tasso BCE. L'inflazione al 2% è l'obiettivo della BCE, non una previsione.</Aiuto></template>
      <div class="v2-proiezione-campi">
        <Campo etichetta="Prudente (% l'anno)" v-model="tassi.prudente" inputmode="decimal" />
        <Campo etichetta="Medio (% l'anno)" v-model="tassi.medio" inputmode="decimal" />
        <Campo etichetta="Favorevole (% l'anno)" v-model="tassi.favorevole" inputmode="decimal" />
        <Campo etichetta="Inflazione (% l'anno)" v-model="tassi.inflazione" inputmode="decimal" />
      </div>
      <div v-if="tassiCambiati" class="v2-proiezione-azioni">
        <Pulsante primario :disabled="salvando" @click="salvaTassi">Salva le ipotesi</Pulsante>
        <Pulsante @click="annullaTassi">Annulla</Pulsante>
      </div>
    </Carta>
  </div>
  <p v-else-if="errore" class="avviso">{{ errore }}</p>
</template>
