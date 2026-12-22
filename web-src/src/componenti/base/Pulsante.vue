<!-- Pulsante: <Pulsante primario piccolo pericolo icona="matita">Testo</Pulsante>.
     Di norma NON invia il modulo (type="button"): per «Salva» scrivi type="submit". -->
<script setup>
import Icona from './Icona.vue'
defineProps({
  primario: Boolean,
  piccolo: Boolean,
  pericolo: Boolean,
  icona: { type: String, default: '' },
  type: { type: String, default: 'button' },
})
</script>

<template>
  <button :type="type" class="pulsante" :class="{ primario, piccolo, pericolo }">
    <Icona v-if="icona" :nome="icona" /><slot />
  </button>
</template>
