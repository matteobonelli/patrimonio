<!-- Carta «Spese previste» nella schermata Conti (dati versione 35, GET /api/v2/spese-previste): spese che si sanno in
     anticipo (vacanze, assicurazione, regali...). I soldi restano sul conto scelto; l'app calcola quanto dovrebbe
     essere già da parte oggi (in modo lineare fino alla data) e lo toglie dalla liquidità che PAC e ribilanciamento
     possono investire. Qui si aggiungono, si modificano, si segnano come fatte e si tolgono; quelle vicine compaiono
     anche in «Da fare». Con un server di prima la carta non compare. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, dataIt } from '../../logica/formati.js'
import Pulsante from '../base/Pulsante.vue'
import Aiuto from '../base/Aiuto.vue'

const dati = ref(null)
const modulo = ref(null)            // null = chiuso; { id?, ...campi } = aggiunta o modifica
const salvando = ref(false)

async function carica() {
  try {
    dati.value = await api('GET', '/v2/spese-previste')
  } catch (e) {
    dati.value = null                       // server di prima: la carta non compare
  }
}
watch(() => app.dati.revisione, carica, { immediate: true })

const conti = computed(() => app.conti || [])
const virgola = (v) => String(Math.round(v * 100) / 100).replace('.', ',')
const NOMI_STATO = { scaduta: 'da pagare', vicina: 'entro 30 giorni' }

function descrivi(s) {
  return `${euro(s.importo)} il ${dataIt(s.data)}${s.ripeti === 'annuale' ? ', ogni anno' : ''} · su ${s.conto}`
}

function nuovo() {
  const bancademo = conti.value.find(c => /bancademo/i.test(c.nome)) || conti.value[0]
  modulo.value = { nome: '', importo: '', data: '', gia_da_parte: '', conto_id: bancademo ? bancademo.id : '', ripeti: '' }
}
function modifica(s) {
  modulo.value = { id: s.id, nome: s.nome, importo: virgola(s.importo), data: s.data, gia_da_parte: virgola(s.da_parte),
                   conto_id: s.conto_id, ripeti: s.ripeti }
}
async function salva() {
  if (salvando.value) return
  salvando.value = true
  const { id, ...campi } = modulo.value
  try {
    await api(id ? 'PUT' : 'POST', '/v2/spese-previste' + (id ? '/' + id : ''), campi)
    app.avvisa(id ? 'Modifica salvata.' : 'Aggiunta: da oggi la quota da parte non conta come liquidità da investire.')
    modulo.value = null
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    salvando.value = false
  }
}
function fatta(s) {
  const dopo = s.ripeti === 'annuale' ? 'Passa alla stessa data dell\'anno prossimo e l\'accantonamento riparte da zero.' : 'Si chiude e non conta più.'
  app.chiedi('Spesa fatta?', `${s.nome}, ${euro(s.importo)}. ${dopo} Il movimento sul conto arriva dall'estratto o lo scrivi in Movimenti.`, async () => {
    await api('POST', '/v2/spese-previste/' + s.id + '/fatta', {})
    app.avvisa('Segnata come fatta.')
    await carica()
  })
}
function togli(s) {
  app.chiedi('Togliere la spesa prevista?', `${s.nome}. I movimenti dei conti non cambiano.`, async () => {
    await api('DELETE', '/v2/spese-previste/' + s.id, {})
    app.avvisa('Tolta.')
    await carica()
  })
}
</script>

<template>
  <div v-if="dati" class="carta" aria-labelledby="titolo-spese-previste">
    <div class="carta-testa">
      <h2 id="titolo-spese-previste">Spese previste <Aiuto>Spese che sai in anticipo: vacanze, assicurazione, regali, un computer. I soldi restano sul conto che scegli; l'app calcola quanto dovrebbe essere già da parte oggi (cresce ogni giorno fino alla data della spesa, partendo da quanto hai già messo da parte) e lo toglie dalla liquidità che il PAC e il ribilanciamento considerano investibile. Non sposta soldi e non vende nulla. Quando hai pagato, «Fatta»: una spesa di ogni anno passa all'anno dopo.</Aiuto></h2>
      <Pulsante v-if="!modulo && conti.length" piccolo icona="piu" @click="nuovo">Aggiungi</Pulsante>
    </div>
    <p v-if="!dati.spese.length && !modulo" class="tenue piccolo">Nessuna spesa prevista.</p>
    <template v-else-if="dati.spese.length">
      <p class="piccolo">Da parte oggi <strong>{{ euro(dati.totale_da_parte, 0) }}</strong> · da mettere da parte <strong>{{ euro(dati.totale_al_mese, 0) }} al mese</strong></p>
      <p v-for="x in dati.scoperti" :key="x.conto_id" class="avviso piccolo">Su {{ x.conto }} ci sono {{ euro(x.saldo, 0) }}, ma per le spese previste dovrebbero esserci {{ euro(x.da_parte, 0) }}: mancano {{ euro(x.mancano, 0) }}.</p>
      <ul class="v2-dafare-elenco">
        <li v-for="s in dati.spese" :key="s.id">
          <div class="v2-dafare-testo"><strong>{{ s.nome }}</strong>
            <span v-if="NOMI_STATO[s.stato]" class="pastiglia" :class="s.stato === 'scaduta' ? 'stato-mancante' : 'stato-stimato'">{{ NOMI_STATO[s.stato] }}</span>
            <div class="tenue">{{ descrivi(s) }}</div>
            <div class="tenue">da parte oggi {{ euro(s.da_parte, 0) }}<template v-if="s.al_mese > 0"> · {{ euro(s.al_mese, 0) }} al mese</template></div></div>
          <Pulsante v-if="s.stato !== 'futura'" piccolo primario @click="fatta(s)" :aria-label="'Fatta: ' + s.nome">Fatta</Pulsante>
          <Pulsante piccolo icona="matita" @click="modifica(s)" :aria-label="'Modifica ' + s.nome">Modifica</Pulsante>
          <Pulsante piccolo pericolo @click="togli(s)" :aria-label="'Togli ' + s.nome">Togli</Pulsante>
        </li>
      </ul>
    </template>

    <form v-if="modulo" class="v2-dafare-altro" @submit.prevent="salva">
      <h3 class="titoletto">{{ modulo.id ? 'Modifica' : 'Nuova spesa prevista' }}</h3>
      <div class="due">
        <label class="campo"><span>Nome</span><input type="text" v-model="modulo.nome" maxlength="80" required placeholder="Vacanze d'estate"></label>
        <label class="campo"><span>Importo (€)</span><input type="text" inputmode="decimal" v-model="modulo.importo" required></label>
        <label class="campo"><span>Data della spesa</span><input type="date" v-model="modulo.data" required></label>
        <label class="campo"><span>Già da parte (€)</span><input type="text" inputmode="decimal" v-model="modulo.gia_da_parte" placeholder="0">
          <small>{{ modulo.id ? 'Quanto c\'è oggi: da qui riparte il calcolo.' : 'Se hai già messo da parte qualcosa.' }}</small></label>
        <label class="campo"><span>Conto</span><select v-model="modulo.conto_id" required>
          <option v-for="c in conti" :key="c.id" :value="c.id">{{ c.nome }}</option></select></label>
        <label class="campo"><span>Si ripete</span><select v-model="modulo.ripeti">
          <option value="">Una volta</option><option value="annuale">Ogni anno</option></select></label>
      </div>
      <div class="piede">
        <Pulsante @click="modulo = null">Annulla</Pulsante>
        <Pulsante primario type="submit" :disabled="salvando">Salva</Pulsante>
      </div>
    </form>
  </div>
</template>
