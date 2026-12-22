<!-- Carta «Controllo col broker» nella schermata Strumenti (GET/POST /api/v2/quadratura): per ogni strumento posseduto la
     quantità secondo l'app e per ogni conto il saldo di oggi; l'utente scrive quelli che legge nell'app del broker o
     della banca e l'app segna le differenze. Si confrontano solo le righe compilate. Con un server di prima la carta
     non compare. -->
<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, euroSegno, quantita, dataIt } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Pulsante from '../base/Pulsante.vue'

const dati = ref(null)
const scritti = reactive({ strumenti: {}, conti: {} })
const esito = ref(null)
const invio = ref(false)

async function carica() {
  try { dati.value = await api('GET', '/v2/quadratura') } catch (e) { dati.value = null }
}
watch(() => app.dati.revisione, carica, { immediate: true })

const perRiga = computed(() => {
  const m = {}
  for (const r of (esito.value && esito.value.righe) || []) m[r.tipo + ':' + r.id] = r
  return m
})
const ultimo = computed(() => dati.value && dati.value.ultimo)
const nomiDifferenze = computed(() => ((ultimo.value && ultimo.value.righe) || []).filter(r => !r.torna).map(r => r.nome).join(', '))
const compilate = computed(() => [...Object.values(scritti.strumenti), ...Object.values(scritti.conti)].some(v => v && String(v).trim()))
const segnoQ = (v) => (v > 0 ? '+' : '') + quantita(v, 6)

async function confronta() {
  invio.value = true
  try {
    esito.value = await api('POST', '/v2/quadratura', { strumenti: scritti.strumenti, conti: scritti.conti })
    dati.value = { ...dati.value, ultimo: esito.value }
    const n = esito.value.differenze
    app.avvisa(n ? (n === 1 ? 'Una differenza: è segnata in rosso.' : n + ' differenze: sono segnate in rosso.') : 'Tutto torna.', n ? 'errore' : undefined)
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    invio.value = false
  }
}
function svuota() {
  scritti.strumenti = {}
  scritti.conti = {}
  esito.value = null
}
</script>

<template>
  <Carta v-if="dati && (dati.strumenti.length || dati.conti.length)" titolo="Controllo col broker" piegabile chiave="strumenti-controllo">
    <template #azioni><Aiuto>Apri l'app del broker o della banca e scrivi qui le quantità e i saldi che vedi: l'app li confronta con i suoi. Scrivi tutte le cifre che il broker mostra: una piccola differenza dovuta all'arrotondamento (metà dell'ultima cifra scritta) non conta. Le righe lasciate vuote non si confrontano. Le quantità sommano tutti i comparti. Se una quantità non torna, di solito manca un'operazione (importa l'estratto o aggiungila in Movimenti) oppure c'è un frazionamento da registrare nella scheda dello strumento. Se non torna un saldo, importa l'estratto del conto.</Aiuto></template>
    <p v-if="ultimo" class="piccolo" role="status">
      Ultimo controllo il {{ dataIt(ultimo.giorno) }}:
      <strong v-if="!ultimo.differenze" class="su">tutto tornava</strong>
      <strong v-else class="giu">{{ ultimo.differenze === 1 ? 'una differenza' : ultimo.differenze + ' differenze' }}</strong><span v-if="ultimo.differenze" class="tenue"> ({{ nomiDifferenze }})</span>.
    </p>
    <p v-else class="piccolo tenue">Non hai ancora fatto un controllo.</p>
    <form @submit.prevent="confronta">
      <div class="v2-tabella-scorre">
        <table class="v2-tabella">
          <thead><tr><th>Strumento</th><th class="num">Secondo l'app</th><th class="num">Nel broker</th><th class="num">Differenza</th></tr></thead>
          <tbody>
            <tr v-for="s in dati.strumenti" :key="'s' + s.id">
              <td><strong>{{ s.nome }}</strong> <span class="tenue piccolo">{{ s.sigla || s.isin }}</span></td>
              <td class="num">{{ quantita(s.app, 6) }}</td>
              <td class="num"><input v-model="scritti.strumenti[s.id]" type="text" inputmode="decimal" autocomplete="off" class="v2-controllo-campo" :aria-label="'Quantità di ' + s.nome + ' nel broker'"></td>
              <td class="num">
                <template v-if="perRiga['strumento:' + s.id]">
                  <span v-if="perRiga['strumento:' + s.id].torna" class="su">torna</span>
                  <strong v-else class="giu">{{ segnoQ(perRiga['strumento:' + s.id].differenza) }} nell'app</strong>
                </template>
                <span v-else class="tenue">—</span>
              </td>
            </tr>
          </tbody>
          <thead><tr><th>Conto</th><th class="num">Saldo nell'app</th><th class="num">Nella banca</th><th class="num">Differenza</th></tr></thead>
          <tbody>
            <tr v-for="c in dati.conti" :key="'c' + c.id">
              <td><strong>{{ c.nome }}</strong></td>
              <td class="num">{{ euro(c.app) }}</td>
              <td class="num"><input v-model="scritti.conti[c.id]" type="text" inputmode="decimal" autocomplete="off" class="v2-controllo-campo" :aria-label="'Saldo di ' + c.nome + ' nella banca'"></td>
              <td class="num">
                <template v-if="perRiga['conto:' + c.id]">
                  <span v-if="perRiga['conto:' + c.id].torna" class="su">torna</span>
                  <strong v-else class="giu">{{ euroSegno(perRiga['conto:' + c.id].differenza) }} nell'app</strong>
                </template>
                <span v-else class="tenue">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="v2-controllo-azioni">
        <Pulsante primario type="submit" :disabled="!compilate || invio">{{ invio ? 'Confronto…' : 'Confronta' }}</Pulsante>
        <Pulsante v-if="compilate || esito" @click="svuota">Svuota</Pulsante>
      </div>
    </form>
  </Carta>
</template>

