<!-- Icona: <Icona nome="chiudi" /> disegna l'icona #i-chiudi dell'immagine con tutte le icone (index.html). -->
<script setup>
defineProps({ nome: { type: String, required: true } })
</script>

<template>
  <svg class="ic" aria-hidden="true"><use :href="'#i-' + nome" /></svg>
</template>
