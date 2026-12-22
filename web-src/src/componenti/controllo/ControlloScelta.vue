<!-- La riga per scegliere il titolo da controllare: un pulsante per ogni azione che possiedi,
     più una ricerca per nome, sigla o ISIN di un'altra azione (anche se non è nel portafoglio).
     Le ultime azioni cercate restano qui sotto come scorciatoie (si ricordano nel browser, non nel database). -->
<script setup>
import Pulsante from '../base/Pulsante.vue'
import { ref, onBeforeUnmount } from 'vue'
import { api } from '../../logica/server.js'
import { messaggioErrore } from '../../logica/controllo.js'

const props = defineProps({
  titoli: { type: Array, required: true },       // le azioni dell'app
  scelto: { type: Number, default: null },        // l'id del titolo aperto
  libera: { type: String, default: '' },          // la sigla aperta che non è nel portafoglio
})
const emit = defineEmits(['scegli', 'cerca'])

const CHIAVE_RECENTI = 'patrimonio.controllo.recenti'
const MASSIMO_RECENTI = 8
function leggiRecenti() {
  try {
    const l = JSON.parse(localStorage.getItem(CHIAVE_RECENTI) || '[]')
    return Array.isArray(l) ? l.filter((x) => x && x.simbolo).slice(0, MASSIMO_RECENTI) : []
  } catch (e) { return [] }
}
function scriviRecenti(l) {
  try { localStorage.setItem(CHIAVE_RECENTI, JSON.stringify(l)) } catch (e) { /* senza memoria del browser la cronologia dura fino alla chiusura */ }
}
const recenti = ref(leggiRecenti())   // le ultime azioni cercate: la più recente per prima

const testo = ref('')
const risultati = ref([])        // le azioni trovate (gli ETF e il resto si scartano: qui si controllano solo azioni)
const cercato = ref('')          // il testo a cui si riferisce l'elenco
const cercando = ref(false)
const messaggio = ref('')
let attesa = null                // la ricerca scatta mezzo secondo dopo l'ultimo tasto
let giro = 0                     // scarta le risposte arrivate dopo una ricerca più recente

onBeforeUnmount(() => clearTimeout(attesa))

function alCambio() {
  clearTimeout(attesa)
  if (testo.value.trim().length < 2) { giro++; risultati.value = []; cercato.value = ''; messaggio.value = ''; cercando.value = false; return }
  attesa = setTimeout(() => trova(false), 600)
}

async function trova(conInvio) {
  clearTimeout(attesa)
  const q = testo.value.trim()
  if (q.length < 2) return
  const mio = ++giro
  cercando.value = true
  messaggio.value = ''
  try {
    const esito = await api('GET', '/ricerca?tipo=titoli&q=' + encodeURIComponent(q))
    if (mio !== giro) return
    risultati.value = (esito.risultati || []).filter((r) => r.classe === 'azione')
    cercato.value = q
    // Invio su una sigla esatta (OMGX): si apre subito, come prima.
    const esatta = risultati.value.find((r) => r.disponibile && r.fonte === 'finnhub' && String(r.simbolo).toUpperCase() === q.toUpperCase())
    if (conInvio && esatta) { scegli(esatta); return }
    if (!risultati.value.length) messaggio.value = 'Nessuna azione trovata per «' + q + '». Prova con la sigla o con il nome per intero.'
  } catch (e) {
    if (mio !== giro) return
    risultati.value = []
    messaggio.value = messaggioErrore(e)
  } finally {
    if (mio === giro) cercando.value = false
  }
}

function ricorda(simbolo, nome) {
  const s = String(simbolo).toUpperCase()
  recenti.value = [{ simbolo: s, nome: nome || s }, ...recenti.value.filter((x) => x.simbolo.toUpperCase() !== s)].slice(0, MASSIMO_RECENTI)
  scriviRecenti(recenti.value)
}
function dimentica() { recenti.value = []; scriviRecenti([]) }

function riapri(x) {
  ricorda(x.simbolo, x.nome)
  emit('cerca', x.simbolo)
}

function scegli(r) {
  ricorda(r.simbolo, r.nome)
  emit('cerca', String(r.simbolo))
  giro++
  testo.value = ''
  risultati.value = []
  cercato.value = ''
  messaggio.value = ''
}

// Le azioni USA hanno i bilanci della SEC, quelle con quotazione europea di Yahoo (meno completi); le altre borse non si aprono.
const apribile = (r) => r.disponibile && (r.fonte === 'finnhub' || r.fonte === 'yahoo')
</script>

<template>
  <div class="ct-scelta" role="tablist" aria-label="Titolo da controllare">
    <button v-for="t in titoli" :key="t.id" type="button" role="tab" class="ct-chip"
            :aria-selected="t.id === scelto" @click="$emit('scegli', t.id)">
      {{ t.sigla || t.nome }}
    </button>
  </div>
  <form class="ct-cerca" @submit.prevent="trova(true)">
    <label class="campo">
      <span>Controlla un'altra azione</span>
      <input type="text" v-model="testo" @input="alCambio" autocomplete="off" spellcheck="false" maxlength="60" placeholder="nome, sigla o ISIN (per esempio Omega)">
    </label>
    <Pulsante type="submit" :disabled="testo.trim().length < 2 || cercando">{{ cercando ? 'Cerco…' : 'Cerca' }}</Pulsante>
  </form>
  <div v-if="recenti.length" class="ct-recenti" role="group" aria-label="Azioni cercate di recente">
    <svg class="ct-recenti-icona" viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="8" cy="8" r="6.25"/><path d="M8 4.5V8l2.25 1.5"/></svg>
    <div class="ct-recenti-lista">
      <button v-for="x in recenti" :key="x.simbolo" type="button" class="ct-recente" :class="{ aperta: x.simbolo.toUpperCase() === (libera || '').toUpperCase() }"
              :aria-pressed="x.simbolo.toUpperCase() === (libera || '').toUpperCase()" :title="x.nome" @click="riapri(x)">
        <strong>{{ x.simbolo }}</strong><span v-if="x.nome && x.nome.toUpperCase() !== x.simbolo.toUpperCase()">{{ x.nome }}</span>
      </button>
    </div>
    <button type="button" class="ct-dimentica" aria-label="Svuota le ricerche recenti" title="Svuota le ricerche recenti" @click="dimentica">
      <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8"/></svg>
    </button>
  </div>
  <p v-if="messaggio" class="tenue piccolo ct-cerca-nota">{{ messaggio }}</p>
  <div v-if="risultati.length" class="risultati ct-risultati" role="listbox" :aria-label="'Risultati per ' + cercato">
    <button v-for="(r, i) in risultati" :key="r.simbolo + i" type="button" role="option" class="risultato"
            :class="{ spento: !apribile(r) }" :disabled="!apribile(r)" @click="scegli(r)">
      <strong>{{ r.nome }}</strong><span class="etichetta">{{ r.sigla }}</span>
      <span class="dove">{{ 'Borsa: ' + r.borsa + (r.valuta ? ' · Valuta: ' + r.valuta : '') }}</span>
      <span v-if="!apribile(r)" class="nota">Bilanci non disponibili per questa borsa</span>
    </button>
  </div>
</template>
