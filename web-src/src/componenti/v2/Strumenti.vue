<!-- Strumenti in portafoglio: solo quelli posseduti oggi (tutti i comparti sommati), con valore, guadagno e il prezzo
     degli ultimi 3 mesi. Al clic la riga mostra l'anagrafica. I venduti e i candidati sono nella scheda Storico.
     Sotto, la carta «Controllo col broker» (ControlloBroker.vue). -->
<script setup>
import { computed, ref } from 'vue'
import { app } from '../../logica/app.js'
import { euro, euroSegno, num, dataIt, quantita } from '../../logica/formati.js'
import { NOMI_STATO } from '../../logica/contabilita.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Minigrafico from '../base/Minigrafico.vue'
import Riavvia from './Riavvia.vue'
import AnagraficaStrumento from './AnagraficaStrumento.vue'
import ControlloBroker from './ControlloBroker.vue'

const cerca = ref('')
const aperta = ref(null)
const pctS = (v) => v == null ? '—' : (v > 0 ? '+' : '') + num(v, 2) + ' %'
const tono = (v) => v == null || v === 0 ? '' : v > 0 ? 'su' : 'giu'
const righe = computed(() => {
  const t = cerca.value.trim().toLowerCase()
  return ((app.v2.andamento && app.v2.andamento.attuali) || [])
    .filter(r => !t || [r.nome, r.isin, r.ticker].some(x => x && x.toLowerCase().includes(t)))
})
const totali = computed(() => {
  const r = righe.value
  const valore = r.reduce((s, x) => s + (x.valore || 0), 0)
  const carico = r.reduce((s, x) => s + (x.carico || 0), 0)
  return { valore, carico, plus: valore - carico, pct: carico > 0 ? (valore - carico) / carico * 100 : null }
})
const apri = (id) => { aperta.value = aperta.value === id ? null : id }
</script>

<template>
  <div class="v2">
    <div class="v2-testa"><h1>Strumenti in portafoglio</h1></div>
    <Riavvia v-if="app.v2.attivo === false" />
    <div v-else-if="!app.v2.andamento" class="carta vuoto"><p role="status"><span class="rotella" aria-hidden="true"></span> Carico gli strumenti…</p></div>
    <div v-else-if="app.v2.andamento.assente" class="carta v2-riavvia">
      <h2>Riavvia l'app per vedere l'andamento</h2>
      <p>L'interfaccia è già aggiornata, ma il programma sul computer è ancora quello di prima. Chiudi la finestra nera dell'app e riaprila con <strong>avvia.bat</strong>.</p>
    </div>
    <template v-else>
      <div class="v2-filtri">
        <label class="campo compatto"><span>Cerca</span><input type="search" v-model="cerca" placeholder="Nome, ISIN, ticker…"></label>
      </div>
      <Carta :titolo="righe.length + (righe.length === 1 ? ' strumento' : ' strumenti')">
        <template #azioni><Aiuto>Solo gli strumenti che possiedi oggi, sommando tutti i comparti. Guadagno = valore di oggi − prezzo di carico (commissioni comprese). Il minigrafico è il prezzo dello strumento negli ultimi 3 mesi, nella sua valuta. Clic sulla riga per ISIN, fonte dei prezzi e composizione; i venduti sono nella scheda «Storico». Per aggiungere uno strumento usa «Altro → Nuovo strumento» in Movimenti.</Aiuto></template>
        <div class="v2-tabella-scorre">
          <table class="v2-tabella tabella-strumenti">
            <thead><tr><th>Nome</th><th class="num">Quantità</th><th class="num">Prezzo</th><th class="num">Carico</th><th class="num">Valore</th><th class="num">Guadagno</th><th class="num">%</th><th>Ultimi 3 mesi</th></tr></thead>
            <tbody>
              <template v-for="r in righe" :key="r.strumento_id">
                <tr class="cliccabile" @click="apri(r.strumento_id)">
                  <td class="una-riga"><button type="button" class="apri-riga" :aria-expanded="aperta === r.strumento_id" :aria-label="'Dettaglio di ' + r.nome" @click.stop="apri(r.strumento_id)"><span aria-hidden="true"></span></button><strong>{{ r.nome }}</strong>
                    <span class="tenue piccolo sigla">{{ r.ticker }}</span>
                    <span v-if="r.stato !== 'disponibile'" class="pastiglia" :class="'stato-' + r.stato" :title="r.fonte_prezzo">{{ NOMI_STATO[r.stato] }}</span></td>
                  <td class="num">{{ quantita(r.quantita) }}</td>
                  <td class="num">{{ r.prezzo != null ? num(r.prezzo, 4) + ' ' + r.valuta : '—' }}<div v-if="r.data_prezzo" class="tenue piccolo">{{ dataIt(r.data_prezzo) }}</div></td>
                  <td class="num">{{ euro(r.carico) }}</td>
                  <td class="num"><strong>{{ euro(r.valore) }}</strong></td>
                  <td class="num" :class="tono(r.plus)">{{ euroSegno(r.plus) }}</td>
                  <td class="num" :class="tono(r.plus)">{{ pctS(r.plus_pct) }}</td>
                  <td class="c-mini"><Minigrafico :valori="r.minigrafico.prezzi" :etichetta="'Prezzo negli ultimi 3 mesi: ' + pctS(r.variazione_3m_pct)" />
                    <span v-if="r.variazione_3m_pct != null" class="piccolo" :class="tono(r.variazione_3m_pct)">{{ pctS(r.variazione_3m_pct) }}</span></td>
                </tr>
                <tr v-if="aperta === r.strumento_id" class="dettaglio">
                  <td colspan="8">
                    <div class="tenue piccolo">Comprato dal {{ r.primo_acquisto ? dataIt(r.primo_acquisto) : '—' }} · {{ r.comparti.length > 1 ? 'Comparti' : 'Comparto' }}: {{ r.comparti.join(', ') }}
                      <template v-if="r.realizzato"> · Già realizzato con vendite parziali: <span :class="tono(r.realizzato)">{{ euroSegno(r.realizzato) }}</span></template>
                      <template v-if="r.fonte_prezzo"> · Prezzo da: {{ r.fonte_prezzo }}</template></div>
                    <AnagraficaStrumento :id="r.strumento_id" />
                  </td>
                </tr>
              </template>
              <tr v-if="!righe.length"><td colspan="8" class="tenue">{{ cerca ? 'Nessuno strumento posseduto corrisponde alla ricerca.' : 'Nessuno strumento in portafoglio.' }}</td></tr>
            </tbody>
            <tfoot v-if="righe.length > 1"><tr>
              <th>Totale</th><td></td><td></td><td class="num">{{ euro(totali.carico) }}</td><td class="num"><strong>{{ euro(totali.valore) }}</strong></td>
              <td class="num" :class="tono(totali.plus)">{{ euroSegno(totali.plus) }}</td><td class="num" :class="tono(totali.plus)">{{ pctS(totali.pct) }}</td><td></td>
            </tr></tfoot>
          </table>
        </div>
      </Carta>
      <ControlloBroker />
    </template>
  </div>
</template>
