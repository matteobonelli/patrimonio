<!-- Finestra «Password per il telefono». -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocus } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo titolo="Password per il telefono" @invia="app.salvaPassword()">
      <label class="campo"><span>Nuova password (almeno 8 caratteri)</span><input type="password" v-model="app.modale.f.password" autocomplete="new-password" required v-autofocus></label>
      <label class="campo"><span>Ripetila</span><input type="password" v-model="app.modale.f.conferma" autocomplete="new-password" required></label>
      <p class="tenue piccolo">Non viene salvata in chiaro. Cambiandola, i telefoni già collegati devono rientrare. Se la dimentichi, la cambi da qui, dal computer.</p>
    </FinestraModulo>
</template>
