<!-- ErroreModulo: il messaggio rosso in fondo a un modulo. <ErroreModulo :testo="stato.erroreModulo" /> -->
<script setup>
defineProps({ testo: { type: String, default: '' } })
</script>

<template>
  <div class="errore-modulo" v-show="testo" role="alert">{{ testo }}</div>
</template>
