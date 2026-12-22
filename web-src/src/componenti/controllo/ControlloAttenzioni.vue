<!-- «Da guardare»: le voci segnate in giallo nei sei passi, riunite in un posto solo così non si perdono. -->
<script setup>
import Icona from '../base/Icona.vue'
defineProps({ attenzioni: { type: Array, required: true } })
</script>

<template>
  <section v-if="attenzioni.length" class="ct-attenzioni" role="note">
    <h2><Icona nome="avviso" />Da guardare con attenzione</h2>
    <ul>
      <li v-for="a in attenzioni" :key="a.passo + a.etichetta">
        <strong>{{ a.etichetta }}</strong>
        <span>{{ a.nota }}</span>
      </li>
    </ul>
  </section>
</template>
