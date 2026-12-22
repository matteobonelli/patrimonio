<!-- Minigrafico: una linea di prezzi, senza assi, colorata in verde o rosso secondo il verso (primo → ultimo valore).
     <Minigrafico :valori="[10, 11, 10.5]" etichetta="Prezzo negli ultimi 3 mesi: +5 %" /> -->
<script setup>
import { computed } from 'vue'

const props = defineProps({ valori: { type: Array, default: () => [] }, etichetta: { type: String, default: '' } })
const L = 104, A = 28, M = 2
const punti = computed(() => {
  const v = props.valori
  if (v.length < 2) return ''
  const min = Math.min(...v), max = Math.max(...v), campo = max - min || 1
  return v.map((x, i) => `${(M + i * (L - 2 * M) / (v.length - 1)).toFixed(1)},${(A - M - (x - min) * (A - 2 * M) / campo).toFixed(1)}`).join(' ')
})
const verso = computed(() => {
  const v = props.valori
  return v.length < 2 || v[v.length - 1] === v[0] ? '' : v[v.length - 1] > v[0] ? 'su' : 'giu'
})
</script>

<template>
  <svg v-if="punti" class="minigrafico" :class="verso" :viewBox="`0 0 ${L} ${A}`" :width="L" :height="A" role="img" :aria-label="etichetta">
    <title>{{ etichetta }}</title>
    <polyline :points="punti" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" />
  </svg>
  <span v-else class="tenue">—</span>
</template>
