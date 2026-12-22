<!-- «Valore equo»: l'utile atteso dagli analisti moltiplicato per un P/E uguale alla crescita attesa (PEG 1, metodo del video).
     In perdita: il P/E sugli utili futuri a un certo margine netto. Sono numeri di lettura, non consigli.
     Il calcolo è sul server (app/titoli/valore_equo_semplice.py): qui si mostra e, per un titolo in perdita, si salva il margine. -->
<script setup>
import Pulsante from '../base/Pulsante.vue'
import Aiuto from '../base/Aiuto.vue'
import { ref, computed, watch } from 'vue'
import { num } from '../../logica/formati.js'
import { salvaScelte, scriviDistanza, messaggioErrore, simboloValuta } from '../../logica/controllo.js'

const props = defineProps({
  ve: { type: Object, required: true },          // il blocco «valore_equo» della scheda
  strumentoId: { type: Number, default: null },    // null = titolo non in portafoglio: il margine si prova ma non si salva
  provaFn: { type: Function, default: null },      // per un titolo non in portafoglio: rilegge la scheda col margine provato
})
const emit = defineEmits(['salvato'])           // dopo il salvataggio la pagina rilegge la scheda

const dollari = (v) => (v == null ? '—' : num(v, 2, 2) + ' ' + simboloValuta())
const volte = (v) => (v == null ? '—' : num(v, 1, 1) + '×')
const pct = (v) => (v == null ? '—' : num(v, 0) + '%')

const margine = ref('')       // il margine scritto nel campo
const errore = ref('')
const inCorso = ref(false)

// Quando arriva una scheda nuova (o cambia titolo) i campi mostrano ciò che è salvato.
watch(() => [props.strumentoId, props.ve], () => {
  margine.value = props.ve.margine_salvato != null ? String(props.ve.margine_salvato) : ''
  errore.value = ''
}, { immediate: true })

const inPerdita = computed(() => props.ve.tipo === 'perdita')
const prova = computed(() => props.strumentoId == null)    // titolo non in portafoglio: niente salvataggio

async function salva(scelte) {
  errore.value = ''
  inCorso.value = true
  try {
    if (props.strumentoId == null) await props.provaFn(scelte)
    else { await salvaScelte(props.strumentoId, scelte); emit('salvato') }
  } catch (e) {
    errore.value = messaggioErrore(e)
  } finally {
    inCorso.value = false
  }
}
const salvaMargine = () => salva({ margine: margine.value })
const togliMargine = () => salva({ margine: '' })
</script>

<template>
  <section class="carta piatta ct-ve" aria-labelledby="ct-ve-titolo">
    <header class="ct-passo-testa">
      <div>
        <h2 id="ct-ve-titolo">{{ inPerdita ? 'Valore equo' : 'Simulazione a PEG 1' }}</h2>
        <p class="tenue">
          <template v-if="inPerdita">Il titolo non ha un utile atteso positivo: non c'è un prezzo da calcolare, ma si può vedere quanto pagheresti gli utili di domani.</template>
          <template v-else>Simulazione teorica secondaria, non il valore equo.</template>
        </p>
      </div>
      <Aiuto v-if="!inPerdita">Quanto varrebbe l'azione con un P/E uguale alla crescita di un solo anno (PEG 1). Con crescite temporaneamente eccezionali dà numeri troppo alti. Nel video, per Microsoft: PEG 1 = 20 volte (414 $); il premio di qualità (22 volte, 450 $) è un giudizio personale, che qui non si calcola. L'utile atteso è quello «adjusted» degli analisti (di solito senza le voci una tantum), non quello dei bilanci.</Aiuto>
      <Aiuto v-else>Nel video: le aziende della difesa di solito tengono 5-10 centesimi di utile per ogni dollaro di vendite; usa il 10% e il 15%. È un'ipotesi sul futuro, con molta incertezza (margini, azioni nuove, contratti a scatti).</Aiuto>
    </header>

    <!-- Mancano le stime degli analisti -->
    <p v-if="ve.tipo === 'manca'" class="tenue">{{ ve.motivo }}</p>

    <!-- Titolo con utile atteso positivo -->
    <template v-else-if="!inPerdita">
      <div class="ct-ve-numeri">
        <div class="ct-numero">
          <span class="ct-numero-nome">Simulazione a PEG 1</span>
          <strong>{{ dollari(ve.valore_equo) }}</strong>
          <span class="tenue piccolo">
            <template v-if="ve.pe_peg1">{{ volte(ve.pe_peg1) }} l'utile atteso ({{ dollari(ve.utile_atteso) }}) · il prezzo sta {{ scriviDistanza(ve.distanza_pct) }}</template>
            <template v-else>Serve una crescita attesa positiva: non c'è.</template>
          </span>
        </div>
      </div>

      <p v-if="ve.crescita_alta" class="ct-ve-avviso">
        Crescita attesa molto alta ({{ pct(ve.crescita_attesa) }}): un P/E uguale alla crescita è poco credibile. Prendi il prezzo a PEG 1 con cautela.
      </p>
    </template>

    <!-- Titolo in perdita -->
    <template v-else>
      <div class="ct-ve-numeri">
        <div class="ct-numero">
          <span class="ct-numero-nome">Capitalizzazione ÷ ricavi attesi</span>
          <strong>{{ volte(ve.ps_atteso) }}</strong>
          <span class="tenue piccolo">Per ogni dollaro di vendite dei prossimi 12 mesi.</span>
        </div>
        <div class="ct-numero">
          <span class="ct-numero-nome">Crescita dei ricavi (12 mesi)</span>
          <strong>{{ ve.crescita_ricavi == null ? '—' : pct(ve.crescita_ricavi) }}</strong>
        </div>
      </div>

      <ul class="ct-ve-scenari" aria-label="P/E sugli utili futuri secondo il margine netto">
        <li v-for="s in ve.scenari" :key="s.margine" :class="{ scelto: s.scelto }">
          <span>Se un giorno il margine netto fosse il {{ num(s.margine, 1) }}%<template v-if="s.scelto"> (tua scelta)</template></span>
          <strong>{{ s.pe_futuro == null ? '—' : 'oggi paghi ' + volte(s.pe_futuro) + ' gli utili di allora' }}</strong>
        </li>
      </ul>

      <form class="ct-ve-form" @submit.prevent="salvaMargine">
        <label class="campo">
          <span>Un altro margine netto futuro (%)</span>
          <input type="text" inputmode="decimal" autocomplete="off" v-model="margine" placeholder="per esempio 12">
        </label>
        <Pulsante type="submit" :disabled="inCorso || !margine.trim()">{{ prova ? 'Prova' : 'Salva' }}</Pulsante>
        <Pulsante v-if="ve.margine_salvato != null" piccolo :disabled="inCorso" @click="togliMargine">Togli</Pulsante>
      </form>
    </template>

    <p v-if="errore" class="ct-ve-avviso" role="alert">{{ errore }}</p>
  </section>
</template>
