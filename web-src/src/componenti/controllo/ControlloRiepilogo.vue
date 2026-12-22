<!-- In cima alla pagina: il titolo, i quattro numeri che contano di più e lo stato dei dati. -->
<script setup>
import Carta from '../base/Carta.vue'
import { computed } from 'vue'
import { scriviValore, nomeTono } from '../../logica/controllo.js'
import { dataIt } from '../../logica/formati.js'

const props = defineProps({ scheda: { type: Object, required: true } })

const bilancio = computed(() => props.scheda.bilancio)
// «Ultimo anno fiscale» oppure «ultimi 12 mesi», come lo ha dichiarato il server.
const periodo = computed(() => (bilancio.value.tipo === 'annuale' ? 'anno fiscale chiuso il ' : 'ultimi 12 mesi al ') + dataIt(bilancio.value.fine))
</script>

<template>
  <Carta class="ct-testa">
    <div class="ct-testa-titolo">
      <h1>{{ scheda.titolo.nome }}</h1>
      <span v-if="scheda.titolo.sigla" class="etichetta">{{ scheda.titolo.sigla }}</span>
    </div>

    <div class="ct-numeri">
      <div v-for="n in scheda.riepilogo" :key="n.id" class="ct-numero" :class="n.tono">
        <span class="ct-numero-nome">{{ n.etichetta }}</span>
        <strong>{{ scriviValore(n) }}</strong>
        <span class="solo-lettori">{{ nomeTono(n.tono) }}</span>
      </div>
    </div>

    <p class="ct-stato tenue piccolo">
      {{ 'Bilancio: ' + periodo + ' · ' }}<span :class="{ avvisa: scheda.attenzioni.length }">{{ scheda.attenzioni.length }} da guardare</span>{{ ' · ' + scheda.mancanti + (scheda.mancanti === 1 ? ' dato mancante' : ' dati mancanti') }}
    </p>
  </Carta>
</template>
