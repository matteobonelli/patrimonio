<!-- Cifra che «scorre» dal valore precedente al nuovo (mezzo secondo) quando i dati si aggiornano.
     Alla prima comparsa, con le animazioni ridotte o con gli importi nascosti mostra subito il valore. -->
<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { euro } from '../../logica/formati.js'

const props = defineProps({
  valore: { type: Number, default: null },
  formato: { type: Function, default: euro },       // come scrivere il numero (euro, euroSegno…)
  durata: { type: Number, default: 500 },
})
const mostrato = ref(props.valore)
let fotogramma = 0

function ferma() { if (fotogramma) { cancelAnimationFrame(fotogramma); fotogramma = 0 } }

watch(() => props.valore, (nuovo, vecchio) => {
  ferma()
  const ridotto = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches
  const da = mostrato.value
  if (ridotto || nuovo == null || da == null || vecchio == null || Math.abs(nuovo - da) < 0.005) { mostrato.value = nuovo; return }
  const inizio = performance.now()
  const passo = (adesso) => {
    const t = Math.min(1, (adesso - inizio) / props.durata)
    const dolce = 1 - Math.pow(1 - t, 3)            // parte veloce e rallenta
    mostrato.value = t >= 1 ? nuovo : da + (nuovo - da) * dolce
    fotogramma = t >= 1 ? 0 : requestAnimationFrame(passo)
  }
  fotogramma = requestAnimationFrame(passo)
})
onBeforeUnmount(ferma)
</script>

<template>{{ formato(mostrato) }}</template>
