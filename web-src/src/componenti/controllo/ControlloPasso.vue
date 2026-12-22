<!-- Un passo del controllo (per esempio «I ricavi crescono?»): un numero in un cerchio, il titolo e l'esito in una riga.
     Si apre toccando l'intestazione e mostra la domanda e l'elenco delle voci. All'inizio sono aperti solo i passi con
     qualcosa da guardare. L'esito si calcola dai toni delle voci, quindi funziona anche con un server vecchio. -->
<script setup>
import { computed, ref, watch } from 'vue'
import ControlloVoce from './ControlloVoce.vue'

const props = defineProps({ passo: { type: Object, required: true } })

const conta = (tono) => props.passo.voci.filter((v) => v.tono === tono).length
const daGuardare = computed(() => conta('attenzione'))
const mancanti = computed(() => conta('manca'))
const esito = computed(() => {
  if (daGuardare.value) return { testo: daGuardare.value + ' da guardare', tono: 'attenzione' }
  if (mancanti.value) return { testo: mancanti.value + (mancanti.value === 1 ? ' dato mancante' : ' dati mancanti'), tono: 'manca' }
  return { testo: 'tutto in linea', tono: 'buono' }
})

const aperto = ref(daGuardare.value > 0)
// Se si legge un altro titolo (o si rilegge), si riparte dai passi da guardare.
watch(() => props.passo, () => { aperto.value = daGuardare.value > 0 })
</script>

<template>
  <section class="carta piatta ct-passo">
    <button type="button" class="ct-passo-testa" :aria-expanded="aperto" @click="aperto = !aperto">
      <span class="ct-passo-numero" aria-hidden="true">{{ passo.numero }}</span>
      <span class="ct-passo-titolo">
        <h2>{{ passo.titolo }}</h2>
        <span class="ct-passo-esito" :class="esito.tono">{{ esito.testo }}</span>
      </span>
      <svg class="ic ct-voce-freccia" :class="{ aperta: aperto }" aria-hidden="true"><use href="#i-avanti" /></svg>
    </button>
    <div v-show="aperto" class="ct-passo-corpo">
      <p class="tenue">{{ passo.domanda }}</p>
      <ControlloVoce v-for="voce in passo.voci" :key="voce.id" :voce="voce" />
    </div>
  </section>
</template>
