<!-- Carta «Ogni mese» nella schermata Conti (dati versione 33, GET /api/v2/ricorrenti): i movimenti che si ripetono,
     per esempio il bonifico del PAC da BancaDemo a Broker Demo. Qui si aggiungono, si modificano e si tolgono; la
     registrazione di ogni mese si fa dalla carta «Da fare» della Dashboard. Con un server di prima la carta non compare. -->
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
const TIPI = [['trasferimento', 'Trasferimento tra due conti'], ['uscita', 'Uscita'], ['entrata', 'Entrata']]

async function carica() {
  try {
    dati.value = await api('GET', '/v2/ricorrenti')
  } catch (e) {
    dati.value = null                       // server di prima: la carta non compare
  }
}
watch(() => app.dati.revisione, carica, { immediate: true })

const conti = computed(() => app.conti || [])

function descrivi(r) {
  const conti = r.tipo === 'trasferimento' ? `${r.conto} → ${r.a_conto}` : (r.tipo === 'entrata' ? 'entrata su ' : 'uscita da ') + r.conto
  return `${euro(r.importo)} · ${conti} · ogni ${r.giorno} del mese · prossima ${dataIt(r.prossima)}`
}

function nuovo() {
  const primo = conti.value[0], secondo = conti.value[1]
  modulo.value = { tipo: 'trasferimento', conto_id: primo ? primo.id : '', a_conto_id: secondo ? secondo.id : '',
                   importo: '', descrizione: '', prossima: '' }
}
function modifica(r) {
  modulo.value = { id: r.id, tipo: r.tipo, conto_id: r.conto_id, a_conto_id: r.a_conto_id || '', importo: String(r.importo),
                   descrizione: r.descrizione, prossima: r.prossima }
}
async function salva() {
  if (salvando.value) return
  salvando.value = true
  const { id, ...campi } = modulo.value
  if (campi.tipo !== 'trasferimento') campi.a_conto_id = null
  try {
    await api(id ? 'PUT' : 'POST', '/v2/ricorrenti' + (id ? '/' + id : ''), campi)
    app.avvisa(id ? 'Modifica salvata.' : 'Aggiunto: lo trovi nella carta «Da fare» dal giorno indicato.')
    modulo.value = null
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    salvando.value = false
  }
}
function togli(r) {
  app.chiedi('Togliere il movimento che si ripete?',
    `${r.descrizione}. I movimenti già registrati restano nei conti.`, async () => {
      await api('DELETE', '/v2/ricorrenti/' + r.id)
      app.avvisa('Tolto.')
      await carica()
    })
}
</script>

<template>
  <div v-if="dati" class="carta" aria-labelledby="titolo-ricorrenti">
    <div class="carta-testa">
      <h2 id="titolo-ricorrenti">Ogni mese <Aiuto>Movimenti che si ripetono, come il bonifico del PAC. Non si registrano da soli: dal giorno indicato compaiono nella carta «Da fare» della Dashboard, dove con «Registra» confermi data e importo (la banca può spostarli di qualche giorno) e con «Salta» passi al mese dopo.</Aiuto></h2>
      <Pulsante v-if="!modulo && conti.length" piccolo icona="piu" @click="nuovo">Aggiungi</Pulsante>
    </div>
    <p v-if="!dati.ricorrenti.length && !modulo" class="tenue piccolo">Nessun movimento che si ripete.</p>
    <ul v-else-if="dati.ricorrenti.length" class="v2-dafare-elenco">
      <li v-for="r in dati.ricorrenti" :key="r.id">
        <div class="v2-dafare-testo"><strong>{{ r.descrizione }}</strong>
          <div class="tenue">{{ descrivi(r) }}</div></div>
        <Pulsante piccolo icona="matita" @click="modifica(r)" :aria-label="'Modifica ' + r.descrizione">Modifica</Pulsante>
        <Pulsante piccolo pericolo @click="togli(r)" :aria-label="'Togli ' + r.descrizione">Togli</Pulsante>
      </li>
    </ul>

    <form v-if="modulo" class="v2-dafare-altro" @submit.prevent="salva">
      <h3 class="titoletto">{{ modulo.id ? 'Modifica' : 'Nuovo movimento che si ripete' }}</h3>
      <div class="due">
        <label class="campo"><span>Descrizione</span><input type="text" v-model="modulo.descrizione" maxlength="120" required placeholder="Bonifico PAC"></label>
        <label class="campo"><span>Tipo</span><select v-model="modulo.tipo">
          <option v-for="t in TIPI" :key="t[0]" :value="t[0]">{{ t[1] }}</option></select></label>
        <label class="campo"><span>{{ modulo.tipo === 'trasferimento' ? 'Da' : 'Conto' }}</span><select v-model="modulo.conto_id" required>
          <option v-for="c in conti" :key="c.id" :value="c.id">{{ c.nome }}</option></select></label>
        <label v-if="modulo.tipo === 'trasferimento'" class="campo"><span>A</span><select v-model="modulo.a_conto_id" required>
          <option v-for="c in conti" :key="c.id" :value="c.id">{{ c.nome }}</option></select></label>
        <label class="campo"><span>Importo (€)</span><input type="text" inputmode="decimal" v-model="modulo.importo" required></label>
        <label class="campo"><span>Prossima volta</span><input type="date" v-model="modulo.prossima" required>
          <small>Poi ogni mese nello stesso giorno.</small></label>
      </div>
      <div class="piede">
        <Pulsante @click="modulo = null">Annulla</Pulsante>
        <Pulsante primario type="submit" :disabled="salvando">Salva</Pulsante>
      </div>
    </form>
  </div>
</template>
