<!-- Carta «Categorie delle spese» in Movimenti (GET/PUT /api/v2/categorie): le regole «se la descrizione contiene… →
     categoria», provate in ordine (vince la prima), e i movimenti già salvati senza categoria a cui le regole ne darebbero
     una, con il pulsante per applicarle. Le regole riempiono solo categorie vuote. Fornisce anche l'elenco
     «elenco-categorie-v2» per i campi categoria della pagina. Con un server di prima la carta non compare.
     Dal 2/12/2026 «Regole suggerite»: le descrizioni dei movimenti senza categoria che nessuna regola prende (suggerimenti,
     assenti con il server di prima); scelta la categoria, «Aggiungi» mette la regola in fondo all'elenco, da salvare. -->
<script setup>
import { ref, watch, computed } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euroSegno, dataIt } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Pulsante from '../base/Pulsante.vue'

const dati = ref(null)
const regole = ref([])
const modificate = ref(false)
const occupato = ref(false)
const errore = ref('')

async function carica() {
  if (modificate.value) return            // non buttare via le regole che si stanno scrivendo
  try {
    dati.value = await api('GET', '/v2/categorie')
    regole.value = dati.value.regole.map(r => ({ ...r }))
  } catch (e) { dati.value = null }
}
watch(() => app.dati.revisione, carica, { immediate: true })

const daApplicare = computed(() => (dati.value && dati.value.da_applicare) || [])
const usati = ref(new Set())             // suggerimenti già messi fra le regole (non ancora salvate)
const scelte = ref({})                     // categoria scritta per ogni suggerimento
const tuttiSuggerimenti = ref(false)
const suggerimenti = computed(() => ((dati.value && dati.value.suggerimenti) || []).filter(x => !usati.value.has(x.contiene)))
const suggerimentiVisti = computed(() => tuttiSuggerimenti.value ? suggerimenti.value : suggerimenti.value.slice(0, 6))
function usaSuggerimento(x) {
  const categoria = (scelte.value[x.contiene] || '').trim()
  if (!categoria) return
  regole.value.push({ contiene: x.contiene, categoria })
  usati.value = new Set([...usati.value, x.contiene])
  cambia()
}
function cambia() { modificate.value = true; errore.value = '' }
function aggiungi() { regole.value.push({ contiene: '', categoria: '' }); cambia() }
function togli(i) { regole.value.splice(i, 1); cambia() }
function sposta(i, verso) {
  const j = i + verso
  if (j < 0 || j >= regole.value.length) return
  const r = regole.value
  ;[r[i], r[j]] = [r[j], r[i]]
  cambia()
}
async function salva() {
  occupato.value = true
  try {
    const r = await api('PUT', '/v2/categorie/regole', { regole: regole.value })
    modificate.value = false
    usati.value = new Set()
    app.avvisa(r.da_applicare ? `Regole salvate: ${r.da_applicare} movimenti senza categoria possono riceverne una` : 'Regole salvate')
    await carica()
  } catch (e) { errore.value = e.message } finally { occupato.value = false }
}
function annulla() { modificate.value = false; errore.value = ''; usati.value = new Set(); carica() }
async function applica() {
  occupato.value = true
  try {
    const r = await api('POST', '/v2/categorie/applica', {})
    app.avvisa(`Categoria data a ${r.cambiati} movimenti`)
    await app.v2Carica('movimenti')
    await carica()
  } catch (e) { app.avvisa(e.message) } finally { occupato.value = false }
}
</script>

<template>
  <datalist v-if="dati" id="elenco-categorie-v2"><option v-for="c in dati.categorie" :key="c" :value="c" /></datalist>
  <Carta v-if="dati" titolo="Categorie delle spese" piegabile chiave="movimenti-categorie">
    <template #azioni><Aiuto>Ogni regola dice: se la descrizione del movimento contiene questo testo (senza badare a maiuscole e spazi), la categoria è questa. Le regole si provano dall'alto in basso e vince la prima che va bene. Valgono per le entrate e le uscite dei conti (non per trasferimenti, acquisti e vendite, interessi, imposte e rettifiche) e riempiono solo una categoria vuota: quella scritta a mano non cambia. Si applicano da sole ai movimenti nuovi e a quelli importati dagli estratti conto; per quelli già salvati c'è il pulsante qui sotto. La categoria di un singolo movimento si cambia aprendo la sua riga.</Aiuto></template>
    <p v-if="!regole.length" class="tenue">Nessuna regola: aggiungine una, per esempio «pastofast» → «Cibo a domicilio».</p>
    <table v-else class="v2-tabella v2-regole-categorie">
      <thead><tr><th>Se la descrizione contiene</th><th>Categoria</th><th></th></tr></thead>
      <tbody>
        <tr v-for="(r, i) in regole" :key="i">
          <td><input type="text" v-model="r.contiene" maxlength="60" aria-label="Testo da cercare nella descrizione" @input="cambia"></td>
          <td><input type="text" v-model="r.categoria" maxlength="60" list="elenco-categorie-v2" aria-label="Categoria" @input="cambia"></td>
          <td class="una-riga">
            <button type="button" class="icona-btn" title="Più in alto" aria-label="Sposta più in alto" :disabled="i === 0" @click="sposta(i, -1)">↑</button>
            <button type="button" class="icona-btn" title="Più in basso" aria-label="Sposta più in basso" :disabled="i === regole.length - 1" @click="sposta(i, 1)">↓</button>
            <button type="button" class="icona-btn" title="Togli" aria-label="Togli la regola" @click="togli(i)">×</button>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="errore" class="errore-modulo" role="alert">{{ errore }}</div>
    <div class="v2-azioni">
      <Pulsante piccolo icona="piu" @click="aggiungi">Aggiungi regola</Pulsante>
      <template v-if="modificate">
        <Pulsante piccolo primario :disabled="occupato" @click="salva">Salva le regole</Pulsante>
        <Pulsante piccolo :disabled="occupato" @click="annulla">Annulla</Pulsante>
      </template>
    </div>
    <div v-if="suggerimenti.length" class="v2-suggerimenti">
      <div class="piccolo"><strong>Regole suggerite</strong> <span class="tenue">· dai movimenti senza categoria che nessuna regola prende</span></div>
      <ul class="v2-resoconto-lista">
        <li v-for="x in suggerimentiVisti" :key="x.contiene" class="v2-suggerimento">
          <span>«{{ x.contiene }}» <span class="tenue piccolo">{{ x.quanti === 1 ? '1 movimento' : x.quanti + ' movimenti' }} · {{ euroSegno(x.importo) }} · ultimo il {{ dataIt(x.ultimo) }}</span></span>
          <span class="una-riga">
            <input type="text" v-model="scelte[x.contiene]" maxlength="60" list="elenco-categorie-v2" placeholder="Categoria" :aria-label="'Categoria per ' + x.contiene" @keydown.enter.prevent="usaSuggerimento(x)">
            <Pulsante piccolo :disabled="!(scelte[x.contiene] || '').trim()" @click="usaSuggerimento(x)">Aggiungi</Pulsante>
          </span>
        </li>
      </ul>
      <Pulsante v-if="!tuttiSuggerimenti && suggerimenti.length > 6" piccolo @click="tuttiSuggerimenti = true">Mostra tutti ({{ suggerimenti.length }})</Pulsante>
      <p class="tenue piccolo">«Aggiungi» mette la regola in fondo all'elenco: poi salva le regole e applicale. Il testo si può accorciare nell'elenco prima di salvare. I movimenti con una descrizione generica («Bonifico eseguito») non hanno suggerimenti: la categoria si dà aprendo la loro riga in Movimenti.</p>
    </div>
    <template v-if="!modificate && daApplicare.length">
      <p class="piccolo"><strong>{{ daApplicare.length }}</strong> {{ daApplicare.length === 1 ? 'movimento già salvato riceverebbe' : 'movimenti già salvati riceverebbero' }} una categoria dalle regole.</p>
      <details class="piccolo">
        <summary>Vedi quali</summary>
        <ul class="v2-resoconto-lista">
          <li v-for="m in daApplicare" :key="m.id">{{ dataIt(m.data) }} · {{ m.descrizione }} <span class="tenue">({{ m.conto }})</span> · {{ euroSegno(m.importo) }} → <strong>{{ m.categoria }}</strong></li>
        </ul>
      </details>
      <Pulsante piccolo primario :disabled="occupato" @click="applica">Applica le regole a questi movimenti</Pulsante>
    </template>
  </Carta>
</template>
